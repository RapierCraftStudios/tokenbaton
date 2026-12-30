#!/usr/bin/env bash
# session flow end to end on a test instance of its own (unit tokenbaton-board-test-sflow, port 7497, tmux -L
# baton-test-sflow): new cards with a worktree / name / group / tracker, and exit cards that only end a clean, pushed,
# idle session. Claude is replaced by tests/sessionflow/fake-launch.sh (TOKENBATON_TEST_LAUNCH), which records cwd and
# argv and becomes an idle fake session recording what baton types. The fixture repos (origin, clones, -wt worktrees)
# live in $HOME/.cache/sflow-e2e-XXXX and are removed at the end with the instance.
set -uo pipefail
cd "$(dirname "$0")/../.."
. tests/port.sh
ROOT="$PWD"
export TOKENBATON_TEST_UNIT=tokenbaton-board-test-sflow TOKENBATON_TEST_HOME="$HOME/.cache/tokenbaton-board-test-sflow"
export TOKENBATON_TEST_TMUX=baton-test-sflow TOKENBATON_TEST_OWNER="${TOKENBATON_TEST_OWNER:-session flow e2e}" TOKENBATON_TEST_HOURS=1
export TOKENBATON_TEST_LAUNCH="$ROOT/tests/sessionflow/fake-launch.sh"
PORT="${SFLOW_PORT:-7497}"
H="$TOKENBATON_TEST_HOME" S=baton-test-sflow
mkdir -p "$HOME/.cache"; F="$(mktemp -d "$HOME/.cache/sflow-e2e-XXXXXX")"
cleanup() { nice -n19 bin/tokenbaton-board-test stop >/dev/null 2>&1; rm -rf "$F" "$F-wt"; }
trap cleanup EXIT
held() { port_held_by "$PORT" "$TOKENBATON_TEST_UNIT"; }
up=
for attempt in 1 2 3 4; do      # another instance may grab the port between the check and the bind: move on to the next
  PORT="$(free_port "$PORT")"
  URL="$(nice -n19 bin/tokenbaton-board-test start --port "$PORT" | tail -1)" || { echo "FAIL could not start the test instance"; exit 1; }
  for i in $(seq 1 80); do held && { up=1; break; }; systemctl --user is-active --quiet "$TOKENBATON_TEST_UNIT" || break; sleep 0.5; done
  [[ -n "$up" ]] && break
  PORT=$((PORT+10))
done
[[ -n "$up" ]] || { echo "FAIL the test instance never held a port"; exit 1; }
BASE="${URL%%/?t=*}"
echo "   instance on port $PORT"
fails=0
ok() { if eval "$1"; then echo "PASS $2"; else echo "FAIL $2"; fails=$((fails+1)); fi; }
api() { curl -s -H "Cookie: bt=$(cat "$H/board-web.token")" -H "X-Board: 1" -H "Content-Type: application/json" "$BASE$1" ${2:+--data-binary "$2"}; }
for i in $(seq 1 30); do api /api/sessions >/dev/null 2>&1 && [[ -s "$H/board-web.token" ]] && break; sleep 0.5; done
jf() { jq -nc "$@"; }
jopt() { jq -r ".$1 // empty"; }

# ── fixture: bare origin, clone "app" (main pushed, src/ subfolder), a second clone "other" ──
G() { git -c user.name=t -c user.email=t@t -c init.defaultBranch=main "$@"; }
G init -q --bare "$F/origin.git"
G clone -q "$F/origin.git" "$F/app" 2>/dev/null
mkdir -p "$F/app/src"; echo one > "$F/app/src/a.txt"; echo top > "$F/app/top.txt"
( cd "$F/app" && G checkout -q -B main && G add -A && G commit -qm first && G push -q -u origin main )
G -C "$F/origin.git" symbolic-ref HEAD refs/heads/main
G clone -q "$F/origin.git" "$F/other" 2>/dev/null
mkdir -p "$F/plain/sub"        # a folder that is not a git repo
APP="$F/app" WT="$F/app-wt"
TMUXN() { tmux -L "$S" list-windows -a 2>/dev/null | wc -l; }
sess() { api /api/sessions | jq -r --arg i "$1" '.sessions[] | select(.id==$i) | .'"$2"; }
meta() { jq -r --arg i "$1" ".panes[\$i].$2 // empty" "$H/board-web.json" 2>/dev/null; }
launched() { jq -r ".$2" "$H/launched/${1#%}.json" 2>/dev/null; }
typed() { cat "$H/launched/${1#%}.typed" 2>/dev/null; }
waitfor() { for i in $(seq 1 ${2:-40}); do eval "$1" && return 0; sleep 0.25; done; return 1; }
newreq() { jf --arg dir "$1" --arg name "$2" --arg group "$3" --argjson wt "$4" --arg prompt "${5:-do x}" --arg track "${6:-}" \
  '{dir:$dir,name:$name,group:$group,worktree:$wt,prompt:$prompt,tmux:"test",cop:{why:"because",user:"do the thing"}} + (if $track=="" then {} else {track:$track} end)'; }
