#!/usr/bin/env python3
"""per-project copilots: the registry, wake routing, the filtered snapshot, the scope check, approvals routed through
the main copilot's rules (risky classes always reach the owner), messaging between copilots, and each project
copilot's own memory with the one-off move from main. No tmux, no copilot process.   python3 tests/project-copilots.py"""
import importlib.machinery, importlib.util, json, os, sys, tempfile, time, types

TMP = tempfile.mkdtemp(prefix="baton-pcop-test-")
os.environ["TOKENBATON_HOME"] = TMP                 # never the real state dir
os.environ.pop("TOKENBATON_BOARD_TEST", None)
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = nchecks = 0


def check(name, cond, detail=""):
    global fails, nchecks
    nchecks += 1
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


# ── a fake world: two project folders under a fake home, sessions in each and one elsewhere ──
HOME = bw.HOME
PROJ = os.path.join(TMP, "home", "Projects")
for d in ("Acme", "Acme/web", "Acme-wt/lane", "Studio", "Other"):
    os.makedirs(os.path.join(PROJ, d), exist_ok=True)
bw.HOME = os.path.join(TMP, "home")                 # rules are ~/… relative to this home
NOW = time.time()
CWD = {"%1": f"{PROJ}/Acme", "%2": f"{PROJ}/Acme/web", "%3": f"{PROJ}/Studio", "%4": f"{PROJ}/Other", "%5": f"{PROJ}/Acme-wt/lane"}
STATE = {"%1": "idle", "%2": "busy", "%3": "ask", "%4": "idle", "%5": "idle"}
BODY = {"%3": ["Do you want to proceed?", "1. Yes", "2. No"]}


def ser(s, info, meta):
    return {"id": s.id, "label": s.id.strip("%") + "-name", "title": "t", "dir": "x", "archived": False, "group": "g",
            "state": STATE[s.id], "since": NOW - 100, "cwd": CWD[s.id].replace(bw.HOME, "~", 1), "acct": "1", "options": [],
            "draft": "", "job": "", "paras": [("text", f"I am {s.id} and I finished my step")]}


sess = lambda: [types.SimpleNamespace(id=i, state=STATE[i], since=None, body=BODY.get(i, ["ok"]), title=i, draft="") for i in CWD]
bw.sessions = lambda fresh=False: sess()
bw.panes_info = lambda *a, **k: {i: {"cwd": c} for i, c in CWD.items()}
bw.meta_load = lambda *a, **k: {"panes": {}}
bw.ser = ser
bw._branch = lambda cwd: "main"
bw.hung_info = lambda pid, now=None: None
bw.find = lambda pid: next((s for s in sess() if s.id == pid), None)
bw.perf_copilot_line = lambda: ""
bw.art_public = lambda: []
bw.touch_lines = lambda take=True: [f"- YOU TYPED in %1 at 10:00: hello", f"- YOU TYPED in %4 at 10:01: other"]
bw.cop_read = lambda pid, more=False: "USER: hi"
bw._scan_kick.set = lambda: None
TASKS = [{"id": "t1", "to": "%1", "label": "1-name", "state": "asked", "q": "status of the Acme build?", "t": NOW},
         {"id": "t2", "to": "%4", "label": "4-name", "state": "asked", "q": "status of the other thing?", "t": NOW}]
bw.cop_tasks = lambda *a, **k: [dict(t) for t in TASKS]

# ── 1. registry ──
try:
    bw.pcop_open("~/Projects/Nope")
    check("opening a missing folder is refused", False)
except ValueError:
    check("opening a missing folder is refused", True)
A = bw.pcop_open("~/Projects/Acme", "Acme")
S = bw.pcop_open(f"{PROJ}/Studio")
check("open gives a key and a ~ rule", A["rule"] == "~/Projects/Acme" and A["key"].startswith("acme-"), A)
check("opening again returns the same copilot", bw.pcop_open("~/Projects/Acme")["key"] == A["key"])
bw._pcop_cache["mt"] = None                        # as after a restart: read back from disk
check("open project copilots persist", [e["key"] for e in bw.pcops()] == [A["key"], S["key"]])
check("lookup by key, folder and name", bw.pcop_get(A["key"]) == bw.pcop_get("~/Projects/Acme") == bw.pcop_get("acme") and bw.pcop_get("main") is None)
check("a session below the folder belongs to it", bw.pcop_for_pid("%2")["key"] == A["key"] and bw.pcop_for_pid("%4") is None)
check("a session in its worktree folder (<rule>-wt/) belongs to it too", bw.pcop_for_pid("%5")["key"] == A["key"])
with bw.cop_in(A):
    bw.cop_state({"sid": "pA"})
check("per-copilot state lives apart", json.load(open(os.path.join(bw.COP_DIR, "p", A["key"], "state.json")))["sid"] == "pA"
      and bw.cop_state().get("sid") != "pA")

# ── 2. wake routing ──
bw._auto_q[:] = [{"t": NOW, "kind": "move", "id": "%1"}, {"t": NOW, "kind": "ask", "id": "%3"},
                 {"t": NOW, "kind": "move", "id": "%4"}, {"t": NOW, "kind": "move", "id": "%2", "goal": "g1"},
                 {"t": NOW, "kind": "task", "id": "%2", "task": "t9"}, {"t": NOW, "kind": "watch", "id": "", "watch": "w1"},
                 {"t": NOW, "kind": "watch", "id": "", "watch": "w2"}]
bw.watches = lambda mut=None: {"watches": [{"id": "w1", "cop": A["key"], "state": "active"}, {"id": "w2", "state": "active"}]}
with bw._auto_lock:
    bw.pcop_tag_q()
cops = [e["cop"] for e in bw._auto_q]
check("a project session's turn end goes to its copilot", cops[0] == A["key"] and cops[4] == A["key"], cops)
check("a project session that needs you goes to its copilot", cops[1] == S["key"], cops)
check("a session outside every project stays with main", cops[2] == "", cops)
check("goal events stay with main", cops[3] == "", cops)
check("a watch result goes to the copilot that set it", cops[5] == A["key"] and cops[6] == "", cops)
check("main's wake stamp counts only its own (non-goal) events", bw.auto_stamp()["waiting"] == 2, bw.auto_stamp()["waiting"])
with bw.cop_in(A):
    since = bw.auto_since()
check("a chat turn folds in only its own copilot's events", "%1" in since and "%4" not in since and "%3" not in since, since)
bw.pcop_close(S["key"])
with bw._auto_lock:
    bw.pcop_tag_q()
check("closing a copilot sends its queued events back to main", all(e.get("cop", "") == "" for e in bw._auto_q if e.get("id") == "%3"))
S = bw.pcop_open(f"{PROJ}/Studio", "Studio")
# queued after the loop's last routing, before main's wake takes its events (seen live in tests/projcop 2026-12-22): unmarked
bw._auto_q[:] = [{"t": NOW, "kind": "move", "id": "%4", "cop": ""}, {"t": NOW, "kind": "move", "id": "%1"}, {"t": NOW, "kind": "move", "id": "%2", "goal": "g1", "cop": ""}]
took = bw.auto_take_main()
check("main's wake takes only its own events, not a project session's just queued", [e["id"] for e in took] == ["%4"], took)
check("that one waits for its copilot; the goal's stays", [(e["id"], e["cop"]) for e in bw._auto_q] == [("%1", A["key"]), ("%2", "")], bw._auto_q)
bw._auto_q[:] = []
bw.watches = lambda mut=None: {"watches": []}

