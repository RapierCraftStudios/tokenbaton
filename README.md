# RapierCraft TokenBaton

Hand your Claude Code conversation to the next account the moment the current one runs out of room.

`tokenbaton` runs Claude Code under several logged-in account profiles. When the
account a window is using reaches its usage limit (99% by default) and Claude is
idle, tokenbaton closes Claude, reopens **the same conversation** on the next
account that has room, and, if your last message was cut off by the limit, sends
`continue` so the work picks up again on its own. You don't have to `/exit`,
press Enter or retype anything.

```
❯ refactor the auth module
  ⎿  You've hit your session limit · resets 12:50pm
tokenbaton: account 1 is at 100% usage; switching 5a13f0e3 automatically
tokenbaton-profile: account 2 (~/.claude-2)
❯ continue
● Picking up where I left off…
```

## Install

Requirements: Linux or macOS, `bash` 4+, `python3`, and Claude Code (`claude` on your `PATH`).
For Windows, see [Windows](#windows).

```sh
git clone https://github.com/RapierCraftStudios/tokenbaton.git
ln -s "$PWD/tokenbaton/bin/tokenbaton" "$PWD/tokenbaton/bin/tokenbaton-profile" \
      "$PWD/tokenbaton/bin/tokenbaton-statusline" "$PWD/tokenbaton/bin/tokenbaton-exec" \
      "$PWD/tokenbaton/bin/tokenbaton-ctl" ~/.local/bin/
```

### Windows

Runs natively in PowerShell, Windows Terminal or cmd. Requirements: Python 3.11+ from python.org (not the Microsoft
Store), Claude Code, and Developer Mode on (Settings > System > For developers), which lets Windows link files.

```powershell
git clone https://github.com/RapierCraftStudios/tokenbaton.git
py -3 tokenbaton\bin\tokenbaton_win.py install-shims    # tokenbaton.cmd, tokenbaton-exec.cmd in ~\.local\bin
```

`tokenbaton`, `tokenbaton-exec`, `login`, `status`, `keepalive` and `prime` work as described below, with these
differences:

- `keepalive --install` and `prime --install` make a scheduled task instead of a systemd timer.
- Windows can't ask Claude to stop politely, so a switch ends the process. As everywhere, that only happens when no
  turn is running; text typed but not sent is lost.
- Codex runs (`tokenbaton codex`, and from baton), always on the account's own `~/.codex`; pi doesn't, use WSL for it.

**baton on Windows** needs [Git for Windows](https://git-scm.com/download/win) (its bash is the panes' shell) and pywinpty
(`py -3 -m pip install pywinpty`), no tmux and no WSL:

```powershell
tokenbaton board --projects "C:\Users\me\Projects"      # start it, print its address (this PC only)
tokenbaton board app C:\path\to\baton.exe               # and its own desktop app (app/build.sh makes baton.exe)
tokenbaton board move                                    # continue a conversation from another terminal in baton
tokenbaton board stop                                    # its sessions keep running; --sessions ends them too
```

It shows the sessions started from it (＋ New), in their real Windows folders, and they survive a restart of the board. If you
also have a board on another machine, `--name` and `--color` tell the two apart: the name sits by the logo, with a line in that
colour along the top and a dot on the app's icon. `tokenbaton board app` leaves the app you already have alone. On any system,
`TOKENBATON_BOARD_NAME` and `TOKENBATON_BOARD_COLOR` do the same for the page.

- Sessions start in folders inside your home. To allow others too, e.g. on another drive:
  `tokenbaton board --folders "E:\projects;F:\more"` (all of them in one go; `""` for none), then `tokenbaton board stop` and
  `tokenbaton board`. Everything below them is allowed as well, their projects are in ＋ New's list, and links that lead out of
  them are refused. On any system, `TOKENBATON_FOLDERS` does the same (separated by `:` on Linux and macOS).
- `bin/panehost.py` takes tmux's place: it holds the terminals (ConPTY) in a process of its own and answers the tmux commands
  baton uses. `bin/winhost.py` stands in for `/proc`, signals and paths, so the board's own code is the same on both systems.
- Not there: messages between sessions, owner pairing, the copilot's tools (it still talks; its sandbox is Linux's) and split
  windows. A Claude started in another terminal isn't listed.
- More settings go under `"env"` in `~/.tokenbaton/board.json`: `TOKENBATON_PRODACT: "0"` leaves production approvals to your
  other board, `BATON_STT_AUTOFETCH: "1"` fetches every speech model (1.9 GB), not only the live one (230 MB); `"0"` none.

Tests: `py -3 tests/windows.py`, `py -3 tests/winboard.py`.

## Set up accounts

Each account lives in its own Claude Code config folder, `~/.claude-1` … `~/.claude-N`.
Log in to each one once:

```sh
tokenbaton login 1       # runs `claude auth login` for ~/.claude-1, then prints the email
tokenbaton login 2       # same for each account you want in the rotation
tokenbaton login --new   # the next free profile number (creates ~/.claude-N)
```

Extra arguments go to `claude auth login` (`--email you@example.com`, `--sso`).
Each profile must be a different account: a login to an account that is already
on another profile is rejected and the profile's previous login is put back, since
two profiles on one account share a single usage pool. `tokenbaton status` marks an
existing duplicate as `DUPLICATE of N`.
If you use more than 5 profiles, set `TOKENBATON_PROFILES`.

Your conversations, settings, memory, `CLAUDE.md`, commands, agents, skills, plugins
and prompt history stay in `~/.claude` and are symlinked into every profile, so they
are shared by all of them. Only the login differs between accounts.

The live-session registry (`sessions/`, where Claude Code lists running sessions so
they can find and message each other) is shared the same way, so sessions on
different accounts see and talk to each other. A profile that still has its own
`sessions/` folder has its records moved into `~/.claude/sessions` the next time any
profile is launched.

## Use

```sh
tokenbaton                 # start on the best account (see "Which account")
tokenbaton 2               # start on account 2
tokenbaton 2 --resume ID   # any other arguments go straight to claude
```

- **Auto-switch:** once the session (5-hour) or weekly usage reaches the threshold
  and Claude is idle, the conversation moves to the best other account that has room.
  A turn that is still running is never interrupted. Background tasks Claude started
  (e.g. `claude -p` workers) are stopped, and the conversation is asked to restart
  the ones it still needs.
- **Login ended:** an account whose login has ended is treated like a full one. A
  conversation on it moves at its next idle point, before a turn hits Claude Code's
  "Login expired · Select login method" screen. One that is already on that screen (or
  refused with a 401) moves within seconds and is told to continue. tokenbaton never
  chooses a login method or starts a login. From then on the account counts as logged
  out for every window, switch and new session (`$TOKENBATON_HOME/login-dead.N`), until
  `tokenbaton login N` succeeds.
- **Session owner:** Claude Code 2.1.339+ records which account each conversation runs on
  and, on an interactive resume under another account, stops at "This session belongs to
  another account". Before resuming a conversation on a profile, tokenbaton records that
  profile's account as the owner, so the switch goes through without that prompt.
- **Manual switch:** type `/exit`, then press Enter at the `tokenbaton:` prompt. Type `q` to quit.
- **Follows you around:** if you `/resume` or `/clear` inside Claude Code, tokenbaton
  moves on with the conversation you're in now.
- **Which account:** new windows, switches and headless runs all go to the account
  with the most weekly quota at risk: the unused share of its weekly window per hour
  left before that window resets. Unused weekly quota is lost at the reset, so an
  account at 3% that resets in 18 hours goes before one at 6% that resets in 5 days.
  A weekly window that isn't running counts as a full week. Ties go to the lower
  usage; accounts at the switch threshold are skipped. Every window ranks the same
  way, so windows converge on one account and use accounts up one after another.
  `tokenbaton N` still starts on account N, and `TOKENBATON_START=last` starts new
  windows on the last-used account instead.
- **Every account full:** tokenbaton stays where it is and offers the manual prompt.
- **Switch log:** every switch (automatic or by hand) is appended to `$TOKENBATON_HOME/switches.jsonl`
  (time, conversation, from, to). baton shows these in its copilot snapshot, and it also backs up the windows:
  a pane left on Claude Code's usage-limit dialog or its login-expired dialog for 20 s (a window whose watcher is
  gone or runs older code, or a plain `claude`) is moved to the best account with room. A window on older code
  resumes a login move without a prompt, so baton then sends it `continue` once. If no account has room, baton leaves the session alone and raises
  one notice that names the sessions and shows `tokenbaton status`.

