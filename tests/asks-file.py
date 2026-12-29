#!/usr/bin/env python3
"""The ledger's file (bin/tokenbaton-asks): only a missing one is an empty ledger. One that can't be read or parsed stops the
command and stays as it is, it is UTF-8 whatever the locale says, and the file before the last change is kept. On 2026-12-29
a command started with another text encoding read 188 lines as none and saved that. The CLI in processes of its own and the
board's functions, in a temporary folder: no server, no network.          python3 tests/asks-file.py"""
import contextlib, importlib.machinery, importlib.util, io, json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != HERE]       # tests/typing.py is not typing
BIN = os.path.join(os.path.dirname(HERE), "bin")
sys.path.insert(0, BIN)
for k in [k for k in os.environ if k.startswith(("TOKENBATON_", "TMUX", "BATON_"))]:
    del os.environ[k]
T = tempfile.mkdtemp(prefix="asks-file-")
HOME = os.path.join(T, "home")
os.environ.update(TOKENBATON_HOME=HOME, TOKENBATON_COPILOT_HOME=os.path.join(HOME, "copilot"), TOKENBATON_BOARD_TEST="1",
                  TOKENBATON_TMUX_SOCKET="asks-file-none")
os.makedirs(os.path.join(HOME, "copilot"))
import winhost                                  # its stand-ins on Windows (fcntl); nothing elsewhere

F = os.path.join(HOME, "copilot", "asks.json")
PREV = os.path.join(HOME, "copilot", "asks.prev.json")
LOG = os.path.join(HOME, "copilot", "asks.jsonl")
WORDS = "“fix the café” 漢字 🎉"                  # ” has a byte that cp1252 has no character for, so that read fails
CP1252 = {"PYTHONUTF8": "0", "PYTHONIOENCODING": "", "PYTHONCOERCECLOCALE": "0", "LC_ALL": "C"}        # Linux: ASCII
fails = []


def ok(c, msg, why=""):
    print(("PASS " if c else "FAIL ") + msg + (f"  ({why})" if why != "" and not c else ""))
    c or fails.append(msg)


def rd(p):
    with open(p, "rb") as f:
        return f.read()


def wr(p, b):
    with open(p, "wb") as f:
        f.write(b)


def clear():
    for f in os.listdir(os.path.dirname(F)):
        p = os.path.join(os.path.dirname(F), f)
        if f.startswith("asks"):
            os.unlink(p)


def cli(*a, **env):
    cmd = [sys.executable, *([os.path.join(BIN, "winhost.py")] if winhost.WIN else []), os.path.join(BIN, "tokenbaton-asks"), *a, "--as", "%9"]
    r = subprocess.run(cmd, capture_output=True, timeout=60, env={**os.environ, **env})
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


def ledger(n=3):
    line = lambda i: {"id": f"a{i}", "words": f"{WORDS} {i}", "t": 2e9, "where": {"kind": "copilot", "cop": ""}, "by": "owner", "cop": "",
                      "holder": "copilot", "hsince": 2e9, "state": "doing", "until": None, "proof": [], "note": "", "upd": 2e9,
                      "upd_by": "owner", "hist": []}
    return json.dumps({"seq": n, "lines": [line(i + 1) for i in range(n)], "seen": 0}, ensure_ascii=False, indent=0).encode()


tmps = lambda: [f for f in os.listdir(os.path.dirname(F)) if f.endswith(".tmp")]

