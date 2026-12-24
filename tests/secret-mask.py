#!/usr/bin/env python3
"""A key or code the owner pastes is never stored: each token shape secretmask masks, what it must leave alone (SHAs, URLs,
ids, paths), every baton store that keeps the owner's words, and tokenbaton-redact over data stored before. Every token here
is made up at run time. No server, no tmux.        python3 tests/secret-mask.py"""
import os, sys
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [p for p in sys.path if os.path.realpath(p or ".") != HERE]      # tests/typing.py is not the stdlib's
import base64, glob, gzip, hashlib, importlib.machinery, importlib.util, json, random, shutil, sqlite3, string, subprocess, tempfile, time

BIN = os.path.join(HERE, "..", "bin")
T = tempfile.mkdtemp(prefix="baton-secret-mask-")
os.environ.update(TOKENBATON_HOME=T, TOKENBATON_TMUX_SOCKET="baton-secret-mask-none", TOKENBATON_BOARD_AUTOLABEL="0")
os.environ.pop("TOKENBATON_BOARD_TEST", None)
sys.path.append(BIN)
import secretmask as S

R = random.Random(20261224)
pick = lambda chars, n: "".join(R.choice(chars) for _ in range(n))
HEX, AN, B64U = "0123456789abcdef", string.ascii_letters + string.digits, string.ascii_letters + string.digits + "-_"
b64 = lambda n: base64.b64encode(R.randbytes(n)).decode()
b64u = lambda n: base64.urlsafe_b64encode(R.randbytes(n)).decode().rstrip("=")
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


def pem(kind="RSA "):
    return f"-----BEGIN {kind}PRIVATE KEY-----\n" + "\n".join(b64(48) for _ in range(6)) + f"\n-----END {kind}PRIVATE KEY-----"