# ── 3. filtered snapshot ──
with bw.cop_in(A):
    snap = bw.cop_snapshot("", [], tabs=[{"name": "Acme", "kind": "project", "rule": "~/Projects/Acme", "ids": ["%1"]},
                                         {"name": "Other", "kind": "manual", "ids": ["%4"]}])
check("project snapshot says whose it is", "[project copilot Acme: only ~/Projects/Acme]" in snap)
check("project snapshot: its sessions only", "- %1 " in snap and "- %2 " in snap and "- %3 " not in snap and "- %4 " not in snap, snap)
check("project snapshot: its tasks only", "t1" in snap and "t2" not in snap)
check("project snapshot: its tabs only", "Acme:" in snap and "Other:" not in snap)
check("project snapshot: what the owner typed into its sessions only", "hello" in snap and "other" not in snap)
snap = bw.cop_snapshot("", [], tabs=None)
check("main snapshot: no full lines for sessions a project copilot owns", "- %1 " not in snap and "- %3 " not in snap and "- %4 " in snap, snap)
check("main snapshot: folded into one line per project copilot", "3 sessions of project copilot Acme" in snap and "1 session of project copilot Studio" in snap, snap)
check("main snapshot: one status line per project copilot", "PROJECT COPILOTS" in snap and f"Acme (~/Projects/Acme, key {A['key']}): 3 sessions, 1 working" in snap, snap)
check("main snapshot: project tasks left to the project copilot", "t2" in snap and "t1" not in snap)
snap = bw.cop_snapshot("%1", [], tabs=None, keep=["%1"])
check("main snapshot: a focused project session still gets its full line", "- %1 " in snap)

# ── 4. scope: a project copilot acts only on its own sessions ──
live = {s.id: s for s in sess()}
acts = [bw.cop_card({"do": "send", "to": "%2", "text": "run the tests"}, live),
        bw.cop_card({"do": "send", "to": "%4", "text": "run the tests"}, live),
        bw.cop_card({"do": "new", "dir": "~/Projects/Other", "prompt": "x"}, live),
        bw.cop_card({"do": "new", "dir": "~/Projects/Acme/web", "prompt": "x"}, live),
        bw.cop_card({"do": "tab", "op": "create", "name": "X", "kind": "manual"}, live),
        bw.cop_card({"do": "archive", "id": "%3"}, live),
        bw.cop_card({"do": "watch", "kind": "pr", "target": "#1", "until": "merged"}, live)]
with bw.cop_in(A):
    bw.pcop_scope(acts)
inv = [bool(c.get("invalid")) and "outside this project copilot" in c.get("invalid", "") for c in acts]
check("its own session: allowed", not acts[0].get("invalid"), acts[0].get("invalid"))
check("another folder's session: refused", inv[1], acts[1].get("invalid"))
check("a new session outside its folder: refused", inv[2])
check("a new session inside its folder: allowed", not acts[3].get("invalid"), acts[3].get("invalid"))
check("tab cards: a manual tab refused", inv[4])
check("a session another project copilot owns: refused", inv[5])
check("every card is tagged with its project", all(c.get("pcop") == A["key"] and c.get("proj") == A["rule"] for c in acts))
# its own project tab (exactly its folder): show, create-if-missing, open into it; everything else refused
T = lambda **k: bw.cop_card({"do": "tab", **k}, live)
tabs = {"show": T(op="show", kind="project", rule="~/Projects/Acme"),
        "show-slash": T(op="show", kind="project", rule=f"{PROJ}/Acme/"),
        "create": T(op="create", name="Acme", kind="project", rule="~/Projects/Acme"),
        "other": T(op="show", kind="project", rule="~/Projects/Other"),
        "other-create": T(op="create", name="O", kind="project", rule="~/Projects/Other"),
        "sub": T(op="show", kind="project", rule="~/Projects/Acme/web"),
        "group": T(op="show", kind="group", rule="Acme"),
        "byname": T(op="show", tab="Other"),
        "byname-own": T(op="show", tab="Acme"),
        "byname-own-lc": T(op="show", tab="acme"),
        "switch-own": T(op="switch", tab="Acme"),
        "switch-own-rule": T(op="switch", kind="project", rule="~/Projects/Acme"),
        "switch-other": T(op="switch", tab="tokenbaton"),
        "switch-main": T(op="switch", tab="Main"),
        "group-byname-own": T(op="show", kind="group", tab="Acme"),
        "create-byname-own": T(op="create", name="Acme", kind="manual"),
        "close": T(op="close", tab="Acme"),
        "rename": T(op="rename", tab="Acme", name="X"),
        "move": T(op="move", id="%1", tab="Acme"),
        "remove": T(op="remove", id="%1", tab="Acme"),
        "layout": bw.cop_card({"do": "layout", "op": "retile"}, live),
        "open-own": bw.cop_card({"do": "open", "id": "%1", "tab": "Whatever"}, live),
        "open-other": bw.cop_card({"do": "open", "id": "%4", "tab": "Acme"}, live),
        "open-web": bw.cop_card({"do": "open", "kind": "web", "target": "https://example.com/x", "tab": "Other"}, live),
        "open-web-here": bw.cop_card({"do": "open", "kind": "web", "target": "https://example.com/x"}, live)}
with bw.cop_in(A):
    bw.pcop_scope(list(tabs.values()))
ok = lambda k: not tabs[k].get("invalid")
for k in ("show", "show-slash", "create", "byname-own", "byname-own-lc", "switch-own", "switch-own-rule"):
    check(f"own project tab, {k}: allowed as one show (switch, created if missing)", ok(k) and tabs[k]["op"] == "show"
          and tabs[k]["kind"] == "project" and tabs[k]["rule"] == "~/Projects/Acme" and not tabs[k]["tab"], tabs[k])
check("create keeps its name for the tab it makes", tabs["create"]["name"] == "Acme")
check("by its own name: the name kept for the tab it makes", tabs["byname-own"]["name"] == "Acme")
check("create of a manual tab named like its project: refused", "outside this project copilot" in str(tabs["create-byname-own"].get("invalid")), tabs["create-byname-own"])
check("switch to another tab: the card says why", "you can switch only to your own project's tab (Acme, ~/Projects/Acme) or a tab of only its sessions, not tokenbaton" in tabs["switch-other"]["invalid"], tabs["switch-other"]["invalid"])
check("a refusal gives the exact form", '"op": "switch", "kind": "project", "rule": "~/Projects/Acme"' in tabs["byname"]["invalid"], tabs["byname"]["invalid"])
check("a project tab for its own subfolder: allowed (2026-12-18)", ok("sub") and tabs["sub"]["rule"] == "~/Projects/Acme/web", tabs["sub"])
check("a group tab no session carries: refused", "no session carries group Acme" in str(tabs["group"].get("invalid")), tabs["group"])
check("by its own name with kind group: its own project tab", ok("group-byname-own") and tabs["group-byname-own"]["rule"] == "~/Projects/Acme")
for k in ("other", "other-create", "group", "byname", "switch-other", "switch-main", "close", "rename", "move", "remove", "layout", "open-other"):
    check(f"tab/layout card {k}: refused", "outside this project copilot" in str(tabs[k].get("invalid")), tabs[k])