## Account health

```sh
tokenbaton status       # per profile: email, 5h/7d usage + reset, token expiry, usable?
tokenbaton keepalive    # renew expired access tokens; warn before a login ends
```

`status` never prints tokens. A `*` after a usage figure means the sample is from
before that window reset (so the real figure is now 0). `LOGIN ENDS` is when the
login runs out; `usable` is `no` once it has, and only an interactive
`tokenbaton login N` fixes that.

**Why logins die.** A Claude Code login lasts a fixed time from sign-in (about 30
days). Refreshing it doesn't extend that: on every refresh Claude Code keeps the
earlier of the old and new end dates, and once that date passes it treats the account
as logged out. Only an interactive `tokenbaton login N` starts a new login. The access
token (about 8 hours) is renewed along the way.

`tokenbaton keepalive` keeps every account ready and tells you in time:

- An expired access token is renewed, so the account is ready the moment a window
  switches to it. It runs the real `claude -p /usage` with `CLAUDE_CONFIG_DIR` set to
  the profile: Claude Code's local /usage command makes no model call but needs a valid
  token, so Claude Code renews it through its own code path and file format. (Until late
  November 2026 `claude auth status` did this; Claude Code 2.1.341 and later only read
  the file there.) tokenbaton never calls the OAuth endpoint and never prints a token.
- **keepalive can't extend a login.** No refresh moves the login's end date; only an
  interactive `tokenbaton login N` does. keepalive and baton can only warn you in time.
- A login that ends within `TOKENBATON_KEEPALIVE_HOURS` (default 72) is reported as
  `LOGIN ENDS in …` with the `tokenbaton login N` command, and a desktop notification
  (`notify-send`, or `osascript` on macOS) names it. A login that already ended is
  reported as `DEAD` the same way. baton raises the same two warnings as notices
  (under 72 hours left, then ended) and lists dead or ending logins in its copilot snapshot.
- Claude Code's refresh lock (`~/.claude-N.lock`) is respected: a lock touched in the
  last minute means someone is refreshing and the profile is skipped. Because Claude
  Code can exit without releasing that lock, tokenbaton removes it afterwards
  once it has stopped being touched.

```sh
tokenbaton keepalive --dry-run     # report only
tokenbaton keepalive --install     # systemd user timer, every 6 hours, log: ~/.tokenbaton/keepalive.log
tokenbaton keepalive --uninstall
# without systemd:  0 */6 * * * ~/.local/bin/tokenbaton keepalive >> ~/.tokenbaton/keepalive.log 2>&1
```

## Start idle usage clocks

A usage window only starts counting down when the account is next used, so an account
that sat idle after a reset loses that time. `tokenbaton prime` checks every logged-in
account on the usage endpoint and, for each one whose 5-hour or weekly window isn't
running, sends one short, ordinary question picked at random (`claude -p` on Haiku,
no tools, no MCP servers, no saved session; `TOKENBATON_PRIME_PROMPT` sets your own) so the reset clock starts now. Accounts whose windows are already
running are left alone.

It doesn't fire right at the reset: the first run that finds a window idle picks a
random delay (5 to 45 minutes by default, `TOKENBATON_PRIME_DELAY_MIN` / `_MAX`) and
primes once that has passed, so accounts start at irregular times. The timer itself
runs every 5 minutes, shifted by up to 2 random minutes each time. An expired access token is renewed first, as in `keepalive`.

