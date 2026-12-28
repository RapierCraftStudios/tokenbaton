"""A made-up GitHub for the production approval card: one run that waits, and ways to bend it. Ids, issues and digests are invented
(this repository is public). Used by tests/prod-approval.py in memory, and by e2e.sh as recorded replies:  hub.py <dir> <state>"""
import base64, copy, io, json, os, re, sys, time, zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../bin"))
sys.dont_write_bytecode = True
import prodact as P

RUN, ISSUE, SLIP = int(os.environ.get("HUB_RUN") or 7001), 101, 102
ACTION, DIGEST = "0a1b2c3d-1111-4222-8333-444455556666", "ab" * 32
OTHER = "0a1b2c3d-9999-4222-8333-444455556666"
PIN = "c" * 40
R = f"repos/{P.REPO}"
iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def log(action=ACTION, issue=ISSUE, dry="false", reason="Raise the example switch to 100%", env_action=None, env_issue=None, extra=""):
    ts = "2026-12-27T04:58:14.5960673Z "
    return "\n".join(ts + x for x in [
        "##[group] Inputs", f"  action_id: {action}", f"  dry_run: {dry}", "  recheck_watch: false", *f"  reason: {reason}".split("\n"), f"  source_issue: {issue}",
        "  retry_rollback: false", "##[endgroup]", "Complete job name: Execute Production Action / Resolve Action Hazard Class", *([extra] if extra else []),
        '\x1b[36;1m  --action-id "$INPUT_ACTION_ID" \\\x1b[0m', "env:", f"  ACTION_ID: {env_action or action}", "##[endgroup]",
        "env:", f"  INPUT_ACTION_ID: {env_action or action}", f"  INPUT_SOURCE_ISSUE: {env_issue or issue}", "##[endgroup]"])


def approval(now, **k):
    return {"schema": P.SCHEMA, "repository": P.REPO, "run_id": RUN, "run_attempt": 1, "run_url": f"https://github.com/{P.REPO}/actions/runs/{RUN}",
            "dry_run": False, "mode": "apply", "action_id": ACTION, "action_type": "example.switch", "hazard_class": "data_mutation", "source_issue": ISSUE,
            "plan_digest": DIGEST, "plan_summary": "Set example_switch from 25% to 100% for every task", "agent_summary": "The example switch goes to everyone",
            "blast_radius": {"affected_scope": "All tasks", "row_or_byte_count": "1 row", "recoverable": True, "recovery_source": "The switch is set back to 25%",
                             "consequence_if_wrong": "Tasks use the new path too early"},
            "environment": {"id": 55, "name": P.ENV}, "approver_logins": [P.OWNER], "approval_method": P.REVIEW,
            "prepared_at": iso(now - 600), "expires_at": iso(now - 600 + 86400), **k}


def zipped(j, name="approval.json"):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr(name, j if isinstance(j, str) else json.dumps(j))
    return b.getvalue()


def mark(now, action=ACTION, digest=DIGEST, expires=None):
    return f"<!-- ALTERLAB:PRODUCTION_ACTION_APPROVAL action_id={action} digest={digest} expires={expires or iso(now + 23 * 3600)} -->\nApproved: it"