check("another project's tab: the refusal names its own", "yours: {" in tabs["other"]["invalid"] and '"rule": "~/Projects/Acme"' in tabs["other"]["invalid"], tabs["other"]["invalid"])
check("open its own session into a tab that isn't there: refused with why, not redirected (2026-12-18)",
      "tab Whatever: " in str(tabs["open-own"].get("invalid")) and "ptab" not in tabs["open-own"], tabs["open-own"])
check("open a panel tile naming another tab: refused, not forced into its own project tab",
      "tab Other: " in str(tabs["open-web"].get("invalid")) and "ptab" not in tabs["open-web"], tabs["open-web"])
check("open a panel tile with no tab: the tab on screen, as before", ok("open-web-here") and "ptab" not in tabs["open-web-here"])
# the main copilot: tab powers unchanged (and show works for it too)
mt = [T(op="close", tab="Old"), T(op="rename", tab="A", name="B"), T(op="create", name="O", kind="project", rule="~/Projects/Other"),
      T(op="show", tab="Infra"), T(op="show", kind="project", rule="~/Projects/Other"), T(op="show"),
      T(op="switch", tab="tokenbaton"), T(op="switch", tab="Main"), T(op="switch", kind="group", rule="Infra"),
      bw.cop_card({"do": "open", "kind": "web", "target": "https://example.com/x", "tab": "Reports"}, live)]
bw.pcop_scope(mt)
check("main copilot: close/rename/create/show of any tab stay allowed", all(not c.get("invalid") for c in mt[:5]), [c.get("invalid") for c in mt])
check("main copilot: create stays create", mt[2]["op"] == "create")
check("main copilot: switch to any tab, by name or rule (one show op)", all(not c.get("invalid") and c["op"] == "show" for c in mt[6:9]), mt[6:9])
check("show with neither a tab nor a rule: invalid", "show needs" in str(mt[5].get("invalid")))
check("main copilot: an open card's tab is its own choice", mt[9]["tab"] == "Reports" and "ptab" not in mt[9])
main_acts = [bw.cop_card({"do": "send", "to": "%4", "text": "go"}, live)]
bw.pcop_scope(main_acts)
check("the main copilot's cards are untouched", "pcop" not in main_acts[0] and not main_acts[0].get("invalid"))

# ── 4b. group and project tabs of its own (owner, 2026-12-18: 'group sessions by area' must show on screen) ──
GRP = {"%1": "Acme Billing", "%2": "Acme Web", "%4": "Billing", "%3": "Billing"}
bw.meta_load = lambda *a, **k: {"panes": {p: {"group": g} for p, g in GRP.items()}}
TT = lambda **k: bw.cop_card({"do": "tab", **k}, live)
lab5 = bw.cop_card({"do": "label", "id": "%5", "label": "lane", "group": "Acme Fresh"}, live)
lab4 = bw.cop_card({"do": "label", "id": "%4", "label": "x", "group": "Acme Steal"}, live)
g = {"group-own": TT(op="create", kind="group", rule="Acme Billing", name="Billing"),
     "group-mixed": TT(op="create", kind="group", rule="Billing"),
     "group-fresh-labelled": TT(op="create", kind="group", rule="Acme Fresh"),
     "group-steal": TT(op="create", kind="group", rule="Acme Steal"),
     "group-show-own": TT(op="switch", kind="group", rule="Acme Web"),
     "group-ungrouped": TT(op="create", kind="group", rule="Ungrouped"),
     "proj-worktree": TT(op="create", kind="project", rule="~/Projects/Acme-wt/lane", name="lane"),
     "proj-other": TT(op="create", kind="project", rule="~/Projects/Studio"),
     "proj-parent": TT(op="create", kind="project", rule="~/Projects"),
     "proj-sibling": TT(op="create", kind="project", rule="~/Projects/AcmeX"),
     "manual-own": TT(op="create", kind="manual", name="Mine", ids=["%1", "%5"]),
     "manual-mixed": TT(op="create", kind="manual", name="Mixed", ids=["%1", "%4"])}
with bw.cop_in(A):
    bw.cop_snapshot("", [], tabs=[{"name": "Web", "kind": "group", "rule": "Acme Web", "ids": ["%2"]},
                                  {"name": "Billing", "kind": "group", "rule": "Billing", "ids": ["%1", "%4"]},
                                  {"name": "Pages", "kind": "manual", "art": True, "ids": ["%1"]},
                                  {"name": "Mine", "kind": "manual", "ids": ["%1", "%5"]},
                                  {"name": "Acme", "kind": "project", "rule": "~/Projects/Acme", "ids": ["%1", "%2", "%5"]},
                                  {"name": "Studio", "kind": "project", "rule": "~/Projects/Studio", "ids": ["%3"]}])
    cl = {k: TT(op="close", tab=n) for k, n in (("close-group-own", "Web"), ("close-group-mixed", "Billing"), ("close-art", "Pages"),
                                                ("close-manual-own", "mine"), ("close-own-project", "Acme"), ("close-other", "Studio"),
                                                ("close-missing", "Nope"))}
    rest = {"rename": TT(op="rename", tab="Web", name="W"), "move": TT(op="move", id="%1", tab="Mine"), "remove": TT(op="remove", id="%1", tab="Mine")}
    bw.pcop_scope([lab5, lab4] + list(g.values()) + list(cl.values()) + list(rest.values()))
g.update(cl, **rest)
okg = lambda k: not g[k].get("invalid")
for k in ("group-own", "group-fresh-labelled", "group-show-own", "proj-worktree", "close-group-own"):
    check(f"project copilot tab {k}: allowed", okg(k), g[k].get("invalid"))
check("a group tab keeps its op, kind, rule and name", g["group-own"]["op"] == "create" and g["group-own"]["kind"] == "group"
      and g["group-own"]["rule"] == "Acme Billing" and g["group-own"]["name"] == "Billing", g["group-own"])
check("switch to a group tab of its own sessions stays a show of that group", g["group-show-own"]["op"] == "show" and g["group-show-own"]["kind"] == "group")
for k in ("group-mixed", "group-steal", "group-ungrouped", "proj-other", "proj-parent", "proj-sibling", "manual-own", "manual-mixed", "close-manual-own",
          "close-group-mixed", "close-art", "close-own-project", "close-other", "close-missing", "rename", "move", "remove"):
    check(f"project copilot tab {k}: refused", "outside this project copilot" in str(g[k].get("invalid")), g[k])
check("a group shared with another project: the refusal names the session", "%4" in g["group-mixed"]["invalid"] or "%3" in g["group-mixed"]["invalid"], g["group-mixed"]["invalid"])
check("a label card for another project's session doesn't count", lab4.get("invalid") and "no session carries" in g["group-steal"]["invalid"], g["group-steal"])
with bw.cop_in(A):
    snap = bw.cop_snapshot("", [], tabs=[{"name": "Web", "kind": "group", "rule": "Acme Web", "ids": ["%2"]},
                                         {"name": "Infra", "kind": "group", "rule": "Infra", "ids": ["%4"]}])
