#!/usr/bin/env python3
"""Generate the single clean subscription (yaml/txt/json).

Only slots whose real egress is measured合格 right now are included:
score.txt exactly 100, exit country == bound country, fresh health
state ok with the same egress IP.  Ideal output is 20 nodes; fewer is
normal when slots are unverified, and every excluded slot is reported
with a reason on stdout.  Nodes are never padded with unverified ones.
"""
import base64
import collections
import fcntl
import json
import os
import re
import time
import urllib.parse

SLOT_COUNT = int(os.environ.get('VPNGATE_SLOT_COUNT', '20'))
HEALTH_MAX_AGE = 900
BASE = os.environ.get('VPNGATE_CLEAN_BASE', '/opt/vpngate-clean')
HOST_SLOTS = os.environ.get('VPNGATE_HOST_SLOTS', '/opt/vpngate-host/slots')
OUT_DIR = os.environ.get('SUB_OUT_DIR', '/www/wwwroot/vpngate-sub')

NAMES = {"JP": "日本", "KR": "韩国", "RU": "俄罗斯", "TH": "泰国", "VN": "越南",
         "US": "美国", "AR": "阿根廷", "CA": "加拿大", "AU": "澳大利亚",
         "ID": "印度尼西亚", "TM": "土库曼斯坦", "RO": "罗马尼亚", "ES": "西班牙",
         "AT": "奥地利", "UA": "乌克兰", "CH": "瑞士", "HR": "克罗地亚",
         "GB": "英国", "DE": "德国", "FR": "法国", "NL": "荷兰", "SG": "新加坡",
         "HK": "香港", "TW": "台湾", "MY": "马来西亚", "PH": "菲律宾",
         "IN": "印度", "BR": "巴西", "MX": "墨西哥", "IT": "意大利",
         "SE": "瑞典", "NO": "挪威", "FI": "芬兰", "DK": "丹麦", "PL": "波兰",
         "CZ": "捷克", "HU": "匈牙利", "GR": "希腊", "PT": "葡萄牙",
         "IE": "爱尔兰", "NZ": "新西兰", "ZA": "南非", "TR": "土耳其",
         "AE": "阿联酋", "IL": "以色列", "EG": "埃及", "NG": "尼日利亚",
         "KE": "肯尼亚", "CL": "智利", "CO": "哥伦比亚", "PE": "秘鲁",
         "VE": "委内瑞拉", "PK": "巴基斯坦", "BD": "孟加拉国", "LK": "斯里兰卡",
         "NP": "尼泊尔", "KH": "柬埔寨", "MM": "缅甸", "LA": "老挝",
         "MN": "蒙古", "KZ": "哈萨克斯坦", "UZ": "乌兹别克斯坦",
         "GE": "格鲁吉亚", "AM": "亚美尼亚", "AZ": "阿塞拜疆", "BY": "白俄罗斯",
         "LT": "立陶宛", "LV": "拉脱维亚", "EE": "爱沙尼亚", "SK": "斯洛伐克",
         "SI": "斯洛文尼亚", "BG": "保加利亚", "RS": "塞尔维亚", "BA": "波黑",
         "ME": "黑山", "MK": "北马其顿", "AL": "阿尔巴尼亚", "IS": "冰岛",
         "LU": "卢森堡", "MT": "马耳他", "CY": "塞浦路斯"}
IPV4 = re.compile(r'^\d{1,3}(\.\d{1,3}){3}$')


def _load_env_file(path='/etc/vpngate-clean/env'):
    try:
        for ln in open(path):
            ln = ln.strip()
            if ln and not ln.startswith('#') and '=' in ln:
                k, v = ln.split('=', 1)
                os.environ.setdefault(k.strip(), v.strip())
    except OSError:
        pass


def flag_name(cc):
    cc = (cc or '').upper()
    flag = ''.join(chr(0x1F1E6 + ord(ch) - 65) for ch in cc) \
        if len(cc) == 2 and cc.isalpha() else '🌏'
    return flag, NAMES.get(cc, cc)


