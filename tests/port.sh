# Ports for test servers, for a suite to source from the repo's root:  . tests/port.sh; PORT="$(free_port "$PORT")"
# Never "ss | grep -q": grep leaves at its match, ss can die of SIGPIPE, and under pipefail the taken port then looks free
# (10 of 300 tries on an idle machine). Nothing is piped here. tests/port-check.sh checks this file and every suite.

# is something listening on port $1, on any address?
port_taken() { [[ -n "$(ss -Hltn "sport = :$1" 2>/dev/null)" ]]; }
# port $1, or the next free one $2 (10) further; never the real baton's
free_port() { local p="$1"; while port_taken "$p" || [[ "$p" =~ ^(7461|7465|7471)$ ]]; do p=$((p + ${2:-10})); done; echo "$p"; }
# is port $1 held by the systemd user unit $2 (its main process)?
port_held_by() {
  local pid; pid="$(systemctl --user show -p MainPID --value "$2" 2>/dev/null)"
  [[ "$pid" =~ ^[1-9][0-9]*$ && "$(ss -Hltnp "sport = :$1" 2>/dev/null)" == *"pid=$pid,"* ]]
}
