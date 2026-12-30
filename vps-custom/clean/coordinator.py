#!/usr/bin/env python3
"""Host coordinator: official-style release/rebind for host systemd slots.

Mapping from the official systemd/tun design to this container deployment:
- Official candidate refresh is 15 min and a vanished bound country gets a
  2-round grace.  Containers refresh every 10 min, so grace is 2 valid
  Worker observations AND at least 1800s, preserving the official duration.
- Official watchdog is about 2 min; containers check every 75s and require
  2 failures.  Whole-pool strict-pick failure writes release.json.
- Official switch cooldown is 600s; the same value gates repeated picks and
  slot rebinds.  A released country is cooled down for 1800s.
- Japan + Korea main slots are never released.  Only the 8 multi-region slots rebind.
- Diversity first: replacement prefers an unoccupied non-JP country (even
  with only 1-2 clean candidates), then an occupied non-KR country, and KR
  only as last resort.  KR keeps at least 4 slots but does not expand while
  another country is usable.  Offset staggering and global candidate/egress
  exclusion still apply.
"""
import base64
import csv
import io
import re
import collections
import fcntl
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import urllib.parse
import urllib.request


def _load_env_file(path='/etc/vpngate-clean/env'):
    try:
        for ln in open(path):
            ln=ln.strip()
            if ln and not ln.startswith('#') and '=' in ln:
                k,v=ln.split('=',1); os.environ.setdefault(k.strip(),v.strip())
    except OSError:
        pass
_load_env_file()

BASE = '/opt/vpngate-clean'
SLOT_MAP = os.path.join(BASE, 'slot-map.json')
SLOTS_JSON = os.path.join(BASE, 'slots.json')
STATE_FILE = os.path.join(BASE, 'coordinator-state.json')
LOG_FILE = os.path.join(BASE, 'coordinator.log')
TOKEN_FILE = '/etc/vpngate-clean/worker-api-token'
WORKER_URL = os.environ.get('WORKER_API_URL', 'https://example.com/api/servers')
SCAM_URL = os.environ.get('WORKER_SCAM_URL', 'https://example.com/api/scam')
SCAM_MAX = 25            # official VPNGATE_SCAM_MAX threshold
SCAM_CACHE_TTL = 3600    # same egress IP rechecked at most hourly
SCAM_CONFIRM = 2         # consecutive dirty rounds before re-pick
SUI_DB = '/usr/local/s-ui/db/s-ui.db'
MIN_SPEED = 3_000_000
GRACE_SECONDS = 1800
GRACE_OBSERVATIONS = 2
COUNTRY_COOLDOWN = 1800
SLOT_COOLDOWN = 600
MAX_ATTEMPTS_PER_RELEASE = 2

NAMES = {
    'JP': '日本', 'KR': '韩国', 'RU': '俄罗斯', 'TH': '泰国', 'VN': '越南',
    'US': '美国', 'AR': '阿根廷', 'CA': '加拿大', 'AU': '澳大利亚',
    'ID': '印度尼西亚', 'TM': '土库曼斯坦', 'RO': '罗马尼亚', 'ES': '西班牙',
    'AT': '奥地利', 'UA': '乌克兰', 'CH': '瑞士', 'HR': '克罗地亚',
    'GB': '英国', 'DE': '德国', 'FR': '法国', 'NL': '荷兰', 'SG': '新加坡',
    'HK': '香港', 'TW': '台湾', 'MY': '马来西亚', 'PH': '菲律宾',
    'IN': '印度', 'BR': '巴西', 'MX': '墨西哥', 'IT': '意大利',
    'SE': '瑞典', 'NO': '挪威', 'FI': '芬兰', 'DK': '丹麦', 'PL': '波兰',
    'CZ': '捷克', 'HU': '匈牙利', 'GR': '希腊', 'PT': '葡萄牙',
    'IE': '爱尔兰', 'NZ': '新西兰', 'ZA': '南非', 'TR': '土耳其',
    'AE': '阿联酋', 'IL': '以色列', 'EG': '埃及', 'NG': '尼日利亚',
    'KE': '肯尼亚', 'CL': '智利', 'CO': '哥伦比亚', 'PE': '秘鲁',
    'VE': '委内瑞拉', 'PK': '巴基斯坦', 'BD': '孟加拉国', 'LK': '斯里兰卡',
    'NP': '尼泊尔', 'KH': '柬埔寨', 'MM': '缅甸', 'LA': '老挝',
    'MN': '蒙古', 'KZ': '哈萨克斯坦', 'UZ': '乌兹别克斯坦',
    'GE': '格鲁吉亚', 'AM': '亚美尼亚', 'AZ': '阿塞拜疆', 'BY': '白俄罗斯',
    'LT': '立陶宛', 'LV': '拉脱维亚', 'EE': '爱沙尼亚', 'SK': '斯洛伐克',
    'SI': '斯洛文尼亚', 'BG': '保加利亚', 'RS': '塞尔维亚', 'BA': '波黑',
    'ME': '黑山', 'MK': '北马其顿', 'AL': '阿尔巴尼亚', 'IS': '冰岛',
    'LU': '卢森堡', 'MT': '马耳他', 'CY': '塞浦路斯',
}


def log(msg):
    line = time.strftime('%F %T') + ' ' + msg
    print(line, flush=True)
    try:
        with open(LOG_FILE, 'a') as f:
            f.write(line + '\n')
        if os.path.getsize(LOG_FILE) > 1_048_576:
            data = open(LOG_FILE, 'rb').read()[-262_144:]
            open(LOG_FILE, 'wb').write(data)
    except OSError:
        pass


def atomic_json(path, obj):
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write('\n')
    os.replace(tmp, path)


def atomic_text(path, text):
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        f.write(text)
    os.replace(tmp, path)


def load_json(path, default):
    try:
        return json.load(open(path))
    except Exception:
        return default


