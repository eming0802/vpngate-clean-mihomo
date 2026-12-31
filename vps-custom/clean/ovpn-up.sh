#!/bin/bash
# OpenVPN route-up:fwmark/oif 策略路由只走本槽隧道;IPv6 黑洞防泄露。
# MARK/TABLE/SLOT_INDEX 由 build_running.sh 经 setenv 注入,无默认值:
# 缺失时直接退出,绝不回落到别的槽位的表。
DEV="${dev:-}"
[ -n "$DEV" ] || exit 0
case "${MARK:-}" in ''|*[!0-9]*) logger -t vpngate "route-up: MARK missing, skip"; exit 0;; esac
case "${TABLE:-}" in ''|*[!0-9]*) logger -t vpngate "route-up: TABLE missing, skip"; exit 0;; esac
case "${SLOT_INDEX:-}" in ''|*[!0-9]*) SLOT_INDEX=0;; esac
logger -t vpngate "route-up dev=$DEV mark=$MARK table=$TABLE local=${ifconfig_local:-}"
ip route flush table "$TABLE" 2>/dev/null
ip route add default dev "$DEV" metric 10 table "$TABLE"
ip route add unreachable default metric 1000 table "$TABLE" 2>/dev/null
ip rule del fwmark "$MARK" lookup "$TABLE" 2>/dev/null
ip rule add fwmark "$MARK" lookup "$TABLE" priority $((1000 + SLOT_INDEX))
ip rule del oif "$DEV" lookup "$TABLE" 2>/dev/null
ip rule add oif "$DEV" lookup "$TABLE" priority $((900 + SLOT_INDEX))
sysctl -w net.ipv4.conf.all.rp_filter=2 >/dev/null
sysctl -w net.ipv4.conf."$DEV".rp_filter=2 >/dev/null
ip -6 route replace blackhole default table "$TABLE" 2>/dev/null
ip -6 rule del fwmark "$MARK" lookup "$TABLE" 2>/dev/null
ip -6 rule add fwmark "$MARK" lookup "$TABLE" priority $((1000 + SLOT_INDEX)) 2>/dev/null
ip route flush cache
exit 0
