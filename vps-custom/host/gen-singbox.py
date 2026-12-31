#!/usr/bin/env python3
"""Generate sing-box config: exactly 20 VLESS+WS inbounds.

Each slot entry in slots.json carries its own slot id and listen port;
nothing assumes port == 18090 + index, so sparse slot numbering from a
migrated deployment works.  Routing mark is 354 + slot id.
Usage: gen-singbox.py [port_offset] [out_path] [slots_json]
"""
import json
import os
import sys

SLOT_COUNT = int(os.environ.get('VPNGATE_SLOT_COUNT', '20'))


def build_config(slots, offset=0):
    if len(slots) != SLOT_COUNT:
        raise ValueError('expected exactly %d slots, got %d' % (SLOT_COUNT, len(slots)))
    inbounds, outbounds, rules = [], [], []
    seen_slot, seen_port, seen_path = set(), set(), set()
    for sl in slots:
        i = sl.get('slot')
        port = sl.get('port')
        if not isinstance(i, int) or isinstance(i, bool) or i < 0:
            raise ValueError('bad slot id %r' % (i,))
        if not isinstance(port, int) or isinstance(port, bool) or not (1 <= port <= 65535):
            raise ValueError('bad port %r' % (port,))
        if not sl.get('uuid') or not sl.get('path'):
            raise ValueError('slot %d missing uuid/path' % i)
        if i in seen_slot or port in seen_port or sl['path'] in seen_path:
            raise ValueError('duplicate slot/port/path at slot %d' % i)
        seen_slot.add(i); seen_port.add(port); seen_path.add(sl['path'])
        inbounds.append({
            'type': 'vless', 'tag': 'in-%d' % i, 'listen': '127.0.0.1',
            'listen_port': port + offset,
            'users': [{'uuid': sl['uuid']}],
            'transport': {'type': 'ws', 'path': sl['path']},
        })
        outbounds.append({'type': 'direct', 'tag': 'out-%d' % i,
                          'routing_mark': 354 + i})
        rules.append({'inbound': ['in-%d' % i], 'outbound': 'out-%d' % i})
    return {
        'log': {'level': 'warn', 'timestamp': True},
        'dns': {'servers': [{'tag': 'local', 'type': 'local'}],
                'final': 'local', 'strategy': 'ipv4_only'},
        'inbounds': inbounds,
        'outbounds': outbounds,
        'route': {'rules': [{'ip_version': 6, 'action': 'reject'}] + rules,
                  'final': outbounds[0]['tag']},
    }


def main(argv):
    offset = int(argv[1]) if len(argv) > 1 else 0
    out = argv[2] if len(argv) > 2 else '/opt/vpngate-host/sing-box.json'
    slots_json = argv[3] if len(argv) > 3 else '/opt/vpngate-clean/slots.json'
    st = json.load(open(slots_json))
    cfg = build_config(st.get('slots') or [], offset)
    tmp = out + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(cfg, f, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, out)
    print('wrote', out, 'inbounds', len(cfg['inbounds']), 'offset', offset)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
