"""The production approval card (owner, 2026-12-27, a975): AlterLab's executor runs that wait for the owner, checked against
GitHub, with the links the owner needs to approve them there. Loaded by tokenbaton-board-web; drawn by page/prodact.js.

What makes it safe to show:
- Only GitHub makes a card. Board.tick() finds the runs itself; no request, copilot, session, setting or file can add, change or
  approve one. The state is in this process's memory only: not in the decision store, not in baton's shared gh cache
  (both are files every session can write), so a restart reads it all from GitHub again.
- The owner may dismiss a card that nothing can approve (idle(), owner 2026-12-28): it leaves the list, the run stays on GitHub.
  That is all that is kept on disk, and it holds only while the run can't be approved: a run that can be always shows, whatever
  that file says.
- Read-only: Board is given two functions that GET. It has no way to post, and the page only opens links.
- Every fact is checked against a second one. Whatever doesn't agree is said on the card, and then the card carries no link.
What it can't stop: a session runs as the same Unix user as baton and could change baton itself. The approval is the owner's
own press on GitHub, where the executor checks everything again.

Two ways, by run: an artifact approval.json that says "environment_review" needs only the review of the run. Any other run needs
the owner's comment on the action's issue first; the rules for it are scripts/execute-production-action.py's (reject()).

A card is there as long as GitHub holds the run for the owner's review (owner, 2026-12-28), however old the run: approved,
done and failed ones have none. One that failed is a line in the flow for a day (failed()): repository, action and why."""
import base64, datetime, hashlib, io, json, re, threading, time, urllib.parse, zipfile

REPO = "RapierCraftStudios/AlterLab"
FLOW, EXEC = ".github/workflows/production-action.yml", ".github/workflows/production-action-execute.yml"
NAME, ENV, BRANCH, OWNER = "Production Action Executor", "production-action-approval", "main", "RapierCraft"
APPROVERS = "PRODUCTION_ACTION_APPROVERS"
ART, SCHEMA = "production-action-approval", "alterlab.production_action_approval/v1"
REVIEW, COMMENT = "environment_review", "issue_comment_and_environment_review"
EVERY, WAITING, SEEN = 60, 120, 10            # s between looks: for new runs, at a waiting one, at one the owner has on screen
STEP = 5                                      # s between two checks whether a look is due
SLOW = 60                                     # s a fact that hardly moves is good for while the owner looks
STALE = 300                                   # s without an answer from GitHub after which the links go
OLD, RARE = 7 * 86400, 900                    # a run waiting this long that can't be approved here is checked again only this often
KEEP = 86400                                  # a finished run stays this long
TTL = 24 * 3600                               # the executor's longest approval
UUID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
MARK = re.compile(r"<!--\s*(?:ALTERLAB:)?PRODUCTION_ACTION_APPROVAL\s+action_id=(?P<action_id>[0-9a-f-]{36})\s+"
                  r"digest=(?P<digest>[0-9a-f]{64})\s+expires=(?P<expires>[0-9T:.+\-Z]+?)\s*-->", re.I)       # the executor's own
MARKISH = re.compile(r"PRODUCTION_ACTION_APPROVAL\s+action_id=([0-9a-f-]{36})", re.I)      # one it won't read: a placeholder left in
JOB = re.compile(r"^(?:.* / )?Approve production action \(([0-9a-f]{64})\)$")
JOB2 = re.compile(r"^(?:.* / )?Approve: .* · #(\d+) · ([0-9a-f]{64})$")
TITLE = re.compile(rf"^Production action ({UUID}) · #(\d+) · (LIVE|dry run)$")
RESOLVE, EXECUTE = " / Resolve Action Hazard Class", " / Execute Production Action"


# ── small readers ──
def when(s):
    """an ISO time with a zone → epoch seconds, else None (the executor's _parse_utc)"""
    try:
        d = datetime.datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
        return d.timestamp() if d.tzinfo else None
    except (AttributeError, ValueError):
        return None


def plain(s, n=400):
    """someone else's text for the card: one line, no control, invisible or direction-changing characters"""
    s = "".join(c for c in str(s if s is not None else "") if c.isprintable() or c in "\n\t")
    s = " ".join(s.split())
    return s if len(s) <= n else s[:n - 1] + "…"


def line(s):
    """text for the owner's own comment: nothing in it can be a second marker, a mention or a link"""
    return re.sub(r"[<>@`\[\]]|--+|https?://\S+", "", plain(s, 200)).strip() or "this production action"