def flag_name(cc):
    cc = (cc or '').upper()
    flag = ''.join(chr(0x1F1E6 + ord(ch) - 65) for ch in cc) if len(cc) == 2 and cc.isalpha() else '🌏'
    return flag, NAMES.get(cc, cc)


def measured_cc(a):
    """Real egress country of a slot, falling back to its binding."""
    try:
        cc = open(os.path.join(slot_dir(a['container']), 'exit_cc.txt')).read().strip().upper()
        if len(cc) == 2 and cc.isalpha():
            return cc
    except Exception:
        pass
    return a['country']


def sui_entries(slotmap):
    """(slot index, title) pairs in persistent display order.

    Titles use the measured egress country (flag pinned to it), never
    the bound country, so names cannot drift from the real exit.
    """
    alloc = [slotmap['main'], slotmap['main_kr']] + slotmap['slots']
    ccs = [measured_cc(a) for a in alloc]
    counts = collections.Counter(ccs)
    seen = collections.Counter()
    entries = []
    order = sorted(range(len(alloc)),
                   key=lambda i: (i if i < 2 else 2 if ccs[i] == 'KR' else 3, i))
    for i in order:
        cc = ccs[i]
        seen[cc] += 1
        flag, zh = flag_name(cc)
        if i < 2:
            suffix = ''  # main slots carry no number
        elif cc == 'KR':
            suffix = str(seen[cc] - 1)  # KR multi numbered after KR main
        else:
            suffix = str(seen[cc]) if counts[cc] > 1 else ''
        entries.append((i, f'{flag}{zh}家宽{suffix}'))
    return entries


def sui_titles(slotmap):
    return [title for _, title in sui_entries(slotmap)]


