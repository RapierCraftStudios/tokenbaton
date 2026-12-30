#!/usr/bin/env bash
# Install, enable and start the keeper of paired devices and linked machines (bin/tokenbaton-owner).
#   sudo bin/owner/install.sh system   the keeper as a system user of its own: pairings survive a reboot, and sessions can't
#                                      touch them. Also puts a root-owned tokenbaton-owner in /usr/local/bin, which
#                                      `sudo tokenbaton-owner approve CODE` needs. Devices paired before have to pair again
#   bin/owner/install.sh               the keeper as your own user, in memory only: a restart forgets every pairing
# Remove the system one: sudo systemctl disable --now tokenbaton-owner; sudo rm /etc/systemd/system/tokenbaton-owner.service
set -eu
here=$(cd "$(dirname "$0")" && pwd)
bin=$(cd "$here/.." && pwd)/tokenbaton-owner
if [ "${1:-}" = system ]; then
  [ "$(id -u)" = 0 ] && [ -n "${SUDO_UID:-}" ] && [ "$SUDO_UID" != 0 ] || { echo "run it with sudo, as the user whose baton this is: sudo $0 system" >&2; exit 2; }
  install -o root -g root -m 755 "$bin" /usr/local/bin/tokenbaton-owner
  sed -e "s|%UID%|$SUDO_UID|" "$here/tokenbaton-owner.service" >/etc/systemd/system/tokenbaton-owner.service
  systemctl daemon-reload
  systemctl enable tokenbaton-owner.service
  systemctl restart tokenbaton-owner.service
  for _ in $(seq 25); do /usr/local/bin/tokenbaton-owner status >/dev/null 2>&1 && break; sleep 0.2; done
  exec /usr/local/bin/tokenbaton-owner status
fi
dst=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
mkdir -p "$dst"
sed -e "s|^ExecStart=.*|ExecStart=$bin keeper|" "$here/tokenbaton-owner-keeper.service" >"$dst/tokenbaton-owner-keeper.service.new"
mv "$dst/tokenbaton-owner-keeper.service.new" "$dst/tokenbaton-owner-keeper.service"
systemctl --user daemon-reload
systemctl --user enable --now tokenbaton-owner-keeper.service
for _ in $(seq 20); do "$bin" status >/dev/null 2>&1 && break; sleep 0.2; done
"$bin" status