zoho = lambda: f"1000.{pick(HEX, 32)}.{pick(HEX, 32)}"
try:
    # ── each shape ──
    for name, make, keep in (
            ("a Zoho code", zoho, "1000."),
            ("a Zoho code cut short", lambda: zoho()[:45], "1000."),
            ("GitHub ghp_", lambda: "ghp_" + pick(AN, 36), "ghp_"),
            ("GitHub gho_", lambda: "gho_" + pick(AN, 36), "gho_"),
            ("GitHub github_pat_", lambda: "github_pat_" + pick(AN, 22) + "_" + pick(AN, 59), "github_pat_"),
            ("sk-ant-", lambda: "sk-ant-api03-" + pick(B64U, 93) + "AA", "sk-ant-"),
            ("sk-", lambda: "sk-" + pick(AN, 24) + "7" + pick(AN, 23), "sk-"),
            ("sk-proj-", lambda: "sk-proj-" + pick(B64U, 60) + "4" + pick(B64U, 40), "sk-proj-"),
            ("AWS AKIA", lambda: "AKIA" + pick(string.ascii_uppercase + "234567", 16), "AKIA"),
            ("a JWT", lambda: f"eyJ{b64u(24)}.{b64u(90)}.{b64u(32)}", "eyJ"),
            ("64 hex characters", lambda: pick(HEX, 64), ""),
            ("32 hex characters", lambda: pick(HEX, 32), ""),
            ("42 hex characters", lambda: pick(HEX, 42), "")):
        for before, after in (("", ""), ("the code is ", ", use it now"), ("KEY=", "\nthen restart"), ("(", ")"), ("“", "”"), ("`", "`.")):
            tok = make()
            got = S.mask(before + tok + after)
            left = got[len(before):len(got) - len(after)]
            if not (got.startswith(before + keep) and got.endswith(S.MARK + after) and len(left) <= len(keep or "1234") + len(S.MARK) and S.mask(got) == got):
                check(f"{name} is masked, the words around it stay", False, S.mask(repr(before)) + f" … {len(left)} characters left")
                break
        else:
            check(f"{name} is masked, the words around it stay", True)
    n = sum(S.MARK not in S.mask("use " + b64(R.randint(30, 60))) for _ in range(2000))
    check("random base64 of 40 characters and up (it goes by how shuffled it looks: 98% or better)", n <= 40, f"{n} of 2000 missed")
    n = sum(S.MARK not in S.mask("use " + pick(AN, 40)) for _ in range(2000))
    check("random letters and digits, 40 long", n <= 10, f"{n} of 2000 missed")
    for kind in ("RSA ", "", "EC ", "OPENSSH ", "ENCRYPTED "):
        p = pem(kind)
        g = S.mask(f"here:\n{p}\nput it on the server")
        check(f"a PEM block ({kind.strip() or 'PKCS8'})", g == f"here:\n-----BEGIN {kind}PRIVATE KEY----- {S.MARK}\nput it on the server" and S.mask(g) == g, len(g))
    g = S.mask("key " + pem()[:200])
    check("a PEM block cut short: to its end", g == f"key -----BEGIN RSA PRIVATE KEY----- {S.MARK}" and S.mask(g) == g, len(g))
    pw = pick(AN, 12)
    check("a password in a URL", S.mask(f"postgres://app:{pw}@db.host:5432/x") == f"postgres://app:{S.MARK}@db.host:5432/x")
    check("a token in a URL's query", S.mask(f"https://a.b/cb?state=1&code={zoho()}&x=2") == f"https://a.b/cb?state=1&code=1000.{S.MARK}&x=2"
          and S.mask(f"https://a.b/?access_token={pick(AN, 20)}#top") == f"https://a.b/?access_token={S.MARK}#top")
    sha = pick(HEX, 40)
    check("40 hex called a token or secret", S.mask(f"the API key is {sha}") == f"the API key is {sha[:4]}{S.MARK}" and S.MARK in S.mask(f"client_secret={sha}"))
    a, b = zoho(), "ghp_" + pick(AN, 36)
    check("two in one line", S.mask(f"{a} and {b}") == f"1000.{S.MARK} and ghp_{S.MARK}")

    # ── what stays ──
    for name, s in (
            ("short SHAs", f"merge {pick(HEX, 7)} and {pick(HEX, 9)}, then {pick(HEX, 12)}"),
            ("a full SHA", f"the fix is {sha} on main"), ("commit:<sha>", f"commit:{sha}"), ("owner/repo@sha", f"proof acme/tool@{sha}"),
            ("a commit URL", f"https://github.com/acme/tool/commit/{sha}"), ("a local commit", f"local:/home/dev/Projects/tool@{sha}"),
            ("PR numbers", "fix #44815 and acme/tool#1203, PR 44771"), ("a run URL", "https://github.com/acme/tool/actions/runs/20480000123/job/58790000456"),
            ("a page URL with a long id", f"https://www.notion.so/acme/Plan-{pick(HEX, 32)}?pvs=4"),
            ("a URL with short arguments", "https://a.b/x?code=200&t=120s&key=name&token=short"),
            ("the tailnet report URL", "http://100.105.62.23:7460/ledger-masks-secrets-2026-12-24/"),
            ("a UUID", "session 16264e15-21b8-403c-be5c-d324c82164f0 ended"), ("UUIDs in a path", "/home/dev/.claude/projects/-home-dev-Projects-tool/16264e15-21b8-403c-be5c-d324c82164f0.jsonl"),
            ("a sha256 digest", f"image@sha256:{pick(HEX, 64)}"), ("SHA-256 in prose", f"SHA-256 `{pick(HEX, 64)}`"),
            ("a long path", "/home/dev/Projects/tokenbaton-wt/ledger-masks-secrets/bin/tokenbaton-board-web.html"),
            ("a branch name", "feature/copilot-limit-switch-for-every-session-2026-12-24"),
            ("a constant and a long function name", "TOKENBATON_COPILOT_SANDBOX_TIMEOUT_SECONDS getServerSidePropsForDashboardOverviewPage"),
            ("a tool id", "toolu_01" + pick(AN, 22)), ("ledger, task and session ids", "a809 t112 %252 q74 c:0a1b2c3d4e"),
            ("a long number", "12345678901234567890123456789012345"), ("a ruler", "-" * 60 + " " + "=" * 60 + " " + "_" * 40),
            ("words that start like a prefix", "task-force-of-twenty-people sk-learn-style-pipelines-everywhere AKIA eyJ ghp_ 1000.50 1000.5.2"),
            ("a public key block", "-----BEGIN PUBLIC KEY----- is fine to share"), ("plain talk", "ok, ship it once CI is green; ping me at 09:15")):
        check(f"left alone: {name}", S.mask(s) == s, S.mask(s))
    o = {"a": [zoho(), 3, None, True], zoho(): "x"}
    was = json.dumps(o)
    m = S.mask_obj(o)
    check("mask_obj: values, not keys; the object itself is unchanged", m["a"] == [f"1000.{S.MARK}", 3, None, True] and list(m) == list(o) and json.dumps(o) == was)
    t = time.perf_counter()
    S._mask(("the quick brown fox deploys /home/dev/Projects/tool/bin and " + sha + " ") * 4000, lambda k: None)
    S._mask("a" * 200000 + "eyJ" * 20000 + "-----BEGIN RSA PRIVATE KEY-----" * 500, lambda k: None)
    check("half a megabyte of text takes well under 5 s", time.perf_counter() - t < 5, f"{time.perf_counter() - t:.2f}s")

    # ── every store that keeps the owner's words ──
    L = importlib.machinery.SourceFileLoader("bw", os.path.join(BIN, "tokenbaton-board-web"))
    bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
    bw.sessions_stale = lambda: None
    bw.sendq_kick = lambda pid: None
    bw.find = lambda pid, *a, **k: None
    secret = zoho()
    say = f"the Zoho code is {secret}, swap it for a refresh token"
    shown = f"the Zoho code is 1000.{S.MARK}, swap it for a refresh token"

    x = bw.asks_capture_session("%9", say)
    bw.asks_capture_copilot(say, {})
    lines = bw.ASKS.load()["lines"]
    check("the ledger: a session's send and a copilot message", len(lines) == 2 and all(l["words"] == shown for l in lines), len(lines))
    check("... the same words again are still one line", bw.asks_capture_session("%9", say)["id"] == x["id"])
    bw.askstore.apply(bw.ASKS, {"id": x["id"], "note": say}, "%9")
    bw.askstore.apply(bw.ASKS, {"new": say, "holder": "copilot"}, "%9")
    long = bw.asks_capture_session("%9", "x " * 1990 + secret)
    check("... cut at its length limit, no part of the token is left", secret[5:20] not in long["words"])
    bw.cop_tasks(lambda ts: ts.append({"id": "t1", "to": "%9", "q": say[:4000], "t": 1.0, "state": "asked"}))
    task = bw.cop_tasks()[0]
    check("a copilot's task", task["q"] == shown)
    check("... is still matched to the session's own transcript, which has it whole",
          bw.task_text_match(task["q"], say) and bw.task_text_match(S.mask(f"use {secret}")[:4000], f"use {secret}") and not bw.task_text_match(task["q"], "something else entirely, of the same length"))
    it = bw.sendq_add("%9", say, "it is working")
    check("a held send is typed as it was sent", bw.sendq_all()["%9"][0]["text"] == say)
    bw._sendq_log_ended("%9", [it], dropped="test")
    bw._sendq = None                                        # baton restarted
    r = bw.sendq_of("%9")[0]
    check("... after a restart it waits for the owner instead of typing the mask", r["stuck"] and r["text"] == shown and "restarted" in r["why"], r["why"])
    d = bw.cop_draft({"version": 0, "text": say})
    check("a draft reads back as typed", d["text"] == say and bw.cop_draft()["text"] == say)
    check("... and its next version saves", bw.cop_draft({"version": 1, "text": say + "!"})["version"] == 2 and bw.cop_draft()["text"] == say + "!")
    bw._drafts.clear()
    check("... masked after a restart", bw.cop_draft() == {"version": 2, "text": shown + "!"})
    bw.cop_log(ev="turn", msg=say, answer=say, actions=[{"do": "send", "to": "%9", "text": say}])
    bw.beh_log(ev="send", to="%9", text=say)
    bw.aa_audit(ev="run", card={"text": say})
    bw.cop_act_save({"id": "r1", "msg": say, "cards": [{"text": say}]})
    bw._claims_append({"cid": "r1.0", "st": "done", "t": time.time(), "res": {"done": say}})
    bw.cop_questions(lambda qs: qs.append({"id": "q1", "t": time.time(), "state": "open", "title": say, "answer": say}))
    bw.dec_state(lambda st: st["edits"].__setitem__("c:1", {"t": time.time(), "fields": {"text": say}, "orig": say}))
    bw.auto_feed(lambda f: f["wakes"].append({"text": say}))
    bw._auto_q.append({"kind": "msg", "text": say})
    bw.wq_save()
    bw.watches(lambda d: d["watches"].append({"state": "active", "text": say}))
    bw.trackers(lambda d: d["trackers"].append({"id": "k1", "status": "active", "title": say, "t": time.time()}))
    bw.goals(lambda d: d["goals"].append({"id": "g1", "title": say}))
    bw.mem_write("zoho", "project", say, say)
    bw.meta_save({"panes": {"%9": {"label": say}}})
    st = bw.ds()
    st.raise_item("c:1", "card", title=say, body={"do": "send", "text": say}, diff=say)
    st.update_body("c:1", {"do": "send", "text": say}, say)
    st.transition("c:1", "dismissed", by="owner", reason=say, answer=say)
    check("the decision store", st.get("c:1")["body"]["text"] == shown and st.get("c:1")["answer"] == shown)
    bw.TOPICS.file("r1", [{"topic": "k1", "title": say, "kind": "decision", "how": "marked", "text": say, "q": "q1"}])
    bw.TOPICS.answer("q1", say)
    bw.TOPICS.brief("k1", say, say)
    bw._body = {"etag": "x", "raw": json.dumps({"sessions": [{"paras": [say]}]}).encode(), "gz": gzip.compress(b"{}")}
    bw._body_save()
    check("the page's snapshot, with the sessions' screens", json.loads(gzip.open(bw.SNAP_F).read())["sessions"][0]["paras"] == [shown])

    def held(root):
        """files under root with any part of the token in them"""
        out = []
        for f in glob.glob(root + "/**/*", recursive=True):
            if os.path.isfile(f):
                raw = open(f, "rb").read()
                raw = gzip.decompress(raw) if f.endswith(".gz") else raw
                if any(p.encode() in raw for p in secret.split(".")[1:]):
                    out.append(os.path.relpath(f, root))
        return out
    n = len(glob.glob(T + "/**/*.json*", recursive=True))
    check("no file baton wrote has any part of it", n >= 18 and not held(T), (n, held(T)))

    # ── tokenbaton-redact: what was stored before ──
    O = T + "-old"
    os.makedirs(O + "/copilot/memory"); os.makedirs(O + "/backups/golive-1/state/copilot")
    line = {"id": "a809", "words": f"“{say}” → naïve\n{pem()}", "t": 1.5, "state": "doing", "hist": [{"text": say}]}
    keep = {"id": "a1", "words": f"the fix is {sha}", "t": 1, "hist": []}
    ledger = {"seq": 809, "lines": [keep, line], "seen": 0}
    w = lambda f, s: open(f"{O}/{f}", "w").write(s)
    w("copilot/asks.json", json.dumps(ledger, ensure_ascii=False, indent=0))
    w("copilot/asks.json.665.tmp", json.dumps(ledger, ensure_ascii=False, indent=0)[:-150])       # a write that was cut off
    w("backups/golive-1/state/copilot/asks.json", json.dumps(ledger))
    log = [json.dumps(keep), json.dumps(line, ensure_ascii=False), json.dumps(line), json.dumps({"u": f"postgres://a:{'p' * 3}@h/", "k": {"words": 5}}), "not json " + sha, json.dumps(keep)]
    w("copilot/asks.jsonl", "\n".join(log) + "\n")
    w("copilot/log.jsonl", json.dumps({"msg": say}) + "\n" + json.dumps({"msg": say})[:60])       # its last line is still being written
    w("copilot/memory/z.md", say)
    w("board-web.token", secret)                            # not the owner's words: never touched
    with gzip.open(O + "/board-snapshot.json.gz", "wt") as f:
        f.write(json.dumps({"asks": ledger}))
    db = sqlite3.connect(O + "/baton-decisions.db")
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE items (id TEXT PRIMARY KEY, body TEXT, answer TEXT, t REAL)")
    db.executemany("INSERT INTO items VALUES (?, ?, ?, ?)", [("c:1", json.dumps({"text": say}), say, 1.0), ("c:2", "{}", "ok", 2.0)] + [(f"d{i}", "{}", say, 0) for i in range(300)])
    db.commit()
    db.execute("DELETE FROM items WHERE id LIKE 'd%'")
    db.commit()
    db.close()

    # a go-live snapshot: state/, record.json beside it, and the hashes snap.py restore compares before it restores
    G = O + "/backups/golive-1"
    record = {"t": 1.5, "watches": {"w1": {"text": say}}, "items": {"c:1": ["open", 3]}, "page_watches": ["w1"]}
    w("backups/golive-1/record.json", json.dumps(record))
    w("backups/golive-1/state/copilot/activity.jsonl", json.dumps({"q": say}) + "\n")
    w("backups/golive-1/state/copilot/usage.txt", "7")          # hashed, and no file this tool masks
    sdb = sqlite3.connect(G + "/state/baton-decisions.db")
    sdb.execute("CREATE TABLE items (id TEXT PRIMARY KEY, body TEXT)")
    sdb.execute("INSERT INTO items VALUES ('c:1', ?)", (say,))
    sdb.commit(); sdb.close()
    # a database copied with its empty -wal and its -shm, as snap.py takes the topics; nothing in it to mask
    tdb = sqlite3.connect(G + "/topics.db")
    tdb.execute("PRAGMA journal_mode=WAL")
    tdb.execute("CREATE TABLE topics (id TEXT PRIMARY KEY, title TEXT)")
    tdb.execute("INSERT INTO topics VALUES ('k1', 'plain')")
    tdb.commit()
    tdb.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    SIDE = ("copilot/topics.db", "copilot/topics.db-wal", "copilot/topics.db-shm")
    for f in SIDE:
        shutil.copy2(f"{G}/{f[8:]}", f"{G}/state/{f}")
    tdb.close(); os.unlink(G + "/topics.db")
    HASHED = ("copilot/asks.json", "copilot/activity.jsonl", "copilot/usage.txt", "baton-decisions.db", *SIDE)
    sha256 = lambda f: hashlib.sha256(open(f"{G}/state/{f}", "rb").read()).hexdigest()
    w("backups/golive-1/hashes.json", json.dumps({f: sha256(f) for f in HASHED}))
    hashes = lambda: json.load(open(G + "/hashes.json"))
    snap_ok = lambda: all(sha256(f) == h for f, h in hashes().items())            # snap.py restore's own check
    check("the snapshot passes snap.py's check before", snap_ok())
    before = {f: open(f, "rb").read() for f in glob.glob(O + "/**/*", recursive=True) if os.path.isfile(f)}

    def redact(*a):
        r = subprocess.run([sys.executable, BIN + "/tokenbaton-redact", *a], capture_output=True, text=True, env={**os.environ, "TOKENBATON_HOME": O}, timeout=60)
        out = r.stdout + r.stderr
        check(f"redact {' '.join(a) or '(dry run)'}: its output never shows the token", not any(p in out for p in secret.split(".")[1:]))
        return r.returncode, out
    rc, out = redact()
    same = all(open(f, "rb").read() == b for f, b in before.items() if not f.endswith(("-shm", "-wal")))
    check("a dry run names the files and the line, and writes nothing", rc == 0 and "copilot/asks.json " in out and "ledger lines: a809\n" in out and "backups" not in out and same, S.mask(out))
    size, ino = os.path.getsize(O + "/copilot/asks.jsonl"), os.stat(O + "/copilot/asks.jsonl").st_ino
    app = open(O + "/copilot/asks.jsonl", "a", buffering=1)          # the server has it open
    rc, out = redact("--apply")
    app.write('{"later": 1}\n'); app.close()
    check("--apply: done, and read again", rc == 0 and "nothing left" in out, S.mask(out))
    new = open(O + "/copilot/asks.jsonl").read().split("\n")
    check("a log keeps its file, its size and every line's place", os.stat(O + "/copilot/asks.jsonl").st_ino == ino and new[-2] == '{"later": 1}'
          and sum(len(l.encode()) + 1 for l in new[:-2]) == size)
    check("... each line is what masking its values gives, the others are untouched",
          [json.loads(l) for l in new[:3]] == [S.mask_obj(json.loads(l)) for l in log[:3]] and new[0] == log[0] and new[4] == log[4] and new[5] == log[5])
    check("... a mask longer than what it hides is shortened to fit", len(json.loads(new[3])["u"]) <= len("postgres://a:ppp@h/") and "ppp" not in new[3] and json.loads(new[3])["k"] == {"words": 5}, new[3])
    check("the ledger is what masking its values gives", json.load(open(O + "/copilot/asks.json")) == S.mask_obj(ledger))
    db = sqlite3.connect(O + "/baton-decisions.db")
    check("a database's rows", db.execute("SELECT body, answer FROM items ORDER BY id").fetchall() == [(json.dumps({"text": shown}), shown), ("{}", "ok")])
    db.close()
    left = held(O)
    check("nothing outside the backups has any part of it, deleted rows included (but a line still being written)",
          sorted(left) == ["backups/golive-1/record.json", "backups/golive-1/state/baton-decisions.db", "backups/golive-1/state/copilot/activity.jsonl",
                           "backups/golive-1/state/copilot/asks.json", "board-web.token"], left)
    hs = open(G + "/hashes.json").read()
    rc, out = redact("--backups")
    check("--backups, a dry run: names record.json and the hashes, writes neither", rc == 0 and "backups/golive-1/record.json  (zoho 1)" in out
          and "would refresh 3 hashes" in out and open(G + "/hashes.json").read() == hs and json.load(open(G + "/record.json")) == record, S.mask(out))
    rc, out = redact("--apply", "--backups")
    check("--backups: the copies too", rc == 0 and held(O) == ["board-web.token"], S.mask(out))
    check("record.json is masked, the rest of it as it was", json.load(open(G + "/record.json")) == S.mask_obj(record) != record)
    check("a masked snapshot still passes snap.py's hash check", snap_ok() and list(hashes()) == list(HASHED)
          and [f for f in HASHED if hashes()[f] != json.loads(hs)[f]] == [f for f in HASHED if f != "copilot/usage.txt" and f not in SIDE])
    w("backups/golive-1/hashes.json", hs)                       # masked by the tool as it was before: its hashes are stale
    rc, out = redact("--apply", "--backups")
    check("... also one that an earlier run masked", rc == 0 and "nothing to mask" in out and "refreshed 3 hashes" in out and snap_ok(), S.mask(out))
    w("backups/golive-1/state/copilot/usage.txt", "8")
    hs = open(G + "/hashes.json").read()
    rc, out = redact("--apply", "--backups")
    check("a file changed by something else is named, and its hash stays", rc == 1 and "not by this tool: copilot/usage.txt" in out
          and open(G + "/hashes.json").read() == hs and not snap_ok(), S.mask(out))
    w("backups/golive-1/state/copilot/usage.txt", "7")
    # one with something to mask: SQLite removes its -wal and -shm, so their hashes go too
    tdb = sqlite3.connect(G + "/state/copilot/topics.db")
    tdb.execute("INSERT INTO topics VALUES ('k2', ?)", (say,))
    tdb.commit()
    shutil.copytree(G + "/state/copilot", G + "/c2")
    tdb.close()
    for f in SIDE:
        shutil.copy2(f"{G}/c2/{f[8:]}", f"{G}/state/{f}")
    shutil.rmtree(G + "/c2")
    w("backups/golive-1/hashes.json", json.dumps({f: sha256(f) for f in HASHED}))
    rc, out = redact("--apply", "--backups")
    check("a database copied with a full write-ahead log is masked, and the snapshot passes",
          rc == 0 and "topics.db  (zoho 1)" in out and snap_ok() and "copilot/topics.db" in hashes() and held(O) == ["board-web.token"], S.mask(out))
    rc, out = redact("--apply", "--backups")
    check("again: nothing to mask, no copy left behind", rc == 0 and "nothing to mask" in out and not glob.glob(O + "/**/*.redact", recursive=True), S.mask(out))
finally:
    shutil.rmtree(T, ignore_errors=True)
    shutil.rmtree(T + "-old", ignore_errors=True)
print("all passed" if not fails else f"{fails} failed")
sys.stdout.flush()
os._exit(1 if fails else 0)
