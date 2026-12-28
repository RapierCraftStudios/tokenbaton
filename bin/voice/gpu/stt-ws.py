#!/usr/bin/env python3
"""baton voice, GPU server on localhost: streaming speech-to-text over a WebSocket, for a browser on the SAME machine
(Legion: Windows Chrome / the Electron app reach ws://127.0.0.1:7471 through WSL2 localhost forwarding; no network hop).

  stt-ws.py [--port 7471] [--model nemo-parakeet-tdt-0.6b-v2] [--origins 'a,b'] [--window 600] [--no-graph] [--idle-unload SECS]
  stt-ws.py --bench clip.wav              decode times by audio length + a real-time replay (no socket)

Protocol (one connection = one dictation at a time; a new "start" cancels the previous clip)
  client -> server   text   {"t":"start","lang":"en"}  {"t":"end"}  {"t":"cancel"}  {"t":"ping"}
                     binary 16 kHz mono int16 little-endian PCM, any frame size (baton sends 50 ms = 1600 bytes)
  server -> client   {"t":"ready","model","device","window"}   on connect (and to every connection when a load finishes)
                     {"t":"loading","model"}   instead, while the model loads (--idle-unload: on demand); clips wait for it
                     {"t":"partial","text","ms","at"}  {"t":"final","text","ms","sec"}  {"t":"pong"}  {"t":"error","msg"}
  (stt-server.py's stdio protocol, as JSON over WebSocket; its commit logic is reused as is)

Security: binds 127.0.0.1 only. Any local process could connect, so a web page is kept out by an Origin allow-list (the baton
origins; a browser always sends Origin and a page cannot forge it) and a Host check (DNS rebinding). No Origin = not a browser
(a local script): allowed, it can reach the socket anyway. Audio lives in memory for the length of one clip, never written.

Engine: Parakeet TDT 0.6B on CUDA. The encoder runs as a CUDA graph over a FIXED window (default 6 s = 600 feature frames,
see fix-encoder.py): ~15 ms whatever the audio length, because the graph is one launch instead of ~8000. The decoder/joint
(35 MB, one tiny call per frame) runs on the CPU: no GPU round trip per step. The open stretch of a clip is decoded again every
~100 ms of new audio; a stretch longer than ~5 s keeps its part up to the last pause (so it always fits the window).

On demand (--idle-unload SECS): the model is dropped after SECS with no audio (its GPU memory with it) and loaded again by the
next connection or clip, which waits 7-10 s for it. 0 (the default; Legion, and the Main PC since 2026-12-28) keeps it loaded.
"""
import asyncio, fnmatch, importlib.util, json, os, re, sys, threading, time

# one BLAS thread: the decoder is ~75 small matrix-vector products per update, and a BLAS pool spread over every core
# made them 74 ms (p95 200 ms, worse on a loaded Legion) where one thread takes 3 ms. Set before numpy loads.
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("stt_stdio", os.path.join(HERE, "stt-server.py"))
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)                    # last_pause, JUNK, SR (the commit logic of the stdio server)
SR = base.SR
STEP = int(0.04 * SR)                            # decode again after this much new audio: an update costs ~25-40 ms,
                                                 # so the GPU stays busy while you talk (a laptop GPU idling between
                                                 # bursts clocks down: the encoder took 37 ms paced at 100 ms, 15 back to
                                                 # back). Measured on Legion: 25 ms steps were slower to first words (396
                                                 # ms median against 364), the decodes crowding each other
FIRST = int(0.20 * SR)                           # the first decode, as soon as this much audio is in
PAD = np.zeros(int(float(os.environ.get("BATON_STT_PAD", "0.3")) * SR), dtype=np.float32)
MAX_CLIP = 600 * SR                             # 10 min; the page hands longer clips to the in-browser model

# what the model makes of a click or a breath before the first word; held back while the clip is young (the final keeps whatever is real)
FILLER = re.compile(r"^\s*(mm+|yeah|yes|huh|uh-huh|the|a|i|oh|okay|hey|hi|eh|ah)[.!?,]?\s*$", re.I)

