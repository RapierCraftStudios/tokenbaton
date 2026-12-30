#!/usr/bin/env bash
# Dictation into a terminal tile, in a real browser, on a test instance of its own (unit tokenbaton-board-test-vterm$W, port
# 7547+, its own tmux). The speech engine is scripted (tests/voice/term.mjs); the mic, the hold-to-talk key, voice.js, baton's
# server and tmux are real. The session is tests/sendq/fake-claude.py. Checked on a desktop and at 390 px (W=1500 / W=390 for
# one of them; they can run side by side): the words go into the session's own prompt, a second press goes on after the first,
# text already there stays, a long one arrives whole, nothing is sent until Enter, a permission prompt never gets a key.
# Every write baton makes to tmux is traced (time, arguments; a paste's text), to $TRACE.
#   W=1500 tests/voice/term.sh          ROOT=<export of an older tree>: that baton, the same checks
#   TRACE=<file>  SHOT=<dir>  LOCAL=1 (the browser here at nice 19, not on the test runner)
set -uo pipefail
HERE="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$HERE"
. tests/port.sh
W="${W:-1500}" ROOT="${ROOT:-$HERE}" I="vterm$W${TAG:-}"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-$I TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-$I"
export TOKENBATON_TEST_TMUX=baton-test-$I TOKENBATON_TEST_OWNER="voice term $$ in $(basename "$PWD")" TOKENBATON_TEST_HOURS=1
export TOKENBATON_BOARD_AUTOLABEL=0
H="$TOKENBATON_TEST_HOME" S=baton-test-$I
O="$(mktemp -d "$HOME/.cache/vterm-XXXXXX")"
trap 'nice -n19 "$ROOT/bin/tokenbaton-board-test" stop >/dev/null 2>&1; rm -rf "$O"' EXIT
TRACE="${TRACE:-$O/trace.log}"; : > "$TRACE"
mkdir "$O/shim"
cat > "$O/shim/tmux" <<SHIM
#!/usr/bin/env bash
case " \$* " in
  *" load-buffer "*) t="\$(cat; echo x)"; t="\${t%x}"; printf '%s load-buffer stdin=%q\n' "\$(date +%s.%3N)" "\$t" >> "$TRACE"; printf %s "\$t" | exec $(command -v tmux) "\$@" ;;
  *" send-keys "*|*" paste-buffer "*) { date +%s.%3N | tr '\n' ' '; printf '%q ' "\$@"; echo; } >> "$TRACE" ;;
esac
exec $(command -v tmux) "\$@"
SHIM
chmod +x "$O/shim/tmux"
PORT="$(free_port "$([[ $W == 390 ]] && echo 7548 || echo 7547)")"
URL="$(PATH="$O/shim:$PATH" nice -n19 "$ROOT/bin/tokenbaton-board-test" start --port "$PORT" | tail -1)" || { echo "FAIL could not start"; exit 1; }
BASE="${URL%%/?t=*}" TOK="$(cat "$H/board-web.token")"
for i in $(seq 1 60); do curl -sf -o /dev/null -H "Cookie: bt=$TOK" "$BASE/api/sessions" && break; sleep 0.5; done
CTL="$O/ctl.json" OUT="$O/out.log"; : > "$OUT"
P=()
for st in idle ask; do          # one session to talk to, one on a permission prompt
  echo "{\"state\": \"$st\"}" > "$CTL.$st"
  P+=("$(tmux -L "$S" new-window -d -P -F '#{pane_id}' -t test -c "$PWD" "env FAKE_CTL=$CTL.$st FAKE_OUT=$OUT python3 $PWD/tests/sendq/fake-claude.py")")
done
python3 -c 'import json, sys; json.dump(sys.argv[2:], open(sys.argv[1], "w"))' "$H/test-own-panes.json" "${P[@]}"
if [[ "${LOCAL:-0}" == 1 ]]; then nice -n19 ionice -c3 env SHOT="${SHOT:-}" node tests/voice/term.mjs "$URL" "$W" "${P[@]}" > "$O/page.log" 2>&1; rc=$?
else timeout 240 tests/on-runner env SHOT="${SHOT:-}" nice -n19 node tests/voice/term.mjs "$URL" "$W" "${P[@]}" > "$O/page.log" 2>&1; rc=$?; fi
{ grep -v '^SHOTB64:' "$O/page.log" || true; } | sed 's/^/   /'
if [[ -n "${SHOT:-}" ]]; then mkdir -p "$SHOT"; python3 - "$O/page.log" "$SHOT" <<'PY'
import base64, re, sys
for l in open(sys.argv[1], errors="replace"):
    m = re.match(r"SHOTB64:([\w-]+):([A-Za-z0-9+/=]+)", l.strip())
    if m: open(f"{sys.argv[2]}/vterm-{m[1]}.png", "wb").write(base64.b64decode(m[2]))
PY
fi
fails=$((rc > 0))
ok() { if eval "$2"; then echo "PASS  $1"; else echo "FAIL  $1"; fails=$((fails+1)); fi; }
ok "@$W: Enter sent both presses as one message, exactly as said" "grep -qxF 'SUBMIT first press; it stops here. second press, going on;' '$OUT'"
ok "@$W: no key reached the permission prompt" "! grep -q PROMPTKEY '$OUT'"
echo "   submitted:"; cut -c1-160 "$OUT" | sed 's/^/     /'
echo "   writes to tmux:"; cut -c1-200 "$TRACE" | sed 's/^/     /'
echo; [[ $fails == 0 ]] && echo "voice term @$W: all passed" || echo "voice term @$W: FAILED ($fails)"
exit $((fails > 0))
