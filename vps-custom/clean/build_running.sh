#!/bin/bash
# 依据 current.idx 从候选池拼 running.ovpn,并注入本槽位的
# dev/mark/table(槽位号取目录名,稀疏编号同样适用)。
set -u
DIR="${VPNGATE_DIR:-/opt/vpngate}"
cd "$DIR" || exit 1
IDX="$(basename "$DIR")"
case "$IDX" in ''|*[!0-9]*) IDX="${SLOT_INDEX:-}";; esac
case "$IDX" in ''|*[!0-9]*) echo "slot index unknown" >&2; exit 1;; esac
MARK=$((354 + IDX)); TABLE=$((100 + IDX))
[ -f current.idx ] || echo 0 > current.idx
if [ ! -s candidates.tsv ]; then
  logger -t vpngate "candidates missing -> bootstrap bestip_refresh"
  VPNGATE_DIR="$DIR" /usr/bin/python3 "$DIR/bestip_refresh.py" >>bestip.log 2>&1 || true
fi
pick() { awk -F'\t' -v i="$1" '$1==i{print $6}' candidates.tsv; }
IDX_CAND=$(cat current.idx)
SRC=$(pick "$IDX_CAND")
if [ -z "$SRC" ] || [ ! -f "$SRC" ]; then
  IDX_CAND=0; echo 0 > current.idx; SRC=$(pick 0)
fi
if [ -z "$SRC" ] || [ ! -f "$SRC" ]; then
  logger -t vpngate "build_running: no candidate available"
  exit 1
fi
{
  grep -viE '^[[:space:]]*(up|down|route-up|route-pre-down|plugin|script-security|http-proxy|management|auth-user-pass-verify|tls-verify|learn-address|client-connect|client-disconnect|dev|dev-type|setenv)[[:space:]]' "$SRC" || true
  if ! grep -qiE '^[[:space:]]*auth-user-pass' "$SRC"; then
    printf 'auth-user-pass %s\nauth-nocache\n' "$DIR/auth.txt"
  fi
  cat <<TAIL
dev-type tun
dev vpnm$IDX
setenv MARK $MARK
setenv TABLE $TABLE
setenv SLOT_INDEX $IDX
route-nopull
route-noexec
script-security 2
route-up $DIR/ovpn-up.sh
down $DIR/ovpn-down.sh
connect-retry 3
connect-timeout 15
resolv-retry 5
mute-replay-warnings
TAIL
} > running.ovpn
echo "built running.ovpn slot=$IDX idx=$IDX_CAND src=$SRC"
