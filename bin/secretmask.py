"""Token-shaped strings in what baton stores, masked before they are written.

baton keeps the owner's words as they said them: the asks ledger, the copilots' turn log, held sends, decisions. On
2026-12-24 the owner pasted a one-time OAuth code into a session and the ledger kept it whole. mask(text) leaves a short
prefix and MARK, so the line still reads ("the code is 1000.[masked token]"); mask_obj does it to every string value of a
JSON-shaped object. Masking twice changes nothing.

Masked: Zoho 1000.<hex>.<hex>, GitHub, sk- / sk-ant-, AWS AKIA/ASIA, JWTs, PEM private keys, a few other well-known prefixes
(Slack, Google, GitLab, Stripe, npm, Hugging Face), credentials inside a URL, and any other run of 32+ random-looking hex or
base64 characters. Left alone: a commit SHA (a 40-character hex run counts as one unless a word like "token" or "secret"
comes right before it), UUIDs, digests (sha256:…), paths, names, numbers, and URLs with no credential in them."""
import functools, re

MARK = "[masked token]"

_PEM = re.compile(r"(-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----)(?!\s*\[masked token\]).*?"
                  r"(?:-----END (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----|\Z)", re.S)
# (kind, what stays, what goes); without its literal in the text a pattern isn't run. A token cut short by a length limit
# still matches, so what is left of it goes too
_KNOWN = [(k, re.compile(keep), re.compile(r"(?<![A-Za-z0-9])(" + keep + ")" + rest)) for k, keep, rest in (
    ("zoho", r"1000\.", r"[0-9a-fA-F]{16,}(?:\.[0-9a-fA-F]*)?"),
    ("github", r"github_pat_", r"[A-Za-z0-9_]{16,}"),
    ("github", r"gh[pousr]_", r"[A-Za-z0-9]{16,}"),
    ("sk", r"sk-ant-", r"[A-Za-z0-9_-]{12,}"),
    ("sk", r"sk-(?:proj-|svcacct-|or-v1-)?", r"(?=[A-Za-z_-]*[0-9])[A-Za-z0-9_-]{20,}"),
    ("aws", r"A(?:KIA|SIA)", r"[A-Z0-9]{12,}(?![a-z])"),
    ("jwt", r"eyJ", r"[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}(?:\.[A-Za-z0-9_-]*){0,3}"),
    ("other", r"xox[a-z]-|xapp-", r"[A-Za-z0-9-]{16,}"),
    ("other", r"AIza", r"[A-Za-z0-9_-]{30,}"),
    ("other", r"glpat-|npm_|hf_", r"(?=[A-Za-z_-]*[0-9])[A-Za-z0-9_-]{20,}"),
    ("other", r"(?:sk|rk)_(?:live|test)_|whsec_", r"[A-Za-z0-9]{16,}"),
    ("other", r"hooks\.slack\.com/services/", r"[A-Za-z0-9/]{20,}"),
)]
_URL = re.compile(r"\b[a-zA-Z][a-zA-Z0-9+.-]{1,20}://[^\s\"'<>`]+")
_URL_USER = re.compile(r"(://[^/\s:@]*:)(?!\[masked|\*@)[^/\s@]+(?=@)")
_URL_ARG = re.compile(r"(?i)([?&#;](?:[a-z0-9]+[_-])*(?:token|key|apikey|secret|password|passwd|code|sig|signature|auth|t)=)"
                      r"(?!\[masked)([^&#\s]{16,})")
_RUN = re.compile(r"(?<![A-Za-z0-9+/_-])[A-Za-z0-9+/_-]{32,}={0,2}")
_UUID = re.compile(r"(?i)(?<![0-9a-f])[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}(?![0-9a-f])")
_SECRET_WORD = re.compile(r"(?i)(?:token|secret|passw(?:or)?d|credential|bearer|api[ _-]?key|access[ _-]?key|auth[ _-]?key|\bkey)"
                          r"\W{0,3}(?:(?:is|was|are|here|it'?s)\W{1,3}){0,2}$")
