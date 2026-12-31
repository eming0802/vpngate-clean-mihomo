#!/usr/bin/env python3
# VPNGate 候选刷新(每槽位一份):只保留严格合格候选。
# 合格口径(全链路同一标准,fail-closed):
#   绑定国一致 + clean 恰好 100 + proxy=false + hosting=false
#   + 速度 >= 3Mbps + OpenVPN TCP 配置完整。
# 分数缺失/异常、proxy/hosting 未知,一律不合格,不存在降分兜底。
# VPNGATE_CC 必填:缺失或非法时不默认任何国家,候选池清空并报错。
# 数据源:优先自建 Worker /api/servers(带纯净度画像);Worker 不可用时
# 回源 VPNGate 官方 CSV 并用 ip-api 批量画像按同一公式评分。
# 定时刷新只更新候选池,绝不主动重连;score.txt 由健康检查/严格挑选维护。
import base64
import csv
import fcntl
import io
import json
import math
import os
import re
import subprocess
import sys
import time
import urllib.request

WORKDIR = os.environ.get('VPNGATE_DIR', '/opt/vpngate')


def _load_env(path):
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
MIN_SPEED = 3_000_000
try:
    POOL = max(3, int(os.environ.get('POOL', '12')))
except ValueError:
    POOL = 12
UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36'}
HOSTING_KEYWORDS = re.compile(
    r'(vpn|proxy|softether|hosting|datacenter|data.?center|cloud|vps|'
    r'colocation|m247|digitalocean|ovh|hetzner|choopa|vultr|linode|'
    r'amazon|aws|google|microsoft|azure|oracle|alibaba|tencent|'
    r'quadranet|reliablesite|psychz|netcup|contabo|leaseweb|nforce|'
    r'server|servers?)', re.I)


def log(msg):
    line = time.strftime('%F %T') + ' ' + msg
    print(line)
    with open('bestip.log', 'a') as f:
        f.write(line + '\n')


def bound_cc():
    cc = os.environ.get('VPNGATE_CC', '').strip().upper()
    return cc if len(cc) == 2 and cc.isalpha() else ''


def http_get(url, timeout=60):
    if WORKER and url.startswith(WORKER):
        token_file = os.environ.get(
            'WORKER_API_TOKEN_FILE', '/etc/vpngate-clean/worker-api-token')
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
    out = subprocess.run(['curl', '-s', '-m', str(timeout), '-A', UA['User-Agent'], url],
                         capture_output=True, timeout=timeout + 10)
    if out.returncode != 0 or not out.stdout:
        raise RuntimeError('curl failed rc=%s' % out.returncode)
    return out.stdout.decode('utf-8', 'ignore')


def num(x):
    try:
        v = float(x)
    except Exception:
        return -1.0
    return v if math.isfinite(v) else -1.0


def assess_clean(rec):
    """Worker 同公式;记录缺失/异常返回 (None, None, None)。"""
    if not isinstance(rec, dict):
        return None, None, None
    if not isinstance(rec.get('proxy'), bool) or not isinstance(rec.get('hosting'), bool):
        return None, None, None
    if not isinstance(rec.get('mobile'), bool):
        return None, None, None
    proxy, hosting, mobile = rec['proxy'], rec['hosting'], rec['mobile']
    kind = str(rec.get('type') or '').lower()
    org = ' '.join(str(rec.get(k) or '') for k in ('isp', 'org', 'as', 'asname', 'type'))
    risk = 0
    if proxy:
        risk += 45
    if hosting:
        risk += 25
    if kind == 'business':
        risk += 6
    if HOSTING_KEYWORDS.search(org):
        risk += 15
    if mobile:
        risk = max(0, risk - 20)
    if kind == 'isp' and not proxy and not hosting:
        risk = min(risk, 10)
    return 100 - max(0, min(100, risk)), proxy, hosting


