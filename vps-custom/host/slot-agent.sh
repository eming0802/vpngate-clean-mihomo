#!/bin/bash
# 宿主机槽位 agent:每 600s 刷新候选池,每 75s 健康检查。
# 健康口径与挑选/订阅一致(fail-closed):实测出口国=绑定国、
# proxy=false、hosting=false、重算 clean 恰好 100;分数缺失/异常、
# VPNGATE_CC 缺失都判不健康。连续 2 次不健康触发严格重选(600s 冷却)。
set -u
IDX_SLOT="$1"
DIR="/opt/vpngate-host/slots/$IDX_SLOT"
cd "$DIR" || exit 1
export VPNGATE_DIR="$DIR"
export SLOT_INDEX="$IDX_SLOT"
printf 'vpn\nvpn\n' > auth.txt; chmod 600 auth.txt
[ -f vpngate.env ] && . ./vpngate.env
DEV="vpnm$IDX_SLOT"

health_check() {
  [ -f vpngate.env ] && . ./vpngate.env
  E=""
  ip -4 addr show "$DEV" >/dev/null 2>&1 && \
    E=$(curl -4 -s --max-time 8 --interface "$DEV" https://api.ipify.org)
  OK=0
  CC="${VPNGATE_CC:-}"
  case "$E" in *.*.*.*)
    case "$CC" in [A-Z][A-Z])
      if python3 "$DIR/verify_egress.py" "$E" "$CC" >/dev/null 2>&1; then OK=1; fi
      ;;
    esac
    ;;
  esac
  NOW=$(date +%s)
  printf '{"ts":%s,"cc":"%s","ok":%s,"egress":"%s"}\n' "$NOW" "$CC" "$OK" "$E" > health-state.json.tmp
  mv health-state.json.tmp health-state.json
  if [ "$OK" = 1 ]; then
    echo "$E" > egress.txt; echo "$CC" > exit_cc.txt; echo 100 > score.txt
    rm -f release.json
  else
    echo 0 > score.txt
  fi
  return $((1 - OK))
}

# 启动:刷新候选池,拉起已有隧道,不健康才严格挑选。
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
