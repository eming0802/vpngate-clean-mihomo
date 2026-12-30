#!/bin/bash
# 容器版严格挑选: 隧道建立 + 实测出口国=绑定国 + ip-api hosting/proxy=false 才接受。
# Official-style release: if the whole candidate pool is tried and none is
# accepted, write release.json for the host coordinator.  Candidate and
# egress IPs used by other slots (data/exclude-ips.txt) are skipped so
# same-country slots do not converge on one exit.
DIR="${VPNGATE_DIR:-/opt/vpngate}"
cd "$DIR" || exit 1
[ -f "$DIR/vpngate.env" ] && . "$DIR/vpngate.env"
CC="${VPNGATE_CC:-JP}"
exec 9>/tmp/vpngate-pick.lock
flock 9
# Hold the refresh lock too so a background candidate refresh cannot rewrite
# candidates.tsv in the middle of a whole-pool pick.
exec 8>/tmp/vpngate-refresh.lock
flock 8
if [ -f data/rebind.lock ] && [ "${VPNGATE_COORDINATOR_PICK:-0}" != 1 ]; then
  echo "pick deferred: coordinator rebind in progress"
  exit 2
fi

write_release() {
  local reason="$1" tried="$2" total="$3" skipped="$4" now
  now=$(date +%s)
  printf '{"ts":%s,"cc":"%s","reason":"%s","tried":%s,"total":%s,"skipped_excluded":%s}\n' \
    "$now" "$CC" "$reason" "$tried" "$total" "$skipped" > release.json.tmp
  mv release.json.tmp release.json
  printf '{"ts":%s,"cc":"%s","ok":false,"reason":"%s","tried":%s,"total":%s,"skipped_excluded":%s}\n' \
    "$now" "$CC" "$reason" "$tried" "$total" "$skipped" > pick-state.json.tmp
  mv pick-state.json.tmp pick-state.json
  echo "$now" > last-pick-attempt.ts
  pkill -f "openvpn --config $DIR/running.ovpn" 2>/dev/null || true
}

is_excluded() {
  [ -f data/exclude-ips.txt ] && grep -qxF "$1" data/exclude-ips.txt
}

if [ ! -s candidates.tsv ]; then
  echo "NONE_CLEAN_${CC} no candidates"
  write_release "no_candidates" 0 0 0
  exit 1
fi

TOTAL=$(wc -l < candidates.tsv)
OFF=${PICK_OFFSET_OVERRIDE:-${SLOT_OFFSET:-0}}
case "$OFF" in ''|*[!0-9]*) OFF=0;; esac
TRIED=0
SKIPPED=0
TRIED_IDX=" "
# Pass order: 100-point dispersed (ISP/subnet not used by other slots),
# then 100-point, then (Bemby fallback slots only) 55-point dispersed,
# then 55-point.  Self slots never accept the 55 tier.
if [ "${BEMBY_FALLBACK:-0}" = "1" ]; then PASSES="100d 100 55d 55"; else PASSES="100d 100"; fi
for PASS in $PASSES; do
for ((n=0; n<TOTAL; n++)); do
  i=$(( (OFF+n) % TOTAL ))
  case "$TRIED_IDX" in *" $i "*) continue;; esac
  CAND_IP=$(awk -F"\t" -v i="$i" '$1==i{print $2}' candidates.tsv)
  CAND_CLEAN=$(awk -F"\t" -v i="$i" '$1==i{print $7}' candidates.tsv)
  CAND_ISP=$(awk -F"\t" -v i="$i" '$1==i{print $8}' candidates.tsv)
  case "$PASS" in
    100*) [ "${CAND_CLEAN:-0}" -ge 100 ] 2>/dev/null || continue;;
    55*)  [ "${CAND_CLEAN:-0}" -ge 55 ] 2>/dev/null || continue;;
  esac
  if [ -n "$CAND_IP" ] && is_excluded "$CAND_IP"; then
    echo "idx=$i candidate excluded for global dedup"
    SKIPPED=$((SKIPPED+1))
    continue
  fi
  case "$PASS" in
    *d)
      if [ -n "$CAND_ISP" ] && [ -f data/exclude-isps.txt ] && grep -qxF "$CAND_ISP" data/exclude-isps.txt; then
        echo "idx=$i isp already used by another slot, deprioritized"
        continue
      fi
      SUBNET=$(echo "$CAND_IP" | cut -d. -f1-3)
      if [ -n "$SUBNET" ] && [ -f data/exclude-subnets.txt ] && grep -qxF "$SUBNET" data/exclude-subnets.txt; then
        echo "idx=$i subnet already used by another slot, deprioritized"
        continue
      fi
      ;;
  esac
  TRIED=$((TRIED+1)); TRIED_IDX="$TRIED_IDX$i "
  echo "$i" > current.idx
  ./build_running.sh >/dev/null
  pkill -f "openvpn --config $DIR/running.ovpn" 2>/dev/null; sleep 2
  nohup openvpn --config "$DIR/running.ovpn" >>openvpn.log 2>&1 8>&- 9>&- &
  sleep 16
  DEV=$(ip -o -4 addr show 2>/dev/null | grep -oE 'tun[0-9]+' | head -1)
  [ -z "$DEV" ] && { echo "idx=$i no tun"; continue; }
  E=$(curl -4 -s --max-time 10 --interface "$DEV" https://api.ipify.org)
  [ -z "$E" ] && { echo "idx=$i no egress"; continue; }
  if is_excluded "$E"; then
    echo "idx=$i egress excluded for global dedup"
    SKIPPED=$((SKIPPED+1))
    continue
  fi
  INFO=$(curl -s -m 10 "http://ip-api.com/json/$E?fields=countryCode,hosting,proxy,isp")
  echo "idx=$i pass=$PASS egress=$E info=$INFO"
  GOT_CC=$(echo "$INFO" | grep -o '"countryCode":"[^"]*"' | cut -d'"' -f4)
  ACCEPT=0
  if [ "$GOT_CC" = "$CC" ] && echo "$INFO" | grep -q '"hosting":false'; then
    case "$PASS" in
      55*) ACCEPT=1;;  # 55 tier: proxy=true acceptable, hosting still false
      *) echo "$INFO" | grep -q '"proxy":false' && ACCEPT=1;;
    esac
  fi
  if [ "$ACCEPT" = 1 ]; then
    echo "ACCEPTED idx=$i pass=$PASS egress=$E"
    echo "$E" > egress.txt; echo "$GOT_CC" > exit_cc.txt
    awk -F"\t" -v i="$i" '$1==i{print $7}' candidates.tsv > score.txt
    NOW=$(date +%s)
    echo "$NOW" > last-pick-attempt.ts
    echo "$NOW" > last-switch.ts
    printf '{"ts":%s,"cc":"%s","ok":true,"idx":%s,"egress":"%s","tried":%s,"total":%s,"skipped_excluded":%s}\n' \
      "$NOW" "$CC" "$i" "$E" "$TRIED" "$TOTAL" "$SKIPPED" > pick-state.json.tmp
    mv pick-state.json.tmp pick-state.json
    rm -f release.json
    exit 0
  fi
done
done

echo "NONE_CLEAN_${CC} tried=$TRIED total=$TOTAL skipped=$SKIPPED"
if [ "$TRIED" -eq 0 ]; then
  write_release "all_candidates_excluded" "$TRIED" "$TOTAL" "$SKIPPED"
else
  write_release "whole_pool_failed" "$TRIED" "$TOTAL" "$SKIPPED"
fi
exit 1