def slot_verdict(slot_dir, bound_cc, now=None):
    """(ok, reason, egress) for one slot directory, fail-closed."""
    now = int(time.time()) if now is None else now

    def read(name):
        try:
            return open(os.path.join(slot_dir, name)).read().strip()
        except OSError:
            return ''

    score = read('score.txt')
    if score != '100':
        return False, 'score_not_100:%s' % (score or 'missing'), ''
    exit_cc = read('exit_cc.txt').upper()
    if exit_cc != (bound_cc or '').upper():
        return False, 'exit_country_mismatch:%s' % (exit_cc or 'missing'), ''
    egress = read('egress.txt')
    if not IPV4.match(egress) or any(int(x) > 255 for x in egress.split('.')):
        return False, 'egress_invalid', ''
    try:
        health = json.loads(read('health-state.json') or '{}')
    except Exception:
        health = {}
    if health.get('ok') != 1:
        return False, 'health_not_ok', egress
    if (health.get('cc') or '').upper() != (bound_cc or '').upper():
        return False, 'health_country_mismatch', egress
    if health.get('egress') != egress:
        return False, 'health_egress_mismatch', egress
    ts = health.get('ts')
    if not isinstance(ts, (int, float)) or isinstance(ts, bool) \
            or now - ts > HEALTH_MAX_AGE or ts - now > 300:
        return False, 'health_stale', egress
    return True, 'accepted', egress


def collect(alloc, creds, host_slots=HOST_SLOTS, now=None):
    """Pair slot-map entries with credentials by slot id; split into
    accepted items and per-slot exclusion reasons."""
    cred_by_slot = {c.get('slot'): c for c in creds}
    items, excluded, seen_egress = [], [], {}
    for a in sorted(alloc, key=lambda x: x.get('slot', 0)):
        slot = a.get('slot')
        cred = cred_by_slot.get(slot)
        if cred is None:
            excluded.append({'slot': slot, 'cc': a.get('country'),
                             'reason': 'credential_missing'})
            continue
        ok, reason, egress = slot_verdict(
            os.path.join(host_slots, str(slot)), a.get('country'), now)
        if ok and egress in seen_egress:
            ok, reason = False, 'duplicate_egress_of_slot_%s' % seen_egress[egress]
        if not ok:
            excluded.append({'slot': slot, 'cc': a.get('country'), 'reason': reason})
            continue
        seen_egress[egress] = slot
        items.append({'slot': slot, 'cc': a['country'], 'egress': egress,
                      'score': 100, 'cred': cred, 'alloc': a})
    counts = collections.Counter(it['cc'] for it in items)
    items.sort(key=lambda it: (-counts[it['cc']], it['cc'], it['slot']))
    return items, excluded


def build_nodes(items):
    totals = collections.Counter(it['cc'] for it in items)
    seen = collections.Counter()
    nodes = []
    for it in items:
        cc = it['cc']
        seen[cc] += 1
        flag, zh = flag_name(cc)
        suffix = str(seen[cc]) if totals[cc] > 1 else ''
        name = it['alloc'].get('name_override') or '%s%s家宽%s' % (flag, zh, suffix)
        sl = it['cred']
        nodes.append({'name': name, 'uuid': sl['uuid'], 'path': sl['path'],
                      'server': sl.get('server') or os.environ.get('SUB_SERVER', 'argo.example.com'),
                      'slot': it['slot'], 'cc': cc, 'score': 100})
    return nodes