```sh
tokenbaton prime --dry-run    # report which accounts would be primed
tokenbaton prime              # prime them now
tokenbaton prime --install    # systemd user timer, about every 5 minutes, log: ~/.tokenbaton/prime.log
tokenbaton prime --uninstall
# without systemd:  */5 * * * * ~/.local/bin/tokenbaton prime >> ~/.tokenbaton/prime.log 2>&1
```

Each prime costs one very small Haiku request on that account.

## Going live

The live baton runs from its own checkout (`~/Projects/tokenbaton-live`). Push to main, then:

```sh
tokenbaton-deploy            # live moves to origin/main; baton restarts only if its server code changed
tokenbaton-deploy --wait     # ... waiting for the next allowed restart; everyone waiting shares it
tokenbaton-deploy log        # what went live when, and who did it
```

One restart per 10 minutes at most, counted from the server's last start (`--force` overrides). Page, voice and sketch files
go live without one. Never move that checkout or restart `tokenbaton-board-web` by hand, and never restart it to measure
something: `tests/perf/regress.sh` times a restart on a test instance. Test: `tests/deploy.py`.

Speed suite: `tests/perf/all.sh`, before going live with a change to the scan, the replies, the page's idle work or a cache.
Its `tests/perf/regress.sh` (a minute, on the test runner) runs 30 stand-in sessions and fails when a scan's CPU, what a page is sent,
the frames an idle page draws, the server's memory growth or the first answer after a restart goes over its budget.

## Keep the sessions alive across logouts

A tmux server started from a terminal lives in that login's (or the desktop's) session scope, and tmux makes every
pane's scope `PartOf=` the server's unit: when that session ends, every pane goes with it. Run the server from the
systemd user manager instead:

```sh
bin/tmux/install.sh              # installs + enables tokenbaton-tmux.service; checks lingering and KillUserProcesses
bin/tokenbaton-tmux status       # where the running server lives, and whether a logout can end it
```

The unit starts the server (session `0`) in a scope of its own, `tokenbaton-tmux-server.scope`, so stopping or
restarting the unit never touches it. If a tmux server already runs it does nothing; that server moves into the scope
only when it is next started fresh. baton's "new" cards start tmux the same way when it isn't running. Lingering
(`loginctl enable-linger $USER`, root) keeps the user manager, and so the server, alive with nobody logged in.

## Headless runs

Background tools that start `claude` themselves (`claude -p` scripts, CI helpers,
agent orchestrators) don't go through a `tokenbaton` window, so they stay on whatever
`CLAUDE_CONFIG_DIR` they were started with and stall when that account runs out.
`tokenbaton-exec` picks the account with the most room **each time it starts**, so a
long-running orchestrator spreads its workers over every account that has room:

```sh
tokenbaton --pick                      # print the account with the most room right now
tokenbaton --pick --not 2,4            # the same, never accounts 2 or 4
tokenbaton-exec -p "summarise CHANGELOG.md"   # run one headless command on it

# Make every `claude` a tool starts go through tokenbaton-exec:
mkdir -p ~/.tokenbaton/shim && ln -sf "$(command -v tokenbaton-exec)" ~/.tokenbaton/shim/claude
env -u CLAUDE_CONFIG_DIR PATH="$HOME/.tokenbaton/shim:$PATH" my-orchestrator ...
```

- The pick uses the same login check and usage figures as the windows (status-line
  data and the shared usage endpoint, whichever is higher), covering the 5-hour, the
  weekly and every other account-wide limit.
- The pick uses the same ranking as new windows (see "Which account").
- Only accounts below `TOKENBATON_SWITCH_AT` are picked. For workers that run for a
  long time, a lower threshold (e.g. `TOKENBATON_SWITCH_AT=90`) leaves headroom.
- If no account has room, the command still runs, on the profile it was started with.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `TOKENBATON_CHECK_EVERY` | `5` | Seconds between usage checks in each window (how soon an idle, full account is switched). |
| `TOKENBATON_SWITCH_AT` | `99` | Usage percent that triggers a switch. `0` turns auto-switch off. |
| `TOKENBATON_PROFILES` | `5` | Number of account profiles (`~/.claude-1` … `~/.claude-N`). |
| `TOKENBATON_HOME` | `~/.tokenbaton` | Where tokenbaton keeps its own small state files. |
| `TOKENBATON_KEEPALIVE_HOURS` | `72` | `keepalive` warns this many hours before a login ends. |
| `TOKENBATON_START` | `best` | `last` starts a new window on the last-used account instead of the best one. |
| `TOKENBATON_PRIME_DELAY_MIN` / `_MAX` | `5` / `45` | `prime` waits a random number of minutes in this range after a window goes idle. |
| `TOKENBATON_PRIME_MODEL` | `haiku` | Model `prime` sends its message with. |

## How it works

- **Login check:** an account counts as logged in when its `.credentials.json` has a
  refresh token that hasn't expired. tokenbaton reads the file directly and never
  runs `claude auth status`. On an expired access token, that command takes the
  refresh lock and exits without releasing it, which blocks every later refresh
  ("another Claude Code process is refreshing it").
- **Stale locks:** before launching an account, tokenbaton removes a `~/.claude-N.lock`
  that's over a minute old if no process is running on that account.
