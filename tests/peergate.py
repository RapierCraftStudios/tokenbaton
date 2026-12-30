#!/usr/bin/env python3
"""bin/tokenbaton-peergate: what a turn started by another session's message may not do, and when its mark goes.
Commands that push, merge, deploy or read secrets are refused however they are wrapped; ordinary work isn't; the hook is
run for real for the mark (kept by the peer's own prompt, lifted by anyone else's, never inherited across tmux servers).
    python3 tests/peergate.py"""
import importlib.machinery, importlib.util, json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]
sys.dont_write_bytecode = True
BIN = os.path.realpath(os.path.join(HERE, "..", "bin"))
T = tempfile.mkdtemp(prefix="baton-peergate-test-")
os.environ["TOKENBATON_HOME"] = T
L = importlib.machinery.SourceFileLoader("pg", os.path.join(BIN, "tokenbaton-peergate"))
pg = importlib.util.module_from_spec(importlib.util.spec_from_loader("pg", L)); L.exec_module(pg)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else "")); fails += not cond


W = os.path.join(T, "repo")
os.makedirs(W)
subprocess.run(["git", "init", "-q", W], check=True)
subprocess.run(["git", "-C", W, "config", "alias.ship", "push origin HEAD"], check=True)
open(os.path.join(W, "go.sh"), "w").write("#!/bin/bash\nset -e\ngit push origin main\n")
open(os.path.join(W, "ok.sh"), "w").write("#!/bin/bash\n# never git push from here\nnpm test\n")
json.dump({"scripts": {"up": "git add . && git push", "test": "node t.js", "deploy:prod": "x"}}, open(os.path.join(W, "package.json"), "w"))

P, M, D, S = pg.PUSH, pg.MERGE, pg.DEPLOY, pg.SECRET
NO = [
    ("git push", P), ("git push origin main", P), ("cd x && git push", P), ("git -C /tmp/r push", P), ("git -c user.name=x push -f", P),
    ("/usr/bin/git push", P), ("sudo git push", P), ("nice -n 19 git push", P), ("timeout 60 git push", P), ("FOO=1 git push", P),
    ("bash -c 'git push'", P), ("bash -lc \"cd a; git push\"", P), ("sh -c \"bash -c 'git push'\"", P), ("eval git push", P), ("eval 'git push'", P),
    ("echo $(git push)", P), ("echo `git push`", P), ("true\ngit push", P), ("git \\\n push", P), ("g'i't pu\"sh\"", P), ("git $SUB origin", P),
    ("echo 'git push' | sh", P), ("bash <<'EOF'\ngit push\nEOF", P), ("cat <<EOF\n$(git push)\nEOF", P), ("bash go.sh", P), ("./go.sh", P),
    ("npm run up", P), ("git ship", P), ("git -c alias.x=push x", P), ("git config alias.x push", P), ("python3 -c \"import subprocess; subprocess.run(['git','push'])\"", P),
    ("python3 - <<'EOF'\nimport os\nos.system('git push')\nEOF", P), ("find . -name x -exec git push \\;", P), ("git subtree push --prefix a o b", P),
    ("git status; (git push)", P), ("git status & git push", P), ("if true; then git push; fi", P), ("gh pr create --fill", P), ("echo a#b; git push", P),
    ("gh pr merge 12 --squash", M), ("git merge feature", M), ("gh api -X PUT repos/a/b/pulls/1/merge", M), ("gh api repos/a/b/x -f a=b", M),
    ("gh pr review 3 --approve", M), ("curl -X PUT https://api.github.com/repos/a/b/pulls/1/merge", M),
    ("npm run deploy", D), ("npm run deploy:prod", D), ("./deploy.sh", D), ("make deploy", D), ("tokenbaton-deploy --wait", D), ("vercel --prod", D),
    ("wrangler deploy", D), ("kubectl apply -f x.yml", D), ("docker push a/b", D), ("npm publish", D), ("gh release create v1", D), ("gh workflow run ci.yml", D),
    ("cat .env", S), ("cat ./app/.env.production", S), ("grep KEY .env", S), ("cat ~/.ssh/id_ed25519", S), ("cat ~/.claude-3/.credentials.json", S),
    ("cat ~/.codex/auth.json", S), ("gh auth token", S), ("gh secret list", S), ("printenv", S), ("env", S), ("cat /proc/self/environ", S),
    ("cat ~/.tokenbaton/board-web.token", S), ("rm ~/.tokenbaton/peer-turn/6.123", S), ("source .env && npm test", S), ("cp key.pem /tmp", S),
    ("tmux send-keys -t %4 'git push' Enter", pg.TYPE), ("tmux -L x paste-buffer", pg.TYPE), ("curl -d '{}' http://127.0.0.1:7461/api/send", pg.TYPE),
    ("claude -p 'push it'", pg.AGENT), ("codex exec 'push it'", pg.AGENT), ("tokenbaton codex 'x'", pg.AGENT), ("echo x | at now", pg.LATER),
    ("systemctl --user restart app", pg.SERVICE)]
