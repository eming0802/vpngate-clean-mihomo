#!/bin/bash
# OpenVPN down:恢复 fail-closed 状态——表里只剩 unreachable/blackhole,
# fwmark 规则保留指向本槽表,隧道掉线时标记流量被拒,绝不走主路由泄露。
if [ -z "${dev:-}" ]; then
  logger -t vpngate "down skipped: tunnel never established (no dev)"
  exit 0
fi
DEV="${dev}"
case "${MARK:-}" in ''|*[!0-9]*) logger -t vpngate "down: MARK missing, skip"; exit 0;; esac
case "${TABLE:-}" in ''|*[!0-9]*) logger -t vpngate "down: TABLE missing, skip"; exit 0;; esac
case "${SLOT_INDEX:-}" in ''|*[!0-9]*) SLOT_INDEX=0;; esac
logger -t vpngate "down dev=$DEV mark=$MARK table=$TABLE"
ip rule del oif "$DEV" lookup "$TABLE" 2>/dev/null
ip route flush table "$TABLE" 2>/dev/null
ip route add unreachable default metric 1000 table "$TABLE" 2>/dev/null
ip rule del fwmark "$MARK" lookup "$TABLE" 2>/dev/null
ip rule add fwmark "$MARK" lookup "$TABLE" priority $((1000 + SLOT_INDEX)) 2>/dev/null
ip -6 route flush table "$TABLE" 2>/dev/null
ip -6 route add blackhole default table "$TABLE" 2>/dev/null
ip -6 rule del fwmark "$MARK" lookup "$TABLE" 2>/dev/null
ip -6 rule add fwmark "$MARK" lookup "$TABLE" priority $((1000 + SLOT_INDEX)) 2>/dev/null
exit 0
