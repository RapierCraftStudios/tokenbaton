#!/usr/bin/env python3
"""baton voice, the GPU-server option (evaluated, not used by baton: see legion.sh): streaming speech-to-text on a GPU
machine of the owner's (Legion), for baton to stream audio to.

Meant to be started over ssh and spoken to on stdin/stdout: no port, nothing listens, the audio only crosses the
ssh link between the owner's own machines and lives in memory for the length of one clip.

  stt-server.py --stdio [--model nemo-parakeet-tdt-0.6b-v2]      serve baton (frames in, JSON lines out)
  stt-server.py --bench clip.wav [--model …]                     time each decode, and a real-time replay of the clip

stdin frames:  1 byte type, 4 bytes clip id (big-endian), 4 bytes length, payload
  S  start   payload: JSON {"lang": "en"}         A  audio  payload: 16 kHz mono int16 little-endian
  E  end (finish: the final text)                 C  cancel (drop the clip)          P  ping
stdout lines:  {"t":"ready","model":…,"device":…,"ms":…}  {"t":"partial","id":…,"text":…,"ms":…}
               {"t":"final","id":…,"text":…,"ms":…,"sec":…}  {"t":"pong"}  {"t":"error","id":…,"msg":…}

How it streams: the model (NVIDIA Parakeet TDT, ~25-60 ms for a sentence on an RTX 3070) decodes the clip's open
stretch again every ~120 ms of new audio and sends the text as a partial. Once the open stretch is longer than 12 s,
the part up to its last pause (≥ 0.3 s of quiet) is decoded one last time and kept, so each decode stays short
however long you talk. The final pass decodes only the open stretch: it lands one decode after you stop.
"""
import json, os, re, struct, sys, threading, time

import numpy as np

SR = 16000
STEP = int(0.12 * SR)            # decode again after this much new audio
FIRST = int(0.35 * SR)           # the first decode, as soon as this much audio is in
BUCKET = SR // 2                 # decodes are padded (silence) to a multiple of 0.5 s: GPU kernels are tuned once per
                                 # length, so a handful of lengths, all tuned at start, keep every decode fast
COMMIT_AFTER = 12 * SR           # an open stretch longer than this keeps its part up to the last pause
FRAME = 480                      # 30 ms, for the pause finder


def load(name):
    t0 = time.time()
    import onnxruntime as ort
    try:
        ort.preload_dlls()       # CUDA / cuDNN from the nvidia-* wheels in this venv
    except Exception:
        pass
    import onnx_asr
    have = ort.get_available_providers()
    prov = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in have]
    # a plain folder (no hub symlinks: onnxruntime refuses external weights that resolve outside the model's folder)
    path = os.path.join(os.environ.get("BATON_STT_MODELS", os.path.expanduser("~/baton-stt/models")), name)
    m = onnx_asr.load_model(name, path, providers=prov)
    sess = next((v for v in vars(getattr(m, "asr", m)).values() if isinstance(v, ort.InferenceSession)), None)
    dev = "cuda" if sess and sess.get_providers()[0] == "CUDAExecutionProvider" else "cpu"

    def rec(a):
        n = -len(a) % BUCKET
        return m.recognize(np.concatenate([a, np.zeros(n, dtype=np.float32)]) if n else a, sample_rate=SR)
    noise = (np.random.randn(COMMIT_AFTER + 2 * SR) * 0.003).astype(np.float32)
    for n in range(BUCKET, len(noise) + 1, BUCKET):         # warm: tune the GPU kernels for every length a decode can have
        rec(noise[:n])
    return rec, dev, int((time.time() - t0) * 1000)


