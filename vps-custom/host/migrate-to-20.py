#!/usr/bin/env python3
"""Migrate an existing deployment to exactly 20 multi-region slots.

Reads the legacy layout generically (main/main_kr entries plus every
slot list in slot-map.json / slots.json), keeps 20 entrances with
their existing slot ids, ports, UUIDs and WS paths — sparse numbering
is preserved, nothing assumes port == 18090 + index — and writes the
new layout: slots.json["slots"] and slot-map.json["slots"] only.

Selection without --keep is diversity-first in legacy order with the
per-country cap of 9; if fewer than 20 entrances exist, fresh ones
are created.  Old files are backed up (600).  --dry-run only prints
the plan.  Credentials are never printed.
"""
import argparse
import collections
import json
import os
import secrets
import shutil
import sys
import time
import uuid

SLOT_COUNT = 20
MAX_PER_COUNTRY = 9
DEFAULT_COUNTRIES = ['JP', 'KR', 'US', 'TH', 'VN', 'ID', 'CA', 'AU', 'GB',
                     'DE', 'FR', 'NL', 'SG', 'TW', 'HK', 'MY', 'PH', 'IN',
                     'BR', 'MX']
APP_FILES = ['bestip_refresh.py', 'pick_strict.sh', 'build_running.sh',
             'ovpn-up.sh', 'ovpn-down.sh', 'verify_egress.py']


def legacy_pairs(slotmap, creds_doc):
    """(alloc, cred) pairs in legacy order, whatever the list keys are."""
    alloc_seq = []
    for key in ('main', 'main_kr'):
        if isinstance(slotmap.get(key), dict):
            alloc_seq.append(slotmap[key])
    if isinstance(slotmap.get('slots'), list):
        alloc_seq.extend(slotmap['slots'])
    for key, value in slotmap.items():
        if key in ('main', 'main_kr', 'slots'):
            continue
        if isinstance(value, list):
            alloc_seq.extend(v for v in value if isinstance(v, dict))
    cred_seq = []
    if isinstance(creds_doc.get('slots'), list):
        cred_seq.extend(creds_doc['slots'])
    for key, value in creds_doc.items():
        if key == 'slots':
            continue
        if isinstance(value, list):
            cred_seq.extend(v for v in value
                            if isinstance(v, dict) and v.get('uuid'))
    # Pair by explicit slot id (or port-derived id) first; only fall
    # back to sequence order for entries carrying neither, so a key
    # order difference between the two files cannot misalign creds.
    def cred_slot(cred):
        if isinstance(cred.get('slot'), int) and not isinstance(cred.get('slot'), bool):
            return cred['slot']
        if isinstance(cred.get('port'), int):
            return cred['port'] - 18090
        return None

    cred_by_slot = {}
    for cred in cred_seq:
        cs = cred_slot(cred)
        if cs is not None and cs not in cred_by_slot:
            cred_by_slot[cs] = cred
    used_cred_ids = set()
    pairs = []
    for idx, alloc in enumerate(alloc_seq):
        slot = alloc.get('slot')
        if not isinstance(slot, int) or isinstance(slot, bool):
            slot = None
        cred = cred_by_slot.get(slot) if slot is not None else None
        if cred is not None and id(cred) in used_cred_ids:
            cred = None
        if cred is None:
            cred = next((c for c in cred_seq if id(c) not in used_cred_ids
                         and cred_slot(c) is None), None)
        if cred is None or not cred.get('uuid') or not cred.get('path'):
            continue
        used_cred_ids.add(id(cred))
        if slot is None:
            slot = cred_slot(cred)
        if slot is None:
            slot = idx
        pairs.append({'slot': slot, 'alloc': alloc, 'cred': cred})
    return pairs