def cause(s):
    """an error message of the executor in a few words: without its class, the action's id and the brackets"""
    s = re.sub(r"^[\w.]*(?:Error|Exception): ", "", plain(s, 300))
    return plain(re.sub(r"[\[\]'\"]", "", re.sub(r" for action [0-9a-f*-]{20,}", "", s)), 160).rstrip(".")


def natural(x):
    return x if type(x) is int and x > 0 else None


def read_log(text):
    """what the resolve job was started with, from its log: {action, issue, dry, mode, reason}, and why not.
    GitHub prints the inputs, and the steps print two of them again from their environment. 'reason' is free text and could hold
    lines that look like the others, so every value a name appears with counts: more than one is a refusal, never a choice"""
    seen, inside, inp = {}, False, {}
    for ln in text.splitlines():
        ln = re.sub(r"^\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z ", "", ln)
        if re.match(r"##\[group\] ?Inputs$", ln):
            inside = True
        elif ln.startswith("##[endgroup]"):
            inside = False
        m = re.match(r"  (action_id|source_issue|dry_run|retry_rollback|reason|ACTION_ID|INPUT_ACTION_ID|INPUT_SOURCE_ISSUE): ?(.*)$", ln)
        if m:
            seen.setdefault(m[1], set()).add(m[2].strip())
            if inside:
                inp.setdefault(m[1], m[2].strip())
    why = []

    def one(what, need, *names):
        vals = set().union(*(seen.get(n, set()) for n in names))
        if not need <= seen.keys() or len(vals) != 1:
            why.append(f"The run's log doesn't name one {what}" + (f": {', '.join(sorted(plain(v, 40) or 'none' for v in vals)[:3])}" if len(vals) > 1 else "") + ".")
            return ""
        return vals.pop()
    a = one("action", {"action_id", "INPUT_ACTION_ID"}, "action_id", "ACTION_ID", "INPUT_ACTION_ID").lower()
    i = one("issue", {"source_issue", "INPUT_SOURCE_ISSUE"}, "source_issue", "INPUT_SOURCE_ISSUE")
    d = one("dry-run setting", {"dry_run"}, "dry_run")
    r = one("mode", {"retry_rollback"}, "retry_rollback")
    hid = {k: v for k, v in (("action", a), ("issue", i)) if "***" in v}       # GitHub blanks a secret's digits wherever they occur
    a, i = "" if "action" in hid else a, "" if "issue" in hid else i
    if a and not re.fullmatch(UUID, a):
        why.append("The action id in the run's log isn't one."); a = ""
    if i and not re.fullmatch(r"[1-9]\d{0,9}", i):
        why.append("The issue in the run's log isn't a number."); i = ""
    if d and d not in ("true", "false"):
        why.append("The dry-run setting in the run's log isn't true or false."); d = ""
    return {"action": a, "issue": int(i) if i else None, "dry": {"true": True, "false": False}.get(d),
            "mode": "retry_rollback" if r == "true" else "apply", "reason": plain(inp.get("reason")), "hid": hid}, why


def read_zip(data):
    """approval.json out of the artifact's zip. Raises ValueError"""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        if [x.filename for x in z.infolist()] != ["approval.json"] or z.infolist()[0].file_size > 65536:
            raise ValueError("it should hold one small file, approval.json")
        j = json.loads(z.read("approval.json").decode())
    except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError, UnicodeDecodeError, json.JSONDecodeError) as ex:
        raise ValueError(f"it can't be read ({type(ex).__name__})") from ex
    if not isinstance(j, dict):
        raise ValueError("it isn't an object")
    return j


