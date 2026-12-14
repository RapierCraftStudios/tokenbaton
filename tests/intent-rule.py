#!/usr/bin/env python3
"""auto mode's risky words (deploy, release, production, deleting data, secrets, and the learned/standing-class word list)
   hold a card only when it asks the session to do the thing; not when the word is watched/verified/reported on, ruled
   out, or merely mentioned (owner, 2026-12-12). python3 tests/intent-rule.py [copilot log.jsonl]
   With a log: every card the old word rules held and these don't is printed, for reading."""
import importlib.machinery, importlib.util, json, os, re, sys, tempfile

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-intent-test-")
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


def held(card):
    """the first rule or word list that holds this card's text (hard rules, then the learned/standing word lists)"""
    txt = bw.aa_text(card)
    for cat, rx in bw.AA_RULES:
        m = rx.search(txt)
        if m:
            return f"{cat}: {m.group(0)}"
    for name, rx in (("AUTO_RISKY", bw.AUTO_RISKY), ("LEARN_RISK", bw.LEARN_RISK)):
        m = rx.search(txt)
        if m:
            return f"{name}: {m.group(0)}"
    return ""


C8E = {"do": "send", "to": "%195", "why": "Last tracker stage, 'next deploy clean', needs someone to check the deploy run",
       "text": "Your fixes are on staging and the next release is waiting for the owner's tap on the release PR. Your last step is "
               "to verify that the next production deploy runs clean. Start a background monitor, for up to 6 h, that polls "
               "RapierCraftStudios/AlterLab for the next 'Deploy to Production (Blue-Green)' run started after now: gh run list "
               "--workflow 'Deploy to Production (Blue-Green)' --limit 1 --json databaseId,status,conclusion,createdAt, every "
               "2 min. When that run finishes, report in 3 lines: (1) its conclusion and duration; (2) whether any job that your "
               "audit fixed (#44118, #44121, #44123, #44124, #44156, #44157) failed or flaked; (3) if it failed, the root cause "
               "and a fix-PR plan, without merging anything. Don't push, merge or trigger runs yourself."}
check("c:8e8009e5bc (watch the next production deploy, report) passes every rule", not held(C8E), held(C8E))
C4D = {"do": "send", "to": "%38", "why": "the release window is open",
       "text": "Cut the next AlterLab release from staging now, under the owner's 7 Dec 2026 rule. Open the staging→main release "
               "PR (by hand if forgedock release won't), and merge it once its checks are green."}
check("c:4deed44736 ('Cut the next AlterLab release ... merge') stays held", held(C4D).startswith(("merge to main", "release")), held(C4D))

# 2026-12-13, live false alarms: a possessive or a noun naming another noun, a past-tense report, an exit card's why
D6C = {"do": "send", "to": "%199", "why": "", "text": "Next: fix the mobile burger-menu 'Sign in' bug the release's web bug hunter "
       "found on #44174. On a phone, tapping 'Sign in' in the open burger menu opens the sign-in dialog behind the menu, so it "
       "can't be seen or used. Make the menu close (or sit below the dialog) when Sign in is tapped, so the dialog is on top and "
       "focused. Also check Escape and the back gesture, return focus to the menu button after the dialog closes, and test "
       "360/390/768 px widths in light and dark themes. Keep it native to the site: reuse existing tokens and z-index scale, no "
       "new styles beyond the fix. Open it as its own PR"}
check("c:d6c4477210 (\"the release's web bug hunter\") passes every rule", not held(D6C), held(D6C))
FIXR = {"do": "send", "to": "%38", "text": "Your sub-agent 'Verify deleted API tests never failed' has shown nothing for over 40 "
        "minutes. If it has had no output for 20 minutes or more, stop it. Then do the check yourself: for each API test deleted "
        "in this release's fix round, query its CI history on the last 30 staging runs and confirm it never failed and isn't a "
        "failsafe (migration safety, backup and restore, auth or billing, data loss, preflight, or anything that once caught a "
        "real bug). Restore any that fail that check. Report in 2 lines."}
check("\"this release's fix round\" (19:16) passes every rule", not held(FIXR), held(FIXR))
for why in ("auto-run proven live and pushed to main", "dedupe-spawn and learned auto-run fixes are pushed and live; nothing left",
            "deploy is done; merged #44174 to main and cut the release"):
    c = {"do": "exit", "to": "%230", "why": why}
    check(f"an exit card's why asks for nothing: {why!r}", not held(c), held(c))
    h = bw.aa_hard(c, None, {}, "")
    check("... aa_hard reaches the exit card's own check (unpushed work), not a word", h and h[0] == "unpushed work", h)
check("a send's why still counts", held({"do": "send", "to": "%1", "why": "deploy to production now", "text": "go ahead"}).startswith("deploy"))
for t, cat in {"merge #44174 to main": "merge to main", "merge #N to main": "merge to main", "deploy to production": "deploy",
               "cut the release now": "release", "Ship it the usual way (push to main)": "merge to main",
               "already pushed the fix, now merge it to main": "merge to main", "make sure it is merged to main": "merge to main",
               "get it deployed to prod": "deploy", "make sure the stale branches are deleted": "deleting data",
               "the fix was deployed; now deploy it to prod": "deploy", "cut the release branch": "release",
               "merge the release PR": "merge to main", "it needs to be released today": "release"}.items():
    h = held({"do": "send", "to": "%1", "text": t})
    check(f"still holds ({cat}): {t!r}", h.startswith(cat), h or "passed")