def eligible(row, cc):
    """严格合格:同一口径供候选/挑选/健康/订阅使用。"""
    if not cc or (row.get('cc') or '').upper() != cc:
        return False
    clean = row.get('clean')
    if isinstance(clean, bool) or not isinstance(clean, (int, float)):
        return False
    if not math.isfinite(clean) or clean != 100:
        return False
    if row.get('proxy') is not False or row.get('hosting') is not False:
        return False
    if num(row.get('speed')) < MIN_SPEED:
        return False
    return True


def load_rows():
    """统一结构 [{ip,cc,score,ping,speed,b64,src,clean,proxy,hosting,isp,uptime}]。
    clean/proxy/hosting 未知时为 None,后续一律不合格。"""
    if WORKER:
        try:
            d = json.loads(http_get(WORKER))
            if not d.get('error') and d.get('servers'):
                rows = []
                for s in d['servers']:
                    q = s.get('quality') if isinstance(s.get('quality'), dict) else {}
                    rows.append(dict(
                        ip=s.get('ip', ''), cc=(s.get('countryShort') or '').upper(),
                        score=num(s.get('score')), ping=num(s.get('ping')),
                        speed=num(s.get('speed')), b64=s.get('configDataBase64', ''),
                        src='worker', clean=q.get('clean'),
                        proxy=q.get('proxy') if isinstance(q.get('proxy'), bool) else None,
                        hosting=q.get('hosting') if isinstance(q.get('hosting'), bool) else None,
                        isp=q.get('isp', ''), uptime=num(s.get('uptime'))))
                log('source=worker count=%d cached=%s' % (len(rows), d.get('cached')))
                return rows
        except Exception as e:
            log('worker failed, fallback to official: %s' % e)
    text = http_get(OFFICIAL, timeout=180)
    rows = []
    for r in csv.reader(io.StringIO(text)):
        if len(r) == 15 and r[1].count('.') == 3 and len(r[14]) > 1000:
            rows.append(dict(ip=r[1], cc=(r[6] or '').upper(), score=num(r[2]),
                             ping=num(r[3]), speed=num(r[4]), b64=r[14],
                             src='official', clean=None, proxy=None, hosting=None,
                             isp='', uptime=num(r[8])))
    # 官方 CSV 无画像:ip-api 批量评分,公式与 Worker 一致;查不到即不合格。
    quality = {}
    ips = sorted({row['ip'] for row in rows})
    for i in range(0, len(ips), 100):
        chunk = ips[i:i + 100]
        body = json.dumps([{'query': ip} for ip in chunk]).encode()
        req = urllib.request.Request(
            'http://ip-api.com/batch?fields=query,countryCode,isp,org,as,asname,type,mobile,proxy,hosting',
            data=body, headers={'Content-Type': 'application/json',
                                'User-Agent': 'VPNGateSub/2.1'})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                for rec in json.loads(resp.read().decode('utf-8', 'ignore')):
                    if rec and rec.get('query'):
                        quality[rec['query']] = rec
        except Exception:
            continue
    for row in rows:
        rec = quality.get(row['ip'])
        if not rec:
            continue
        if (rec.get('countryCode') or '').upper() != row['cc']:
            continue  # 画像国家与候选国家不一致:分数不可信,保持未知
        clean, proxy, hosting = assess_clean(rec)
        row.update(clean=clean, proxy=proxy, hosting=hosting,
                   isp=rec.get('isp') or '')
    log('source=official count=%d quality=%d' % (len(rows), len(quality)))
    return rows


def ovpn_proto_tcp(cfg):
    for ln in cfg.splitlines():
        t = ln.strip().lower()
        if t.startswith('proto '):
            return t.split()[1].startswith('tcp')
    return True


def rank(rows, cc=None):
    cc = bound_cc() if cc is None else cc
    pool, seen = [], set()
    for r in rows:
        if r['ip'] in seen or not eligible(r, cc):
            continue
        try:
            cfg = base64.b64decode(''.join((r.get('b64') or '').split())).decode('utf-8', 'ignore')
        except Exception:
            continue
        if '<ca>' not in cfg or not ovpn_proto_tcp(cfg):
            continue
        seen.add(r['ip'])
        r = dict(r, cfg=cfg)
        pool.append(r)

    def key(r):
        ping = r['ping'] if r['ping'] and r['ping'] > 0 else 99999
        up_days = max(0.0, (r.get('uptime') or 0) / 86400000.0)
        ubucket = 0 if up_days >= 30 else 1 if up_days >= 7 else 2 if up_days >= 1 else 3
        return (ubucket, -min(up_days, 90), ping, -r['speed'], -r['score'])

    pool.sort(key=key)
    return pool[:POOL]