def select(pairs, keep_ids):
    """Diversity-first selection of exactly SLOT_COUNT pairs."""
    if keep_ids is not None:
        by_id = {p['slot']: p for p in pairs}
        missing = [i for i in keep_ids if i not in by_id]
        if missing or len(keep_ids) != SLOT_COUNT or len(set(keep_ids)) != SLOT_COUNT:
            raise ValueError('--keep must list exactly %d existing slot ids '
                             '(missing %s)' % (SLOT_COUNT, missing))
        return [by_id[i] for i in keep_ids], []
    chosen, warnings = [], []
    counts = collections.Counter()
    used_slot, used_port, used_path = set(), set(), set()
    # Diversity-first greedy: always take the earliest remaining pair
    # whose country is currently least represented (cap 9 hard).
    remaining = list(pairs)
    while len(chosen) < SLOT_COUNT and remaining:
        best = None
        for p in remaining:
            cc = (p['alloc'].get('country') or '').upper()
            if len(cc) != 2 or not cc.isalpha():
                continue
            if counts[cc] >= MAX_PER_COUNTRY:
                continue
            if p['slot'] in used_slot or p['cred'].get('port') in used_port \
                    or p['cred'].get('path') in used_path:
                continue
            if best is None or counts[cc] < counts[
                    (best['alloc'].get('country') or '').upper()]:
                best = p
        if best is None:
            break
        remaining.remove(best)
        cc = (best['alloc'].get('country') or '').upper()
        chosen.append(best)
        counts[cc] += 1
        used_slot.add(best['slot'])
        used_port.add(best['cred'].get('port'))
        used_path.add(best['cred'].get('path'))
    if len(chosen) < SLOT_COUNT:
        warnings.append('only %d legacy entrances within the country cap; '
                        'fresh diverse entrances will top up to %d'
                        % (len(chosen), SLOT_COUNT))
    return chosen, warnings