- **Usage:** Claude Code reads the account's usage from the headers of every API
  response and hands it to its status line. tokenbaton launches Claude with a status
  line command (`tokenbaton-statusline`, passed with `--settings`, so your settings file
  isn't touched) that saves those figures per account and shows
  `account N · 5h X% · 7d Y%`. If your settings have their own `statusLine`, that runs
  instead and its output is shown. A usage window whose reset time has passed counts
  as 0.
- **Endpoint:** the status line only sees the 5-hour and weekly windows, and other
  machines and `claude -p` runs don't report through it, so tokenbaton also asks the
  usage endpoint `/usage` uses, at most once a minute per account (every three minutes
  while it is below 80%), and takes the higher figure. A figure fetched before a reset
  the status line has since seen is ignored until the next fetch. Only one window asks
  at a time, and `tokenbaton prime` shares its answers and back-off. It counts every
  limit not tied to a single model. After a failure (the endpoint rate-limits busy
  accounts with HTTP 429) it keeps the last value and waits five minutes, longer if the
  answer says so (Retry-After) or after several in a row (up to 15 minutes). If usage
  still can't be read, a usage-limit error in the conversation, from the current Claude
  process and not yet reset, counts as the account being full.
- **Idle detection:** the session's live state comes from Claude Code's
  `sessions/<pid>.json`, and tokenbaton only switches while it says `idle`, or
  `shell` (idle, with background tasks such as `claude -p` workers still running).
  In the `shell` case every process Claude started is stopped along with it, since the
  resumed conversation couldn't track them anyway.

## baton: pages and sketches as tiles

baton (the web console, `bin/tokenbaton-board-web`) tiles more than terminals. A **panel tile** sits in the same grid:
it drags, resizes and snaps like a terminal tile, its place is kept per tab, and it counts toward the tab's 12 tiles.
A tab can keep its pages (web, GitHub and sketch tiles) on a **shelf** instead: right-click the tab, "Pages: tiles". They
become a row of names under the tab bar, outside the 12; a click opens one over the tab, Esc puts it back (`tests/shelf`).
A tab fills itself from one folder or group, or from several: right-click it, **What fills this tab…**, tick what to take in
and what to leave out ("AlterLab without Release"), and pin single sessions. A pin wins over "leave out". One rule alone is
the plain project or group tab it always was (`bin/page/fill.js`, `tests/tabfill`).
Drop a session on a tab that takes in a group and it joins that group; **Undo** in the message puts it back. A folder's tab
still refuses: dragging can't change a session's folder (`regroup` in `bin/page/menus.js`, `tests/regroup`).
Kinds come from a small registry (`batonPanels.register(name, def)` in the page), so more can be added later:

- **sketch**: a copilot drawing (a ```` ```baton-sketch ```` block). It opens as a tile in the tab on screen and is
  redrawn in place when a new version with the same id arrives (e.g. a `live-board`). The tile has the version picker,
  Edit, PNG, ⧉ (move it into a tab of its own, "Board") and ▤ (the old Sketch panel, which phones still use).
- **web**: a page under `~/reports` (the report server on :7460), served by baton itself at `/r/<key>/...` so it works
  over HTTPS too, sandboxed (an opaque origin with no way into baton's API) and framable by baton only. ⟳ reloads it, ↗
  opens it full size. A report may frame pages of its own (`<iframe sandbox="" src="messages/1.html">`): baton's script
  in the report points those frames at `/r/<key>-<nested key>/...`, the same files, still sandboxed, because no
  `frame-ancestors` value matches the sandboxed report above them. Test: `tests/webtile/e2e.sh`.
  Behind a page with no background is the theme's own `canvas`, never a fixed white, so one that only says
  `color-scheme: light dark` is readable in every theme. Test: `tests/webscheme/e2e.sh`. No page shows white while it
  loads: `tests/whiteflash/` (`frames.sh` films it in Chromium and WebKit).
  **Markdown reports**: a `.md` file is drawn as a page by `bin/mdpage.py` (headings, lists, tables, code, links, images;
  no script), in a tile in the theme's scheme (`?scheme=dark|light`), on the report server in the device's. The text is
  not trusted: HTML in it is shown as text, only `http(s)`, `mailto` and relative addresses are kept, and the page's CSP
  allows no script of its own. `?raw=1` is the file itself, which `curl` and a report's own `fetch()` get anyway (no
  `text/html` in their `Accept`). An announced `X/index.md` opens `X/index.html` when there is one. Tests:
  `tests/md-page.py`, `tests/mdpage/e2e.sh`.
  **Page baseline**: baton and the report server (`bin/tokenbaton-reports`) add a small fallback to each page as they
  serve it (`bin/pagebase.py`; the file is not changed): a phone width when the page sets none and, up to 600 px wide,
  tables and code that scroll inside themselves and pictures that fit. The page's own rules win, wider screens are
  untouched, and pages inside a report's frames are left alone. A page opts out with
  `<meta name="baton-baseline" content="off">`. New pages start from `~/reports/_page/template.html`, which links the
  shared `page.css` and carries the checklist. `bin/page/install.sh files | server` puts both in place. Tests:
  `tests/page-baseline.py`, `tests/pagebaseline/e2e.sh`.
- **gh**: baton's own read-only view of a GitHub Actions run (`owner/repo#run/<id>`: job graph by `needs`, each
  job's steps and durations, failing jobs with their annotations and failing tests up top, the selected job's log
  tail) or a pull request (`owner/repo#pr/<n>`: Conversation with the description as GitHub renders it, sanitised
  again in the page with images through baton's `/api/gh/img`, reviews, comments, pushes and references; Checks,
  required first, a check opening its run; Files, loaded when the tab opens, each diff drawn when opened) or an issue
  (`owner/repo#issue/<n>`: its body, labels, milestone, assignees, the PRs that reference it, the timeline), a commit
  (`#commit/<sha>`), a compare (`#compare/<base>...<head>`: commits, then the files) or a file or folder at a ref
  (`#blob/<ref>/<path>`: code with line numbers, a `#L12-L20` link marks and scrolls to its lines; Markdown as GitHub
  renders it; images through the proxy). GitHub links in reports shown in baton (a web tile, the phone's page sheet)
  open these tiles too: baton adds a few lines of script to each report page it serves under `/r/`, which tell
  baton about a plain click on such a link (modifier and middle clicks, links the page handles itself and pages
  opened on their own are left alone). github.com can't
  be framed, so the server reads the API with `gh api` (conditional requests: a repeat costs a 304, not rate limit),
  once per target however many tiles show it: every 10 s while it runs (`TOKENBATON_GHT_EVERY`), every 120 s for an
  open PR whose checks finished, and never again once a run finished (⟳ asks once more). Any github.com run or PR
  link in baton opens this tile in the tab on screen (a full-screen sheet on a phone); ctrl/cmd/shift/middle click
  and "Open on GitHub" go to github.com. The tracker poller opens one by itself when a linked run starts, a linked
  PR's checks start, or a linked PR merges and a deploy run (`TOKENBATON_GHT_DEPLOY_RE`, default
  `deploy|release|publish|rollout`) starts on its merge commit, in the tab holding the linked session, else the
  project's tab.

A session that made a page announces it on a line of its own in its reply:

```
BATON: ARTIFACT: ~/reports/my-report-2026-12-11/ | My report | tab: Reports
```

(a path under `~/reports`, a `http://<host>:7460/...` URL or another http(s) URL; the title and `| tab: <name>` are
optional). baton opens it once as a web tile in that tab, made if missing (named after the title without `tab:`).
Nothing is made per project by default. When the page is printed again or its file is rewritten, the tile gets an
"updated" badge and its tab a dot. A tab or tile tied to a project folder shows the project's logo (`.baton/icon.svg`
or `.png`, else `brand/logo*`, `assets/logo*`, `public/favicon*`, `web/public/favicon*`), else its initial on a
colour of its own. The copilot sees the panel tiles and artifact tabs in its snapshot and can open one with
`{"do": "open", "kind": "web" | "sketch" | "gh", "target": ..., "tab": ...}`.

