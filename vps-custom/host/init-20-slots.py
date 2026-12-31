#!/usr/bin/env python3
"""Initialize a fresh 20-slot deployment (slots 0-19, ports 18090-18109).

Creates slots.json (entry credentials, only "slots"), slot-map.json
(only "slots"), one working directory per slot with the app scripts and
vpngate.env.  Refuses to overwrite an existing slots.json unless
--force (a timestamped backup is kept).  Secrets are generated on the
host and never printed.

Example:
  init-20-slots.py --worker-url https://sub.example.com/api/servers \
      --scam-url https://sub.example.com/api/scam \
      --sub-server argo.example.com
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
DEFAULT_COUNTRIES = ['JP', 'KR', 'JP', 'KR', 'JP', 'KR', 'US', 'TH', 'VN',
                     'ID', 'CA', 'AU', 'GB', 'DE', 'FR', 'NL', 'SG', 'TW',
                     'HK', 'MY']
APP_FILES = ['bestip_refresh.py', 'pick_strict.sh', 'build_running.sh',
             'ovpn-up.sh', 'ovpn-down.sh', 'verify_egress.py']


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
    ap.add_argument('--worker-url', default='')
    ap.add_argument('--scam-url', default='')
    ap.add_argument('--sub-server', default='argo.example.com')
    ap.add_argument('--subfile', default='clean.yaml')
    ap.add_argument('--countries', default=','.join(DEFAULT_COUNTRIES),
                    help='exactly 20 country codes, comma separated')
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args(argv)

    countries = [c.strip().upper() for c in args.countries.split(',') if c.strip()]
    if len(countries) != SLOT_COUNT or any(
            len(c) != 2 or not c.isalpha() for c in countries):
        print('countries must be exactly %d two-letter codes' % SLOT_COUNT)
        return 2
    counts = collections.Counter(countries)
    if max(counts.values()) > MAX_PER_COUNTRY:
        print('one country may hold at most %d slots' % MAX_PER_COUNTRY)
        return 2
    for name in APP_FILES:
        if not os.path.exists(os.path.join(args.app_dir, name)):
            print('app file missing: %s' % name)
            return 2

    os.makedirs(args.base, exist_ok=True)
    slots_path = os.path.join(args.base, 'slots.json')
    if os.path.exists(slots_path) and not args.force:
        print('slots.json already exists; use migrate-to-20.py for an '
              'existing deployment or --force to reinitialize')
        return 1
    if os.path.exists(slots_path):
        backup = slots_path + '.bak-%d' % int(time.time())
        shutil.copy2(slots_path, backup)
        os.chmod(backup, 0o600)
        print('backed up existing slots.json')

    creds, alloc, seen = [], [], collections.Counter()
    for i, cc in enumerate(countries):
        creds.append({'slot': i, 'port': 18090 + i,
                      'uuid': str(uuid.uuid4()),
                      'path': '/ws-' + secrets.token_urlsafe(18),
                      'server': args.sub_server})
        alloc.append({'slot': i, 'country': cc, 'offset': seen[cc],
                      'state': 'bound'})
        seen[cc] += 1
    atomic_json(slots_path, {'subfile': args.subfile, 'slots': creds})
    atomic_json(os.path.join(args.base, 'slot-map.json'), {'slots': alloc})

    for entry in alloc:
        i, cc = entry['slot'], entry['country']
        slot_dir = os.path.join(args.host, 'slots', str(i))
        os.makedirs(os.path.join(slot_dir, 'data'), exist_ok=True)
        for name in APP_FILES:
            dst = os.path.join(slot_dir, name)
            shutil.copy2(os.path.join(args.app_dir, name), dst)
            os.chmod(dst, 0o755)
        env_lines = [
            'VPNGATE_CC=' + cc,
            'SLOT_OFFSET=%d' % entry['offset'],
            'SLOT_INDEX=%d' % i,
            'POOL=12',
            'WORKER_API_TOKEN_FILE=/etc/vpngate-clean/worker-api-token',
        ]
        if args.worker_url:
            env_lines.append('VPNGATE_WORKER=' + args.worker_url)
        if args.scam_url:
            env_lines.append('WORKER_SCAM_URL=' + args.scam_url)
        env_path = os.path.join(slot_dir, 'vpngate.env')
        with open(env_path, 'w') as f:
            f.write('\n'.join(env_lines) + '\n')
        os.chmod(env_path, 0o600)
        with open(os.path.join(slot_dir, 'auth.txt'), 'w') as f:
            f.write('vpn\nvpn\n')
        os.chmod(os.path.join(slot_dir, 'auth.txt'), 0o600)
        with open(os.path.join(slot_dir, 'score.txt'), 'w') as f:
            f.write('0\n')
    print('initialized %d slots (0-%d, ports 18090-%d), countries %s'
          % (SLOT_COUNT, SLOT_COUNT - 1, 18090 + SLOT_COUNT - 1,
             ','.join('%s:%d' % kv for kv in sorted(counts.items()))))
    print('next: gen-singbox.py, setup-rules.sh, enable vpngate-slot@0..19, '
          'coordinator cron; subscription fills as slots verify at 100')
    return 0


if __name__ == '__main__':
    sys.exit(main())
