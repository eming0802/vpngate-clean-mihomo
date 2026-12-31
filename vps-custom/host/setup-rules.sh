#!/bin/bash
# Install fwmark policy routing for the 20 slots listed in slots.json
# (slot ids may be sparse after migration; mark=354+slot, table=100+slot).
# Every table permanently carries an unreachable default (metric 1000);
# the tunnel route (metric 10) wins while up.  Tunnel down = fail closed.
set -u
SLOTS_JSON="${SLOTS_JSON:-/opt/vpngate-clean/slots.json}"
IDS=$(python3 -c '
import json, sys
try:
    slots = json.load(open(sys.argv[1])).get("slots") or []
    ids = [s["slot"] for s in slots if isinstance(s.get("slot"), int)]
except Exception:
    ids = []
print(" ".join(str(i) for i in ids) if len(ids) == 20 else "")
' "$SLOTS_JSON")
if [ -z "$IDS" ]; then
  echo "setup-rules: slots.json missing or not exactly 20 slots, using 0-19" >&2
  IDS=$(seq 0 19)
fi
for i in $IDS; do
  MARK=$((354 + i)); TABLE=$((100 + i))
  ip route replace unreachable default metric 1000 table "$TABLE" 2>/dev/null
  ip rule del fwmark "$MARK" lookup "$TABLE" 2>/dev/null
  ip rule add fwmark "$MARK" lookup "$TABLE" priority $((1000 + i))
  ip -6 route replace blackhole default table "$TABLE" 2>/dev/null
  ip -6 rule del fwmark "$MARK" lookup "$TABLE" 2>/dev/null
  ip -6 rule add fwmark "$MARK" lookup "$TABLE" priority $((1000 + i)) 2>/dev/null
done
sysctl -w net.ipv4.conf.all.rp_filter=2 >/dev/null 2>&1
exit 0
