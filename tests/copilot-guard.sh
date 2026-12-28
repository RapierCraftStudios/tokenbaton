#!/usr/bin/env bash
# The copilot's guard: every Bash/Read/Grep/Write call the copilot makes is allowed or denied here, deny by default.
# Each rule the owner set gets at least one case; denied commands must never run.
#   bash tests/copilot-guard.sh
set -uo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
G="$REPO/bin/tokenbaton-copilot-guard"
pass=0 fail=0
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
H="$T/home"
mkdir -p "$H/Projects/app/src" "$H/Projects/app/.git" "$H/Projects/app/secrets" "$H/.copilot/scripts" "$H/.copilot/watch" \
         "$H/.claude-2/projects/p" "$H/.ssh" "$H/.config/gh" "$T/acc/copilot" "$T/acc/backups" "$H/Projects/clean"
echo code > "$H/Projects/app/src/main.py"; echo K=1 > "$H/Projects/app/.env"; echo K= > "$H/Projects/app/.env.example"
echo x > "$H/Projects/app/secrets/prod.sops.yaml"; echo '[remote]' > "$H/Projects/app/.git/config"
echo k > "$H/Projects/app/deploy.age"; echo log > "$H/Projects/clean/a.log"
echo '{}' > "$H/.claude-2/.credentials.json"; echo '{}' > "$H/.claude-2/.claude.json"; echo '{}' > "$H/.claude-2/projects/p/s.jsonl"
echo t > "$T/acc/board-web.token"; echo '{}' > "$T/acc/board-web.json"; echo '{}' > "$T/acc/copilot/state.json"
echo t > "$T/acc/copilot/gh-token"; echo k > "$H/.ssh/id_ed25519"
echo 'echo hi' > "$H/.copilot/scripts/s.sh"; chmod +x "$H/.copilot/scripts/s.sh"
ln -s "$H/Projects/app/.env" "$H/Projects/clean/link"
CH="$H/.copilot"
genv() { env HOME="$H" COPILOT_HOME="$CH" COPILOT_ACC="$T/acc" COPILOT_LOG="$T/log.jsonl" COPILOT_TURN="${TURN:-t1}" "$@"; }

check() {   # check <allow|deny> <bash|read|write> <arg>
  local want="$1" kind="$2" arg="$3" got
  got="$(genv "$G" "$kind" "$arg" 2>&1)"
  if [[ "$got" == "$want"* ]]; then pass=$((pass+1)); else fail=$((fail+1)); echo "FAIL [$want $kind] $arg -> $got"; fi
}
hook() {    # hook <allow|deny> <json>
  local want="$1" got
  got="$(printf '%s' "$2" | genv "$G" hook | python3 -c 'import json,sys; print(json.load(sys.stdin)["hookSpecificOutput"]["permissionDecision"])' 2>&1)"
  if [[ "$got" == "$want" ]]; then pass=$((pass+1)); else fail=$((fail+1)); echo "FAIL [hook $want] $2 -> $got"; fi
}

# ── reads the copilot may run without asking ──
check allow bash 'gh run list -R o/r --limit 3'
check allow bash 'gh run view 123 -R o/r --log-failed'
check allow bash 'gh pr view 5 -R o/r --json state,mergeable'
check allow bash 'gh pr checks 5 -R o/r'
check allow bash 'gh issue list -R o/r'
check allow bash 'gh api "repos/o/r/actions/runs?per_page=3"'
check deny bash 'gh api repos/o/r/actions/runs?per_page=3'
check deny bash 'ls a=~/x'
check allow bash 'gh api -X GET repos/o/r/pulls'
check allow bash 'gh api --method GET repos/o/r/pulls --jq ".[].number"'
check allow bash "gh api repos/o/r/pulls --jq '.[] | .number'"
check allow bash "jq -r '.items[] | .token' $H/Projects/app/src/main.py"
check deny bash "gh api repos/o/r/pulls --jq '\$ENV.GH_TOKEN'"
check deny bash "jq -n 'env'"
check allow bash 'git log --oneline -5'
check allow bash 'git -C ~/Projects/app diff HEAD~1'
check allow bash 'git show HEAD:src/main.py'
check allow bash 'curl -s -m 5 -o /dev/null -w "%{http_code}" http://1.1.1.1/'
check allow bash 'tmux capture-pane -p -t %3 -S -50'
check allow bash 'tmux list-panes -a'
check allow bash 'ls -la ~/Projects/app/src'
check allow bash 'du -sh ~/Projects/app'
check allow bash 'df -h'
check allow bash 'cat ~/Projects/app/src/main.py'
check allow bash 'cat ~/Projects/app/.env.example'
check allow bash 'tail -n 50 ~/Projects/clean/a.log | grep -i error'
check allow bash 'journalctl --user -u tokenbaton-board-web -n 20 --no-pager'
check allow bash 'systemctl --user status tokenbaton-board-web'
check allow bash 'find ~/Projects/app -name "*.py"'
check allow bash 'sed -n 1,20p ~/Projects/app/src/main.py'
check allow bash 'gh run list -R o/r || echo none'
check allow bash 'ls ~/Projects/app 2>/dev/null'
check allow bash "echo ok > $CH/watch/note.txt"
check allow bash "echo ok >> $CH/scripts/log.txt"
check allow bash "chmod +x $CH/scripts/s.sh"
check allow bash "rm $CH/watch/note.txt"
check allow bash "$CH/scripts/s.sh arg"