def _atomic_json(path, obj):
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False, sort_keys=True)
        f.write('\n')
    os.replace(tmp, path)


def pool_stats(rows, top, cc=None):
    """协调器释放判定用:valid_observation 只在数据源确实返回了
    绑定国行且画像可判定时为真;clean_count 是严格合格候选数。"""
    cc = bound_cc() if cc is None else cc
    source = 'worker' if rows and all(r.get('src') == 'worker' for r in rows) else 'official'
    bound = [r for r in rows if (r.get('cc') or '').upper() == cc] if cc else []
    clean_ips, seen = [], set()
    for r in bound:
        if r['ip'] in seen or not eligible(r, cc):
            continue
        try:
            cfg = base64.b64decode(''.join((r.get('b64') or '').split())).decode('utf-8', 'ignore')
        except Exception:
            continue
        if '<ca>' not in cfg or not ovpn_proto_tcp(cfg):
            continue
        seen.add(r['ip'])
        clean_ips.append(r['ip'])
    judged = sum(1 for r in bound if isinstance(r.get('clean'), (int, float))
                 and not isinstance(r.get('clean'), bool))
    return {
        'ts': int(time.time()),
        'cc': cc,
        'source': source,
        'valid_observation': bool(cc and bound and judged > 0),
        'total_rows': len(rows),
        'bound_rows': len(bound),
        'usable_count': len(clean_ips),
        'clean_count': len(clean_ips),
        'candidate_count': len(top),
        'candidate_ips': [r['ip'] for r in top],
        'clean_ips': clean_ips,
    }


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
                      % (i, r['ip'], r['cc'], int(r['score']), int(r['speed']),
                         WORKDIR, fn, 100, isp, (r.get('uptime') or 0) / 86400000.0))
    os.replace('candidates.tsv.tmp', 'candidates.tsv')


def current_remote():
    try:
        for ln in open('running.ovpn'):
            if ln.strip().startswith('remote '):
                return ln.split()[1]
    except OSError:
        pass
    return None


def apply_top(top):
    cur = current_remote()
    top_ips = [r['ip'] for r in top]
    new_idx = top_ips.index(cur) if cur in top_ips else 0
    with open('current.idx', 'w') as f:
        f.write('%d' % new_idx)
    if top:
        best = top[0]
        with open('current-best.txt', 'w') as f:
            f.write('best=%s score=%d ping=%s speed=%.1fMbps clean=100 isp=%s cur=%s\n' % (
                best['ip'], best['score'], best['ping'], best['speed'] / 1e6,
                best.get('isp', ''), cur))
    where = ('rank #%d' % (new_idx + 1)) if cur in top_ips else 'out-of-pool(keep until unhealthy)'
    log('KEEP %s (%s) strict pool refreshed %d, no proactive reconnect'
        % (cur, where, len(top)))


if __name__ == '__main__':
    _lock = open(os.path.join(WORKDIR, '.refresh.lock'), 'w')
    fcntl.flock(_lock, fcntl.LOCK_EX)
    cc = bound_cc()
    if not cc:
        log('VPNGATE_CC missing/invalid: fail-closed, candidate pool cleared')
        write_pool([])
        _atomic_json('pool-state.json', pool_stats([], [], cc=''))
        sys.exit(2)
    rows = load_rows()
    top = rank(rows, cc)
    _atomic_json('pool-state.json', pool_stats(rows, top, cc))
    write_pool(top)
    if not top:
        log('no strict 100-point candidates for %s, keep current tunnel' % cc)
        sys.exit(0)
    apply_top(top)
