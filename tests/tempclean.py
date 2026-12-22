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
    ("rm -rf /tmp/../home", False, "'..'"),
    ("rm -rf /tmp/x/../../home/dev", False, "'..'"),
    ("rm -rf /tmp/./x", False, "'.'"),
    ("rm -rf //tmp/../etc", False, "'..'"),
    ("rm -rf $HOME/tmp", False, "variable"),
    ("rm -rf \"$HOME/tmp/x\"", False, "variable"),
    ("rm -rf ${TMPDIR:-/tmp}/x", False, "variable"),
    ("rm -rf /tmpfoo/x", False, "not inside /tmp"),
    ("rm -rf /tmp/x /home/dev/y", False, "not inside /tmp"),
    ("rm -rf /tmp/x*", False, "glob straight under /tmp"),
    ("rm -rf /tmp/?", False, "glob straight under /tmp"),
    ("rm -rf /tmp/[a-z]*/x", False, "glob straight under /tmp"),
    ("rm -rf /tmp/tc-none/.*", False, "hidden-file glob"),
    ("rm -rf *", False, "relative"),
    ("cd /tmp/x; rm -rf *", False, "relative"),
    ("rm -rf /tmp/x && mv /home/dev/notes.txt /tmp/x", False, "mv source"),
    ("rm -rf /tmp/x && mv /tmp/x.log /home/dev/", False, "mv destination"),
    ("rm -rf /tmp/x\u00a0/home/dev", False, "U+00A0"),
    ("rm -rf /tmp/x\r/home/dev", False, "U+000D"),
    ("rm -rf /tmp/x\u202e", False, "U+202E"),
]
# variables ("Dangerous rm operation on possibly-empty variable path"): only values this same command surely set
MISSED = (f"S={SCR}/st; mkdir -p $S; for f in lean/orchestrate lean/lean engine-cli engine; do mkdir -p $S/$(dirname $f); "
          "git show origin/staging:bin/$f.mjs > $S/$f.mjs 2>/dev/null || rm -f $S/$f.mjs; done; cd $S; "
          "git -C ~/Projects/forgedock-wt/gate rev-parse --short origin/staging\n"
          "sed -n '/^ \\* Typed builder block/,/^}/p' lean/lean.mjs | cut -c1-400 | head -30\n"
          "L=$(grep -nE 'kind: \"dependency\"' lean/lean.mjs | cut -d: -f1); sed -n \"$((L-32)),$((L+2))p\" lean/lean.mjs | cut -c1-420")