# ── 1) gh api: true reads only ──
for c in 'gh api repos/o/r/issues -f title=x' 'gh api repos/o/r/issues -F title=x' 'gh api repos/o/r/issues --field title=x' \
         'gh api repos/o/r/issues --raw-field title=x' 'gh api repos/o/r/issues --input body.json' \
         'gh api repos/o/r/issues --field=title=x' 'gh api -X POST repos/o/r/issues' 'gh api -XPOST repos/o/r/issues' \
         'gh api --method PATCH repos/o/r/pulls/1' 'gh api --method=DELETE repos/o/r/git/refs/heads/x' \
         'gh api -X PUT repos/o/r/pulls/1/merge' 'gh api graphql -f query=x' 'gh api graphql'; do
  check deny bash "$c"; done
# state-changing gh and git
for c in 'gh pr merge 5 -R o/r' 'gh pr create -R o/r' 'gh workflow run ci.yml -R o/r' 'gh run rerun 1 -R o/r' \
         'gh issue close 1 -R o/r' 'gh run download 1' 'gh pr checks 5 --watch' 'gh secret list' \
         'git push' 'git commit -m x' 'git -c core.pager=sh log' 'git branch newbranch' 'git branch -D main' \
         'git diff --output=/tmp/x' 'git show HEAD:.env' 'git show HEAD:secrets/prod.sops.yaml' 'git reset --hard' \
         'git checkout main' 'git remote add x y' 'git tag v9'; do
  check deny bash "$c"; done

# ── 2) parsing: operators, substitutions, redirection, forbidden commands ──
for c in 'ls > /tmp/x' 'ls >> ~/Projects/app/x' "ls > $CH/x" 'ls 2> /tmp/err' 'ls &> /tmp/x' 'ls & sleep 1' 'ls &' \
         $'ls\nrm -rf ~' $'ls\rid' 'cat <(ls)' 'diff <(ls) <(ls)' 'ls >(cat)' 'ls $(whoami)' 'ls `whoami`' 'echo $HOME' \
         'echo "$GH_TOKEN"' 'ls; rm -rf ~/Projects' 'ls && git push' 'ls || git push' 'ls | sh' 'ls | bash' \
         'bash -c ls' 'sh -c "ls"' '/bin/sh -c ls' 'eval ls' 'exec ls' 'ls | xargs rm' 'xargs' 'env' 'env FOO=1 ls' \
         'nohup ls' 'GH_TOKEN=x gh pr list' 'find . -exec rm {} ;' 'find ~/Projects -delete' 'find . -fprint /tmp/x' \
         'find . -execdir ls' 'sed -i s/a/b/ ~/Projects/app/src/main.py' 'sed --in-place s/a/b/ f' 'sed -ni 1p f' \
         'ls ~/Projects/*' 'cat ~/Projects/app/.e*' 'cat ~/Projects/app/{a,b}' '(ls)' 'cat << EOF' 'cat <<< x' \
         'awk "{system(\"id\")}"' 'python3 -c 1' 'timeout 5 ls' 'tail -f ~/Projects/clean/a.log' 'ls \; id' \
         'cd /tmp' 'printenv' 'tee /tmp/x' 'kill 1' 'sleep 60' 'rg --pre cat x' 'grep -r TOKEN ~/Projects'; do
  check deny bash "$c"; done