def atomic_json(path, obj, mode=0o600):
    tmp = path + '.tmp'
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode), 'w') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write('\n')
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default='/opt/vpngate-clean')
    ap.add_argument('--host', default='/opt/vpngate-host')
    ap.add_argument('--app-dir', default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), '..', 'clean'))
    ap.add_argument('--keep', default='',
                    help='comma-separated slot ids to keep (exactly 20)')
    ap.add_argument('--scam-url', default='')
    ap.add_argument('--sub-server', default='')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args(argv)

    slotmap = json.load(open(os.path.join(args.base, 'slot-map.json')))
    creds_doc = json.load(open(os.path.join(args.base, 'slots.json')))
    if set(slotmap) == {'slots'} and set(creds_doc) <= {'subfile', 'slots'} \
            and len(slotmap.get('slots') or []) == SLOT_COUNT \
            and len(creds_doc.get('slots') or []) == SLOT_COUNT:
        print('already in 20-slot layout; nothing to migrate')
        return 0
    pairs = legacy_pairs(slotmap, creds_doc)
    if not pairs:
        print('no legacy slot entrances found')
        return 1
    keep_ids = None
    if args.keep:
        keep_ids = [int(x) for x in args.keep.split(',') if x.strip()]
    try:
        chosen, warnings = select(pairs, keep_ids)
    except ValueError as e:
        print(str(e))
        return 2

    # Top up with fresh entrances when the legacy deployment had < 20.
    used_slot = {p['slot'] for p in chosen}
    used_port = {p['cred'].get('port') for p in chosen}
    counts = collections.Counter(
        (p['alloc'].get('country') or '').upper() for p in chosen)
    fresh = []
    next_slot = 0
    while len(chosen) + len(fresh) < SLOT_COUNT:
        while next_slot in used_slot:
            next_slot += 1
        port = 18090 + next_slot
        while port in used_port:
            port += 1
        cc = next((c for c in DEFAULT_COUNTRIES
                   if counts[c] < MAX_PER_COUNTRY), 'JP')
        fresh.append({'slot': next_slot,
                      'alloc': {'slot': next_slot, 'country': cc, 'offset': 0},
                      'cred': {'slot': next_slot, 'port': port,
                               'uuid': str(uuid.uuid4()),
                               'path': '/ws-' + secrets.token_urlsafe(18)}})
        used_slot.add(next_slot)
        used_port.add(port)
        counts[cc] += 1
        next_slot += 1
    chosen = chosen + fresh
    chosen.sort(key=lambda p: p['slot'])
    dropped = [p['slot'] for p in pairs if p not in chosen]
    print('keep slots %s' % [p['slot'] for p in chosen])
    print('drop slots %s' % dropped)
    print('countries %s' % ','.join(
        '%s:%d' % kv for kv in sorted(collections.Counter(
            (p['alloc'].get('country') or '').upper() for p in chosen).items())))
    for w in warnings:
        print('warning: ' + w)
    if args.dry_run:
        print('dry-run: no files written')
        return 0

    ts = int(time.time())
    for name in ('slot-map.json', 'slots.json'):
        src = os.path.join(args.base, name)
        backup = src + '.bak-%d' % ts
        shutil.copy2(src, backup)
        os.chmod(backup, 0o600)

    creds, alloc = [], []
    seen = collections.Counter()
    for p in chosen:
        cc = (p['alloc'].get('country') or '').upper()
        cred = {'slot': p['slot'], 'port': p['cred']['port'],
                'uuid': p['cred']['uuid'], 'path': p['cred']['path']}
        server = p['cred'].get('server') or args.sub_server
        if server:
            cred['server'] = server
        creds.append(cred)
        entry = {'slot': p['slot'], 'country': cc,
                 'offset': int(p['alloc'].get('offset') or seen[cc]),
                 'state': 'bound'}
        if p['alloc'].get('name_override'):
            entry['name_override'] = p['alloc']['name_override']
        alloc.append(entry)
        seen[cc] += 1
    atomic_json(os.path.join(args.base, 'slots.json'),
                {'subfile': creds_doc.get('subfile') or 'clean.yaml',
                 'slots': creds})
    atomic_json(os.path.join(args.base, 'slot-map.json'), {'slots': alloc})

    for entry in alloc:
        slot_dir = os.path.join(args.host, 'slots', str(entry['slot']))
        os.makedirs(os.path.join(slot_dir, 'data'), exist_ok=True)
        for name in APP_FILES:
            src = os.path.join(args.app_dir, name)
            if os.path.exists(src):
                dst = os.path.join(slot_dir, name)
                shutil.copy2(src, dst)
                os.chmod(dst, 0o755)
        env_path = os.path.join(slot_dir, 'vpngate.env')
        lines = []
        try:
            lines = open(env_path).read().splitlines()
        except OSError:
            pass
        kept = []
        for ln in lines:
            key = ln.split('=', 1)[0].strip()
            if key.endswith('_FALLBACK') or key in (
                    'VPNGATE_CC', 'SLOT_OFFSET', 'SLOT_INDEX'):
                continue
            if key == 'WORKER_SCAM_URL' and args.scam_url:
                continue
            kept.append(ln)
        kept += ['VPNGATE_CC=' + entry['country'],
                 'SLOT_OFFSET=%d' % entry['offset'],
                 'SLOT_INDEX=%d' % entry['slot']]
        if args.scam_url:
            kept.append('WORKER_SCAM_URL=' + args.scam_url)
        with open(env_path, 'w') as f:
            f.write('\n'.join(kept) + '\n')
        os.chmod(env_path, 0o600)
        if not os.path.exists(os.path.join(slot_dir, 'auth.txt')):
            with open(os.path.join(slot_dir, 'auth.txt'), 'w') as f:
                f.write('vpn\nvpn\n')
            os.chmod(os.path.join(slot_dir, 'auth.txt'), 0o600)
    print('migrated to 20 slots; backups kept beside slot-map.json/slots.json')
    print('next: gen-singbox.py, setup-rules.sh, restart slot agents for '
          'kept ids, stop agents/tunnels for dropped ids, coordinator cron')
    return 0


if __name__ == '__main__':
    sys.exit(main())