def read_approval(j, run):
    """(facts, why not) of approval.json for this run"""
    why, g = [], lambda k, t: j.get(k) if isinstance(j.get(k), t) else None
    env, said = g("environment", dict) or {}, [str(x).lower() for x in g("approver_logins", list) or []]
    f = {"action": (g("action_id", str) or "").lower(), "issue": natural(j.get("source_issue")), "digest": (g("plan_digest", str) or "").lower(),
         "dry": g("dry_run", bool), "mode": g("mode", str), "method": g("approval_method", str), "hazard": plain(j.get("hazard_class"), 40),
         "plan": plain(g("plan_summary", str)), "agent": plain(g("agent_summary", str)), "type": plain(g("action_type", str), 80),
         "prepared": when(j.get("prepared_at")), "expires": when(j.get("expires_at")), "env": env.get("id")}
    b = g("blast_radius", dict) or {}
    f["blast"] = {"scale": plain(b.get("row_or_byte_count")), "recoverable": b.get("recoverable") if isinstance(b.get("recoverable"), bool) else None,
                  "recovery": plain(b.get("recovery_source")), "scope": plain(b.get("affected_scope")), "wrong": plain(b.get("consequence_if_wrong"))}
    no = lambda bad, s: bad and why.append("approval.json " + s)
    no(j.get("schema") != SCHEMA, "has a form baton doesn't know.")
    no(j.get("repository") != REPO, "is for another repository.")
    no(j.get("run_id") != run["id"], f"is for run {plain(j.get('run_id'), 20)}, not this one.")
    no(j.get("run_attempt") != run.get("run_attempt"), "is for another attempt of this run.")
    no(not re.fullmatch(UUID, f["action"]), "names no action.")
    no(not re.fullmatch(r"[0-9a-f]{64}", f["digest"]), "has no digest.")
    no(not f["issue"], "names no issue.")
    no(f["dry"] is None, "doesn't say whether this is a dry run.")
    no(f["mode"] not in ("apply", "retry_rollback"), "has a mode baton doesn't know.")
    no(f["method"] not in (REVIEW, COMMENT), "has an approval method baton doesn't know.")
    no(f["hazard"] != "data_mutation", f"says the action is {f['hazard'] or 'unclassified'}; this card covers data_mutation only.")
    no(not f["plan"], "has no plan from the executor.")
    no(env.get("name") != ENV, "names another environment.")
    no(OWNER.lower() not in said, f"doesn't list {OWNER} as an approver.")
    no(not f["prepared"] or not f["expires"] or not 0 < f["expires"] - f["prepared"] <= TTL, "has no expiry within 24 hours.")
    return f, why


def reject(c, action, digest, issue, allow, used, now):
    """(evidence, None), (None, why not), or (None, None) when it is no approval of this action: the executor's
    _approval_comment_rejection, rule for rule and in its order"""
    m = MARK.search(c.get("body") if isinstance(c.get("body"), str) else "")
    if not m or m["action_id"].lower() != action:
        return None, None
    if m["digest"].lower() != digest:
        return None, "its digest isn't this plan's"
    u = c.get("user") if isinstance(c.get("user"), dict) else {}
    login = str(u.get("login") or "").strip()
    if not login or u.get("type") != "User" or login.lower().endswith("[bot]"):
        return None, "it wasn't posted by a person"
    if login.lower() not in allow:
        return None, f"{plain(login, 40)} isn't an approver"
    i = natural(c.get("id"))
    if not i:
        return None, "it has no id"
    if i in used:
        return None, "it was already used for an earlier run"
    p = urllib.parse.urlparse(c.get("html_url") if isinstance(c.get("html_url"), str) else "")
    if p.scheme != "https" or p.netloc.lower() != "github.com" or p.path.rstrip("/") != f"/{REPO}/issues/{issue}" or p.fragment != f"issuecomment-{i}":
        return None, f"it isn't on #{issue}"
    made, upd, exp = when(c.get("created_at")), when(c.get("updated_at")), when(m["expires"])
    if made is None or upd is None:
        return None, "it has no date"
    if made != upd:
        return None, "it was edited after it was posted"
    if made > now + 120:
        return None, "it is dated in the future"
    if exp is None:
        return None, "its expiry isn't a UTC time"
    if exp > made + TTL:
        return None, "its expiry is more than 24 hours after it was posted"
    if exp <= now:
        return None, "it has expired"
    return {"id": i, "by": login, "t": made, "expires": exp, "url": f"https://github.com/{REPO}/issues/{issue}#issuecomment-{i}"}, None


def idle(c):
    """nothing the owner does can approve this run any more: only such a card can be dismissed"""
    return c["state"] == "blocked" or (c["state"] == "expired" and "comment" not in c)