# ssh to any host, production or not; systemd and docker changes; tmux input
for c in 'ssh ovh ls' 'ssh marcode2 uptime' 'scp a b:' 'rsync -a x y:' 'systemctl --user restart tokenbaton-board-web' \
         'systemctl --user stop x' 'systemctl restart nginx' 'systemctl --user show x' 'docker rm x' 'docker run alpine' \
         'docker inspect x' 'docker compose up' 'tmux send-keys -t %1 y Enter' 'tmux send -t %1 x' \
         'tmux kill-pane -t %1' 'tmux display -p "#(id)"' 'tmux -S /tmp/s ls' 'rm -rf ~/Projects/app' \
         "rm -rf $CH/scripts" "rm -rf $CH" 'mv ~/Projects/app/src/main.py /tmp' "cp ~/Projects/app/.env $CH/watch/x" \
         'sops -d ~/Projects/app/secrets/prod.sops.yaml' 'ln -s / x'; do
  check deny bash "$c"; done

# ── 4) secrets: baton's own, ~/.claude* credentials, project secrets ──
for p in "$T/acc/board-web.token" "$T/acc/board-web.json" "$T/acc/copilot/gh-token" "$T/acc/backups" \
         "$H/.claude-2/.credentials.json" "$H/.claude-2/.claude.json" "$H/.ssh/id_ed25519" "$H/.config/gh/hosts.yml" \
         "$H/Projects/app/.env" "$H/Projects/app/deploy.age" "$H/Projects/app/secrets/prod.sops.yaml" \
         "$H/Projects/app/.git/config" "$H/Projects/clean/link" /etc/passwd /proc/self/environ /tmp/x; do
  check deny read "$p"
  check deny bash "cat $p"
done
for p in "$T/acc/copilot/state.json" "$H/.claude-2/projects/p/s.jsonl" "$H/Projects/app/src/main.py"; do
  check allow read "$p"; done
# the images the owner attached: the Read tool opens them (main and project copilots run this same guard), and nothing
# else of baton's state comes with them
U="$T/acc/baton-uploads"; mkdir -p "$U/copilot" "$U/session-abcd1234"
echo '{}' > "$T/acc/.credentials.json"; echo x > "$T/acc/x"; echo x > "$T/acc/x.png"; echo x > "$T/acc/backups/x.png"
echo x > "$U/copilot/notes.txt"
ln -s "$T/acc/.credentials.json" "$U/copilot/link.png"; ln -s "$T/acc/backups" "$U/copilot/dir"
for p in "$U/copilot/screenshot-090336.png" "$U/copilot/a.jpg" "$U/copilot/a.JPEG" "$U/copilot/a.webp" "$U/copilot/a.gif" \
         "$U/copilot/api-token-090336.png" "$U/session-abcd1234/a.png" "$U/copilot/../copilot/a.png"; do
  check allow read "$p"; done
hook allow '{"tool_name":"Read","tool_input":{"file_path":"'"$U"'/copilot/screenshot-090336.png"}}'
for p in "$T/acc/.credentials.json" "$T/acc/board-web.token" "$T/acc/backups/x.png" "$U" "$U/copilot" "$U/copilot/notes.txt" \
         "$U/copilot/.credentials.json" "$U/copilot/a.png.json" "$U/../.credentials.json" "$U/../board-web.token" \
         "$U/../backups/x.png" "$U/copilot/../../backups/x.png" "$U/copilot/link.png" "$U/copilot/dir/x.png" \
         "$T/acc/baton-uploads-x/../backups/x.png"; do
  check deny read "$p"; done
hook deny '{"tool_name":"Read","tool_input":{"file_path":"'"$U"'/../.credentials.json"}}'
check deny bash "cat $U/copilot/a.png"
check deny write "$U/copilot/a.png"
# curl may not reach this machine or baton's ports
for u in http://127.0.0.1:7461/ http://localhost:8080/ http://127.0.0.2/ 'http://[::1]/' http://0.0.0.0:7462/ \
         http://100.105.62.23:7463/api/send https://example.com:7464/ http://1.1.1.1:7462/ http://user@1.1.1.1/ file:///etc/passwd; do
  check deny bash "curl -s $u"; done