def sync_sui_titles(slotmap, restart=True):
    """Order s-ui outbounds by id: JP main, KR main, KR multi, others.

    Whole options move with their title, matched by WS path, so a title
    always stays attached to its own slot entrance (path/uuid).
    """
    entries = sui_entries(slotmap)
    slots = load_json(SLOTS_JSON, {}).get('slots') or []
    if len(slots) != len(entries):
        log('s-ui title sync skipped: slots.json length mismatch')
        return False
    desired = [(slots[i].get('path'), title) for i, title in entries]
    con = sqlite3.connect(SUI_DB, timeout=15)
    try:
        rows = con.execute('select id,tag,options from outbounds order by id').fetchall()
        if len(rows) < len(desired):
            log(f's-ui title sync skipped: {len(rows)}/{len(desired)} outbounds')
            return False
        rows = rows[:len(desired)]  # extra outbounds (e.g. Altare) stay untouched at tail
        by_path = {}
        for oid, tag, options in rows:
            try:
                path = (json.loads(options).get('transport') or {}).get('path')
            except Exception:
                path = None
            if path:
                by_path[path] = options
        if any(path not in by_path for path, _ in desired):
            log('s-ui title sync skipped: unmatched outbound path')
            return False
        changed = []
        for (oid, tag, options), (path, title) in zip(rows, desired):
            want_options = by_path[path]
            if tag != title or options != want_options:
                changed.append((title, want_options, oid))
        if not changed:
            return False
        # outbounds.tag is UNIQUE; move via temporary tags first.
        con.executemany('update outbounds set tag=? where id=?',
                        [(f'__official_release_tmp_{oid}', oid) for _, _, oid in changed])
        con.executemany('update outbounds set tag=?,options=? where id=?', changed)
        con.commit()
    finally:
        con.close()
    log(f's-ui outbound order updated: {len(changed)} rows')
    if restart:
        r = subprocess.run(['systemctl', 'restart', 's-ui'], capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            log('s-ui restart after title sync failed')
            return False
        for _ in range(20):
            r = subprocess.run(['systemctl', 'is-active', 's-ui'], capture_output=True, text=True)
            if r.stdout.strip() == 'active':
                break
            time.sleep(1)
    return True

def run_gen_sub():
    try:
        r = subprocess.run(['python3', os.path.join(BASE, 'sync_subscriptions.py')],
                           capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        log('gen-clean-sub timeout')
        return False
    if r.returncode != 0:
        log('gen-clean-sub failed rc=%s' % r.returncode)
        return False
    return True


def container_state(container):
    files = ['pool-state.json', 'release.json', 'health-state.json',
             'egress.txt', 'exit_cc.txt', 'score.txt', 'candidates.tsv']
    d = slot_dir(container)
    state = {}
    for f in files:
        try:
            text = open(os.path.join(d, f)).read().strip()
        except OSError:
            text = ''
        if f.endswith('.json'):
            try:
                state[f] = json.loads(text) if text else None
            except Exception:
                state[f] = None
        else:
            state[f] = text
    cand_ips = []
    for line in (state.get('candidates.tsv') or '').splitlines():
        parts = line.split('\t')
        if len(parts) > 1:
            cand_ips.append(parts[1])
    state['candidate_ips'] = cand_ips
    return state


def ovpn_tcp(cfg):
    for ln in cfg.splitlines():
        t = ln.strip().lower()
        if t.startswith('proto '):
            return t.split()[1].startswith('tcp')
    return True


def fetch_pool():
    token = open(TOKEN_FILE).read().strip()
    req = urllib.request.Request(WORKER_URL, headers={
        'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36',
        'X-API-Token': token,
    })
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode('utf-8', 'ignore'))
    pool = collections.defaultdict(list)
    seen = set()
    for s in data.get('servers') or []:
        cc = (s.get('countryShort') or '').upper()
        q = s.get('quality') or {}
        ip = s.get('ip') or ''
        if not cc or not ip or ip in seen:
            continue
        clean = q.get('clean') or 0
        speed = s.get('speed') or 0
        if clean < 50 or q.get('hosting') or speed < MIN_SPEED:
            continue
        if q.get('proxy') and clean < 55:
            continue
        try:
            cfg = base64.b64decode(''.join((s.get('configDataBase64') or '').split())).decode('utf-8', 'ignore')
        except Exception:
            continue
        if '<ca>' not in cfg or not ovpn_tcp(cfg):
            continue
        seen.add(ip)
        ping = s.get('ping') or 99999
        pool[cc].append({
            'ip': ip, 'cc': cc, 'clean': clean, 'risk': q.get('risk') or 0,
            'score': s.get('score') or 0, 'ping': ping if ping > 0 else 99999,
            'speed': speed, 'proxy': bool(q.get('proxy')),
            'isp': q.get('isp') or '', 'uptime': s.get('uptime') or 0,
        })
    for cc in pool:
        pool[cc].sort(key=lambda r: (0 if r['clean'] >= 100 and not r['proxy'] else 1, -min((r['uptime'] or 0) / 86400000.0, 90), -r['clean'], r['ping'], -r['speed']))
    return dict(pool)


def _assess_clean(r):
    proxy = r.get('proxy') is True
    hosting = r.get('hosting') is True
    mobile = r.get('mobile') is True
    kind = str(r.get('type') or '').lower()
    org = ' '.join(str(r.get(k) or '') for k in ('isp', 'org', 'as', 'asname', 'type'))
    risk = 0
    if proxy:
        risk += 45
    if hosting:
        risk += 25
    if kind == 'business':
        risk += 6
    if re.search(r'(vpn|proxy|softether|hosting|datacenter|data.?center|cloud|vps|colocation|m247|digitalocean|ovh|hetzner|choopa|vultr|linode|amazon|aws|google|microsoft|azure|oracle|alibaba|tencent|quadranet|reliablesite|psychz|netcup|contabo|leaseweb|nforce|server|servers?)', org, re.I):
        risk += 15
    if mobile:
        risk = max(0, risk - 20)
    if kind == 'isp' and not proxy and not hosting:
        risk = min(risk, 10)
    return 100 - max(0, min(100, risk)), proxy, hosting


def fetch_pool_official():
    """Fallback when the Worker cannot fetch VPNGate: official CSV + ip-api.

    The upstream CSV is ~1.3MB and can be very slow; allow 180s.  Purity is
    assessed with the same ip-api formula as the Worker (without Scamalytics).
    """
    r = subprocess.run(
        ['curl', '-sS', '--http1.1', '-m', '180', '-A',
         'Mozilla/5.0 (compatible; VPNGateSubWorker/2.0)',
         'https://www.vpngate.net/api/iphone/'],
        capture_output=True, text=True, timeout=200)
    if r.returncode != 0 or len(r.stdout) < 100_000:
        raise RuntimeError('official csv fetch failed')
    rows = []
    for rec in csv.reader(io.StringIO(r.stdout)):
        if len(rec) != 15 or rec[1].count('.') != 3 or len(rec[14]) <= 1000:
            continue
        cc = (rec[6] or '').upper()
        if not cc:
            continue
        try:
            score, ping, speed = float(rec[2]), float(rec[3]), float(rec[4])
        except ValueError:
            continue
        if speed < MIN_SPEED:
            continue
        try:
            cfg = base64.b64decode(''.join(rec[14].split())).decode('utf-8', 'ignore')
        except Exception:
            continue
        if '<ca>' not in cfg or not ovpn_tcp(cfg):
            continue
        rows.append({'ip': rec[1], 'cc': cc, 'score': score,
                     'ping': ping if ping > 0 else 99999, 'speed': speed})
    # ip-api batch quality (max 100 per request).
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
    pool = collections.defaultdict(list)
    seen = set()
    for row in rows:
        if row['ip'] in seen:
            continue
        q = quality.get(row['ip'])
        if not q:
            continue
        clean, proxy, hosting = _assess_clean(q)
        if clean < 50 or hosting or (proxy and clean < 55):
            continue
        seen.add(row['ip'])
        row.update({'clean': clean, 'risk': 100 - clean, 'proxy': proxy, 'isp': q.get('isp') or '', 'uptime': 0})
        pool[row['cc']].append(row)
    for cc in pool:
        pool[cc].sort(key=lambda x: (-x['clean'], -x['score'], x['ping'], -x['speed']))
    if not pool:
        raise RuntimeError('official fallback pool empty')
    log('worker pool unavailable; official fallback countries=%s' %
        ','.join('%s:%d' % (cc, len(pool[cc])) for cc in sorted(pool)))
    return dict(pool)


def fetch_pool_with_fallback():
    try:
        return fetch_pool()
    except Exception as e:
        code = getattr(e, 'code', '')
        log(f'worker pool fetch failed: {type(e).__name__} {code}; trying official fallback')
        return fetch_pool_official()


def choose_replacement(pool, occupied, cooldown_until, now, exclude_ips,
                       same_country_counts=None, allow_jp=False,
                       depth_first=False, allow_fallback=False):
    """Return (cc, offset, duplicate) or None.  Pure function for tests."""
    same_country_counts = same_country_counts or {}
    usable = {}
    for cc, rows in pool.items():
        if (cc == 'JP' and not allow_jp) or cooldown_until.get(cc, 0) > now:
            continue
        avail = [r for r in rows if r['ip'] not in exclude_ips and (allow_fallback or not r.get('proxy'))]
        if avail:
            usable[cc] = (rows, avail)

    def country_key(cc):
        rows, avail = usable[cc]
        hundred = sum(1 for r in avail if r['clean'] >= 100)
        avg_clean = sum(r['clean'] for r in avail) / len(avail)
        if depth_first:
            return (-hundred, -len(avail), -avg_clean, avail[0]['ping'], cc)
        return (-len(avail), -hundred, -avg_clean, avail[0]['ping'], cc)

    if depth_first:
        # Bemby slots: quantity/stability first, deepest clean pool wins,
        # no diversity tiers and JP is an ordinary country.
        tiers = [list(usable)]
    else:
        # Diversity tiers: unused country > occupied non-KR > KR last resort.
        tiers = [
            [cc for cc in usable if cc not in occupied],
            [cc for cc in usable if cc in occupied and cc != 'KR'],
            [cc for cc in usable if cc == 'KR'],
        ]
    duplicate = False
    choices = []
    for i, tier in enumerate(tiers):
        if tier:
            duplicate = depth_first or i > 0
            choices = sorted(tier, key=country_key)
            break
    if not choices:
        return None
    cc = choices[0]
    rows, avail = usable[cc]
    # Stagger same-country slots, then find the first non-excluded candidate.
    start = (same_country_counts.get(cc, 0) % len(rows)) if duplicate else 0
    offset = 0
    for n in range(len(rows)):
        idx = (start + n) % len(rows)
        if rows[idx]['ip'] not in exclude_ips:
            offset = idx
            break
    return cc, offset, duplicate


def slot_idx(container):
    if container == 'vpngate-clean':
        return 0
    m = re.fullmatch(r'vpngate-clean(\d+)', container or '')
    return int(m.group(1)) - 1 if m else -1


def slot_dir(container):
    return '/opt/vpngate-host/slots/%d' % slot_idx(container)


def build_dir(container):
    return slot_dir(container)


def set_env_value(path, key, value):
    try:
        lines = open(path).read().splitlines()
    except OSError:
        lines = []
    out, done = [], False
    for ln in lines:
        if ln.startswith(key + '='):
            out.append(f'{key}={value}')
            done = True
        else:
            out.append(ln)
    if not done:
        out.append(f'{key}={value}')
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        f.write('\n'.join(out) + '\n')
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def docker_exec(container, args, timeout=120):
    d = slot_dir(container)
    env = dict(os.environ, VPNGATE_DIR=d)
    return subprocess.run(args, cwd=d, env=env,
                          capture_output=True, text=True, timeout=timeout)


def apply_binding(slot, cc, offset, exclude_ips):
    container = slot['container']
    bdir = build_dir(container)
    for path in [os.path.join(bdir, 'vpngate.env')]:
        set_env_value(path, 'VPNGATE_CC', cc)
        set_env_value(path, 'SLOT_OFFSET', str(offset))
    # Shared data mount carries the exclusion list into the container.
    data_dir = os.path.join(bdir, 'data')
    os.makedirs(data_dir, exist_ok=True)
    atomic_text(os.path.join(data_dir, 'exclude-ips.txt'),
                ''.join(ip + '\n' for ip in sorted(exclude_ips)))
    os.chmod(os.path.join(data_dir, 'exclude-ips.txt'), 0o600)
    atomic_text(os.path.join(bdir, 'exit_cc.txt'), cc + '\n')
    atomic_text(os.path.join(bdir, 'score.txt'), '0\n')
    atomic_text(os.path.join(bdir, 'egress.txt'), '')
    for f in ('release.json', 'health-state.json'):
        try:
            os.remove(os.path.join(bdir, f))
        except OSError:
            pass


def refresh_and_pick(slot):
    container = slot['container']
    r = docker_exec(container, ['python3', 'bestip_refresh.py'], timeout=420)
    if r.returncode != 0:
        return False, 'refresh_failed'
    st = container_state(container)
    pool = st.get('pool-state.json') or {}
    if pool.get('valid_observation') and (pool.get('clean_count') or 0) == 0:
        return False, 'clean_pool_empty_on_refresh'
    d = slot_dir(container)
    r = subprocess.run(['bash', 'pick_strict.sh'], cwd=d,
                       env=dict(os.environ, VPNGATE_DIR=d, VPNGATE_COORDINATOR_PICK='1'),
                       capture_output=True, text=True, timeout=1200)
    return r.returncode == 0, ('picked' if r.returncode == 0 else 'whole_pool_failed')


def set_score_from_egress(container, egress):
    """Official-CSV candidates carry clean=0 in candidates.tsv; recompute."""
    try:
        cur = docker_exec(container, ['cat', 'score.txt'], timeout=15).stdout.strip()
        if cur and int(float(cur)) > 0:
            return
        url = ('http://ip-api.com/json/' + egress +
               '?fields=status,isp,org,as,asname,type,mobile,proxy,hosting')
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=15) as resp:
            rec = json.loads(resp.read().decode('utf-8', 'ignore'))
        if rec.get('status') != 'success':
            return
        clean, _, _ = _assess_clean(rec)
        docker_exec(container, ['sh', '-c', "printf '%s\\n' '%d' > score.txt" % clean], timeout=15)
    except Exception:
        pass