DEFAULT_ORIGINS = ["http://100.105.62.23:7461", "https://archlinux.tail4dc289.ts.net:7465"]


class Parakeet:
    """Parakeet TDT greedy decoding: fixed-window CUDA-graph encoder + CPU decoder/joint"""

    def __init__(self, name, window=600, graph=True):
        import onnxruntime as ort
        import onnx_asr
        from onnx_asr.preprocessors.preprocessor import OnnxPreprocessor
        try:
            ort.preload_dlls()
        except Exception:
            pass
        self.ort = ort
        d = os.path.join(os.environ.get("BATON_STT_MODELS", os.path.expanduser("~/baton-stt/models")), name)
        so = ort.SessionOptions()
        so.log_severity_level = 3
        fixed = os.path.join(d, f"encoder-fixed-{window}.onnx")
        self.window, self.graph = window, graph and os.path.exists(fixed)
        cuda = {"cudnn_conv_algo_search": "HEURISTIC", "enable_cuda_graph": "1" if self.graph else "0"}
        self.enc = ort.InferenceSession(fixed if self.graph else os.path.join(d, "encoder-model.onnx"), so,
                                        providers=[("CUDAExecutionProvider", cuda), "CPUExecutionProvider"])
        self.dev = "cuda" if self.enc.get_providers()[0] == "CUDAExecutionProvider" else "cpu"
        # features and the decoder/joint on the CPU (below: numpy, from the model's own weights)
        so2 = ort.SessionOptions()
        so2.log_severity_level = 3
        so2.intra_op_num_threads = 1
        so2.inter_op_num_threads = 1
        self.prep = OnnxPreprocessor("nemo128", {"providers": ["CPUExecutionProvider"], "sess_options": so2})
        ref = onnx_asr.load_model(name, d, providers=["CPUExecutionProvider"]).asr   # vocab, blank, sizes: the library's own
        self.vocab, self.vsize, self.blank = ref._vocab, ref._vocab_size, ref._blank_idx
        self.pc = {}
        self.load_decoder(os.path.join(d, "decoder_joint-model.onnx"))
        self.To = (window - 1) // 8 + 1
        if self.graph:
            self.io = self.enc.io_binding()
            self.xg = ort.OrtValue.ortvalue_from_numpy(np.zeros((1, 128, window), np.float32), "cuda", 0)
            self.lg = ort.OrtValue.ortvalue_from_numpy(np.array([window], np.int64), "cuda", 0)
            self.og = ort.OrtValue.ortvalue_from_shape_and_type([1, 1024, self.To], np.float32, "cuda", 0)
            self.ol = ort.OrtValue.ortvalue_from_shape_and_type([1], np.int64, "cuda", 0)
            self.io.bind_ortvalue_input("audio_signal", self.xg)
            self.io.bind_ortvalue_input("length", self.lg)
            self.io.bind_ortvalue_output("outputs", self.og)
            self.io.bind_ortvalue_output("encoded_lengths", self.ol)
        self.max_samples = window * 160 - 400
        self.rec(np.random.randn(SR * 2).astype(np.float32) * 0.01)      # capture the graph, warm the CPU sessions
        self.rec(np.random.randn(SR // 2).astype(np.float32) * 0.01)

    def encode(self, feats, n):
        """feats (1,128,n) -> (frames, 1024) encoder output for the n valid input frames"""
        if not self.graph:
            e, el = self.enc.run(["outputs", "encoded_lengths"], {"audio_signal": feats, "length": np.array([n], np.int64)})
            return e[0].T[:int(el[0])]
        x = np.zeros((1, 128, self.window), np.float32)
        x[:, :, :n] = feats
        self.xg.update_inplace(x)
        self.lg.update_inplace(np.array([n], np.int64))
        self.enc.run_with_iobinding(self.io)
        return self.og.numpy()[0].T[:(n - 1) // 8 + 1]

    def load_decoder(self, path):
        """Decoder + joint of Parakeet TDT as numpy: embed -> 2-layer LSTM -> pred proj; joint = relu(enc + pred) @ W.
        onnxruntime runs the whole decoder_joint graph per frame (the LSTM too) at 1-2.3 ms a call on the CPU; here the
        prediction network runs once per emitted token (and is remembered across the re-decodes of a clip), the joint once per frame."""
        import onnx
        from onnx import numpy_helper
        m = onnx.load(path)
        w = {i.name: numpy_helper.to_array(i) for i in m.graph.initializer}
        self.embed = w["decoder.prediction.embed.weight"]
        # ONNX LSTM gate order: i, o, f, c.  one matrix per layer: [W | R] @ [x; h] + (Wb + Rb)
        self.lstm = []
        for W, R, B in (("205", "206", "207"), ("225", "226", "227")):
            WR = np.ascontiguousarray(np.concatenate([w["onnx::LSTM_" + W][0], w["onnx::LSTM_" + R][0]], axis=1))
            b = w["onnx::LSTM_" + B][0]
            self.lstm.append((WR, b[:2560] + b[2560:]))
        self.We, self.be = w["onnx::MatMul_228"], w["joint.enc.bias"]
        self.Wp, self.bp = w["onnx::MatMul_229"], w["joint.pred.bias"]
        self.Wj, self.bj = w["onnx::MatMul_230"], w["joint.joint_net.2.bias"]

    @staticmethod
    def _sig(x):
        return 1.0 / (1.0 + np.exp(-x))

    def pred(self, tok, st):
        """one prediction-network step -> (projected output (640,), new state)"""
        x = self.embed[tok]
        new = []
        for k, (WR, b) in enumerate(self.lstm):
            h, c = st[k]
            g = WR @ np.concatenate([x, h]) + b
            i, o, f, cc = self._sig(g[:640]), self._sig(g[640:1280]), self._sig(g[1280:1920]), np.tanh(g[1920:])
            c = f * c + i * cc
            h = o * np.tanh(c)
            new.append((h, c))
            x = h
        return x @ self.Wp + self.bp, tuple(new)

    def rec(self, a):
        """text of a (<= window long). The prediction network depends only on the tokens so far, so its results are kept
        (token prefix -> output, state) across every re-decode, of every clip: a new partial runs it for the new tokens only"""
        if len(self.pc) > 4000:
            self.pc.clear()
        cache = self.pc
        a = a[-self.max_samples:]
        f, fl = self.prep(a[None].astype(np.float32), np.array([len(a)], np.int64))
        n = min(int(fl[0]), self.window)
        f = f[:, :, :n]
        ep = self.encode(f, n) @ self.We + self.be                 # (frames, 640), all frames at once
        toks, t, emitted = [], 0, 0
        zero = tuple((np.zeros(640, np.float32), np.zeros(640, np.float32)) for _ in range(2))
        cur = None
        while t < len(ep):
            key = tuple(toks)
            if cur is None or cur[0] != key:
                hit = cache.get(key)
                if hit is None:
                    prev = cache.get(key[:-1]) if toks else None
                    hit = cache[key] = self.pred(toks[-1] if toks else self.blank, prev[1] if prev else zero)
                cur = (key, hit)
            out = np.maximum(ep[t] + cur[1][0], 0) @ self.Wj + self.bj
            tok = int(out[:self.vsize].argmax())
            step = int(out[self.vsize:].argmax())
            if tok != self.blank:
                toks.append(tok)
                emitted += 1
            if step > 0:
                t += step
                emitted = 0
            elif tok == self.blank or emitted == 10:
                t += 1
                emitted = 0
        return "".join(self.vocab[i] for i in toks).replace("\u2581", " ").strip()


class Clip:
    def __init__(self, conn):
        self.conn = conn
        self.buf = np.zeros(SR * 30, dtype=np.float32)
        self.len = self.commit = self.decoded = 0
        self.kept = []
        self.ended = self.cancelled = False
        self.t0 = time.time()
        self.t_end = self.t_last = None
        self.nd = 0
        self.max_ms = self.max_gap = 0

    def add(self, pcm):
        a = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
        if self.len + len(a) > len(self.buf):
            self.buf = np.concatenate([self.buf, np.zeros(max(len(a), SR * 30), dtype=np.float32)])
        self.buf[self.len:self.len + len(a)] = a
        self.len += len(a)


class Engine:
    """one worker thread decoding whichever clip is waiting (oldest first); results go back to each connection's loop"""

    def __init__(self, model, commit_after, make=None):
        self.model, self.commit_after = model, commit_after     # model None: not loaded (on demand), made by make()
        self.make, self.loading, self.on_ready = make, False, None
        self.last_audio = time.time()
        self.clips = []
        self.cv = threading.Condition()
        self.mlock = threading.Lock()                           # held while decoding: the model is never dropped mid-decode
        threading.Thread(target=self.loop, daemon=True).start()

    def ensure(self):
        """start loading the model if it isn't loaded; True when it is ready now"""
        with self.cv:
            if self.model is not None:
                return True
            if self.loading or not self.make:
                return False
            self.loading = True
        def run():
            t0 = time.time()
            try:
                m = self.make()
            except Exception as e:
                print(f"model load failed: {type(e).__name__}: {e}", flush=True)
                with self.cv:
                    self.loading = False
                return
            with self.cv:
                self.model, self.loading = m, False
                self.last_audio = time.time()
                self.cv.notify_all()
            print(f"model loaded in {int((time.time() - t0) * 1000)} ms", flush=True)
            if self.on_ready:
                self.on_ready()
        threading.Thread(target=run, daemon=True).start()
        return False

    def unload_if_idle(self, idle):
        """drop the model (and its GPU memory) after idle seconds with no audio and no clip under way"""
        with self.cv:
            if self.model is None or time.time() - self.last_audio < idle or any(not c.cancelled for c in self.clips):
                return False
        with self.mlock, self.cv:
            if self.model is None or any(not c.cancelled for c in self.clips):
                return False
            self.model = None
        import gc
        gc.collect()
        print(f"model unloaded after {int(idle)} s without audio", flush=True)
        return True

    def text(self, a):
        if len(a) < int(0.1 * SR) or np.abs(a).max() < 0.01:
            return ""
        return " ".join(self.model.rec(a).split())

    def ready(self, c):
        return not c.cancelled and (c.ended or (c.len >= FIRST and c.len - c.decoded >= STEP))

    def loop(self):
        while True:
            with self.cv:
                while True:
                    self.clips = [c for c in self.clips if not c.cancelled]
                    c = next((c for c in self.clips if self.ready(c)), None) if self.model is not None else None
                    if c:
                        break
                    self.cv.wait()
                end, n = c.ended, c.len
            t0 = time.time()
            self.mlock.acquire()
            try:
                while n - c.commit > self.commit_after:                  # keep the part up to the last pause
                    p = base.last_pause(c.buf, c.commit, n - SR)
                    p = p if p > 0 else n - SR
                    p = max(p, c.commit + SR)
                    c.kept.append(self.text(c.buf[c.commit:p]))
                    c.commit = p
                # a little silence after the audio: the model (not a streaming one) holds back a word that runs to the
                # very end of what it hears, as if cut off; padded, it writes the word you just finished saying
                tail = self.text(np.concatenate([c.buf[c.commit:n], PAD]))
                if not end and n - c.commit < int(1.2 * SR) and (base.JUNK.match(tail) or FILLER.match(tail)):
                    tail = ""
                text = " ".join(x for x in c.kept + [tail] if x)
            except Exception as e:
                c.conn.post(t="error", msg=f"{type(e).__name__}: {e}")
                with self.cv:
                    c.cancelled = True
                continue
            finally:
                self.mlock.release()
            ms = int((time.time() - t0) * 1000)
            now = time.time()
            c.nd += 1
            c.max_ms = max(c.max_ms, ms)
            if c.t_last:
                c.max_gap = max(c.max_gap, int((t0 - c.t_last) * 1000))
            c.t_last = now
            with self.cv:
                if c.cancelled:
                    continue
                c.decoded = n
                if end:
                    c.cancelled = True
            if end:
                c.conn.post(t="final", text=text, ms=ms, sec=round(n / SR, 2))
                # one line per clip, no text: how it went (decodes, the slowest, the longest wait between two, end → final)
                print(f"clip {n / SR:.1f} s: {c.nd} decodes, slowest {c.max_ms} ms, longest gap {c.max_gap} ms, "
                      f"end→final {int((now - (c.t_end or now)) * 1000)} ms", flush=True)
            else:
                c.conn.post(t="partial", text=text, ms=ms, at=round(n / SR, 2))


class Conn:
    def __init__(self, ws, engine, loop):
        self.ws, self.engine, self.loop, self.clip = ws, engine, loop, None

    def post(self, **m):
        asyncio.run_coroutine_threadsafe(self.ws.send(json.dumps(m)), self.loop)

    def new_clip(self):
        self.drop()
        c = self.clip = Clip(self)
        with self.engine.cv:
            self.engine.clips.append(c)
        return c

    def drop(self):
        if self.clip:
            with self.engine.cv:
                self.clip.cancelled = True
                self.engine.cv.notify()
            self.clip = None


def origin_ok(origin, patterns):
    return origin is None or any(fnmatch.fnmatchcase(origin, p) for p in patterns)


async def serve(args):
    import websockets
    make = lambda: Parakeet(args["model"], args["window"], not args["no_graph"])
    idle = args["idle_unload"]
    engine = Engine(None if idle else make(), args["window"] * 160 // 6 * 5 - SR // 2, make)       # ~5 s of 6
    loop = asyncio.get_running_loop()
    conns = set()
    info = lambda: {"t": "ready", "model": args["model"], "device": engine.model.dev, "window": args["window"] / 100}
    def ready_all():                                    # a load finished: every connection hears it
        m = json.dumps(info())
        for cn in list(conns):
            cn.told = False
            asyncio.run_coroutine_threadsafe(cn.ws.send(m), loop)
    engine.on_ready = ready_all
    async def idler():
        while True:
            await asyncio.sleep(min(30, idle / 2))
            await asyncio.to_thread(engine.unload_if_idle, idle)
    if idle:
        loop.create_task(idler())
    origins, port = args["origins"], args["port"]
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}
    nconn = [0]

    async def handler(ws):
        if nconn[0] >= 32:                              # every baton tab and pop-out keeps one open
            await ws.close(1013, "busy")
            return
        nconn[0] += 1
        conn = Conn(ws, engine, loop)
        conns.add(conn)
        try:
            conn.told = not engine.ensure()             # told it is loading: said once per load, a "ready" follows
            await ws.send(json.dumps({"t": "loading", "model": args["model"]} if conn.told else info()))
            async for msg in ws:
                if isinstance(msg, bytes) or (msg[:20].find('"start"') >= 0):
                    engine.last_audio = time.time()
                    if not engine.ensure() and not conn.told:   # unloaded since this page connected
                        conn.told = True
                        await ws.send(json.dumps({"t": "loading", "model": args["model"]}))
                if isinstance(msg, bytes):
                    c = conn.clip or conn.new_clip()
                    if not c.ended and c.len < MAX_CLIP:
                        c.add(msg[:len(msg) // 2 * 2])
                else:
                    m = json.loads(msg)
                    t = m.get("t")
                    if t == "start":
                        conn.new_clip()
                    elif t == "end" and conn.clip:
                        conn.clip.ended = True
                        conn.clip.t_end = time.time()
                    elif t == "cancel":
                        conn.drop()
                    elif t == "ping":
                        await ws.send('{"t":"pong"}')
                with engine.cv:
                    engine.cv.notify()
        except Exception:
            pass
        finally:
            conns.discard(conn)
            conn.drop()
            nconn[0] -= 1

    def process_request(conn, req):
        if not origin_ok(req.headers.get("Origin"), origins) or req.headers.get("Host", "") not in hosts:
            return conn.respond(403, "forbidden\n")
        return None

    async with websockets.serve(handler, "127.0.0.1", port, process_request=process_request, max_size=1 << 20, max_queue=64,
                                compression=None, ping_interval=20, ping_timeout=20):
        m = engine.model
        print(f"ready on ws://127.0.0.1:{port} model {args['model']} " + (f"device {m.dev} graph {m.graph}" if m else f"loaded on demand, dropped after {idle} s idle")
              + f" origins {origins}", flush=True)
        await asyncio.Future()


def bench(args, wav):
    import soundfile as sf
    a, sr = sf.read(wav, dtype="float32")
    if a.ndim > 1:
        a = a.mean(axis=1)
    assert sr == SR
    t0 = time.time()
    m = Parakeet(args["model"], args["window"], not args["no_graph"])
    print(f"model {args['model']} on {m.dev} (cuda graph: {m.graph}): loaded + warmed in {int((time.time() - t0) * 1000)} ms")
    for sec in (0.5, 1, 2, 4, 5.5):
        n = int(sec * SR)
        ts = []
        for _ in range(15):
            t1 = time.perf_counter(); txt = m.rec(a[SR // 3:SR // 3 + n]); ts.append((time.perf_counter() - t1) * 1000)
        print(f"  {sec:4.1f} s of audio: median {np.median(ts):5.1f} ms  p95 {np.percentile(ts, 95):5.1f}  max {max(ts):5.1f}  · {txt!r}")
    eng = Engine(m, args["window"] * 160 // 6 * 5 - SR // 2)
    got = []

    class C:
        def post(self, **x):
            got.append((time.time(), x))
    conn = C()
    c = Clip(conn)
    with eng.cv:
        eng.clips.append(c)
    pcm = (np.clip(a, -1, 1) * 32767).astype("<i2").tobytes()
    ts0 = time.time()
    for i in range(0, len(pcm), 1600):
        time.sleep(max(0, ts0 + (i // 2) / SR - time.time()))
        with eng.cv:
            c.add(pcm[i:i + 1600])
            eng.cv.notify()
    t_end = time.time()
    with eng.cv:
        c.ended = True
        eng.cv.notify()
    while not any(x["t"] == "final" for _, x in got):
        time.sleep(0.005)
    onset = next(i for i in range(0, len(a), 160) if np.abs(a[i:i + 160]).max() > 0.05) / SR
    first = next((t, x) for t, x in got if x.get("text"))
    fin = next((t, x) for t, x in got if x["t"] == "final")
    ms = [x["ms"] for _, x in got if x["t"] == "partial"]
    print(f"  replay: onset {onset:.2f} s, first words {int((first[0] - ts0 - onset) * 1000)} ms after onset {first[1]['text']!r}; "
          f"{len(ms)} partials, decode median {np.median(ms):.0f} ms max {max(ms)}; final {int((fin[0] - t_end) * 1000)} ms after the end: {fin[1]['text']!r}")


if __name__ == "__main__":
    av = sys.argv[1:]
    opt = lambda k, d: av[av.index(k) + 1] if k in av else d
    args = {"port": int(opt("--port", 7471)), "model": opt("--model", "nemo-parakeet-tdt-0.6b-v2"), "window": int(opt("--window", 600)),
            "no_graph": "--no-graph" in av, "idle_unload": float(opt("--idle-unload", 0)),
            "origins": [o for o in opt("--origins", os.environ.get("BATON_STT_ORIGINS", ",".join(DEFAULT_ORIGINS))).split(",") if o]}
    if "--bench" in av:
        bench(args, opt("--bench", ""))
    else:
        asyncio.run(serve(args))
