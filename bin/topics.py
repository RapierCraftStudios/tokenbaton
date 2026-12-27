"""Topics: what the copilots say, filed by the thing it is about (loaded by tokenbaton-board-web).

A topic is a tracker, by its id. The copilot starts a paragraph with a marker, [[t:k50]]; it holds until the next one and
covers the cards and questions below it. The marker is for baton only: Strip takes it out of a reply while it streams, so no
page, voice or other copilot ever sees one.

A paragraph goes to the first of these that applies: its marker (a topic that exists), the topic the owner wrote in, for an
update the one topic its events are linked to, else nowhere ("none"). Never a guess.

A topic grouped into another keeps its own messages: `into` alone says where they show, so taking it apart loses nothing.
Its brief is what stays true when a copilot's context is reset: now and open in the copilot's words, decided in the owner's.

    topics.py stats DB [HOURS]          how the last day's paragraphs were filed
    topics.py sample DB [N] [HOURS]     N of them at random, to check by hand
    topics.py check DB RIGHT TOTAL      what that check found; updates in the chat can be made one line each only after a good one"""
import json, os, re, sqlite3, sys, threading, time

from secretmask import mask                      # a pasted key or code never reaches the file

KEEP_S = 30 * 86400
TEXT_MAX = 12000                        # characters of one paragraph group
SAY_MAX = 200                           # of a brief's now or open
DECIDED_KEEP = 20                       # answers kept per topic
NONE = ("none", "-")                    # [[t:none]]: what follows is about no topic
OPENER = "[[t:"
MARK = re.compile(r"\[\[t:([A-Za-z0-9_-]{1,20})\]\]")
PART = re.compile(r"\[\[t:[A-Za-z0-9_-]{0,20}\]?")
CHECK_N, CHECK_RIGHT, CHECK_UNFILED = 50, 0.9, 0.1        # a check worth the name: 45 of 50 right, and at most 1 in 10 unfiled (owner, q36)
BLOCK = re.compile(r"```baton-(\w+)\s*\n(.*?)```", re.S)

SCHEMA = """
CREATE TABLE IF NOT EXISTS topics (id TEXT PRIMARY KEY, cop TEXT NOT NULL DEFAULT '', title TEXT NOT NULL DEFAULT '', name TEXT NOT NULL DEFAULT '',
  parent TEXT NOT NULL DEFAULT '', parent_by TEXT NOT NULL DEFAULT '', pin INTEGER NOT NULL DEFAULT 0, seen REAL NOT NULL DEFAULT 0,
  now TEXT NOT NULL DEFAULT '', now_t REAL NOT NULL DEFAULT 0, open TEXT NOT NULL DEFAULT '', open_t REAL NOT NULL DEFAULT 0, t REAL NOT NULL);
CREATE TABLE IF NOT EXISTS apart (a TEXT NOT NULL, b TEXT NOT NULL, t REAL NOT NULL, PRIMARY KEY (a, b));
CREATE TABLE IF NOT EXISTS decided (id INTEGER PRIMARY KEY, topic TEXT NOT NULL, t REAL NOT NULL, q TEXT NOT NULL, title TEXT NOT NULL, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS msgs (id INTEGER PRIMARY KEY, topic TEXT NOT NULL, was TEXT, t REAL NOT NULL, cop TEXT NOT NULL, turn TEXT NOT NULL,
  kind TEXT NOT NULL, how TEXT NOT NULL, text TEXT NOT NULL, q TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS wakes (id INTEGER PRIMARY KEY, turn TEXT NOT NULL, t REAL NOT NULL);
CREATE TABLE IF NOT EXISTS prefs (k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS msgs_topic ON msgs(topic, id);
CREATE INDEX IF NOT EXISTS msgs_t ON msgs(t);
CREATE INDEX IF NOT EXISTS msgs_q ON msgs(q) WHERE q <> '';
CREATE INDEX IF NOT EXISTS decided_topic ON decided(topic, id);
"""
# what the flow (bin/topicflow.py) keeps of a topic. A store made before 2026-12-27 gets the columns when it is opened
FLOW = {"wait": "TEXT NOT NULL DEFAULT ''", "wait_t": "REAL NOT NULL DEFAULT 0",             # what it waits for: you, topic:, time:, text:
        "news": "TEXT NOT NULL DEFAULT ''", "news_t": "REAL NOT NULL DEFAULT 0",             # the last thing worth telling the owner
        "moved": "TEXT NOT NULL DEFAULT ''", "moved_t": "REAL NOT NULL DEFAULT 0",           # a time they were given that changed
        "focus": "INTEGER NOT NULL DEFAULT 0", "focus_by": "TEXT NOT NULL DEFAULT ''",       # 1 core focus; -1 the owner said it isn't
        "focus_t": "REAL NOT NULL DEFAULT 0", "focus_why": "TEXT NOT NULL DEFAULT ''",
        "park": "REAL NOT NULL DEFAULT 0", "keep": "REAL NOT NULL DEFAULT 0", "own": "INTEGER NOT NULL DEFAULT 0"}      # not now; still wanted; personal