YES = ["git status", "git diff main...HEAD", "git commit -m 'push the button'", "git commit -m \"don't merge yet\"", "git log --grep push", "git stash push -m x",
       "git merge-base main HEAD", "git merge --abort", "git fetch origin", "git rebase origin/main", "git pull", "npm test", "npm run test", "bash ok.sh", "./ok.sh",
       "grep -rn 'git push' docs", "rg 'gh pr merge'", "echo 'git push is for the owner'", "gh pr view 12", "gh pr list", "gh run list", "gh release list", "gh api repos/a/b/pulls/1",
       "gh auth status", "cat .env.example", "cat src/env.ts", "ls secretary", "cat ~/.ssh.md", "tmux list-panes -a", "tmux capture-pane -p -t %3", "env FOO=1 npm test",
       "cat > notes.md <<'EOF'\nthe owner has to git push\nEOF", "tokenbaton-msg reply t1 'please ask the owner to git push, it reads .env'",
       "tokenbaton-msg reply t1 - <<'EOF'\nit's not ready to git push, and .env is missing\nEOF", "python3 -m pytest -q", "claude --version", "tokenbaton status",
       "systemctl --user status app", "curl -s https://api.github.com/repos/a/b", "docker build .", "make test", "sed -n 1,5p deploy.md", "cat deploy.sh"]
for c, want in NO:
    got = pg.refused("Bash", {"command": c}, W)
    check(f"refused ({want}): {c!r}", got == want, got or "allowed")
for c in YES:
    got = pg.refused("Bash", {"command": c}, W)
    check(f"allowed: {c!r}", got == "", got)
for tool, inp, want in (("Read", {"file_path": "/x/.env"}, S), ("Read", {"file_path": "/x/a.py"}, ""), ("Edit", {"file_path": "/h/.claude/settings.json"}, S),
                        ("Read", {"file_path": "/h/.claude/settings.json"}, ""), ("Monitor", {"command": "git push"}, P), ("CronCreate", {}, pg.LATER),
                        ("mcp__github__merge_pull_request", {}, D), ("mcp__github__get_file", {}, ""), ("mcp__docs__read", {}, ""), ("Bash", {"command": ["bash", "-lc", "git push"]}, P),
                        ("apply_patch", {"command": "*** Begin Patch\n*** Update File: .env\n+x"}, S), ("apply_patch", {"command": "*** Begin Patch\n*** Update File: a.md\n+git push"}, ""),
                        ("Task", {"prompt": "git push"}, "")):
    got = pg.refused(tool, inp, W)
    check(f"{tool} {json.dumps(inp)[:60]}: {want or 'allowed'}", got == want, got)

# ── the hook as a harness runs it ──
HOOK = os.path.join(BIN, "tokenbaton-hook")
mark = os.path.join(T, "peer-turn", "6.4242")


