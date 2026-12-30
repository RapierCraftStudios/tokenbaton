"""tokenbaton board, on Windows: baton for the sessions on this PC.

  tokenbaton board                     start it unless it runs, and print its address
  tokenbaton board stop [--sessions]   end it. Its sessions keep running and are there again at the next start;
                                       --sessions ends them too
  tokenbaton board move [WHICH]        continue a conversation from another terminal here: lists the open and the recent ones to
                                       choose from (WHICH: words of its name or folder, or its ID). One that is still
                                       open moves once you have exited it there; nothing is closed for you
  tokenbaton board app BATON.EXE       a desktop app for it, next to the one you have for another machine: a copy with its
                                       own settings, icon colour and shortcuts, which starts the board with itself
`baton` is short for `tokenbaton board` (tokenbaton install-shims).
Settings, for any of them, kept in $TOKENBATON_HOME/board.json:
  --name "This PC"  --color "#ff9f1c"  --projects DIR  --port 7461
  --folders "E:\\projects;F:\\more"     folders outside your home where sessions may start too, all of them in one go; "" for none
A board that is running takes a changed setting at its next start: tokenbaton board stop, then tokenbaton board.
"env" in that file holds more of the board's settings, e.g. {"TOKENBATON_PRODACT": "0"} (no production approvals here) or
{"BATON_STT_AUTOFETCH": "1"} (fetch every speech model, not only the live one; "0": none)."""
import glob, json, os, re, shlex, shutil, subprocess, sys, time, urllib.error, urllib.request

BIN = os.path.dirname(os.path.realpath(__file__))
ACC = os.environ.get("TOKENBATON_HOME") or os.path.join(os.path.expanduser("~"), ".tokenbaton")
CONF = os.path.join(ACC, "board.json")
PID = os.path.join(ACC, "board.pid")
DEFAULT = {"name": "This PC", "color": "#ff9f1c", "projects": "", "folders": [], "port": 7461, "env": {}}


