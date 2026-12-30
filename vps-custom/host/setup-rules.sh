#!/bin/bash
# Install fwmark policy routing for all 31 host slots.
# Every table permanently carries an unreachable default (metric 1000);
# the tunnel route (metric 10) wins while up. When the tunnel is down,
# marked traffic fails closed instead of leaking via the main route.
set -u
for i in $(seq 0 30); do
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
