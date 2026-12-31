#!/bin/bash
# 严格挑选:逐个试候选,只有实测出口同时满足以下条件才接受:
#   出口国 = 绑定国、proxy=false、hosting=false、重算 clean 恰好 100
#   (出口与候选 IP 不一致时对真实出口重算并加欺诈分门,见 verify_egress.py)。
# 候选本身也必须是 clean=100;整池无一接受则写 release.json 交协调器换国。
# VPNGATE_CC 缺失/非法直接失败,不默认任何国家。
DIR="${VPNGATE_DIR:-/opt/vpngate}"
cd "$DIR" || exit 1
[ -f "$DIR/vpngate.env" ] && . "$DIR/vpngate.env"
CC="${VPNGATE_CC:-}"
case "$CC" in [A-Z][A-Z]) ;; *) echo "VPNGATE_CC missing/invalid: fail-closed"; exit 2;; esac
IDX="$(basename "$DIR")"
case "$IDX" in ''|*[!0-9]*) IDX="${SLOT_INDEX:-}";; esac
case "$IDX" in ''|*[!0-9]*) echo "slot index unknown: fail-closed"; exit 2;; esac
DEV="vpnm$IDX"
exec 9>"$DIR/.pick.lock"
flock 9
exec 8>"$DIR/.refresh.lock"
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
  echo 0 > score.txt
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
# 两遍:先试 ISP/网段未被其他槽占用的 100 分候选(分散),再试其余 100 分。
for PASS in 100d 100; do
for ((n=0; n<TOTAL; n++)); do
  i=$(( (OFF+n) % TOTAL ))
  case "$TRIED_IDX" in *" $i "*) continue;; esac
  CAND_IP=$(awk -F"\t" -v i="$i" '$1==i{print $2}' candidates.tsv)
  CAND_CC=$(awk -F"\t" -v i="$i" '$1==i{print $3}' candidates.tsv)
  CAND_CLEAN=$(awk -F"\t" -v i="$i" '$1==i{print $7}' candidates.tsv)
  CAND_ISP=$(awk -F"\t" -v i="$i" '$1==i{print $8}' candidates.tsv)
  [ "$CAND_CC" = "$CC" ] || continue
  [ "$CAND_CLEAN" = "100" ] || continue
  if [ -n "$CAND_IP" ] && is_excluded "$CAND_IP"; then
    echo "idx=$i candidate excluded for global dedup"
    SKIPPED=$((SKIPPED+1))
    continue
  fi
  if [ "$PASS" = "100d" ]; then
    if [ -n "$CAND_ISP" ] && [ -f data/exclude-isps.txt ] && grep -qxF "$CAND_ISP" data/exclude-isps.txt; then
      echo "idx=$i isp already used by another slot, deprioritized"
      continue
    fi
    SUBNET=$(echo "$CAND_IP" | cut -d. -f1-3)
    if [ -n "$SUBNET" ] && [ -f data/exclude-subnets.txt ] && grep -qxF "$SUBNET" data/exclude-subnets.txt; then
      echo "idx=$i subnet already used by another slot, deprioritized"
      continue
    fi
  fi
  TRIED=$((TRIED+1)); TRIED_IDX="$TRIED_IDX$i "
  echo "$i" > current.idx
  ./build_running.sh >/dev/null || { echo "idx=$i build_running failed"; continue; }
  pkill -f "openvpn --config $DIR/running.ovpn" 2>/dev/null; sleep 2
  nohup openvpn --config "$DIR/running.ovpn" >>openvpn.log 2>&1 8>&- 9>&- &
  E=""
  for _ in $(seq 1 15); do
    sleep 2
    ip -4 addr show "$DEV" >/dev/null 2>&1 || continue
    E=$(curl -4 -s --max-time 8 --interface "$DEV" https://api.ipify.org)
    case "$E" in *.*.*.*) break;; *) E="";; esac
  done
  [ -z "$E" ] && { echo "idx=$i no egress on $DEV"; continue; }
  if is_excluded "$E"; then
    echo "idx=$i egress excluded for global dedup"
    SKIPPED=$((SKIPPED+1))
    continue
  fi
  VERDICT=$(python3 "$DIR/verify_egress.py" "$E" "$CC" "$CAND_IP" 2>/dev/null)
  echo "idx=$i pass=$PASS candidate=$CAND_IP egress=$E verdict=$VERDICT"
  if echo "$VERDICT" | grep -q '"ok": true'; then
    echo "ACCEPTED idx=$i egress=$E clean=100"
    echo "$E" > egress.txt; echo "$CC" > exit_cc.txt; echo 100 > score.txt
    NOW=$(date +%s)
    echo "$NOW" > last-pick-attempt.ts
    echo "$NOW" > last-switch.ts
    printf '{"ts":%s,"cc":"%s","ok":true,"idx":%s,"egress":"%s","tried":%s,"total":%s,"skipped_excluded":%s}\n' \
      "$NOW" "$CC" "$i" "$E" "$TRIED" "$TOTAL" "$SKIPPED" > pick-state.json.tmp
    mv pick-state.json.tmp pick-state.json
    printf '{"ts":%s,"cc":"%s","ok":1,"egress":"%s"}\n' "$NOW" "$CC" "$E" > health-state.json.tmp
    mv health-state.json.tmp health-state.json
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
