"""baton's warnings and errors, kept in a small file of their own (loaded by tokenbaton-board-web).

The journal is shared with every other service and lost baton's history after two days (audit of 2026-12-22). What baton
writes to stderr still goes there, and each line also goes, with its time, into $TOKENBATON_HOME/baton-errors.log. At half
the cap that file becomes baton-errors.log.1, in place of the one before: the two together never pass the cap."""
import os, sys, threading, time

CAP = 5 * 1000 * 1000           # bytes, both files together (owner 2026-12-24)
LINE_MAX = 4000                 # characters of one line


class Tee:
    """a stand-in for sys.stderr. The file never breaks or holds up what is printed: when it can't be written (a full
    disk), the journal alone has the line"""

    def __init__(self, out, path, cap=CAP):
        self.out, self.path, self.half = out, path, cap // 2
        self._fh, self._size, self._lock, self._tls = None, 0, threading.Lock(), threading.local()

    def __getattr__(self, k):                       # fileno, encoding, isatty…: the real one's
        return getattr(self.out, k)

    def write(self, s):
        n = self.out.write(s)
        # print() writes its arguments one by one: a line is kept once it is whole, each thread its own
        *lines, rest = (getattr(self._tls, "part", "") + s).split("\n")
        self._tls.part = rest[:LINE_MAX]
        lines = [l for l in lines if l.strip()]
        if lines:
            self._keep(lines)
        return n

    def flush(self):
        self.out.flush()

    def _keep(self, lines):
        t = time.strftime("%Y-%m-%d %H:%M:%S ")
        with self._lock:
            try:
                for l in lines:
                    b = (t + l[:LINE_MAX] + "\n").encode("utf-8", "replace")
                    if self._fh is None:
                        self._open()
                    if self._size and self._size + len(b) > self.half:
                        self._close()
                        os.replace(self.path, self.path + ".1")
                        self._open()
                    self._fh.write(b)
                    self._size += len(b)
            except OSError:
                self._close()

    def _open(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self._fh = open(os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "ab", buffering=0)
        self._size = os.fstat(self._fh.fileno()).st_size

    def _close(self):
        fh, self._fh = self._fh, None
        try:
            fh and fh.close()
        except OSError:
            pass


def start(path):
    """from now on stderr is kept in path too"""
    if not isinstance(sys.stderr, Tee):
        sys.stderr = Tee(sys.stderr, path)
