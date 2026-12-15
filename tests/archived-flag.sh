#!/usr/bin/env bash
# bin/tokenbaton's archived(): a window parks instead of resuming by itself when baton has its pane archived, and
# only for a window in baton's tmux server (pane ids repeat across servers: a %0 elsewhere is not baton's %0; found
# live 2026-12-15, a window in a private tmux parked as baton's archived %0).
#   bash tests/archived-flag.sh
set -uo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
sed -n '/^BATON_META=/,/^}/p' "$REPO/bin/tokenbaton" > "$T/fn.sh"
echo '{"panes": {"%5": {"archived": true}, "%6": {"archived": false}}}' > "$T/board-web.json"
pass=0 fail=0
t() {   # name expect(0 archived / 1 not) env...
  local name="$1" want="$2"; shift 2
  env -i PATH="$PATH" UID="$UID" ACC="$T" "$@" bash -c 'source "$0"; archived' "$T/fn.sh"; local rc=$?
  if [[ $rc == "$want" ]]; then pass=$((pass + 1)); echo "ok   - $name"; else fail=$((fail + 1)); echo "FAIL - $name (rc $rc)"; fi
}
D="/tmp/tmux-$UID/default"
t "archived pane in baton's tmux server: archived" 0 TMUX="$D,1,0" TMUX_PANE=%5
t "not archived there" 1 TMUX="$D,1,0" TMUX_PANE=%6
t "unknown pane" 1 TMUX="$D,1,0" TMUX_PANE=%7
t "the same pane id in another tmux server: not archived" 1 TMUX="/tmp/tmux-$UID/private,1,0" TMUX_PANE=%5
t "TOKENBATON_BATON_TMUX names baton's server" 0 TMUX="/tmp/tmux-$UID/test,1,0" TMUX_PANE=%5 TOKENBATON_BATON_TMUX="/tmp/tmux-$UID/test"
t "not in tmux" 1
t "no baton state: not archived" 1 TMUX="$D,1,0" TMUX_PANE=%5 TOKENBATON_BATON_META="$T/none.json"
echo "$pass passed, $fail failed"
(( fail == 0 ))
