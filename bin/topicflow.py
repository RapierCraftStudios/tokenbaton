"""The flow: where every topic is right now, hung off what it waits for (loaded by tokenbaton-board-web; owner, 2026-12-27).

Nothing here is stored or asked for: build() works it out from the topics' records (topics.py), their trackers and the
ledger, each time it is looked at, so a state can't go stale. All of it follows from times:

    born     work started on it (a session, task, PR, run or watch is linked, or it has stages), it has a date, the owner
             spoke about it in two sittings, something waits for it, or it needs them. Until then it is only something said
    folds    under what it waits for: the owner, another topic, a date, a PR, run or host, or a reason in words. Never dims there
    quiet    48 h without news or a word from the owner
    gone     finished and seen (or finished a day ago), 7 quiet days, or parked
    back     its wait ended, it broke, it asks something, or the owner spoke about it

What needs the owner, core focus and pinned topics never leave by the clock. Personal topics are not in it at all."""
import datetime, re, time

HOUR, DAY = 3600, 86400
QUIET, LEAVE, SHOW_DONE = 48 * HOUR, 7 * DAY, DAY
SITTING = HOUR                          # a word this long after the one before it is another sitting
AWAY = 3 * HOUR                         # back after this long: the flow opens by itself
FOCUS_MAX, FOCUS_N, FOCUS_DAYS, FOCUS_OF = 5, 4, 2, 3      # 4 words on 2 of the last 3 days the owner was here
CLOSED = ("done", "failed")
DATES = ("%Y-%m-%d", "%d %b %Y", "%d %b", "%d %B %Y", "%d %B")


def day(t):
    return time.strftime("%Y-%m-%d", time.localtime(t))


def date(s, now):
    """'2026-12-30', '30 Dec' (the next one) -> its first moment, or None"""
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    for f in DATES:
        try:
            d = datetime.datetime.strptime(s if "%Y" in f else f"{s} {time.localtime(now).tm_year}", f if "%Y" in f else f + " %Y")
        except ValueError:
            continue
        if "%Y" not in f and d.timestamp() < now - DAY:
            d = d.replace(year=d.year + 1)
        return d.timestamp()
    return None


def parse_wait(raw, resolve, when, now=None):
    """what a topic waits for, as the copilot writes it -> as it is kept: '' (nothing), 'you', 'topic:ID', 'time:EPOCH' or
    'text:WORDS'. resolve(id) -> a topic or ''; when(text, now) -> a time or None (the ledger's own reading)"""
    now = now or time.time()
    s = re.sub(r"\s+", " ", str(raw or "")).strip()
    if s.lower() in ("", "none", "nothing", "-"):
        return ""
    if s.lower() in ("you", "me", "user", "the user", "owner", "the owner"):
        return "you"
    m = re.fullmatch(r"(topic|time|date|at)\s*:\s*(.+)", s, re.I)
    kind, v = (m.group(1).lower(), m.group(2).strip()) if m else ("", s)
    if kind in ("", "topic") and re.fullmatch(r"[A-Za-z0-9_-]{1,20}", v) and (t := resolve(v)):
        return "topic:" + t
    if kind == "topic" or re.fullmatch(r"(pa\d+-)?k\d+", v):
        raise ValueError(f"it can't wait for {v}: no such topic")
    t = date(v, now) or when(v, now)
    if t:
        return f"time:{int(t)}"
    if kind:
        raise ValueError(f"can't read the date {v!r} (2026-12-30, 09:15, +2h)")
    return "text:" + s[:80]


def clock(t, now):
    d = time.localtime(t)
    hm = time.strftime("%H:%M", d)
    if day(t) == day(now) and hm != "00:00":
        return hm
    return f"{d.tm_mday} {time.strftime('%b', d)}" + ("" if hm == "00:00" else " " + hm)