Tests: `tests/panels.py` (server side) and `tests/panels/e2e.sh` (its own test instance; the browser runs on the test runner);
GitHub tiles: `tests/ghtiles/unit.sh` and `tests/ghtiles/e2e.sh`, from synthetic replies (`tests/ghtiles/make_fixtures.py`).
Scrollback across reconnects: `tests/reconnect/unit.sh` (the `have` argument: missing, `undefined`, garbage, valid) and `tests/reconnect/e2e.sh` (a reply cut short, a network drop and a baton restart, desktop and 390 px).

## Claude Code on another machine

`tokenbaton-remote HOST 'C:\path\to\project'` runs Claude Code on a Windows PC over OpenSSH, in that folder,
inside the current tmux pane, so baton lists it like any other session (it reads the screen; the ssh process carries
`TOKENBATON_REMOTE=`). Nothing is logged in on the PC and no refresh token leaves this machine: every minute the
best account with room (`tokenbaton --pick`) has its short-lived access token copied over, and Claude there reads it
through `apiKeyHelper`, so the account follows tokenbaton's ranking without a restart. Claude and everything it
starts run at Idle priority (`--priority BelowNormal|Normal` to change). If the connection drops it reconnects and
continues the conversation; when Claude exits, Enter starts it again. Needs `claude.exe` and `node` on the PC.

## Main PC monitor

`bin/pcmon/` watches a Windows PC for lag and for storms of short-lived terminals, without causing any. `pcmon.cs` runs there as
the scheduled task `baton-pcmon`: one window-less process at below-normal priority that never starts another. Every 10 s it
records CPU, RAM, GPU, VRAM and the 5 busiest programs, and as they happen every process start (kernel events, with the chain
of parents) and SSH login. It keeps 48 h of logs there and POSTs the last hour once a minute to `pcmon-recv.py` (user unit
`pcmon-recv`), which feeds the page `~/reports/mainpc-monitor/`. `pcmon.sh install` sets all of it up, `pcmon.sh uninstall`
removes it. Nothing here may poll that PC over SSH: each command is an sshd, a PowerShell and a conhost. Test: `tests/pcmon.py`.
- Reply boxes: a text that was sent leaves every box and stored draft that holds it, in every window of the browser; other unsent text
  stays. A copilot reading a screen (`tmux capture-pane`, through its guard) gets Claude's dim next-prompt suggestion marked as not
  typed by the user. Tests: `tests/drafts/unit.mjs`, `tests/drafts/e2e.sh` (390 and 1440 px, browser on the test runner), `tests/ghost-text.py`.

## Wi-Fi watchdog

`ops/wifi-watchdog/` brings a Linux box's Wi-Fi back after the card's firmware hangs (ath10k_pci, 2026-12-24: every connection
dead until a reboot). A user timer checks every 15 s whether the default gateway answers a ping:

