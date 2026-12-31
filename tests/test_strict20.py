#!/usr/bin/env python3
"""Strict-20 test matrix.  Run: python3 -m unittest discover -s tests -v
No network: Worker fetch, ip-api and fraud lookups are stubbed."""
import base64
import collections
import importlib.util
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEGACY = 'bem' + 'by'  # legacy second-group name, kept out of the repo text


def load_module(name, path, env=None):
    old = {}
    for k, v in (env or {}).items():
        old[k] = os.environ.get(k)
        os.environ[k] = v
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def row(ip, cc, clean=100, proxy=False, hosting=False, speed=10_000_000,
        ping=50, uptime=40 * 86400000):
    return {'ip': ip, 'cc': cc, 'clean': clean, 'proxy': proxy,
            'hosting': hosting, 'speed': speed, 'ping': ping,
            'score': 1000, 'isp': 'Example ISP', 'uptime': uptime}


class CoordinatorChooseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.coord = load_module(
            'coordinator', os.path.join(ROOT, 'vps-custom/clean/coordinator.py'),
            {'VPNGATE_CLEAN_BASE': cls.tmp,
             'VPNGATE_HOST_SLOTS': os.path.join(cls.tmp, 'slots')})

    def test_diversity_unused_country_first(self):
        pool = {'KR': [row('1.1.1.%d' % i, 'KR') for i in range(5)],
                'TH': [row('2.2.2.2', 'TH')]}
        cc, _ = self.coord.choose_replacement(pool, {'KR': 3}, {}, 1000, set())
        self.assertEqual(cc, 'TH')

    def test_japan_allowed_as_ordinary_country(self):
        pool = {'JP': [row('1.1.1.1', 'JP')], 'KR': [row('2.2.2.2', 'KR')]}
        cc, _ = self.coord.choose_replacement(pool, {'KR': 2}, {}, 1000, set())
        self.assertEqual(cc, 'JP')

    def test_country_cap_eight_hard(self):
        pool = {'JP': [row('1.1.1.1', 'JP')], 'KR': [row('2.2.2.2', 'KR')]}
        cc, _ = self.coord.choose_replacement(
            pool, {'JP': 8, 'KR': 7}, {}, 1000, set())
        self.assertEqual(cc, 'KR')
        self.assertIsNone(self.coord.choose_replacement(
            pool, {'JP': 8, 'KR': 8}, {}, 1000, set()))

    def test_cooldown_excludes_country(self):
        pool = {'JP': [row('1.1.1.1', 'JP')], 'KR': [row('2.2.2.2', 'KR')]}
        cc, _ = self.coord.choose_replacement(
            pool, {}, {'JP': 2000}, 1000, set())
        self.assertEqual(cc, 'KR')
        self.assertIsNone(self.coord.choose_replacement(
            pool, {}, {'JP': 2000, 'KR': 2000}, 1000, set()))

    def test_only_strict_100_rows_count(self):
        bad = [row('1.1.1.1', 'JP', clean=99),
               row('1.1.1.2', 'JP', clean=55),
               row('1.1.1.3', 'JP', proxy=True),
               row('1.1.1.4', 'JP', hosting=True),
               row('1.1.1.5', 'JP', clean=None),
               row('1.1.1.6', 'JP', clean='100'),
               row('1.1.1.7', 'JP', proxy=None)]
        self.assertIsNone(self.coord.choose_replacement(
            {'JP': bad}, {}, {}, 1000, set()))

    def test_excluded_ips_skipped_and_offset_staggers(self):
        pool = {'JP': [row('1.1.1.%d' % i, 'JP') for i in range(4)]}
        cc, off = self.coord.choose_replacement(pool, {'JP': 1}, {}, 1000, set())
        self.assertEqual((cc, off), ('JP', 1))
        cc, off = self.coord.choose_replacement(
            pool, {'JP': 1}, {}, 1000, {'1.1.1.1'})
        self.assertEqual(off, 2)

    def test_validate_slotmap_exactly_20(self):
        good = {'slots': [{'slot': i, 'country': 'JP'} for i in range(20)]}
        self.assertTrue(self.coord.validate_slotmap(good))
        self.assertFalse(self.coord.validate_slotmap(
            {'slots': good['slots'][:19]}))
        dup = {'slots': [{'slot': 0, 'country': 'JP'}] * 20}
        self.assertFalse(self.coord.validate_slotmap(dup))


class VerifyEgressTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_module('verify_egress', os.path.join(
            ROOT, 'vps-custom/clean/verify_egress.py'))

    def rec(self, **kw):
        base = {'status': 'success', 'countryCode': 'JP', 'proxy': False,
                'hosting': False, 'mobile': False, 'type': 'isp',
                'isp': 'Example ISP', 'org': '', 'as': '', 'asname': ''}
        base.update(kw)
        return base

    def test_accept_exact_100(self):
        out = self.mod.evaluate(self.rec(), 'JP')
        self.assertTrue(out['ok'])
        self.assertEqual(out['clean'], 100)

    def test_reject_99_and_below(self):
        # business type costs 6 -> clean 94; org keyword capped at 10 -> 90
        self.assertFalse(self.mod.evaluate(self.rec(type='business'), 'JP')['ok'])
        out = self.mod.evaluate(self.rec(isp='Example Hosting'), 'JP')
        self.assertEqual(out['clean'], 90)
        self.assertFalse(out['ok'])

    def test_reject_proxy_hosting(self):
        self.assertEqual(self.mod.evaluate(self.rec(proxy=True), 'JP')['reason'],
                         'proxy')
        self.assertEqual(self.mod.evaluate(self.rec(hosting=True), 'JP')['reason'],
                         'hosting')

    def test_reject_country_mismatch(self):
        out = self.mod.evaluate(self.rec(countryCode='KR'), 'JP')
        self.assertEqual(out['reason'], 'egress_country_mismatch')

    def test_score_unknown_fail_closed(self):
        for bad in (None, {}, self.rec(proxy=None), self.rec(hosting='no'),
                    self.rec(status='fail'), self.rec(mobile=None)):
            out = self.mod.evaluate(bad, 'JP')
            self.assertFalse(out['ok'])
            self.assertEqual(out['reason'], 'score_unknown')

    def test_missing_bound_cc_fail_closed(self):
        self.assertFalse(self.mod.evaluate(self.rec(), '')['ok'])

    def test_egress_mismatch_needs_fraud_gate(self):
        mod = self.mod
        orig_ipapi, orig_scam = mod.fetch_ipapi, mod.fetch_scam
        mod.fetch_ipapi = lambda ip: self.rec()
        try:
            mod.fetch_scam = lambda ip: None
            self.assertEqual(mod.main(['x', '9.9.9.9', 'JP', '1.1.1.1']), 1)
            mod.fetch_scam = lambda ip: 25
            self.assertEqual(mod.main(['x', '9.9.9.9', 'JP', '1.1.1.1']), 1)
            mod.fetch_scam = lambda ip: 24
            self.assertEqual(mod.main(['x', '9.9.9.9', 'JP', '1.1.1.1']), 0)
            # same IP as candidate: candidate score already strict
            mod.fetch_scam = lambda ip: None
            self.assertEqual(mod.main(['x', '1.1.1.1', 'JP', '1.1.1.1']), 0)
        finally:
            mod.fetch_ipapi, mod.fetch_scam = orig_ipapi, orig_scam


class BestipTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.mod = load_module('bestip_refresh', os.path.join(
            ROOT, 'vps-custom/clean/bestip_refresh.py'),
            {'VPNGATE_DIR': cls.tmp, 'VPNGATE_CC': 'JP'})

    def cand(self, ip, **kw):
        cfg = base64.b64encode(b'client\nproto tcp\n<ca>\nx\n</ca>\n').decode()
        r = row(ip, 'JP', **kw)
        r.update(b64=cfg, src='worker')
        return r

    def test_rank_only_strict_100(self):
        rows = [self.cand('1.1.1.1'), self.cand('1.1.1.2', clean=99),
                self.cand('1.1.1.3', clean=55),
                self.cand('1.1.1.4', proxy=True),
                self.cand('1.1.1.5', hosting=True),
                self.cand('1.1.1.6', clean=None),
                self.cand('1.1.1.7', speed=1000)]
        top = self.mod.rank(rows, 'JP')
        self.assertEqual([r['ip'] for r in top], ['1.1.1.1'])

    def test_bound_cc_missing_no_default(self):
        old = os.environ.pop('VPNGATE_CC', None)
        try:
            self.assertEqual(self.mod.bound_cc(), '')
            self.assertEqual(self.mod.rank([self.cand('1.1.1.1')], ''), [])
        finally:
            if old is not None:
                os.environ['VPNGATE_CC'] = old


class GenSubTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_module('gen_clean_sub', os.path.join(
            ROOT, 'vps-custom/clean/gen-clean-sub.py'))

    def build(self, tmp, mutate=None):
        host = os.path.join(tmp, 'slots')
        alloc, creds = [], []
        countries = ['JP'] * 3 + ['KR'] * 3 + ['US', 'TH', 'VN', 'ID', 'CA',
                      'AU', 'GB', 'DE', 'FR', 'NL', 'SG', 'TW', 'HK', 'MY']
        now = int(time.time())
        for i, cc in enumerate(countries):
            alloc.append({'slot': i, 'country': cc, 'offset': 0})
            creds.append({'slot': i, 'port': 18090 + i,
                          'uuid': 'uuid-%d' % i, 'path': '/ws-%d' % i,
                          'server': 'argo.example.com'})
            d = os.path.join(host, str(i))
            os.makedirs(d)
            egress = '10.0.0.%d' % (i + 1)
            files = {'score.txt': '100', 'exit_cc.txt': cc,
                     'egress.txt': egress,
                     'health-state.json': json.dumps(
                         {'ts': now, 'cc': cc, 'ok': 1, 'egress': egress})}
            if mutate:
                mutate(i, files, now)
            for name, content in files.items():
                open(os.path.join(d, name), 'w').write(content)
        return alloc, creds, host

    def test_subscription_only_measured_100(self):
        with tempfile.TemporaryDirectory() as tmp:
            def mutate(i, files, now):
                if i == 0:
                    files['score.txt'] = '99'
                elif i == 1:
                    files['score.txt'] = '55'
                elif i == 2:
                    files['exit_cc.txt'] = 'KR'
                elif i == 3:
                    files['health-state.json'] = json.dumps(
                        {'ts': now - 10000, 'cc': 'KR', 'ok': 1,
                         'egress': '10.0.0.4'})
                elif i == 4:
                    files['egress.txt'] = '10.0.0.6'  # duplicate of slot 5
                    files['health-state.json'] = json.dumps(
                        {'ts': now, 'cc': 'KR', 'ok': 1, 'egress': '10.0.0.6'})
                elif i == 6:
                    files['score.txt'] = 'garbage'
            alloc, creds, host = self.build(tmp, mutate)
            out = os.path.join(tmp, 'out')
            result = self.mod.generate(alloc, creds, 'clean.yaml',
                                       host_slots=host, out_dir=out)
            self.assertEqual(len(result['nodes']), 14)
            self.assertTrue(all(n['score'] == 100 for n in result['nodes']))
            reasons = {e['slot']: e['reason'] for e in result['excluded']}
            self.assertEqual(sorted(reasons), [0, 1, 2, 3, 5, 6])
            self.assertIn('score_not_100', reasons[0])
            self.assertIn('exit_country_mismatch', reasons[2])
            self.assertIn('health_stale', reasons[3])
            self.assertIn('duplicate_egress', reasons[5])
            yaml = open(os.path.join(out, 'clean.yaml')).read()
            self.assertEqual(yaml.count('  - name:'), 14)
            txt = base64.b64decode(open(os.path.join(out, 'clean.txt')).read())
            self.assertEqual(len(txt.decode().splitlines()), 14)
            cfg = json.load(open(os.path.join(out, 'clean.json')))
            vless = [o for o in cfg['outbounds'] if o['type'] == 'vless']
            self.assertEqual(len(vless), 14)

    def test_empty_subscription_never_padded(self):
        yaml, txt, js = self.mod.render([])
        self.assertEqual(yaml, 'proxies: []\n')
        self.assertEqual(txt, '')
        self.assertEqual(json.loads(js)['route']['final'], 'direct')

    def test_requires_exactly_20(self):
        with tempfile.TemporaryDirectory() as tmp:
            alloc, creds, host = self.build(tmp)
            with self.assertRaises(ValueError):
                self.mod.generate(alloc[:19], creds, 'clean.yaml',
                                  host_slots=host, out_dir=tmp)


class SingboxTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_module('gen_singbox', os.path.join(
            ROOT, 'vps-custom/host/gen-singbox.py'))

    def test_exactly_20_sparse_ports(self):
        slots = [{'slot': i * 2, 'port': 19000 + i * 3,
                  'uuid': 'u%d' % i, 'path': '/ws-%d' % i} for i in range(20)]
        cfg = self.mod.build_config(slots)
        self.assertEqual(len(cfg['inbounds']), 20)
        self.assertEqual(cfg['inbounds'][1]['listen_port'], 19003)
        self.assertEqual(cfg['outbounds'][1]['routing_mark'], 354 + 2)
        with self.assertRaises(ValueError):
            self.mod.build_config(slots[:19])
        dup = [dict(s) for s in slots]
        dup[1]['port'] = dup[0]['port']
        with self.assertRaises(ValueError):
            self.mod.build_config(dup)


