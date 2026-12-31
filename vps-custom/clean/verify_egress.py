#!/usr/bin/env python3
"""Strict egress verification shared by pick_strict.sh and slot-agent.sh.

Acceptance is fail-closed and identical everywhere: the real egress IP
must be measured in the bound country, ip-api must report
proxy=false and hosting=false, and the recomputed clean score must be
exactly 100.  Missing/abnormal score data is unhealthy, never a pass.

When the real egress differs from the candidate IP, the candidate's
score does not transfer: the egress is re-scored from scratch and must
also pass the fraud-score gate (WORKER_SCAM_URL + machine token,
score < 25; unknown or unconfigured rejects the mismatched egress).

Usage: verify_egress.py <egress_ip> <bound_cc> [candidate_ip]
Prints one JSON line; exit 0 only when accepted.
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request

HOSTING_KEYWORDS = re.compile(
    r'(vpn|proxy|softether|hosting|datacenter|data.?center|cloud|vps|'
    r'colocation|m247|digitalocean|ovh|hetzner|choopa|vultr|linode|'
    r'amazon|aws|google|microsoft|azure|oracle|alibaba|tencent|'
    r'quadranet|reliablesite|psychz|netcup|contabo|leaseweb|nforce|'
    r'server|servers?)', re.I)
SCAM_MAX = 25
IPV4 = re.compile(r'^\d{1,3}(\.\d{1,3}){3}$')


def assess_clean(rec):
    """Same ip-api formula as the Worker. Returns (clean, proxy, hosting)
    or (None, None, None) when the record is missing/abnormal."""
    if not isinstance(rec, dict) or rec.get('status') != 'success':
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


def evaluate(rec, bound_cc):
    """Pure acceptance check on an ip-api record. Returns dict."""
    bound_cc = (bound_cc or '').upper()
    if len(bound_cc) != 2 or not bound_cc.isalpha():
        return {'ok': False, 'reason': 'bound_cc_missing', 'clean': None,
                'cc': '', 'proxy': None, 'hosting': None}
    clean, proxy, hosting = assess_clean(rec)
    cc = str((rec or {}).get('countryCode') or '').upper()
    out = {'ok': False, 'reason': '', 'clean': clean, 'cc': cc,
           'proxy': proxy, 'hosting': hosting}
    if clean is None:
        out['reason'] = 'score_unknown'
    elif cc != bound_cc:
        out['reason'] = 'egress_country_mismatch'
    elif proxy is not False:
        out['reason'] = 'proxy'
    elif hosting is not False:
        out['reason'] = 'hosting'
    elif clean != 100:
        out['reason'] = 'clean_not_100'
    else:
        out['ok'] = True
        out['reason'] = 'accepted'
    return out


def fetch_ipapi(ip):
    template = os.environ.get(
        'IP_API_URL_TEMPLATE',
        'http://ip-api.com/json/{ip}?fields=status,countryCode,isp,org,as,'
        'asname,type,mobile,proxy,hosting')
    req = urllib.request.Request(template.format(ip=urllib.parse.quote(ip)),
                                 headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode('utf-8', 'ignore'))


def fetch_scam(ip):
    """Fraud score via the Worker /api/scam machine endpoint, or None."""
    url = os.environ.get('WORKER_SCAM_URL', '').strip()
    token_file = os.environ.get('WORKER_API_TOKEN_FILE',
                                '/etc/vpngate-clean/worker-api-token')
    if not url:
        return None
    try:
        with open(token_file) as f:
            token = f.read().strip()
    except OSError:
        return None
    if not token:
        return None
    sep = '&' if '?' in url else '?'
    req = urllib.request.Request(
        url + sep + 'ip=' + urllib.parse.quote(ip),
        headers={'User-Agent': 'Mozilla/5.0', 'X-API-Token': token})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read().decode('utf-8', 'ignore').strip()
    except Exception:
        return None
    m = re.fullmatch(r'score=(\d{1,3}|unknown)', body)
    if not m or m.group(1) == 'unknown':
        return None
    return min(100, int(m.group(1)))


def main(argv):
    if len(argv) < 3:
        print(json.dumps({'ok': False, 'reason': 'usage'}))
        return 2
    egress, bound_cc = argv[1].strip(), argv[2].strip().upper()
    candidate = argv[3].strip() if len(argv) > 3 else ''
    if not IPV4.match(egress) or any(int(x) > 255 or str(int(x)) != x for x in egress.split('.')):
        print(json.dumps({'ok': False, 'reason': 'egress_invalid', 'egress': egress}))
        return 1
    try:
        rec = fetch_ipapi(egress)
    except Exception:
        rec = None
    out = evaluate(rec, bound_cc)
    out['egress'] = egress
    if out['ok'] and candidate and egress != candidate:
        # Egress != candidate: re-scored above; the fraud gate must also
        # pass on the real egress. Unknown/unconfigured fails closed.
        scam = fetch_scam(egress)
        out['scam'] = scam
        if scam is None:
            out.update(ok=False, reason='egress_mismatch_scam_unknown')
        elif scam >= SCAM_MAX:
            out.update(ok=False, reason='egress_mismatch_scam_dirty')
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out['ok'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