# msgs.kind: you | session (a message a session sent) | reply | update | decision (a question; q its id)
# msgs.how: marker | thread | link | none; msgs.was: where it was filed before the owner moved it


class Strip:
    """takes markers out of text that arrives in pieces. A piece that may be the start of one waits for the rest. A marker
    alone on its line takes the line with it"""
    def __init__(self):
        self.buf, self.last, self.eat, self.line = "", "\n", False, False

    def feed(self, text, end=False):
        self.buf += text
        out = []

        def give(s):
            if s:
                out.append(s)
                self.last = s[-1]
        while self.buf:
            if self.eat:
                self.buf = self.buf.lstrip(" \t")
                if not self.buf:
                    break
                if self.line and self.buf[0] == "\n":
                    self.buf = self.buf[1:]
                self.eat = False
                continue
            i = self.buf.find(OPENER)
            if i < 0:
                n = next((n for n in range(len(OPENER) - 1, 0, -1) if self.buf.endswith(OPENER[:n])), 0)
                give(self.buf[:len(self.buf) - n])
                self.buf = self.buf[len(self.buf) - n:]
                break
            give(self.buf[:i])
            self.buf = self.buf[i:]
            m = MARK.match(self.buf)
            if m:
                self.buf, self.eat, self.line = self.buf[m.end():], True, self.last == "\n"
            elif PART.fullmatch(self.buf):
                break
            else:
                give(self.buf[:len(OPENER)])
                self.buf = self.buf[len(OPENER):]
        if end:
            give(self.buf)
            self.buf = ""
        return "".join(out)


def strip(text):
    return Strip().feed(text or "", True)


def streamer(emit):
    """a turn's emit without markers. {"t": "flush"} (never passed on) ends a stretch of text"""
    st = Strip()

    def em(ev):
        t = ev.get("t")
        if t == "delta":
            s = st.feed(ev.get("text", ""))
            if s:
                emit({**ev, "text": s})
            return
        if t not in ("block", "sketch"):              # those come right behind their own text; a tool call or the end closes it
            s = st.feed("", True)
            if s:
                emit({"t": "delta", "text": s})
        if t != "flush":
            emit(ev)
    return em


def pieces(raw, resolve):
    """a reply as [{topic, how, text, blocks, bad}]: what each marker covers, in order. resolve(id) -> the topic's id or ''.
    how: marker, or '' for text no marker covers (or one naming no topic: bad). blocks: the action blocks in it, parsed"""
    raw = raw or ""
    spans = [(m.start(), m.end()) for m in BLOCK.finditer(raw)]
    cuts = [m for m in MARK.finditer(raw) if not any(a <= m.start() < b for a, b in spans)]
    out = []

    def add(a, b, topic, how, bad=""):
        text, blocks = raw[a:b], []
        for m in BLOCK.finditer(text):
            if m.group(1) == "action":
                try:
                    j = json.loads(m.group(2))
                except ValueError:
                    continue
                if isinstance(j, dict):
                    blocks.append(j)
        text = re.sub(r"\n{3,}", "\n\n", strip(BLOCK.sub("", text))).strip()
        if not text and not blocks:
            return
        if out and out[-1]["topic"] == topic and out[-1]["how"] == how and out[-1]["bad"] == bad:
            out[-1]["text"] = (out[-1]["text"] + "\n\n" + text).strip()
            out[-1]["blocks"] += blocks
        else:
            out.append({"topic": topic, "how": how, "text": text, "blocks": blocks, "bad": bad})
    at, cur = 0, ("", "", "")
    for m in cuts:
        add(at, m.start(), *cur)
        ref = m.group(1)
        top = "" if ref in NONE else resolve(ref) or ""
        cur = (top, "marker" if top or ref in NONE else "", "" if top or ref in NONE else ref)
        at = m.end()
    add(at, len(raw), *cur)
    return out