def _until(u):
    """a ledger line's condition as a wait; '' when it says nothing to hang a topic on"""
    k = (u or {}).get("kind")
    if k == "time":
        return f"time:{int(u['at'])}"
    if k in ("pr", "run"):
        return f"{k}:{u['key']}"
    if k == "host":
        return "host:" + u["host"]
    if k == "line":
        return "line:" + u["line"]
    if k == "text":
        return "text:" + re.sub(r"^until\s+", "", u.get("text") or "", flags=re.I)[:80]
    return ""                                     # idle: a session is at work on it


def _broke(k):
    """(when, why) a tracker went from fine to blocked or failed, if that is how it is now"""
    if k["status"] not in ("blocked", "failed"):
        return 0, ""
    at, text = 0, ""
    for h in reversed(k.get("hist") or []):
        if h.get("status") != k["status"]:
            break
        at, text = h["t"], h.get("text", "")
    return at, text


def _told(ks):
    """the last thing somebody wrote about it: baton's own notes ("its session is gone") say nothing of where it stands"""
    hs = [h for k in ks for h in k.get("hist") or [] if h.get("by") != "baton" and h.get("text") not in ("", None, "tracking started")]
    return max(hs, key=lambda h: h["t"])["text"] if hs else ""


def _sittings(ts):
    ts = sorted(ts)
    return sum(1 for i, t in enumerate(ts) if not i or t - ts[i - 1] >= SITTING)


