#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TG 掌上控制台:多地区槽位(严格 100 分口径)通用版。

槽位数量与 id 动态从 /opt/vpngate-clean/slot-map.json 读取(数量不限,
id 可稀疏,缺失时扫槽位目录);状态读每槽目录的
egress.txt/exit_cc.txt/score.txt。主网卡按默认路由动态识别。
默认订阅 /sub（兼容 /clean-sub）。白名单/确认/告警机制同旧版。
"""
import base64, html, http.client, json, os, random, re, shlex, sqlite3, subprocess, threading, time, urllib.request

BASE = '/opt/tgbot'
OWNER = int(open(BASE + '/owner').read().strip())
TOKEN = open(BASE + '/token').read().strip()
STATE_F = BASE + '/state.json'
SUB_URL = os.environ.get('SUB_URL', '') or os.environ.get('CLEAN_SUB_URL', '')
CLEAN_SUB_URL = SUB_URL  # 兼容旧环境变量名
DB_F = BASE + '/data.db'
VG = '/opt/vpngate-host/slots'
SLOT_MAP_F = '/opt/vpngate-clean/slot-map.json'
CLOUDFLARED_SVC = os.environ.get('CLOUDFLARED_SVC', 'cloudflared')
SVC_CORE = ['s-ui', CLOUDFLARED_SVC, 'vpngate-singbox']
LOCK = threading.RLock()

def log(msg):
    with open(BASE + '/bot.log', 'a') as f:
        f.write(time.strftime('%F %T ') + str(msg) + '\n')

def esc(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')

def bar(pct, width=8):
    n = max(0, min(width, int(round(pct / 100.0 * width))))
    return '▮' * n + '░' * (width - n)

def _read_state_file():
    try:
        return json.load(open(STATE_F))
    except Exception:
        return {}

STATE = _read_state_file()

def load_state():
    # 返回进程内唯一状态对象:此前文件副本与 STATE 各存一份,
    # 告警开关写文件后菜单读 STATE 不刷新、采样又用 STATE 覆盖文件,
    # 表现为开关点击没反应/不生效。统一后所有读写同一对象。
    return STATE

def save_state(st):
    with LOCK:
        for _ in range(5):   # 并发写 STATE 时快照可能撞迭代,重试
            try:
                snap = dict(st)
                break
            except RuntimeError:
                time.sleep(0.05)
        else:
            snap = {}
        json.dump(snap, open(STATE_F, 'w'), ensure_ascii=False, indent=1)

def state_get(k, d=None):
    with LOCK:
        return STATE.get(k, d)

def state_set(k, v):
    with LOCK:
        STATE[k] = v
        save_state(STATE)

# ---------------- Telegram API(常驻 keep-alive 连接) ----------------
class TgApi:
    def __init__(self, token):
        self.host = 'api.telegram.org'
        self.token = token
        self.conn = None
        self.lock = threading.Lock()

    def _drop(self):
        try:
            if self.conn:
                self.conn.close()
        except Exception:
            pass
        self.conn = None

    def call(self, method, params=None, timeout=55):
        body = json.dumps(params or {})
        with self.lock:
            for _ in range(3):
                try:
                    if self.conn is None:
                        self.conn = http.client.HTTPSConnection(self.host, timeout=timeout)
                    self.conn.request('POST', '/bot%s/%s' % (self.token, method), body=body,
                                      headers={'Content-Type': 'application/json',
                                               'Connection': 'keep-alive'})
                    resp = self.conn.getresponse()
                    data = resp.read().decode()
                    if resp.status != 200:
                        if 'message is not modified' not in data:
                            log('tg %s HTTP %s: %s' % (method, resp.status, data[:200]))
                        if 'message is not modified' in data:
                            return {'ok': True, 'noop': True}   # 内容没变=已在目标界面,不算错误
                        self._drop()
                        if resp.status >= 500:
                            time.sleep(2)
                            continue
                        return None
                    return json.loads(data)
                except Exception as e:
                    log('tg %s conn err: %s' % (method, e))
                    self._drop()
                    time.sleep(2)
            return None

API = TgApi(TOKEN)

def send(text, kb=None):
    p = {'chat_id': OWNER, 'text': text[:4096], 'parse_mode': 'HTML',
         'link_preview_options': {'is_disabled': True}}
    if kb:
        p['reply_markup'] = {'inline_keyboard': kb}
    r = API.call('sendMessage', p)
    return (r or {}).get('result', {}).get('message_id')

def edit(mid, text, kb=None):
    if not mid:
        return False
    p = {'chat_id': OWNER, 'message_id': mid, 'text': text[:4096], 'parse_mode': 'HTML'}
    if kb is not None:   # kb=[] 显式移除 inline 键盘(确认/取消后防重复点击)
        p['reply_markup'] = {'inline_keyboard': kb}
    r = API.call('editMessageText', p)
    return bool(r and r.get('ok'))

def ikb(rows):
    return [[{'text': t, 'callback_data': d} for t, d in row] for row in rows]

# ---------------- shell ----------------
def sh(cmd, timeout=60):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
    except Exception as e:
        return subprocess.CompletedProcess(cmd, 1, '', str(e))

_CACHE = {}
def cached(key, ttl, fn):
    now = time.time()
    hit = _CACHE.get(key)
    if hit and now - hit[0] < ttl:
        return hit[1]
    val = fn()
    _CACHE[key] = (now, val)
    return val

def svc_active_many(names):
    # 一次 systemctl 查全部(原逐个调用,20 槽约 0.2s),结果短缓存 5s
    names = list(names)
    def fetch():
        out = sh('systemctl is-active ' + ' '.join(names), 10).stdout.splitlines()
        return {n: (i < len(out) and out[i].strip() == 'active')
                for i, n in enumerate(names)}
    return cached('svc:' + ','.join(names), 5, fetch)

def svc_active(name):
    return svc_active_many([name]).get(name, False)

def listening_ports():
    def fetch():
        out = sh("ss -tln | awk '{print $4}' | grep -oE '[0-9]+$'", 15).stdout
        return set(int(x) for x in out.split())
    return cached('ports', 10, fetch)

_CPU_PREV = {'v': None, 'pct': 0}
def cpu_pct():
    # 用与上次读数的差值算占用,不再 sleep 0.3s 阻塞点击响应
    cur = None
    for ln in open('/proc/stat'):
        if ln.startswith('cpu '):
            f = [int(x) for x in ln.split()[1:9]]
            cur = (f[3] + f[4], sum(f), time.time())
            break
    if cur is None:
        return _CPU_PREV['pct']
    prev = _CPU_PREV['v']
    _CPU_PREV['v'] = cur
    if prev and cur[2] - prev[2] >= 0.2 and cur[1] > prev[1]:
        _CPU_PREV['pct'] = int(100 * (1 - (cur[0] - prev[0]) / (cur[1] - prev[1])))
    elif not prev:
        time.sleep(0.05)
        return cpu_pct()
    return _CPU_PREV['pct']

def mem_pct():
    mi = {}
    for ln in open('/proc/meminfo'):
        p = ln.split(':')
        if p[0] in ('MemTotal', 'MemAvailable'):
            mi[p[0]] = int(p[1].split()[0])
    return int(100 * (1 - mi['MemAvailable'] / mi['MemTotal']))

def disk_pct():
    st = os.statvfs('/')
    return int(100 * (1 - st.f_bfree / st.f_blocks))

def uptime_str():
    up = float(open('/proc/uptime').read().split()[0])
    return '%dh%02dm' % (int(up // 3600), int(up % 3600 // 60))

def _slot_ids_raw():
    """当前实际槽位 id 列表(数量/id 均动态,不写死)。"""
    try:
        ids = []
        for e in json.load(open(SLOT_MAP_F)).get('slots') or []:
            i = int(e['slot'])
            if i not in ids:
                ids.append(i)
        if ids:
            return ids
    except Exception:
        pass
    try:
        ids = sorted(int(d) for d in os.listdir(VG) if d.isdigit())
        if ids:
            return ids
    except Exception:
        pass
    if not globals().get('_slot_empty_logged'):
        globals()['_slot_empty_logged'] = True
        log('WARN slot_ids empty: slot-map and slot dirs unreadable')
    return []

def slot_ids():
    return list(cached('slot_ids', 10, _slot_ids_raw))

def slot_file(s, name):
    try:
        return open('%s/%s/%s' % (VG, s, name)).read().strip()
    except Exception:
        return ''

def slot_cc(s):
    cc = slot_file(s, 'exit_cc.txt')
    if cc:
        return cc
    for ln in slot_file(s, 'vpngate.env').splitlines():
        if ln.startswith('VPNGATE_CC='):
            return ln.split('=', 1)[1].strip()
    return '?'

def slot_state(s):
    """(egress, score, cc) for one slot."""
    def fetch():
        score = slot_file(s, 'score.txt')
        return slot_file(s, 'egress.txt'), (int(score) if score.isdigit() else None), slot_cc(s)
    return cached('slot_state:%d' % s, 5, fetch)

def confirm_exit(st, tag, ip, cc, now, pend_ttl=300):
    """出口变更双确认去抖。同一新出口需连续两轮巡检(约40s)一致才确认,
    消除"换出去又换回/探测瞬时抖动"造成的误报。
    状态键: last_<tag>=已确认IP, lastc_<tag>=已确认实测国,
            pend_<tag>/pendc_<tag>/pendt_<tag>=待确认候选。
    返回 (event, old_cc, new_cc); event: 'country'=换国 / 'ip'=同国换IP / None=无变更。"""
    if not ip:
        return None, '', ''
    bk, ck = 'last_' + tag, 'lastc_' + tag
    pk, pck, ptk = 'pend_' + tag, 'pendc_' + tag, 'pendt_' + tag
    base = st.get(bk)
    if base is None:                       # 首次只建基线, 不报警
        st[bk], st[ck] = ip, cc or ''
        return None, '', cc or ''
    if ip == base:                        # 出口未变, 清掉待确认
        for k in (pk, pck, ptk):
            st.pop(k, None)
        return None, st.get(ck, ''), cc or ''
    if st.get(pk) == ip and (now - int(st.get(ptk, 0))) <= pend_ttl:
        old_cc = st.get(ck, '')           # 连续第二轮一致 -> 确认
        st[bk] = ip
        if cc:
            st[ck] = cc
        for k in (pk, pck, ptk):
            st.pop(k, None)
        if cc and old_cc and cc != old_cc:
            return 'country', old_cc, cc
        return 'ip', old_cc, cc or old_cc
    st[pk], st[pck], st[ptk] = ip, cc or '', now   # 新候选, 下轮确认
    return None, st.get(ck, ''), cc or ''

def main_ip():
    out = sh("ip -4 route get 1.1.1.1 2>/dev/null | grep -oE 'src [0-9.]+' | cut -d' ' -f2", 10).stdout.strip()
    return out or os.environ.get('VPS_IP', '')  # 兜底: systemd EnvironmentFile 里导出 VPS_IP

# ---------------- SQLite 采样 ----------------
def db_init():
    c = sqlite3.connect(DB_F)
    c.execute('CREATE TABLE IF NOT EXISTS samples(ts INTEGER, cpu INTEGER, mem INTEGER)')
    c.execute('CREATE TABLE IF NOT EXISTS traffic(ts INTEGER, dev TEXT, rx INTEGER, tx INTEGER)')
    c.execute('CREATE TABLE IF NOT EXISTS traffic_daily(date TEXT, dev TEXT, rx INTEGER, tx INTEGER, PRIMARY KEY(date,dev))')
    c.commit(); c.close()

def _proc_net_dev():
    devs = {}
    try:
        for ln in open('/proc/net/dev'):
            p = ln.split(':')
            if len(p) != 2:
                continue
            f = p[1].split()
            if len(f) >= 9:
                devs[p[0].strip()] = (int(f[0]), int(f[8]))
    except Exception:
        pass
    return devs

def main_dev(devs=None):
    """默认路由所在接口即主网卡(动态识别,不写死接口名)。"""
    devs = _proc_net_dev() if devs is None else devs
    hit = _CACHE.get('main_dev')
    if hit and time.time() - hit[0] < 60 and hit[1] in devs:
        return hit[1]
    out = sh("ip -4 route get 1.1.1.1 2>/dev/null", 10).stdout
    m = re.search(r'\bdev\s+(\S+)', out)
    if m and m.group(1) in devs and not re.match(r'^vpnm\d+$', m.group(1)):
        _CACHE['main_dev'] = (time.time(), m.group(1))
        return m.group(1)
    for dev in devs:   # 兜底只认物理网卡命名,避免误选 tun/wg 等隧道
        if dev.startswith(('eth', 'ens', 'enp', 'wlan', 'eno', 'em')):
            return dev
    return ''

def net_counters():
    """只统计当前主网卡 + 当前槽位隧道接口;lo/容器网桥/已消失的
    历史接口(如迁移前机器的 eth0)不计,避免面板出现重复"主网卡"。"""
    all_devs = _proc_net_dev()
    keep = {'vpnm%d' % s for s in slot_ids()}
    md = main_dev(all_devs)
    if md:
        keep.add(md)
    return {d: v for d, v in all_devs.items() if d in keep}

def sample_once():
    now = int(time.time())
    today = time.strftime('%F')
    c = cpu_pct(); m = mem_pct()
    conn = sqlite3.connect(DB_F)
    conn.execute('INSERT INTO samples(ts,cpu,mem) VALUES (?,?,?)', (now, c, m))
    conn.execute('DELETE FROM samples WHERE ts < ?', (now - 86400 * 2,))
    devs = net_counters()
    last = state_get('dev_last', {})
    for dev, (rx, tx) in devs.items():
        old = last.get(dev)
        if old:
            drx, dtx = rx - old[0], tx - old[1]
            if drx >= 0 and dtx >= 0:
                row = conn.execute('SELECT rx,tx FROM traffic_daily WHERE date=? AND dev=?', (today, dev)).fetchone()
                if row:
                    conn.execute('UPDATE traffic_daily SET rx=rx+?,tx=tx+? WHERE date=? AND dev=?', (drx, dtx, today, dev))
                else:
                    conn.execute('INSERT INTO traffic_daily(date,dev,rx,tx) VALUES (?,?,?,?)', (today, dev, drx, dtx))
    conn.commit(); conn.close()
    with LOCK:
        STATE['dev_last'] = {d: list(v) for d, v in devs.items()}
        save_state(STATE)

def fmt_bytes(n):
    for u in ('B', 'KB', 'MB', 'GB', 'TB'):
        if n < 1024:
            return ('%.1f%s' % (n, u)) if u != 'B' else '%dB' % n
        n /= 1024.0
    return '%.1fPB' % n

def today_traffic_lines():
    today = time.strftime('%F')
    conn = sqlite3.connect(DB_F)
    rows = conn.execute('SELECT dev,rx,tx FROM traffic_daily WHERE date=? ORDER BY tx DESC', (today,)).fetchall()
    conn.close()
    current = set(net_counters())   # 只显示当前机器实际存在的接口
    md = main_dev()
    out = []
    for dev, rx, tx in rows:
        if dev not in current or tx + rx <= 1024 * 1024:
            continue
        m = re.match(r'^vpnm(\d+)$', dev)
        if m:
            cc = slot_cc(int(m.group(1)))
            nm = '🌏 槽%s%s' % (m.group(1), ('·' + cc) if cc and cc != '?' else '')
        elif dev == md:
            nm = '🖥 主网卡(%s)' % dev
        else:
            continue
        out.append('%s ↑%s ↓%s' % (nm, fmt_bytes(tx), fmt_bytes(rx)))
    return out[:6]

# ---------------- 拨测 ----------------
def dial_run(full=False):
    # 真实拨测:经每槽隧道接口请求 generate_204,并行执行
    from concurrent.futures import ThreadPoolExecutor
    def one(s):
        egress, score, cc = slot_state(s)
        r = sh("curl -s -o /dev/null -w '%%{http_code}' -m 8 --interface vpnm%d "
               "https://www.gstatic.com/generate_204" % s, 12)
        code = r.stdout.strip() or '000'
        return ('槽%d %s' % (s, cc), code, egress)
    ids = slot_ids()
    with ThreadPoolExecutor(max_workers=10) as ex:
        return list(ex.map(one, ids))

def dial_html(res):
    mip = main_ip()
    rows = []
    for name, code, ip in res:
        ok = code == '204'
        mark = '✅' if ok else '❌'
        exit_note = '' if ip == mip else ' · 出口 %s' % (esc(ip) if ip else '?')
        pre = '🌏'
        rows.append('%s %-14s %s%s' % (mark, esc(name), code if not ok else '204 正常', exit_note))
    return '\n'.join(pre + ' ' + r for r in rows)

# ---------------- 报告 ----------------
def health_report(dial_lines=None):
    if dial_lines is None:
        return cached('health_report', 10, lambda: _health_report_raw(None))
    return _health_report_raw(dial_lines)

def _health_report_raw(dial_lines=None):
    issues = []
    cpu, mem, disk = cpu_pct(), mem_pct(), disk_pct()
    t = ['<b>🩺 VPS 体检报告</b>  📅 ' + time.strftime('%m-%d %H:%M') + ' · 运行 ' + uptime_str()]
    t.append('🖥 CPU %s %d%%   💾 内存 %s %d%%' % (bar(cpu), cpu, bar(mem), mem))
    t.append('📦 磁盘 %s %d%%' % (bar(disk), disk))
    _st = svc_active_many(SVC_CORE)
    bad = [s for s in SVC_CORE if not _st.get(s)]
    if bad:
        t.append('❌ 服务未运行: ' + esc(', '.join(bad)))
        for s in bad:
            issues.append(('a:start:%s' % s, '▶️ 拉起 ' + s))
    else:
        t.append('✅ 核心服务 %d/%d 运行中' % (len(SVC_CORE), len(SVC_CORE)))
    ports = listening_ports()
    try:
        want = [int(e['port']) for e in
                json.load(open('/opt/vpngate-clean/slots.json')).get('slots') or []]
    except Exception:
        want = []
    miss = [p for p in want if p not in ports]
    t.append('🔌 槽位入站端口: %s' % (
        '⚠️ slots.json 不可读' if not want else
        '%d/%d 监听%s' % (len(want) - len(miss), len(want),
                          '' if not miss else ' · 缺失 ' + ','.join(map(str, miss)))))
    if dial_lines is not None:
        t.append('━━ 真实拨测 ━━')
        t.append(dial_lines)
        if dial_lines.count('❌'):
            issues.append(('health:fulldial', '🔄 全量重拨测(%d 节点)' % len(slot_ids())))
    if issues:
        t.append('━━ 发现 %d 个问题 👇' % len(issues))
    kb = ikb([[(tt, cb) for cb, tt in issues[i:i + 2]]
              for i in range(0, len(issues), 2)])
    kb += ikb([[('🩺 真实拨测', 'health:dial'), ('🔄 重新体检', 'health:quick')],
               [('⬅️ 返回主菜单', 'm:main')]])
    return '\n'.join(t), kb

# ---------------- 面板 ----------------
def panel_text():
    return cached('panel_text', 10, _panel_text_raw)

def _panel_text_raw():
    cpu, mem, disk = cpu_pct(), mem_pct(), disk_pct()
    ids = slot_ids()
    _st = svc_active_many(['vpngate-tunnel@%d' % s for s in ids])
    ok = sum(1 for s in ids if _st.get('vpngate-tunnel@%d' % s))
    strict_ok = sum(1 for s in ids if slot_state(s)[1] == 100)
    tr = today_traffic_lines()
    t = ['<b>📌 VPS 控制面板</b> · ' + time.strftime('%H:%M') + ' 更新 · 运行 ' + uptime_str()]
    t.append('🖥 CPU %s %d%%   💾 内存 %s %d%%' % (bar(cpu), cpu, bar(mem), mem))
    t.append('🌏 多地区隧道: %d/%d 正常' % (ok, len(ids)))
    t.append('💯 严格100分槽位: %d/%d' % (strict_ok, len(ids)))
    if tr:
        t.append('📊 今日流量:\n' + '\n'.join('  ' + x for x in tr))
    return '\n'.join(t)

PANEL_KB = ikb([[('🩺 一键体检', 'health:dial'), ('📈 趋势测速', 'm:trend')], [('🛠 管理菜单', 'm:admin'), ('🔔 告警中心', 'm:alerts')]])

def send_panel():
    mid = send(panel_text(), PANEL_KB)
    if mid:
        state_set('panel_msg_id', mid)
        API.call('pinChatMessage', {'chat_id': OWNER, 'message_id': mid, 'disable_notification': True})
    return mid

def edit_panel():
    mid = state_get('panel_msg_id')
    if mid:
        edit(mid, panel_text(), PANEL_KB)

# ---------------- 趋势 ----------------
def trend_bars(col, hours=24, buckets=24):
    since = int(time.time()) - hours * 3600
    conn = sqlite3.connect(DB_F)
    rows = conn.execute('SELECT ts,%s FROM samples WHERE ts>=? ORDER BY ts' % col, (since,)).fetchall()
    conn.close()
    if not rows:
        return '(暂无采样数据,每5分钟自动采样)'
    step = 3600 * hours / buckets
    vals = []
    for b in range(buckets):
        lo = since + b * step
        vs = [v for ts, v in rows if lo <= ts < lo + step]
        vals.append(int(sum(vs) / len(vs)) if vs else -1)
    chars = '▁▂▃▄▅▆▇█'
    out = ''.join('·' if v < 0 else chars[min(7, v * 8 // 100)] for v in vals)
    known = [v for v in vals if v >= 0]
    return '%s\n峰值 %d%% · 最低 %d%%' % (out, max(known) if known else 0, min(known) if known else 0)

def trends_text():
    return cached('trends_text', 30, _trends_text_raw)

def _trends_text_raw():
    t = ['<b>📈 24 小时趋势</b>']
    t.append('🖥 CPU:\n' + trend_bars('cpu'))
    t.append('💾 内存:\n' + trend_bars('mem'))
    tr = today_traffic_lines()
    t.append('📊 今日流量:\n' + ('\n'.join('  ' + x for x in tr) if tr else '  暂无'))
    return '\n'.join(t)

# ---------------- 测速 ----------------
def speed_one(target_dev, label):
    cmd = "curl -s -o /dev/null -w '%{speed_download}' --max-time 15 %s 'https://speed.cloudflare.com/__down?bytes=30000000'" % (
        ('--interface ' + target_dev) if target_dev else '')
    r = sh(cmd, 25)
    try:
        return '%s: %.1f Mbps' % (label, float(r.stdout.strip()) * 8 / 1e6)
    except Exception:
        return '%s: 测速失败' % label

def speed_all(dev):
    out = [speed_one(None, '🚀 VPS 国际直连')]
    if dev:
        m = re.match(r'^vpnm(\d+)$', dev)
        label = '🌏 槽%s·%s' % (m.group(1), slot_cc(int(m.group(1)))) if m else '🌏 ' + dev
        out.append(speed_one(dev, label))
    return '\n'.join(out)

# ---------------- 告警引擎 ----------------
def notify(text, important=True):
    with open(BASE + '/alerts.log', 'a') as f:
        f.write(time.strftime('%F %T ') + text.replace('\n', ' | ') + '\n')
    lt = time.localtime()
    silent = state_get('silent', True) and (1 <= lt.tm_hour < 8)
    # 重要告警开关关 = 全部不推;开时重要告警不受静默时段影响,普通告警受
    if state_get('important', True) and (important or not silent):
        send('🔔 ' + text)

def sample_alerts():
    st = load_state()
    now = time.time()
    out = sh("journalctl -u ssh --since '-40 seconds' --no-pager 2>/dev/null | grep 'Accepted'", 15).stdout
    for ln in out.strip().splitlines():
        m = re.search(r'Accepted \S+ for (\S+) from (\S+)', ln)
        if m and st.get('last_ssh_line') != ln:
            st['last_ssh_line'] = ln
            notify('🔑 SSH 新登录: %s 来自 %s' % (m.group(1), m.group(2)), important=True)
    tb = sh('fail2ban-client status sshd 2>/dev/null', 15).stdout
    m = re.search(r'Total banned:\s*(\d+)', tb)
    if m:
        cur = int(m.group(1))
        delta = cur - st.get('f2b_total', cur)
        if delta > 0:
            st['f2b_pending'] = st.get('f2b_pending', 0) + delta
        if st.get('f2b_pending', 0) > 0 and now - st.get('f2b_last', 0) >= 600:
            notify('🛡 fail2ban 新封禁 %d 个IP(累计 %d)' % (st['f2b_pending'], cur), important=False)
            st['f2b_pending'] = 0; st['f2b_last'] = now
        st['f2b_total'] = cur
    c = cpu_pct(); mp = mem_pct()
    st['cpu_hi'] = st.get('cpu_hi', 0) + 1 if c >= 80 else 0
    st['mem_hi'] = st.get('mem_hi', 0) + 1 if mp >= 80 else 0
    if st['cpu_hi'] >= 10 and now - st.get('cpu_alert_ts', 0) > 600:
        notify('⚠️ CPU 持续 5 分钟高于 80%(当前 %d%%)' % c, important=False)
        st['cpu_alert_ts'] = now
    if st['mem_hi'] >= 10 and now - st.get('mem_alert_ts', 0) > 600:
        notify('⚠️ 内存持续 5 分钟高于 80%(当前 %d%%)' % mp, important=False)
        st['mem_alert_ts'] = now
    for svc in SVC_CORE:
        n = sh('systemctl show -p NRestarts --value %s' % svc, 10).stdout.strip()
        key = 'nr_' + svc
        old = st.get(key)
        if old is not None and n.isdigit() and int(n) > int(old):
            notify('💥 %s 自动重启 %d 次(当前: %s)' % (svc, int(n) - int(old), svc_active(svc)), important=True)
        if n.isdigit():
            st[key] = n
    # 槽位出口变更: 双确认去抖 + 只在"实测国家变化(换国)"时推送;
    # 同一国家内换 IP 只更新基线、不打扰(置顶面板仍实时可见)
    changes = []
    silent_ip = 0
    for s in slot_ids():
        me, msc, mcc = slot_state(s)
        ev, old_c, new_c = confirm_exit(st, 'm%d' % s, me, mcc, now)
        if ev == 'country':
            changes.append('槽%d %s→%s · %s (score %s)' % (s, old_c, new_c, me, msc))
        elif ev == 'ip':
            silent_ip += 1
    if changes and now - st.get('multi_last', 0) >= 600:
        notify('🌏 多地区出口"换国":\n' + '\n'.join(changes), important=False)
        st['multi_last'] = now
    st['multi_silent_ip'] = silent_ip
    lt = time.localtime()
    today = time.strftime('%F')
    if st.get('daily', True) and lt.tm_hour == 9 and st.get('last_daily') != today and lt.tm_min < 2:
        st['last_daily'] = today
        txt, kb = health_report()
        send('📰 <b>每日日报</b>\n' + txt, kb)
    save_state(st)

def alert_loop():
    time.sleep(8)
    st = load_state()
    for s in slot_ids():
        me, _, mcc = slot_state(s)
        if me:
            st['last_m%d' % s] = me
            st['lastc_m%d' % s] = mcc
    for svc in SVC_CORE:
        n = sh('systemctl show -p NRestarts --value %s' % svc, 10).stdout.strip()
        if n.isdigit():
            st['nr_' + svc] = n
    tb = sh('fail2ban-client status sshd 2>/dev/null', 15).stdout
    m = re.search(r'Total banned:\s*(\d+)', tb)
    if m:
        st['f2b_total'] = int(m.group(1))
    save_state(st)
    last_sample = 0.0
    while True:
        try:
            if time.time() - last_sample >= 300:
                sample_once()
                edit_panel()
                last_sample = time.time()
            sample_alerts()
        except Exception as ex:
            log('alert err: %s' % ex)
        time.sleep(20)

# ---------------- 新增:封禁/登录/诊断/备份/槽位 ----------------
def f2b_menu():
    out = sh('fail2ban-client status sshd 2>/dev/null', 15).stdout
    if 'Total banned' not in out:
        return ('🛡 <b>SSH 封禁管理 · fail2ban</b>\n⚠️ fail2ban 未运行或未安装,当前无封禁数据可显示。',
                ikb([[('🔄 刷新状态', 'f2b'), ('⬅️ 返回管理菜单', 'm:admin')]]))
    m = re.search(r'Total banned:\s*(\d+)', out)
    bl = re.search(r'Banned IP list:\s*(.*)', out)
    iplist = bl.group(1).split() if bl and bl.group(1).strip() else []
    lines = ['🛡 <b>SSH 封禁管理 · fail2ban</b>', '当前封禁 %s 个 IP,点下方按钮可解封误封地址。' % (m.group(1) if m else '?')]
    btns = [('🔓 ' + ip, 'q:unban:' + ip) for ip in iplist[:10]]
    kb = [btns[i:i + 2] for i in range(0, len(btns), 2)]
    kb.append([('🔄 刷新状态', 'f2b'), ('⬅️ 返回管理菜单', 'm:admin')])
    if iplist:
        lines.append('封禁列表(点下方按钮解封):')
        lines += ['  ' + ip for ip in iplist[:10]]
    else:
        lines.append('(当前无封禁)')
    return '\n'.join(lines), ikb(kb)

def ssh_log_text():
    out = sh("journalctl -u ssh --no-pager 2>/dev/null | grep 'Accepted' | tail -10", 15).stdout
    if not out.strip():
        return '🔑 暂无成功登录记录'
    lines = []
    for ln in out.strip().splitlines()[-10:]:
        m = re.search(r'(\w{3} \d+ \S+) .*Accepted \S+ for (\S+) from (\S+)', ln)
        if m:
            lines.append('%s  %s @ %s' % (m.group(1), m.group(2), m.group(3)))
    return '🔑 最近成功登录:\n' + ('\n'.join(lines) if lines else esc(out[-300:]))

def diag_text():
    targets = [('腾讯DNS', '119.29.29.29'), ('联通169骨干', '219.158.30.81'), ('阿里DNS', '223.5.5.5')]
    lines = ['🌐 线路诊断(从 VPS 测回程线路):']
    from concurrent.futures import ThreadPoolExecutor
    def _ping(t):
        name, ip = t
        r = sh('ping -c 10 -W 2 %s 2>/dev/null | tail -2' % ip, 30)
        loss = re.search(r'([\d.]+)% packet loss', r.stdout)
        avg = re.search(r'= [\d.]+/([\d.]+)/', r.stdout)
        return '%s %s: 丢包 %s%% · 均值 %sms' % (name, ip, loss.group(1) if loss else '?', avg.group(1) if avg else '?')
    with ThreadPoolExecutor(max_workers=3) as ex:
        lines += list(ex.map(_ping, targets))
    lines.append('💡 骨干丢包高 = 晚高峰拥塞(等待或换出口);全部正常 = 检查节点本身')
    return '\n'.join(lines)

def top_text():
    return cached('top_text', 10, _top_text_raw)

def _top_text_raw():
    rows = []
    for ln in sh('ps aux', 15).stdout.splitlines()[1:]:
        p = ln.split(None, 10)
        if len(p) == 11:
            try:
                rows.append((float(p[2]), float(p[3]), p[10].split()[0]))
            except ValueError:
                pass
    fmt = lambda rs, i: '\n'.join('%-14s %s%%' % (r[2][:14], r[i]) for r in rs[:5])
    return ('🖥 内存占用 TOP5:\n' + fmt(sorted(rows, key=lambda r: -r[1]), 1)
            + '\n\n🔥 CPU 占用 TOP5:\n' + fmt(sorted(rows, key=lambda r: -r[0]), 0))

def backup_file():
    ts = time.strftime('%Y%m%d-%H%M')
    f = '/opt/tgbot/vps-backup-%s.tar.gz' % ts
    paths = ['/usr/local/s-ui/db/s-ui.db', '/opt/vpngate-clean/slot-map.json',
             '/opt/vpngate-clean/slots.json', '/etc/vpngate-clean/env',
             '/opt/tgbot/bot.env', '/opt/tgbot/state.json',
             '/etc/nginx/conf.d/argo-vgate.conf',
             '/etc/systemd/system/vpngate-tunnel@.service',
             '/etc/systemd/system/vpngate-slot@.service',
             '/etc/systemd/system/vpngate-singbox.service',
             '/etc/systemd/system/tgbot.service',
             '/etc/systemd/system/%s.service' % CLOUDFLARED_SVC]
    paths = [x for x in paths if os.path.exists(x)]
    if not paths:
        return None
    sh('tar czf %s %s 2>/dev/null' % (f, ' '.join(shlex.quote(x) for x in paths)), 60)
    return f if os.path.exists(f) and os.path.getsize(f) > 0 else None

def tg_file(path, caption):
    boundary = '----tgb%s' % ('%012x' % random.getrandbits(48))
    fn = os.path.basename(path)
    with open(path, 'rb') as fh:
        content = fh.read()
    body = b''
    for k, v in (('caption', caption), ('chat_id', str(OWNER))):
        body += ('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (boundary, k, v)).encode()
    body += ('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\n'
             'Content-Type: application/octet-stream\r\n\r\n' % (boundary, fn)).encode()
    body += content + ('\r\n--%s--\r\n' % boundary).encode()
    req = urllib.request.Request('https://api.telegram.org/bot%s/sendDocument' % TOKEN, data=body,
                                 headers={'Content-Type': 'multipart/form-data; boundary=' + boundary})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r).get('ok', False)

def rotate_slot(s):
    """严格重选该槽出口(只接受实测 100 分,见 pick_strict.sh)。"""
    sd = '%s/%d' % (VG, s)
    r = sh('cd %s && VPNGATE_DIR=%s SLOT_INDEX=%d bash pick_strict.sh >>pick.log 2>&1'
           % (sd, sd, s), 900)
    egress, score, cc = slot_state(s)
    if r.returncode == 0 and score == 100:
        return '槽%d 已严格重选: %s 出口 %s (100分)' % (s, cc, egress)
    return '槽%d 严格重选未接受任何候选(整池无100分出口),协调器将换国' % s

def slots_menu():
    rows = []
    _st = svc_active_many(['vpngate-tunnel@%d' % s for s in slot_ids()])
    for s in slot_ids():
        egress, score, cc = slot_state(s)
        act = '🟢' if _st.get('vpngate-tunnel@%d' % s) else '🔴'
        mark = '💯' if score == 100 else '⚪'
        rows.append([('槽%d %s %s %s %s' % (s, cc, act, mark, egress or '无出口'), 'noop'),
                     ('🔄', 'q:rot:%d' % s)])
    rows.append([('⬅️ 返回节点切换', 'node')])
    return ikb(rows)

# ---------------- 确认机制 ----------------
PENDING = {}

def ask_confirm(desc, fn, danger=False, warn=None):
    nonce = '%06x' % random.getrandbits(24)
    PENDING[nonce] = {'fn': fn, 'desc': desc, 'expires': time.time() + 120}
    if not danger:
        send('🟡 <b>确认操作</b>: <b>%s</b>\n确认后立即执行,取消则什么都不做。' % esc(desc), ikb([[('✅ 确认执行', 'ok:' + nonce), ('❌ 取消操作', 'cx:' + nonce)]]))
    else:
        send('🟠 <b>高风险操作确认</b>: <b>%s</b>\n%s\n此操作影响较大,请再次确认后执行。'
             % (esc(desc), ('⚠️ ' + esc(warn)) if warn else '执行后无法撤销。'),
             ikb([[('⚠️ 继续执行', 'd2:' + nonce), ('❌ 取消操作', 'cx:' + nonce)]]))

def exec_pending(nonce, mid=None):
    p = PENDING.pop(nonce, None)
    if not p:
        if not edit(mid, '⏳ 确认已过期或已处理,请重新操作。', []):
            send('⏳ 确认已过期,请重新操作。')
        return
    if time.time() > p['expires']:
        if not edit(mid, '⏳ 确认已过期: <b>%s</b>\n请重新操作。' % esc(p['desc']), []):
            send('⏳ 确认已过期,请重新操作。')
        return
    # 先编辑原确认消息移除按钮,防重复点击,再执行
    edit(mid, '⏳ 正在执行: <b>%s</b> ...' % esc(p['desc']), [])
    if p.get('reboot'):
        open(BASE + '/reboot_pending', 'w').write(time.strftime('%F %T'))
        send('♻️ 正在重启整机... 恢复后机器人自动发回执。\n⚠️ 3 分钟未收到回执 → 服务商面板 VNC。')
        time.sleep(1)
        sh('systemctl reboot', 10)
        return
    def run():
        try:
            out = p['fn']()
            send('✅ 完成: <b>%s</b>\n%s' % (esc(p['desc']), esc(str(out))[:500]),
                 ikb([[('⬅️ 返回主菜单', 'm:main')]]))
        except Exception as e:
            send('⚠️ 执行失败: <b>%s</b>\n%s' % (esc(p['desc']), esc(str(e)[:300])))
    threading.Thread(target=run, daemon=True).start()

def do_action(key):
    if key.startswith('restart:'):
        name = key.split(':', 1)[1]
        if name == 'multi':
            from concurrent.futures import ThreadPoolExecutor
            ids = slot_ids()
            with ThreadPoolExecutor(max_workers=10) as ex:
                ok = sum(1 for r in ex.map(
                    lambda s: sh('systemctl restart vpngate-tunnel@%d' % s, 30).returncode, ids)
                    if r == 0)
            _CACHE.pop('panel_text', None)
            return '多地区隧道重启: %d/%d 成功' % (ok, len(ids))
        sh('systemctl restart %s' % name, 60)
        return ('✅ %s 已重启' % name) if svc_active(name) else ('❌ %s 重启失败' % name)
    if key in ('startall', 'stopall'):
        from concurrent.futures import ThreadPoolExecutor
        verb = 'start' if key == 'startall' else 'stop'
        units = ['vpngate-slot@%d' % s for s in slot_ids()]
        if key == 'startall':
            sh('systemctl start s-ui %s vpngate-singbox' % CLOUDFLARED_SVC)
        with ThreadPoolExecutor(max_workers=10) as ex:
            list(ex.map(lambda u: sh('systemctl %s %s' % (verb, u), 20), units))
        _CACHE.pop('panel_text', None)
        return ('全部代理已启动(%d 槽)' % len(units)) if key == 'startall' else '全部槽位已停止'
    if key == 'memclean':
        sh('sync; echo 3 > /proc/sys/vm/drop_caches', 15)
        return '内存已清理,当前 %d%%' % mem_pct()
    if key == 'coordinator':
        return act_run('python3 /opt/vpngate-clean/coordinator.py', 900)
    return '未知动作'

def act_run(cmd, timeout=90):
    r = sh(cmd, timeout)
    return (r.stdout + r.stderr).strip()[-800:] or '(无输出)'

def sub_check():
    if not SUB_URL:
        # No URL configured: count nodes in the generated sub file.
        try:
            subfile = json.load(open('/opt/vpngate-clean/slots.json')).get('subfile') or ''
            n = open('/www/wwwroot/vpngate-sub/' + os.path.basename(subfile)).read().count('  - name:')
            return '%s /sub 生成文件: %d 个节点(理想 %d,少于 %d 表示有槽未实测合格,不凑数)' % (
                '✅' if 0 < n <= len(slot_ids()) else '⚪', n, len(slot_ids()), len(slot_ids()))
        except Exception:
            return '未配置 SUB_URL 且生成文件不可读,无法自检默认订阅 /sub'
    r = sh('curl -s -m 15 -- ' + shlex.quote(SUB_URL), 25)
    if r.returncode != 0 or not r.stdout:
        return '❌ /sub 拉取失败'
    n = r.stdout.count('  - name:')
    return '%s /sub: %d 个节点(理想 %d,少于 %d 表示有槽未实测合格,不凑数)' % (
        '✅' if 0 < n <= len(slot_ids()) else '❌', n, len(slot_ids()), len(slot_ids()))

def node_status():
    lines = ['📡 %d 槽当前出口(💯=严格100分)' % len(slot_ids())]
    for s in slot_ids():
        egress, score, cc = slot_state(s)
        lines.append('%s 槽%-2d %s: %s (score %s)' % (
            '💯' if score == 100 else '⚪', s, cc, egress or '无', score))
    return '\n'.join(lines)

# ---------------- 菜单 ----------------
M_MAIN = [[('🩺 一键体检', 'health:dial'), ('📊 实时面板', 'panel')],
          [('🛠 管理菜单', 'm:admin'), ('📈 趋势测速', 'm:trend')],
          [('📩 订阅链接', 'subs'), ('🔔 告警中心', 'm:alerts')],
          [('ℹ️ 使用说明', 'help')]]
# 菜单正文用长标题+说明行撑满气泡,使 inline 键盘全宽显示
MAIN_TEXT = ('🤖 <b>TG 掌上控制台 · 主菜单</b>\n'
             '有事先按 🩺 一键体检,其他功能点开按钮就会用。\n'
             '面板每小时自动刷新,告警异常会主动推送。')
ADMIN_TEXT = ('🛠 <b>管理菜单 · 全部功能</b>\n'
              '服务重启 / 节点切换 / 订阅自检 / 一键备份都在这里。\n'
              '⚠️ 维护模式含重启整机等高危操作,点前看清确认。')
ALERTS_TEXT = ('🔔 <b>告警中心 · 开关设置</b>\n'
               '重要告警关 = 全部不推;静默时段(1-8点)只压普通告警。\n'
               '点按钮立即切换并保存,弹窗会反馈当前状态。')
MAINT_TEXT = ('🧨 <b>维护模式 · 高风险操作</b>\n'
              '停止全部服务会让所有节点断线,重启整机断线 1-2 分钟。\n'
              '⚠️ 操作前请确认,执行后机器人会发回执。')
TREND_TEXT = ('📈 <b>趋势与测速 · 运行数据</b>\n'
              '趋势看 24 小时 CPU/内存,测速逐节点真实下载实测。')
SPEED_TEXT = ('🚀 <b>节点测速 · 15 秒下载实测</b>\n'
              '点直连或任意槽位开始测速,结果稍后发到本对话。')
SVC_TEXT = ('🖥 <b>服务管理 · 点服务名重启</b>\n'
            '单个服务点名重启,全部隧道/全部核心一键批量重启。\n'
            '重启期间对应节点会短暂断线,完成后有回执。')

def sub_text():
    n = len(slot_ids())
    return ('📩 <b>默认订阅 /sub</b>(%d 槽中实测严格100分的节点,'
            '理想 %d 个,少于 %d 不凑数)\n\n' % (n, n, n)
            + ('<code>' + html.escape(SUB_URL) + '</code>\n\n' if SUB_URL
               else '⚠️ 未配置 SUB_URL(在 bot.env 设置真实订阅链接后重启)\n\n')
            + '💡 换新设备:把这条链接粘进客户端即可')
def m_admin():
    # 两列紧凑布局:12 项 6 行,手机一屏看完,功能不丢
    return ikb([[('🖥 服务管理', 'svc'), ('🌏 节点切换', 'node')],
                [('🛡 封禁管理', 'f2b'), ('🌐 线路诊断', 'diag')],
                [('🔑 SSH记录', 'ssh:log'), ('🖥 进程TOP', 'top')],
                [('📩 订阅链接', 'subs'), ('📥 订阅自检', 'q:geocheck')],
                [('📦 一键备份', 'q:backup'), ('🧹 清理内存', 'q:memclean')],
                [('🧨 维护模式', 'm:maint'), ('⬅️ 返回主菜单', 'm:main')]])
def svc_menu():
    btns = [('▶️ ' + s, 'q:restart:' + s) for s in SVC_CORE]
    btns.append(('▶️ 全部隧道服务', 'q:restart:multi'))
    btns.append(('▶️ 全部核心服务', 'a:svc:restart-all'))
    rows = [btns[i:i + 2] for i in range(0, len(btns), 2)]
    rows.append([('⬅️ 返回管理菜单', 'm:admin')])
    return ikb(rows)
def node_menu():
    return ikb([[('🌏 协调器巡检', 'q:coordinator'), ('🛠 槽位轮换', 'slots')],
                [('📡 查看当前出口', 'node:status'), ('⬅️ 返回管理菜单', 'm:admin')]])
def maint_menu():
    return ikb([[('⛔ 停止全部服务', 'd:stopall'), ('▶️ 启动全部服务', 'a:startall')],
                [('♻️ 重启整机', 'd:reboot'), ('⬅️ 返回管理菜单', 'm:admin')]])
def trend_menu():
    return ikb([[('📈 趋势统计', 'trend'), ('🚀 节点测速', 'm:speed')], [('⬅️ 返回主菜单', 'm:main')]])
def speed_menu():
    rows = [[('🚀 直连测速', 'sp:0')]]
    row = []
    for s in slot_ids():
        cc = slot_cc(s)
        row.append(('🌏槽%d%s' % (s, ('·' + cc) if cc and cc != '?' else ''), 'sp:vpnm%d' % s))
        if len(row) == 2:
            rows.append(row); row = []
    if row:
        rows.append(row)
    rows.append([('⬅️ 返回趋势菜单', 'm:trend')])
    return ikb(rows)
def alerts_menu():
    imp = '开' if state_get('important', True) else '关'
    dai = '开' if state_get('daily', True) else '关'
    sil = '开' if state_get('silent', True) else '关'
    return ikb([[('🟡 重要告警: ' + imp, 't:important'), ('⚪ 每日日报: ' + dai, 't:daily')],
                [('🌙 静默时段: ' + sil, 't:silent'), ('📜 最近告警记录', 'alerts:log')],
                [('⬅️ 返回主菜单', 'm:main')]])
HELP = ('📖 <b>使用说明</b>\n\n'
        '🩺 <b>一键体检</b>: 真实拨测全部节点(逐节点实测 204),发现问题给修复按钮。\n\n'
        '📊 <b>实时面板</b>: 已置顶的消息每小时自动刷新,随时打开 TG 看最新状态。\n\n'
        '🛠 <b>管理</b>: 服务重启 / 换节点 / 订阅自检 / 维护模式(重启整机等高危操作)。\n\n'
        '📈 <b>趋势测速</b>: 24 小时 CPU/内存趋势、各节点真实测速。\n\n'
        '🛡 <b>封禁管理</b>: 查看/解封 fail2ban 封禁的 IP(误封自救)。\n'
        '🌐 <b>线路诊断</b>: 一键判断卡顿是线路拥塞还是 VPS 问题。\n'
        '📦 <b>一键备份</b>: 配置打包发到本对话(含凭据,勿转发)。\n'
        '🔔 <b>告警开关</b>: 重要告警关 = 全部不推;静默时段只压普通告警。\n\n'
        '🆘 <b>应急三步</b>:\n1. 体检 → 看哪个❌ → 点修复按钮\n'
        '2. 修不好 → 管理里重启对应服务\n'
        '3. 全没反应 → 服务商面板 VNC(死机只能这样救)\n\n'
        '⚠️ 重启整机后 3 分钟没收到机器人回执 → 服务商面板。\n\n'
        '⌨️ <b>斜杠命令</b>: /menu /panel /health /admin /node /svc /trend /alerts /sub /backup /help')

# ---------------- 更新处理 ----------------
LAST_CB = {'data': '', 'ts': 0.0}
SLOW_OPS = ('health:dial', 'health:fulldial', 'trend', 'node:status', 'alerts:log', 'diag')  # + sp:/q: 前缀在 route 内处理

def route_cb(data, qid, mid):
    now = time.time()
    if not data.startswith('t:') and data == LAST_CB['data'] and now - LAST_CB['ts'] < 1.2:
        API.call('answerCallbackQuery', {'callback_query_id': qid})
        return
    LAST_CB['data'] = data; LAST_CB['ts'] = now
    toast = None
    if data.startswith('t:'):
        names = {'important': '重要告警', 'daily': '每日日报', 'silent': '静默时段'}
        key = data[2:]
        if key in names:
            val = not state_get(key, True)
            state_set(key, val)   # 写唯一状态并落盘,菜单/告警引擎立即生效
            toast = '%s: %s' % (names[key], '开' if val else '关')
        else:
            toast = '未知开关'
    if data in SLOW_OPS or data.startswith('sp:'):
        toast = '⏳ 已开始,结果稍后更新'
    if qid:
        API.call('answerCallbackQuery', {'callback_query_id': qid, 'text': toast or '✓'})

    _nav = _CACHE.setdefault('nav', {})
    _nav[mid] = _nav.get(mid, 0) + 1
    _gen = _nav[mid]
    def show(text, kb=None):
        if not edit(mid, text, kb):
            send(text, kb)
    def show_async(fn, loading='⏳ 读取中,马上更新到这条消息...'):
        show(loading)
        def run():
            try:
                txt, kb = fn()
            except Exception as e:
                txt, kb = '⚠️ 读取失败: %s' % esc(str(e)[:200]), None
            if _nav.get(mid) == _gen:   # 用户已切走则不覆盖新菜单
                edit(mid, txt, kb)
        threading.Thread(target=run, daemon=True).start()

    if data in ('m:main', '/start'):
        show(MAIN_TEXT, ikb(M_MAIN))
    elif data == 'subs':
        send(sub_text())   # 单独发一条,方便长按复制
    elif data == 'help':
        show(HELP)
    elif data == 'health:quick':
        show_async(lambda: health_report())
    elif data in ('health:dial', 'health:fulldial'):
        show_async(lambda: health_report(dial_html(dial_run(full=(data == 'health:fulldial')))),
                   '⏳ <b>真实拨测中</b>:逐节点经隧道请求 generate_204,约 40 秒。\n结果会自动更新到这条消息。')
    elif data == 'panel':
        show_async(lambda: ('📌 <b>实时面板已发送并置顶</b>\n每小时自动刷新,点下方返回主菜单继续操作。'
                            if send_panel() else '⚠️ 面板发送失败,请稍后重试。',
                            ikb([[('⬅️ 返回主菜单', 'm:main')]])))
    elif data == 'm:admin':
        show(ADMIN_TEXT, m_admin())
    elif data == 'm:alerts':
        show(ALERTS_TEXT, alerts_menu())
    elif data == 'm:maint':
        show(MAINT_TEXT, maint_menu())
    elif data == 'm:trend':
        show(TREND_TEXT, trend_menu())
    elif data == 'm:speed':
        show(SPEED_TEXT, speed_menu())
    elif data == 'svc':
        show(SVC_TEXT, svc_menu())
    elif data == 'node':
        show('🌏 <b>节点切换 · %d 个槽位</b>\n协调器巡检一轮,或进槽位轮换手动换出口。\n查看当前出口可看每槽地区与严格100分状态。' % len(slot_ids()), node_menu())
    elif data == 'node:status':
        show_async(lambda: (node_status(), ikb([[('⬅️ 返回节点切换', 'node')]])),
                   '⏳ 正在读取各槽位出口状态,马上更新...')
    elif data == 'trend':
        show_async(lambda: (trends_text(), ikb([[('⬅️ 返回趋势菜单', 'm:trend')]])),
                   '⏳ 正在统计 24 小时趋势数据,马上更新...')
    elif data.startswith('sp:'):
        dev = data[3:]
        show_async(lambda: ('🚀 <b>测速结果</b>(15 秒下载实测)\n'
                            + speed_all(None if dev == '0' else dev),
                            ikb([[('⬅️ 返回节点测速', 'm:speed')]])),
                   '⏳ 测速中:15 秒下载实测,请稍等...')
    elif data == 'f2b':
        show_async(lambda: f2b_menu())
    elif data == 'diag':
        show_async(lambda: (diag_text(), ikb([[('⬅️ 返回管理菜单', 'm:admin')]])),
                   '⏳ 线路诊断中:并行 ping 3 个目标 ×10 次,约 10 秒...')
    elif data == 'ssh:log':
        show_async(lambda: (ssh_log_text(), ikb([[('⬅️ 返回管理菜单', 'm:admin')]])),
                   '⏳ 正在读取 SSH 登录记录,马上更新...')
    elif data == 'top':
        show_async(lambda: (top_text(), ikb([[('⬅️ 返回管理菜单', 'm:admin')]])))
    elif data == 'slots':
        show_async(lambda: ('🛠 <b>多地区槽位 · 出口轮换</b>\n每行一个槽位,点 🔄 严格重选该槽出口(只接受实测100分)。', slots_menu()))
    elif data == 'noop':
        pass
    elif data.startswith('q:rot:'):
        s = int(data[6:])
        ask_confirm('严格重选槽 %d 出口(只接受实测100分)' % s, lambda s=s: rotate_slot(s), danger=False)
    elif data.startswith('q:unban:'):
        ip = data[8:]
        ask_confirm('解封 IP ' + ip, lambda ip=ip: act_run('fail2ban-client set sshd unbanip ' + ip, 15), danger=False)
    elif data == 'q:backup':
        def do_backup():
            f = backup_file()
            if not f:
                send('❌ 备份打包失败')
                return
            okf = tg_file(f, '📦 VPS 配置备份 %s(含敏感凭据,勿转发)' % time.strftime('%F %H:%M'))
            send('✅ 备份文件已发到上方。' if okf else '❌ 备份文件发送失败')
        ask_confirm('打包关键配置并上传到此对话(含 UUID/密钥等敏感信息,勿转发)',
                    lambda: threading.Thread(target=do_backup, daemon=True).start(), danger=False)
    elif data.startswith('q:'):
        key = data[2:]
        desc = {'restart:' + s: '重启服务 ' + s for s in SVC_CORE}
        desc['restart:multi'] = '重启全部 %d 条多地区隧道' % len(slot_ids())
        desc['coordinator'] = '协调器巡检一轮(换国/欺诈分/s-ui 同步)'
        desc['geocheck'] = '订阅自检(HTTPS)'
        desc['memclean'] = '清理内存缓存'
        ask_confirm(desc.get(key, key), lambda k=key: do_action(k), danger=False)
    elif data.startswith('a:'):
        key = data[2:]
        if key in ('coordinator',):
            desc = {'coordinator': '协调器巡检一轮'}[key]
            ask_confirm(desc, lambda k=key: do_action(k), danger=False)
        elif key.startswith('start:'):
            s = key.split(':', 1)[1]
            ask_confirm('拉起服务 ' + s, lambda s=s: do_action('restart:' + s), danger=False)
        elif key == 'svc:restart-all':
            def ra():
                return '\n'.join(do_action('restart:' + x) for x in SVC_CORE + ['multi'])
            ask_confirm('重启全部核心服务', ra, danger=False)
        elif key == 'memclean':
            ask_confirm('清理内存缓存', lambda: do_action('memclean'), danger=False)
        elif key == 'startall':
            ask_confirm('启动全部代理服务(核心服务+全部槽位)', lambda: do_action('startall'), danger=False)
    elif data.startswith('d:'):
        what = data[2:]
        if what == 'reboot':
            ask_confirm('重启整机(全部节点断线 1-2 分钟)', lambda: do_action('reboot'), danger=True,
                        warn='⚠️ 重启后 3 分钟内未收到机器人回执 → 请到服务商面板 VNC 登录救援。')
        elif what == 'stopall':
            ask_confirm('停止全部代理服务(所有节点断线,面板保留)', lambda: do_action('stopall'), danger=True)
    elif data.startswith('ok:'):
        exec_pending(data[3:], mid)
    elif data.startswith('cx:'):
        p = PENDING.pop(data[3:], None)
        desc = ('<b>%s</b>' % esc(p['desc'])) if p else '该操作'
        if not edit(mid, '❌ 已取消: ' + desc + '\n按钮已移除,不会执行。', []):
            send('❌ 已取消。')
    elif data.startswith('d2:'):
        exec_pending(data[3:], mid)
    elif data.startswith('t:'):
        show(ALERTS_TEXT, alerts_menu())   # 开关已在上方切换并弹窗反馈
    elif data == 'alerts:log':
        show_async(lambda: ('📜 <b>最近告警记录</b>(最新 20 条)\n'
                            + esc(act_run('tail -20 %s/alerts.log 2>/dev/null || echo "(暂无告警记录)"' % BASE, 15)),
                            ikb([[('⬅️ 返回告警中心', 'm:alerts')]])),
                   '⏳ 正在读取最近告警记录,马上更新...')
    else:
        show('⚠️ 未知按钮,可能是旧消息的键盘。\n请点下方返回主菜单重新进入。', ikb([[('⬅️ 返回主菜单', 'm:main')]]))

def handle_update(u):
    msg = u.get('message') or {}
    cq = u.get('callback_query') or {}
    if cq:
        chat = (cq.get('message') or {}).get('chat', {}).get('id')
        if chat != OWNER:
            return
        if (cq.get('from') or {}).get('id') != OWNER:
            return
        mid = (cq.get('message') or {}).get('message_id')
        try:
            route_cb(cq.get('data', ''), cq.get('id'), mid)
        except Exception as e:
            log('route err %s: %s' % (cq.get('data'), e))
            send('⚠️ 操作失败: %s' % esc(str(e)[:200]))
    elif msg:
        if msg.get('chat', {}).get('id') != OWNER or (msg.get('from') or {}).get('id') != OWNER:
            return
        txt = (msg.get('text') or '').strip()
        cmd = txt.split()[0].split('@')[0].lower() if txt.startswith('/') else ''
        # 斜杠命令映射到既有按钮路由,功能与点按钮完全一致
        COMMANDS = {'/start': 'm:main', '/menu': 'm:main', '/panel': 'panel',
                    '/health': 'health:dial', '/admin': 'm:admin',
                    '/alerts': 'm:alerts', '/trend': 'm:trend', '/sub': 'subs',
                    '/backup': 'q:backup', '/help': 'help', '/node': 'node',
                    '/svc': 'svc', '/maint': 'm:maint', '/slots': 'slots'}
        if cmd in COMMANDS:
            route_cb(COMMANDS[cmd], None, None)
        elif cmd:
            send('⚠️ 未知命令 <code>%s</code>\n可用: /menu /panel /health /admin /node /svc /trend /alerts /sub /backup /help'
                 % esc(cmd), ikb(M_MAIN))
        elif '订阅' in txt or txt.lower() in ('sub', '链接'):
            send(sub_text())
        else:
            send(MAIN_TEXT, ikb(M_MAIN))

def main():
    log('=== bot v3.1 starting ===')
    API.call('deleteWebhook')
    API.call('setMyCommands', {'commands': [
        {'command': c, 'description': d} for c, d in [
            ('menu', '主菜单'), ('panel', '实时面板'), ('health', '一键体检'),
            ('admin', '管理菜单'), ('node', '节点切换'), ('slots', '槽位出口轮换'),
            ('svc', '服务管理'), ('trend', '趋势测速'), ('alerts', '告警中心'),
            ('sub', '订阅链接'), ('backup', '一键备份'), ('help', '使用说明')]]})
    me = API.call('getMe')
    log('bot: %s' % (me or {}).get('result', {}).get('username', '?'))
    db_init()
    if os.path.exists(BASE + '/reboot_pending'):
        ts = open(BASE + '/reboot_pending').read()
        os.remove(BASE + '/reboot_pending')
        txt, kb = health_report()
        send('✅ <b>VPS 已重启完成</b>(重启时间: %s)\n\n' % esc(ts) + txt, kb)
    else:
        send_panel()
        send('🤖 <b>TG 掌上控制台已上线 · 主菜单</b>\n有事先按 🩺 一键体检,其他功能点开按钮就会用。\n面板每小时自动刷新,告警异常会主动推送。', ikb(M_MAIN))
    threading.Thread(target=alert_loop, daemon=True).start()
    offset = 0
    while True:
        r = API.call('getUpdates', {'offset': offset, 'timeout': 50}, timeout=60)
        if not r:
            time.sleep(5)
            continue
        for u in r.get('result', []):
            offset = u['update_id'] + 1
            try:
                handle_update(u)
            except Exception as e:
                log('update err: %s' % e)

if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == 'health':
        txt, _ = health_report()
        print(re.sub(r'<[^>]+>', '', txt))
    else:
        main()
