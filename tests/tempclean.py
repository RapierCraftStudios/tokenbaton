#!/usr/bin/env python3
"""safe temp cleanup: the checker over a table of real-looking commands (safe and unsafe), the pane parser over a
capture of the real prompt, and matching the pane to the session's pending Bash call. No server, no tmux.
   python3 tests/tempclean.py"""
import importlib.machinery, importlib.util, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("tc", os.path.join(HERE, "..", "bin", "tokenbaton-tempclean"))
tc = importlib.util.module_from_spec(importlib.util.spec_from_loader("tc", L))
L.exec_module(tc)
fails = []


def ok(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


SCR = "/tmp/claude-1000/s/620010622548/scratchpad"
OTHER = "/tmp/claude-1000/s/902289708958/scratchpad"
# a real git worktree and a symlink out of /tmp, made fresh for the filesystem rules
T = tempfile.mkdtemp(prefix="tc-unit-", dir="/tmp")
os.makedirs(T + "/wt"); subprocess.run(["git", "init", "-q", T + "/wt"], check=True)
os.makedirs(T + "/shots/p2"); os.symlink(os.path.expanduser("~"), T + "/home-link")
os.makedirs(T + "/deep/a/b"); subprocess.run(["git", "init", "-q", T + "/deep/a/b"], check=True)
os.symlink(os.path.expanduser("~"), T + "/shots/out")

# (command, expect pass?, a word the reason must contain)
TABLE = [
    # ── safe ──
    ("rm -rf /tmp/dec-shots", True, "/tmp/dec-shots"),
    ("rm -rf /tmp/dec-shots /tmp/trk-shots && mkdir -p /tmp/dec-shots/p2", True, "/tmp/trk-shots"),
    ("legion-run bash -lc \"bash tests/.suites-tmp.sh . | grep -v '^ok'; echo suites=\\$?; rm -rf /tmp/dec-shots; "
     "node tests/decisions/e2e.mjs http://x --shots /tmp/dec-shots/p2 | tail -1; node tests/decisions/e2e.mjs http://x "
     "--width 360 --shots /tmp/dec-shots/p2-360 | tail -1\" 2>&1 | tail", True, "legion:/tmp/dec-shots"),
    (f"cd {OTHER}/ara && rm -rf sfh && mkdir sfh && timeout 120 ssh legion 'wsl.exe -d forge-runner -u dev -- bash -lc "
     "\"cd ~/jobs/agent-ready-ad && ls -la\"' | head", False, "scratchpad"),          # another session's scratchpad
    (f"cd {SCR}/ara && rm -rf sfh && mkdir sfh && timeout 120 ssh legion 'wsl.exe -d forge-runner -u dev -- bash -lc "
     "\"cd ~/jobs/agent-ready-ad && ls -la\"' | head", True, f"{SCR}/ara/sfh"),
    ("timeout 300 ssh legion 'wsl.exe -d forge-runner -u dev -- bash -lc \"rm -rf /tmp/trk-shots && mkdir -p /tmp/trk-shots "
     "&& cd ~/work/tokenbaton && node tests/trackers-e2e.mjs --shots /tmp/trk-shots\"'", True, "legion:/tmp/trk-shots"),
    (f"rm -f {SCR}/out.json {SCR}/url; curl -s http://127.0.0.1:7462/api/state -o {SCR}/out.json && jq .ok {SCR}/out.json", True, "out.json"),
    ("rm -rf /tmp/trk-shots/*.png && ls /tmp/trk-shots | wc -l", True, "/tmp/trk-shots/*.png"),
    ("systemctl --user restart tokenbaton-board-test-dec; sleep 2; rm -rf /tmp/dec-shots && git log --oneline -4 && git status --short", True, "/tmp/dec-shots"),
    ("bash -c 'rm -rf /tmp/uxshots-1; mkdir -p /tmp/uxshots-1' && python3 tests/decisions.py > /tmp/uxshots-1/log.txt 2>&1; tail -3 /tmp/uxshots-1/log.txt", True, "python3 tests/decisions.py"),
    (f"rm -rf {T}/shots/p2 && find {T}/shots -name '*.png' | head", True, "/shots/p2"),
    ("cat > /tmp/tc-note.txt <<'EOF'\nrm -rf / is only text here\nEOF\nrm -f /tmp/tc-note.txt", True, "/tmp/tc-note.txt"),
    # ── unsafe ──
    ("rm -rf /tmp/../home/dev", False, "'..'"),
    ("rm -rf $DIR", False, "variable"),
    ("rm -rf \"$T\"/shots", False, "variable"),
    ("rm -rf ~/tmp-shots", False, "variable"),
    ("rm -rf /", False, "not inside /tmp"),
    ("rm -rf /tmp", False, "not inside /tmp"),
    ("rm -rf /tmp/*", False, "glob straight under /tmp"),
    ("rm -rf /tmp/dec-*", False, "glob straight under /tmp"),
    ("rm -rf /home/dev/Projects/tokenbaton-wt/approve-fast", False, "not inside /tmp"),
    ("cd /home/dev/Projects/tokenbaton && rm -rf node_modules", False, "not inside /tmp"),
    ("rm -rf build && npm test", False, "relative"),
    ("rm -rf /tmp/dec-shots && git push origin main", False, "push"),
    ("rm -rf /tmp/dec-shots; git push -u origin tempclean", False, "push"),
    ("rm -rf /tmp/dec-shots && git reset --hard origin/main", False, "git reset"),
    ("rm -rf /tmp/dec-shots && git clean -fdx", False, "git clean"),
    ("rm -rf /tmp/x && git commit -am wip", False, "git commit"),
    ("rm -rf /tmp/x; sudo systemctl restart nginx", False, "sudo"),
    ("rm -rf /tmp/x; systemctl --user restart tokenbaton-board-web", False, "tokenbaton-board-test"),
    ("rm -rf /tmp/x; systemctl restart tokenbaton-board-test-dec", False, "system units"),
    ("rm -rf /tmp/x && docker compose down -v", False, "docker"),
    ("rm -rf /tmp/x && curl -X POST https://api.example.com/hook -d '{}'", False, "curl"),
    ("rm -rf /tmp/x && curl -s -XDELETE https://api.example.com/items/1", False, "curl -X DELETE"),
    ("rm -rf /tmp/x && ./scripts/deploy.sh", False, "deploy"),
    ("rm -rf /tmp/x && echo done > ~/Projects/notes.txt", False, "redirect"),
    ("rm -rf /tmp/x && cp /tmp/x.log /home/dev/Projects/tokenbaton/tests/", False, "cp destination"),
    ("rm -rf /tmp/x && sed -i s/a/b/ README.md", False, "sed -i"),
    ("bash -c \"rm -rf $HOME/.cache/x\"", False, "built at run time"),
    ("U=$(cat /tmp/u); legion-run bash -lc \"rm -rf /tmp/dec-shots; node tests/e2e.mjs '$U'\"", False, "built at run time"),
    ("rm -rf /tmp/x $(cat /tmp/list)", False, "variable or command output"),
    ("rm -rf /tmp/x && $(rm -rf ~/y)", False, "variable"),
    ("for d in /tmp/a /home/dev; do rm -rf \"$d\"; done", False, "variable"),
    ("rm -rf /tmp/x && eval \"$CMD\"", False, "eval"),
    ("rm -rf /tmp/x | xargs rm -rf", False, "xargs"),
    ("rm --no-preserve-root -rf /tmp/x", False, "option"),
    ("rm -rf /tmp/.X11-unix", False, "belongs to the system"),
    ("rm -rf /tmp/tmux-1000", False, "belongs to the system"),
    ("rm -rf /tmp/claude-1000/s", False, "scratchpad"),
    (f"rm -rf {T}/wt", False, "git checkout"),
    (f"rm -rf {T}/deep", False, "git checkout"),
    (f"rm -rf {T}/home-link/Projects", False, "leads out of /tmp"),
    (f"rm -rf {T}/home-link/", False, "symlink"),
    (f"rm -rf {T}/shots/out/", False, "trailing slash"),
    ("rm -rf /tmp/x/.git", False, ".git"),
    ("rm -rf /tmp/{a,b}", False, "brace"),
    ("rm -rf /tmp/x && kill -9 1234", False, "stops processes"),
    ("rm -rf /tmp/x && ssh marcode2 'rm -rf /tmp/y'", False, "marcode"),
    ("rm -rf /tmp/x && ssh build-box 'rm -rf /tmp/y'", False, "only legion"),
    ("ssh legion 'powershell -Command \"Remove-Item C:\\temp\\x\"' && rm -rf /tmp/x", False, "Windows shell"),
    ("ssh legion 'wsl.exe -d forge-runner -u dev -- bash -lc \"rm -rf ~/work/tokenbaton\"'", False, "variable"),
    ("ssh legion \"wsl.exe -d forge-runner -u dev -- bash -lc 'rm -rf /tmp/x'\"", False, "Windows command"),
    ("rm -rf /tmp/x && python3 -c 'import shutil; shutil.rmtree(\"/home/dev/x\")'", False, "inline code"),
    ("rm -rf /tmp/x && node -e 'require(\"fs\").rmSync(\"/home/dev/x\",{recursive:true})'", False, "node -e"),
    ("rm -rf /tmp/x; cd /tmp/y; rm -rf z", False, "relative"),
    ("rm -rf /tmp/x && gh pr merge 12 --squash", False, "gh pr merge"),
    ("rm -rf /tmp/x && npm publish", False, "publish"),
    ("rm -rf /tmp/release-shots", False, "releas"),
    ("rm -rf /tmp/x && git -c core.sshCommand=evil fetch", False, "git -c"),
    ("rm -rf /tmp/x; f() { rm -rf ~; }; f", False, "function"),
    ("echo hi", False, "no rm"),
]
print(f"{len(TABLE)} commands ({sum(1 for t in TABLE if t[1])} safe, {sum(1 for t in TABLE if not t[1])} unsafe)")
for cmd, want, word in TABLE:
    r = tc.check(cmd, SCR)
    good = r["ok"] == want and word.lower() in r["reason"].lower()
    ok(good, f"{'pass' if want else 'ask '} | {cmd[:110]!r}" + ("" if good else f"\n       got {'PASS' if r['ok'] else 'ASK'}: {r['reason']}"))

# the CLI answers the same way
p = subprocess.run([os.path.join(HERE, "..", "bin", "tokenbaton-tempclean"), "check", "rm -rf /tmp/dec-shots"], capture_output=True, text=True)
ok(p.returncode == 0 and p.stdout.startswith("PASS"), "cli: PASS, exit 0")
p = subprocess.run([os.path.join(HERE, "..", "bin", "tokenbaton-tempclean"), "check", "rm -rf ~"], capture_output=True, text=True)
ok(p.returncode == 1 and p.stdout.startswith("ASK"), "cli: ASK, exit 1")

# ── the pane: a capture of the real prompt (62 columns), the command wrapped inside the box ──
PANE = """● Bash(git commit -qm "baton copilot: decision items" && git fetch -q && git rebase origin/main 2>&1 | tail -1;…)

 Bash command
 │ git commit -qm "baton copilot: decision items" && git fetch -q
 │  && git rebase origin/main 2>&1
 │  | tail -1; systemctl --user restart
 │  tokenbaton-board-test-dec; sleep 2; URL=$(cat
 │  /tmp/claude-1000/s/620010622548/scratchpad/url); cp
 │  /tmp/claude-1000/s/620010622548/scratchpad/suites.sh
 │  tests/.suites-tmp.sh; timeout 900 legion-run bash -lc
 │  "bash tests/.suites-tmp.sh . | grep -v '^ok'; echo
 │  suites=\\$?; rm -rf /tmp/dec-shots; node
 │  tests/decisions/e2e.mjs '$URL' --shots /tmp/dec-shots/p2
 │  | tail -1" 2>&1 | tail;
 │  rm tests/.suites-tmp.sh; git log --oneline -4
╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌

 This shell -c script runs rm and could not be checked

 Do you want to proceed?
   1. Yes
 ❯ 2. No
 tab to amend · esc to cancel
""".split("\n")
REAL = ("git commit -qm \"baton copilot: decision items\" && git fetch -q && git rebase origin/main 2>&1 | tail -1; "
        "systemctl --user restart tokenbaton-board-test-dec; sleep 2; URL=$(cat /tmp/claude-1000/s/620010622548/scratchpad/url); "
        "cp /tmp/claude-1000/s/620010622548/scratchpad/suites.sh tests/.suites-tmp.sh; timeout 900 legion-run bash -lc "
        "\"bash tests/.suites-tmp.sh . | grep -v '^ok'; echo suites=\\$?; rm -rf /tmp/dec-shots; node tests/decisions/e2e.mjs "
        "'$URL' --shots /tmp/dec-shots/p2 | tail -1\" 2>&1 | tail;\nrm tests/.suites-tmp.sh; git log --oneline -4")
pp = tc.parse_pane(PANE)
ok(pp is not None and pp["cmd"].startswith("git commit") and pp["cmd"].endswith("--oneline -4") and pp["complete"], "pane: prompt found, box text read, complete")
ok(tc.match_pending(pp["cmd"], [("toolu_A", REAL), ("toolu_B", "ls /tmp")]) == ("toolu_A", REAL), "pane matches the pending call, wrapping ignored")
ok(tc.match_pending(pp["cmd"], [("toolu_A", REAL.replace("dec-shots", "dec-shot"))]) is None, "a different pending command never matches")
ok(tc.match_pending(pp["cmd"], [("toolu_A", REAL), ("toolu_C", REAL)]) == ("toolu_A", REAL), "the same command twice: one command")
ok(tc.match_pending(pp["cmd"], [("toolu_A", REAL), ("toolu_C", REAL + "; rm -rf /tmp/z")]) is None, "two different candidates: no match (asks)")
r = tc.check(REAL, SCR)
ok(not r["ok"] and ("git commit" in r["reason"] or "built at run time" in r["reason"]), f"the real captured command asks ({r['reason']})")
three = [l.replace("1. Yes", "1. Yes, and don't ask again") if "1. Yes" in l else l for l in PANE]
ok(tc.parse_pane(three) is None, "pane: option 1 isn't plain Yes -> not this prompt")
ok(tc.parse_pane(PANE[:-4] + ["   3. Something else", " tab to amend · esc to cancel", ""]) is None or
   tc.parse_pane(PANE[:-5] + ["   1. Yes", " ❯ 2. No", "   3. Maybe", " esc to cancel"]) is None, "pane: a third option -> not this prompt")
other = [l.replace("This shell -c script runs rm and could not be checked", "This command could not be checked for dangerous rm operations") for l in PANE]
ok(tc.parse_pane(other) is None, "pane: a different prompt title -> ignored")
desc = PANE[:2] + [" │ Run the suites and screenshots"] + PANE[2:]
pd = tc.parse_pane(desc)
ok(pd and tc.match_pending(pd["cmd"], [("toolu_A", REAL)]) == ("toolu_A", REAL), "a description line in the box is dropped when matching")

shutil.rmtree(T)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