def fetch_scam_score(ip):
    """Worker /api/scam (machine token) -> int score or None if unknown."""
    try:
        token = open(TOKEN_FILE).read().strip()
        req = urllib.request.Request(
            SCAM_URL + '?ip=' + urllib.parse.quote(ip),
            headers={'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36',
                     'X-API-Token': token})
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read().decode('utf-8', 'ignore').strip()
        m = re.fullmatch(r'score=(\d{1,3}|unknown)', body)
        if not m or m.group(1) == 'unknown':
            return None
        return min(100, int(m.group(1)))
    except Exception:
        return None


def check_self_scam(slotmap, state, egress_by_container, now):
    """Official fraud-score acceptance for self-use (phone) slots only.

    JP/KR main slots + 8 multi-region slots; Bemby slots are not checked.
    Egress score >= SCAM_MAX for SCAM_CONFIRM consecutive rounds triggers
    a strict re-pick in the bound country, honouring the 600s switch
    cooldown and rebind.lock. Unknown/failed lookups never count dirty.
    Returns True when a re-pick was attempted (one slot per round).
    """
    import urllib.parse  # noqa: F401  (used by fetch_scam_score)
    cache = state.setdefault('scam_cache', {})
    slots_state = state.setdefault('scam_slots', {})
    self_alloc = [slotmap['main'], slotmap['main_kr']] + slotmap['slots']
    for slot in self_alloc:
        label = slot.get('slot', 0)
        container = slot['container']
        ip = (egress_by_container.get(container) or '').strip()
        ss = slots_state.setdefault(container, {})
        if not re.fullmatch(r'\d{1,3}(\.\d{1,3}){3}', ip or ''):
            continue
        if ss.get('ip') != ip:
            ss.update({'ip': ip, 'dirty_count': 0})
        entry = cache.get(ip) or {}
        if now - int(entry.get('ts') or 0) < SCAM_CACHE_TTL:
            score = entry.get('score')
        else:
            score = fetch_scam_score(ip)
            cache[ip] = {'score': score, 'ts': now}
        ss['score'] = score
        ss['checked_ts'] = now
        if score is None:
            log(f"scam slot {label} {slot['country']} egress={ip} score=unknown (not dirty)")
            continue
        if score < SCAM_MAX:
            if ss.get('dirty_count'):
                log(f"scam slot {label} {slot['country']} egress={ip} score={score} clean, dirty count reset")
            ss['dirty_count'] = 0
            continue
        ss['dirty_count'] = int(ss.get('dirty_count') or 0) + 1
        log(f"scam slot {label} {slot['country']} egress={ip} score={score} "
            f">= {SCAM_MAX} dirty #{ss['dirty_count']}")
        if ss['dirty_count'] < SCAM_CONFIRM:
            continue
        lock_path = os.path.join(build_dir(container), 'data', 'rebind.lock')
        if os.path.exists(lock_path):
            log(f"scam slot {label} re-pick deferred: rebind in progress")
            continue
        try:
            last_pick = int(docker_exec(container, ['cat', 'last-pick-attempt.ts'],
                                        timeout=15).stdout.strip() or 0)
        except Exception:
            last_pick = 0
        if now - last_pick < SLOT_COOLDOWN:
            log(f"scam slot {label} re-pick held by {SLOT_COOLDOWN}s switch cooldown")
            continue
        # Exclude every egress plus all IPs already known scam-dirty, and
        # re-check the new egress immediately: a dirty replacement is not
        # accepted, keep picking (bounded) instead of waiting out cooldown.
        exclude = {x for c, x in egress_by_container.items() if x}
        exclude |= {k for k, v in cache.items()
                    if isinstance(v.get('score'), int) and v['score'] >= SCAM_MAX}
        ok, why, egress, new_score = False, 'not_attempted', '', None
        for attempt in range(1, 4):
            log(f"scam slot {label} {slot['country']} egress dirty (score={score}), "
                f"strict re-pick attempt {attempt}")
            try:
                os.makedirs(os.path.dirname(lock_path), exist_ok=True)
                open(lock_path, 'w').write(str(now) + '\n')
                apply_binding(slot, slot['country'], int(slot.get('offset') or 0), exclude)
                ok, why = refresh_and_pick(slot)
            except Exception as e:
                ok, why = False, type(e).__name__
            finally:
                try:
                    os.remove(lock_path)
                except OSError:
                    pass
            if not ok:
                break
            cst = container_state(container)
            egress = (cst.get('egress.txt') or '').strip()
            if egress:
                set_score_from_egress(container, egress)
                new_score = fetch_scam_score(egress)
                cache[egress] = {'score': new_score, 'ts': int(time.time())}
            log(f"scam slot {label} re-picked egress={egress or 'unknown'} scam={new_score}")
            if new_score is None or new_score < SCAM_MAX:
                break
            exclude.add(egress)
            score = new_score
        ss['dirty_count'] = 0
        ss['last_scam_pick_ts'] = int(time.time())
        ss.pop('ip', None)
        if not ok:
            log(f"scam slot {label} re-pick failed: {why}")
        atomic_json(STATE_FILE, state)
        return True
    # Prune stale cache entries.
    for ip in [k for k, v in cache.items() if now - int(v.get('ts') or 0) > 86400]:
        del cache[ip]
    return False


