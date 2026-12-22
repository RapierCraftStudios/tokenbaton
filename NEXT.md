# baton lag: where it stands (2026-12-22 14:41)

Branch `baton-lag-fixes`, rebased on main `bdf9106`. Rules: no live restart, no moving tokenbaton-live (go-lives use
`bin/tokenbaton-deploy`); push to main without force; browsers and suites on Legion.

## 1. First load after a restart: DONE, on main
`1fbc445`, `504eca5`, `579b82c` (test). Cause: the request itself ran brotli -11 on the 756 KB page (20 s timeout under load);
then the chat history parsed a 26 MB transcript in the start's rush. Fix: gzip at once, brotli in the background and kept on
disk; the history is kept on disk and served while its transcript is unchanged, card outcomes fill in after.

| 3 cold starts each | before | after |
|---|---|---|
| private copy, load 70-83: page | 23.0 / 21.6 / 21.8 s | 0.32 / 0.09 / 0.61 s |
| private copy: chat shows | 38.1 / 39.8 / 42.3 s | 1.14 / 0.69 / 1.45 s |
| live, before the no-restart rule: page | 23.0 / 16.3 / 11.3 s | 0.02 / 0.03 / 0.15 s |

Private copy: before = `0109c42`, after = this branch, item 2 included.
Limit: if a copilot wrote to its transcript in the last ~20 s before the restart, its chat is parsed as before (6-14 s seen at
load ~62). `/api/copilot/aa` still takes 4-9 s, but nothing waits for it.
Left: `46dcb49` (small: test instances' own transcripts, longer brotli wait in tests/perf) is on this branch only.

## 2. Slow snapshots: BUILT, NOT ON MAIN
`c310c8a` (code), `58c2af8` (test budgets). One tmux call per scan, captures only for panes that can have changed, per-line and
per-pane results kept, JSON parsed once per version, gzip only for changed pieces, cut-short tmux rows asked for again.

| CPU per cycle, scan + build + child processes | before | after |
|---|---|---|
| 29 sessions, load ~65-78 (main at `579b82c`) | 139 + 93 + 46 = 278 ms, 12 spawns | 37 + 57 + 8 = 102 ms, 2 spawns |
| 32 sessions, load ~75 (main at `d902824`, with deltas) | 156 + 117 + 51 = 324 ms, 13-14 spawns | 45 + 76 + 10 = 131 ms, 2-3 spawns |

Wall time (29 sessions): scan 595-879 -> ~140 ms, build 209-293 -> ~100 ms; most of the old wall time was waiting for a CPU.
tmux server's own CPU per cycle: 96 -> 16 ms. Same output: 311 and 271 (then 180 after the deltas rebase) session looks
compared old/new on live panes, 0 differences. /api/sessions never waits on a scan, except a first start with nothing on disk.

### Before it goes to main
1. `tests/tray/page.sh` failed 2 of 2 since the rebase onto the deltas work: "phone: only that card left the sheet" (both),
   "go on a question highlights where it came from" (once). It passed before that rebase. NOT KNOWN whether main fails too: both
   runs of main gave no result (one timed out at 130 s). Run both sides with a longer timeout first.
2. `tests/scan-cost.py` and `tests/delta/all.sh` (`DELTA_PORT=7862`) have no result on the final rebase (scan-cost passed on
   the one before; the delta run hit a half-rebased tree). Passing on the final tree: first-load, panes-odd-line, delta/store,
   decision-store, snapshot-delta, tray-unit, session-state.
3. Then push, run `tests/perf/regress.sh`, and lower its "scan CPU" budget in `tests/perf/regress.py` (180 ms; main 140-155).
Next saving, for whoever owns the deltas: `_delta_note` parses and re-serializes the scan's fragment that `_snap_build` had in parts.

Fail or flake without these changes too: `tests/learned/open-back.sh` (2 checks), `tests/phonecop/e2e.sh` (2 checks),
`tests/pi-sessions.py` (~1 in 10), "open a tile" in tests/perf at load ~100 (old 5.2 s, new 4.2 s, budget 2 s).

Measuring scripts: `notes/baton-lag/` (scan.py, parts.py: CPU per cycle and per part; eq2.py: old/new on live panes; srv.py: tmux
server; cold.py: cold starts of a private copy that can't act). scan/parts/eq2 want TOKENBATON_HOME = a private COPY of the state.