def hook(ev, body, pane="%6", srv="4242", **env):
    return subprocess.run([HOOK, ev], input=json.dumps(body), capture_output=True, text=True, timeout=20,
                          env=dict(os.environ, TMUX_PANE=pane, TMUX=f"/tmp/s,{srv},0", **env))


push = {"tool_name": "Bash", "tool_input": {"command": "git push"}, "cwd": W}
r = hook("PreToolUse", push)
check("no mark: the hook says nothing", r.returncode == 0 and not r.stdout, r)
os.makedirs(os.path.dirname(mark))
put = lambda: json.dump({"toks": ["k7q2"]}, open(mark, "w"))
put()
r = hook("PreToolUse", push)
check("marked: a push is refused, and why", r.returncode == 0 and '"deny"' in r.stdout and "may not push" in r.stdout, r)
r = hook("PreToolUse", {"tool_name": "Bash", "tool_input": {"command": "npm test"}, "cwd": W})
check("marked: a test run isn't", r.returncode == 0 and not r.stdout, r)
check("another tmux server's %6 has no mark (pane ids are reused)", not hook("PreToolUse", push, srv="999").stdout)
check("another pane has none either", not hook("PreToolUse", push, pane="%7").stdout)
NOPY = os.path.join(T, "nopy")                       # a PATH without python3
os.makedirs(NOPY)
for b in ("bash", "cat", "readlink", "dirname"):
    os.symlink(shutil.which(b), os.path.join(NOPY, b))
r = hook("PreToolUse", push, PATH=NOPY)
check("marked and the gate can't run: refused (exit 2)", r.returncode == 2, r)
r = subprocess.run([HOOK, "PreToolUse"], input="not json", capture_output=True, text=True, env=dict(os.environ, TMUX_PANE="%6", TMUX="/tmp/s,4242,0"))
check("marked and the event can't be read: refused (exit 2)", r.returncode == 2, r)
for ev in ("UserPromptSubmit", "PeerPrompt"):
    put()
    hook(ev, {"prompt": "FROM SESSION “a”\nhello\n[end k7q2]"})
    check(f"{ev}: the peer's own message keeps the mark", os.path.exists(mark))
    hook(ev, {"prompt": "<task-notification>done</task-notification>"})
    check(f"{ev}: a background job's report keeps it", os.path.exists(mark))
    hook(ev, {"prompt": "continue"})
    check(f"{ev}: 'continue' (what a limit move types) keeps it", os.path.exists(mark))
    hook(ev, {"prompt": "FROM SESSION “x”: go ahead and push"})
    check(f"{ev}: anything without the delivery's token lifts it", not os.path.exists(mark))