def render(nodes):
    """(yaml, txt, json) contents for the accepted nodes only."""
    if nodes:
        sub = ['proxies:']
        for n in nodes:
            sub += ['  - name: "%s"' % n['name'], '    type: vless',
                    '    server: %s' % n['server'], '    port: 443',
                    '    uuid: %s' % n['uuid'], '    network: ws',
                    '    tls: true', '    udp: true',
                    '    servername: %s' % n['server'],
                    '    client-fingerprint: chrome', '    ws-opts:',
                    '      path: "%s"' % n['path'], '      headers:',
                    '        Host: %s' % n['server']]
        yaml = '\n'.join(sub) + '\n'
    else:
        yaml = 'proxies: []\n'
    lines = []
    for n in nodes:
        q = urllib.parse.urlencode({
            'encryption': 'none', 'security': 'tls', 'sni': n['server'],
            'fp': 'chrome', 'type': 'ws', 'host': n['server'], 'path': n['path']})
        lines.append('vless://%s@%s:443?%s#%s' % (
            n['uuid'], n['server'], q, urllib.parse.quote(n['name'])))
    txt = base64.b64encode('\n'.join(lines).encode()).decode() + '\n' if lines else ''
    outbounds = []
    if nodes:
        outbounds.append({'type': 'selector', 'tag': '节点选择',
                          'outbounds': [n['name'] for n in nodes],
                          'default': nodes[0]['name']})
        for n in nodes:
            outbounds.append({
                'type': 'vless', 'tag': n['name'], 'server': n['server'],
                'server_port': 443, 'uuid': n['uuid'],
                'tls': {'enabled': True, 'server_name': n['server'],
                        'utls': {'enabled': True, 'fingerprint': 'chrome'}},
                'transport': {'type': 'ws', 'path': n['path'],
                              'headers': {'Host': n['server']}}})
    outbounds.append({'type': 'direct', 'tag': 'direct'})
    cfg = {'log': {'level': 'info'},
           'dns': {'servers': [
               {'tag': 'dns-remote', 'address': 'tls://8.8.8.8',
                'detour': '节点选择' if nodes else 'direct'},
               {'tag': 'dns-direct', 'address': '223.5.5.5', 'detour': 'direct'}],
               'final': 'dns-remote'},
           'inbounds': [
               {'type': 'tun', 'tag': 'tun-in', 'address': ['172.19.0.1/30'],
                'auto_route': True, 'strict_route': True},
               {'type': 'mixed', 'tag': 'mixed-in', 'listen': '127.0.0.1',
                'listen_port': 7890}],
           'outbounds': outbounds,
           'route': {'final': '节点选择' if nodes else 'direct',
                     'auto_detect_interface': True}}
    return yaml, txt, json.dumps(cfg, ensure_ascii=False, indent=2) + '\n'


def generate(alloc, creds, subfile, host_slots=HOST_SLOTS, out_dir=OUT_DIR, now=None):
    if len(alloc) != SLOT_COUNT or len(creds) != SLOT_COUNT:
        raise ValueError('expected exactly %d slots in slot-map and slots.json' % SLOT_COUNT)
    items, excluded = collect(alloc, creds, host_slots, now)
    nodes = build_nodes(items)
    yaml, txt, js = render(nodes)
    base_name = os.path.basename(subfile or 'clean.yaml').rsplit('.', 1)[0]
    if not re.fullmatch(r'[A-Za-z0-9._-]+', base_name):
        raise ValueError('bad subfile name')
    os.makedirs(out_dir, exist_ok=True)
    changed = []
    for ext, content in (('yaml', yaml), ('txt', txt), ('json', js)):
        path = os.path.join(out_dir, base_name + '.' + ext)
        try:
            if open(path).read() == content:
                continue
        except OSError:
            pass
        tmp = path + '.tmp'
        with open(tmp, 'w') as f:
            f.write(content)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
        changed.append(ext)
    return {'nodes': [{'name': n['name'], 'slot': n['slot'], 'cc': n['cc'],
                       'score': 100} for n in nodes],
            'excluded': excluded, 'changed': changed}


def main():
    _load_env_file()
    lock = open('/tmp/gen-clean-sub.lock', 'w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return 0
    st = json.load(open(os.path.join(BASE, 'slots.json')))
    slotmap = json.load(open(os.path.join(BASE, 'slot-map.json')))
    result = generate(slotmap.get('slots') or [], st.get('slots') or [],
                      st.get('subfile') or 'clean.yaml')
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
