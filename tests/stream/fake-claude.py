#!/usr/bin/env python3
"""a stand-in for `claude -p --output-format stream-json --include-partial-messages`, for the test instance only
   (TOKENBATON_COP_FAKE). It streams a scripted answer word by word: a paragraph, one Bash tool call, a second
   paragraph, then a baton-action card whose fence arrives a few characters at a time, then the result.
   FAKE_DELAY: seconds between deltas (default 0.08). Without --include-partial-messages it sends whole messages.
   FAKE_REJECT=1: refuse --include-partial-messages the way a CLI without it would.
   A message containing [fake:wide] gets a wide reply instead (tests/copfit): a 5-column table, a long URL, a code
   block with a long line, a send card and a tracker; [fake:wideask] adds an ask card with long options (the text folds into FYI)."""
import json, os, sys, time, uuid

args = sys.argv[1:]
partial = "--include-partial-messages" in args
sid = args[args.index("--resume") + 1] if "--resume" in args else (args[args.index("--session-id") + 1] if "--session-id" in args else str(uuid.uuid4()))
prompt = sys.stdin.read()
if partial and os.environ.get("FAKE_REJECT") == "1":      # an older CLI: the streaming flag is unknown
    sys.stderr.write("error: unknown option '--include-partial-messages'\n")
    sys.exit(1)
delay = float(os.environ.get("FAKE_DELAY") or "0.08")       # the test launcher passes it empty when unset


def out(o):
    sys.stdout.write(json.dumps(o) + "\n")
    sys.stdout.flush()


def say(text, step=None):
    """one assistant text message: deltas (word by word, or `step` characters at a time), then the whole message"""
    if partial:
        out({"type": "stream_event", "session_id": sid, "event": {"type": "message_start"}})
        chunks = [text[i:i + step] for i in range(0, len(text), step)] if step else [w for w in text.replace(" ", " \0").split("\0")]
        for c in chunks:
            out({"type": "stream_event", "session_id": sid,
                 "event": {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": c}}})
            time.sleep(delay)
    out({"type": "assistant", "session_id": sid, "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}})


out({"type": "system", "subtype": "init", "session_id": sid})
if "[fake:wide]" in prompt or "[fake:wideask]" in prompt:
    url = "https://github.com/RapierCraftStudios/alterlab/actions/runs/48571821198/job/136271829901?pr=44037&check_suite_focus=true#step:7:1412"
    wide = ("Here is where the release stands across the five services:\n\n"
            "| Service | Branch | CI | Deploy window | Owner note |\n"
            "|---|---|:---:|---|---|\n"
            "| alterlab-api | release/2026-12-10-hotfix-rate-limits | ✅ pass | tonight 22:00 IST after the backup gate | merge after the docs PR lands |\n"
            "| alterlab-web | main | ⏳ running | tomorrow morning | none |\n"
            "| scraper-pool | feature/very-long-branch-name-for-the-proxy-rotation-rework | ❌ fail | blocked | the macOS runner timed out twice |\n"
            "| billing-worker | main | ✅ pass | any time | Stripe webhook retries verified |\n"
            "| docs | docs/rate-limit-page | ✅ pass | with the API | #44102 |\n\n"
            f"The failing job is here: {url}\n\n"
            "Supercalifragilisticexpialidocious-identifiers_like_this_one_without_any_breaks_should_wrap_too.\n\n"
            "To rerun it:\n\n"
            "```bash\ngh run rerun 48571821198 --failed --repo RapierCraftStudios/alterlab && gh run watch 48571821198 --repo RapierCraftStudios/alterlab --exit-status --interval 30\n```\n\n")
    ask = '```baton-action\n' + json.dumps({"do": "ask", "title": "Which deploy window for alterlab-api and its docs?", "context": f"CI passed on release/2026-12-10-hotfix-rate-limits; logs {url}",
            "options": [{"label": "Tonight 22:00 IST after the backup gate passes", "desc": "lowest traffic, and the docs PR #44102 can land first"},
                        {"label": "Tomorrow 09:30 IST with everyone around", "desc": "slower, but you can watch it"},
                        {"label": "Hold-until-the-scraper-pool-fix-is-merged-and-verified-on-staging", "desc": "safest"}],
            "recommend": "Tonight 22:00 IST after the backup gate passes"}) + '\n```\n\n'
    send = ('```baton-action\n' + json.dumps({"do": "send", "to": "%1", "text": f"Please rerun the failed job and paste the result: {url} " + "x" * 120, "why": "the scraper-pool CI failed twice on the macOS runner"}) + '\n```')
    # [fake:wide]: the text stays open with a send card under it; [fake:wideask]: an ask card folds the text into FYI
    # and a tracker with long stage names, so the tracker strip is there to measure without another suite's seed
    track = '\n\n```baton-action\n' + json.dumps({"do": "track", "id": "kwide", "title": "AlterLab release 2026-12-10 hotfix for rate limits and the docs page",
                                                    "stages": ["backup-gate", "integration-tests-on-macos", "merge", "deploy-to-production", "verify"],
                                                    "stage": "integration-tests-on-macos", "status": "blocked", "eta": "+2h",
                                                    "note": f"the macOS runner timed out twice: {url}"}) + '\n```'
    card = (ask if "[fake:wideask]" in prompt else "") + send + track
    say(wide)
    say(card, step=40)
    out({"type": "result", "subtype": "success", "is_error": False, "result": wide + card, "session_id": sid})
    sys.exit(0)
idle = __import__("re").findall(r"IDLE \d+m: (%\d+)", prompt) if "BATON WAKE" in prompt else []
if idle:                  # an idle-steer wake (tests/idle-steer/e2e.sh): steer each idle session, plus one guarded card
    txt = "Steering the idle sessions."
    cards = "".join('```baton-action\n' + json.dumps({"do": "send", "to": p, "text": f"STEER-E2E {p} run the next step", "why": "idle"}) + '\n```\n'
                    + '```baton-action\n' + json.dumps({"do": "send", "to": p, "text": "STEER-E2E then merge it to main", "why": "x"}) + '\n```\n'
                    for p in dict.fromkeys(idle))
    say(txt); say(cards, step=40)
    out({"type": "result", "subtype": "success", "is_error": False, "result": txt + "\n\n" + cards, "session_id": sid})
    sys.exit(0)
p1 = ("Streaming check: **the build on main is green** and the two working sessions are both mid-task. "
      "Nothing needs you right now, but one pull request is still waiting on checks.")
say(p1)
out({"type": "assistant", "session_id": sid, "message": {"role": "assistant", "content": [
    {"type": "tool_use", "id": "tu1", "name": "Bash", "input": {"command": "gh pr checks 44037"}}]}})
time.sleep(delay * 6)
out({"type": "user", "session_id": sid, "message": {"role": "user", "content": [
    {"type": "tool_result", "tool_use_id": "tu1", "content": "ci  pass  2m"}]}})
p2 = "The checks on 44037 passed. I suggest evening out the panels so both sessions stay readable.\n\n"
card = '```baton-action\n{"do": "layout", "op": "equalize", "why": "two sessions side by side"}\n```'
say(p2)
say(card, step=4)
full = p1 + p2 + card
out({"type": "result", "subtype": "success", "is_error": False, "result": full, "session_id": sid})
