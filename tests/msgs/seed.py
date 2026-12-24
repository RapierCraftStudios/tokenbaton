#!/usr/bin/env python3
"""threads for the Messages view, straight into a test instance's store: open, full, with a message to look at, paused, closed
    seed.py <test instance's home> [empty]"""
import json, os, sqlite3, sys, time

home, empty = sys.argv[1], "empty" in sys.argv[2:]
if "tokenbaton-board-test" not in os.path.realpath(home):
    sys.exit("only a test instance's home")
c = sqlite3.connect(home + "/baton-msgs.db", timeout=10, isolation_level=None)
c.execute("DELETE FROM msgs"); c.execute("DELETE FROM threads")
if empty:
    sys.exit()
now = time.time()


def who(name, pane, harness):
    return json.dumps({"pane": pane, "srv": "1:1", "sid": f"sid-{pane}", "proc": "1:1", "name": name, "label": name, "harness": harness})


def thread(tid, a, b, ago, cap, state, msgs):
    c.execute("INSERT INTO threads (id, a, b, t, cap, state, full_at) VALUES (?, ?, ?, ?, ?, ?, ?)", (tid, who(*a), who(*b), now - ago, cap, state, now - ago if len(msgs) >= cap else None))
    for i, (src, text, st, why) in enumerate(msgs, 1):
        c.execute("INSERT INTO msgs (thread, n, src, dst, text, t, state, why, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                  (tid, i, src, "b" if src == "a" else "a", text, now - ago + i * 20, st, why, now - ago + i * 20 + 3))


P, C, D = ("checkout plan", "%901", "claude"), ("checkout review of the totals and the tax rounding", "%902", "codex"), ("search index", "%903", "pi")
thread("m0001", D, P, 9000, 12, "closed", [("a", "Is the index rebuilt on every deploy?", "delivered", "")])
thread("m0002", P, D, 7000, 12, "paused", [("a", "Which field holds the slug?", "delivered", ""), ("b", "handle, since March.", "delivered", "")])
thread("m0003", C, D, 5000, 12, "open", [("ab"[i % 2], f"Point {i + 1}: the numbers for case {i + 1} agree with mine.", "delivered", "") for i in range(12)])
thread("m0004", P, C, 600, 12, "open", [
    ("a", "I round tax per line, then add up. You round the sum. Which one do the invoices use?\n\nMy case: 3 lines of 0.335 give 1.02, yours gives 1.01.", "delivered", ""),
    ("b", "Per line: src/checkout/totals_with_a_rather_long_file_name_that_has_to_wrap_somewhere_on_a_phone.py:118 does it, <b>and</b> its test expects 1.02.", "delivered", ""),
    ("a", "Then I keep mine.", "stuck", "other text came into its input box at the same moment: nothing was sent, both texts are in the box")])