class SuiSyncTest(unittest.TestCase):
    def test_register_exactly_20_delete_extras_blob(self):
        with tempfile.TemporaryDirectory() as tmp:
            coord = load_module(
                'coordinator_sui',
                os.path.join(ROOT, 'vps-custom/clean/coordinator.py'),
                {'VPNGATE_CLEAN_BASE': tmp,
                 'VPNGATE_HOST_SLOTS': os.path.join(tmp, 'slots')})
            creds = [{'slot': i, 'port': 18090 + i, 'uuid': 'uuid-%d' % i,
                      'path': '/ws-%d' % i, 'server': 'argo.example.com'}
                     for i in range(20)]
            json.dump({'subfile': 'clean.yaml', 'slots': creds},
                      open(os.path.join(tmp, 'slots.json'), 'w'))
            alloc = [{'slot': i, 'country': 'JP' if i < 10 else 'KR'}
                     for i in range(20)]
            for a in alloc:
                d = os.path.join(tmp, 'slots', str(a['slot']))
                os.makedirs(d)
                open(os.path.join(d, 'exit_cc.txt'), 'w').write(a['country'])
            db = os.path.join(tmp, 's-ui.db')
            con = sqlite3.connect(db)
            con.execute('create table outbounds(id integer primary key, '
                        'tag text unique, options blob)')
            # 18 of 20 present (as TEXT), plus an extra and a duplicate
            for i in range(18):
                opts = json.dumps({'server': 'old.example.com',
                                   'uuid': 'stale',
                                   'transport': {'type': 'ws',
                                                 'path': '/ws-%d' % i}})
                con.execute('insert into outbounds(tag,options) values(?,?)',
                            ('old-%d' % i, opts))
            con.execute('insert into outbounds(tag,options) values(?,?)',
                        ('extra', json.dumps(
                            {'transport': {'type': 'ws', 'path': '/other'}})))
            con.execute('insert into outbounds(tag,options) values(?,?)',
                        ('dup', json.dumps(
                            {'transport': {'type': 'ws', 'path': '/ws-0'}})))
            con.commit(); con.close()
            coord.SUI_DB = db
            coord.SLOTS_JSON = os.path.join(tmp, 'slots.json')
            changed = coord.sync_sui_titles({'slots': alloc}, restart=False)
            self.assertTrue(changed)
            con = sqlite3.connect(db)
            rows = con.execute(
                'select tag, options, typeof(options) from outbounds '
                'order by id').fetchall()
            con.close()
            self.assertEqual(len(rows), 20)
            self.assertTrue(all(r[2] == 'blob' for r in rows))
            paths = [json.loads(r[1])['transport']['path'] for r in rows]
            self.assertEqual(sorted(paths), sorted('/ws-%d' % i for i in range(20)))
            uuids = [json.loads(r[1])['uuid'] for r in rows]
            self.assertEqual(sorted(uuids), sorted('uuid-%d' % i for i in range(20)))
            # grouped title order: JP group first, numbered
            self.assertIn('日本家宽1', rows[0][0])
            self.assertIn('韩国家宽1', rows[10][0])
            # second run is a no-op
            self.assertFalse(coord.sync_sui_titles({'slots': alloc},
                                                   restart=False))


class ScamTest(unittest.TestCase):
    def test_all_20_covered_two_rounds_dirty_repick(self):
        with tempfile.TemporaryDirectory() as tmp:
            coord = load_module(
                'coordinator_scam',
                os.path.join(ROOT, 'vps-custom/clean/coordinator.py'),
                {'VPNGATE_CLEAN_BASE': tmp,
                 'VPNGATE_HOST_SLOTS': os.path.join(tmp, 'slots')})
            alloc = [{'slot': i, 'country': 'JP', 'offset': 0}
                     for i in range(20)]
            egress = {i: '10.0.1.%d' % (i + 1) for i in range(20)}
            state = {'scam_slots': {'19': {'ip': egress[19],
                                           'dirty_count': 1}}}
            coord.fetch_scam_score = lambda ip: 30 if ip == egress[19] else 5
            picked = []
            coord.refresh_and_pick = lambda slot: (picked.append(slot['slot']),
                                                   (True, 'picked'))[1]
            coord.verify_picked = lambda slot, cc, others: (True, '10.9.9.9')
            coord.sync_sui_titles = lambda slotmap: False
            coord.run_gen_sub = lambda: True
            coord.apply_binding = lambda slot, cc, off, ex: None
            # last-pick cooldown: slot dir has no file -> slot_exec cat fails
            os.makedirs(os.path.join(tmp, 'slots', '19'))
            open(os.path.join(tmp, 'slots', '19', 'last-pick-attempt.ts'),
                 'w').write('0')
            now = int(time.time())
            self.assertTrue(coord.check_scam({'slots': alloc}, state,
                                             egress, now))
            self.assertEqual(picked, [19])
            # unknown never counts dirty
            coord.fetch_scam_score = lambda ip: None
            state2 = {}
            self.assertFalse(coord.check_scam({'slots': alloc}, state2,
                                              egress, now))