TABLE += [
    # ── safe ──
    (MISSED, True, f"{SCR}/st/lean/orchestrate.mjs"),                       # the one missed on 22 Dec 2026, 15:40
    (f"S={SCR}; rm -f $S/a.mjs", True, f"{SCR}/a.mjs"),
    ("S=/tmp/tc-v; rm -rf \"$S\"/shots ${S}/b \"${S:?}\"/*.png", True, "/tmp/tc-v/*.png"),
    ("S=/tmp/tc-v\nB=$S/base\nrm -rf $B $B/*.tgz", True, "/tmp/tc-v/base/*.tgz"),
    ("export S=/tmp/tc-v && mkdir -p $S && rm -rf $S/x", True, "/tmp/tc-v/x"),
    ("ls /tmp && S=/tmp/tc-v && rm -rf $S/x", True, "/tmp/tc-v/x"),
    ("for d in /tmp/tc-a /tmp/tc-b; do rm -rf \"$d\"; done", True, "/tmp/tc-b"),
    ("bash -c 'S=/tmp/tc-v; rm -rf $S/x'", True, "/tmp/tc-v/x"),
    ("S=/tmp/tc-v; (cd /tmp; rm -rf $S/x)", True, "/tmp/tc-v/x"),
    # ── unsafe: not set, not surely set, or set to something else ──
    ("rm -f $S/$f.mjs", False, "$S isn't surely set"),
    (f"S={SCR}; rm -f $S/$f.mjs", False, "$f isn't surely set"),
    ("S=$HOME; rm -rf $S/x", False, "$S isn't surely set"),
    ("S=\"$HOME/tmp\"; rm -rf $S/x", False, "$S isn't surely set"),
    ("S=~/x; rm -rf $S/x", False, "$S isn't surely set"),
    ("S=/home/dev; rm -rf $S/x", False, "not inside /tmp"),
    ("rm -rf $S/x; S=/tmp/tc-v", False, "$S isn't surely set"),
    ("rm -rf /tmp/tc-v/$f; f=a", False, "$f isn't surely set"),
    ("S=; rm -rf $S/x", False, "$S isn't surely set"),
    ("S=/tmp; rm -rf $S", False, "not inside /tmp"),
    ("S=/tmp; rm -rf $S/*", False, "glob straight under /tmp"),
    ("S=/tmp/tc-v; rm -rf $S/../../home", False, "'..'"),
    ("S=/tmp/tc-v; f=..; rm -rf $S/$f", False, "'..'"),
    (f"S={OTHER}; rm -rf $S/x", False, "scratchpad"),
    (f"S={T}/wt; rm -rf $S", False, "git checkout"),
    ("S=$(mktemp -d); rm -rf $S/x", False, "mktemp"),
    ("S=$(cat /tmp/s); rm -rf $S/x", False, "$S isn't surely set"),
    ("read S < /tmp/s; rm -rf $S/x", False, "read"),
    ("S=/tmp/tc-v; read S; rm -rf $S/x", False, "read"),
    ("S=${1:-/tmp/tc-v}; rm -rf $S/x", False, "$S isn't surely set"),
    ("rm -rf ${S:-/tmp/tc-v}/x", False, "not a plain $NAME"),
    ("rm -rf /tmp/tc-v/$1", False, "not a plain $NAME"),
    ("S=/tmp/tc-v; rm -rf $S/$(cat /tmp/list)", False, "command output"),
    ("S=/tmp/tc-v; rm -rf $S/$(dirname a/b)", False, "command output"),
    ("S=/tmp/tc-v; S=/home/dev; rm -rf $S/x", False, "more than once"),
    ("S=/tmp/tc-v; S+=/../../home; rm -rf $S/x", False, "more than once"),
    ("S='/tmp/tc-v /home/dev'; rm -rf $S", False, "$S isn't surely set"),
    ("S=/tmp/tc-v rm -rf $S/x", False, "$S isn't surely set"),
    ("test -d /tmp/q && S=/tmp/tc-v; rm -rf $S/x", False, "$S isn't surely set"),
    ("test -d /tmp/q || S=/tmp/tc-v; rm -rf $S/x", False, "$S isn't surely set"),
    ("test -d /tmp/q ||\n S=/tmp/tc-v; rm -rf $S/x", False, "$S isn't surely set"),
    ("test -d /tmp/q || S=/tmp/tc-v && rm -rf $S/x", False, "$S isn't surely set"),
    ("if test -d /tmp/q; then S=/tmp/tc-v; fi; rm -rf $S/x", False, "$S isn't surely set"),
    ("(S=/tmp/tc-v); rm -rf $S/x", False, "$S isn't surely set"),
    ("test -d /tmp/q && { S=/tmp/tc-v; }; rm -rf $S/x", False, "$S isn't surely set"),
    ("S=/tmp/tc-v | cat; rm -rf $S/x", False, "$S isn't surely set"),
    ("S=/tmp/tc-v & rm -rf $S/x", False, "background"),
    ("S=/tmp/tc-v &\nrm -rf $S/x", False, "background"),
    ("timeout 5 export S=/tmp/tc-v; rm -rf $S/x", False, "$S isn't surely set"),
    ("S=/tmp/tc-v; bash -c 'rm -rf $S/x'", False, "$S isn't surely set"),
    ("S=/tmp/tc-v; unset S; rm -rf $S/x", False, "unset can change"),
    ("S=/tmp/tc-v; for i in 1 2; do rm -rf $S/x; unset S; done", False, "unset can change"),
    ("S=/tmp/tc-v; printf -v S %s /home/dev; rm -rf $S/x", False, "printf can change"),
    ("S=/tmp/tc-v; echo $((S++)); rm -rf $S/x", False, "may have changed"),
    ("S=/tmp/tc-v; for i in 1 2; do rm -rf $S/x; echo $((S++)); done", False, "may have changed"),
    ("S=/tmp/tc-v; echo hi {S}>/tmp/tc-w; rm -rf $S/x", False, "may have changed"),
    ("for d in /tmp/tc-a /home/dev; do rm -rf $d; done", False, "not inside /tmp"),
    ("for d in /tmp/tc-a $X; do rm -rf $d; done", False, "$d isn't surely set"),
    ("for d in /tmp/tc-a; do ls; done; rm -rf $d", False, "$d isn't surely set"),
    ("for d in /tmp/tc-a; do rm -rf $d; d=/home/dev; done", False, "more than once"),
    ("UID=/tmp/tc-v; rm -rf $UID/x", False, "$UID isn't surely set"),
    ("O=-rf; cd /tmp/tc-v && rm $O x", False, "option"),
    ("S=/tmp/tc-v; rm -rf $S/x; echo hi > $OUT/log", False, "$OUT isn't surely set"),
    ("S=/tmp/tc-v; D=/home/dev; rm -rf $S/x; cp /tmp/a $D/b", False, "not inside /tmp"),
    ("S=/tmp/tc-v; rm -rf $S/x && git push origin main", False, "push"),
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
OLD = "This shell -c script runs rm and could not be checked"
retitle = lambda t: [l.replace(OLD, t) for l in PANE]
ok(pp["left"] is None and pp["why"] == OLD, "pane: old wording, no countdown shown")
for t in ("This command could not be checked for dangerous rm operations", "Dangerous rm operation on '*': can't tell what that would remove",
          "We were unable to verify what this deletes", "Something new. Claude Code will automatically reject this call in 25 seconds"):
    ok(tc.parse_pane(retitle(t)) is not None, f"pane: another wording is read by structure ({t[:50]})")
for t in ("Claude wants to run this command", "This command requires approval", "Removes the old build folder",
          "A permission rule denies a command inside this shell -c script, so Claude Code could not check it for dangerous removals.",
          "A hook asked for confirmation: rm could not be checked"):
    ok(tc.parse_pane(retitle(t)) is None, f"pane: not a doubt about rm, or somebody's rule -> ignored ({t[:50]})")

# the 2.1.354 layout, from real screens: title and description above the box, the warning in a box of its own, a
# countdown that wraps, Yes preselected
def new_pane(cmd_lines, left="1:52", wrap=True, warn=None):
    warn = warn or [" │ Claude Code can't be sure it read this command the way the shell", " │ will, so it can't rule out a dangerous removal. Read the command, and",
                    " │ don't go ahead if you can't tell what it does."]
    cd = [f" ⚠ Claude Code will automatically block this request in {left}, to avoid", " holding up an unattended session"] if wrap else \
         [" ⚠ Claude Code will automatically block this request", f" in {left}, to avoid holding up an unattended session"]
    return ["● Bash(rm …)", "  ⎿  Waiting…", "", "─" * 70, " Bash command", " Run shell command", "╌" * 70] + [" │ " + l for l in cmd_lines] + \
           ["╌" * 70] + warn + cd + ["", "", " Do you want to proceed?", " ❯ 1. Yes", "   2. No", " ↑ 9 more lines",
           " tab to amend · ctrl+x r to report unwanted prompt · esc to cancel"]
NEW = ["rm -rf /tmp/dec-shots /tmp/trk-shots && mkdir -p", " /tmp/dec-shots/p2"]
NCMD = "rm -rf /tmp/dec-shots /tmp/trk-shots && mkdir -p /tmp/dec-shots/p2"
pn = tc.parse_pane(new_pane(NEW))
ok(pn and pn["cmd"] == "\n".join(NEW) and pn["left"] == 112, "new wording: command box read, not the warning's; 1:52 = 112 s")
ok(tc.match_pending(pn["cmd"], [("toolu_N", NCMD)]) == ("toolu_N", NCMD) and tc.check(NCMD, SCR)["ok"], "new wording: matches the pending call, and it passes")
ok(tc.parse_pane(new_pane(NEW, "0:25", wrap=False))["left"] == 25, "new wording: 0:25 on the next line = 25 s")
ok(tc.parse_pane(new_pane(NEW, "0:04"))["left"] == 4 and tc.parse_pane(new_pane(NEW, "25 s"))["left"] == 25 and
   tc.parse_pane(new_pane(NEW, "1m 52s"))["left"] == 112, "countdown: 0:04, 25 s, 1m 52s")
ok(tc.parse_pane(new_pane(NEW, warn=[" │ Dangerous rm operation on '*': Claude Code can't follow the directory", " │ changes in this command"])) is not None,
   "another real 2.1.354 warning is read too")
# the third wording, from the real screen (22 Dec 2026): a redraw left the box's first lines above the whole box
VAR = [" │ Dangerous rm operation on possibly-empty variable path: $S/$f.mjs in", " │ `rm -f $S/$f.mjs` (rewrite it as \"${S:?}\"/$f.mjs or use a literal path)"]
wrapped = [l[k:k + 66] for l in MISSED.split("\n") for k in range(0, len(l), 66)]
pv = tc.parse_pane(new_pane(wrapped, "1:33", warn=VAR))
ok(pv and pv["left"] == 93 and tc.maybe(new_pane(wrapped, "1:33", warn=VAR)) and tc.match_pending(pv["cmd"], [("toolu_V", MISSED)]) == ("toolu_V", MISSED),
   "possibly-empty variable wording: read, 1:33 = 93 s, matches the pending call")
pv = tc.parse_pane(new_pane(wrapped[:5] + wrapped, "1:33", warn=VAR))
ok(tc.match_pending(pv["cmd"], [("toolu_V", MISSED), ("toolu_B", "ls /tmp")]) == ("toolu_V", MISSED), "a redrawn box (its first lines twice) still matches")
ok(tc.match_pending("\n".join(["rm -rf /home/dev/x"] + wrapped[1:5] + wrapped), [("toolu_V", MISSED)]) is None, "other text above the command: no match")
ok(tc.match_pending(pv["cmd"], [("toolu_V", MISSED), ("toolu_W", MISSED + "; rm -rf /tmp/z")]) is None, "a redrawn box and two candidates: no match")
gone = new_pane(NEW) + ["", " Pick one", " ❯ 1. Production", "   2. Staging", " Enter to select · esc to cancel"]
ok(tc.parse_pane(gone) is None, "a different dialog below an old prompt: the old one is not read")
ok(tc.maybe(new_pane(NEW)) and tc.maybe(PANE) and tc.maybe(new_pane(["bash /tmp/hook/x.sh; rm -rf /tmp/hook"])), "quick look: both wordings, whatever the command says")
ok(tc.maybe(new_pane(NEW)[:-6]) and not tc.maybe([" Edit file", " Do you want to make this edit to a.py?"]), "quick look: options cut off is fine; other prompts aren't read")
ok(tc.has_rm("cd /tmp/x && rm -rf y") and tc.has_rm("/bin/rm x") and not tc.has_rm("git log --format=%H; npm-rm x; ls form"), "has_rm")
import time
big = new_pane([f"echo line {n} of a long script that wraps" for n in range(280)] + NEW); ts = []
for _ in range(50):
    t0 = time.perf_counter(); tc.maybe(big[-60:]); tc.parse_pane(big); ts.append((time.perf_counter() - t0) * 1000)
ms = min(ts)                                       # the best of 50: the machine's load isn't what is measured
ok(ms < 10, f"reading a 300-line screen stays fast ({ms:.2f} ms)")
desc = PANE[:2] + [" │ Run the suites and screenshots"] + PANE[2:]
pd = tc.parse_pane(desc)
ok(pd and tc.match_pending(pd["cmd"], [("toolu_A", REAL)]) == ("toolu_A", REAL), "a description line in the box is dropped when matching")

shutil.rmtree(T)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
