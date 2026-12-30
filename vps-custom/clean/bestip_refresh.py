import shlex
#!/usr/bin/env python3
# Authors: @ZJH233-tech & Doubao AI(配套 vpngate-clean-mihomo Worker)
# VPNGate 实时优选器(VPS 转换层 / 可独立运行)
# 1) 数据源:优先自建 Cloudflare Worker /api/servers(已解析、带缓存、带 IP 纯净度画像),
#    未配置 Worker 或其不可用时回源 VPNGate 官方 CSV。
# 2) 默认"纯净优先":非代理/非机房/clean>=50 的干净住宅/ISP 节点排最前,
#    官方公共集群(已知公共代理,风险较高)排候选池后部兜底;组内按 score->ping->speed。
#    设环境变量 VPNGATE_CLEAN=0 可回到速度优先。
# 3) 重写候选池 nodes/*.ovpn + candidates.tsv(供 watchdog / build_running 使用)。
# 4) 稳定性优先:定时刷新只更新候选池,绝不主动重连;仅当 watchdog 判定不健康并显式
#    --switch-top 时,才平滑切到实时榜首。
#
# 重构修改(相对仓库初版):
#   - current.idx / candidates.tsv 首列改为十进制无前导零,
#     修复 watchdog "$((IDX+1))" 在 08/09 时被 bash 当作非法八进制的 bug。
#
# 配置(环境变量,或写进 $VPNGATE_DIR/vpngate.env,每行 KEY=VALUE):
#   VPNGATE_DIR    工作目录,默认 /opt/vpngate
#   VPNGATE_WORKER 自建 Worker 的 /api/servers 地址;留空则只用官方 CSV
#   VPNGATE_CC     限定国家(两位代码),默认 JP;置空表示全球
#   VPNGATE_CLEAN  1=纯净优先(默认),0=速度优先
#   POOL           候选池大小,默认 12
import sys, os, csv, json, base64, re, subprocess, urllib.request, io, time, fcntl

WORKDIR = os.environ.get('VPNGATE_DIR', '/opt/vpngate')