def diversity_rebalance(slotmap, state, cooldown, egress_by_container, states):
    """Proactively move one tail KR slot to an unused country.

    Runs at most every 600s, only while KR holds more than 4 slots.
    Strict verification; on failure the slot is rolled back to KR.
    Returns True if a rebalance was attempted.
    """
    now = int(time.time())
    if now - int(state.get('last_diversity_check_ts') or 0) < 600:
        return False
    kr_slots = [s for s in slotmap['slots'] if s['country'] == 'KR']
    if len(kr_slots) <= 4:
        return False
    state['last_diversity_check_ts'] = now
    atomic_json(STATE_FILE, state)
    try:
        pool = fetch_pool_with_fallback()
    except Exception as e:
        log(f'diversity pool fetch failed: {type(e).__name__}')
        return False
    occupied = {s['country'] for s in slotmap['slots']}
    slot = sorted(kr_slots, key=lambda a: a['slot'])[-1]
    exclude = {ip for c, ip in egress_by_container.items()
               if c != slot['container'] and ip}
    for other in slotmap['slots'] + (slotmap.get('bemby_slots') or []):
        if other is slot:
            continue
        cand = states[other['container']].get('candidate_ips') or []
        if cand:
            exclude.add(cand[int(other.get('offset') or 0) % len(cand)])
    usable = []
    for cc, rows in pool.items():
        if cc in ('JP', 'KR') or cc in occupied:
            continue
        if cooldown.get(cc, 0) > now:
            continue
        avail = [r for r in rows if r['ip'] not in exclude]
        if avail:
            hundred = sum(1 for r in avail if r['clean'] >= 100)
            avg = sum(r['clean'] for r in avail) / len(avail)
            usable.append(((-len(avail), -hundred, -avg, avail[0]['ping'], cc), cc, rows))
    if not usable:
        log('diversity check: no unused country candidate')
        return False
    usable.sort(key=lambda x: x[0])
    old_offset = int(slot.get('offset') or 0)
    for _, cc, rows in usable[:2]:
        offset = next((i for i, r in enumerate(rows) if r['ip'] not in exclude), 0)
        log(f"diversity rebind slot {slot['slot']}: KR->{cc} pool_depth={len(rows)}")
        slot['country'] = cc
        slot['offset'] = offset
        slot['state'] = 'rebinding'
        slot['note'] = 'diversity rebalance; previous KR'
        atomic_json(SLOT_MAP, slotmap)
        lock_path = os.path.join(build_dir(slot['container']), 'data', 'rebind.lock')
        try:
            os.makedirs(os.path.dirname(lock_path), exist_ok=True)
            open(lock_path, 'w').write(str(int(time.time())) + '\n')
            apply_binding(slot, cc, offset, exclude)
            ok, why = refresh_and_pick(slot)
        except Exception as e:
            ok, why = False, type(e).__name__
        finally:
            try:
                os.remove(lock_path)
            except OSError:
                pass
        if ok:
            cst = container_state(slot['container'])
            egress = (cst.get('egress.txt') or '').strip()
            exit_cc = (cst.get('exit_cc.txt') or '').strip()
            if exit_cc == cc and egress and egress not in exclude:
                set_score_from_egress(slot['container'], egress)
                slot['state'] = 'bound'
                ss = state['slots'].setdefault(str(slot['slot']), {})
                ss['last_rebind_ts'] = int(time.time())
                ss['missing_obs'] = 0
                ss.pop('missing_since', None)
                atomic_json(SLOT_MAP, slotmap)
                atomic_json(STATE_FILE, state)
                sync_sui_titles(slotmap)
                run_gen_sub()
                log(f"diversity slot {slot['slot']} rebound to {cc} verified")
                return True
            why = 'post_pick_verification_failed'
        log(f"diversity slot {slot['slot']} rebind to {cc} failed: {why}; rolling back KR")
        cooldown[cc] = int(time.time()) + COUNTRY_COOLDOWN
        atomic_json(STATE_FILE, state)
        # Roll back to KR and re-pick strictly.
        slot['country'] = 'KR'
        slot['offset'] = old_offset
        slot['state'] = 'rebinding'
        slot['note'] = f'diversity {cc} failed, rolled back KR'
        atomic_json(SLOT_MAP, slotmap)
        try:
            os.makedirs(os.path.dirname(lock_path), exist_ok=True)
            open(lock_path, 'w').write(str(int(time.time())) + '\n')
            apply_binding(slot, 'KR', old_offset, exclude)
            ok, why = refresh_and_pick(slot)
        except Exception as e:
            ok, why = False, type(e).__name__
        finally:
            try:
                os.remove(lock_path)
            except OSError:
                pass
        if ok:
            cst = container_state(slot['container'])
            egress = (cst.get('egress.txt') or '').strip()
            if (cst.get('exit_cc.txt') or '').strip() == 'KR' and egress and egress not in exclude:
                set_score_from_egress(slot['container'], egress)
                slot['state'] = 'bound'
                atomic_json(SLOT_MAP, slotmap)
                sync_sui_titles(slotmap)
                run_gen_sub()
                log(f"diversity slot {slot['slot']} KR rollback verified")
                return True
        slot['state'] = 'released_waiting'
        ss = state['slots'].setdefault(str(slot['slot']), {})
        ss['retry_release'] = True
        ss['next_retry_ts'] = int(time.time()) + SLOT_COOLDOWN
        atomic_json(SLOT_MAP, slotmap)
        atomic_json(STATE_FILE, state)
        sync_sui_titles(slotmap)
        run_gen_sub()
        log(f"diversity slot {slot['slot']} KR rollback failed: {why}")
        return True
    return True