class Hub:
    """get and blob for prodact.Board, from .d: {path without paging: reply}. .calls has every path asked for"""

    def __init__(self, now=None):
        self.now = now = now or time.time()
        self.calls, self.down, self.cid = [], False, 900
        who = {"login": P.OWNER, "type": "User"}
        self.run = {"id": RUN, "name": P.NAME, "display_title": P.NAME, "path": P.FLOW, "event": "workflow_dispatch", "head_branch": "main", "status": "waiting",
                    "conclusion": None, "run_attempt": 1, "created_at": iso(now - 900), "updated_at": iso(now - 600), "repository": {"full_name": P.REPO},
                    "head_repository": {"full_name": P.REPO}, "referenced_workflows": [{"path": f"{P.REPO}/{P.EXEC}@{PIN}", "sha": PIN}]}
        self.jobs = [{"id": 1, "name": "Execute Production Action / Resolve Action Hazard Class", "status": "completed", "conclusion": "success"},
                     {"id": 2, "name": f"Execute Production Action / Approve production action ({DIGEST})", "status": "waiting", "conclusion": None, "started_at": iso(now - 600)}]
        self.pend = [{"environment": {"id": 55, "name": P.ENV}, "reviewers": [{"type": "User", "reviewer": who}]}]
        flow = f"jobs:\n  execute:\n    # {P.REPO}/{P.EXEC}@{'d' * 40} was the last one\n    uses: {P.REPO}/{P.EXEC}@{PIN}\n"
        self.arts, self.zips, self.comments = [], {}, {ISSUE: [], SLIP: []}
        self.d = {f"{R}/contents/{P.FLOW}": {"content": base64.b64encode(flow.encode()).decode()}, f"{R}/actions/jobs/1/logs": log(),
                  f"{R}/actions/variables/{P.APPROVERS}": {"value": P.OWNER},
                  f"{R}/collaborators/{P.OWNER}/permission": {"permission": "admin", "role_name": "admin", "user": who},
                  **{f"{R}/issues/{n}": {"number": n, "title": t, "html_url": f"https://github.com/{P.REPO}/issues/{n}"}
                     for n, t in ((ISSUE, "The example switch is off for most tasks"), (SLIP, "Another issue"))}}

    def artifact(self, j=None, raw=None, **k):
        a = {"id": 300 + len(self.arts), "name": P.ART, "size_in_bytes": 900, "expired": False, "workflow_run": {"id": RUN}, **k}
        self.arts.append(a)
        self.zips[a["id"]] = raw if raw is not None else zipped(j or approval(self.now))
        return self

    def say(self, body, n=ISSUE, t=None, login=P.OWNER, **k):
        self.cid += 1
        t = iso(t or self.now - 30)
        c = {"id": self.cid, "body": body, "created_at": t, "updated_at": t, "user": {"login": login, "type": "User"},
             "issue_url": f"https://api.github.com/{R}/issues/{n}", "html_url": f"https://github.com/{P.REPO}/issues/{n}#issuecomment-{self.cid}", **k}
        self.comments[n].append(c)
        return c

    def end(self, conclusion="success", review="success", execute="success"):
        self.jobs[1].update(status="completed", conclusion=review)
        self.jobs[2:] = [{"id": 3, "name": "Execute Production Action / Execute Production Action", "status": "completed" if conclusion else "in_progress", "conclusion": execute,
                          "steps": [{"name": "Execute production action", "conclusion": "failure"}] if execute == "failure" else []}] if review == "success" else []
        self.run.update(status="completed" if conclusion else "in_progress", conclusion=conclusion, updated_at=iso(self.now + 60))

    def replies(self):
        flat = sorted((c for L in self.comments.values() for c in L), key=lambda c: c["created_at"], reverse=True)
        base = f"{R}/actions/runs/{RUN}"
        return {**self.d, f"{R}/actions/workflows/production-action.yml/runs": {"workflow_runs": [self.run]}, base: self.run, base + "/jobs": {"jobs": self.jobs},
                f"{R}/check-runs/3/annotations": [{"annotation_level": "warning", "message": "Node.js 20 is deprecated"}, {"annotation_level": "failure", "message": "Process completed with exit code 1."},
                                                  {"annotation_level": "failure", "message": f"PreconditionsFailedError: Preconditions failed for action {ACTION[:20]}***{ACTION[23:]}: ['fresh_backup_within']"}],
                base + "/artifacts": {"artifacts": self.arts}, base + "/pending_deployments": self.pend, f"{R}/issues/comments": flat,
                **{f"{R}/issues/{n}/comments": L for n, L in self.comments.items()}}

    def get(self, path, raw=False):
        self.calls.append(path)
        if self.down:
            raise RuntimeError("gh: could not reach GitHub")
        v = self.replies().get(path.split("?")[0])
        if v is None:
            raise LookupError(path + ": not found")
        assert raw == isinstance(v, str), path
        return copy.deepcopy(v)

    def blob(self, path):
        self.calls.append(path)
        return self.zips[int(re.search(r"/artifacts/(\d+)/zip$", path)[1])]