def _load_env(path):
    """从 KEY=VALUE 文件加载配置(不覆盖已存在的环境变量),文件缺失则忽略。"""
    try:
        with open(path) as ef:
            for ln in ef:
                ln = ln.strip()
                if not ln or ln.startswith('#') or '=' not in ln:
                    continue
                k, v = ln.split('=', 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    except OSError:
        pass


_load_env(os.path.join(WORKDIR, 'vpngate.env'))
os.makedirs(WORKDIR, exist_ok=True)
os.chdir(WORKDIR)

WORKER = os.environ.get('VPNGATE_WORKER', '').strip().rstrip('/')
OFFICIAL = 'https://www.vpngate.net/api/iphone/'
OFFICIAL_PREFIX = '219.100.37.'   # VPNGate 官方日本公共集群(SoftEther 研究机构 ASN)
MIN_SPEED = 3_000_000
try:
    POOL = max(3, int(os.environ.get('POOL', '12')))
except ValueError:
    POOL = 12
UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36'}


def log(msg):
    line = time.strftime('%F %T') + ' ' + msg
    print(line)
    with open('bestip.log', 'a') as f:
        f.write(line + '\n')


def http_get(url, timeout=60):
    if WORKER and url.startswith(WORKER):
        # Machine token only: read from restricted file, never argv/log.
        token_file = os.environ.get(
            'WORKER_API_TOKEN_FILE', '/opt/vpngate/data/worker-api-token')
        token = ''
        try:
            with open(token_file) as tf:
                token = tf.read().strip()
        except OSError:
            pass
        headers = dict(UA)
        if token:
            headers['X-API-Token'] = token
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
        if not data:
            raise RuntimeError('worker empty response')
        return data.decode('utf-8', 'ignore')
    cmd = ['curl','-s','-m',str(timeout),'-A',UA['User-Agent']]
    cmd.append(url)
    out = subprocess.run(cmd, capture_output=True, timeout=timeout+10)
    if out.returncode != 0 or not out.stdout:
        raise RuntimeError('curl failed rc=%s' % out.returncode)
    return out.stdout.decode('utf-8','ignore')


def num(x):
    try:
        return float(x)
    except Exception:
        return -1.0


def load_rows():
    """返回统一结构 [{ip,cc,score,ping,speed,b64,src,risk,clean,proxy,hosting,grade,isp}]。"""
    # 1) 自建 Worker(带纯净度画像)
    if WORKER:
        try:
            d = json.loads(http_get(WORKER))
            if not d.get('error') and d.get('servers'):
                rows = []
                for s in d['servers']:
                    q = s.get('quality') or {}
                    rows.append(dict(ip=s['ip'], cc=s.get('countryShort', ''), score=num(s.get('score')),
                                     ping=num(s.get('ping')), speed=num(s.get('speed')),
                                     b64=s.get('configDataBase64', ''), src='worker',
                                     risk=q.get('risk'), clean=q.get('clean'), uptime=num(s.get('uptime')), users=num(s.get('totalUsers')),
                                     proxy=bool(q.get('proxy')), hosting=bool(q.get('hosting')),
                                     grade=q.get('grade'), isp=q.get('isp', '')))
                log('source=worker count=%d cached=%s' % (len(rows), d.get('cached')))
                return rows
        except Exception as e:
            log('worker failed, fallback to official: %s' % e)
    # 2) 官方 CSV 兜底
    text = http_get(OFFICIAL, timeout=180)
    rows = []
    for r in csv.reader(io.StringIO(text)):
        if len(r) == 15 and r[1].count('.') == 3 and len(r[14]) > 1000:
            rows.append(dict(ip=r[1], cc=r[6], score=num(r[2]), ping=num(r[3]),
                             speed=num(r[4]), b64=r[14], src='official',
                             risk=None, clean=None, proxy=False, hosting=False, uptime=num(r[8]), users=num(r[9])))
    log('source=official count=%d' % len(rows))
    return rows


def ovpn_proto_tcp(cfg):
    for ln in cfg.splitlines():
        t = ln.strip().lower()
        if t.startswith('proto '):
            return t.split()[1].startswith('tcp')
    return True  # 缺省按 tcp 处理


def rank(rows):
    pool = []
    CC = os.environ.get('VPNGATE_CC', 'JP').upper()  # 默认日本; VPNGATE_CC= 空则全球
    for r in rows:
        if CC and (r.get('cc') or '').upper() != CC:
            continue
        if r['speed'] and r['speed'] < MIN_SPEED:
            continue
        try:
            cfg = base64.b64decode(''.join(r['b64'].split())).decode('utf-8', 'ignore')
        except Exception:
            continue
        if '<ca>' not in cfg:
            continue
        if not ovpn_proto_tcp(cfg):
            continue
        r['cfg'] = cfg
        pool.append(r)
    clean_first = os.environ.get('VPNGATE_CLEAN', '1') != '0'

    fallback = os.environ.get('BEMBY_FALLBACK', '0') == '1'
    def key(r):
        ping = r['ping'] if r['ping'] and r['ping'] > 0 else 99999
        # Stability first within a purity tier: long-uptime volunteers
        # (>=30d, >=7d, >=1d buckets) rank ahead of fresh ones.
        up_days = (r.get('uptime') or 0) / 86400000.0
        ubucket = 0 if up_days >= 30 else 1 if up_days >= 7 else 2 if up_days >= 1 else 3
        if clean_first and r.get('risk') is not None:
            clean = r.get('clean') or 0
            if clean >= 100 and (not r.get('proxy')) and (not r.get('hosting')):
                ctier = 0                      # 100分纯净
            elif (not r.get('proxy')) and (not r.get('hosting')) and clean >= 50:
                ctier = 1                      # 干净住宅/ISP(非100)
            elif fallback and clean >= 55 and not r.get('hosting'):
                ctier = 2                      # Bemby 55分兜底(proxy可接受)
            elif clean >= 50:
                ctier = 3                      # 中等
            else:
                ctier = 4                      # 高风险, 不做兜底
            return (ctier, ubucket, -min(up_days, 90), -(r.get('clean') or 0), ping, -r['speed'])
        official = 0 if r['ip'].startswith(OFFICIAL_PREFIX) else 1
        return (official, -r['score'], ping, -r['speed'])

    pool.sort(key=key)
    seen, clean_l, safe_l = set(), [], []

    def is_clean(r):
        if not clean_first or r.get('risk') is None:
            return not r['ip'].startswith(OFFICIAL_PREFIX)
        c = r.get('clean') or 0
        if os.environ.get('BEMBY_FALLBACK', '0') == '1':
            return c >= 55 and not r.get('hosting')
        return (not r.get('proxy')) and (not r.get('hosting')) and c >= 50

    for r in pool:
        if r['ip'] in seen:
            continue
        seen.add(r['ip'])
        (clean_l if is_clean(r) else safe_l).append(r)

    if clean_first:
        # 前 POOL-2 个给干净节点, 末尾保留 2 个高风险(官方集群,几乎100%可连)最终兜底
        head_n = max(1, POOL - 2)
        out = clean_l[:head_n]
        official_l = [r for r in safe_l if r['ip'].startswith(OFFICIAL_PREFIX)]
        other_safe = [r for r in safe_l if not r['ip'].startswith(OFFICIAL_PREFIX)]
        for r in official_l + other_safe:
            if len(out) >= POOL:
                break
            out.append(r)
        for r in clean_l[head_n:]:          # 干净节点不足时用剩余干净节点补齐
            if len(out) >= POOL:
                break
            out.append(r)
    else:
        out = (clean_l + safe_l)[:POOL]
    return out



def _atomic_json(path, obj):
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False, sort_keys=True)
        f.write('\n')
    os.replace(tmp, path)