# what comes right before a run that names a thing rather than opens it
_DIGEST = re.compile(r"(?i)(?:sha-?\d{1,3}|md5|digest|checksum|integrity|invocation|\bboot)(?:sum)?(?: id)?\W{0,8}$")
_ID = re.compile(r"(?:toolu|msg|session|req|agent|file|cse|srvtoolu)_01")       # Anthropic's ids of things, not credentials
_MAYBE = re.compile(r"[A-Za-z0-9+/_-]{32}|1000\.|github_pat_|gh[pousr]_|sk-|AKIA|ASIA|eyJ|xox|xapp-|glpat-|npm_|hf_|[sr]k_|whsec_|"
                    r"://|PRIVATE KEY")


def _turns(s):
    """how often upper, lower and digit follow one another, 0..1: about 0.6 in random base64, 0.3 in a CamelCase name"""
    cls = ["d" if c.isdigit() else "u" if c.isupper() else "l" for c in s]
    if "u" not in cls or "l" not in cls:
        return 0
    return sum(a != b for a, b in zip(cls, cls[1:])) / (len(s) - 1)


def _mixed(s):
    turns = _turns(s)
    return turns >= 0.4 or turns >= 0.3 and len(re.findall(r"\d+", s)) >= 3


def _random(run, before):
    if _DIGEST.search(before) or re.match(r"(?i)sha\d{1,3}-", run) or _ID.match(run):
        return False
    bare = _UUID.sub("/", run.rstrip("="))
    part = max(re.split(r"[+/_-]+", bare), key=len)
    if re.fullmatch(r"[0-9a-f]+|[0-9A-F]+", part):
        if part.isdigit() or len(part) < 32 or "/" in run:                 # with a slash: a file or a page named by its hash
            return False
        return len(part) != 40 or bool(_SECRET_WORD.search(before))       # 40: a full commit SHA, unless it is called a token
    if len(bare) < 32 or len(part) < 10:
        return False
    if len(part) < 16:                                # base64 with many slashes in it, or a path: only the most shuffled
        return "-" not in bare and "_" not in bare and _turns(re.sub(r"[+/]", "", bare)) >= 0.5
    if _mixed(part):
        return True
    return len(part) >= 24 and len(re.findall(r"\d+", part)) >= 4 and bool(re.search(r"[A-Za-z]", part))


def _plain(s, hit):
    def f(m):
        if not _random(m[0], s[max(0, m.start() - 40):m.start()]):
            return m[0]
        hit("random")
        return m[0][:4] + MARK
    return _RUN.sub(f, s)


def _url(u, hit):
    def f(m):
        hit("url")
        return m[1] + MARK
    return _URL_ARG.sub(f, _URL_USER.sub(f, u))


def _mask(s, hit):
    if not _MAYBE.search(s):
        return s

    def pem(m):
        hit("pem")
        return m[1] + " " + MARK
    if "PRIVATE KEY" in s:
        s = _PEM.sub(pem, s)
    for kind, lit, rx in _KNOWN:
        if not lit.search(s):
            continue

        def f(m, kind=kind):
            hit(kind)
            return m[1] + MARK
        s = rx.sub(f, s)
    out, at = [], 0
    for m in _URL.finditer(s):                      # a long id in a URL's path is an address, not a credential
        out += [_plain(s[at:m.start()], hit), _url(m[0], hit)]
        at = m.end()
    return "".join(out + [_plain(s[at:], hit)])


@functools.lru_cache(maxsize=16384)                 # whole files are masked again on every save: most strings were seen before
def _cached(s):
    return _mask(s, lambda k: None)


def mask(s):
    """text with its token-shaped strings masked; anything that isn't text comes back as it is"""
    return _cached(s) if isinstance(s, str) and len(s) >= 16 else s


def mask_obj(o):
    """a JSON-shaped object with every string value masked (its keys stay); o itself is never changed"""
    if isinstance(o, str):
        return mask(o)
    if isinstance(o, dict):
        return {k: mask_obj(v) for k, v in list(o.items())}            # list: another thread may add to it
    if isinstance(o, (list, tuple)):
        return [mask_obj(v) for v in list(o)]
    return o


def kinds(s):
    """[kind] of each token-shaped string in the text, for counting without showing any"""
    out = []
    if isinstance(s, str):
        _mask(s, out.append)
    return out