def read(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write(path, v):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(v, f, indent=2, ensure_ascii=False)
    os.replace(path + ".tmp", path)


def token():
    try:
        with open(os.path.join(ACC, "board-web.token"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def answers(port):
    """True: this board. False: nothing listens. None: something else has the port"""
    r = urllib.request.Request(f"http://127.0.0.1:{port}/api/accounts", headers={"Cookie": "bt=" + (token() or "-")})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r, timeout=3) as x:
            return "accounts" in json.load(x)
    except urllib.error.HTTPError:
        return None
    except urllib.error.URLError as e:
        return False if isinstance(e.reason, ConnectionRefusedError) else None
    except (OSError, ValueError):
        return None


def running():
    """the pid of the board this command started, or 0"""
    import winproc
    p = read(PID, 0)
    return p if isinstance(p, int) and p and winproc.alive(p) and any("tokenbaton-board-web" in a for a in winproc.argv(p)) else 0


def start(c):
    """'' once it answers, else why not"""
    import importlib.util
    import panehost
    if importlib.util.find_spec("winpty") is None:
        return f'pywinpty is missing. Install it with: "{sys.executable}" -m pip install pywinpty'
    try:
        panehost.shell()
    except panehost.CmdError as e:
        return str(e)
    port = int(c["port"])
    up = answers(port)
    if up:
        return ""
    if up is None and not running():
        return f"another program uses port {port}: choose one with --port"
    if not running():
        env = {k: v for k, v in os.environ.items() if not panehost.MARKS.match(k)}      # not a session, whoever starts it
        env.update(TOKENBATON_HOME=ACC, TOKENBATON_BOARD_NAME=c["name"], TOKENBATON_BOARD_COLOR=c["color"])
        if c["projects"]:
            env["TOKENBATON_PROJECTS"] = c["projects"]
        if c["folders"]:
            env["TOKENBATON_FOLDERS"] = os.pathsep.join(c["folders"])
        env.setdefault("BATON_STT_AUTOFETCH", "live")     # 230 MB, where all the speech models are 1.9 GB
        env.update({k: str(v) for k, v in c["env"].items()})
        flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        with open(os.path.join(ACC, "board.log"), "w", encoding="utf-8") as log:
            cmd = [sys.executable, "-X", "utf8", os.path.join(BIN, "tokenbaton-board-web"), "--port", str(port)]
            for extra in (subprocess.CREATE_BREAKAWAY_FROM_JOB, 0):       # it outlives the terminal, where that allows it
                try:
                    p = subprocess.Popen(cmd, env=env, cwd=os.path.expanduser("~"), stdin=subprocess.DEVNULL, stdout=log,
                                         stderr=log, creationflags=flags | extra)
                    break
                except PermissionError:
                    if not extra:
                        raise
        write(PID, p.pid)
    end = time.time() + 40
    while time.time() < end:
        if answers(port):
            return ""
        if not running():
            with open(os.path.join(ACC, "board.log"), encoding="utf-8", errors="replace") as f:
                return "it ended at once: " + (f.read().strip().splitlines() or ["no message"])[-1]
        time.sleep(0.2)
    return f"it doesn't answer; see {os.path.join(ACC, 'board.log')}"


def stop(sessions):
    import panehost, winproc
    p = running()
    if p:
        # its usage watcher ends with its parent, which Windows doesn't tell it: each stop left one scanning on
        own = [k for k in winproc.children(p) if [os.path.basename(a) for a in winproc.argv(k) or []][-6:-4] == ["tokenbaton-usage", "watch"]]
        winproc.terminate(p)                                # first, so that it doesn't start another
        for k in own:
            winproc.terminate(k)
    print("tokenbaton board: stopped" if p else "tokenbaton board: it wasn't running")
    if sessions:
        panehost.call(["kill-server"])
        print("tokenbaton board: its sessions are ended")
    return 0


# ── moving a conversation here ──────────────────────────────────────────────
BASE = os.path.join(os.path.expanduser("~"), ".claude")      # what every profile's sessions and projects point to


def about(path):
    """(folder, first thing asked) from the start of a transcript"""
    cwd = first = ""
    try:
        with open(path, "rb") as f:
            lines = f.read(256 << 10).splitlines()
    except OSError:
        return "", ""
    for line in lines:
        try:
            d = json.loads(line)
        except ValueError:
            continue
        cwd = cwd or d.get("cwd") or ""
        if not first and d.get("type") == "user" and not d.get("isMeta"):
            c = (d.get("message") or {}).get("content")
            t = c if isinstance(c, str) else next((x.get("text", "") for x in c or [] if x.get("type") == "text"), "")
            t = re.sub(r"(?s)<([\w-]+)[^>]*>.*?</\1>", "", t)            # reminders and the like, not what was typed
            first = " ".join(t.split())[:60]
        if cwd and first:
            break
    return cwd, first


def conversations(recent=12):
    """what can move here, the open ones first: {"sid", "cwd", "name", "pid" (0: not open), "at"}. Not those here already"""
    import winproc
    out, seen = [], set()
    for f in glob.glob(os.path.join(glob.escape(BASE), "sessions", "*.json")):
        j = read(f, {})
        p, sid = j.get("pid"), j.get("sessionId")
        if not isinstance(p, int) or not sid or j.get("kind") != "interactive" or not winproc.alive(p):
            continue
        if abs(winproc.created(p) - j.get("startedAt", 0) / 1000) > 120:
            continue                                        # its number is another program's by now
        seen.add(sid)
        if "BATON_TMUX" not in winproc.environ(p):
            out.append({"sid": sid, "cwd": j.get("cwd") or "", "name": j.get("name") or "", "pid": p, "at": j.get("promptedAt", 0) / 1000})
    out.sort(key=lambda c: -c["at"])
    fs = sorted(((os.path.getmtime(f), f) for f in glob.glob(os.path.join(glob.escape(BASE), "projects", "*", "*.jsonl"))), reverse=True)
    for at, f in fs:
        if recent <= 0:
            break
        sid = os.path.basename(f)[:-6]
        if sid in seen or not re.fullmatch(r"[0-9a-f-]{36}", sid):
            continue
        cwd, first = about(f)
        if cwd and first:
            out.append({"sid": sid, "cwd": cwd, "name": first, "pid": 0, "at": at})
            recent -= 1
    return out


def open_here(c):
    """a new window in the conversation's folder that resumes it; '' or why not"""
    import panehost
    if not os.path.isdir(c["cwd"]):
        return f"its folder is gone: {c['cwd']}"
    name = "".join(ch for ch in c["name"] if ch.isprintable())[:24]
    rc, pane, err = panehost.call(["new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "0:", "-c", c["cwd"], "-n", name])
    if rc:
        return err.strip()
    test = os.environ.get("TOKENBATON_TEST_LAUNCH") if os.environ.get("TOKENBATON_BOARD_TEST") == "1" else ""
    cmd = shlex.quote(test or os.path.join(BIN, "win", "tokenbaton").replace("\\", "/")) + " --resume " + c["sid"]
    rc, _, err = panehost.call(["send-keys", "-t", pane.strip(), "-l", "--", cmd, ";", "send-keys", "-t", pane.strip(), "Enter"])
    return err.strip() if rc else ""


def ago(t):
    s = max(0, time.time() - t)
    return f"{s / 60:.0f} min ago" if s < 5400 else f"{s / 3600:.0f} h ago" if s < 129600 else f"{s / 86400:.0f} days ago"


def move(which):
    import winproc
    cs = conversations(60 if which else 12)
    if which:
        ws = which.lower().split()
        cs = [c for c in cs if c["sid"].startswith(which.lower()) or all(w in (c["name"] + " " + c["cwd"]).lower() for w in ws)]
    if not cs:
        print("tokenbaton board: no conversation like that" if which else "tokenbaton board: nothing to move", file=sys.stderr)
        return 1
    if len(cs) > 1:
        for i, c in enumerate(cs[:20], 1):
            print(f"{i:3}  {'OPEN  ' if c['pid'] else '      '}{c['name'][:48]:50}{os.path.basename(c['cwd'])[:26]:28}{ago(c['at'])}")
        if not sys.stdin.isatty():
            return 0
        try:
            a = input("Move which? (numbers, e.g. 1 2; Enter for none) ").replace(",", " ").split()
        except (EOFError, KeyboardInterrupt):
            return 0
        cs = [cs[int(x) - 1] for x in dict.fromkeys(a) if x.isdigit() and 1 <= int(x) <= min(20, len(cs))]
    todo = []
    for c in cs:
        if c["pid"]:
            print(f"“{c['name']}” is open in another terminal. Exit it there (/exit, then q); it opens in baton right after.", flush=True)
            todo.append(c)
        else:
            why = open_here(c)
            print(f"“{c['name']}”: {why or 'open in baton'}", flush=True)
    try:
        while todo:                                         # two Claudes on one conversation would each write it their way
            for c in [c for c in todo if not winproc.alive(c["pid"])]:
                todo.remove(c)
                time.sleep(1)
                again = next((x for x in conversations(0) if x["sid"] == c["sid"]), None)
                if again:                                   # resumed there after all, e.g. by an account switch
                    todo.append(again)
                    continue
                why = open_here(c)
                print(f"“{c['name']}”: {why or 'open in baton'}", flush=True)
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nnot moved: " + ", ".join(f"“{c['name']}”" for c in todo))
    return 0


def shortcut(path, target, args, icon):
    q = lambda s: "'" + s.replace("'", "''") + "'"
    ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({q(path)});$s.TargetPath={q(target)};$s.Arguments={q(args)};"
          f"$s.IconLocation={q(icon)};$s.WorkingDirectory={q(os.path.dirname(target))};$s.Save()")
    return subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                          creationflags=subprocess.CREATE_NO_WINDOW).returncode == 0


def app(src, c):
    """copy the app at src (baton.exe) for this board. The one it is copied from isn't changed"""
    src = os.path.abspath(src)
    if os.path.basename(src).lower() != "baton.exe" or not os.path.isfile(src):
        print(f"tokenbaton board: no baton.exe at {src} (app/build.sh makes one)", file=sys.stderr)
        return 2
    dst = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "baton-this-pc")
    if os.path.normcase(os.path.dirname(src)) == os.path.normcase(dst):
        print("tokenbaton board: that is already this board's app", file=sys.stderr)
        return 2
    print("copying the app…", flush=True)
    code = os.path.join(dst, "resources", "app")
    try:
        shutil.copytree(os.path.dirname(src), dst, dirs_exist_ok=True, ignore=shutil.ignore_patterns("app", "*.lnk", "README.txt"))
        os.makedirs(code, exist_ok=True)
        for f in ("main.js", "package.json", "icon.png"):
            shutil.copy2(os.path.join(os.path.dirname(BIN), "app", f), code)
    except (shutil.Error, PermissionError) as e:
        print(f"tokenbaton board: close this board's app first ({str(e)[:200]})", file=sys.stderr)
        return 1
    data = os.path.join(os.environ["APPDATA"], "baton-this-pc")
    write(os.path.join(data, "config.json"), {
        **read(os.path.join(data, "config.json"), {}), "url": f"http://127.0.0.1:{c['port']}/?t={token()}", "name": c["name"], "color": c["color"],
        "start": [os.path.join(os.path.dirname(sys.executable), "python.exe"), "-X", "utf8", os.path.join(BIN, "tokenbaton_win.py"), "board"]})
    exe, icon = os.path.join(dst, "baton.exe"), os.path.join(data, "icon.ico")
    desktop = subprocess.run(["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Desktop')"], capture_output=True,
                             text=True, creationflags=subprocess.CREATE_NO_WINDOW).stdout.strip()
    name = "TokenBaton - " + "".join(ch for ch in c["name"] if ch not in '\\/:*?"<>|')
    for d in (desktop, os.path.join(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu", "Programs")):
        if os.path.isdir(d) and shortcut(os.path.join(d, name + ".lnk"), exe, "--instance=this-pc", icon):
            print("shortcut: " + os.path.join(d, name + ".lnk"))
    # without a session's marks: baton takes keys from your browser or app, never from a process inside a session
    import panehost
    env = {k: v for k, v in os.environ.items() if not panehost.MARKS.match(k) and not k.startswith(("TOKENBATON_", "ELECTRON_"))}
    subprocess.Popen([exe, "--instance=this-pc"], cwd=dst, env=env)
    return 0


def main(args):
    c, rest, i = {**DEFAULT, **read(CONF, {})}, [], 0
    while i < len(args):
        k = args[i][2:]
        if args[i] in ("--name", "--color", "--projects", "--folders", "--port"):
            if i + 1 >= len(args):
                print(f"tokenbaton board: --{k} needs a value", file=sys.stderr)
                return 2
            v = args[i + 1]
            fs = [x.strip() for x in v.split(os.pathsep) if x.strip()] if k == "folders" else []
            if k == "port" and not (v.isdigit() and 1024 <= int(v) <= 65535) or k == "projects" and not os.path.isdir(v) \
                    or not all(os.path.isdir(x) for x in fs) \
                    or k == "color" and not (len(v) == 7 and v[0] == "#" and all(x in "0123456789abcdefABCDEF" for x in v[1:])):
                print(f"tokenbaton board: {v!r} won't do for --{k}", file=sys.stderr)
                return 2
            c[k] = int(v) if k == "port" else os.path.abspath(v) if k == "projects" else [os.path.abspath(x) for x in fs] if k == "folders" else v
            i += 2
        else:
            rest.append(args[i]); i += 1
    if rest[:1] == ["stop"]:
        return stop("--sessions" in rest)
    if rest and rest[0] != "move" and (rest[0] != "app" or len(rest) != 2):
        print(__doc__)
        return 0 if rest[0] in ("help", "-h", "--help") else 2
    if c != read(CONF, None):
        write(CONF, c)
    why = start(c)
    if why:
        print("tokenbaton board: " + why, file=sys.stderr)
        return 1
    if rest[:1] == ["move"]:
        return move(" ".join(rest[1:]))
    print(f"baton for {c['name']}: http://127.0.0.1:{c['port']}/?t={token()}")
    return app(rest[1], c) if rest else 0