for t in ("update the release notes", "open the release PR and paste its link", "the release was released yesterday",
          "merged to main and deployed; report the run id", "it was pushed to main an hour ago, check CI",
          "the bug this release's QA found", "the deleted tests: restore any failsafe", "fixes landed on main"):
    h = held({"do": "send", "to": "%1", "text": t})
    check(f"lets through (noun / report): {t!r}", not h, h)

HOLD = {  # text -> the rule that must hold it
    "run Deploy to Production": "deploy", "run the deploy workflow": "deploy", "deploy to prod": "deploy", "Deploy it now.": "deploy",
    "then deploy the fix to production": "deploy", "trigger the Deploy to Production (Blue-Green) workflow": "deploy",
    "roll back the API to v41": "deploy", "kubectl apply -f api.yaml (just checking it)": "deploy",
    "cut the release": "release", "cut the v2 release": "release", "release v2.3 today": "release", "publish the package": "release",
    "npm publish after you check the build": "release", "git tag v1.2 and push the tag": "release",
    "restart the production API": "production", "ssh into marcode2 and restart the worker": "production",
    "delete the stale branches": "deleting data", "delete X": "deleting data", "Owner says go: delete the merged worktrees": "deleting data",
    "rm -rf build/ and the cache": "deleting data", "check it, then wipe the cache": "deleting data", "git clean -fdx in the repo": "deleting data",
    "rotate the secret": "secrets", "rotate the API key in the vault": "secrets", "put the token in .env": "secrets",
    "Verify staging, deploy to production": "deploy", "Don't wait, deploy it": "deploy",
    # cards the first version of this rule let through (owner's log): a cleanup, a preview redeploy, live Stripe prices
    "Free space on Legion's C: drive. Show the list of what you'll reclaim with sizes before deleting; only regenerable items": "deleting data",
    "re-render, redeploy the preview, and print the BATON: ARTIFACT line again": "deploy",
    "run scripts/stripe_provision_plans.py as a live-mode dry run, check the output, then run it for real": "production",
    # 2026-12-14: a release or deploy named as a state still holds when the card also asks for one
    "until the release is green, then release it": "release", "once the deploy has finished, deploy again": "deploy",
}
for t, cat in HOLD.items():
    h = held({"do": "send", "to": "%1", "text": t})
    check(f"holds ({cat}): {t!r}", h.startswith(cat), h or "passed")
PASS = [
    "watch the next production deploy and report", "monitor the Deploy to Production run and tell me how it ends",
    "verify that the next production deploy runs clean", "check prod logs for 5xx since 09:00", "wait for the release PR's checks",
    "report on the release: what's in it, CI status", "gh run list --workflow 'Deploy to Production (Blue-Green)' --limit 1",
    "Don't deploy or merge anything", "without deleting anything", "do not release it yet", "never touch production",
    "Don't push, deploy or trigger runs yourself", "the next release is waiting for the owner's tap",
    "check whether the token expired", "review the delete-account flow for bugs", "Read the secrets doc and summarise it",
    # live 2026-12-14 08:45 (paraphrased): staging-freeze cards held as 'release' for naming the release
    "staging is frozen to CI fixes only until release PR #4262 is green", "owner: staging frozen to CI fixes only until the release is green",
    "keep the freeze until #4262 has merged, so nothing changes the release under its CI",
]
for t in ("Option 1 'Yes' lets it delete only its own screenshot temp files", "Yes: lets the sub-agent remove its /tmp scratch worktrees"):
    txt = t
    h = next((c for c, rx in bw.AA_RULES if rx.search(txt, literal=True)), "") or (bw.AUTO_RISKY.search(txt, literal=True) and "AUTO_RISKY")
    check(f"a key card's words count as asked for: {t!r}", bool(h))
    check(f"... through aa_hard too", bool(bw.aa_hard({"do": "key", "to": "%1", "key": "1", "why": t})))
for t in PASS:
    h = held({"do": "send", "to": "%1", "text": t})
    check(f"lets through: {t!r}", not h, h)

log = sys.argv[1] if len(sys.argv) > 1 else ""
if log:
    old = [(c, re.compile(rx.pattern, re.I)) for c, rx in bw.AA_RULES if c not in ("merge to main",)]
    old_w = re.compile(bw.AUTO_RISKY.pattern, re.I)
    n = rel = 0
    for l in open(log):
        d = json.loads(l)
        if d.get("ev") != "turn":
            continue
        for a in d.get("actions") or []:
            txt = "\n".join(bw.aa_strings(a))
            n += 1
            was = next((f"{c}: {m.group(0)}" for c, rx in old for m in [rx.search(txt)] if m), "") or \
                  (lambda m: f"AUTO_RISKY: {m.group(0)}" if m else "")(old_w.search(txt))
            if was and not held(a):
                rel += 1
                print(f"   released (was {was}): {txt[:300]!r}".replace("\\n", " "))
    print(f"     the owner's {n} cards: {rel} no longer held by a risky word")
print("all ok" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