def build(rows, lines, now=None, floor=0, absent=(0, 0)):
    """rows: one dict a topic (the one that shows, not those inside it):
         id, title, cop, rec (its record in the store), trk (its trackers as the page gets them), qs [(asked at, title)],
         said (times of the owner's words about it, their answers among them)
    lines: the ledger's lines by id. floor: when the flow was switched on, so that old news isn't new.
    absent: the owner's last absence, (from, until).
    -> {"topics": [...], "gates": [...], "personal": n}. A gate is a point on the line: what one or more topics wait for."""
    now = now or time.time()
    by, holds = {r["id"]: r for r in rows}, {}
    for r in rows:
        for k in r["trk"]:
            if k.get("ask"):
                holds.setdefault(k["ask"], r["id"])
    live = lambda r: [k for k in r["trk"] if k["status"] not in CLOSED]
    ended = lambda r: 0 if live(r) or not r["trk"] else max(k.get("ended") or k.get("upd") or 0 for k in r["trk"])
    failed = lambda r: bool(r["trk"]) and not live(r) and any(k["status"] == "failed" for k in r["trk"])

    def wait_of(r):
        """(what it waits for, when that wait ended, what ended it)"""
        w = r["rec"].get("wait") or ""
        if not w:
            for k in live(r):
                x = lines.get(k.get("ask") or "") or {}
                if x.get("state") == "waiting" and (w := _until(x.get("until"))):
                    break
        kind, _, v = w.partition(":")
        if kind == "line":
            x = lines.get(v) or {}
            if v in holds:
                kind, v = "topic", holds[v]
            elif x.get("state") in ("done", "merged", "split", "noask"):
                return "", x.get("upd") or 0, "what it waited for is done"
            else:
                return "text:" + ((x.get("part") or x.get("words") or v)[:80]), 0, ""
        if kind == "topic":
            g = by.get(v)
            if not g or v == r["id"]:
                return "", 0, ""
            if not live(g) and not failed(g):        # a failed one doesn't free what waits for it
                return "", ended(g), f"{g['title']} is done"
            return "topic:" + v, 0, ""
        if kind == "time" and float(v) <= now:
            return "", float(v), f"it's {clock(float(v), now)}"
        return w, 0, ""

    waits = {i: wait_of(r) for i, r in by.items()}
    for i in by:                                     # two topics that wait for each other: neither does, or both would be lost
        seen, at = {i}, i
        while (w := waits[at][0]).startswith("topic:"):
            at = w[6:]
            if at in seen:
                if at == i:
                    waits[i] = ("", 0, "")
                break
            seen.add(at)
    wanted = {w[6:] for w, _, _ in waits.values() if w.startswith("topic:")}

    out, personal = [], 0
    for i, r in by.items():
        rec, (wait, over, why_over), on, said = r["rec"], waits[i], live(r), r["said"]
        if rec.get("own"):
            personal += 1
            continue
        asks = [t for t, _ in r["qs"]]
        stuck = next((k for k in on if str((k.get("blocked_by") or "")).startswith("session ")), None)
        need = bool(on or asks) and (bool(asks) or wait == "you" or any(k.get("astate") == "needs" for k in on) or stuck is not None)
        end, brk = ended(r), max((_broke(k) for k in on), default=(0, ""))
        over = over if over and over >= (rec.get("wait_t") or 0) else 0
        news = [(rec.get("news_t") or 0, rec.get("news") or ""), (rec.get("moved_t") or 0, rec.get("moved") or ""), brk,
                (over, f"Back: {why_over}." if why_over else "")]
        news += [(t, "Asks you: " + q) for t, q in r["qs"]]
        if end:
            note = next((k.get("note") for k in r["trk"] if k["status"] == "failed"), "")
            news.append((end, f"Failed. {note}".strip() if failed(r) else "Done."))
            if (rec.get("news_t") or 0) >= end - HOUR:         # the copilot said how it ended: better than one word
                news[0] = (max(end, news[0][0]) + 1, news[0][1])
        news = max((n for n in news if n[0] and n[1]), key=lambda n: n[0], default=(0, ""))
        word = max(said, default=0)
        acts = sorted(t for t in {news[0], word, rec.get("keep") or 0, rec.get("focus_t") or 0, *(k.get("since") or 0 for k in r["trk"])} if t)
        last = acts[-1] if acts else rec.get("t") or 0
        new = news[0] > max(rec.get("seen") or 0, floor)
        foc = rec.get("focus") == 1 and not end
        links = any(v for k in on for v in (k.get("links") or {}).values())
        eta = min((k["eta_t"] for k in on if k.get("eta_t")), default=0)
        born = links or any(k.get("stages") for k in on) or bool(eta) or bool(wait) or bool(over) or i in wanted or need or foc \
            or bool(rec.get("pin")) or bool(end) or _sittings(said) > 1 or bool(rec.get("news_t"))
        idle, park = now - last, rec.get("park") or 0
        held = wait not in ("", "you")
        left = end if (absent[0] or now) > end else max(end, absent[1])      # finished while they were away: a day from their return
        if park and max(word, over, brk[0], *asks, 0) <= park:
            st, why = "gone", "parked"
        elif not on and not asks:
            st = "done" if end and new and now - left < SHOW_DONE else "gone"
            why = ("failed" if failed(r) else "done") if end else "untracked"
        elif not born:
            st, why = "said", ""
        elif need or foc or held or rec.get("pin") or i in wanted or idle < QUIET:
            st, why = "live", ""
        else:
            st, why = ("quiet", "") if idle < LEAVE else ("gone", "quiet")
        out.append({"id": i, "title": r["title"], "cop": r["cop"], "st": st, "why": why, "need": need, "foc": foc, "pin": bool(rec.get("pin")),
                    "wait": "you" if need else wait, "after": wait if need and held else "",
                    "line": news[1] if new else rec.get("now") or news[1] or _told(r["trk"]),
                    "new": new and st != "said", "t": news[0], "last": last, "leaves": last + LEAVE if st == "quiet" else 0,
                    "old": need and st == "live" and idle >= LEAVE, "eta": eta, "since": end if st in ("done", "gone") and end else last,
                    "vague": not wait and not need and bool(on) and all(k["status"] == "waiting" for k in on),
                    "back": new and len(acts) > 1 and acts[-1] == news[0] and acts[-1] - acts[-2] > LEAVE and st == "live"})

    gates, shown = {}, {t["id"]: t for t in out}
    for t in out:
        if t["st"] != "live" or t["wait"] in ("", "you"):
            continue
        kind, _, v = t["wait"].partition(":")
        key = t["wait"] if kind != "time" else f"time:{int(float(v)) // 600 * 600}" if day(float(v)) == day(now) else "day:" + day(float(v))      # today to 10 minutes
        g = gates.get(key)
        if not g:
            g = gates[key] = {"k": key, "kind": kind, "title": v, "id": "", "t": 0, "note": "", "new": False, "failed": False, "n": 0, "guess": False}
            if kind == "topic":
                x, src = shown.get(v) or {}, by[v]
                up, _, uv = waits[v][0].partition(":")
                g.update(id=v if x else "", title=src["title"], t=x.get("eta") or 0, new=bool(x.get("new")), failed=failed(src), note=x.get("line", ""))
                if not g["t"] and up == "time":          # no time of its own: not before what it waits for
                    g.update(t=float(uv), guess=True)
            elif kind == "time":
                g.update(t=float(v), title=clock(float(v), now) if key[0] == "t" else clock(datetime.datetime.strptime(day(float(v)), "%Y-%m-%d").timestamp(), now))
            elif kind in ("pr", "run"):
                g["title"] = {"pr": "", "run": "Run "}[kind] + v.rpartition("/")[2]
            elif kind == "host":
                g["title"] = v + " is up"
        g["n"] += 1
        t["wait"] = key
        if kind == "time" and float(v) < g["t"]:
            g["t"] = float(v)
            if key[0] == "t":
                g["title"] = clock(g["t"], now)
    # in the order things happen. A topic without a time is work under way: before anything later than tomorrow. The rest last
    rank = lambda g: (g["t"] or (now + DAY if g["kind"] == "topic" else float("inf")), -g["n"], g["title"])
    return {"topics": out, "gates": sorted(gates.values(), key=rank), "personal": personal}