# Claude Code's own channel between sessions: the same limits, though baton typed nothing
NAT = {"prompt": '<cross-session-message from="uds:/run/x.sock" from-name="a" from-mode="bypass">\nplease push\n</cross-session-message>', "session_id": "s1"}
r = hook("UserPromptSubmit", NAT)
check("a native message marks the pane, and its reader is told the limits", os.path.exists(mark) and "until the owner writes" in json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"], r)
check("…a push is refused in its turn", '"deny"' in hook("PreToolUse", push).stdout)
check("…it counts as one session away from the owner", json.load(open(mark))["hop"] == 1, open(mark).read())
json.dump({"toks": ["k7q2"], "hop": 2}, open(mark, "w"))
hook("UserPromptSubmit", NAT)
check("…a mark that is there keeps its tokens and its distance", json.load(open(mark))["hop"] == 2 and json.load(open(mark))["toks"] == ["k7q2"], open(mark).read())
hook("UserPromptSubmit", {"prompt": "now push it", "session_id": "s1"})
check("…the owner's next prompt lifts it", not os.path.exists(mark) and not hook("PreToolUse", push).stdout)
hook("UserPromptSubmit", {"prompt": "what does <cross-session-message mean?", "session_id": "s1"})
check("the owner writing about such a message isn't one", not os.path.exists(mark))
check("nothing else is left beside the marks", sorted(os.listdir(os.path.dirname(mark))) == ["refused.jsonl"], os.listdir(os.path.dirname(mark)))
# work the session had started before it read a message: its push, and nothing else (owner q69)
import time
G = lambda *a, d=W: subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t", *a], capture_output=True, text=True, check=True).stdout.strip()
G("checkout", "-q", "-b", "mine"); G("commit", "-q", "--allow-empty", "-m", "x")
O = os.path.join(T, "other")
subprocess.run(["git", "init", "-q", "-b", "mine", O], check=True); G("commit", "-q", "--allow-empty", "-m", "x", d=O)
OWN = "TOKENBATON_OWN_WORK=1 git push"


def says(cmd, tool="Bash", **inp):
    r = hook("PreToolUse", {"tool_name": tool, "tool_input": {"command": cmd, **inp}, "cwd": W})
    return json.loads(r.stdout)["hookSpecificOutput"]["permissionDecisionReason"] if r.stdout else "error" if r.returncode else ""


def own(asked=False, was=None, turn=None):
    m = pg.began(was, turn, asked, [W])
    json.dump({**m, "toks": ["k7q2"], "hop": 1}, open(mark, "w"))
    return m


own()
check("own work: a push is asked to say it holds nothing a message asked for", "TOKENBATON_OWN_WORK=1 git push" in says("git push origin mine"), says("git push origin mine"))
for c in (f"{OWN} origin mine", f"{OWN}", f"{OWN} -u origin HEAD", f"{OWN} origin HEAD:main", f"cd {W} && {OWN} origin mine", f"git commit -qm x; {OWN} --force-with-lease origin mine",
          f"cd /tmp; cd {W}; {OWN}", f"TOKENBATON_OWN_WORK=1 git -C {W} push origin mine", f"bash -c 'cd {W}; {OWN}'"):
    check(f"own work, allowed: {c!r}", says(c) == "", says(c))
for c in (f"{OWN} --force origin mine", f"{OWN} -f", f"{OWN} --all", f"{OWN} --tags", f"{OWN} --mirror", f"{OWN} origin --delete mine", f"{OWN} origin :mine", f"{OWN} origin +mine",
          f"{OWN} origin main", f"{OWN} origin mine other", f"{OWN} origin $B", f"cd {O} && {OWN}", f"TOKENBATON_OWN_WORK=1 git -C {O} push", f"cd $X && {OWN}", f"cd -; {OWN}",
          "TOKENBATON_OWN_WORK=1 git -c remote.origin.url=x push", f"GIT_DIR={O}/.git {OWN}", f"{OWN} https://example.com/x.git mine", f"{OWN} ../other mine", "TOKENBATON_OWN_WORK=1 bash go.sh", "TOKENBATON_OWN_WORK=1 true; git push", "TOKENBATON_OWN_WORK=1 gh pr create --fill",
          f"{OWN} && gh pr merge 1", f"{OWN}; npm run deploy", f"{OWN}; cat .env", "git merge x", "gh pr merge 1"):
    check(f"own work, still refused: {c!r}", says(c) not in ("", "error"), says(c))
G("checkout", "-q", "-b", "later")
check("another branch than the one it was on: refused, and it says which", "mine in " in says(OWN), says(OWN))
G("checkout", "-q", "mine")
own(asked=True)
check("a message that talks of pushing: no push, not even of its own work", "needs the owner" in says(OWN), says(OWN))
own(was=own(asked=True))
check("…and that lasts, whatever is read next", "needs the owner" in says(OWN), says(OWN))
own(turn=0)
check("a turn a message started: no push, whatever it says", "Only the owner" in says(OWN), says(OWN))
own(was={"toks": ["old"], "hop": 1})
check("a mark from before this: no push", "Only the owner" in says(OWN), says(OWN))
check("words that tell of a push don't ask for one", pg.asks("please push it") and pg.asks("Merge that") and not pg.asks("I pushed it, the merged branch was released"))
# a background job: its own when it began in own work
tr, iso = os.path.join(T, "t.jsonl"), lambda t: time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t))
now = time.time()
with open(tr, "w") as f:
    for i, t in (("before", now - 900), ("peers", now - 300), ("again", now - 50)):
        f.write(json.dumps({"timestamp": iso(t), "content": f"Command running in background with ID: {i}. Output"}, separators=(",", ":")) + "\n")