settle() { waitfor "[[ -s '$H/launched/${1#%}.json' && -f '$H/panes/${1#%}' ]]" 60; }   # fake launched and idle

# a tracker to link to
mkdir -p "$H/copilot"; NOW="$(date +%s)"
jf --argjson n "$NOW" '{trackers:[{id:"k1",title:"Login rollout",stages:[],stage:"",status:"on track",eta:"",note:"",
  links:{sessions:[],tasks:[],watches:[],prs:[],runs:[],urls:[]},since:$n,upd:$n,upd_by:"copilot",hist:[]}]}' > "$H/copilot/trackers.json"

# ── 1. worktree + name + group + track + cop ──
echo "== new with worktree =="
R1="$(api /api/new "$(newreq "$APP/src" "Fix login flow!" auth true "do x" k1)")"; echo "   $R1"
P1="$(jq -r '.id // empty' <<<"$R1")"
ok '[[ "$(jq -r .ok <<<"$R1")" == true && "$P1" == %* ]]' "new: ok and a pane id ($P1)"
ok '[[ -d "$WT/fix-login-flow/.git" || -f "$WT/fix-login-flow/.git" ]]' "worktree $WT/fix-login-flow exists"
ok '[[ "$(G -C "$WT/fix-login-flow" rev-parse --abbrev-ref HEAD)" == fix-login-flow ]]' "worktree is on branch fix-login-flow"
ok '[[ "$(G -C "$WT/fix-login-flow" rev-parse HEAD)" == "$(G -C "$APP" rev-parse origin/main)" ]]' "branch starts at origin/main's commit"
ok '! G -C "$APP" rev-parse --abbrev-ref fix-login-flow@{upstream} >/dev/null 2>&1' "branch has no upstream"
ok '[[ "$(jq -r .branch <<<"$R1")" == fix-login-flow && "$(jq -r .base <<<"$R1")" == origin/main ]]' "response carries branch and base"
ok '[[ "$(jq -r .worktree <<<"$R1")" == *"app-wt/fix-login-flow" && "$(jq -r .done <<<"$R1")" == *"worktree fix-login-flow"* ]]' "response worktree path and done text name the worktree ($(jq -r .done <<<"$R1"))"
settle "$P1"
ok '[[ "$(launched "$P1" cwd)" == "$(realpath "$WT/fix-login-flow/src")" ]]' "session started in the worktree's src subfolder ($(launched "$P1" cwd))"
ok '[[ "$(launched "$P1" "argv[-1]")" == "do x" ]]' "prompt is the last argv"
ok '[[ "$(meta "$P1" label)" == "Fix login flow!" && "$(meta "$P1" group)" == auth ]]' "label and group in the meta file"
waitfor '[[ "$(sess "$P1" label)" == "Fix login flow!" ]]' 40
ok '[[ "$(sess "$P1" label)" == "Fix login flow!" && "$(sess "$P1" group)" == auth ]]' "/api/sessions shows the label and group (label: $(sess "$P1" label), group: $(sess "$P1" group))"
ok '[[ "$(meta "$P1" branch)" == fix-login-flow ]]' "meta records worktree branch"
T1="$(jq -r '[.[]|select(.to=="'"$P1"'")][-1].id // empty' "$H/baton-cop-tasks.json" 2>/dev/null)"
ok '[[ -n "$T1" ]]' "a copilot task exists for the session ($T1)"
ok '[[ "$(jq -r .track <<<"$R1")" == k1 ]]' "response says track k1"
TK="$(jq -c '.trackers[]|select(.id=="k1")' "$H/copilot/trackers.json")"
ok '[[ "$(jq -r --arg p "$P1" ".links.sessions|index(\$p)!=null" <<<"$TK")" == true ]]' "tracker links.sessions has the pane"
ok '[[ -n "$T1" && "$(jq -r --arg t "$T1" ".links.tasks|index(\$t)!=null" <<<"$TK")" == true ]]' "tracker links.tasks has the task id"
ok '[[ "$(jq -r "[.hist[]|(.text // .note // \"\")]|map(select(startswith(\"started\")))|length" <<<"$TK")" -ge 1 ]]' "tracker history has a 'started ...' note ($(jq -c '.hist[-1]' <<<"$TK"))"

