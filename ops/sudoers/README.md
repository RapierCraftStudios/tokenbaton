# dev-agents: a narrow sudo allowlist for agent sessions

Owner decision 2026-12-20: every agent session (Claude, Codex, baton tiles) runs as `dev`. With
`dev ... NOPASSWD: ALL`, any of them can do anything as root without asking, including approving its own
owner pairing (`tokenbaton-owner approve`, whose whole proof is "only root can do this").
`dev-agents` keeps a few exact commands passwordless and puts everything else behind dev's password.

Nothing here is installed. The owner installs it from a console (steps below). Sessions never run `sudo` to install it.

## What sessions used sudo for (Arch, 2026-11-20 → 2026-12-20)

Sources: every Claude and Codex transcript changed in the last 30 days (`~/.claude*/projects`, `~/.codex/sessions`,
~15 GB). dev cannot read the system journal, so `journalctl _COMM=sudo` showed only today's 3 lines, and `~/.bash_history`
has no sudo at all. Of 746 transcript mentions, 373 ran on other hosts over ssh and ~280 were text (commit messages,
docs, heredocs). The rest ran here:

| Calls | What | Verdict |
|---:|---|---|
| 19 | `sudo -n true` / `sudo -ln` probes ("do I have root?") | refused now; the probe then gives the right answer |
| 9 | AlterLab repo scripts as root: `backup-relay-fixture/run.sh`, `infra/ci-runner/entrypoint.sh`, `netcup-pitr…`, `provision-cutover-key.sh` | **password**: a repo script any session can edit, run as root, is root for everyone. Tests belong on Legion anyway |
| 7 | `tailscale serve` on/off/status: baton test door 7464→7472, live door 7465→7471, SpectraCut 7420 | **passwordless** for status, 7464 and 7420, exact arguments; the live door 7465 stays the owner's |
| 6 | `~/.local/bin/py-spy dump --pid <baton>` | **password**: binary in a dev-writable path, and it reads any process's memory |
| 5 | sshd hardening (`tee /etc/ssh/sshd_config.d/…`, `sshd -t/-T`, `systemctl reload sshd`) | **password** (admin change) |
| 5 | packet capture: `tcpdump -ni tailscale0`, python sniffers from scratch dirs | **password** |
| 4 | `systemctl start docker` / `service docker start` | **passwordless** (start only) |
| 3 | `rm -rf` of root-owned leftovers (lean worktrees, `/tmp/relay-fixture-*`) | **password** |
| 3 | `journalctl -u earlyoom/sshd`, `journalctl _PID=…` | **password** (journalctl runs a pager, i.e. a shell). Optional instead: add dev to `systemd-journal`, below |
| 3 | `chown nobody` / `sudo -u nobody sh -c` test fixtures | **password** |
| 3 | `fstrim -v /` | **passwordless**, exact |
| 2 | `dmesg` | password; `journalctl -k` with the optional group |
| 2 | `iptables -I DOCKER-USER/INPUT` | **password** |
| 1 each | `renice 19 -p`, `nice -n -15 … python`, `ls /opt/alterlab/backups` | **password** |

## What stays passwordless (`dev-agents`)

```
/usr/bin/tailscale serve status
/usr/bin/tailscale serve --bg --https=7464 http://127.0.0.1:7472   # bin/tokenbaton-board-test start --https
/usr/bin/tailscale serve --https=7464 off                          # … and its stop
/usr/bin/tailscale serve --bg --https=7420 http://127.0.0.1:7420   # SpectraCut preview
/usr/bin/tailscale serve --https=7420 off
/usr/bin/systemctl start docker   (and docker.service)
/usr/bin/fstrim -v /
```

Exact paths and arguments: one more or different argument and sudo asks for the password. Also
`Defaults:dev timestamp_timeout=0`: a password the owner types is never reused by a later sudo (sessions share the user
and its panes). To allow a 1-minute reuse instead, change it to `timestamp_timeout=1`.

Holes this does **not** close (owner decisions, not changed here):
- dev is in the **`docker`** group, which is root-equivalent (`docker run -v /:/host …`). Removing it breaks every
  local container workflow; the alternative is rootless Docker or a docker-socket proxy.
- `tailscale` operator rights, polkit rules for `wheel`: unchanged (polkit already asks for a password).

## Before you start

1. **Know dev's password.** With `NOPASSWD: ALL` it may never have been typed. Check it at the console now:
   `sudo -k; sudo -v` (prompts; must succeed). If you don't know it, set it first: `sudo passwd dev`.
2. Keep a root shell open in a second terminal until the tests pass: `sudo -i`. If anything goes wrong you revert from there.

## Install (owner, at the console, from the tokenbaton checkout on main)

```sh
cd ~/Projects/tokenbaton && git pull --ff-only
cat ops/sudoers/dev-agents                       # read what you are installing (the checkout is dev-writable)
sudo visudo -cf ops/sudoers/dev-agents           # must say "parsed OK"
sudo install -o root -g root -m 0440 ops/sudoers/dev-agents /etc/sudoers.d/dev-agents

# find the old blanket rule(s): a dev or %wheel line with NOPASSWD: ALL
sudo grep -rnE 'NOPASSWD' /etc/sudoers /etc/sudoers.d/
#   if it is in its own file (e.g. /etc/sudoers.d/10-dev):
sudo mkdir -p /root/sudoers-disabled && sudo mv /etc/sudoers.d/<that-file> /root/sudoers-disabled/
#   if it is a line in /etc/sudoers (e.g. '%wheel ALL=(ALL:ALL) NOPASSWD: ALL'): comment it out with
sudo visudo
#   (keep '%wheel ALL=(ALL:ALL) ALL' if it is there: it asks for a password)

sudo visudo -c                                   # whole config: every file "parsed OK"
```

## Test plan

1. In a **new** terminal as dev (not the root shell): `~/Projects/tokenbaton/ops/sudoers/test.sh`.
   It uses only `sudo -n` (never prompts) and checks that:
   - `sudo -l` shows no `NOPASSWD: ALL`, does show the seven commands above, and applies `timestamp_timeout=0`;
   - `true`, `id -u`, `sh -c true`, `env true`, `journalctl -n 1`, `systemctl start sshd`,
     `tailscale serve --https=7999 off`, the 7464 command with an extra argument, and `tokenbaton-owner list`
     are each refused with "a password is required";
   - `tailscale serve status` runs. Expected last line: `N passed, 0 failed`.
2. The real path: `bin/tokenbaton-board-test start --https`, open the printed `https://…:7464/` URL, then
   `bin/tokenbaton-board-test stop`; neither may prompt.
3. Password path: `sudo true` prompts, accepts dev's password; a second `sudo true` right after prompts again.
4. Owner pairing: `sudo -n tokenbaton-owner approve X` from any agent pane fails with "a password is required".
5. When all pass, close the root shell.

## Revert

From the root shell (or `sudo` with dev's password):

```sh
mv /root/sudoers-disabled/<that-file> /etc/sudoers.d/   # or undo the visudo edit
rm /etc/sudoers.d/dev-agents
visudo -c
```

## Optional: read the system journal without sudo

`sudo usermod -aG systemd-journal dev` (takes effect at the next login). Every session can then read all system logs
(`journalctl -u …`, `journalctl -k` for dmesg) but change nothing. Logs can hold secrets, so it is your call.