def last_pause(a, lo, hi):
    """sample index in the middle of the latest ≥0.3 s quiet run between lo and hi, or -1"""
    n = (hi - lo) // FRAME
    if n < 10:
        return -1
    e = np.sqrt((a[lo:lo + n * FRAME].reshape(n, FRAME) ** 2).mean(axis=1))
    quiet = e < max(0.008, np.percentile(e, 20) * 2)
    run = 0
    for i in range(n - 1, -1, -1):
        run = run + 1 if quiet[i] else 0
        if run >= 10:
            j = i
            while j + 1 < n and quiet[j + 1]:
                j += 1
            return lo + ((i + j) // 2) * FRAME + FRAME // 2
    return -1


# what the model makes of a breath or a click at the very start
JUNK = re.compile(r"^\s*(mm+-?hmm+|uh+|um+|hmm+|ah+|oh)[.!?]?\s*$", re.I)


class Clip:
    def __init__(self, cid, lang):
        self.id, self.lang = cid, lang
        self.buf = np.zeros(SR * 60, dtype=np.float32)
        self.len = 0
        self.commit = 0            # samples before this are decoded for good
        self.kept = []             # their text
        self.decoded = 0           # len at the last partial
        self.ended = self.cancelled = False
        self.t_first = None

    def add(self, pcm):
        a = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
        if self.len + len(a) > len(self.buf):
            self.buf = np.concatenate([self.buf, np.zeros(max(len(a), SR * 60), dtype=np.float32)])
        self.buf[self.len:self.len + len(a)] = a
        self.len += len(a)


class Server:
    def __init__(self, rec, out):
        self.rec, self.out = rec, out
        self.clip = None
        self.cv = threading.Condition()
        self.olock = threading.Lock()
        threading.Thread(target=self.loop, daemon=True).start()

    def send(self, **m):
        with self.olock:
            self.out.write(json.dumps(m) + "\n")
            self.out.flush()

    def text(self, a):
        if len(a) < int(0.1 * SR) or np.abs(a).max() < 0.01:
            return ""
        return " ".join(self.rec(a).split())

    def loop(self):
        while True:
            with self.cv:
                while True:
                    c = self.clip
                    if c and not c.cancelled and (c.ended or (c.len >= FIRST and c.len - c.decoded >= STEP)):
                        break
                    self.cv.wait()
                end, n = c.ended, c.len
            t0 = time.time()
            try:
                if not end and n - c.commit > COMMIT_AFTER:          # keep the part up to the last pause
                    p = last_pause(c.buf, c.commit, n - SR)
                    p = p if p > 0 else n - SR
                    c.kept.append(self.text(c.buf[c.commit:p]))
                    c.commit = p
                tail = self.text(c.buf[c.commit:n])
                if not end and n < 2 * SR and JUNK.match(tail):
                    tail = ""
                text = " ".join(x for x in c.kept + [tail] if x)
            except Exception as e:
                self.send(t="error", id=c.id, msg=f"{type(e).__name__}: {e}")
                with self.cv:
                    if self.clip is c:
                        self.clip = None
                continue
            ms = int((time.time() - t0) * 1000)
            with self.cv:
                if c.cancelled or self.clip is not c:
                    continue
                c.decoded = n
                if end:
                    self.clip = None
                    self.send(t="final", id=c.id, text=text, ms=ms, sec=round(n / SR, 2))
                    continue
            self.send(t="partial", id=c.id, text=text, ms=ms, at=round(n / SR, 2))

    def frame(self, typ, cid, payload):
        with self.cv:
            c = self.clip
            if typ == b"S":
                if c:
                    c.cancelled = True
                lang = (json.loads(payload or b"{}") or {}).get("lang", "en")
                self.clip = Clip(cid, lang)
            elif typ == b"A" and c and c.id == cid and not c.ended:
                c.add(payload)
            elif typ == b"E" and c and c.id == cid:
                c.ended = True
            elif typ == b"C" and c and c.id == cid:
                c.cancelled = True
                self.clip = None
            elif typ == b"P":
                self.send(t="pong")
            self.cv.notify()


def read_exact(f, n):
    b = b""
    while len(b) < n:
        x = f.read(n - len(b))
        if not x:
            return None
        b += x
    return b


def stdio(name):
    out = sys.stdout
    sys.stdout = sys.stderr                                  # library chatter never mixes into the protocol
    rec, dev, ms = load(name)
    srv = Server(rec, out)
    srv.send(t="ready", model=name, device=dev, ms=ms)
    inp = sys.stdin.buffer
    while True:
        h = read_exact(inp, 9)
        if h is None:
            return
        typ, cid, n = h[:1], struct.unpack(">I", h[1:5])[0], struct.unpack(">I", h[5:9])[0]
        payload = read_exact(inp, n) if n else b""
        if payload is None:
            return
        srv.frame(typ, cid, payload)


def bench(name, wav):
    import soundfile as sf
    a, sr = sf.read(wav, dtype="float32")
    if a.ndim > 1:
        a = a.mean(axis=1)
    assert sr == SR, "give a 16 kHz clip"
    rec, dev, ms = load(name)
    print(f"model {name} on {dev}: loaded + warmed in {ms} ms")
    for sec in (0.5, 1, 2, 5, len(a) / SR):
        n = int(sec * SR)
        ts = []
        for _ in range(5):
            t0 = time.time(); txt = rec(a[:n]); ts.append((time.time() - t0) * 1000)
        print(f"  {sec:5.1f} s of audio: {np.median(ts):6.1f} ms  · {txt!r}")
    # real-time replay through the server, 100 ms chunks
    lines = []

    class Out:
        def write(self, s):
            lines.append((time.time(), s))

        def flush(self):
            pass
    srv = Server(rec, Out())
    t0 = time.time()
    srv.frame(b"S", 1, b'{"lang":"en"}')
    pcm = (np.clip(a, -1, 1) * 32767).astype("<i2").tobytes()
    for i in range(0, len(pcm), 3200):
        target = t0 + (i // 2) / SR
        time.sleep(max(0, target - time.time()))
        srv.frame(b"A", 1, pcm[i:i + 3200])
    t_end = time.time()
    srv.frame(b"E", 1, b"")
    while not any('"final"' in s for _, s in lines):
        time.sleep(0.005)
    onset = next(i for i in range(0, len(a), 160) if np.abs(a[i:i + 160]).max() > 0.05) / SR
    first = next((t, s) for t, s in lines if json.loads(s).get("text"))
    fin = next((t, s) for t, s in lines if '"final"' in s)
    print(f"  replay: speech starts at {onset:.2f} s · first words at {first[0] - t0:.2f} s ({(first[0] - t0 - onset) * 1000:.0f} ms after onset): "
          f"{json.loads(first[1])['text']!r}")
    print(f"  replay: {sum(1 for _, s in lines if 'partial' in s)} partials · final {(fin[0] - t_end) * 1000:.0f} ms after the end: {json.loads(fin[1])['text']!r}")


if __name__ == "__main__":
    args = sys.argv[1:]
    model = args[args.index("--model") + 1] if "--model" in args else "nemo-parakeet-tdt-0.6b-v2"
    if "--bench" in args:
        bench(model, args[args.index("--bench") + 1])
    elif "--stdio" in args:
        stdio(model)
    else:
        print(__doc__)