def say(s, n=SAY_MAX):
    s = mask(re.sub(r"\s+", " ", strip(str(s or ""))).strip())
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


class Store:
    def __init__(self, path):
        self.path, self.con, self.lock, self.pruned = path, None, threading.RLock(), 0
        self._prefs = None
        self.ver = int(time.time() * 1000)           # moves with every change: the page's sign to look again

    def db(self):
        if self.con is None:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            c = sqlite3.connect(self.path, timeout=10, isolation_level=None, check_same_thread=False)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA synchronous=NORMAL")
            c.executescript(SCHEMA)
            have = {r["name"] for r in c.execute("PRAGMA table_info(topics)")}
            for k, d in FLOW.items():
                if k not in have:
                    try:
                        c.execute(f"ALTER TABLE topics ADD COLUMN {k} {d}")
                    except sqlite3.OperationalError as ex:        # another process was first
                        if "duplicate" not in str(ex):
                            raise
            os.chmod(self.path, 0o600)
            self.con = c
        return self.con

    def rows(self, sql, *a):
        with self.lock:
            return [dict(r) for r in self.db().execute(sql, a)]

    def tx(self, fn):
        """fn(connection), whole or not at all"""
        with self.lock:
            c = self.db()
            c.execute("BEGIN IMMEDIATE")
            try:
                r = fn(c)
                c.execute("COMMIT")
                self.ver = max(self.ver + 1, int(time.time() * 1000))
                return r
            except BaseException:
                c.execute("ROLLBACK")
                raise

    # ── topics ──
    def all(self):
        return {r["id"]: r for r in self.rows("SELECT * FROM topics")}

    def root(self, tid, tops=None):
        """the topic tid shows in: itself, or the one it is grouped into"""
        tops = self.all() if tops is None else tops
        seen = set()
        while tid not in seen and (tops.get(tid) or {}).get("parent"):
            seen.add(tid)
            tid = tops[tid]["parent"]
        return tid

    def touch(self, c, tid, title="", cop="", now=None):
        """the topic's record, made when something is first kept for it; its title outlives its tracker"""
        c.execute("INSERT INTO topics (id, cop, title, t) VALUES (?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET title = "
                  "CASE WHEN excluded.title <> '' THEN excluded.title ELSE title END", (tid, cop, mask(title)[:100], now or time.time()))

    def brief(self, tid, now_=None, open_=None, title="", cop="", t=None):
        """the copilot's words: None leaves a line as it is, '' clears it"""
        t = t or time.time()

        def m(c):
            self.touch(c, tid, title, cop, t)
            for col, v in (("now", now_), ("open", open_)):
                if v is not None:
                    c.execute(f"UPDATE topics SET {col} = ?, {col}_t = ? WHERE id = ?", (say(v), t, tid))
        self.tx(m)

    def pin(self, tid, on, title="", cop=""):
        """a pinned topic stays on top, is never thrown away, and the copilot can't group it"""
        def m(c):
            self.touch(c, tid, title, cop)
            c.execute("UPDATE topics SET pin = ? WHERE id = ?", (int(bool(on)), tid))
        self.tx(m)

    def group(self, tid, into, by, info=lambda i: ("", "")):
        """tid shows in `into` from now on; its messages stay its own. by: you, or copilot, which may not touch what the
        owner pinned, merged or took apart, nor mix two copilots' topics"""
        tops = self.all()
        into = self.root(into, tops)
        a, b = tops.get(tid) or {}, tops.get(into) or {}
        if into == tid or self.root(tid, tops) == into and a.get("parent_by") == "you":
            raise ValueError("it is that topic already")
        if by != "you":
            if a.get("pin") or b.get("pin"):
                raise ValueError("the user pinned it: leave it as it is")
            if any(tops[i].get("parent_by") == "you" for i in {tid, *self.under(tid, tops), *self.under(into, tops)} if i in tops):
                raise ValueError("the user merged it: leave it as it is")
            if info(tid)[1] != info(into)[1]:
                raise ValueError("those two belong to different copilots")
            if self.rows("SELECT 1 FROM apart WHERE (a = ? AND b = ?) OR (a = ? AND b = ?)", tid, into, into, tid):
                raise ValueError("the user took these two apart: don't group them again")

        def m(c):
            for i in (tid, into):
                title, cop = info(i)
                self.touch(c, i, title, cop)
            c.execute("UPDATE topics SET parent = ?, parent_by = ? WHERE id = ?", (into, by, tid))
            if by == "you":
                c.execute("DELETE FROM apart WHERE (a = ? AND b = ?) OR (a = ? AND b = ?)", (tid, into, into, tid))
        self.tx(m)

    def ungroup(self, tid, by="you"):
        """a topic of its own again. The owner doing it settles it: the copilot may not group the two again"""
        r = self.all().get(tid) or {}
        if not r.get("parent"):
            raise ValueError("it isn't in another topic")
        if by != "you" and r["parent_by"] == "you":
            raise ValueError("the user merged it: leave it as it is")

        def m(c):
            c.execute("UPDATE topics SET parent = '', parent_by = '' WHERE id = ?", (tid,))
            if by == "you":
                c.execute("INSERT OR REPLACE INTO apart (a, b, t) VALUES (?, ?, ?)", (tid, r["parent"], time.time()))
        self.tx(m)

    def keep(self, tid):
        """the owner agrees with a grouping: it is theirs now"""
        self.tx(lambda c: c.execute("UPDATE topics SET parent_by = 'you' WHERE id = ? AND parent <> ''", (tid,)))

    # ── the flow ──
    def put(self, tid, title="", cop="", **cols):
        """set some of the flow's columns of a topic"""
        if not cols or set(cols) - set(FLOW):
            raise ValueError("nothing the flow keeps")

        def m(c):
            self.touch(c, tid, title, cop)
            c.execute(f"UPDATE topics SET {', '.join(k + ' = ?' for k in cols)} WHERE id = ?", (*cols.values(), tid))
        self.tx(m)

    def words(self, tops=None):
        """[(time, the topic it shows in or '')]: everything the owner said to a copilot, and their answers, oldest first"""
        tops = self.all() if tops is None else tops
        rows = self.rows("SELECT t, topic FROM msgs WHERE kind = 'you' UNION ALL SELECT t, topic FROM decided ORDER BY t")
        return [(r["t"], self.root(r["topic"], tops) if r["topic"] else "") for r in rows]

    def saw(self, ids, t=None):
        """the owner looked at the flow with these on it"""
        self.tx(lambda c: c.executemany("UPDATE topics SET seen = ? WHERE id = ?", [(t or time.time(), i) for i in ids]))

    # ── filing ──
    def file(self, turn, entries, t=None, wake=0):
        """entries: [{topic, title, tcop, cop, kind, how, text, q}]. A turn is filed once. wake: the automatic update's number"""
        t = t or time.time()

        def m(c):
            if c.execute("SELECT 1 FROM msgs WHERE turn = ? LIMIT 1", (turn,)).fetchone():
                return 0
            if wake:
                c.execute("INSERT OR REPLACE INTO wakes (id, turn, t) VALUES (?, ?, ?)", (wake, turn, t))
            for e in entries:
                if e.get("topic"):
                    self.touch(c, e["topic"], e.get("title") or "", e.get("tcop") or "", t)
                c.execute("INSERT INTO msgs (topic, t, cop, turn, kind, how, text, q) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                          (e.get("topic") or "", t, e.get("cop") or "", turn, e["kind"], e["how"], mask(str(e.get("text") or ""))[:TEXT_MAX], e.get("q") or ""))
            return len(entries)
        n = self.tx(m)
        if t - self.pruned > 86400:
            self.prune(t)
        return n

    def answer(self, q, text, t=None):
        """the owner's answer to a question goes where the question is, and into that topic's brief; once. Returns the topic"""
        t, text = t or time.time(), say(text, 300)

        def m(c):
            r = c.execute("SELECT topic, text, t FROM msgs WHERE q = ? AND kind = 'decision' ORDER BY id DESC LIMIT 1", (q,)).fetchone()
            if not r or not r["topic"] or not text:
                return ""
            if not c.execute("SELECT 1 FROM decided WHERE topic = ? AND q = ? AND text = ? AND t >= ?", (r["topic"], q, text, r["t"])).fetchone():
                c.execute("INSERT INTO decided (topic, t, q, title, text) VALUES (?, ?, ?, ?, ?)", (r["topic"], t, q, r["text"][:120], text))
                c.execute("DELETE FROM decided WHERE topic = ? AND id NOT IN (SELECT id FROM decided WHERE topic = ? ORDER BY id DESC LIMIT ?)",
                          (r["topic"], r["topic"], DECIDED_KEEP))
            return r["topic"]
        return self.tx(m)

    # ── reading ──
    def under(self, tid, tops=None):
        """the topics that show in tid, itself included"""
        tops = self.all() if tops is None else tops
        return [i for i in {*tops, tid} if self.root(i, tops) == tid]

    def last(self):
        """topic -> its newest message ('' : the newest not filed)"""
        return {r["topic"]: r for r in self.rows("SELECT id, topic, t, kind, text FROM msgs WHERE id IN (SELECT MAX(id) FROM msgs GROUP BY topic)")}

    def new(self):
        """topic -> how many messages came since the owner last looked, their own not counted"""
        return {r["topic"]: r["n"] for r in self.rows("SELECT m.topic, COUNT(*) n FROM msgs m JOIN topics t ON t.id = m.topic "
                                                      "WHERE m.t > t.seen AND m.kind <> 'you' GROUP BY m.topic")}

    def asked(self, qs):
        """question id -> the topic it is in, for these ids"""
        qs = list(qs)
        return {r["q"]: r["topic"] for r in self.rows(f"SELECT q, topic FROM msgs WHERE kind = 'decision' AND q IN ({','.join('?' * len(qs))}) ORDER BY id", *qs)} if qs else {}

    def thread(self, ids, before=0, n=60):
        """(the newest n messages of these topics, oldest first, before message `before`; whether there are older ones). A
        question carries its answer, if it has one"""
        at = ",".join("?" * len(ids))
        rows = self.rows(f"SELECT id, topic, t, cop, kind, how, text, q FROM msgs WHERE topic IN ({at}) AND (? = 0 OR id < ?) ORDER BY id DESC LIMIT ?", *ids, before, before, n + 1)
        ans = self.rows(f"SELECT q, t, text FROM decided WHERE topic IN ({at}) ORDER BY id", *ids)
        for r in rows:
            if r["kind"] == "decision":
                r["ans"] = next((a["text"] for a in ans if a["q"] == r["q"] and a["t"] >= r["t"]), "")
        return rows[:n][::-1], len(rows) > n

    def see(self, tid, t=None):
        """the owner looked at a topic"""
        ids = self.under(tid)
        self.tx(lambda c: c.executemany("UPDATE topics SET seen = ? WHERE id = ?", [(t or time.time(), i) for i in ids]))

    def move(self, mid, to, title="", cop=""):
        """the owner put a message somewhere else ('' : in no topic); `was` keeps where it was filed first"""
        def m(c):
            r = c.execute("SELECT topic, q FROM msgs WHERE id = ?", (mid,)).fetchone()
            if not r:
                raise ValueError("that message is gone")
            if r["topic"] == to:
                return
            if to:
                self.touch(c, to, title, cop)
            c.execute("UPDATE msgs SET was = COALESCE(was, topic), topic = ? WHERE id = ?", (to, mid))
            if r["q"]:
                c.execute("UPDATE decided SET topic = ? WHERE q = ? AND topic = ?", (to, r["q"], r["topic"]))
        self.tx(m)

    def decided(self, tid, n=5):
        """the newest answers in a topic and those grouped into it, oldest first"""
        ids = self.under(tid)
        rows = self.rows(f"SELECT * FROM decided WHERE topic IN ({','.join('?' * len(ids))}) ORDER BY t DESC, id DESC LIMIT ?", *ids, n) if ids else []
        return rows[::-1]

    def prune(self, now=None):
        now = now or time.time()
        self.pruned = now

        def m(c):
            c.execute("DELETE FROM msgs WHERE t < ?", (now - KEEP_S,))
            c.execute("DELETE FROM wakes WHERE t < ?", (now - KEEP_S,))
            c.execute("DELETE FROM topics WHERE t < ? AND pin = 0 AND now_t < ? AND open_t < ? AND focus < 1 AND own = 0 AND id NOT IN (SELECT topic FROM msgs) "
                      "AND id NOT IN (SELECT parent FROM topics)", (now - KEEP_S,) * 3)
            c.execute("DELETE FROM decided WHERE topic NOT IN (SELECT id FROM topics)")
        self.tx(m)

    # ── updates in the chat as one line ──
    def pref(self, k, d=None):
        if self._prefs is None:
            self._prefs = {r["k"]: json.loads(r["v"]) for r in self.rows("SELECT k, v FROM prefs")}
        return self._prefs.get(k, d)

    def set_pref(self, k, v):
        self.tx(lambda c: c.execute("INSERT OR REPLACE INTO prefs (k, v) VALUES (?, ?)", (k, json.dumps(v))))
        self._prefs = None

    def unready(self, now=None):
        """why updates may not be one line each yet ('' : they may). Shortening hides what was filed wrong, so it waits for a check"""
        self._prefs = None                             # the check is written by the command line
        c = self.pref("check")
        if not c:
            return f"no check by hand yet: {CHECK_N} paragraphs, {round(CHECK_N * CHECK_RIGHT)} right"
        if c["total"] < CHECK_N:
            return f"only {c['total']} paragraphs were checked, {CHECK_N} needed"
        if c["right"] < c["total"] * CHECK_RIGHT:
            return f"{c['right']} of {c['total']} were filed right, 9 in 10 needed"
        s = self.stats(24, now)
        if not s["n"]:
            return "nothing was filed in the last day"
        return f"{round(s['unfiled'] * 100)}% of the last day isn't filed, 10% at most" if s["unfiled"] > CHECK_UNFILED else ""

    def updates(self, n=200):
        """update number -> [(topic, its text there)], for updates filed whole: one with a part in no topic is left out"""
        out = {}
        for r in self.rows("SELECT w.id, m.topic, m.text FROM (SELECT * FROM wakes ORDER BY id DESC LIMIT ?) w JOIN msgs m ON m.turn = w.turn "
                           "WHERE m.kind = 'update' AND m.text <> '' ORDER BY m.id", n):
            out.setdefault(r["id"], []).append((r["topic"], r["text"]))
        return {w: ps for w, ps in out.items() if all(t for t, _ in ps)}

    # ── how well it files ──
    def stats(self, hours=24, now=None):
        """replies and updates of the last hours by how they were filed"""
        rows = self.rows("SELECT how, COUNT(*) n FROM msgs WHERE kind IN ('reply', 'update') AND text <> '' AND t >= ? GROUP BY how", (now or time.time()) - hours * 3600)
        by = {r["how"]: r["n"] for r in rows}
        n = sum(by.values())
        return {"n": n, "by": by, "unfiled": round(self.unfiled(hours, now) / n, 3) if n else 0}

    def unfiled(self, hours=24, now=None):
        return self.rows("SELECT COUNT(*) n FROM msgs WHERE kind IN ('reply', 'update') AND text <> '' AND COALESCE(was, topic) = '' AND t >= ?", (now or time.time()) - hours * 3600)[0]["n"]


def entries(raw, resolve, info, cop="", wake=False, msg="", by="you", thread="", links=(), qid=lambda q: q):
    """what one finished turn puts in the store. info(id) -> (title, copilot) of a topic; thread: the topic the owner wrote
    in; links: the topics a wake's events belong to; msg: the owner's words ('' for a wake), by: you, or session"""
    links = set(links)
    ps = pieces(raw, resolve)
    out = []
    for p in ps:
        topic, how = p["topic"], p["how"]
        if not how and thread:
            topic, how = thread, "thread"
        elif not how and wake and len(links) == 1:
            topic, how = next(iter(links)), "link"
        how = how or "none"
        title, tcop = info(topic) if topic else ("", "")
        e = {"topic": topic, "title": title, "tcop": tcop, "cop": cop, "how": how}
        if p["text"]:
            out.append({**e, "kind": "update" if wake else "reply", "text": p["text"]})
        for b in p["blocks"]:
            if b.get("do") == "ask" and b.get("title") and not re.fullmatch(r"a\d{1,6}", str(b.get("id") or "")):
                out.append({**e, "kind": "decision", "text": say(b["title"], 200), "q": qid(b.get("id"))})
    if msg:
        tops = [thread] if thread else list(dict.fromkeys(e["topic"] for e in out if e["topic"])) or [""]
        how = "thread" if thread else "marker" if tops != [""] else "none"
        out[:0] = [{"topic": x, "title": info(x)[0] if x else "", "tcop": info(x)[1] if x else "", "cop": cop, "how": how, "kind": by, "text": msg} for x in tops]
    return out


def note(tid, rec, title, dec, msgs):
    """TOPIC THREAD: what a copilot is told when the owner writes inside a topic"""
    out = [f'TOPIC THREAD: the user wrote the message below inside the topic {tid} "{rec.get("name") or title}", so it is about that topic unless it says '
           "otherwise. What you write without a marker is filed there."]
    out += [f"  {k}: {rec[k]}" for k in ("now", "open") if rec.get(k)]
    out += [f"  the user decided: {say(d['title'], 120)} → {say(d['text'], 200)}" for d in dec]
    if msgs:
        out.append("  the thread's last messages:")
        out += [f"  - {'user' if m['kind'] == 'you' else 'session' if m['kind'] == 'session' else 'copilot'}: {say(m['text'], 300)}" for m in msgs]
    return "\n".join(out)


def section(tops, briefs, kids=lambda i: ()):
    """TOPICS, in a copilot's snapshot. tops: [(id, title)]; briefs: id -> (record or {}, its decided rows); kids: id -> what
    is grouped into it"""
    if not tops:
        return ""
    hm = lambda t: time.strftime("%d %b %H:%M", time.localtime(t))
    lines = []
    for tid, title in tops:
        r, dec = briefs(tid)
        bits = [f"now ({hm(r['now_t'])}): {r['now']}"] if r.get("now") else ["no brief yet: write its \"now\""]
        if r.get("open"):
            bits.append(f"open: {r['open']}")
        if r.get("flow"):
            bits.append(r["flow"])
        if dec:
            bits.append("the user decided: " + "; ".join(f"{say(d['title'], 80)} → {say(d['text'], 120)} ({hm(d['t'])})" for d in dec[-3:]))
        lines.append(f"- {tid} \"{r.get('name') or title}\"" + (f" (with {', '.join(kids(tid))})" if kids(tid) else "") + " · " + " · ".join(bits))
    return "\n".join(["TOPICS (your trackers' briefs; they outlive this conversation. Start every paragraph with its topic's marker, [[t:ID]]):", *lines])


if __name__ == "__main__":
    cmd, path = (sys.argv + ["", ""])[1:3]
    if cmd not in ("stats", "sample", "check") or cmd == "check" and not all(x.isdigit() for x in (sys.argv + ["", ""])[3:5]) or not os.path.isfile(path):
        sys.exit(__doc__.rsplit("\n\n", 1)[-1])
    S = Store(path)
    if cmd == "check":
        S.set_pref("check", {"right": int(sys.argv[3]), "total": int(sys.argv[4]), "t": time.time()})
        print(S.unready() or "good enough: updates in the chat may be one line each (the switch is at the end of the Topics list)")
    elif cmd == "stats":
        print(json.dumps(S.stats(float((sys.argv + ["24"])[3]) if len(sys.argv) > 3 else 24)))
    else:
        n, hours = int(sys.argv[3]) if len(sys.argv) > 3 else 50, float(sys.argv[4]) if len(sys.argv) > 4 else 24
        T = S.all()
        for r in S.rows("SELECT * FROM msgs WHERE kind IN ('reply', 'update') AND text <> '' AND topic <> '' AND t >= ? ORDER BY RANDOM() LIMIT ?", time.time() - hours * 3600, n):
            t = T.get(r["topic"]) or {}
            print(f"#{r['id']} {r['how']} → {r['topic']} “{t.get('name') or t.get('title', '')}”\n    {say(r['text'], 400)}\n")