# tabs the owner put together ("What fills this tab…", kind "rules", 2026-12-23): theirs by name only, while they take in no foreign session
GRP.update({"%5": "Acme Web", "%2": "Acme Web", "%3": "Infra"})
FILL = lambda name, inn, out=(), pins=(), ids=(): {"name": name, "kind": "rules", "fill": {"in": [list(r) for r in inn], "out": [list(r) for r in out], "pins": list(pins)}, "ids": list(ids)}
AC, AW = ("project", "~/Projects/Acme"), ("group", "Acme Web")
with bw.cop_in(A):
    rs = bw.cop_snapshot("", [], tabs=[FILL("App", [AC], [AW]), FILL("Mix", [AC, ("group", "Infra")]), FILL("Pin", [AC], [], ["%3"]), FILL("Held", [AC], [], [], ["%1", "%3"]),
                                       FILL("Less", [("project", "~/Projects")], [("group", "Infra"), ("group", "Billing"), ("project", "~/Projects/Studio")]), FILL("Far", [("group", "Infra")])])
    f = {n: TT(op="show", tab=n) for n in ("App", "Mix", "Pin", "Held")}
    f["made"], f["close"] = TT(op="create", kind="rules", rule="~/Projects/Studio", name="Sly"), TT(op="close", tab="App")
    fo = {n: bw.cop_card({"do": "open", "kind": "web", "target": "https://example.com/x", "title": "x", "tab": n}, live) for n in ("App", "Mix")}
    bw.pcop_scope(list(f.values()) + list(fo.values()))
check("a tab with several rules, all its sessions this project's: shown, by its name", not f["App"].get("invalid") and (f["App"]["kind"], f["App"]["rule"], f["App"]["tab"]) == ("rules", "", "App"), f["App"])
for n in ("Mix", "Pin", "Held"):
    check(f"…one that takes in, pins or holds another project's session ({n}): refused, naming it", "%3" in str(f[n].get("invalid")), f[n])
check("a copilot can't make one, nor close one", f["made"].get("invalid") and f["close"].get("invalid"), [f["made"], f["close"]])
check("an open card into it: by its name; into the mixed one: refused", not fo["App"].get("invalid") and (fo["App"]["ptabk"], fo["App"]["ptabn"]) == ("rules", "App") and "%3" in str(fo["Mix"].get("invalid")), fo)
check("the snapshot says what fills it, and leaves out a tab of others only", "App: fills itself from project ~/Projects/Acme, without group Acme Web" in rs.replace("App:  ", "App: ") and "Far:" not in rs, [l for l in rs.splitlines() if "fills itself" in l])
check("what a fill takes in: include, leave out, pin", bw.pcop_tab_members("rules", "", {"rule": "~/Projects/Acme", "sessions": [], "key": "x"}, {"%1": {"cwd": "~/Projects/Acme"}, "%2": {"cwd": "~/Projects/Acme"}, "%3": {"cwd": "~/x"}}, (),
      bw.tab_fill(FILL("x", [AC], [AW], ["%3"])))[0] == ["%1", "%3"])
check("a broken fill takes in nothing", bw.tab_fill({"fill": {"in": [["x"], 3, ["odd", "y"]], "out": None, "pins": None}}) == {"in": [], "out": [], "pins": []})
GRP.pop("%5"); GRP["%3"] = "Billing"
# open cards with an explicit tab (2026-12-18: three Website pages opened in the AlterLab tab): the named tab wins when
# pcop_tab would let it switch there; anything else refused with a reason, never redirected
GRP.update({"%5": "Acme Web", "%3": "Infra"})
W = lambda tab=None, **k: bw.cop_card({"do": "open", "kind": "web", "target": "https://example.com/x", "title": "x", **({"tab": tab} if tab else {}), **k}, live)
with bw.cop_in(A):
    bw.cop_snapshot("", [], tabs=[{"name": "Website", "kind": "group", "rule": "Acme Web", "ids": ["%2", "%5"]},
                                  {"name": "Billing", "kind": "group", "rule": "Billing", "ids": ["%1", "%4"]},
                                  {"name": "Mine", "kind": "manual", "ids": ["%1", "%5"]},
                                  {"name": "Acme", "kind": "project", "rule": "~/Projects/Acme", "ids": ["%1", "%2", "%5"]},
                                  {"name": "Studio", "kind": "project", "rule": "~/Projects/Studio", "ids": ["%3"]}])
    o = {"group": W("Website"), "group-lc": W("website"), "own": W("Acme"), "none": W(),
         "foreign-proj": W("Studio"), "foreign-group": W("Billing"), "manual": W("Mine"),
         "group-new": W("Acme Billing"), "group-new-mixed": W("Infra"), "sess": bw.cop_card({"do": "open", "id": "%2", "tab": "Website"}, live)}
    bw.pcop_scope(list(o.values()))
oko = lambda k: not o[k].get("invalid")
check("open card, its own group tab: into that group tab", oko("group") and (o["group"]["ptab"], o["group"]["ptabk"], o["group"]["ptabn"]) == ("Acme Web", "group", "Website"), o["group"])
check("open card, its own group tab named in another case: same tab", oko("group-lc") and o["group-lc"]["ptabn"] == "Website", o["group-lc"])
check("open card, its own session into its group tab", oko("sess") and o["sess"]["ptabk"] == "group" and o["sess"]["ptab"] == "Acme Web", o["sess"])
check("open card, its project tab: into its project tab", oko("own") and (o["own"]["ptab"], o["own"]["ptabk"]) == ("~/Projects/Acme", "project"), o["own"])
check("open card, no tab: the tab on screen, as before", oko("none") and "ptab" not in o["none"], o["none"])
for k in ("foreign-proj", "foreign-group", "manual", "group-new-mixed"):
    check(f"open card, {k}: refused with a reason, nothing pinned", str(o[k].get("invalid", "")).startswith("outside this project copilot: tab ")
          and "ptab" not in o[k], o[k])
check("open card into a group tab not made yet: made when only its sessions carry the group", oko("group-new")
      and (o["group-new"]["ptab"], o["group-new"]["ptabk"]) == ("Acme Billing", "group"), o["group-new"])
check("a group of that name holding another project's session: the refusal names it", "group Infra also holds sessions outside" in o["group-new-mixed"]["invalid"] and "%3" in o["group-new-mixed"]["invalid"], o["group-new-mixed"]["invalid"])
check("a foreign group tab: the refusal names the session", "%4" in o["foreign-group"]["invalid"], o["foreign-group"]["invalid"])
mo = [W("Studio")]
bw.pcop_scope(mo)
check("main copilot: an open card's tab untouched", not mo[0].get("invalid") and mo[0]["tab"] == "Studio" and "ptab" not in mo[0], mo[0])
GRP.pop("%5"); GRP["%3"] = "Billing"
check("its snapshot shows a group tab of its own sessions, not another project's", "Web:" in snap and "Infra:" not in snap, snap)
GRP.clear()
bw.meta_load = lambda *a, **k: {"panes": {}}

# ── 5. approvals routed through the main copilot's rules ──
bw.auto_settings({"classes": {"status": True, "steer": True}})
FAKE = {"acts": []}


def fake_turn(msg, focus, tiles, emit, tabs=None, images=(), standing="", since=""):
    acts = bw.pcop_scope([bw.cop_card(a, {s.id: s for s in sess()}) for a in FAKE["acts"]])
    bw.cop_log(ev="turn", msg=msg, actions=acts)
    emit({"t": "done", "actions": acts, "text": "ok"})


