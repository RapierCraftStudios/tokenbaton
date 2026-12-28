#!/usr/bin/env python3
"""the copilot sees the images the owner attached. Live 2026-12-28: a screenshot sent as a steer reached the project
copilot as "[image: path]" text only. Every [image: path] in a message now goes into the turn as image input, for the
main copilot and project copilots, with the text kept. Drives the real POST handler and turn against a stand-in
claude; no tmux, no network.   python3 tests/copilot-images.py"""
import base64, importlib.machinery, importlib.util, io, json, os, stat, sys, tempfile

TMP = tempfile.mkdtemp(prefix="baton-copimg-test-")
os.environ["TOKENBATON_HOME"] = TMP                 # never the real state dir
for k in ("TOKENBATON_BOARD_TEST", "TOKENBATON_COP_FAKE"):
    os.environ.pop(k, None)
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:] = [p for p in sys.path if os.path.realpath(p or ".") != HERE]      # tests/typing.py is not the stdlib's
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = nchecks = 0


def check(name, cond, detail=""):
    global fails, nchecks
    nchecks += 1
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


GOT = os.path.join(TMP, "got.json")
bw.PROFILE = os.path.join(TMP, "profile")            # stand-in tokenbaton-profile: keeps what it was sent, answers "ok"
with open(bw.PROFILE, "w") as f:
    f.write(f"""#!/usr/bin/env python3
import json, sys
a = sys.argv[2:]
sid = a[a.index("--resume") + 1] if "--resume" in a else a[a.index("--session-id") + 1]
json.dump({{"args": a, "stdin": sys.stdin.read()}}, open({GOT!r}, "w"))
print(json.dumps({{"type": "assistant", "session_id": sid, "message": {{"content": [{{"type": "text", "text": "ok"}}]}}}}))
print(json.dumps({{"type": "result", "is_error": False, "session_id": sid, "result": "ok"}}))
""")
os.chmod(bw.PROFILE, os.stat(bw.PROFILE).st_mode | stat.S_IEXEC)
bw.cop_pick = lambda: "1"
bw.cop_prompt = lambda msg, *a, **k: ("SNAPSHOT\n\nUSER: " + msg, [], {})
bw.sessions = lambda fresh=False: []
bw.panes_info = lambda *a, **k: {}
bw.touch_lines = lambda take=True: []
bw.auto_since = lambda: ""
bw.auto_since_done = lambda why: None
bw.asks_capture_copilot = lambda msg, ctx: None
bw.req_origin = lambda: {"owner": True}

PNG, JPG = b"\x89PNG\r\n\x1a\n" + b"p" * 40, b"\xff\xd8\xff" + b"j" * 40
shot = bw.save_upload("copilot", "screenshot.png", PNG)["path"]
photo = bw.save_upload("copilot", "photo.jpg", JPG)["path"]
note = bw.save_upload("copilot", "note.txt", b"hello")["path"]
cred = os.path.join(TMP, ".credentials.json")
open(cred, "w").write("{}")
outside = os.path.join(TMP, "outside.png")
open(outside, "wb").write(PNG)

# ── which images a message carries ──
tag = f"[image: {shot}]"
check("the tag alone is enough", bw.msg_images(f"what is this? {tag}") == [shot])
check("tagged and listed: once", bw.msg_images(tag, [shot]) == [shot])
check("listed only: still there", bw.msg_images("look", [photo]) == [photo])
check("a file tag is no image", bw.msg_images(f"[file: {note}]") == [])
check("junk in the list is ignored", bw.msg_images("x", [1, None, {}]) == [])
check("a NUL in a path is ignored", bw.msg_images("[image: /a\0b.png]") == [])
check("at most 8", len(bw.msg_images(" ".join(f"[image: /x/{i}.png]" for i in range(12)))) == 8)
for name, p in (("credentials", cred), ("an image outside the uploads", outside), ("a text upload", note),
                ("traversal out of the uploads", f"{bw.UPLOADS}/../outside.png"), ("a missing file", f"{bw.UPLOADS}/copilot/no.png")):
    check(f"never attached: {name}", [bw.up_image(x) for x in bw.msg_images(f"[image: {p}]")] == [None])


# ── the whole way: the request body the page sends, to what claude gets ──
class Req:
    """as much of the HTTP handler as Handler.copilot uses"""
    json = lambda self, o, code=200: self.wfile.write(json.dumps(o).encode())
    send_response = send_header = end_headers = lambda self, *a: None

    def __init__(self):
        self.wfile = io.BytesIO()


HANDLER = next(v for v in vars(bw).values() if isinstance(v, type) and "copilot_run" in vars(v))


def post(body, ctx=None):
    if os.path.exists(GOT):
        os.unlink(GOT)
    r = Req()
    if ctx:
        with bw.cop_in(ctx):
            HANDLER.copilot(r, body)
    else:
        HANDLER.copilot(r, body)
    if not os.path.exists(GOT):
        return {"args": [], "imgs": [], "text": "", "out": r.wfile.getvalue().decode()}
    g = json.load(open(GOT))
    if "--input-format" not in g["args"]:
        return {"args": g["args"], "imgs": [], "text": g["stdin"], "out": ""}
    c = json.loads(g["stdin"])["message"]["content"]
    return {"args": g["args"], "imgs": [(b["source"]["media_type"], base64.b64decode(b["source"]["data"])) for b in c if b["type"] == "image"],
            "text": "".join(b["text"] for b in c if b["type"] == "text"), "out": ""}


proj = os.path.join(TMP, "Projects", "Acme")
os.makedirs(proj)
bw.HOME = TMP                                        # project rules are ~/… relative to this home
A = bw.pcop_open("~/Projects/Acme", "Acme")
STEER = ("what is this garbage?\n\nCORRECTION (I stopped your previous answer to add this; it wins where it conflicts):\n- " + tag)
for who, ctx in (("main copilot", None), ("project copilot", A)):
    g = post({"msg": STEER, "images": []}, ctx)
    check(f"{who}: a steer with only the tag brings the image itself", g["imgs"] == [("image/png", PNG)], g)
    check(f"{who}: the path stays in the text", tag in g["text"], g["text"])
    g = post({"msg": f"{tag} and [image: {photo}]", "images": [shot, photo]}, ctx)
    check(f"{who}: two images, each once, in order", g["imgs"] == [("image/png", PNG), ("image/jpeg", JPG)], g)
    g = post({"msg": f"[image: {cred}] [image: {outside}]"}, ctx)
    check(f"{who}: a path outside the uploads stays text", g["imgs"] == [] and "outside.png" in g["text"], g)

print(f"\n{nchecks - fails} of {nchecks} checks passed")
sys.exit(1 if fails else 0)