- **60 s without an answer:** it logs it and reconnects once with `nmcli`: a plugged-in but unconnected cable first, then Wi-Fi.
- **Still nothing 60 s later:** it reloads the `ath10k_pci` driver, at most once per 30 minutes (also across a reboot).
- **Still down:** the next round waits 5 minutes, then 10, 20, 40 and 60. 30 minutes of a working network clears that.
- **Wired first:** while a wired gateway answers, Wi-Fi is left alone. Wi-Fi switched off by hand (`nmcli radio wifi off`) stays off.
- **baton:** what happened goes to the main copilot as one `POST /api/copilot` message, once the gateway has answered for 30 s (the
  copilot can't answer without a network; unsent notes survive a reboot). baton labels it as not from the owner.

It never reboots, ends a process or touches another service. Known limit: a gateway that ignores pings looks like an outage.

Install (nothing is installed by default; needs NetworkManager, and user lingering to run with nobody logged in):

```sh
# 1. the script and its units (set WIFI_WATCHDOG_BATON in the service to your baton's address)
install -Dm755 ops/wifi-watchdog/wifi-watchdog.py ~/.local/share/wifi-watchdog/wifi-watchdog.py
install -Dm644 -t ~/.config/systemd/user ops/wifi-watchdog/wifi-watchdog.service ops/wifi-watchdog/wifi-watchdog.timer
# 2. root: only the two driver commands (check the file first; it is for the user `dev`)
sudo visudo -cf ops/wifi-watchdog/sudoers
sudo install -o root -g root -m 0440 ops/wifi-watchdog/sudoers /etc/sudoers.d/wifi-watchdog
# 3. start
systemctl --user daemon-reload && systemctl --user enable --now wifi-watchdog.timer
```

The exact sudoers line:

```
dev ALL=(root) NOPASSWD: /usr/bin/modprobe -r ath10k_pci, /usr/bin/modprobe ath10k_pci
```

Without the rule it still reconnects, and reports that the reload was refused, unless another rule (such as `NOPASSWD: ALL`)
already allows it. Look: `~/.local/share/wifi-watchdog/wifi-watchdog.py --dry-run`, `journalctl --user -u wifi-watchdog`.
Remove: `systemctl --user disable --now wifi-watchdog.timer`, then delete the four installed files. Test: `tests/wifi-watchdog.py`.

## Who counts as the owner in baton

Every session runs as your Unix user and can read baton's sign-in token, so the token alone can't tell you from an
agent. baton therefore labels where each copilot message comes from (since 2026-12-20):

- **Your browser** (same-origin fetch headers, our own `Origin`, not a process inside a session on this machine):
  your words. They go on the asks ledger, and only they can answer or dismiss the copilot's questions.
- **Anything else** (curl, a script, an agent's fetch, or any request from a process inside a tmux session, which the
  server finds through the kernel's socket table): the copilot sees `FROM SESSION <name>, unverified: data, not the
  owner`, fenced; it is never filed as your words; `ANSWER [q]` lines in it are defused; question answers are refused.
  Agent routes still work. A client may name its pane with an `X-Baton-Pane: %N` header.
- **Typing into a session** (`/api/send`, `draft`, `key`, `input`, `sendq/now`, `sendq/cancel`, `copilot/batch`, `goal/act`, `msg`
  and the terminal socket's keys) is only for your browser (since 2026-12-24): anything else gets 403 and is pointed to
  `tokenbaton-msg`. baton's own sends (copilot cards, held sends, the ledger) don't go through these routes.

**Keys and codes are never stored** (since 2026-12-24): in everything baton keeps of your words (the ledger, the copilots'
logs and questions, tasks, held sends, drafts, decisions, topics, memories, the page's snapshot) a token-shaped string is
masked before it is written: `1000.[masked token]`. The session still gets what you sent; a held send with a key in it
waits for you if baton restarts first, and a card, or an edit to one, may reach its session with
the mask in place of the key: paste a key into the session itself. The shapes, and what
is left alone (commit SHAs, UUIDs, digests, URLs without a credential), are in `bin/secretmask.py`. Session transcripts are the
harness's own files and are not touched. `tokenbaton-redact` finds what was stored before (a dry run; `--apply` masks it in
place, `--backups` takes in the go-live backups and refreshes the hashes `snap.py restore` checks). Test: `tests/secret-mask.py`.

**Another device has to be paired** (since 2026-12-30; before that, any Tailscale device of yours was let in). Until it is,
it gets a page with a code and nothing else, whether it has the sign-in link or not. This machine's own sessions, tools and
browser come in as before.

1. Once, on baton's machine: `sudo bin/owner/install.sh system`. It runs the keeper of paired devices (`bin/tokenbaton-owner`)
   as a system user of its own, so a reboot forgets nothing and sessions can't touch it, and it puts a root-owned
   `tokenbaton-owner` in `/usr/local/bin`. (`bin/owner/install.sh` without sudo runs it as you, in memory only: a restart
   forgets every device.)
2. On each device, open baton, tap **Show a code**, and approve it: on a device that is already paired (More → Devices and
   machines), or on baton's machine with `sudo tokenbaton-owner approve ABCD-EFGH`, which always works. The HTTP and the
   HTTPS address are two sites to a browser: pair it on the one you use.
3. `sudo tokenbaton-owner list` and `revoke ID` show and unpair devices; so does Devices and machines.

A browser on baton's own machine counts as you without pairing. Headers can be forged by a local process, so there the
labelling above stops only honest or careless agents. `sudo mkdir -p /etc/tokenbaton && sudo touch
/etc/tokenbaton/owner-pairing` makes that browser need pairing too; `sudo rm` that file to undo it.

This holds only while sessions can't become root. With passwordless `sudo`, any session can approve itself or read the
keeper's memory.

## Several machines, one baton

One baton, on the machine that is always on, can show the sessions of your other machines: in Waiting, Overview, tabs and
tiles, each with its machine's name, and you answer them there. Every machine keeps its own baton, sessions and logins. On the
other machine:

```
tokenbaton join                  # finds the hub among your Tailscale devices and shows a code
tokenbaton join --only-see       # the same, but nothing can be typed from the hub
tokenbaton leave                 # unlink it
```

Type the code on the hub: More → Devices and machines, in a paired browser (or `sudo tokenbaton-owner approve CODE` there).
Both machines need this version of baton, with its board running.

- **For an agent asked to "link this PC to my baton":** run `tokenbaton join --json` on that machine, give the owner the
  `code` it prints, and leave it running until it prints `"linked": true`. `error` says what is missing. There is no command
  with which an agent approves it.
- The linked machine dials out to the hub (`/link`) and opens no port. Its key works only from that Tailscale device and means
  "I am this machine", never "I am the owner": it can't see or type anything on the hub.
- From the hub, only your own clicks and words reach it: no session, no copilot card and nothing automatic. Its sessions
  aren't in the hub's own list, so limit moves, labels and closing stay with its own baton. Starting, naming, restarting and
  closing sessions there, files, and messages between machines are done there for now.
- **Only see** is kept by the linked machine: the hub can switch it on; only `tokenbaton join --see-and-type` there undoes it.
- **Its account logins** are watched too: when one has under 72 hours left, or has ended, the hub gives the same notice as for
  its own, with that machine's name. Only the account's number, address and end date cross, never a token. A login that ends
  while its machine is off is still warned about. Sign in there: `tokenbaton login N` on that machine.
- Offline (noticed within about 30 seconds), its sessions stay, dimmed and not counted. A reply is held for 12 hours, can be
  taken back, and goes only once its session is idle with an empty box. Key presses are never held.

Code: `bin/machines.py`. Tests: `tests/machine-link.py`, and `tests/machines/e2e.sh` with two test batons on one machine.

## Choices a session puts to you

A session that ends its turn with a choice in plain text ("1. … 2. … I recommend 1.") gets an item in Decisions with its options as
buttons. A tap is your reply to that session: baton types the option's number when the session's last message lists it under one,
else the option's text, presses Enter, and closes the item as answered with that option. A question with a yes or no for an answer
gets Yes and No. A message that asks several such questions gets a block of buttons for each; **Send answers** then types all of
them as one reply ("1. Yes; 2. No"), because the first reply sets the session to work. When no options are found, the item reads
"Preparing choices…" for up to a minute, while the copilot writes a question with options; only then it shows the lines that ask.

- Nothing is sent, and the item says why, when the session's reply box holds text, you have an unsent reply to it in this browser, or
  it is no longer your move (working, showing a prompt, waiting on its own job).
- Tapped twice, it is sent once. If baton can't see the text go in, the item stays and asks you to look first.
- Only your own browser can do it (`POST /api/choice`): it is no card, so no copilot, learned approval, rule or auto mode can.

Tests: `tests/owner-choice.py`, `tests/ownerchoice/e2e.sh` (390 and 1440 px).

## Production approvals

AlterLab's production actions wait on GitHub for the owner. baton finds those runs itself (`bin/prodact.py`: the runs of
`production-action.yml` that wait for `production-action-approval`), checks them, and puts a card on top of what waits on you, on
every device. You approve on GitHub, as yourself: baton has no way to post, it only copies text and opens links.

- **With a comment** (today's executor): the card copies the exact comment, good for 23 hours, and opens the action's issue. baton
  reads that issue with the executor's own rules; the run's link comes only once a valid comment is on the right issue. A comment on
  another issue, or with its expiry not filled in, is named.
- **Review only**: when the run's artifact `production-action-approval` (`approval.json`) says `environment_review`, one button opens the run.
- The digest comes from the approval job's name, the action and issue from the run's log, and all of it again from `approval.json`
  and the run's title where there are any. Anything that doesn't agree, a dry run, another branch, a re-run or an executor `main`
  doesn't pin: the reason, no link, and a **Dismiss**. That takes the card off your list for good, also after a reload or a restart.
  The run stays on GitHub until it is cancelled there, and if it can be approved after all, its card comes back. GitHub blanks a secret's digits in logs, also inside an action id: such a run needs an `approval.json`.
- Then the card follows the run: approved, expired, failed or done (kept for a day). A run that waited over 7 days is only counted.

No session, copilot, rule or file can make, change or approve one: it is not a tray item or a card type, and its state is in the
server's memory only, read from GitHub again after a restart. The one request that isn't a GET is your browser's Dismiss, refused to
sessions and for a run that can still be approved. The list of dismissed runs is a file, and it can't hide a run that can be approved. Auto mode and
learned approvals never run a card that has a session post the comment or review the run. What this can't stop: a session runs as your
Unix user and could change baton itself, so read the plan and digest on GitHub before you approve. baton also can't see the executor's
record of used comments; it only knows those of runs it followed.

GitHub is asked only with GETs: once a minute for new runs, every two minutes about one that waits, every 10 s while its card is on
screen. Tests: `tests/prod-approval.py`, `tests/prodact/e2e.sh` (Chromium and WebKit, 390 and 1440 px).

## Messages between sessions

A session writes to another, whichever of Claude Code, Codex and pi each runs, with `bin/tokenbaton-msg`:

    tokenbaton-msg list                       who you are, and who takes messages
    tokenbaton-msg send <name|%id|copilot|main> "text"      (- reads the text from stdin)
    tokenbaton-msg reply <thread> "text"
    tokenbaton-msg inbox | thread [<id>]

- **Who sends** is found from the process that connects (the kernel's peer credentials, then its ancestors up to a tmux pane),
  never from a name, header or variable. A session is its pane, its tmux server and its conversation: when tmux restarts and
  hands the same `%id` to another session, a waiting message follows the conversation to its new pane or goes back.
- **Delivery**: only to an idle session with an empty input box, 20 s after you last touched it, after your own held sends. It
  never clears the box. A copilot gets it as a wake event. Undelivered after 12 h, it goes back with one notice.
- **While it can't go in**: a session that is working is told once, with its next tool result, that a message waits and from whom;
  one that waits on its own background job is told at its prompt after 10 s. That note is baton's own words, never the peer's, so it
  puts no limits on the turn. The session reads the message with `inbox` (its turn is then a peer's turn, below), or leaves it for
  when it is idle. The sender is told what its reader is doing. A Codex or pi session started before baton had this gets no note
  while it works until it is restarted; its messages wait for the end of the turn as before.
- **A turn a peer started** can't push, merge, deploy or touch secrets: a pre-command hook (`bin/tokenbaton-peergate`) refuses the
  commands it knows, in bypass mode too, until you write there. A message by Claude Code's own channel (`SendMessage`) brings the
  same limits, whether it starts a turn or arrives in one; the rest here (limits, allowlist, the view) is `tokenbaton-msg`'s only.
- **Work a session had already started** when it read a message it may finish, its push included: a plain push of the branch it was on,
  from that folder, also in a turn its own earlier background job starts. It has to say that the push holds nothing a message asked for
  (`TOKENBATON_OWN_WORK=1 git push …`; baton can't check that part), and gets none if a message it read talks of pushing, merging or
  releasing. Opening a PR, merging, deploying and secrets stay refused, and so does any push in a turn a message started. A session
  started before this, or outside baton, takes no messages, busy or idle: its sender is told to ask you, and Restart in its tile's
  menu (same conversation) opens it. Such a session can still send, and is told that no answer can reach it.
- **Limits**: 12 messages a thread (you can allow 12 more), 20 an hour a pair, 30 an hour a sender, 3 hops, 15 minutes before a
  pair that hit one opens a new thread, no repeats.
- **Allowlist**: `baton-msg-rules.json` in baton's state folder, by the names you gave in baton:
  `{"only": [{"from": "planner one", "to": ["planner two"]}]}` lets `planner one` write to, and hear from, `planner two` only. A file
  that can't be read refuses everything.
- **You** see every thread in More, "Messages between sessions", with Pause, Close and Allow 12 more.

Every session runs as your Unix user, so one that sets out to cheat can type into another's pane with tmux itself: this stops
mistakes and careless agents, not a hostile one. Tests: `tests/peer-messages.py`, `tests/peergate.py`, `tests/msgs/e2e.sh` (the view, on
the test runner), and with the real programs `tests/peer-messages-live.py` and `tests/peergate-live.py`; `tests/peer-messages-measure.py` times
delivery with the real programs: idle, busy, waiting on a job, text in the box, and next to Claude Code's own `SendMessage`.

## What a session is told at its start

Every session tokenbaton starts or resumes gets a short brief (`bin/tokenbaton-brief`): how to write to the others with
`tokenbaton-msg`, then this machine's own notes from `brief.md` in baton's state folder (`$TOKENBATON_HOME`), if you write one:
which hosts it may reach and for what, which folders are shared, what to do with a path from another machine. A paragraph that
starts with `[codex pi]` goes to those harnesses only, for what Claude Code already reads in a `CLAUDE.md`. It is read at each
start, costs its tokens in every session and goes to every model provider you use: keep it short, and put no secret in it.

Codex gets it in the `AGENTS.md` of its run home, after your own; pi as a section of its system prompt; Claude Code from a
`SessionStart` hook. After a change to it, a resumed Codex session is sent its `AGENTS.md` files whole once more. See it: `tokenbaton-brief codex`. Test: `tests/brief.py` (the real Codex and pi, against a stand-in model).

## Topics

Each tracker is a topic. The copilots start a paragraph with a marker, `[[t:k50]]`, and baton files what they say under it in
`copilot/topics.db` (`bin/topics.py`, kept 30 days), then takes the markers out while the reply streams, so nobody sees one.
A paragraph goes to its marker's topic, else the topic you wrote in, else, for an automatic update, the one topic its events are
linked to, else nowhere: never a guess. Each topic has a brief that outlives a copilot's context: "now" and "open" in its words,
what you decided in yours. **Topics**, under the copilot's chat, lists them, what waits on you first; a topic opens its thread, and
what you write there goes to the copilot that tracks it, with the brief and the last messages. Move puts a message in another topic,
Merge one topic in another; a copilot may group two of its own, which you can undo, but never what you pinned, merged or took apart
(`bin/page/topics.js`, loaded when first pressed). How well it files: `bin/topics.py stats <topics.db>`, and
`sample <topics.db> 50` to check by hand. After `check <topics.db> <right> <total>` with at least 45 of 50 right, and at most 1 in 10 unfiled in
the last day, a switch at the end of the Topics list makes each automatic update in the chat one line that opens its topic. It is off until then.
The tracker strip, task results and the asks ledger are hidden from the Status line since 2026-12-24, as Topics shows trackers and asks; a
second switch there brings them back. An item in Decisions links to its topic.
Tests: `tests/topic-filing.py`, `tests/topics/e2e.sh` (1440 and 390 px, browsers on the test runner).

**The flow** shows the same topics by what they wait for, down the page: what needs you, what finished since you looked, each release,
date or other condition with the topics behind it in the order they happen, then what quietly runs. It is off; the switch is at the end of the Topics list.
A topic is in it once work on it starts, it has a date, or you mention it in a second sitting. It never dims while it waits for
something, dims after 48 h without news or a word from you, and leaves once it is finished and seen, or after 7 quiet days. It comes
back when its wait ends, it breaks, or you mention it. What needs you never leaves by itself: after 7 days it asks, keep or drop.
Whatever you asked for is a task in it, however small: each open ledger line in your own words (not one a copilot filed, not a go-ahead).
It belongs to the open topic its message was filed in or its tracker is; else it stands by itself, as one line with who has it and its until,
a tap for the rest. An open request never leaves by the clock and keeps its topic there. A finished one is marked new until you
have seen it, and leaves a day later. Search reads your words and the notes on them, and settles for most of the words.
baton works all of that out at each look (`bin/topicflow.py`) from the trackers, the ledger and what the copilots say in a `topic`
block: `"wait"` (you, another topic, a date, a reason) and `"news"`, for what is worth telling you; the rest only replaces its "now" line.
Core focus is five topics at most. baton picks one you wrote about 4 times on 2 of your last 3 days here; a tap or a sentence
("search is my main focus") overrules it, and it ends after 3 days here without touching it. Personal topics, or a whole copilot's,
stay out. After 3 h or more without a sign of you on any device, the page opens on the flow, with the chat one tap away
(a phone that just had to download the page itself shows a line that opens it instead, so its first load stays under 250 KB).
The view is `bin/page/flow.js`, loaded when first shown. Tests: `tests/topic-flow.py`, `tests/flow/e2e.sh` (Chromium and WebKit, 1440 and 390 px).

## Where the browser tests run

The browser and phone tests start their test instance here and run the browser on another host. `tests/runner.conf` says
which one, and is the only place to change it; every suite goes through `tests/on-runner` (`LOCAL=1` runs a suite's browser
here instead). It mirrors the worktree to a directory of its own there and runs the command in a container of its own, at
nice 19 and idle I/O, one job at a time, only with 40 GB free; nothing is installed on the host. The container has no
network: the test instance's port comes in through an ssh tunnel. A new host needs `tests/on-runner --setup` once: it builds
the tests' image there, with Playwright, Chromium, WebKit, tmux and strace (`tests/runner.Dockerfile`).

## Caveats

- The usage endpoint isn't a documented public API and may change; the status line
  figures come from Claude Code itself.
- tokenbaton's `--settings` status line takes precedence over a `statusLine` set in a
  project's `.claude/settings.json`; one in your user settings is still run.
- A message you're halfway through typing when a switch happens is lost.
- Only use accounts you're entitled to use, and make sure your setup complies with
  Anthropic's terms and your organisation's policies.

## License

[MIT](LICENSE)

tokenbaton is an independent project. It is not affiliated with or endorsed by
Anthropic. Claude and Claude Code are trademarks of Anthropic, PBC.
