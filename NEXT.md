# baton idle redraw: where it stands (2026-12-22 14:43)

Nothing is on origin main. This branch has the measuring tool, the "before" traces and an UNMEASURED fix.

## What keeps producing frames (Edge on Legion's Windows side, real GPU, 1500 px; frames/s and MB/s renderer -> other processes)
| scene | frames/s | MB/s | cause |
|---|---|---|---|
| 4 working tiles | 60 | 1.8-2.0 | `breathe`, the working dot's smooth opacity pulse. Pulse off: 0 frames, 0.001 MB/s |
| More menu open | 60 | 2.3 | the same dot, in the menu's counts |
| typing in a tile | 3.4 | 0.15 | cursor `blink`: few frames, but the compositor still ticks 60/s to run it |
| copilot open | 60 at times (2.8 in another run) | 1.0-3.9 | NOT FOUND, see below |
| terminals without a working tile, inbox, phone list, phone copilot | 0-0.5 | under 0.02 | nothing to fix seen (no working session was open on the phone) |

- Why: opacity animations run on the compositor, which submits a whole frame 60 times a second; `steps()` alone does not stop the 60/s ticking.
- The owner's 10.7 MB/s was not reproduced; the highest seen here is 3.9.
- On Linux the bytes can't be counted (frames go through shared memory: strace shows ~0.007 MB/s either way). Use WIN=1 for MB/s.

## In this branch, not measured
`bin/tokenbaton-board-web.html`: `breathe` in steps(2) (a change every 0.5 s), and `outline-offset` added to the `breathe` and `blink` keyframes,
which should keep them off the compositor (an assumption about Chromium: check that `impl` drops from 60 as well as `frames`).
The after run never started: 4 test servers were running (limit 3).

## Left
1. Measure the fix: `WIN=1 SECS=8 ONLY="tile" tests/idle/e2e.sh --out after --no-budget`, then every scene. If `impl` stays at 60, animate a
   property the compositor can't run (the dot's background-color).
2. Copilot open, 60 frames/s: `document.getAnimations()` listed nothing just before recording. Not the text caret: it went on with the input
   blurred, with a transparent caret and with caret-animation manual. It started partway through the run, so list the animations DURING it
   (`TRY=` runs JS between recordings; suspects not checked: `.cstat`, `.ccur`, `.cprep` while the stand-in copilot replies). `idle-traces/copilot-60fps-windows`
   is from that run's first, quiet recording.
3. Still smooth or 60/s: `.cstat`, `.cprep`, `.blink`, `.q.run` (blink 1.2 s, no steps), `.dqst` (dqpulse), `jobspin`, `ccur`, `vpulse` and `vspin` (voice only).
   `.logo i` (`cur`) matches nothing now: dead CSS.
4. Dots start at different times, so several give more than 2 frames/s: set each infinite animation's startTime to 0 on `animationstart`.
5. Phone (390 px) with a working session open; after traces; the page in ~/reports/baton-idle-redraw-2026-12-22/ (raw before traces and screenshots are there, no index.html yet).
6. tests/idle has no budget yet: it only prints (`--no-budget` does nothing). tests/perf also has an idle-frames check since ac87684.

## Running it
Port 7496 (7462 is the SSB results server's), its own unit and tmux server. `STRACE=` is only for Linux bytes. Files on Legion: `baton-idle\` (Windows home), `/home/dev/work/idle-out`, `/home/dev/work/strace-bin`.
`idle-traces/` is for this branch only: leave it and this file out of main.