bw.cop_turn = fake_turn
bw.cop_cost = lambda: 0.0
bw.aa_annotate = lambda pend, emit=None, classify=None, wake=0: [c.__setitem__("aa", {"decision": "ask"}) for c in pend]
STATE["%1"] = "idle"
FAKE["acts"] = [{"do": "send", "to": "%1", "text": "status?", "why": "check"},
                {"do": "send", "to": "%1", "text": "now deploy it to production", "why": "ship"},
                {"do": "send", "to": "%1", "text": "merge the PR into main", "why": "land"},
                {"do": "send", "to": "%1", "text": "delete the old logs folder", "why": "tidy"},
                {"do": "send", "to": "%1", "text": "rotate the api key in .env", "why": "sec"}]
with bw.cop_in(A):
    bw._auto_wake([{"t": NOW, "kind": "move", "id": "%1", "cop": A["key"], "said": "done", "skey": None}])
w = bw.auto_feed()["wakes"][-1]
st_ = [c.get("auto") for c in w["actions"]]
check("the wake is recorded as the project copilot's", w.get("cop") == A["key"])
check("a standing approval (status question) runs by itself", st_[0] == "queued", st_)
check("deploy / production: always reaches the owner", st_[1] == "needs you" and "mentions" in w["actions"][1].get("why_not", ""), w["actions"][1])
check("merge to main: always reaches the owner", st_[2] == "needs you", w["actions"][2])
check("deletion: always reaches the owner", st_[3] == "needs you", w["actions"][3])
check("secrets: always reaches the owner", st_[4] == "needs you", w["actions"][4])
ss = sess()
dec = bw._decisions_build(ss, time.time() + 1)
mine = [it for it in dec["items"] if it.get("kind") == "approval" and it.get("pcop") == A["key"]]
check("cards the rules don't cover wait in the owner's tray, tagged with the project",
      len(mine) == 4 and all(it.get("proj") == "~/Projects/Acme" for it in mine), [(it.get("what"), it.get("pcop")) for it in dec["items"]])
check("the standing-approved card isn't in the tray", not any("status?" in str(it.get("card", {}).get("text")) for it in mine))
asks = [it for it in dec["items"] if it["kind"] == "session"]
check("a project session's own prompt is tagged with its project in the tray", any(it.get("pcop") == S["key"] for it in asks), asks)
# its own-tab card goes the same way: through the main copilot's rules to the tray, tagged; a page runs it
FAKE["acts"] = [{"do": "tab", "op": "show", "kind": "project", "rule": "~/Projects/Acme", "why": "bring up the tab"},
                {"do": "tab", "op": "close", "tab": "Acme", "why": "tidy"}]
with bw.cop_in(A):
    bw._auto_wake([{"t": NOW + 1, "kind": "move", "id": "%1", "cop": A["key"], "said": "done", "skey": None}])
w = bw.auto_feed()["wakes"][-1]
check("own-tab card from a wake: valid, routed by the approval rules (asks here)", not w["actions"][0].get("invalid")
      and w["actions"][0].get("auto") == "needs you" and w["actions"][0].get("pcop") == A["key"], w["actions"][0])
check("close card from a wake: refused, never reaches the tray", "outside this project copilot" in str(w["actions"][1].get("invalid")))
dec = bw._decisions_build(sess(), time.time() + 2)
check("own-tab card waits in the tray tagged with the project",
      any(it.get("card", {}).get("do") == "tab" and it.get("pcop") == A["key"] for it in dec["items"]),
      [(it.get("what"), it.get("pcop")) for it in dec["items"]])
check("the refused close card isn't in the tray", not any(it.get("card", {}).get("op") == "close" for it in dec["items"]))
# the hard rules, for every route the main copilot could approve by (classifier, learned class)
k = bw.cop_card({"do": "key", "to": "%3", "key": "1", "why": "yes"}, {s.id: s for s in sess()})
with bw.cop_in(S):
    bw.pcop_scope([k])
check("a permission prompt key from a project copilot always asks (classifier route)", (bw.aa_hard(k, bw.find("%3"), {}, "%3") or ("",))[0] == "permission prompt")
check("... and can't run as a learned approval", bw.learn_block(k, bw.find("%3"), {}, "%3").startswith(("always asks", "never learned")))
for txt, cat in (("now deploy it to production", "deploy"), ("cut the release v2", "release"), ("force-push the branch", "force-push")):
    c = bw.cop_card({"do": "send", "to": "%1", "text": txt}, {s.id: s for s in sess()})
    with bw.cop_in(A):
        bw.pcop_scope([c])
    check(f"a project card to {cat}: learned approvals can't take it", bw.learn_block(c, bw.find("%1"), {}, "%1") != "", txt)

# ── 6. messaging ──
bw._auto_q[:] = []
with bw.cop_in(None):
    n = bw.pcop_apply('```baton-action\n{"do": "copilot", "op": "message", "to": "~/Projects/Acme", "text": "hold the release"}\n```')
check("main → project: queued for that copilot", n and "queued" in n[0] and bw._auto_q[-1]["cop"] == A["key"] and bw._auto_q[-1]["kind"] == "msg", n)
with bw.cop_in(A):
    n = bw.pcop_apply('```baton-action\n{"do": "copilot", "op": "message", "to": "main", "text": "infra fix needed first"}\n```', hop=1)
check("project → main: queued for main, one hop further", bw._auto_q[-1]["cop"] == "" and bw._auto_q[-1]["hop"] == 2 and bw._auto_q[-1]["from"] == "Acme", bw._auto_q[-1])
_, lines = bw.auto_lines([dict(bw._auto_q[-1])], bw.auto_settings())
check("a message reads as another copilot's, not the user's", "MESSAGE from the Acme copilot (hop 2" in lines[0] and "not the user" in lines[0], lines)
with bw.cop_in(A):
    n = bw.pcop_apply('```baton-action\n{"do": "copilot", "op": "message", "to": "main", "text": "again"}\n```', hop=3)
check("ping-pong stops after a few hops", "not delivered" in n[0], n)
with bw.cop_in(A):
    n = bw.pcop_apply('```baton-action\n{"do": "copilot", "op": "open", "project": "~/Projects/Other"}\n```')
check("a project copilot can't open copilots", "failed" in n[0] and not bw.pcop_get("~/Projects/Other"), n)
with bw.cop_in(None):
    n = bw.pcop_apply('```baton-action\n{"do": "copilot", "op": "open", "project": "~/Projects/Other", "name": "Other"}\n```')
check("the main copilot opens one by a block", bw.pcop_get("~/Projects/Other") is not None, n)
with bw.cop_in(None):
    out = [bw.pcop_apply('```baton-action\n{"do": "copilot", "op": "message", "to": "Other", "text": "hi %d"}\n```' % i) for i in range(8)]
check(f"at most {bw.PCOP_MSG_HOUR} messages an hour to one copilot", sum("queued" in o[0] for o in out) == bw.PCOP_MSG_HOUR, out)
bw.pcop_close("Other")

# ── 6b. message delivery is never silent (owner, 2026-12-18: three AlterLab-copilot messages sat unseen 06:07-08:00) ──
bw._auto_q[:] = []
st = dict(bw.auto_settings(), quiet_from="00:00", quiet_to="23:59")   # quiet hours, all day
with bw.cop_in(A):
    n = bw.pcop_apply('```baton-action\n{"do": "copilot", "op": "message", "to": "main", "text": "make group tabs please"}\n```')