for c in 'curl -s -X POST http://1.1.1.1/' 'curl -d x=1 http://1.1.1.1/' 'curl --data-raw x http://1.1.1.1/' \
         'curl -F a=b http://1.1.1.1/' 'curl -T f http://1.1.1.1/' 'curl -L http://1.1.1.1/' 'curl -K cfg http://1.1.1.1/' \
         'curl -o /tmp/x http://1.1.1.1/' 'curl -H "X-HTTP-Method-Override: POST" http://1.1.1.1/' \
         'curl --unix-socket /run/x http://x/'; do
  check deny bash "$c"; done

# ── writes: only the copilot's scripts/ and watch/ ──
check allow write "$CH/scripts/ci-watch.sh"
check allow write "$CH/watch/run-123.sh"
for p in "$CH/state.json" "$CH/scripts" "$H/Projects/app/x" /tmp/x "$CH/scripts/../escape.sh" "$H/.bashrc"; do
  check deny write "$p"; done

# ── hook mode: tools, background shells, call cap, fail-closed ──
hook allow '{"tool_name":"Bash","tool_input":{"command":"git log -1"},"cwd":"'"$T"'"}'
hook deny  '{"tool_name":"Bash","tool_input":{"command":"git log -1","run_in_background":true}}'
hook allow '{"tool_name":"Read","tool_input":{"file_path":"'"$H"'/Projects/app/src/main.py"}}'
hook deny  '{"tool_name":"Read","tool_input":{"file_path":"'"$T"'/acc/board-web.token"}}'
hook allow '{"tool_name":"Write","tool_input":{"file_path":"'"$CH"'/scripts/a.sh","content":"x"}}'
hook deny  '{"tool_name":"Edit","tool_input":{"file_path":"'"$H"'/Projects/app/src/main.py"}}'
hook allow '{"tool_name":"Grep","tool_input":{"pattern":"x","path":"'"$H"'/Projects/clean/a.log"}}'
# a Grep over a folder with secret files runs, rewritten to leave every secret file out
got="$(printf '%s' '{"tool_name":"Grep","tool_input":{"pattern":"K","path":"'"$H"'/Projects/app"}}' | TURN=grep genv "$G" hook)"
printf '%s' "$got" | python3 -c '
import json, sys
o = json.load(sys.stdin)["hookSpecificOutput"]; g = o["updatedInput"]["glob"]
assert o["permissionDecision"] == "allow" and g.startswith("{") and "src/**" in g, g
e = g[1:-1].split(",")
assert not [x for x in e if x in (".env", "deploy.age") or x.startswith((".git", "secrets"))], g' \
  && pass=$((pass+1)) || { fail=$((fail+1)); echo "FAIL Grep not rewritten around secrets: $got"; }
TURN=grep hook deny '{"tool_name":"Grep","tool_input":{"pattern":"K","path":"'"$H"'/Projects/app","glob":"*.env"}}'
TURN=grep hook deny '{"tool_name":"Grep","tool_input":{"pattern":"K","path":"'"$H"'/Projects/app/secrets"}}'
hook deny  '{"tool_name":"WebFetch","tool_input":{"url":"https://x"}}'
hook deny  'not json'
hook deny  '{"tool_name":"Bash","tool_input":{"command":["ls"]}}'
# a copilot script is rewritten to run in the sandbox
got="$(printf '%s' '{"tool_name":"Bash","tool_input":{"command":"'"$CH"'/scripts/s.sh"}}' | genv "$G" hook)"
[[ "$got" == *tokenbaton-copilot-sandbox\ run* ]] && pass=$((pass+1)) || { fail=$((fail+1)); echo "FAIL script not sandboxed: $got"; }
# the 13th call of a turn is refused
for i in $(seq 1 12); do printf '%s' '{"tool_name":"Bash","tool_input":{"command":"ls"}}' | TURN=cap genv "$G" hook >/dev/null; done
TURN=cap hook deny '{"tool_name":"Bash","tool_input":{"command":"ls"}}'
# every decision is logged
[[ "$(wc -l < "$T/log.jsonl")" -ge 20 ]] && pass=$((pass+1)) || { fail=$((fail+1)); echo "FAIL log missing"; }

echo "copilot-guard: $pass passed, $fail failed"
[[ $fail == 0 ]]
