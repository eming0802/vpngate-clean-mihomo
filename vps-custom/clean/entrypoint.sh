#!/bin/bash
set -u
DIR=/opt/vpngate
cd "$DIR"
mkdir -p nodes
printf 'vpn\nvpn\n' > auth.txt; chmod 600 auth.txt
[ -f vpngate.env ] && . ./vpngate.env
export VPNGATE_DIR=$DIR

# mihomo 入站 (VLESS+WS), 出站打 mark 354 走 tun
cat > mihomo.yaml <<EOF
mixed-port: 0
allow-lan: true
bind-address: '*'
mode: rule
log-level: warning
ipv6: false
listeners:
  - name: clean-ws
    type: vless
    port: 18090
    listen: 0.0.0.0
    users:
      - username: clean
        uuid: "${CLEAN_UUID:-}"
    ws-path: "${CLEAN_WS_PATH:-}"
    allow-insecure: true
proxies:
  - name: clean-out
    type: direct
    routing-mark: 354
proxy-groups:
  - name: PROXY
    type: select
    proxies: [clean-out]
rules:
  - MATCH,PROXY
EOF
nohup ./mihomo -d "$DIR" -f mihomo.yaml >>mihomo.log 2>&1 &

# 首次刷新候选池 + 严格挑选绑定国纯净出口
for i in 1 2 3 4 5; do python3 bestip_refresh.py >>bestip.log 2>&1; [ -s candidates.tsv ] && break; sleep 10; done
# Strict purity: never fall back to an unaccepted candidate.  pick_strict
# writes release.json when the whole pool fails; the host coordinator then
# rebinds multi-region slots (the Japan main slot is never released).
PICK_OFFSET_OVERRIDE=$(cat current.idx 2>/dev/null || echo "${SLOT_OFFSET:-0}") bash pick_strict.sh >>pick.log 2>&1 || true

# 后台: 每10分钟刷新候选池(不重连)
( while true; do sleep 600; python3 bestip_refresh.py >>bestip.log 2>&1 || true; done ) &

# 主循环 watchdog: 75s 健康检查, 连续2次失败严格重选
FAIL=0
while true; do
  sleep 75
  # Log rotation (restored from the 1+10 build source).
  for f in *.log; do [ -f "$f" ] || continue; sz=$(stat -c %s "$f" 2>/dev/null || echo 0); if [ "$sz" -gt 1048576 ]; then tail -c 262144 "$f" > "$f.tmp" 2>/dev/null && mv "$f.tmp" "$f"; fi; done
  # Re-read binding so the host coordinator can hot-rebind this slot without
  # recreating the container.  UUID/WS path in this file never change here.
  [ -f vpngate.env ] && . ./vpngate.env
  DEV=$(ip -o -4 addr show 2>/dev/null | grep -oE 'tun[0-9]+' | head -1)
  E=""
  [ -n "$DEV" ] && E=$(curl -4 -s --max-time 8 --interface "$DEV" https://api.ipify.org)
  OK=0
  if [[ "$E" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    INFO=$(curl -s -m 10 "http://ip-api.com/json/$E?fields=countryCode,hosting,proxy")
    CC=$(echo "$INFO" | grep -o '"countryCode":"[^"]*"' | cut -d'"' -f4)
    SCORE=$(cat score.txt 2>/dev/null || echo 100)
    if [ "$CC" = "${VPNGATE_CC:-JP}" ] && echo "$INFO" | grep -q '"hosting":false'; then
      if echo "$INFO" | grep -q '"proxy":false'; then OK=1;
      elif [ "${BEMBY_FALLBACK:-0}" = "1" ] && [ "${SCORE:-100}" -lt 100 ] 2>/dev/null && [ "${SCORE:-0}" -ge 55 ] 2>/dev/null; then OK=1; fi
      [ "$OK" = 1 ] && echo "$CC" > exit_cc.txt
    fi
  fi
  NOW=$(date +%s)
  printf '{"ts":%s,"cc":"%s","ok":%s,"egress":"%s"}\n' "$NOW" "${VPNGATE_CC:-JP}" "$OK" "$E" > health-state.json.tmp
  mv health-state.json.tmp health-state.json
  if [ "$OK" = 1 ]; then
    FAIL=0; echo "$E" > egress.txt; rm -f release.json
    # Bemby 55-point fallback: upgrade back to a 100-point candidate when
    # one reappears, at most once per 1800s to avoid flapping.
    SCORE=$(cat score.txt 2>/dev/null || echo 100)
    if [ "${BEMBY_FALLBACK:-0}" = "1" ] && [ "${SCORE:-100}" -lt 100 ] 2>/dev/null; then
      LAST_SWITCH=$(cat last-switch.ts 2>/dev/null || echo 0)
      if [ $((NOW-LAST_SWITCH)) -ge 1800 ] && awk -F"\t" '$7>=100{f=1} END{exit !f}' candidates.tsv 2>/dev/null; then
        echo "$(date '+%F %T') fallback upgrade check: 100-point candidate present" >> watchdog-switch.log
        python3 bestip_refresh.py >>bestip.log 2>&1 || true
        if awk -F"\t" '$7>=100{f=1} END{exit !f}' candidates.tsv 2>/dev/null; then
          PICK_OFFSET_OVERRIDE=0 bash pick_strict.sh >>pick.log 2>&1 || true
        fi
      fi
    fi
  else
    FAIL=$((FAIL+1))
    echo "$(date '+%F %T') unhealthy #$FAIL" >> watchdog-switch.log
    if [ "$FAIL" -ge 2 ]; then
      FAIL=0
      LAST_PICK=$(cat last-pick-attempt.ts 2>/dev/null || echo 0)
      # Official switch cooldown is 600s.  With a 75s watchdog this prevents
      # repeatedly trying the whole pool while the coordinator rebinds.
      if [ -f data/rebind.lock ]; then
        echo "$(date '+%F %T') pick deferred: coordinator rebind in progress" >> watchdog-switch.log
      elif [ $((NOW-LAST_PICK)) -ge 600 ]; then
        python3 bestip_refresh.py >>bestip.log 2>&1 || true
        PICK_OFFSET_OVERRIDE=$(cat current.idx 2>/dev/null || echo "${SLOT_OFFSET:-0}") bash pick_strict.sh >>pick.log 2>&1 || true
      else
        echo "$(date '+%F %T') pick suppressed by 600s switch cooldown" >> watchdog-switch.log
      fi
    fi
  fi
done
