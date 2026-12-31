#!/usr/bin/env python3
"""Host coordinator for the 20 multi-region slots.

Fixed policy (same for every deployment):
- Exactly 20 slots, all multi-region, no main slot; Japan is an
  ordinary country.  One country holds at most 9 slots; replacement
  prefers an unused country (diversity first), then the least-filled
  occupied country under the cap.
- Strict 100 only: candidates, picks, health and the subscription all
  require clean == 100 with proxy=false and hosting=false, measured
  egress country == bound country.  Missing/abnormal scores fail
  closed; there is no lower-score fallback tier.
- Release/rebind: a vanished bound country gets a 2-observation and
  1800s grace; whole-pool strict-pick failure writes release.json;
  switch cooldown 600s, released-country cooldown 1800s.
- Fraud score: all 20 slots are checked via /api/scam; two
  consecutive rounds >= 25 re-pick in the bound country.
- s-ui: exactly the 20 slot outbounds are registered (matched by WS
  path, extras deleted, title order synced, options written as BLOB).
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

BASE = os.environ.get('VPNGATE_CLEAN_BASE', '/opt/vpngate-clean')
HOST_SLOTS = os.environ.get('VPNGATE_HOST_SLOTS', '/opt/vpngate-host/slots')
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
SUI_DB = os.environ.get('SUI_DB', '/usr/local/s-ui/db/s-ui.db')
SLOT_COUNT = int(os.environ.get('VPNGATE_SLOT_COUNT', '20'))
# Default JP/KR each at most 8 of 20; override per deployment.
MAX_PER_COUNTRY = int(os.environ.get('VPNGATE_MAX_PER_COUNTRY', '8'))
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
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f:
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
        cc = open(os.path.join(slot_dir(a), 'exit_cc.txt')).read().strip().upper()
        if len(cc) == 2 and cc.isalpha():
            return cc
    except Exception:
        pass
    return a['country']


def sui_entries(slotmap):
    """(position, title) pairs in display order: grouped by measured
    egress country (largest group first), numbered within a country.
    Position indexes slotmap['slots'] / slots.json['slots'] alike."""
    alloc = slotmap['slots']
    ccs = [measured_cc(a) for a in alloc]
    counts = collections.Counter(ccs)
    order = sorted(range(len(alloc)),
                   key=lambda i: (-counts[ccs[i]], ccs[i], alloc[i].get('slot', i)))
    seen = collections.Counter()
    entries = []
    for i in order:
        cc = ccs[i]
        seen[cc] += 1
        flag, zh = flag_name(cc)
        suffix = str(seen[cc]) if counts[cc] > 1 else ''
        entries.append((i, f'{flag}{zh}家宽{suffix}'))
    return entries


def sui_titles(slotmap):
    return [title for _, title in sui_entries(slotmap)]


def _outbound_path(options):
    try:
        if isinstance(options, (bytes, bytearray)):
            options = options.decode('utf-8', 'ignore')
        return (json.loads(options).get('transport') or {}).get('path')
    except Exception:
        return None


def _options_for_slot(template, cred, server):
    """Options JSON for one slot: clone a template outbound when one
    exists (preserving panel-specific fields), else build the standard
    VLESS+WS shape.  uuid/path/server/host always come from the slot."""
    opts = None
    if template:
        try:
            if isinstance(template, (bytes, bytearray)):
                template = template.decode('utf-8', 'ignore')
            opts = json.loads(template)
        except Exception:
            opts = None
    if not isinstance(opts, dict):
        opts = {'server': server, 'server_port': 443, 'uuid': cred['uuid'],
                'tls': {'enabled': True, 'server_name': server,
                        'utls': {'enabled': True, 'fingerprint': 'chrome'}},
                'transport': {'type': 'ws', 'path': cred['path'],
                              'headers': {'Host': server}}}
        return json.dumps(opts, ensure_ascii=False)
    opts['server'] = server
    opts['server_port'] = 443
    opts['uuid'] = cred['uuid']
    tls = opts.get('tls') if isinstance(opts.get('tls'), dict) else {}
    tls['enabled'] = True
    tls['server_name'] = server
    opts['tls'] = tls
    transport = opts.get('transport') if isinstance(opts.get('transport'), dict) else {}
    transport['type'] = 'ws'
    transport['path'] = cred['path']
    headers = transport.get('headers') if isinstance(transport.get('headers'), dict) else {}
    headers['Host'] = server
    transport['headers'] = headers
    opts['transport'] = transport
    return json.dumps(opts, ensure_ascii=False)


def sync_sui_titles(slotmap, restart=True):
    """Register exactly the 20 slot outbounds in s-ui.

    Matched by WS path: missing slots are inserted, extra/duplicate
    outbounds deleted, then titles and options are rewritten in display
    order over the surviving row ids.  options is written as BLOB.
    Returns True when the database changed (and s-ui restarted ok)."""
    entries = sui_entries(slotmap)
    creds = load_json(SLOTS_JSON, {}).get('slots') or []
    if len(creds) != SLOT_COUNT or len(entries) != SLOT_COUNT:
        log('s-ui sync skipped: expected %d slots' % SLOT_COUNT)
        return False
    cred_by_slot = {c.get('slot'): c for c in creds}
    desired = []
    for pos, title in entries:
        alloc = slotmap['slots'][pos]
        cred = cred_by_slot.get(alloc.get('slot'))
        if cred is None or not cred.get('path') or not cred.get('uuid'):
            log('s-ui sync skipped: credential missing for slot %s' % alloc.get('slot'))
            return False
        server = cred.get('server') or os.environ.get('SUB_SERVER', 'argo.example.com')
        desired.append((cred['path'], title, cred, server))
    if len({d[0] for d in desired}) != SLOT_COUNT:
        log('s-ui sync skipped: duplicate WS paths')
        return False
    con = sqlite3.connect(SUI_DB, timeout=15)
    try:
        rows = con.execute('select id,tag,options from outbounds order by id').fetchall()
        by_path = {}
        extra_ids = []
        for oid, tag, options in rows:
            path = _outbound_path(options)
            if path in {d[0] for d in desired} and path not in by_path:
                by_path[path] = (oid, options)
            else:
                extra_ids.append(oid)
        template = next((options for _, options in by_path.values()), None)
        changed = bool(extra_ids)
        for oid in extra_ids:
            con.execute('delete from outbounds where id=?', (oid,))
        for path, title, cred, server in desired:
            if path not in by_path:
                opts = _options_for_slot(template, cred, server)
                cur = con.execute(
                    'insert into outbounds(tag,options) values(?,?)',
                    (f'__vpngate_tmp_new_{cred.get("slot")}', sqlite3.Binary(opts.encode())))
                by_path[path] = (cur.lastrowid, opts)
                changed = True
        ids = sorted(oid for oid, _ in by_path.values())
        assert len(ids) == SLOT_COUNT
        want = []
        for (path, title, cred, server), oid in zip(desired, ids):
            opts = _options_for_slot(by_path[path][1], cred, server)
            want.append((title, opts, oid))
        current = {oid: (tag, options) for oid, tag, options in
                   con.execute('select id,tag,options from outbounds').fetchall()}
        updates = []
        for title, opts, oid in want:
            tag, options = current[oid]
            cur_opts = options.decode('utf-8', 'ignore') if isinstance(
                options, (bytes, bytearray)) else options
            if tag != title or cur_opts != opts or not isinstance(options, (bytes, bytearray)):
                updates.append((title, opts, oid))
        if updates:
            changed = True
            # outbounds.tag is UNIQUE; move via temporary tags first.
            con.executemany('update outbounds set tag=? where id=?',
                            [(f'__vpngate_tmp_{oid}', oid) for _, _, oid in updates])
            con.executemany('update outbounds set tag=?,options=? where id=?',
                            [(t, sqlite3.Binary(o.encode()), oid) for t, o, oid in updates])
        con.commit()
    except Exception as e:
        con.rollback()
        log(f's-ui sync failed: {type(e).__name__}: {e}')
        return False
    finally:
        con.close()
    if not changed:
        return False
    log('s-ui outbounds synced: exactly %d registered' % SLOT_COUNT)
    if restart:
        r = subprocess.run(['systemctl', 'restart', 's-ui'], capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            log('s-ui restart after sync failed')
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


def slot_state(slot):
    files = ['pool-state.json', 'release.json', 'health-state.json',
             'egress.txt', 'exit_cc.txt', 'score.txt', 'candidates.tsv']
    d = slot_dir(slot)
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


def _strict_row(cc, ip, clean, proxy, hosting, speed):
    """Strict-100 eligibility, identical in every stage.  Types are
    checked: a missing/abnormal score or unknown proxy/hosting fails."""
    if not cc or len(cc) != 2 or not cc.isalpha() or not ip:
        return False
    if isinstance(clean, bool) or not isinstance(clean, (int, float)):
        return False
    if clean != 100 or proxy is not False or hosting is not False:
        return False
    if isinstance(speed, bool) or not isinstance(speed, (int, float)):
        return False
    return speed >= MIN_SPEED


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
    for srv in data.get('servers') or []:
        cc = (srv.get('countryShort') or '').upper()
        q = srv.get('quality') if isinstance(srv.get('quality'), dict) else {}
        ip = srv.get('ip') or ''
        if ip in seen:
            continue
        if not _strict_row(cc, ip, q.get('clean'), q.get('proxy'),
                           q.get('hosting'), srv.get('speed')):
            continue
        try:
            cfg = base64.b64decode(''.join((srv.get('configDataBase64') or '').split())).decode('utf-8', 'ignore')
        except Exception:
            continue
        if '<ca>' not in cfg or not ovpn_tcp(cfg):
            continue
        seen.add(ip)
        ping = srv.get('ping') or 99999
        pool[cc].append({
            'ip': ip, 'cc': cc, 'clean': 100, 'risk': 0,
            'score': srv.get('score') or 0, 'ping': ping if ping > 0 else 99999,
            'speed': srv.get('speed'), 'proxy': False, 'hosting': False,
            'isp': q.get('isp') or '', 'uptime': srv.get('uptime') or 0,
        })
    for cc in pool:
        pool[cc].sort(key=lambda r: (-min((r['uptime'] or 0) / 86400000.0, 90), r['ping'], -r['speed']))
    return dict(pool)


def _assess_clean(r):
    if not isinstance(r.get('proxy'), bool) or not isinstance(r.get('hosting'), bool) \
            or not isinstance(r.get('mobile'), bool):
        return None, None, None
    proxy = r['proxy']
    hosting = r['hosting']
    mobile = r['mobile']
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

    Same strict-100 eligibility as the Worker pool; rows without a
    usable ip-api record, or whose ip-api country differs from the CSV
    country, are dropped (fail-closed).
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
        if not q or (q.get('countryCode') or '').upper() != row['cc']:
            continue
        clean, proxy, hosting = _assess_clean(q)
        if not _strict_row(row['cc'], row['ip'], clean, proxy, hosting, row['speed']):
            continue
        seen.add(row['ip'])
        row.update({'clean': 100, 'risk': 0, 'proxy': False, 'hosting': False, 'isp': q.get('isp') or '', 'uptime': 0})
        pool[row['cc']].append(row)
    for cc in pool:
        pool[cc].sort(key=lambda x: (-x['score'], x['ping'], -x['speed']))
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


def choose_replacement(pool, counts, cooldown_until, now, exclude_ips):
    """Return (cc, offset) or None.  Pure function for tests.

    Diversity first: an unused country beats any occupied one; among
    occupied countries the least-filled wins.  A country at the
    MAX_PER_COUNTRY cap is never chosen.  Japan is ordinary.  Only
    strict-100 rows count, rechecked here as defence in depth."""
    counts = counts or {}
    usable = {}
    for cc, rows in pool.items():
        if cooldown_until.get(cc, 0) > now:
            continue
        if counts.get(cc, 0) >= MAX_PER_COUNTRY:
            continue
        avail = [r for r in rows
                 if r['ip'] not in exclude_ips
                 and _strict_row(cc, r.get('ip'), r.get('clean'),
                                 r.get('proxy'), r.get('hosting'),
                                 r.get('speed'))]
        if avail:
            usable[cc] = (rows, avail)
    if not usable:
        return None

    def country_key(cc):
        rows, avail = usable[cc]
        return (0 if counts.get(cc, 0) == 0 else 1,
                counts.get(cc, 0),
                -len(avail),
                avail[0]['ping'],
                cc)

    cc = sorted(usable, key=country_key)[0]
    rows, avail = usable[cc]
    # Stagger same-country slots through the eligible ranked pool;
    # offset is the index into the full ranked rows (candidate pool).
    start = counts.get(cc, 0) % len(avail)
    chosen = avail[start]
    return cc, rows.index(chosen)


def slot_dir(slot):
    """Slot working directory; slot ids may be sparse after migration."""
    idx = slot.get('slot') if isinstance(slot, dict) else slot
    return os.path.join(HOST_SLOTS, str(idx))


def build_dir(slot):
    return slot_dir(slot)


def set_env_value(path, key, value):
    try:
        lines = open(path).read().splitlines()
    except OSError:
        lines = []
    out, done = [], False
    for ln in lines:
        if ln.startswith(key + '='):
            if value is not None:
                out.append(f'{key}={value}')
                done = True
        else:
            out.append(ln)
    if not done and value is not None:
        out.append(f'{key}={value}')
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        f.write('\n'.join(out) + '\n')
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def slot_exec(slot, args, timeout=120):
    d = slot_dir(slot)
    env = dict(os.environ, VPNGATE_DIR=d, SLOT_INDEX=str(slot.get('slot')))
    return subprocess.run(args, cwd=d, env=env,
                          capture_output=True, text=True, timeout=timeout)



def apply_binding(slot, cc, offset, exclude_ips):
    bdir = build_dir(slot)
    env_path = os.path.join(bdir, 'vpngate.env')
    set_env_value(env_path, 'VPNGATE_CC', cc)
    set_env_value(env_path, 'SLOT_OFFSET', str(offset))
    # Drop any legacy fallback-tier switch: strict 100 has no fallback.
    try:
        lines = open(env_path).read().splitlines()
        kept = [ln for ln in lines
                if not ln.split('=', 1)[0].strip().endswith('_FALLBACK')]
        if kept != lines:
            tmp = env_path + '.tmp'
            with open(tmp, 'w') as f:
                f.write('\n'.join(kept) + '\n')
            os.chmod(tmp, 0o600)
            os.replace(tmp, env_path)
    except OSError:
        pass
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
    r = slot_exec(slot, ['python3', 'bestip_refresh.py'], timeout=420)
    if r.returncode != 0:
        return False, 'refresh_failed'
    st = slot_state(slot)
    pool = st.get('pool-state.json') or {}
    if pool.get('valid_observation') and (pool.get('clean_count') or 0) == 0:
        return False, 'clean_pool_empty_on_refresh'
    d = slot_dir(slot)
    r = subprocess.run(['bash', 'pick_strict.sh'], cwd=d,
                       env=dict(os.environ, VPNGATE_DIR=d,
                                SLOT_INDEX=str(slot.get('slot')),
                                VPNGATE_COORDINATOR_PICK='1'),
                       capture_output=True, text=True, timeout=1200)
    return r.returncode == 0, ('picked' if r.returncode == 0 else 'whole_pool_failed')


def verify_picked(slot, cc, other_egresses):
    """Post-pick acceptance, same strict口径: measured exit country is
    the bound country, score.txt is exactly 100 (written only by the
    strict pick / health verification), egress is new and unique."""
    cst = slot_state(slot)
    egress = (cst.get('egress.txt') or '').strip()
    if not re.fullmatch(r'\d{1,3}(\.\d{1,3}){3}', egress or ''):
        return False, ''
    if (cst.get('exit_cc.txt') or '').strip().upper() != cc:
        return False, egress
    if (cst.get('score.txt') or '').strip() != '100':
        return False, egress
    if egress in other_egresses:
        return False, egress
    return True, egress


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


def check_scam(slotmap, state, egress_by_slot, now):
    """Fraud-score acceptance for all 20 slots.

    Egress score >= SCAM_MAX for SCAM_CONFIRM consecutive rounds
    triggers a strict re-pick in the bound country, honouring the 600s
    switch cooldown and rebind.lock.  Unknown/failed lookups never
    count dirty.  Returns True when a re-pick was attempted (one slot
    per round)."""
    cache = state.setdefault('scam_cache', {})
    slots_state = state.setdefault('scam_slots', {})
    for slot in slotmap['slots']:
        label = slot.get('slot')
        ip = (egress_by_slot.get(label) or '').strip()
        ss = slots_state.setdefault(str(label), {})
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
        lock_path = os.path.join(build_dir(slot), 'data', 'rebind.lock')
        if os.path.exists(lock_path):
            log(f"scam slot {label} re-pick deferred: rebind in progress")
            continue
        try:
            last_pick = int(slot_exec(slot, ['cat', 'last-pick-attempt.ts'],
                                      timeout=15).stdout.strip() or 0)
        except Exception:
            last_pick = 0
        if now - last_pick < SLOT_COOLDOWN:
            log(f"scam slot {label} re-pick held by {SLOT_COOLDOWN}s switch cooldown")
            continue
        exclude = {x for x in egress_by_slot.values() if x}
        exclude |= {k for k, v in cache.items()
                    if isinstance(v.get('score'), (int, float))
                    and not isinstance(v.get('score'), bool)
                    and v['score'] >= SCAM_MAX
                    and now - int(v.get('ts') or 0) < SCAM_CACHE_TTL}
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
            others = {x for k, x in egress_by_slot.items() if k != label and x}
            verified, egress = verify_picked(slot, slot['country'], others)
            if not verified:
                if egress:
                    exclude.add(egress)
                ok, why = False, 'post_pick_verification_failed'
                break
            new_score = fetch_scam_score(egress)
            cache[egress] = {'score': new_score, 'ts': int(time.time())}
            log(f"scam slot {label} re-picked egress={egress} scam={new_score}")
            if new_score is None or new_score < SCAM_MAX:
                break
            exclude.add(egress)
            score = new_score
        ss['dirty_count'] = 0
        ss['last_scam_pick_ts'] = int(time.time())
        ss.pop('ip', None)
        if not ok:
            log(f"scam slot {label} re-pick failed: {why}")
        for stale in [k for k, v in cache.items()
                      if now - int(v.get('ts') or 0) > 86400]:
            del cache[stale]
        atomic_json(STATE_FILE, state)
        sync_sui_titles(slotmap)
        run_gen_sub()
        return True
    for ip in [k for k, v in cache.items() if now - int(v.get('ts') or 0) > 86400]:
        del cache[ip]
    return False


def _rebind_slot(slotmap, state, slot, cc, offset, exclude, note):
    """Apply a binding and strict-pick; returns (ok, why, egress)."""
    lock_path = os.path.join(build_dir(slot), 'data', 'rebind.lock')
    slot['country'] = cc
    slot['offset'] = offset
    slot['state'] = 'rebinding'
    slot['note'] = note
    atomic_json(SLOT_MAP, slotmap)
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
    if not ok:
        return False, why, ''
    others = exclude  # caller passes other egresses + first choices
    verified, egress = verify_picked(slot, cc, set())
    if not verified or egress in others:
        return False, 'post_pick_verification_failed', ''
    slot['state'] = 'bound'
    atomic_json(SLOT_MAP, slotmap)
    return True, 'verified', egress


def diversity_rebalance(slotmap, state, cooldown, egress_by_slot, states):
    """Enforce the per-country cap and diversity, one slot per round.

    Triggers when a country exceeds MAX_PER_COUNTRY, or when an unused
    country has a usable strict pool while another country holds at
    least 4 slots.  Runs at most every 600s; failure rolls the slot
    back to its previous country with a strict re-pick."""
    now = int(time.time())
    if now - int(state.get('last_diversity_check_ts') or 0) < 600:
        return False
    counts = collections.Counter(s['country'] for s in slotmap['slots'])
    over = [cc for cc, n in counts.items() if n > MAX_PER_COUNTRY]
    if not over and max(counts.values(), default=0) < 4:
        return False
    state['last_diversity_check_ts'] = now
    atomic_json(STATE_FILE, state)
    try:
        pool = fetch_pool_with_fallback()
    except Exception as e:
        log(f'diversity pool fetch failed: {type(e).__name__}')
        return False
    # Candidate source country: most over-full first.
    source_cc = sorted(counts, key=lambda c: (-counts[c], c))[0]
    if not over:
        # Only rebalance for diversity if an unused country is usable.
        unused = [cc for cc in pool if counts.get(cc, 0) == 0
                  and cooldown.get(cc, 0) <= now and len(pool[cc]) >= 2]
        if not unused:
            return False
    # Main slots are pinned to their country; never diversity-moved.
    movable = [s for s in slotmap['slots']
               if s['country'] == source_cc and not s.get('main')]
    if not movable:
        return False
    slot = sorted(movable, key=lambda a: a['slot'])[-1]
    exclude = {ip for k, ip in egress_by_slot.items() if k != slot['slot'] and ip}
    for other in slotmap['slots']:
        if other is slot:
            continue
        cand = states[other['slot']].get('candidate_ips') or []
        if cand:
            exclude.add(cand[int(other.get('offset') or 0) % len(cand)])
    counts_without = collections.Counter(
        s['country'] for s in slotmap['slots'] if s is not slot)
    old_cc, old_offset = slot['country'], int(slot.get('offset') or 0)
    tried = []
    for _ in range(2):
        choice = choose_replacement(pool, counts_without, cooldown,
                                    int(time.time()), exclude)
        if not choice:
            break
        cc, offset = choice
        if cc == old_cc:
            break
        tried.append(cc)
        log(f"diversity rebind slot {slot['slot']}: {old_cc}->{cc} "
            f"pool_depth={len(pool.get(cc) or [])}")
        ok, why, egress = _rebind_slot(
            slotmap, state, slot, cc, offset, exclude,
            f'diversity rebalance; previous {old_cc}')
        if ok:
            ss = state['slots'].setdefault(str(slot['slot']), {})
            ss['last_rebind_ts'] = int(time.time())
            ss['missing_obs'] = 0
            ss.pop('missing_since', None)
            atomic_json(STATE_FILE, state)
            sync_sui_titles(slotmap)
            run_gen_sub()
            log(f"diversity slot {slot['slot']} rebound to {cc} verified")
            return True
        log(f"diversity slot {slot['slot']} rebind to {cc} failed: {why}")
        cooldown[cc] = int(time.time()) + COUNTRY_COOLDOWN
        atomic_json(STATE_FILE, state)
    if not tried:
        return False
    # Roll back to the previous country and re-pick strictly.
    ok, why, egress = _rebind_slot(
        slotmap, state, slot, old_cc, old_offset, exclude,
        f'diversity {tried} failed, rolled back {old_cc}')
    if ok:
        sync_sui_titles(slotmap)
        run_gen_sub()
        log(f"diversity slot {slot['slot']} {old_cc} rollback verified")
        return True
    slot['state'] = 'released_waiting'
    ss = state['slots'].setdefault(str(slot['slot']), {})
    ss['retry_release'] = True
    ss['next_retry_ts'] = int(time.time()) + SLOT_COOLDOWN
    atomic_json(SLOT_MAP, slotmap)
    atomic_json(STATE_FILE, state)
    sync_sui_titles(slotmap)
    run_gen_sub()
    log(f"diversity slot {slot['slot']} {old_cc} rollback failed: {why}")
    return True


def validate_slotmap(slotmap):
    slots = (slotmap or {}).get('slots')
    if not isinstance(slots, list) or len(slots) != SLOT_COUNT:
        return False
    ids = [s.get('slot') for s in slots]
    if len(set(ids)) != SLOT_COUNT or any(
            not isinstance(i, int) or isinstance(i, bool) or i < 0 for i in ids):
        return False
    for s in slots:
        cc = s.get('country') or ''
        if len(cc) != 2 or not cc.isalpha() or cc != cc.upper():
            return False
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
    if not validate_slotmap(slotmap):
        log('slot-map invalid: expected exactly %d slots with unique ids '
            'and bound countries' % SLOT_COUNT)
        return 1
    alloc = slotmap['slots']
    state = load_json(STATE_FILE, {})
    state.setdefault('country_cooldown_until', {})
    state.setdefault('slots', {})
    cooldown = state['country_cooldown_until']
    for cc in [c for c, until in cooldown.items() if until <= now]:
        del cooldown[cc]

    states = {}
    for a in alloc:
        try:
            states[a['slot']] = slot_state(a)
        except Exception as e:
            log(f"state read failed slot {a['slot']}: {type(e).__name__}")
            states[a['slot']] = {}

    egress_by_slot = {
        a['slot']: (states[a['slot']].get('egress.txt') or '').strip()
        for a in alloc
    }
    if not dry_run:
        for a in alloc:
            others = {ip for k, ip in egress_by_slot.items()
                      if k != a['slot'] and ip}
            data_dir = os.path.join(build_dir(a), 'data')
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
    for slot in alloc:
        key = str(slot['slot'])
        ss = state['slots'].setdefault(key, {})
        cst = states[slot['slot']]
        pool = cst.get('pool-state.json') or {}
        rel = cst.get('release.json') or {}
        if pool.get('valid_observation') and pool.get('cc') == slot['country']:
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
        elif rel and rel.get('cc') == slot['country'] and rel.get('ts', 0) > int(ss.get('last_release_processed_ts') or 0):
            trigger = rel.get('reason') or 'release'
            ss['pending_release_ts'] = rel.get('ts')
        elif (int(ss.get('missing_obs') or 0) >= GRACE_OBSERVATIONS
              and ss.get('missing_since')
              and now - int(ss['missing_since']) >= GRACE_SECONDS):
            trigger = 'pool_missing_grace_expired'
            ss['pending_release_ts'] = now
        if trigger and release_slot is None:
            last_rebind = int(ss.get('last_rebind_ts') or 0)
            next_retry = int(ss.get('next_retry_ts') or 0)
            if now < next_retry or (last_rebind and now - last_rebind < SLOT_COOLDOWN):
                log(f"slot {slot['slot']} {slot['country']} release {trigger} held by slot cooldown")
            else:
                release_slot, release_reason = slot, trigger

    if not release_slot and not dry_run:
        sync_sui_titles(slotmap)
        # Global egress dedup repair: same-country slots can converge
        # after restarts; re-pick one duplicate in its bound country.
        by_egress = collections.defaultdict(list)
        for a in alloc:
            ip = egress_by_slot.get(a['slot']) or ''
            if ip:
                by_egress[ip].append(a)
        dup_slots = []
        for ip, group in by_egress.items():
            if len(group) > 1:
                dup_slots.extend(group)
        if dup_slots:
            slot = sorted(dup_slots, key=lambda a: a['slot'])[-1]
            ss = state['slots'].setdefault(str(slot['slot']), {})
            if now - int(ss.get('last_duplicate_repair_ts') or 0) >= SLOT_COOLDOWN:
                ss['last_duplicate_repair_ts'] = now
                atomic_json(STATE_FILE, state)
                exclude = {ip for k, ip in egress_by_slot.items()
                           if k != slot['slot'] and ip}
                for other in alloc:
                    if other is slot:
                        continue
                    cand = states[other['slot']].get('candidate_ips') or []
                    if cand:
                        exclude.add(cand[int(other.get('offset') or 0) % len(cand)])
                log(f"slot {slot['slot']} duplicate egress repair in {slot['country']}")
                ok, why, egress = _rebind_slot(
                    slotmap, state, slot, slot['country'],
                    int(slot.get('offset') or 0), exclude,
                    'duplicate egress repair')
                if ok:
                    ss['last_rebind_ts'] = int(time.time())
                    atomic_json(STATE_FILE, state)
                    sync_sui_titles(slotmap)
                    run_gen_sub()
                    log(f"slot {slot['slot']} duplicate egress repaired")
                else:
                    log(f"slot {slot['slot']} duplicate egress repair failed: {why}")
                return 0
    if not release_slot:
        if not dry_run:
            try:
                if not diversity_rebalance(slotmap, state, cooldown,
                                           egress_by_slot, states):
                    check_scam(slotmap, state, egress_by_slot, now)
            except Exception as e:
                log(f'diversity/scam check failed: {type(e).__name__}')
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
    if not slot.get('main'):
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
    for attempt in range(MAX_ATTEMPTS_PER_RELEASE):
        counts = collections.Counter(
            s['country'] for s in alloc if s is not slot)
        exclude = {ip for k, ip in egress_by_slot.items()
                   if k != slot['slot'] and ip}
        for s in alloc:
            if s is slot:
                continue
            cand = states[s['slot']].get('candidate_ips') or []
            off = int(s.get('offset') or 0)
            if cand:
                exclude.add(cand[off % len(cand)])
        if slot.get('main'):
            # Main slot: pinned country, strict re-pick in-country only.
            rows = pool.get(old_cc) or []
            choice = (old_cc, (int(slot.get('offset') or 0) + attempt)
                      % max(1, len(rows))) if rows else None
        else:
            choice = choose_replacement(pool, counts, cooldown,
                                        int(time.time()), exclude)
        if not choice:
            break
        cc, offset = choice
        attempted.append(cc)
        log(f"slot {slot['slot']} rebind attempt {attempt+1}: {old_cc}->{cc} "
            f"offset={offset} pool_depth={len(pool.get(cc) or [])}")
        ok, why, egress = _rebind_slot(
            slotmap, state, slot, cc, offset, exclude,
            f'official-release {release_reason}; previous {old_cc}')
        if ok:
            ss['last_rebind_ts'] = int(time.time())
            ss['missing_obs'] = 0
            ss.pop('missing_since', None)
            ss.pop('next_retry_ts', None)
            ss.pop('retry_release', None)
            atomic_json(STATE_FILE, state)
            sync_sui_titles(slotmap)
            run_gen_sub()
            log(f"slot {slot['slot']} rebound to {cc} verified")
            return 0
        log(f"slot {slot['slot']} rebind to {cc} failed: {why}")
        cooldown[cc] = int(time.time()) + COUNTRY_COOLDOWN
        atomic_json(STATE_FILE, state)
        egress_by_slot[slot['slot']] = ''

    slot['country'] = old_cc
    slot['state'] = 'released_waiting'
    ss['next_retry_ts'] = int(time.time()) + SLOT_COOLDOWN
    ss['retry_release'] = True
    atomic_json(SLOT_MAP, slotmap)
    atomic_json(STATE_FILE, state)
    sync_sui_titles(slotmap)
    run_gen_sub()
    log(f"slot {slot['slot']} no replacement accepted (attempted={attempted}); retry after {SLOT_COOLDOWN}s")
    return 0


if __name__ == '__main__':
    sys.exit(main())
