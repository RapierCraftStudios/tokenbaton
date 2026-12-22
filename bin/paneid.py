"""Which session a pane id means, across tmux servers (loaded by tokenbaton-board-web and tokenbaton-asks).

tmux never gives a pane's id to another pane while its server runs, but every new server counts from %0 again. After the
restart of 2026-12-22 15:00 the new %6 was another session, and everything baton had stored about the old %6 (ledger
lines, trackers, tasks, watches, held sends, tiles) was silently about the new one.

So a session is its pane id AND its tmux server. In stored state:
  %6              the pane %6 of the server running now
  %6@1797931834   the %6 of an earlier server, the one started at that time ("@0": some earlier one). Gone for good: it
                  equals no live pane's id, tmux knows no such target, and nothing turns it back into a bare id
A file that holds pane ids records the server ("<start time>:<pid>") its bare ids belong to. Under any other server every
bare id in it is retired (stamped) before anything reads or adds to it."""
import re, subprocess

LIVE = re.compile(r"%\d{1,6}")
GONE = re.compile(r"(%\d{1,6})@\d+")
REF = re.compile(r"(session[: ])?(%\d{1,6})")          # a stored reference: "%6", a tracker's "session:%6" or "session %6"
SRV = re.compile(r"\d+:\d+")
FMT = "#{start_time}:#{pid}"                              # tmux's own word for the server, in any format


def server(args=()):
    """the server running on baton's own socket ('' : none, or tmux gave no answer). args: tmux's -L ...; without them the
    default socket by name, so a caller inside another tmux server never takes that one for baton's"""
    try:
        r = subprocess.run(["tmux", *(args or ("-L", "default")), "display-message", "-p", FMT],
                           capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    s = r.stdout.strip()
    return s if r.returncode == 0 and SRV.fullmatch(s) else ""


def start(srv):
    """when this server started (epoch seconds)"""
    return int(srv.split(":")[0]) if srv and SRV.fullmatch(srv) else 0


def live(pid):
    """a bare pane id: of the server running now"""
    return bool(LIVE.fullmatch(str(pid or "")))


def gone(pid):
    return bool(GONE.fullmatch(str(pid or "")))


def bare(pid):
    return str(pid or "").split("@")[0]


def show(text):
    """for people and copilots: '%6@1797931834' reads '%6 (gone)'"""
    return GONE.sub(r"\1 (gone)", str(text))


def retire(ref, old):
    """a stored reference, stamped with the server it belonged to (old: that server, or '' when nobody knows which)"""
    m = REF.fullmatch(ref) if isinstance(ref, str) else None
    return f"{ref}@{start(old)}" if m else ref


def walk(o, old):
    """o with every reference in it retired, keys too. Text that merely mentions a pane stays as it was written"""
    if isinstance(o, dict):
        return {retire(k, old): walk(v, old) for k, v in o.items()}
    if isinstance(o, list):
        return [walk(v, old) for v in o]
    return retire(o, old)