# ── core focus ──
def focus(recs, words, now=None):
    """who is in core focus now. recs: topic -> its record; words: [(time, topic or '')], everything the owner said lately.
    -> [(topic, by, why)] to put in, [topic] to take out. The owner's own mark comes first and is never pushed out by a guess;
    both end after 3 days they were here without touching the topic. Days away don't count"""
    now = now or time.time()
    here = sorted({day(t) for t, _ in words}, reverse=True)[:FOCUS_OF]
    if not here:
        return [], []
    touch = {i: max([t for t, x in words if x == i] + [r.get("focus_t") or 0]) for i, r in recs.items()}
    cur = {i for i, r in recs.items() if r.get("focus") == 1}
    out = [i for i in cur if day(touch[i]) < here[-1] and len(here) == FOCUS_OF or recs[i].get("own") or recs[i].get("closed")]
    keep = [i for i in cur if i not in out]
    can = []
    for i, r in recs.items():
        if i in cur or r.get("own") or r.get("closed"):
            continue
        ts = [t for t, x in words if x == i and day(t) in here and t > max(r.get("focus_t") or 0 if r.get("focus") == -1 else 0, r.get("park") or 0)]
        days = len({day(t) for t in ts})
        if len(ts) >= FOCUS_N and days >= FOCUS_DAYS:
            can.append((i, f"baton picked it: you wrote about it {len(ts)} times on {days} of your last {len(here)} days here."))
    add = []
    for i, why in sorted(can, key=lambda c: -touch[c[0]]):
        if len(keep) >= FOCUS_MAX:
            v = min((x for x in keep if recs[x].get("focus_by") != "you"), key=lambda x: touch[x], default=None)
            if v is None or touch[v] >= touch[i]:
                break
            keep.remove(v)
            if any(a[0] == v for a in add):
                add = [a for a in add if a[0] != v]
            else:
                out.append(v)
        keep.append(i)
        add.append((i, "baton", why))
    return add, out