def pool_stats(rows, top):
    """State for the host coordinator's official-style release logic.

    A bound country is considered missing only on a successful Worker
    observation with zero clean, TCP, speed-eligible candidates.  Official
    CSV fallback has no purity data and is therefore not a valid missing
    observation.
    """
    cc = os.environ.get('VPNGATE_CC', 'JP').upper()
    source = 'worker' if rows and all(r.get('src') == 'worker' for r in rows) else 'official'
    bound = [r for r in rows if (r.get('cc') or '').upper() == cc]
    clean_ips = []
    usable_ips = []
    seen_clean, seen_usable = set(), set()
    for r in bound:
        if r.get('speed') and r['speed'] < MIN_SPEED:
            continue
        try:
            cfg = base64.b64decode(''.join(r['b64'].split())).decode('utf-8', 'ignore')
        except Exception:
            continue
        if '<ca>' not in cfg or not ovpn_proto_tcp(cfg):
            continue
        if r['ip'] not in seen_usable:
            seen_usable.add(r['ip']); usable_ips.append(r['ip'])
        clean = r.get('clean') or 0
        fb = os.environ.get('BEMBY_FALLBACK', '0') == '1'
        if (source == 'worker' and r['ip'] not in seen_clean and not r.get('hosting')
                and ((clean >= 55) if fb else (clean >= 50 and not r.get('proxy')))):
            seen_clean.add(r['ip']); clean_ips.append(r['ip'])
    return {
        'ts': int(time.time()),
        'cc': cc,
        'source': source,
        'valid_observation': source == 'worker',
        'total_rows': len(rows),
        'bound_rows': len(bound),
        'usable_count': len(usable_ips),
        'clean_count': len(clean_ips),
        'candidate_count': len(top),
        'candidate_ips': [r['ip'] for r in top],
        'clean_ips': clean_ips,
    }


def egress_clean_score():
    """Current node left the Worker list: score the real egress IP with
    the same assessQuality formula the Worker uses (ip-api signals)."""
    try:
        ip = open('egress.txt').read().strip()
        parts = ip.split('.')
        if len(parts) != 4 or not all(x.isdigit() for x in parts):
            return None
        url = ('http://ip-api.com/json/' + ip +
               '?fields=status,countryCode,isp,org,as,asname,type,mobile,proxy,hosting')
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=10) as resp:
            r = json.loads(resp.read().decode('utf-8', 'ignore'))
        if r.get('status') != 'success':
            return None
        proxy = r.get('proxy') is True
        hosting = r.get('hosting') is True
        mobile = r.get('mobile') is True
        kind = str(r.get('type') or '').lower()
        org_text = ' '.join(str(r.get(k) or '') for k in
                            ('isp', 'org', 'as', 'asname', 'type'))
        risk = 0
        if proxy:
            risk += 45
        if hosting:
            risk += 25
        if kind == 'business':
            risk += 6
        if re.search(r'(vpn|proxy|softether|hosting|datacenter|data.?center|cloud|vps|colocation|m247|digitalocean|ovh|hetzner|choopa|vultr|linode|amazon|aws|google|microsoft|azure|oracle|alibaba|tencent|quadranet|reliablesite|psychz|netcup|contabo|leaseweb|nforce|server|servers?)', org_text, re.I):
            risk += 15
        if mobile:
            risk = max(0, risk - 20)
        if kind == 'isp' and not proxy and not hosting:
            risk = min(risk, 10)
        return 100 - max(0, min(100, risk))
    except Exception:
        return None