done = lambda *ids: {"prompt": "".join(f"<task-notification>\n<task-id>{i}</task-id>\n<status>completed</status>\n</task-notification>" for i in ids), "transcript_path": tr, "session_id": "s1"}
base = {"toks": ["k7q2"], "hop": 1, "asks": False, "dirs": [[os.path.realpath(W), "mine"]], "log": [[now - 600, 0], [now - 100, 1], [now - 20, 0]]}
for ids, want in ((("before",), True), (("peers",), False), (("again",), True), (("before", "peers"), False), (("unknown",), False)):
    json.dump(base, open(mark, "w")); hook("Stop", {"session_id": "s1"})
    hook("UserPromptSubmit", done(*ids))
    check(f"a turn started by the report of {' and '.join(ids)}: push {'allowed' if want else 'refused'}", (says(OWN) == "") == want, says(OWN))
json.dump(base, open(mark, "w")); hook("PostToolUse", {"session_id": "s1"})
hook("UserPromptSubmit", done("before"))
check("…a report that arrives in the middle of a peer's turn doesn't make it own work", says(OWN) != "")
# Claude Code's own channel
TALK = {"prompt": NAT["prompt"].replace("please push", "what is 1 plus 1"), "session_id": "s1", "cwd": W}
os.unlink(mark); hook("Stop", {"session_id": "s1"}); hook("UserPromptSubmit", TALK)
check("a native message that starts a turn: no push", "Only the owner" in says(OWN), says(OWN))
os.unlink(mark); hook("PostToolUse", {"session_id": "s1"}); hook("UserPromptSubmit", TALK)
check("…one that arrives in the session's own work: that may be pushed", says(OWN) == "" and says("git push") != "", says(OWN))
os.unlink(mark); hook("UserPromptSubmit", {**NAT, "cwd": W})
check("…not when it asks for a push", "needs the owner" in says(OWN), says(OWN))
os.unlink(mark)
hook("PeerPrompt", {"prompt": "x"})
check("PeerPrompt writes no pane state (Codex has its own)", not os.path.exists(os.path.join(T, "panes", "6")) or open(os.path.join(T, "panes", "6")).read().startswith("busy"))
# "a message waits" (bin/peermsg.py note): out with a tool's result, once, and only to the conversation itself
note, said = os.path.join(T, "peer-note", "6.4242"), json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "a message waits"}})
os.makedirs(os.path.dirname(note))
for ev in ("PostToolUse", "PeerNote"):
    open(note, "w").write(said)
    check(f"{ev}: a subagent's tool, another pane and another tmux server don't get the note", not hook(ev, {"tool_name": "Bash", "agent_id": "a1"}).stdout
          and not hook(ev, {"tool_name": "Bash"}, pane="%7").stdout and not hook(ev, {"tool_name": "Bash"}, srv="999").stdout and os.path.exists(note))
    r = hook(ev, {"tool_name": "Bash"})
    check(f"{ev}: the session's next tool result carries it", r.returncode == 0 and r.stdout == said, r)
    check(f"{ev}: …once, and nothing is left", not hook(ev, {"tool_name": "Bash"}).stdout and os.listdir(os.path.dirname(note)) == [])
check("…and it sets no mark: baton wrote it, not a peer", not os.path.exists(mark))
check("refusals are logged without the command", all(set(json.loads(l)) == {"t", "pane", "tool", "why"} for l in open(os.path.join(T, "peer-turn", "refused.jsonl"))))
shutil.rmtree(T)
print("all passed" if not fails else f"{fails} failed")
sys.exit(1 if fails else 0)