echo "== second identical request, then a newer origin commit =="
R2="$(api /api/new "$(newreq "$APP/src" "Fix login flow!" auth true)")"; echo "   $R2"
P2="$(jq -r '.id // empty' <<<"$R2")"
ok '[[ "$(jq -r .branch <<<"$R2")" == fix-login-flow-2 && -d "$WT/fix-login-flow-2" ]]' "second request gets fix-login-flow-2"
ok '[[ "$(jopt track <<<"$R2")" == "" ]]' "no track in the response when none asked"
( cd "$F/other" && echo two > two.txt && G add -A && G commit -qm second && G push -q origin main )
NEWC="$(G -C "$F/other" rev-parse HEAD)"
R3="$(api /api/new "$(newreq "$APP" "later work" "" true)")"; echo "   $R3"
P3="$(jq -r '.id // empty' <<<"$R3")"
ok '[[ "$(G -C "$WT/later-work" rev-parse HEAD 2>/dev/null)" == "$NEWC" ]]' "a new worktree starts at the commit pushed after the first (fetch happened)"
ok '[[ "$(G -C "$WT/fix-login-flow" rev-parse HEAD)" != "$NEWC" ]]' "the first worktree is untouched"

echo "== errors =="
W0="$(TMUXN)"
RE="$(api /api/new "$(newreq "$F/plain/sub" "nope" "" true)")"; echo "   $RE"
ok '[[ "$(jopt error <<<"$RE")" == *"not in a git repository"* && "$(jopt ok <<<"$RE")" != true ]]' "worktree in a non-git folder is an error"
ok '[[ "$(TMUXN)" == "$W0" ]]' "no tmux window left behind"
ok '[[ ! -e "$F/plain-wt" ]]' "no worktree folder made for the non-git folder"
RU="$(api /api/new "$(newreq "$APP" "orphan" "" false "hello" nosuch)")"; echo "   $RU"
PU="$(jq -r '.id // empty' <<<"$RU")"
ok '[[ "$PU" == %* && "$(jq -r .note <<<"$RU")" == *"no tracker nosuch"* && "$(jopt track <<<"$RU")" == "" ]]' "unknown tracker: session starts, note says no tracker"
ok '[[ ! -e "$WT/orphan" ]]' "worktree false makes no worktree"
settle "$PU"
ok '[[ "$(launched "$PU" cwd)" == "$(realpath "$APP")" ]]' "worktree false starts in the folder asked for"

echo "== batch new =="
BID="b$$-$RANDOM"
RB="$(api /api/copilot/batch "$(jf --arg d "$APP/src" --arg b "$BID" '{cards:[{do:"new",i:0,bid:$b,dir:$d,prompt:"batch job",name:"Batch Job",group:"bg",worktree:true,track:"k1",tmux:"test",cop:{why:"w",user:"u"}}]}')")"; echo "   $RB"
PB="$(jq -rs '[.[]|select(.i==0)][0].id // empty' <<<"$RB")"
ok '[[ "$PB" == %* && "$(jq -rs "[.[]|select(.i==0)][0].done" <<<"$RB")" == *"worktree batch-job"* ]]' "batch new streams {i, done, id} mentioning the worktree"
ok '[[ -d "$WT/batch-job" && "$(G -C "$WT/batch-job" rev-parse --abbrev-ref HEAD)" == batch-job ]]' "batch: worktree on branch batch-job"
settle "$PB"
ok '[[ "$(launched "$PB" cwd)" == "$(realpath "$WT/batch-job/src")" && "$(launched "$PB" "argv[-1]")" == "batch job" ]]' "batch: started in the worktree's src with the prompt"
ok '[[ "$(meta "$PB" label)" == "Batch Job" && "$(meta "$PB" group)" == bg ]]' "batch: label and group"
ok '[[ "$(jq -r --arg p "$PB" ".trackers[]|select(.id==\"k1\")|.links.sessions|index(\$p)!=null" "$H/copilot/trackers.json")" == true ]]' "batch: tracker links the pane"
ok '[[ -n "$(jq -r --arg p "$PB" ".[]|select(.to==\$p)|.id" "$H/baton-cop-tasks.json")" ]]' "batch: a copilot task exists"
RD="$(api /api/copilot/batch "$(jf --arg d "$APP" --arg b "$BID" '{cards:[{do:"new",i:0,bid:$b,dir:$d,prompt:"x",tmux:"test"}]}')")"
ok '[[ "$(jq -rs ".[0].dup" <<<"$RD")" == true ]]' "batch: a repeated bid is not run twice"
RBE="$(api /api/copilot/batch "$(jf --arg d "$F/plain" '{cards:[{do:"new",i:3,dir:$d,prompt:"x",worktree:true,tmux:"test"}]}')")"
ok '[[ "$(jq -rs ".[0].error" <<<"$RBE")" == *"not in a git repository"* ]]' "batch: worktree in a non-git folder is an error line"