def write_pool(top):
    os.makedirs('nodes', exist_ok=True)
    for f in os.listdir('nodes'):
        if f.endswith('.ovpn'):
            os.remove(os.path.join('nodes', f))
    with open('candidates.tsv.tmp', 'w') as out:
        for i, r in enumerate(top):
            fn = 'nodes/%02d_%s.ovpn' % (i, r['ip'])
            with open(fn, 'w') as cf:
                cf.write(r['cfg'])
            isp = (r.get('isp') or '').replace('\t', ' ').replace('\n', ' ')
            out.write('%d\t%s\t%s\t%s\t%s\t%s/%s\t%s\t%s\t%.2f\n'
                      % (i, r['ip'], r['cc'], int(r['score']), int(r['speed']), WORKDIR, fn, int(r.get('clean') or 0), isp, (r.get('uptime') or 0) / 86400000.0))

    os.replace('candidates.tsv.tmp', 'candidates.tsv')


def current_remote():
    try:
        for ln in open('running.ovpn'):
            if ln.strip().startswith('remote '):
                return ln.split()[1]
    except OSError:
        pass
    return None


def apply_top(top, rows=None, force_switch=False):
    # 定时刷新只维护候选池与 idx,绝不主动重连;仅 --switch-top 时切到实时榜首
    cur = current_remote()
    top_ips = [r['ip'] for r in top]
    new_idx = top_ips.index(cur) if cur in top_ips else 0
    with open('current.idx', 'w') as f:
        f.write('%d' % new_idx)
    # score-sync: refresh score.txt from Worker clean score even when the
    # current node fell out of the candidate pool (official fallback has
    # clean=None and must not overwrite the last real score).
    _score_row = top[new_idx] if cur in top_ips else next(
        (r for r in (rows or []) if r.get('ip') == cur), None)
    _clean = _score_row.get('clean') if _score_row is not None else None
    if _clean is None:
        _clean = egress_clean_score()
    if _clean is not None:
        with open('score.txt', 'w') as f:
            f.write('%d' % int(_clean))
    best = top[0]
    qtag = ('clean=%s/risk=%s' % (best.get('clean'), best.get('risk'))) if best.get('risk') is not None else 'quality=n/a'
    with open('current-best.txt', 'w') as f:
        f.write('best=%s score=%d ping=%s speed=%.1fMbps %s isp=%s cur=%s\n' % (
            best['ip'], best['score'], best['ping'], best['speed'] / 1e6, qtag, best.get('isp', ''), cur))
    if force_switch:
        target = best['ip']
        if cur == target:
            log('SWITCH skipped: already on best %s' % cur)
            return
        subprocess.run([os.path.join(WORKDIR, 'build_running.sh')], check=True)
        subprocess.run(['bash','-c','pkill -f '+shlex.quote('openvpn --config '+os.path.join(WORKDIR,'running.ovpn'))+'; sleep 2; nohup openvpn --config '+shlex.quote(os.path.join(WORKDIR,'running.ovpn'))+' >>openvpn.log 2>&1 &'], check=False)
        log('SWITCH(FORCE) %s -> %s (best score=%d ping=%s speed=%.1fMbps)'
            % (cur, target, best['score'], best['ping'], best['speed'] / 1e6))
    else:
        where = ('rank #%d' % (new_idx + 1)) if cur in top_ips else 'out-of-pool(keep until unhealthy)'
        log('KEEP %s (%s, best=%s) pool refreshed %d, no proactive reconnect'
            % (cur, where, best['ip'], len(top)))


if __name__ == '__main__':
    force = '--switch-top' in sys.argv
    # Serialize refreshes with pick_strict/coordinator-triggered refreshes.
    _lock = open('/tmp/vpngate-refresh.lock', 'w')
    fcntl.flock(_lock, fcntl.LOCK_EX)
    rows = load_rows()
    top = rank(rows)
    _atomic_json('pool-state.json', pool_stats(rows, top))
    if not top:
        log('no usable candidates, keep current')
        sys.exit(0)
    write_pool(top)
    apply_top(top, rows, force_switch=force)
