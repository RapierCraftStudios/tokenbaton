#!/usr/bin/env bash
# Checks the installed /etc/sudoers.d/dev-agents from dev's side. Uses only 'sudo -n': it never prompts, and every
# command it expects to be refused is harmless even if it were wrongly let through. Run as dev, after the install.
set -u
pass=0 fail=0
ok()  { echo "PASS  $*"; pass=$((pass+1)); }
bad() { echo "FAIL  $*"; fail=$((fail+1)); }
[[ "$(id -un)" == dev ]] || { echo "run as dev" >&2; exit 2; }

list="$(sudo -n -l 2>&1)"
if grep -q 'NOPASSWD: ALL' <<<"$list"; then bad "sudo -l still shows NOPASSWD: ALL (old rule not removed?)"; else ok "no NOPASSWD: ALL"; fi
grep -q 'timestamp_timeout=0' <<<"$list" && ok "timestamp_timeout=0 applies to dev" || bad "timestamp_timeout=0 missing"
for c in '/usr/bin/tailscale serve status' '/usr/bin/tailscale serve --bg --https=7464 http://127.0.0.1:7472' \
         '/usr/bin/tailscale serve --https=7464 off' '/usr/bin/tailscale serve --bg --https=7420 http://127.0.0.1:7420' \
         '/usr/bin/tailscale serve --https=7420 off' '/usr/bin/systemctl start docker' '/usr/bin/fstrim -v /'; do
  tr -d '\\' <<<"$list" | tr -s ' \n' ' ' | grep -qF -- "$c" && ok "listed: $c" || bad "not listed: $c"
done

refused() {  # the command must be refused for want of a password
  local out; out="$(sudo -n "$@" 2>&1 >/dev/null)" && { bad "ran without a password: $*"; return; }
  grep -qi 'password is required' <<<"$out" && ok "needs password: $*" || bad "refused for another reason ($out): $*"
}
refused true
refused id -u
refused sh -c true
refused env true
refused journalctl -n 1 --no-pager
refused systemctl start sshd.service
refused tailscale serve --https=7999 off
refused tailscale serve --https=7464 off --yes
command -v tokenbaton-owner >/dev/null && refused "$(command -v tokenbaton-owner)" list

sudo -n tailscale serve status >/dev/null 2>&1 && ok "runs without a password: tailscale serve status" \
  || bad "tailscale serve status was refused"

echo "$pass passed, $fail failed"; [[ $fail -eq 0 ]]