def main():
    dry_run = '--dry-run' in sys.argv
    lock = open('/tmp/vpngate-coordinator.lock', 'w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return 0
    now = int(time.time())
    slotmap = load_json(SLOT_MAP, None)
    if not slotmap:
        log('slot-map unreadable')
        return 1
    state = load_json(STATE_FILE, {})
    state.setdefault('country_cooldown_until', {})
    state.setdefault('slots', {})
    cooldown = state['country_cooldown_until']
    # Drop expired cooldowns.
    for cc in [c for c, until in cooldown.items() if until <= now]:
        del cooldown[cc]

    bemby_slots = slotmap.get('bemby_slots') or []
    alloc = [slotmap['main'], slotmap['main_kr']] + slotmap['slots'] + bemby_slots
    states = {}
    for a in alloc:
        try:
            states[a['container']] = container_state(a['container'])
        except Exception as e:
            log(f"state read failed {a['container']}: {type(e).__name__}")
            states[a['container']] = {}

    # Keep exclusion lists current even without a rebind: every slot avoids
    # other slots' current egress IPs on its next strict pick.
    egress_by_container = {
        a['container']: (states[a['container']].get('egress.txt') or '').strip()
        for a in alloc
    }
    if not dry_run:
        for a in alloc:
            others = {ip for c, ip in egress_by_container.items()
                      if c != a['container'] and ip}
            data_dir = os.path.join(build_dir(a['container']), 'data')
            try:
                os.makedirs(data_dir, exist_ok=True)
                isp_cache = state.setdefault('egress_isp', {})
                unknown = [ip for ip in others if ip not in isp_cache]
                if unknown:
                    try:
                        req = urllib.request.Request(
                            'http://ip-api.com/batch?fields=query,isp',
                            data=json.dumps([{'query': ip} for ip in unknown]).encode(),
                            headers={'Content-Type': 'application/json',
                                     'User-Agent': 'VPNGateSub/2.1'})
                        with urllib.request.urlopen(req, timeout=15) as resp:
                            for rec in json.loads(resp.read().decode('utf-8', 'ignore')):
                                if rec and rec.get('query'):
                                    isp_cache[rec['query']] = rec.get('isp') or ''
                    except Exception:
                        pass
                files = {
                    'exclude-ips.txt': ''.join(ip + '\n' for ip in sorted(others)),
                    'exclude-isps.txt': ''.join(x + '\n' for x in sorted({isp_cache.get(ip, '') for ip in others} - {''})),
                    'exclude-subnets.txt': ''.join(x + '\n' for x in sorted({'.'.join(ip.split('.')[:3]) for ip in others})),
                }
                for fname, content in files.items():
                    p = os.path.join(data_dir, fname)
                    if not os.path.exists(p) or open(p).read() != content:
                        atomic_text(p, content)
                        os.chmod(p, 0o600)
            except OSError:
                pass

    release_slot = None
    release_reason = None
    for slot in slotmap['slots'] + bemby_slots:
        if slot.get('source') == 'vpnbook':
            continue  # fixed external server, no pool release/rebind
        key = str(slot['slot'])
        ss = state['slots'].setdefault(key, {})
        cst = states[slot['container']]
        pool = cst.get('pool-state.json') or {}
        rel = cst.get('release.json') or {}

        # Track vanished bound-country pool (valid Worker observations only).
        if (pool.get('valid_observation') and pool.get('cc') == slot['country']):
            if (pool.get('clean_count') or 0) == 0:
                if ss.get('last_pool_ts') != pool.get('ts'):
                    ss['last_pool_ts'] = pool.get('ts')
                    ss['missing_obs'] = int(ss.get('missing_obs') or 0) + 1
                    ss.setdefault('missing_since', pool.get('ts') or now)
            else:
                ss['missing_obs'] = 0
                ss.pop('missing_since', None)
                ss['last_pool_ts'] = pool.get('ts')

        trigger = None
        if ss.get('retry_release') and now >= int(ss.get('next_retry_ts') or 0):
            trigger = 'retry_after_cooldown'
            ss['pending_release_ts'] = now
        if trigger:
            pass
        elif rel and rel.get('cc') == slot['country'] and rel.get('ts', 0) > int(ss.get('last_release_processed_ts') or 0):
            trigger = rel.get('reason') or 'release'
            ss['pending_release_ts'] = rel.get('ts')
        elif (int(ss.get('missing_obs') or 0) >= GRACE_OBSERVATIONS
              and ss.get('missing_since')
              and now - int(ss['missing_since']) >= GRACE_SECONDS):
            trigger = 'pool_missing_grace_expired'
            ss['pending_release_ts'] = now

        if trigger and release_slot is None:
            # Slot switch cooldown, except a first release with no prior rebind.
            last_rebind = int(ss.get('last_rebind_ts') or 0)
            next_retry = int(ss.get('next_retry_ts') or 0)
            if now < next_retry or (last_rebind and now - last_rebind < SLOT_COOLDOWN):
                log(f"slot {slot['slot']} {slot['country']} release {trigger} held by slot cooldown")
            else:
                release_slot, release_reason = slot, trigger
        # Continue scanning so missing-pool tracking stays current for all.


    if not release_slot and not dry_run:
        sync_sui_titles(slotmap)
        # Global egress dedup repair: same-country slots can converge after
        # restarts.  Re-pick one duplicate slot in its bound country with all
        # other egresses excluded; do not release the country for this.
        by_egress = collections.defaultdict(list)
        for a in alloc:
            ip = egress_by_container.get(a['container']) or ''
            if ip:
                by_egress[ip].append(a)
        dup_slots = []
        for ip, group in by_egress.items():
            if len(group) > 1:
                dup_slots.extend([a for a in group if a in slotmap['slots'] + bemby_slots and a.get('source') != 'vpnbook'])
        if dup_slots:
            slot = sorted(dup_slots, key=lambda a: a['slot'])[-1]
            ss = state['slots'].setdefault(str(slot['slot']), {})
            if now - int(ss.get('last_duplicate_repair_ts') or 0) >= SLOT_COOLDOWN:
                ss['last_duplicate_repair_ts'] = now
                atomic_json(STATE_FILE, state)
                exclude = {ip for c, ip in egress_by_container.items()
                           if c != slot['container'] and ip}
                for other in [slotmap['main_kr']] + slotmap['slots'] + bemby_slots:
                    if other is slot:
                        continue
                    cand = states[other['container']].get('candidate_ips') or []
                    if cand:
                        exclude.add(cand[int(other.get('offset') or 0) % len(cand)])
                log(f"slot {slot['slot']} duplicate egress repair in {slot['country']}")
                lock_path = os.path.join(build_dir(slot['container']), 'data', 'rebind.lock')
                try:
                    os.makedirs(os.path.dirname(lock_path), exist_ok=True)
                    open(lock_path, 'w').write(str(now) + '\n')
                    apply_binding(slot, slot['country'], int(slot.get('offset') or 0), exclude)
                    ok, why = refresh_and_pick(slot)
                except Exception as e:
                    ok, why = False, type(e).__name__
                finally:
                    try:
                        os.remove(lock_path)
                    except OSError:
                        pass
                if ok:
                    cst = container_state(slot['container'])
                    egress = (cst.get('egress.txt') or '').strip()
                    others = {ip for c, ip in egress_by_container.items()
                              if c != slot['container'] and ip}
                    if egress and egress not in others and (cst.get('exit_cc.txt') or '').strip() == slot['country']:
                        set_score_from_egress(slot['container'], egress)
                        ss['last_rebind_ts'] = int(time.time())
                        atomic_json(STATE_FILE, state)
                        sync_sui_titles(slotmap)
                        run_gen_sub()
                        log(f"slot {slot['slot']} duplicate egress repaired")
                        return 0
                    why = 'post_pick_verification_failed'
                log(f"slot {slot['slot']} duplicate egress repair failed: {why}")
                return 0
    if not release_slot:
        if not dry_run:
            # Self-use (phone) slots follow official sticky binding:
            # no proactive diversity rebalance; a slot only changes
            # country after release. Bemby slots are unaffected.
            # Official fraud-score acceptance runs here each round.
            try:
                check_self_scam(slotmap, state, egress_by_container, now)
            except Exception as e:
                log(f'scam check failed: {type(e).__name__}')
            atomic_json(STATE_FILE, state)
            sync_sui_titles(slotmap)
            run_gen_sub()
        return 0

    slot = release_slot
    key = str(slot['slot'])
    ss = state['slots'][key]
    old_cc = slot['country']
    log(f"slot {slot['slot']} release {old_cc}: {release_reason}")
    if dry_run:
        print(json.dumps({'dry_run_release': slot['slot'], 'country': old_cc,
                          'reason': release_reason}, ensure_ascii=False))
        return 0

    ss['last_release_processed_ts'] = int(ss.get('pending_release_ts') or now)
    cooldown[old_cc] = now + COUNTRY_COOLDOWN
    atomic_json(STATE_FILE, state)

    try:
        pool = fetch_pool_with_fallback()
    except Exception as e:
        log(f'pool fetch failed: {type(e).__name__}')
        ss['retry_release'] = True
        ss['next_retry_ts'] = now + 60
        atomic_json(STATE_FILE, state)
        return 1

    attempted = []
    is_bemby = slot in bemby_slots
    group = bemby_slots if is_bemby else slotmap['slots']
    for attempt in range(MAX_ATTEMPTS_PER_RELEASE):
        occupied = {s['country'] for s in group if s is not slot}
        counts = collections.Counter(s['country'] for s in alloc if s is not slot and 'country' in s)
        exclude = {ip for c, ip in egress_by_container.items()
                   if c != slot['container'] and ip}
        # Also avoid other slots' first-choice candidates where known.
        for s in [slotmap['main_kr']] + slotmap['slots'] + bemby_slots:
            if s is slot:
                continue
            cand = states[s['container']].get('candidate_ips') or []
            off = int(s.get('offset') or 0)
            if cand:
                exclude.add(cand[off % len(cand)])
        choice = choose_replacement(pool, occupied, cooldown, int(time.time()),
                                     exclude, counts,
                                     allow_jp=is_bemby,
                                     depth_first=is_bemby,
                                     allow_fallback=is_bemby)
        if not choice:
            break
        cc, offset, duplicate = choice
        if not is_bemby and cc == 'JP':  # self multi-region must never bind JP (official)
            log(f"slot {slot['slot']} rebind blocked: JP excluded for self multi-region")
            break
        attempted.append(cc)
        log(f"slot {slot['slot']} rebind attempt {attempt+1}: {old_cc}->{cc} "
            f"offset={offset} duplicate={duplicate} pool_depth={len(pool.get(cc) or [])}")
        slot['country'] = cc
        slot['offset'] = offset
        slot['state'] = 'rebinding'
        slot['note'] = f'official-release {release_reason}; previous {old_cc}'
        atomic_json(SLOT_MAP, slotmap)
        lock_path = os.path.join(build_dir(slot['container']), 'data', 'rebind.lock')
        try:
            os.makedirs(os.path.dirname(lock_path), exist_ok=True)
            open(lock_path, 'w').write(str(int(time.time())) + '\n')
            apply_binding(slot, cc, offset, exclude)
            ok, why = refresh_and_pick(slot)
        except Exception as e:
            ok, why = False, type(e).__name__
        finally:
            try:
                os.remove(lock_path)
            except OSError:
                pass
        if ok:
            cst = container_state(slot['container'])
            egress = (cst.get('egress.txt') or '').strip()
            exit_cc = (cst.get('exit_cc.txt') or '').strip()
            others = {ip for c, ip in egress_by_container.items()
                      if c != slot['container'] and ip}
            if exit_cc != cc or not egress or egress in others:
                ok, why = False, 'post_pick_verification_failed'
            else:
                set_score_from_egress(slot['container'], egress)
                slot['state'] = 'bound'
                ss['last_rebind_ts'] = int(time.time())
                ss['missing_obs'] = 0
                ss.pop('missing_since', None)
                ss.pop('next_retry_ts', None)
                ss.pop('retry_release', None)
                atomic_json(SLOT_MAP, slotmap)
                atomic_json(STATE_FILE, state)
                sync_sui_titles(slotmap)
                run_gen_sub()
                log(f"slot {slot['slot']} rebound to {cc} verified")
                return 0
        log(f"slot {slot['slot']} rebind to {cc} failed: {why}")
        cooldown[cc] = int(time.time()) + COUNTRY_COOLDOWN
        atomic_json(STATE_FILE, state)
        # Refresh egress map before another attempt.
        egress_by_container[slot['container']] = ''

    slot['state'] = 'released_waiting'
    ss['next_retry_ts'] = int(time.time()) + SLOT_COOLDOWN
    # Force a fresh release trigger after cooldown even though the container
    # release file was consumed.
    ss['retry_release'] = True
    atomic_json(SLOT_MAP, slotmap)
    atomic_json(STATE_FILE, state)
    sync_sui_titles(slotmap)
    run_gen_sub()
    log(f"slot {slot['slot']} no replacement accepted (attempted={attempted}); retry after {SLOT_COOLDOWN}s")
    return 0


if __name__ == '__main__':
    sys.exit(main())