class InitMigrateTest(unittest.TestCase):
    def run_script(self, name, *args):
        return subprocess.run(
            [sys.executable, os.path.join(ROOT, 'vps-custom/host', name),
             *args], capture_output=True, text=True)

    def test_init_contiguous_20(self):
        with tempfile.TemporaryDirectory() as tmp:
            base, host = os.path.join(tmp, 'base'), os.path.join(tmp, 'host')
            r = self.run_script('init-20-slots.py', '--base', base,
                                '--host', host,
                                '--worker-url', 'https://sub.example.com/api/servers',
                                '--scam-url', 'https://sub.example.com/api/scam')
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            creds = json.load(open(os.path.join(base, 'slots.json')))
            self.assertEqual(set(creds), {'subfile', 'slots'})
            self.assertEqual([c['slot'] for c in creds['slots']],
                             list(range(20)))
            self.assertEqual([c['port'] for c in creds['slots']],
                             list(range(18090, 18110)))
            slotmap = json.load(open(os.path.join(base, 'slot-map.json')))
            self.assertEqual(set(slotmap), {'slots'})
            counts = collections.Counter(s['country'] for s in slotmap['slots'])
            self.assertLessEqual(max(counts.values()), 9)
            env = open(os.path.join(host, 'slots', '0', 'vpngate.env')).read()
            self.assertIn('VPNGATE_CC=', env)
            self.assertTrue(os.path.exists(os.path.join(
                host, 'slots', '19', 'verify_egress.py')))

    def legacy_docs(self, base):
        # 31 legacy entrances, sparse ids/ports, JP/KR heavy
        countries = (['JP'] + ['KR'] + ['KR'] * 4 + ['TH', 'VN', 'US', 'ID']
                     + ['JP'] * 9 + ['KR'] * 6 + ['CA', 'AU', 'GB', 'DE',
                     'FR', 'NL'])
        self.assertEqual(len(countries), 31)
        ids = [0, 1] + list(range(2, 10)) + list(range(11, 32))
        alloc = [{'slot': ids[i], 'country': countries[i], 'offset': 0,
                  'container': 'legacy-%d' % ids[i]} for i in range(31)]
        creds = [{'slot': ids[i], 'port': 18090 + ids[i],
                  'uuid': 'uuid-%d' % ids[i], 'path': '/ws-%d' % ids[i]}
                 for i in range(31)]
        slotmap = {'main': alloc[0], 'main_kr': alloc[1],
                   'slots': alloc[2:10], LEGACY + '_slots': alloc[10:]}
        cred_doc = {'subfile': 'clean.yaml', 'slots': creds[:10],
                    LEGACY + '_subfile': 'legacy.yaml',
                    LEGACY + '_slots': creds[10:]}
        os.makedirs(base)
        json.dump(slotmap, open(os.path.join(base, 'slot-map.json'), 'w'))
        json.dump(cred_doc, open(os.path.join(base, 'slots.json'), 'w'))
        return ids

    def test_migrate_sparse_cap_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            base, host = os.path.join(tmp, 'base'), os.path.join(tmp, 'host')
            self.legacy_docs(base)
            # slot env with a legacy fallback switch to be removed
            d = os.path.join(host, 'slots', '0')
            os.makedirs(d)
            open(os.path.join(d, 'vpngate.env'), 'w').write(
                'VPNGATE_CC=JP\nSOME_FALLBACK=1\nPOOL=12\n')
            r = self.run_script('migrate-to-20.py', '--base', base,
                                '--host', host, '--dry-run')
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn('dry-run', r.stdout)
            self.assertIn('main', json.load(
                open(os.path.join(base, 'slot-map.json'))))
            r = self.run_script('migrate-to-20.py', '--base', base,
                                '--host', host,
                                '--scam-url', 'https://sub.example.com/api/scam')
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            creds = json.load(open(os.path.join(base, 'slots.json')))
            slotmap = json.load(open(os.path.join(base, 'slot-map.json')))
            self.assertEqual(set(creds), {'subfile', 'slots'})
            self.assertEqual(set(slotmap), {'slots'})
            self.assertEqual(len(creds['slots']), 20)
            self.assertEqual(len(slotmap['slots']), 20)
            counts = collections.Counter(s['country'] for s in slotmap['slots'])
            self.assertLessEqual(max(counts.values()), 9)
            self.assertIn('JP', counts)
            kept_ids = [c['slot'] for c in creds['slots']]
            self.assertEqual(kept_ids, sorted(kept_ids))
            self.assertTrue(any(i > 19 for i in kept_ids))  # sparse kept
            for c in creds['slots']:
                self.assertEqual(c['port'], 18090 + c['slot'])
                self.assertEqual(c['uuid'], 'uuid-%d' % c['slot'])
            env = open(os.path.join(d, 'vpngate.env')).read()
            self.assertNotIn('_FALLBACK', env)
            self.assertIn('WORKER_SCAM_URL=', env)
            backups = [f for f in os.listdir(base) if '.bak-' in f]
            self.assertEqual(len(backups), 2)