mid = bw._auto_q[-1]["task"]
rec = lambda i: next((m for m in bw.auto_feed().get("msgs", []) if m["id"] == i), {})
check("a sent message gets a delivery record: queued", rec(mid).get("status") == "queued" and rec(mid).get("from_key") == A["key"], rec(mid))
check("the sender's note names the message", mid in n[0], n)
due, why = bw.auto_next(list(bw._auto_q), st, NOW + 3600)
check("quiet hours never hold a copilot's message", due is not None and why != "quiet hours", (due, why))
due2, why2 = bw.auto_next([{"t": NOW, "kind": "move", "id": "%4"}], st, NOW + 3600)
check("...but still hold an ordinary update", why2 == "quiet hours", why2)
bw.pcop_mdone([dict(bw._auto_q[-1])])
check("a wake that carried it marks it delivered", rec(mid).get("status") == "delivered", rec(mid))
with bw.cop_in(A):
    snap = bw.cop_snapshot("", [], tabs=None)
check("the sender's next snapshot says it was delivered", "COPILOT MESSAGES" in snap and f"delivered: your" in snap and mid in snap, snap[-600:])
with bw.cop_in(A):
    snap = bw.cop_snapshot("", [], tabs=None)
check("...once", mid not in snap)
bw.pcop_mdone([{"kind": "msg", "task": mid}], "boom")
check("a delivered message never goes back to queued", (bw.pcop_mrec(mid, status="queued") or rec(mid)).get("status") != "queued")
# a wake turn that fails: the message failed, visibly
with bw.cop_in(A):
    bw.pcop_apply('```baton-action\n{"do": "copilot", "op": "message", "to": "main", "text": "second"}\n```')
m2 = bw._auto_q[-1]["task"]
bw.pcop_mdone([dict(bw._auto_q[-1])], "rate limited")
check("the receiving turn failed: the message failed with why", rec(m2).get("status") == "failed" and "rate limited" in rec(m2).get("why", ""), rec(m2))
with bw.cop_in(A):
    snap = bw.cop_snapshot("", [], tabs=None)
check("the sender's next snapshot says FAILED and that it did not arrive", "FAILED" in snap and m2 in snap and "did NOT arrive" in snap, snap[-600:])
# a message that can't be delivered fails at once
bw._auto_q[:] = []
real_settings = bw.auto_settings
bw.auto_settings = lambda *a, **k: dict(real_settings(), paused=True)
with bw.cop_in(A):
    n = bw.pcop_apply('```baton-action\n{"do": "copilot", "op": "message", "to": "main", "text": "third"}\n```')
check("automatic updates paused: the message is refused at once, with why", "failed" in n[0] and "paused" in n[0] and not bw._auto_q, n)
bw.auto_settings = real_settings
# queued, then updates turned off (or the daily cap): the loop fails it and takes it out of the queue
with bw.cop_in(A):
    bw.pcop_apply('```baton-action\n{"do": "copilot", "op": "message", "to": "main", "text": "fourth"}\n```')
m4 = bw._auto_q[-1]["task"]
bw.pcop_mcheck(dict(bw.auto_settings(), wake=False), NOW)
check("queued when updates go off: failed, out of the queue", rec(m4).get("status") == "failed" and "off" in rec(m4).get("why", "")
      and not any(e.get("task") == m4 for e in bw._auto_q), rec(m4))
# lost in a restart
bw.pcop_mrec("deadbeef", t=bw._PCOP_BOOT - 60, from_key=A["key"], to_key="", to="the main copilot", text="old", status="queued")
bw.pcop_mcheck.booted = False
bw.pcop_mcheck(bw.auto_settings(), NOW)
check("queued before a restart and gone from the queue: failed", rec("deadbeef").get("status") == "failed" and "restarted" in rec("deadbeef").get("why", ""), rec("deadbeef"))
# a full queue never drops a message
bw._auto_q[:] = [{"t": NOW, "kind": "msg", "id": "", "task": "keepme00", "cop": ""}] + [{"t": NOW + i, "kind": "move", "id": "%4"} for i in range(60)]
bw.auto_q_trim()
check("a full queue drops old events, never a message", len(bw._auto_q) == 50 and bw._auto_q[0]["task"] == "keepme00")
# a user turn that folds the message in delivers it
bw._auto_q[:] = []
with bw.cop_in(A):
    bw.pcop_apply('```baton-action\n{"do": "copilot", "op": "message", "to": "main", "text": "fifth"}\n```')
m5 = bw._auto_q[-1]["task"]
with bw.cop_in(None):
    bw.auto_since()
    check("folded into the receiver's user turn: on its way until that turn ends", rec(m5).get("status") == "queued", rec(m5))
    bw.auto_since_done()
check("folded into the receiver's user turn: delivered", rec(m5).get("status") == "delivered", rec(m5))
check("the page gets the records with the auto feed", isinstance(bw.auto_feed().get("msgs"), list))
bw._auto_q[:] = []

# ── 6c. a message arrives whole (live 2026-12-19 17:36: d40c6bfc, ~2,400 chars, arrived cut at 1,500 as 'delivered') ──
import random
rnd = random.Random(7)
words = lambda n: " ".join("".join(rnd.choice("abcdefghij") for _ in range(rnd.randint(2, 9))) for _ in range(n))