echo "== exit =="
settle "$P1"; sleep 1
ok '[[ -z "$(typed "$P1")" ]]' "nothing typed yet"
RX="$(api /api/exit "$(jf --arg i "$P1" '{id:$i}')")"; echo "   $RX"
ok '[[ "$(jq -r .done <<<"$RX")" == "ended"* ]]' "exit on a clean pushed idle session answers 'ended'"
waitfor '[[ "$(typed "$P1")" == "/exit" ]]' 20
ok '[[ "$(typed "$P1")" == "/exit" ]]' "the fake received /exit"

# without "click" (an automatic run) the check is strict; the owner's click is tested in tests/exit-click.py and below
refuse() {   # refuse <pane> <label> <expected reason substring>
  local before r; before="$(typed "$1")"
  r="$(api /api/exit "$(jf --arg i "$1" '{id:$i}')")"; echo "   $r"
  EXP="$3"; E="$(jopt error <<<"$r")"
  ok '[[ "$E" == "not ending it: "*"$EXP"* ]]' "exit refused: $2 ($E)"
  sleep 0.5
  ok '[[ "$(typed "$1")" == "$before" ]]' "exit refused: $2: nothing typed"
}
settle "$P2"; echo changed >> "$WT/fix-login-flow-2/src/a.txt"
refuse "$P2" "uncommitted change" "uncommitted changes"
G -C "$WT/fix-login-flow-2" checkout -q -- .
echo new > "$WT/fix-login-flow-2/untracked.txt"
refuse "$P2" "untracked file" "untracked files"
rm "$WT/fix-login-flow-2/untracked.txt"
( cd "$WT/fix-login-flow-2" && echo c >> src/a.txt && G commit -qam local )
refuse "$P2" "unpushed commit" "1 unpushed commit"
G -C "$WT/fix-login-flow-2" push -q origin fix-login-flow-2
RX2="$(api /api/exit "$(jf --arg i "$P2" '{id:$i}')")"
ok '[[ "$(jq -r .done <<<"$RX2")" == "ended"* ]]' "after pushing the commit, exit goes through ($RX2)"
settle "$P3"
n="${P3#%}"; sid="$(awk '{print $3}' "$H/panes/$n")"; sock="$(awk '{print $4}' "$H/panes/$n")"
echo "busy $(date +%s) $sid $sock" > "$H/panes/$n.tmp" && mv "$H/panes/$n.tmp" "$H/panes/$n"
waitfor '[[ "$(sess "$P3" state)" == busy ]]' 40
ok '[[ "$(sess "$P3" state)" == busy ]]' "P3 shows as busy"
refuse "$P3" "busy session" "it is working"
RN="$(api /api/new "$(newreq "$F/plain" "plain one" "" false)")"; PN="$(jq -r '.id // empty' <<<"$RN")"; settle "$PN"
refuse "$PN" "non-git folder" "not a git checkout: use archive instead"

echo "== exit via batch =="
RXB="$(api /api/copilot/batch "$(jf --arg a "$PB" --arg n "$PN" '{cards:[{do:"exit",i:0,to:$a},{do:"exit",i:1,to:$n}]}')")"; echo "$RXB" | sed 's/^/   /'
ok '[[ "$(jq -rs "[.[]|select(.i==0)][0].done" <<<"$RXB")" == "ended"* ]]' "batch exit on the clean session: ended"
ok '[[ "$(jq -rs "[.[]|select(.i==1)][0].done" <<<"$RXB")" == "ended · not a git checkout; everything stays in the folder"* ]]' "batch exit (the owner's click) on the non-git session: ended, saying what stays"
waitfor '[[ "$(typed "$PB")" == "/exit" ]]' 20
ok '[[ "$(typed "$PB")" == "/exit" && "$(typed "$PN")" == "/exit" && -d "$F/plain" ]]' "batch: /exit reached both, the folder is there"

echo; [[ $fails -eq 0 ]] && echo "all passed" || echo "$fails failed"
exit $((fails > 0))