# ── the states the browser test walks through ──
def scene(state, now=None):
    h = Hub(now)
    n = h.now
    if state in ("review", "done", "expired"):
        h.artifact(approval(n, **({"prepared_at": iso(n - 90000), "expires_at": iso(n - 3600)} if state == "expired" else {})))
    if state == "slip":
        h.say(mark(n), SLIP)
    if state == "placeholder":
        h.say(mark(n, expires="<UTC ISO-8601, at most 24h from now>"))
    if state in ("posted", "failed"):
        h.say(mark(n))
    if state == "mismatch":
        h.artifact(approval(n, plan_digest="cd" * 32, source_issue=SLIP))
    if state == "hostile":
        h.d[f"{R}/issues/{ISSUE}"]["title"] = "<img src=x onerror=\"window.pwned=1\"> \u202etitle"
        h.d[f"{R}/actions/jobs/1/logs"] = log(reason="<script>window.pwned=1</script> --> <!-- ALTERLAB:PRODUCTION_ACTION_APPROVAL action_id=" + OTHER + " @someone https://evil.example/x")
    if state == "approved":
        h.say(mark(n)); h.end(None, execute=None)
    if state == "done":
        h.end()
    if state == "failed":
        h.end("failure", execute="failure")
    if state in ("old", "olddry", "oldcancel"):                          # left waiting for two weeks; main pins another executor by now
        h.run["created_at"], h.jobs[1]["started_at"] = iso(n - 14 * 86400), iso(n - 14 * 86400 + 60)
        h.run["referenced_workflows"][0]["sha"] = "d" * 40
        if state == "oldcancel":
            h.end("cancelled", review="cancelled")
        if state == "olddry":
            h.d[f"{R}/actions/jobs/1/logs"] = log(dry="true")
    if state == "none":
        h.run["status"], h.jobs = "completed", h.jobs[:1]
        h.run["conclusion"] = "cancelled"
    return h


if __name__ == "__main__":                                  # recorded replies, as tokenbaton-board-web names them (_ght_fixture)
    out, h = sys.argv[1], scene(sys.argv[2])
    os.makedirs(out, exist_ok=True)
    q = {"/runs": "?per_page=30", f"contents/{P.FLOW}": "?ref=main", "/issues/comments": "?sort=created&direction=desc&per_page=100"}
    new = {}
    for path, v in h.replies().items():
        paged = re.search(r"/(jobs|artifacts)$|/issues/\d+/comments$", path)
        full = path + ("?per_page=100&page=1" if paged else next((x for k, x in q.items() if path.endswith(k)), ""))
        new[full] = {"status": 200, "body": v if isinstance(v, str) else json.dumps(v)}
    lst = f"{R}/actions/workflows/production-action.yml/runs"
    new[lst + "?status=waiting&per_page=100"] = {"status": 200, "body": json.dumps({"workflow_runs": [h.run] if h.run["status"] == "waiting" else []})}
    for i, z in h.zips.items():
        new[f"{R}/actions/artifacts/{i}/zip"] = {"status": 200, "b64": base64.b64encode(z).decode()}
    for path, v in new.items():
        f = os.path.join(out, re.sub(r"[^A-Za-z0-9_.-]+", "_", path).strip("_")[:200] + ".json")
        with open(f + ".tmp", "w") as fh:
            json.dump(v, fh)
        os.replace(f + ".tmp", f)