class WorkerTest(unittest.TestCase):
    def test_default_and_extra_subscription_auth(self):
        harness = r"""
import worker from %s;
const env = {AUTH_USER:'u', AUTH_PASS:'p', SUB_TOKEN:'test-token',
  API_TOKEN:'machine', SUB_PREFIX:'/priv/default', CLEAN_SUB_PREFIX:'/priv/clean',
  FAMILY_TOKEN:'family-token', FAMILY_PREFIX:'/priv/family',
  SUBSCRIPTIONS_JSON: JSON.stringify([
    {path:'/family', token_env:'FAMILY_TOKEN', prefix_env:'FAMILY_PREFIX'},
    {path:'/direct', token:'direct-token', prefix:'/priv/direct'},
    {path:'/sub', token:'override', prefix:'/priv/override'},
    {path:'/clean-sub', token:'override', prefix:'/priv/override'},
    {path:'/login', token:'x', prefix:'/priv/login'},
    {path:'/bad..path', token:'x', prefix:'/priv/bad'},
    {path:'/traversal', token:'x', prefix:'/../secret'},
    {path:'/family', token:'duplicate', prefix:'/priv/duplicate'},
  ]),
  UPSTREAM_ORIGIN:'https://origin.example.com'};
let upstream = [];
globalThis.fetch = async (url) => {
  upstream.push(String(url));
  return new Response('proxies: []\n', {status:200});
};
const ctx = {waitUntil(){}};
async function req(path, headers={}, method='GET') {
  const r = await worker.fetch(new Request('https://sub.example.com'+path,
    {headers, method}), env, ctx);
  return [r.status, await r.text()];
}
const out = {};
out.noToken = await req('/sub.yaml');
out.badToken = await req('/sub.yaml?token=nope');
out.yaml = await req('/sub.yaml?token=test-token');
out.txt = await req('/sub.txt?token=test-token');
out.json = await req('/sub.json?token=test-token');
out.uaYaml = await req('/sub?token=test-token', {'User-Agent':'clash-meta'});
out.cleanCompat = await req('/clean-sub.yaml?token=test-token');
out.head = await req('/sub.yaml?token=test-token', {}, 'HEAD');
out.family = await req('/family.yaml?token=family-token');
out.familyWrongToken = await req('/family.yaml?token=test-token');
out.direct = await req('/direct.json?token=direct-token');
out.overrideRejected = await req('/sub.yaml?token=override');
out.traversal = await req('/traversal.yaml?token=x');
out.post = await req('/sub.yaml?token=test-token', {}, 'POST');
out.oldPath = await req('/' + 'bem' + 'by-sub.yaml?token=test-token');
out.unknown = await req('/unknown-sub.yaml?token=test-token');
out.upstream = upstream;
console.log(JSON.stringify(out));
""" % json.dumps('file://' + os.path.join(ROOT, 'worker/worker.js'))
        with tempfile.NamedTemporaryFile('w', suffix='.mjs',
                                         delete=False) as f:
            f.write(harness)
            path = f.name
        r = subprocess.run(['node', path], capture_output=True, text=True,
                           timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out['noToken'][0], 401)
        self.assertEqual(out['badToken'][0], 401)
        self.assertEqual(out['yaml'][0], 200)
        self.assertEqual(out['txt'][0], 200)
        self.assertEqual(out['json'][0], 200)
        self.assertEqual(out['uaYaml'][0], 200)
        self.assertEqual(out['cleanCompat'][0], 200)
        self.assertEqual(out['family'][0], 200)
        self.assertEqual(out['familyWrongToken'][0], 401)
        self.assertEqual(out['direct'][0], 200)
        self.assertEqual(out['overrideRejected'][0], 401)
        self.assertNotEqual(out['traversal'][0], 200)
        self.assertEqual(out['post'][0], 405)
        self.assertNotEqual(out['oldPath'][0], 200)
        self.assertNotIn('proxies', out['oldPath'][1])
        self.assertNotEqual(out['unknown'][0], 200)
        self.assertEqual(out['head'], [200, ''])
        self.assertTrue(any('/priv/default.yaml' in u for u in out['upstream']))
        self.assertFalse(any('/priv/clean.' in u for u in out['upstream']))
        self.assertTrue(any('/priv/family.yaml' in u for u in out['upstream']))
        self.assertTrue(any('/priv/direct.json' in u for u in out['upstream']))
        self.assertFalse(any('override' in u or 'duplicate' in u or
                             'secret' in u for u in out['upstream']))

        harness2 = r"""
import worker from %s;
const base = {AUTH_USER:'u', AUTH_PASS:'p', SUB_TOKEN:'test-token',
  API_TOKEN:'machine', CLEAN_SUB_PREFIX:'/priv/clean',
  UPSTREAM_ORIGIN:'https://origin.example.com'};
let mode = 'ok'; let upstream = [];
globalThis.fetch = async (url) => {
  upstream.push(String(url));
  if (mode === 'fail') return new Response('no', {status:503});
  if (mode === 'redirect') return new Response('', {status:302,
    headers:{location:'https://evil.example.com/x'}});
  return new Response('proxies: []\n', {status:200});
};
const ctx = {waitUntil(){}};
async function req(env, path) {
  const r = await worker.fetch(new Request('https://sub.example.com'+path), env, ctx);
  return [r.status, await r.text()];
}
const out = {};
out.objectForm = await req({...base, SUBSCRIPTIONS_JSON:
  JSON.stringify({'/family':{token:'fam', prefix:'/priv/family'}})},
  '/family.yaml?token=fam');
out.objectPathOverride = await req({...base, SUBSCRIPTIONS_JSON:
  JSON.stringify({'/family':{path:'/evil', token:'fam', prefix:'/priv/family'}})},
  '/evil.yaml?token=fam');
out.reservedEnv = await req({...base, SUBSCRIPTIONS_JSON:
  JSON.stringify([{path:'/family', token_env:'API_TOKEN', prefix:'/priv/family'}])},
  '/family.yaml?token=machine');
out.invalidJsonDefault = await req({...base,
  SUBSCRIPTIONS_JSON:'{broken'}, '/sub.yaml?token=test-token');
mode = 'fail';
out.upstreamFail = await req(base, '/sub.yaml?token=test-token');
mode = 'redirect';
out.upstreamRedirect = await req(base, '/sub.yaml?token=test-token');
out.upstream = upstream;
console.log(JSON.stringify(out));
""" % json.dumps('file://' + os.path.join(ROOT, 'worker/worker.js'))
        with tempfile.NamedTemporaryFile('w', suffix='.mjs', delete=False) as f:
            f.write(harness2); path = f.name
        r = subprocess.run(['node', path], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out['objectForm'][0], 200)
        self.assertNotEqual(out['objectPathOverride'][0], 200)
        self.assertNotEqual(out['reservedEnv'][0], 200)
        self.assertEqual(out['invalidJsonDefault'][0], 200)
        self.assertEqual(out['upstreamFail'][0], 502)
        self.assertEqual(out['upstreamRedirect'][0], 502)
        self.assertFalse(any('evil.example.com' in u for u in out['upstream']))


