#!/usr/bin/env python3
"""Generate sing-box config: 31 VLESS+WS inbounds (127.0.0.1:18090+i),
each routed to a direct outbound with routing_mark 354+i (slot tunnel).
Usage: gen-singbox.py [port_offset] [out_path]"""
import json, os, sys
offset = int(sys.argv[1]) if len(sys.argv) > 1 else 0
out = sys.argv[2] if len(sys.argv) > 2 else '/opt/vpngate-host/sing-box.json'
st = json.load(open('/opt/vpngate-clean/slots.json'))
slots = st['slots'] + st['bemby_slots']
import sys
if not slots: sys.exit('no slots in slots.json')
inbounds, outbounds, rules = [], [], []
for sl in slots:
    i = sl['port'] - 18090
    if i < 0: sys.exit(f"bad port {sl['port']}")
    inbounds.append({
        'type': 'vless', 'tag': f'in-{i}', 'listen': '127.0.0.1',
        'listen_port': 18090 + i + offset,
        'users': [{'uuid': sl['uuid']}],
        'transport': {'type': 'ws', 'path': sl['path']},
    })
    outbounds.append({'type': 'direct', 'tag': f'out-{i}', 'routing_mark': 354 + i})
    rules.append({'inbound': [f'in-{i}'], 'outbound': f'out-{i}'})
cfg = {
    'log': {'level': 'warn', 'timestamp': True},
    'dns': {'servers': [{'tag': 'local', 'type': 'local'}], 'final': 'local', 'strategy': 'ipv4_only'},
    'inbounds': inbounds,
    'outbounds': outbounds,
    'route': {'rules': [{'ip_version': 6, 'action': 'reject'}] + rules, 'final': 'out-0'},
}
tmp = out + '.tmp'
with open(tmp, 'w') as f:
    json.dump(cfg, f, indent=1)
os.chmod(tmp, 0o600)
os.replace(tmp, out)
print('wrote', out, 'inbounds', len(inbounds), 'offset', offset)