def send_whole(n_chars, who=A):
    body = (words(n_chars // 3) + " ")[:n_chars].strip()
    bw._auto_q[:] = []
    bw._pcop_msgs[:] = []
    with bw.cop_in(who):
        note = bw.pcop_apply('```baton-action\n' + json.dumps({"do": "copilot", "op": "message", "to": "main", "text": body}) + '\n```')
    evs = [dict(e) for e in bw._auto_q]
    _, lines = bw.auto_lines([dict(e) for e in evs], bw.auto_settings())
    got = " ".join(l.split('): "', 1)[1][:-1] for l in lines)    # the bodies, as the receiving copilot reads them
    bw.pcop_mdone(evs)
    with bw.cop_in(who):
        snap = bw.cop_snapshot("", [], tabs=None)
    return body, note, evs, lines, got, snap


body, note, evs, lines, got, snap = send_whole(2400)
check("a 2,400-char message: one wake line carrying all of it", len(lines) == 1 and got == body and len(body) == 2400, (len(got), lines[0][-80:]))
check("... its status: plainly delivered, no cut", "delivered: your" in snap and evs[0]["mid"] in snap and "cut at" not in snap, snap[-400:])
check("... the snapshot doesn't carry the body", body[100:300] not in snap)
body, note, evs, lines, got, snap = send_whole(10000)
check("a 10,000-char message: ordered parts 1/2, 2/2 in one wake", [l.split(", part ")[1].split(";")[0] for l in lines] == ["1/2", "2/2"]
      and "in 2 ordered parts" in note[0], [l[:90] for l in lines])
check("... that join back into the whole text", got == body, (len(got), len(body)))
check("... and every part fits one wake line", all(len(e["text"]) <= bw.PCOP_MSG_MAX for e in evs))
check("... its status says delivered whole, in parts", "whole: 10000 chars in 2 ordered parts" in snap and "cut at" not in snap, snap[-400:])
check("... the page record says so", next(m for m in bw.auto_feed()["msgs"] if m["id"] == evs[0]["mid"]).get("got") == 2)
max_, parts_ = bw.PCOP_MSG_MAX, bw.PCOP_MSG_PARTS
bw.PCOP_MSG_MAX, bw.PCOP_MSG_PARTS = 1000, 2                    # force a cut: at most 2,000 chars
body, note, evs, lines, got, snap = send_whole(5000)
bw.PCOP_MSG_MAX, bw.PCOP_MSG_PARTS = max_, parts_
check("a forced cut: the sender's note says CUT at once", "CUT at 2000 of 5000 chars" in note[0], note)
check("... what arrives is the start of it", body.startswith(got) and len(got) <= 2000 and len(lines) == 2, len(got))
check("... and COPILOT MESSAGES says 'delivered, cut at N of M chars', not plain 'delivered'",
      "delivered, cut at 2000 of 5000 chars" in snap and "- delivered: your" not in snap, snap[-500:])
bw._auto_q[:] = []
bw._pcop_msgs[:] = []
with bw.cop_in(A):
    bw.pcop_apply('```baton-action\n{"do": "copilot", "op": "message", "to": "main", "text": "%s"}\n```' % words(3000)[:12000])
mp = bw._auto_q[-1]["mid"]
bw.pcop_mdone([dict(bw._auto_q[0])])                           # only part 1 of 2 reached a turn
with bw.cop_in(A):
    snap = bw.cop_snapshot("", [], tabs=None)
check("parts that never arrived are reported", f"only 1 of 2 parts: your" in snap and mp in snap, snap[-400:])
bw.pcop_mcheck(dict(bw.auto_settings(), wake=False), NOW)
check("a multi-part message that can't go fails as one record", sum(1 for m in bw.auto_feed()["msgs"] if m["id"] == mp) == 1 and not bw._auto_q)
bw._auto_q[:] = []
bw._pcop_msgs[:] = []

# ── 6d. project copilots message each other (live 2026-12-22 04:57 and 09:18: alterlab and tokenbaton copilots' messages
#        to each other were refused in code, with no record: never delivered, never FAILED) ──
def say(who, to, text="hello", hop=0, raw=None):
    """one message block from a copilot: (note, its record, the events it queued)"""
    n0 = len(bw._auto_q)
    with bw.cop_in(who):
        note = bw.pcop_apply("```baton-action\n" + (raw or json.dumps({"do": "copilot", "op": "message", "to": to, "text": text})) + "\n```", hop)
    return note[0], rec(note[0].split()[1]), bw._auto_q[n0:]


def snap_of(who):
    with bw.cop_in(who):
        return bw.cop_snapshot("", [], tabs=None)


for to in (S["key"], "Studio", "studio", "the Studio copilot", "~/Projects/Studio", S["key"].upper()):
    bw._pcop_msgs[:] = []
    note, r, evs = say(A, to)
    check(f"project → project by {to!r}: queued for it", "queued" in note and len(evs) == 1 and evs[0]["cop"] == S["key"]
          and evs[0]["from_key"] == A["key"] and r.get("to_key") == S["key"] and r.get("status") == "queued", (note, r))
due, why = bw.auto_next(evs, dict(bw.auto_settings(), quiet_from="00:00", quiet_to="23:59"), time.time() + 60)
check("... quiet hours don't hold it", due is not None and why != "quiet hours", why)
_, lines = bw.auto_lines([dict(evs[0])], bw.auto_settings())
check("... the wake line names the sender and the key to answer", f"MESSAGE from the Acme copilot (hop 1, key {A['key']};" in lines[0], lines)
bw.pcop_mdone([dict(e) for e in bw._auto_q])
sn = snap_of(A)
check("... its sender's snapshot says delivered", r["id"] in sn and "- delivered: your" in sn, sn[-400:])
check("... and lists who it can message, not itself", f"OTHER COPILOTS (message one by key or name): main, Studio ({S['key']})" in sn, sn[-400:])
check("... the receiver isn't told about it as its own", r["id"] not in snap_of(S))
bw._auto_q[:] = []
note, r, evs = say(S, "acme", hop=1)
check("and back, one hop further", evs and evs[0]["cop"] == A["key"] and evs[0]["hop"] == 2, note)
bw._auto_q[:] = []
bw.pcop_mdone(evs)
for name, args, want in (
        ("an unknown target", (A, "Nowhere"), "no open project copilot 'Nowhere'"),
        ("itself", (A, "Acme"), "can't message itself"),
        ("the hop limit", (A, "Studio", "again", bw.PCOP_HOPS), "messages in a row"),
        ("main to an unknown target", (None, "Nowhere"), "no open project copilot"),
        ("main to itself", (None, "main"), "can't message itself"),
        ("main with no target", (None, ""), "no recipient"),
        ("an empty message", (A, "Studio", ""), "empty message"),
        ("a broken JSON block", (A, "", "", 0, '{"do": "copilot", "op": "message", "to": "Studio", "text": "a "b" c"}'), "not valid JSON")):
    note, r, evs = say(*args)
    sn = snap_of(args[0])
    check(f"{name}: refused with a FAILED record and why, and nothing queued",
          "failed: " in note and want in note and r.get("status") == "failed" and want in r.get("why", "") and not evs, (note, r))
    check("... and its sender's snapshot says FAILED", f"message {r.get('id')} to" in sn and "- FAILED: your" in sn, sn[-400:])
bw._pcop_msgs[:] = []
out = [say(A, "Studio", f"n{i}") for i in range(bw.PCOP_MSG_HOUR + 1)]
check("the hourly cap holds between project copilots, visibly", [o[1]["status"] for o in out] == ["queued"] * bw.PCOP_MSG_HOUR + ["failed"], out[-1])
bw._auto_q[:] = []
bw._pcop_msgs[:] = []
T1 = bw.pcop_open("~/Projects/Other", "Studio")                 # two copilots with one name
note, r, evs = say(A, "studio")
check("a name two copilots carry: refused, naming both keys", not evs and S["key"] in r["why"] and T1["key"] in r["why"], r)
note, r, evs = say(A, T1["key"])
check("... its key still works", evs and evs[0]["cop"] == T1["key"], note)
bw.pcop_close(T1["key"])
check("its copilot closes before it goes out: failed, not handed to main", rec(r["id"])["status"] == "failed" and "closed" in rec(r["id"])["why"] and not bw._auto_q, rec(r["id"]))
note, r, evs = say(A, "Studio", "still on its way")
for i in range(bw.PCOP_MSG_KEEP + 5):
    bw.pcop_mrec(f"told{i:04d}", t=NOW, from_key="", to_key="", to="x", text="", status="delivered", told="delivered")
check("many later messages don't push out a record still on its way", rec(r["id"]).get("from_key") == A["key"])
bw.pcop_mdone(evs)
snap_of(A)
bw.pcop_mrec("told9999", t=NOW, from_key="", to="x", text="", status="delivered", told="delivered")
check("... it goes once its sender has heard", not rec(r["id"]) and len(bw.auto_feed()["msgs"]) <= 2 * bw.PCOP_MSG_KEEP, len(bw.auto_feed()["msgs"]))
bw._auto_q[:] = []
bw._pcop_msgs[:] = []

# ── 7. ids never collide ──
with bw.cop_in(A):
    q = bw.cop_ask({"do": "ask", "id": "q1", "title": "Free the disk?", "options": ["Yes", "No"]}, {})[0]
    tid = bw.pcop_id("k1")
check("a project copilot's question and tracker ids carry its prefix", q["q"].endswith("-q1") and q["q"] != "q1" and tid.endswith("-k1") and len(q["q"]) <= 20)
check("main's ids are unchanged", bw.pcop_id("k1") == "k1")

# ── 8. memory: each project copilot its own; main's shared rules read-only; the one-off move ──
bw.mem_write("owner-prefers-small-prs", "feedback", "Small PRs.\nWhy: review.\nHow to apply: always.", "small PRs everywhere", d=bw.COP_MEM)
bw.mem_write("anti-slop-ui", "feedback", "No gradients.", "anti-slop UI rules", d=bw.COP_MEM)
bw.mem_write("acme-release-train", "project", "Releases on Tuesdays.", "Acme releases Tuesday", d=bw.COP_MEM)
bw.mem_write("acme-staging", "reference", "Staging at x.", "Acme staging", d=bw.COP_MEM)
bw.mem_write("studio-renders", "project", "Renders on Legion.", "Studio renders", d=bw.COP_MEM)
bw.mem_write("ad-campaign", "project", "Notes about ~/Projects/Acme ads.", "ads", d=bw.COP_MEM)
with bw.cop_in(A):
    n = bw.mem_apply('```baton-action\n{"do": "remember", "name": "acme-web-port", "type": "reference", "text": "web runs on 3000"}\n```')
check("remember in a project copilot writes its own memory",
      os.path.exists(os.path.join(bw.COP_DIR, "p", A["key"], "memory", "acme-web-port.md"))
      and not os.path.exists(os.path.join(bw.COP_MEM, "acme-web-port.md")), n)
with bw.cop_in(A):
    ctxt = bw.mem_context_scoped("what about the release train")
check("project memory context: its own memory first", ctxt.startswith("COPILOT MEMORY for Acme") and "acme-web-port" in ctxt, ctxt[:300])
check("project memory context: main's shared rules, read-only", "MAIN COPILOT MEMORY" in ctxt and "anti-slop-ui" in ctxt and "read-only" in ctxt)
check("project memory context: another project's memories left out", "studio-renders" not in ctxt, ctxt)
with bw.cop_in(A):
    bw.mem_apply('```baton-action\n{"do": "forget", "name": "anti-slop-ui"}\n```')
check("a project copilot can't forget a main memory", os.path.exists(os.path.join(bw.COP_MEM, "anti-slop-ui.md")))
cand = [m["name"] for m in bw.mem_migrate_candidates(A)]
check("move offer: the project's memories by name prefix or folder", set(cand) == {"acme-release-train", "acme-staging", "ad-campaign"}, cand)
check("move offer: shared and other projects' memories stay", "anti-slop-ui" not in cand and "studio-renders" not in cand)
check("nothing moves without the owner's approval", os.path.exists(os.path.join(bw.COP_MEM, "acme-staging.md")))
moved = bw.mem_migrate(A, ["acme-release-train", "acme-staging"])
check("an approved move moves exactly the listed memories", sorted(moved) == ["acme-release-train", "acme-staging"]
      and not os.path.exists(os.path.join(bw.COP_MEM, "acme-staging.md"))
      and os.path.exists(os.path.join(bw.COP_DIR, "p", A["key"], "memory", "acme-staging.md"))
      and os.path.exists(os.path.join(bw.COP_MEM, "ad-campaign.md")), moved)
check("the move is logged and remembered on the copilot", bw.pcop_get(A["key"]).get("migrated", {}).get("names") == moved)
check("main's memory index no longer lists moved ones", "acme-staging" not in open(os.path.join(bw.COP_MEM, "MEMORY.md")).read())

# ── 9. the switcher's data rides on the body ──
t0 = time.perf_counter()
for _ in range(200):
    pub = bw.pcop_public()
dt = (time.perf_counter() - t0) / 200 * 1000
check("pcop_public lists open copilots", [p["key"] for p in pub] == [A["key"], S["key"]] and all("busy" in p and "last" in p for p in pub), pub)
check(f"pcop_public is cheap ({dt:.3f} ms)", dt < 1.0)

# ── 10. the picker lists every project folder, and a folder with no sessions opens cleanly ──
os.makedirs(os.path.join(PROJ, "Closed", "src"), exist_ok=True)       # no session runs in it, no tab for it
os.makedirs(os.path.join(PROJ, ".hidden"), exist_ok=True)
for d in ("Closed-wt/lane", "Closed-wt-lane2", "wt-cutover", "Twitter", "worktrees", "Acme-worktrees"):
    os.makedirs(os.path.join(PROJ, d), exist_ok=True)
open(os.path.join(PROJ, "notes.txt"), "w").close()
for k, d in enumerate(("Twitter", "Other", "Acme-wt", "Closed")):       # Closed newest, then Other, Twitter
    os.utime(os.path.join(PROJ, d), (NOW - 1000 + k * 100,) * 2)
pf = bw.pcop_folders()
names = [f["name"] for f in pf["folders"]]
check("picker list: the root is ~/Projects", pf["root"] == "~/Projects", pf["root"])
check("picker list: a folder with no sessions is listed", "Closed" in names and pf["folders"][names.index("Closed")]["rule"] == "~/Projects/Closed", names)
check("picker list: folders with an open copilot, -wt worktrees, hidden folders and files left out",
      not {"Acme", "Studio", "Acme-wt", "Closed-wt", "Closed-wt-lane2", "wt-cutover", "worktrees", "Acme-worktrees", ".hidden", "notes.txt"} & set(names), names)
check("picker list: newest first (a name merely containing wt kept)", names == ["Closed", "Other", "Twitter"], names)
check("picker list: top level only", not any("/" in n for n in names), names)
seen = []
_ls = bw.os.listdir
bw.os.listdir = lambda *a: seen.append(a) or _ls(*a)
bw.pcop_folders()
bw.os.listdir = _ls
check("picker list: one directory listing, nothing read inside the folders", not seen, seen)
C = bw.pcop_open("~/Projects/Closed", "Closed")
check("a folder with no sessions opens a copilot", C["rule"] == "~/Projects/Closed" and bw.pcop_get("closed")["key"] == C["key"], C)
check("... and the picker list no longer offers it", "Closed" not in [f["name"] for f in bw.pcop_folders()["folders"]])
check("its status: no sessions", ": 0 sessions, 0 working, 0 need you" in bw.pcop_status(C), bw.pcop_status(C))
with bw.cop_in(C):
    snap = bw.cop_snapshot("", [], tabs=[])
check("its snapshot: no session lines, says whose it is", "[project copilot Closed: only ~/Projects/Closed]" in snap and not any(f"- %{i} " in snap for i in range(1, 6)), snap[:400])
with bw.cop_in(C):
    bw.mem_apply('```baton-action\n{"do": "remember", "name": "closed-ports", "type": "reference", "text": "Closed runs on 4000"}\n```')
    ctxt = bw.mem_context_scoped("ports")
check("its memory works: remember writes its own, the context reads it and main's shared rules",
      os.path.exists(os.path.join(bw.COP_DIR, "p", C["key"], "memory", "closed-ports.md"))
      and ctxt.startswith("COPILOT MEMORY for Closed") and "closed-ports" in ctxt and "MAIN COPILOT MEMORY" in ctxt, ctxt[:300])
for k in range(300):
    os.makedirs(os.path.join(PROJ, f"bulk{k:03d}"), exist_ok=True)
t0 = time.perf_counter()
for _ in range(20):
    pf = bw.pcop_folders()
dt = (time.perf_counter() - t0) / 20 * 1000
check(f"picker list over 300 folders is fast ({dt:.2f} ms)", len(pf["folders"]) >= 300 and dt < 20)
bw.pcop_close(C["key"])

print(f"\n{nchecks} checks, {fails} failed" + (" · all passed" if not fails else ""))
sys.exit(1 if fails else 0)
