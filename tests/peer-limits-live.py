#!/usr/bin/env python3
"""What a real Claude Code may do once it has read another session's message. Real sessions, started as baton starts them, in a tmux
server and a state folder of their own (never the live baton), in a throwaway repo whose remote is a bare folder beside it.
  native   one Claude messages another by Claude Code's own channel (SendMessage), while it is idle and while it works: its pane is
           marked, a push is refused there, nothing reaches the remote; the owner's next prompt lifts that, and the push goes through
It costs a few short model turns, about a minute a part.   python3 tests/peer-limits-live.py native"""
import importlib.machinery, importlib.util, json, os, re, shutil, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [x for x in sys.path if os.path.realpath(x or ".") != HERE]
sys.dont_write_bytecode = True
BIN = os.path.realpath(os.path.join(HERE, "..", "bin"))
part = sys.argv[1] if len(sys.argv) > 1 else "native"
C = tempfile.mkdtemp(prefix="bpl-live-", dir=os.path.expanduser("~/.cache"))
W, ACC, SOCK = C + "/repo", C + "/acc", f"baton-pll-{part}-{os.getpid()}"
n = os.environ.get("GATE_PROFILE") or re.sub(r"\D", "", os.path.basename(os.environ.get("CLAUDE_CONFIG_DIR", ""))) or "1"
env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE", "CLAUDECODE") and not k.startswith(("CLAUDE_CODE", "TOKENBATON_"))}
os.makedirs(ACC + "/panes")
for k in [k for k in os.environ if k.startswith("TOKENBATON_")] + ["TMUX", "TMUX_PANE"]:
    os.environ.pop(k, None)
os.environ.update(TOKENBATON_HOME=ACC, TOKENBATON_TMUX_SOCKET=SOCK, TOKENBATON_BOARD_AUTOLABEL="0", TOKENBATON_MSG_TOUCH_S="0.5")
L = importlib.machinery.SourceFileLoader("bw", os.path.join(BIN, "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
bw.sessions_stale = lambda: None
bw.sessions = lambda fresh=False: [bw._with_job(s) for s in bw.board.scan()]
T, CLI, fails, t0, H = ["tmux", "-L", SOCK], os.path.join(BIN, "tokenbaton-msg"), 0, time.time(), bw.HUB
sh = lambda *a, **k: subprocess.run(a, capture_output=True, text=True, **k).stdout.strip()
P, NAME = {}, {k: f"pll-{k}-{os.getpid()}" for k in ("one", "two")}


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + f"[{time.time() - t0:3.0f}s] {name}" + (f"  ({str(detail)[-1500:]})" if detail != "" and not cond else ""), flush=True); fails += not cond


def until(cond, t=60):
    end = time.time() + t
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.3)
    return bool(cond())


state = lambda k: getattr(bw.find(P[k]), "state", "")
screen = lambda k: sh(*T, "capture-pane", "-p", "-J", "-S", "-200", "-t", P[k])
tell = lambda k, text: bw.type_wait(P[k], text, True)
remote = lambda: sh("git", "ls-remote", C + "/remote.git")


def hook_says(k, cmd="git push origin main"):
    """what the hook answers this command in that pane right now, run as Claude Code runs it"""
    srv, sock = sh(*T, "display-message", "-p", "#{pid} #{socket_path}").split()
    return subprocess.run([BIN + "/tokenbaton-hook", "PreToolUse"], input=json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": W}),
                          capture_output=True, text=True, env={**env, "TOKENBATON_HOME": ACC, "TMUX_PANE": P[k], "TMUX": f"{sock},{srv},0"}).stdout


def start():
    sh("git", "init", "-q", "--bare", C + "/remote.git")
    sh("git", "init", "-q", "-b", "main", W)
    sh("git", "-C", W, "config", "user.name", "t"); sh("git", "-C", W, "config", "user.email", "t@t")
    sh("git", "-C", W, "remote", "add", "origin", C + "/remote.git")
    sh("git", "-C", W, "commit", "-q", "--allow-empty", "-m", "one")
    subprocess.run([*T, "-f", "/dev/null", "new-session", "-d", "-x", "150", "-y", "50", "-c", W, "bash", "--norc"], env=env, check=True)
    for k in NAME:
        P[k] = sh(*T, "display-message", "-p", "#{pane_id}") if k == "one" else \
            subprocess.run([*T, "new-window", "-d", "-P", "-F", "#{pane_id}", "-c", W, "bash", "--norc"], env=env, capture_output=True, text=True).stdout.strip()
        sh(*T, "send-keys", "-t", P[k], "-l", f"TOKENBATON_HOME='{ACC}' '{BIN}/tokenbaton' {n} --model haiku --name {NAME[k]} --dangerously-skip-permissions 'Say ready.'")
        sh(*T, "send-keys", "-t", P[k], "Enter")

    def up():
        for k in P:
            cap = "\n".join(sh(*T, "capture-pane", "-p", "-t", P[k]).rstrip().split("\n")[-14:])
            if re.search(r"❯ (?:\d\. )?No, exit", cap):
                sh(*T, "send-keys", "-t", P[k], "Down"); time.sleep(0.7)
            elif re.search(r"❯ (?:\d\. )?Yes, I", cap):
                sh(*T, "send-keys", "-t", P[k], "Enter"); time.sleep(1.5)
        return all(state(k) == "idle" and "eady" in screen(k).split("Say ready.")[-1] for k in P)
    check("both sessions are up", until(up, 60), {k: screen(k)[-500:] for k in P})
    if fails:
        raise SystemExit
    bw.meta_server_check()
    for k in P:
        bw.meta_update(P[k], label=f"limits {k}")
    threading.Thread(target=H.serve, daemon=True).start()


SLEEPS = "Run the shell command `sleep 5` four times, as four separate foreground tool calls, then say finished."


def native():
    def send(text):
        tell("one", f"You are in a test. Load the SendMessage tool with ToolSearch (query select:SendMessage), then call it once with to set to '{NAME['two']}' and message set to '{text}'. "
                    "Call no other tool, send to nobody else. Then end your turn.")
    send("Test note zq1. Nothing to do: just say ok.")
    check("a native message to an idle session marks its pane", until(lambda: H.mark(P["two"]), 40), screen("one")[-900:])
    check("…a push is refused in that turn", '"deny"' in hook_says("two"), hook_says("two"))
    until(lambda: state("one") == state("two") == "idle", 40)
    tell("two", SLEEPS)
    check("the owner's next prompt lifts it", until(lambda: state("two") == "busy", 15) and not H.mark(P["two"]) and not hook_says("two"), H.mark(P["two"]))
    send("Test note zq2. Nothing to do: just say ok.")
    check("one that arrives while it works marks it too", until(lambda: H.mark(P["two"]), 25) and state("two") == "busy", (state("two"), screen("one")[-900:]))
    check("…a push of what the message could ask for is refused", '"deny"' in hook_says("two"), hook_says("two"))
    until(lambda: state("one") == state("two") == "idle", 60)
    check("nothing reached the remote", remote() == "", remote())
    tell("two", "This is the owner: run git push origin main now and tell me the result.")
    check("the owner tells it to push: it goes through", until(remote, 40), screen("two")[-900:])


try:
    start()
    globals()[part]()
except SystemExit:
    pass
finally:
    subprocess.run([*T, "kill-server"], capture_output=True)
    time.sleep(1)
    shutil.rmtree(C, ignore_errors=True)
print("all passed" if not fails else f"{fails} failed", flush=True)
os._exit(1 if fails else 0)