class TgBotTest(unittest.TestCase):
    def test_dynamic_slots_menu_and_status(self):
        src = open(os.path.join(ROOT, 'extras/tgbot/bot.py')).read()
        self.assertNotIn('SLOT_COUNT', src)
        self.assertNotIn('range(1, 11)', src)
        # exec with stubbed owner/token files
        real_open = open

        def fake_open(path, *a, **kw):
            if str(path).endswith('/owner'):
                return io.StringIO('12345')
            if str(path).endswith('/token'):
                return io.StringIO('tok')
            return real_open(path, *a, **kw)

        g = {'__name__': 'tgbot_test', 'open': fake_open}
        exec(compile(src, 'bot.py', 'exec'), g)
        with tempfile.TemporaryDirectory() as tmp:
            ids = [3, 7, 17, 27, 30, 41, 55]  # sparse, count != 20
            slotmap = os.path.join(tmp, 'slot-map.json')
            json.dump({'slots': [{'slot': i, 'country': 'JP'} for i in ids]},
                      open(slotmap, 'w'))
            g['SLOT_MAP_F'] = slotmap
            g['VG'] = tmp
            for i in ids:
                d = os.path.join(tmp, str(i))
                os.makedirs(d)
                open(os.path.join(d, 'egress.txt'), 'w').write('10.0.0.1')
                open(os.path.join(d, 'exit_cc.txt'), 'w').write('JP')
                open(os.path.join(d, 'score.txt'), 'w').write('100')
            self.assertEqual(g['slot_ids'](), ids)
            self.assertEqual(len(g['node_status']().splitlines()), len(ids) + 1)
            self.assertIn('%d 槽' % len(ids), g['node_status']())
            g['svc_active'] = lambda name: True
            self.assertEqual(len(g['slots_menu']()), len(ids) + 1)  # slots + back
            # traffic: stale eth0/lo rows hidden, one main NIC, slot shows cc
            import sqlite3 as _sq, time as _t
            db = os.path.join(tmp, 'data.db'); g['DB_F'] = db
            g['db_init']()
            c = _sq.connect(db); today = _t.strftime('%F')
            for dev, rx, tx in [('eth0', 9_000_000, 9_000_000), ('lo', 8_000_000, 8_000_000),
                                ('enp0s2', 5_000_000, 2_000_000), ('vpnm17', 3_000_000, 1_500_000)]:
                c.execute('INSERT INTO traffic_daily VALUES (?,?,?,?)', (today, dev, rx, tx))
            c.commit(); c.close()
            g['net_counters'] = lambda: {'enp0s2': (0, 0), 'vpnm17': (0, 0)}
            g['main_dev'] = lambda devs=None: 'enp0s2'
            lines = g['today_traffic_lines']()
            self.assertEqual(len(lines), 2, lines)
            self.assertTrue(any('主网卡(enp0s2)' in x for x in lines), lines)
            self.assertTrue(any('槽17·JP' in x for x in lines), lines)
            # alert toggles: state_set/state_get/menu/file all agree
            g['STATE_F'] = os.path.join(tmp, 'state.json')
            g['STATE'].clear()
            g['state_set']('important', False)
            self.assertFalse(g['state_get']('important', True))
            self.assertFalse(json.load(open(g['STATE_F']))['important'])
            menu = str(g['alerts_menu']())
            self.assertIn('重要: 关', menu)
            # sampling save must not clobber toggle (single state object)
            st = g['load_state'](); st['dev_last'] = {}; g['save_state'](st)
            self.assertFalse(json.load(open(g['STATE_F']))['important'])
            # admin/alerts menus two-column compact
            self.assertTrue(all(len(r) == 2 for r in g['m_admin']()))
            self.assertEqual(len(g['m_admin']()), 6)
            self.assertTrue(all(len(r) <= 2 for r in g['alerts_menu']()))
            g['sh'] = lambda cmd, timeout=60: type('R', (), {'stdout': '204', 'returncode': 0})()
            self.assertTrue(all(c == '204' for _, c, _ in g['dial_run']()))


class RepoHygieneTest(unittest.TestCase):
    def test_no_legacy_word_anywhere(self):
        for dirpath, dirs, files in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d not in ('__pycache__', '.git')]
            for name in files:
                path = os.path.join(dirpath, name)
                data = open(path, 'rb').read().lower()
                self.assertNotIn(LEGACY.encode(), data, path)

    def test_shell_scripts_parse_and_no_fallback(self):
        for rel in ('vps-custom/clean/pick_strict.sh',
                    'vps-custom/host/slot-agent.sh',
                    'vps-custom/clean/build_running.sh',
                    'vps-custom/clean/ovpn-up.sh',
                    'vps-custom/clean/ovpn-down.sh',
                    'vps-custom/host/setup-rules.sh'):
            path = os.path.join(ROOT, rel)
            r = subprocess.run(['bash', '-n', path],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, rel + r.stderr)
            text = open(path).read()
            self.assertNotIn('_FALLBACK', text, rel)
            self.assertNotIn('VPNGATE_CC:-JP', text, rel)


if __name__ == '__main__':
    unittest.main()