try:
    # ── a missing file ──
    rc, out, err = cli("list")
    ok(rc == 0 and "no lines" in out and not os.path.exists(F), "no file: an empty ledger, and reading makes none", (rc, out, err))
    rc, out, err = cli("new", "first " + WORDS)
    d = json.loads(rd(F).decode("utf-8")) if os.path.exists(F) else {"lines": []}
    ok(rc == 0 and [x["words"] for x in d["lines"]] == ["first " + WORDS], "no file: the first line starts one", (rc, err))
    ok(not os.path.exists(PREV), "... and there is nothing earlier to keep")

    # ── another text encoding ──
    clear()
    wr(F, ledger())
    probe = subprocess.run([sys.executable, "-c", "open(__import__('sys').argv[1]).read()", F], capture_output=True, env={**os.environ, **CP1252})
    ok(b"UnicodeDecodeError" in probe.stderr, "the encoding used here can't read the ledger's text", probe.stderr)
    was = rd(F)
    rc, out, err = cli("list", **CP1252)
    ok(rc == 0 and all(f"a{i} " in out for i in (1, 2, 3)) and rd(F) == was, "wrong encoding: every line is listed", (rc, out, err))
    rc, out, err = cli("note", "a2", "on it", **CP1252)
    d = json.loads(rd(F).decode("utf-8"))
    ok(rc == 0 and len(d["lines"]) == 3 and d["lines"][1]["note"] == "on it", "wrong encoding: a change keeps every line", (rc, err, len(d["lines"])))
    ok(all(x["words"] == f"{WORDS} {i + 1}" for i, x in enumerate(d["lines"])), "wrong encoding: the words stay as they were")
    ok(os.path.exists(PREV) and rd(PREV) == was, "the file before the change is kept, byte for byte")
    was = rd(F)
    rc, out, err = cli("new", "zweite Zeile", **CP1252)
    ok(rc == 0 and rd(PREV) == was and not tmps(), "the next change replaces that copy; no temporary file is left", (rc, err, tmps()))
    ok(all(json.loads(x) for x in rd(LOG).decode("utf-8").splitlines()), "the log is UTF-8 too")

    # ── a damaged file ──
    good, prev, log = ledger(), rd(PREV), rd(LOG)
    for what, bad in (("cut off", good[:-200]), ("empty", b""), ("not UTF-8", good.decode("utf-8").replace("漢字🎉", "").encode("cp1252", "replace")),
                      ("other JSON", b"[]"), ("no lines in it", b'{"seq": 3}')):
        wr(F, bad)
        for cmd in (("list",), ("note", "a1", "x"), ("new", "something else")):
            rc, out, err = cli(*cmd)
            ok(rc == 1 and "can't be read" in err and "asks.json" in err and "Traceback" not in err and rd(F) == bad,
               f"{what}: `{cmd[0]}` stops, says why and leaves it", (rc, out, err))
    ok(rd(PREV) == prev and rd(LOG) == log and not tmps(), "... nor the copy kept, nor the log")
    os.unlink(F)
    os.mkdir(F)                                    # there, and no read of it works
    rc, out, err = cli("new", "x")
    ok(rc == 1 and "can't be read" in err and os.path.isdir(F), "one that can't be opened: the same", (rc, err))
    os.rmdir(F)

    # ── the board, which loads the same module ──
    L = importlib.machinery.SourceFileLoader("bw", os.path.join(BIN, "tokenbaton-board-web"))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
    L.exec_module(m)
    ok(os.path.realpath(m.ASKS.path) == os.path.realpath(F), "the board under test uses the temporary ledger", m.ASKS.path)
    if os.path.realpath(m.ASKS.path) != os.path.realpath(F):
        sys.exit(1)
    clear()
    wr(F, good)
    ok(len(m.asks_public()["lines"]) == 3, "board: the page lists the lines")
    bad = good[:-200]
    wr(F, bad)
    os.utime(F, ns=(1, 1))                         # surely another version than the one it has read
    said = io.StringIO()
    with contextlib.redirect_stderr(said):
        ok([len(m.asks_public()["lines"]) for _ in range(3)] == [3, 3, 3], "board: damaged: the page keeps the last lines read")
        m.trackers_public()
        ok(said.getvalue().count("can't be read") == 1, "board: ... and says so once", said.getvalue())
        ok(m.asks_capture_session("%9", "new words") is None, "board: what is said meanwhile isn't filed")
        n = m.asks_apply("```baton-action\n" + json.dumps({"do": "ask", "id": "a1", "note": "x"}) + "\n```")
        ok(n and n[0]["op"] == "failed" and "can't be read" in n[0]["error"], "board: a copilot's change fails with the reason", n)
        ok("can't be read" in m.asks_read("a1"), "board: a copilot's read says so")
        m.trackers = lambda *a: {"trackers": [{"id": "k1", "title": "a tracker without a line", "status": "doing"}]}
        with contextlib.suppress(ValueError):
            m.asks_tick()
        with contextlib.suppress(ValueError):
            m.asks_seen()
    ok(rd(F) == bad and not os.path.exists(PREV) and not tmps(), "board: nothing it does writes over the damaged file")
    wr(F, good)
    os.utime(F, ns=(2, 2))
    ok(m.asks_seen(5.0) == 5.0 and len(m.ASKS.load()["lines"]) == 3 and rd(PREV) == good, "board: repaired: it goes on, and keeps the copy")
finally:
    shutil.rmtree(T, ignore_errors=True)
print(f"asks file: {'all passed' if not fails else str(len(fails)) + ' failed'}")
sys.exit(1 if fails else 0)