class Board:
    """get(path, raw=False): a GET of api.github.com (LookupError on 404, another exception when it can't be read); blob(path):
    the same, as bytes. Nothing here writes, and nothing but tick() changes a card. off: {run: attempt} the owner dismissed;
    keep(off) saves it"""

    def __init__(self, get, blob, log=lambda s: None, off=None, keep=lambda off: None):
        self._off, self._keep = dict(off or {}), keep
        self._get, self._blob, self._log = get, blob, log
        self._cards, self._runs, self._once, self._memo, self._slips, self._used = {}, {}, {}, {}, {}, set()
        self._lock, self.wake = threading.Lock(), threading.Event()
        self._last, self._next, self._fails, self._seen, self._err, self._first = 0, 0, 0, 0, "", True
        self.clock = time.time
        self.calls = 0

    # ── reading ──
    def _ask(self, path, ttl=0, now=0):
        t, v = self._memo.get(path, (0, None))
        if ttl and t and now - t < ttl:
            return v
        self.calls += 1
        v = self._get(path)
        if ttl:
            self._memo[path] = (now, v)
        return v

    def _all(self, path, key=None, pages=20):
        out = []
        for n in range(1, pages + 1):
            v = self._ask(f"{path}?per_page=100&page={n}")
            v = v.get(key) if key else v
            if not isinstance(v, list):
                raise RuntimeError("GitHub's answer isn't a list")
            out += v
            if len(v) < 100:
                break
        return out

    def _fixed(self, run, jobs):
        """what can't change during one attempt, read once: (approval.json, why it is refused, the log's facts, why they are)"""
        k = (run["id"], run.get("run_attempt"))
        if k in self._once:
            return self._once[k]
        art, why = None, []
        found = [a for a in self._all(f"repos/{REPO}/actions/runs/{run['id']}/artifacts", "artifacts", 5) if a.get("name") == ART]
        if len(found) > 1:
            why.append("The run has more than one approval.json.")
        elif found:
            a = found[0]
            try:
                if (a.get("workflow_run") or {}).get("id") != run["id"] or a.get("expired") or not 0 < (natural(a.get("size_in_bytes")) or 0) <= 65536:
                    raise ValueError("it isn't this run's, has expired, or is too big")
                self.calls += 1
                art, bad = read_approval(read_zip(self._blob(f"repos/{REPO}/actions/artifacts/{int(a['id'])}/zip")), run)
                why += bad
            except ValueError as ex:
                why.append(f"The run's approval.json was refused: {ex}.")
        rs = [j for j in jobs if str(j.get("name")).endswith(RESOLVE)]
        if len(rs) != 1 or rs[0].get("conclusion") != "success":
            log, bad = {}, ["The run has no finished job that worked out the plan."]
        else:
            self.calls += 1
            log, bad = read_log(self._get(f"repos/{REPO}/actions/jobs/{int(rs[0]['id'])}/logs", raw=True))
        self._once[k] = (art, why, log, bad)
        return self._once[k]

    # ── one run ──
    def _origin(self, run):
        """why this isn't a run of the real workflow on main ([] when it is)"""
        why, repo = [], lambda k: (run.get(k) or {}).get("full_name")
        path, _, ref = str(run.get("path")).partition("@")
        if repo("repository") != REPO or repo("head_repository") != REPO:
            why.append("The run is from another repository.")
        if path != FLOW or run.get("name") != NAME or run.get("event") != "workflow_dispatch":
            why.append("The run isn't a start of the production action workflow.")
        if run.get("head_branch") != BRANCH or ref not in ("", BRANCH, f"refs/heads/{BRANCH}"):
            why.append(f"The run is from the branch {plain(run.get('head_branch'), 60)}, not {BRANCH}.")
        return why

    def _card(self, run, now):
        """the card of a run that reached its approval, or None"""
        rid, base = run["id"], f"repos/{REPO}/actions/runs/{run['id']}"
        jobs = self._all(base + "/jobs", "jobs", 5)
        ap = [(j, JOB.match(str(j.get("name"))), JOB2.match(str(j.get("name")))) for j in jobs]
        ap = [(j, (a[1] if a else b[2]), int(b[1]) if b else None) for j, a, b in ap if a or b]
        over = run.get("status") == "completed"
        if not ap or (over and ap[0][0].get("conclusion") in ("skipped", None)):
            return None
        old = self._cards.get(rid) or {}
        c = {"id": rid, "attempt": run.get("run_attempt"), "t": now, "since": when(ap[0][0].get("started_at")) or when(run.get("created_at")) or now,
             "digest": ap[0][1], "run": f"https://github.com/{REPO}/actions/runs/{rid}", "state": "blocked", "why": []}
        for k in ("action", "issue", "title", "mode", "agent", "plan", "blast", "review_only", "dry"):
            if k in old and old.get("attempt") == c["attempt"]:
                c[k] = old[k]
        done, why = ap[0][0].get("conclusion"), self._origin(run)
        if done or over:                                    # past the review: what became of it (a look-alike's end is no news)
            if why:
                return None
            c.update(self._outcome(run, jobs, done, now), **({"said": old["said"]} if old.get("said") else {}))
            if c["state"] == "failed" and not c.get("quiet") and not c.get("action"):      # first seen when it was over
                try:
                    art, bad, log, _ = self._fixed(run, jobs)
                    A = art if art and not bad else {}
                    c.update(action=A.get("action") or log.get("action") or log.get("hid", {}).get("action", ""), issue=A.get("issue") or log.get("issue"), plan=A.get("plan") or "",
                             agent=A.get("agent") or log.get("reason") or "")
                except Exception as ex:                     # noqa: BLE001  its log is gone: the line says which run
                    self._log(f"production approval, run {rid}: {plain(ex, 160)}")
            return c
        c["why"] = why
        if run.get("status") != "waiting" or len(ap) != 1 or ap[0][0].get("status") != "waiting":
            why.append("The run isn't waiting for exactly one approval.")
        if run.get("run_attempt") != 1:
            why.append(f"This is attempt {plain(run.get('run_attempt'), 5)} of the run. Only a first attempt can be approved here.")
        text = base64.b64decode((self._ask(f"repos/{REPO}/contents/{FLOW}?ref={BRANCH}", SLOW, now) or {}).get("content") or "").decode("utf-8", "replace")
        pins = set(re.findall(rf"^\s*uses:\s*{re.escape(REPO)}/{re.escape(EXEC)}@([0-9a-f]{{40}})\s*(?:#.*)?$", text, re.M))
        used = [(str(w.get("path")).split("@")[0], w.get("sha")) for w in run.get("referenced_workflows") or []]
        if len(pins) != 1 or used != [(f"{REPO}/{EXEC}", next(iter(pins), ""))]:
            why.append(f"The run doesn't use the executor that {BRANCH} pins now" + (", so it needs a new run." if len(pins) == 1 else "."))
        # what it would do, from every place that says so
        art, bad, log, unread = self._fixed(run, jobs)
        tt = TITLE.match(str(run.get("display_title")))
        why += bad + ([] if art and tt else unread)         # the run's title says the same as its log, once AlterLab sets it
        if not tt and run.get("display_title") != NAME:
            why.append("The run's title isn't one baton knows.")
        A, G, off = art or {}, log or {}, set()

        def say(what, *vs):
            vs = list(dict.fromkeys(plain(v, 70) for v in vs if v not in (None, "")))
            if len(vs) > 1:
                off.add(what)
                why.append(f"The {what} doesn't match: " + ", ".join(vs) + ".")
        for k, v in G.get("hid", {}).items():               # never guessed: only approval.json can say it whole
            if not art:
                why.append(f"GitHub blanks part of the {k} in the run's log ({plain(v, 40)}), so baton can't tell which {k} it is.")
            elif not re.fullmatch(".+".join(map(re.escape, v.split("***"))), str(A.get(k))):
                say(k, A.get(k), v)
        say("action", A.get("action"), G.get("action"), tt and tt[1])
        say("issue", A.get("issue"), G.get("issue"), tt and int(tt[2]), ap[0][2])
        say("digest", ap[0][1], A.get("digest"))
        say("dry-run setting", *(None if v is None else str(v).lower() for v in (A.get("dry"), G.get("dry"), tt and tt[3] != "LIVE")))
        say("mode", A.get("mode"), G.get("mode"))
        # a fact that isn't settled isn't shown as one, and an approval.json that isn't believed doesn't speak for the executor
        action = "" if "action" in off else A.get("action") or G.get("action")
        issue = None if "issue" in off else A.get("issue") or G.get("issue")
        if bad or off:
            A = {k: A.get(k) for k in ("dry", "mode", "method")}
        c.update(action=action or "", dry=A.get("dry", G.get("dry")), mode=A.get("mode") or G.get("mode") or "", review_only=A.get("method") == REVIEW,
                 plan=A.get("plan") or "", agent=A.get("agent") or G.get("reason") or "", blast=A.get("blast"))
        if c["dry"]:
            why.append("This is a dry run. Approving it would change nothing.")
        # the issue, and who may review
        if issue:
            c.update(issue=issue)
            try:
                i = self._ask(f"repos/{REPO}/issues/{issue}", SLOW, now)
                c["title"] = plain(i.get("title"), 160)
                if i.get("number") != issue or "pull_request" in i or not str(i.get("html_url")).endswith(f"github.com/{REPO}/issues/{issue}"):
                    why.append(f"#{issue} isn't an issue of this repository.")
            except LookupError:
                why.append(f"Issue #{issue} doesn't exist.")
        pend = self._ask(base + "/pending_deployments")
        envs = [(p.get("environment") or {}) for p in pend or []]
        who = [str((r.get("reviewer") or {}).get("login")).lower() for p in pend or [] for r in p.get("reviewers") or [] if r.get("type") == "User"]
        if [e.get("name") for e in envs] != [ENV] or (art and art["env"] != envs[0].get("id")):
            why.append(f"The run isn't waiting for the environment {ENV} alone.")
        elif OWNER.lower() not in who:
            why.append(f"{OWNER} isn't a reviewer of the environment.")
        if A.get("expires"):
            c["expires"] = A["expires"]
            if A["expires"] <= now:
                return {**c, "state": "expired"}
        if why or not action or not issue:
            c["why"] = why or ["The run doesn't say which action and issue it is for."]
            return c
        # what the owner does next
        if c["review_only"]:
            return {**c, "state": "review", "review": c["run"]}
        return {**c, **self._comments(c, c["plan"] or c["agent"], now)}

    def _comments(self, card, summary, now):
        """the owner's comment: valid on the right issue (then the review link), or still to be posted"""
        action, digest, issue = card["action"], card["digest"], card["issue"]
        v = self._ask(f"repos/{REPO}/actions/variables/{APPROVERS}", SLOW, now)
        allow = {x.lower() for x in re.split(r"[,\s]+", str(v.get("value") or "")) if x}
        bad, late = [], False
        note = lambda c, n, why: bad.append({"n": n, "why": why, "t": when(c.get("created_at")) or 0,
                                             "url": f"https://github.com/{REPO}/issues/{n}#issuecomment-{int(c.get('id') or 0)}"})
        mine = lambda c: str((c.get("user") or {}).get("login")).lower() in allow
        for c in reversed(self._all(f"repos/{REPO}/issues/{issue}/comments")):
            ev, why = reject(c, action, digest, issue, allow, self._used, now)
            if ev:
                try:
                    p = self._ask(f"repos/{REPO}/collaborators/{urllib.parse.quote(ev['by'], safe='')}/permission", SLOW, now)
                except LookupError:
                    p = {}
                role = p.get("role_name") or p.get("permission")
                if str((p.get("user") or {}).get("login")).lower() == ev["by"].lower() and (p.get("permission") in ("admin", "maintain", "push", "write") or role in ("admin", "maintain", "push")):
                    return {"state": "review", "review": card["run"], "said": ev, "expires": ev["expires"]}
                why = f"{plain(ev['by'], 40)} can't write to the repository"
            m = MARKISH.search(str(c.get("body")))
            if not why and m and m[1].lower() == action and mine(c):
                why = "the executor can't read it: its digest or expiry isn't filled in"
            if why:
                note(c, issue, why)
                late |= len(bad) == 1 and why == "it has expired"
        if not bad:                                         # posted on another issue? (it happened)
            for c in self._ask(f"repos/{REPO}/issues/comments?sort=created&direction=desc&per_page=100", min(20, SLOW), now) or []:
                m, n = MARKISH.search(str(c.get("body"))), re.search(r"/issues/(\d+)$", str(c.get("issue_url")))
                if m and m[1].lower() == action and n and int(n[1]) != issue and mine(c):
                    self._slips.setdefault(action, {})[c.get("id")] = (c, int(n[1]))      # newer comments push it off that list
            for c, n in sorted(self._slips.get(action, {}).values(), key=lambda x: str(x[0].get("created_at")), reverse=True):
                note(c, n, f"it is on #{n}, not #{issue}")
        return {"state": "expired" if late else "comment", "bad": bad[:3], "open": f"https://github.com/{REPO}/issues/{issue}",
                "comment": {"head": f"<!-- ALTERLAB:PRODUCTION_ACTION_APPROVAL action_id={action} digest={digest} expires=", "tail": f" -->\nApproved: {line(summary)}"}}

    def _outcome(self, run, jobs, review, now):
        """after the review: approved (running), failed or done"""
        end = when(run.get("updated_at")) or now
        if run.get("status") != "completed":
            return {"state": "approved"} if review == "success" else {"state": "failed", "end": end, "fail": "the review was rejected, nothing ran"}
        ex = [j.get("conclusion") for j in jobs if str(j.get("name")).endswith(EXECUTE)]
        if run.get("conclusion") == "success" and ex == ["success"]:
            return {"state": "done", "end": end}
        if review != "success":
            return {"state": "failed", "end": end, "quiet": True} if run.get("conclusion") == "cancelled" else {"state": "failed", "end": end, "fail": "the review was rejected or timed out, nothing ran"}
        steps = [s.get("name") for j in jobs if j.get("conclusion") not in ("success", "skipped", None) for s in j.get("steps") or [] if s.get("conclusion") == "failure"]
        return {"state": "failed", "end": end, "fail": self._cause(jobs) or (f"it stopped at “{plain(steps[0], 80)}”" if steps else f"the run ended as {plain(run.get('conclusion'), 30)}, and the action didn't run")}

    def _cause(self, jobs):
        """what the executor said went wrong: the error GitHub shows on the failed job"""
        for j in jobs:
            if j.get("conclusion") != "failure" or not natural(j.get("id")):
                continue
            try:
                notes = self._ask(f"repos/{REPO}/check-runs/{j['id']}/annotations")
            except Exception:                               # noqa: BLE001  the failed step is said instead
                continue
            for a in notes if isinstance(notes, list) else []:
                s = cause(a.get("message")) if a.get("annotation_level") == "failure" else ""
                if s and not s.startswith("Process completed with exit code"):
                    return s
        return ""

    # ── the poller ──
    def look(self):
        """the owner has the card on screen: look at GitHub sooner"""
        idle, self._seen = self.clock() - self._seen > 45, self.clock()
        if idle:
            self.wake.set()

    def tick(self, now=None):
        """one look at GitHub, when one is due. True when a card changed"""
        now = now or self.clock()
        seen, live = now - self._seen < 45, any(c["state"] not in ("done", "failed") for c in self._cards.values())
        gap = (SEEN if seen else WAITING) if live else EVERY
        if now < self._next or (not self._fails and now - self._last < min(gap, EVERY)):
            return False
        self._last, was = now, self._sig()
        try:
            found = self._ask(f"repos/{REPO}/actions/workflows/{FLOW.rsplit('/', 1)[1]}/runs?per_page=30").get("workflow_runs") or []
            if self._first:                                 # after a restart: also those that newer runs pushed off that list
                late = self._ask(f"repos/{REPO}/actions/workflows/{FLOW.rsplit('/', 1)[1]}/runs?status=waiting&per_page=100").get("workflow_runs") or []
                found = [r for r in late if r.get("status") == "waiting"] + found
            runs = {r["id"]: r for r in found if r.get("name") == NAME}
            for i in self._runs.keys() - runs.keys():       # pushed off the list by newer runs
                if (self._cards.get(i) or {}).get("state") not in ("done", "failed"):
                    try:
                        runs[i] = self._ask(f"repos/{REPO}/actions/runs/{i}")
                    except LookupError:                     # deleted
                        with self._lock:
                            self._cards.pop(i, None); self._runs.pop(i, None)
            for i, r in runs.items():
                ended = r.get("status") == "completed"
                # after a restart: what ended in the last day, unless it was only cancelled
                if ended and i not in self._runs and not (self._first and now - (when(r.get("updated_at")) or 0) < KEEP and r.get("conclusion") != "cancelled"):
                    continue
                if not ended and r.get("status") not in ("waiting", "in_progress"):
                    continue
                k, c = (r.get("status"), r.get("updated_at"), r.get("run_attempt")), self._cards.get(i)
                if c and self._runs.get(i) == k and (ended or now - c["t"] < (RARE if c.get("rare") else gap) - 1):
                    continue
                try:
                    born = when(r.get("created_at")) or now
                    c = self._card(r, now)
                    if c and c["state"] == "blocked" and now - born >= OLD:
                        c["rare"] = True
                except Exception as ex:                     # noqa: BLE001  this one is looked at again; its links go when it is old
                    self._log(f"production approval, run {i}: {plain(ex, 160)}")
                    if c or ended:
                        continue
                    c, k = {"id": i, "t": now, "since": when(r.get("created_at")) or now, "state": "blocked", "why": [f"baton couldn't check this run: {plain(ex, 120)}"]}, None
                if ended and c and c.get("said") and c["state"] in ("done", "failed"):
                    self._used.add(c["said"]["id"])
                with self._lock:
                    self._runs[i] = k
                    if c:
                        self._cards[i] = c
                    else:
                        self._cards.pop(i, None)
                        if ended:
                            self._runs.pop(i, None)
            with self._lock:
                for i in [i for i, c in self._cards.items() if c.get("end") and now - c["end"] > KEEP]:
                    self._cards.pop(i); self._runs.pop(i, None)
                off = {i: a for i, a in self._off.items() if i in self._cards and idle(self._cards[i])}      # over, or it can be approved after all
                if off != self._off:
                    self._off = off
                    self._keep(off)
            for x in [x for x in self._once if x[0] not in self._runs]:
                self._once.pop(x)
            self._memo = {p: v for p, v in self._memo.items() if now - v[0] < 3600}
            self._fails, self._err, self._next, self._first = 0, "", 0, False
        except Exception as ex:                             # noqa: BLE001  GitHub away: slower each time, and the links go (public)
            self._fails += 1
            self._err, self._next = plain(ex, 160), now + min(900, EVERY * 2 ** (self._fails - 1))
            self._log(f"production approvals: {self._err}")
        return self._sig() != was

    def _sig(self):
        return json.dumps([{k: v for k, v in c.items() if k != "t"} for c in self._shown(self.clock())] + self.failed(), sort_keys=True)

    def _shown(self, now):
        """the runs that wait for the owner, as they may be shown now: a link only while what it rests on was checked a moment ago"""
        with self._lock:
            cs = [{**c, "repo": REPO, **({"drop": True} if idle(c) else {})} for c in self._cards.values()
                  if c["state"] not in ("approved", "done", "failed") and not self._dropped(c)]
        for c in cs:
            if now - c["t"] > STALE + (RARE if c.pop("rare", 0) else 0):
                c.update(state="blocked", why=["GitHub hasn't answered since the last check, so this may be out of date."])
            elif c["state"] == "review" and c.get("expires") and c["expires"] <= now:
                c.update(state="blocked", why=["The approval has expired. Checking again."])
            else:
                continue
            for k in ("review", "comment", "open"):
                c.pop(k, None)
        return sorted(cs, key=lambda c: (c["state"] == "blocked", c["since"]))

    def _dropped(self, c):
        """the owner dismissed it, this attempt of the run, and it still can't be approved"""
        a = self._off.get(c["id"])
        return a is not None and idle(c) and (not a or c.get("attempt") in (None, a))

    def dismiss(self, rid):
        """the owner takes a card off the list. The run itself is untouched: GitHub holds it until it is cancelled there"""
        with self._lock:
            c = self._cards.get(rid)
            if not c or c["state"] in ("approved", "done", "failed"):
                raise ValueError("that run isn't waiting any more")
            if not idle(c):
                raise ValueError("this run can still be approved, so it stays here until you approve it or cancel it on GitHub")
            off = {**self._off, rid: c.get("attempt") or 0}
            self._keep(off)
            self._off = off

    def failed(self, now=None):
        """what the flow says of runs that failed in the last day. One you cancelled is no failure"""
        now = now or self.clock()
        with self._lock:
            cs = list(self._cards.values())
        out = [{"id": c["id"], "repo": REPO, "run": c["run"], "action": c.get("action") or "", "issue": c.get("issue"), "what": c.get("plan") or c.get("agent") or "", "fail": c["fail"], "end": c["end"],
                "done": max((d["end"] for d in cs if d["state"] == "done" and d["digest"] == c["digest"] and d["end"] > c["end"]), default=0)}
               for c in cs if c["state"] == "failed" and not c.get("quiet") and now - c["end"] <= KEEP]
        return sorted(out, key=lambda c: -c["end"])

    def public(self, now=None):
        """GET /api/prodact"""
        now = now or self.clock()
        return {"now": now, "cards": self._shown(now), "err": self._err}

    def stamp(self):
        """what every page gets with the sessions: how many cards there are, how many of them can be approved now, one line, and a version"""
        cs = self._shown(self.clock())
        n = cs[0].get("issue") if cs else None
        return {"n": len(cs), "go": sum(c["state"] == "review" or "comment" in c for c in cs), "t": "Production approval" + (f", #{n}" if n else "") if cs else "",
                "v": hashlib.sha1(self._sig().encode()).hexdigest()[:12] if cs else ""}

    def loop(self, on_change=lambda: None):
        while True:
            try:
                if self.tick():
                    on_change()
            except Exception as ex:                         # noqa: BLE001
                self._log(f"production approvals: {ex}")
            self.wake.wait(STEP)
            self.wake.clear()
