#!/bin/bash
# Host slot agent: candidate refresh every 600s + watchdog every 75s.
# Same rules as the container entrypoint loop, minus mihomo (sing-box
# serves all inbounds) and with the tunnel as a systemd unit.
set -u
IDX_SLOT="$1"
DIR="/opt/vpngate-host/slots/$IDX_SLOT"
cd "$DIR" || exit 1
export VPNGATE_DIR="$DIR"
printf 'vpn\nvpn\n' > auth.txt; chmod 600 auth.txt
[ -f vpngate.env ] && . ./vpngate.env
DEV="vpnm$IDX_SLOT"

health_check() {
  [ -f vpngate.env ] && . ./vpngate.env
  E=""
  ip -4 addr show "$DEV" >/dev/null 2>&1 && \
    E=$(curl -4 -s --max-time 8 --interface "$DEV" https://api.ipify.org)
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
  [ "$OK" = 1 ] && { echo "$E" > egress.txt; rm -f release.json; }
  return $((1 - OK))
}

# Boot: refresh pool, start existing tunnel, pick only if unhealthy.
for i in 1 2 3 4 5; do python3 bestip_refresh.py >>bestip.log 2>&1; [ -s candidates.tsv ] && break; sleep 10; done
systemctl start "vpngate-tunnel@$IDX_SLOT" 2>/dev/null || true
sleep 8
if ! health_check; then
  PICK_OFFSET_OVERRIDE=$(cat current.idx 2>/dev/null || echo "${SLOT_OFFSET:-0}") bash pick_strict.sh >>pick.log 2>&1 || true
fi

FAIL=0; TICK=0
while true; do
  sleep 75; TICK=$((TICK+1))
  for f in *.log; do [ -f "$f" ] || continue; sz=$(stat -c %s "$f" 2>/dev/null || echo 0)
    if [ "$sz" -gt 1048576 ]; then tail -c 262144 "$f" > "$f.tmp" 2>/dev/null && mv "$f.tmp" "$f"; fi; done
  if [ $((TICK % 8)) -eq 0 ]; then python3 bestip_refresh.py >>bestip.log 2>&1 || true; fi
  if health_check; then
    FAIL=0
    SCORE=$(cat score.txt 2>/dev/null || echo 100)
    NOW=$(date +%s)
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
    if [ "$FAIL" -eq 1 ]; then
      systemctl restart "vpngate-tunnel@$IDX_SLOT" 2>/dev/null || true
    elif [ "$FAIL" -ge 2 ]; then
      FAIL=0; NOW=$(date +%s)
      LAST_PICK=$(cat last-pick-attempt.ts 2>/dev/null || echo 0)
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
