#!/usr/bin/env python3
"""First process in the test runner's container (tests/on-runner). The container has no network; the test servers' address
(RUNNER_IP) is put on its loopback and each port of RUNNER_PORTS is passed on to /sock/<port>, the end of an ssh tunnel to
the machine the servers run on. So the browser opens the very addresses the servers know themselves by. Then the command
runs in place of this, as uid 1000 without any capability, at nice 19 and idle I/O."""
import asyncio, fcntl, os, socket, struct, sys

ip, ports = os.environ.get("RUNNER_IP", ""), [int(p) for p in os.environ.get("RUNNER_PORTS", "").split()]


def address():
    def req(name, a):
        return struct.pack("16sH2s4s8s", name, socket.AF_INET, b"", socket.inet_aton(a), b"")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        fcntl.ioctl(s, 0x8916, req(b"lo:1", ip))                     # SIOCSIFADDR
        fcntl.ioctl(s, 0x891C, req(b"lo:1", "255.255.255.255"))      # SIOCSIFNETMASK


async def pump(r, w):
    try:
        while data := await r.read(65536):
            w.write(data)
            await w.drain()
        w.write_eof()
    except (OSError, RuntimeError):
        w.close()


async def relay(ready):
    keep = set()          # asyncio itself holds its tasks only weakly: without this an open connection can vanish
    def to(port):
        async def conn(r, w):
            t = asyncio.current_task()
            keep.add(t)
            t.add_done_callback(keep.discard)
            try:
                r2, w2 = await asyncio.open_unix_connection(f"/sock/{port}")
            except OSError:
                w.close()
                return
            await asyncio.gather(pump(r, w2), pump(r2, w))
            w.close()
            w2.close()
        return conn
    for p in ports:
        keep.add(await asyncio.start_server(to(p), ip, p))
    os.write(ready, b"1")
    os.close(ready)
    await asyncio.Event().wait()


if ports:
    address()
    a, b = os.pipe()
    if os.fork() == 0:
        os.close(a)
        asyncio.run(relay(b))
        os._exit(0)
    os.close(b)
    if os.read(a, 1) != b"1":
        sys.exit("runner: the test servers' ports could not be opened in the container")
    os.close(a)
os.setgroups([])
os.setgid(1000)
os.setuid(1000)
os.umask(0o022)
os.nice(19)
os.execvp("ionice", ["ionice", "-c3", *sys.argv[1:]])
