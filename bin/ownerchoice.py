"""Does a session's final message put a choice to the owner? Text in, the choice out; no state, no I/O.

A session that ends its turn with 'The owner can choose one of these: (a) … (b) … (c) … I recommend (a)' shows no prompt
on screen, so its state is plain 'your move' (2026-12-23: a release waited 1 h 40 min on such a message). find() reads it:

  reply(option, listed) → the words the owner's tap on that option types into the session

  find(text) → None, or {"q": the sentence that asks, "options": [[key, text], …] (may be empty), "rec": key or "", "why": rule}

Two rules, both on prose only (code, quotes and tables are not read):
  asked    a sentence hands the choice over ('the owner can choose', 'decision for the owner', 'your call', 'which do you
           want?', 'do you want A or B?'), not denied ('no decision for the owner') and not about the past
  options  a list of options (a, b, c / 1, 2, 3) next to a recommendation that names one of them ('I recommend (a)'), or
           introduced as a choice ('Two options:') with a recommendation under it. A numbered list of steps is neither
"""
import re

KEEP = 12000            # chars of a message that are read: its end
MAX_OPTS, OPT_CHARS, Q_CHARS = 6, 400, 300

FENCE = re.compile(r"^\s*(```|~~~)")
OPT = re.compile(r"^\s{0,8}(?:[-*•]\s+)?(?:\*\*|__)?(?:option\s+|choice\s+)?\(?([a-hA-H]|[1-9])(?:\)|\.(?=[\s*])|:(?=[\s*])|\s+[—–-](?=\s))(?:\*\*|__)?\s*(\S.*)$", re.I)
INLINE = re.compile(r"(?<![\w(])\(([a-h]|[1-9])\)\s*")
BULLET = re.compile(r"^\s{0,8}[-*•]\s+(\S.*)$")
# where a sentence ends: not at 'e.g.', '5.2' or a file name
SENT = re.compile(r"(?<=[.!?:])(?<!e\.g\.)(?<!i\.e\.)(?<!vs\.)[*_)\"'”’]*\s+")

_OWN = r"(?:the\s+|an?\s+)?owner(?:['’]s)?"
ASKED = re.compile("|".join((
    rf"\b{_OWN}\s+(?:can|could|should|must|may|needs?\s+to|has\s+to|gets\s+to)\s+(?:now\s+)?(?:choose|pick|decide)\b",
    rf"(?:^(?:\w+\s+)?|\b(?:an?|the|one|two|three)\s+(?:\w+\s+)?)(?:decision|choice)s?\s+for\s+(?:{_OWN}|you)\b(?!\s+to\s+(?:review|read|see))",
    rf"^(?:\w+\s+)?questions?\s+for\s+(?:{_OWN}|you)\b",
    rf"(?:\b{_OWN}\s+|^)(?:decision|choice)\s+(?:needed|required|pending)\b",
    rf"\bwaiting\s+for\s+{_OWN}\s+to\s+(?:decide|choose|pick)\b",
    rf"\b(?:needs?|waits?\s+(?:on|for)|waiting\s+(?:on|for)|awaiting|requires?)\s+(?:an?\s+|the\s+)?(?:{_OWN}|your)\s+(?:decision|choice|call|pick)\b",
    r"(?:\b(?:is|are|it['’]s|that['’]s|remains?)\s+(?:still\s+|entirely\s+)?|^)your\s+(?:call|choice|decision)\b(?!-|\s+(?:to|of|from|was|and|in|at)\b)",
    r"\b(?:is|it['’]s|that['’]s)\s+up\s+to\s+(?:you|the\s+owner)\b",
    r"\b(?:tell\s+me|let\s+me\s+know|say)\s+which(?:\s+(?:one|you|way|option|of|to|i\s+should|version)\b|\s*(?:[,.:;]|$))",
    r"\byou\s+(?:can|need\s+to|have\s+to|should|must)\s+(?:choose|pick|decide)\b",
    r"^(?:please\s+)?(?:pick|choose)\s+(?:one|a|b|1|2)(?:,?\s+(?:b\s+)?(?:of\s+(?:these|them|the)|or)\b|\s*[:.]|$)",
)), re.I)
# a question that offers alternatives: it must end in '?'
WHICH = re.compile(r"\bwhich\b[^?,;]{0,60}\b(?:do|would|should|shall)\s+(?:you|we|i|the\s+owner)\b|"
                   r"\bwhich\s+(?:one|option|of\s+(?:these|the|them))\b[^?]{0,120}\?|"
                   r"\b(?:do|would)\s+you\s+(?:want|like|prefer)\b[^?]{0,300}(?:\bor\b|,\s*or\b)[^?]{2,}|"
                   r"\b(?:should|shall)\s+(?:i|we)\b[^?]{0,300}\bor\b[^?]{2,}", re.I)
# said about the past, in someone else's mouth, denied, or only if something happens
DENIED = re.compile(r"\b(?:no|not|n['’]t|without|never|nothing|none|neither)\b[^.;:]{0,60}$", re.I)
DENIED_IN = re.compile(r"\bno\s+(?:owner\s+)?(?:decision|choice|question)s?\b|\bnothing\b[^.;:]{0,40}\b(?:needs?|waits?|waiting|requires?)\b|"
                       r"\b(?:don['’]t|doesn['’]t|does\s+not|do\s+not|didn['’]t|isn['’]t|not)\s+(?:\w+\s+){0,2}(?:need|wait|require|waiting|your\s+call|up\s+to)\b", re.I)
PAST = re.compile(r"\b(?:was|were|had\s+been|used\s+to\s+be|already\s+(?:made|decided|answered|chosen))\b|"
                  r"\b(?:recorded|answered|settled|decided)\b|\b(?:if|whenever|unless|in\s+case)\b[^,]{0,80}$|"
                  r"\bthat\s+(?:still\s+)?needs?\s+(?:your|the|an)\b", re.I)
RECO = re.compile(r"\b(?:i(?:['’]d|\s+would)?\s+(?:still\s+)?(?:recommend|suggest|go\s+with|pick|choose|prefer|lean\s+(?:to|towards?))|"
                  r"my\s+(?:recommendation|suggestion|pick|preference)|recommendation\s*:|recommended\s*:)", re.I)
# a choice for another day
LATER = re.compile(r"^[\s,]*(?:once|whenever|when|after|if|later|as\s+(?:before|usual)|for\s+(?:later|another))\b", re.I)
INTRO = re.compile(r"\b(?:options?|choices?|alternatives|either|one\s+of\s+(?:these|the\s+following)|(?:two|three|four)\s+ways|ways\s+(?:to\s+go|forward|out))\b", re.I)
MENU = re.compile(r"\b(?:options|choices|alternatives|(?:two|three|four)\s+ways|ways\s+(?:out|forward|to\s+(?:go|proceed|get|close|unblock|fix|do)))\b[^.?!]{0,60}:\s*$|\b(?:options|choices)\s*$", re.I)
MINE = re.compile(r"(?<!not )\brecommended\b|\bmy\s+(?:pick|recommendation|preference|choice)\b|\bi\s+recommend\s+(?:this|it)\b|\bwhich\s+i(?:['’]d|\s+would)?\s+recommend\b", re.I)


def clean(s):
    """one line without markdown marks"""
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", str(s or ""))
    return re.sub(r"\s+", " ", re.sub(r"\*\*|__|`", "", s)).strip()


def cut(s, n):
    s = clean(s)
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def prose(text):
    """the message's lines, those in code, quotes and tables blanked"""
    out, fence = [], False
    text = str(text or "")
    if len(text) > KEEP:                           # from a whole line on
        text = text[-KEEP:]
        text = text[text.find("\n") + 1:]
    for l in text.splitlines():
        if FENCE.match(l):
            fence = not fence
            out.append("")
        else:
            out.append("" if fence or l.lstrip().startswith((">", "|", "BATON:")) else l.rstrip())
    return out


def _next(k):
    return chr(ord(k) + 1)


def reply(opt, listed=True):
    """what the owner's tap on an option types: its number when the session's last message lists it under one, else its
    text (with its letter or number in front). Never a text the session would take as a command"""
    k, t = opt
    if k.isdigit() and listed:
        return k
    return f"({k}) {t}" if k else f"My choice: {t}" if t[:1] in tuple("/!#@&") else t


def lists(lines):
    """the option lists: [{"from", "to" (lines), "opts": [[key, text], …]}]. Keys run a, b, c… or 1, 2, 3… from the first"""
    out, run = [], None

    def close():
        nonlocal run
        if run and len(run["opts"]) >= 2:
            out.append(run)
        run = None
    for i, l in enumerate(lines):
        m = OPT.match(l)
        k = m.group(1) if m else ""
        if m and run and k == _next(run["opts"][-1][0]):
            run["opts"].append([k, m.group(2)])
            run["to"] = i
        elif m and k in "aA1":
            close()
            run = {"from": i, "to": i, "opts": [[k, m.group(2)]], "inline": False}
        elif run and l.strip():
            if re.match(r"\s{2,}", l):             # what an option goes on to say
                run["to"] = i
                if not BULLET.match(l):
                    run["opts"][-1][1] += " " + l.strip()
            elif i - run["to"] > 1 or re.match(r"#+\s", l):
                close()
            else:                                  # a lazy continuation line
                run["to"] = i
                run["opts"][-1][1] += " " + l.strip()
    close()
    for i, l in enumerate(lines):                  # '(a) keep it, (b) drop it' in one paragraph
        ms = list(INLINE.finditer(l))
        if len(ms) < 2 or OPT.match(l) and any(r["from"] <= i <= r["to"] for r in out):
            continue
        opts = []
        for j, m in enumerate(ms):
            k = m.group(1)
            if (k in "a1") if not opts else k == _next(opts[-1][0]):
                t = l[m.end():ms[j + 1].start() if j + 1 < len(ms) else len(l)]
                if j + 1 == len(ms):
                    t = SENT.split(t)[0]
                opts.append([k, re.sub(r"[\s,;]*(?:\b(?:or|and))?[\s,;]*$", "", t)])
        if len(opts) >= 2 and all(len(clean(t)) > 1 for _, t in opts):
            out.append({"from": i, "to": i, "opts": opts, "inline": True})
    return sorted(out, key=lambda r: r["from"])


def bullets(lines, i):
    """the bullet list right under line i, as options without a letter"""
    out, j = [], i + 1
    while j < len(lines):
        m = BULLET.match(lines[j])
        if m and not re.match(r"\s{2,}", lines[j]):
            out.append(["", m.group(1)])
        elif lines[j].strip() and not (out and re.match(r"\s{2,}", lines[j])):
            break
        elif not lines[j].strip() and j > i + 1 and not (j + 1 < len(lines) and BULLET.match(lines[j + 1])):
            break
        j += 1
    return out if 2 <= len(out) <= MAX_OPTS else []


def named(sentence, opts):
    """the option a recommendation names: '(a)', 'option 2', 'I recommend A'"""
    keys = {k.lower(): k for k, _ in opts if k}
    m = RECO.search(sentence)
    if not m:
        return ""
    s = re.split(r"[;!?]|\.(?:\s|$)", clean(sentence[m.start():]))[0]
    for r in (r"\(([a-h1-9])\)", r"\b(?:option|choice)\s+\(?([a-h1-9])\b", r"\b([A-H])\b(?!['’])", r"\b(?:recommend|suggest|with|pick|choose|is|:)\s*([a-h1-9])(?=[\s.,;:)]|$)"):
        for g in re.findall(r, s, 0 if "A-H" in r else re.I):
            if g.lower() in keys:
                return keys[g.lower()]
    return ""


def _asks(s):
    """this sentence hands the choice over"""
    c = clean(s)
    if c.endswith("?") and WHICH.search(re.sub(r"\([^)]*\)|\bor\s+(?:so|more|less|fewer)\b", " ", c)):
        return True
    m = ASKED.search(c)
    if not m:
        return False
    return not (DENIED.search(c[:m.start()]) or DENIED_IN.search(c) or PAST.search(c[:m.end()]) or LATER.search(c[m.end():]))


def _options_of(i, s, lines, L, sents, reco):
    """the options of the question on line i: the list right after it, else the one before it when that is a list of
    options and not the report it closes"""
    def choice(r):
        intro = next((x for j, x in reversed(sents) if j < r["from"] or r["inline"] and j == r["from"]), "")
        return r["opts"][0][0] in "aA" or MENU.search(clean(intro)) or any(MINE.search(t) for _, t in r["opts"]) \
            or any(named(x, r["opts"]) for j, x in reco if r["from"] - 6 <= j <= r["to"] + 6)
    L = [r for r in L if len(r["opts"]) <= MAX_OPTS]
    here = next((r for r in L if r["from"] <= i <= r["to"]), None)
    if here:                                       # asked inside a list: its options are the list only when it is one
        return here["opts"] if here["inline"] or choice(here) else []
    after = next((r for r in L if r["from"] > i), None)
    if after:
        gap = sum(1 for l in lines[i + 1:after["from"]] if l.strip())
        if gap == 0 or gap <= 12 and choice(after):
            return after["opts"]
    before = next((r for r in reversed(L) if r["to"] < i), None)
    if before and i - before["to"] <= 14 and choice(before):
        return before["opts"]
    b = bullets(lines, i)
    return b if clean(lines[i]).endswith((":", "?")) or any(MINE.search(t) for _, t in b) else []


def find(text):
    lines = prose(text)
    L = lists(lines)
    sents = [(i, s) for i, l in enumerate(lines) if l.strip() for s in SENT.split(re.sub(r"^\s*(?:#+|[-*•])\s+", "", l)) if s.strip()]
    reco = [(i, s) for i, s in sents if RECO.search(s)]

    def out(q, opts, why, near):
        mine = [k for k, t in opts if k and MINE.search(t)]      # '(a) Keep it (recommended)'
        rec = mine[0] if len(mine) == 1 else next((k for i, s in reco if abs(i - near) <= 12 for k in [named(s, opts)] if k), "")
        return {"q": cut(q, Q_CHARS), "options": [[k, cut(t, OPT_CHARS)] for k, t in opts[:MAX_OPTS]], "rec": rec, "why": why}

    for i, s in reversed(sents):                   # the last one that asks
        if not _asks(s):
            continue
        opts = _options_of(i, s, lines, L, sents, reco)
        q = s
        if len(clean(s)) < 40 and clean(s).endswith((":", "you", "owner", "call", "decision", "decisions")):   # a heading: with what it is about
            rest = next((x for j, x in sents[sents.index((i, s)) + 1:] if j <= i + 3 and not OPT.match(lines[j])), "")
            q = f"{s} {rest}" if rest else s
        return out(q, opts, "asked", i)
    for r in reversed(L):
        if len(r["opts"]) > MAX_OPTS:
            continue
        intro = next((s for i, s in reversed(sents) if i < r["from"] or r["inline"] and i == r["from"]), "")
        near = [(i, s) for i, s in reco if r["from"] - 6 <= i <= r["to"] + 6]
        mine = any(MINE.search(t) for _, t in r["opts"])
        if any(named(s, r["opts"]) for _, s in near) or (near or mine) and MENU.search(clean(intro)):
            q = intro if mine or INTRO.search(intro) or clean(intro).endswith((":", "?")) else near[-1][1]
            return out(q, r["opts"], "options", r["to"])
    for i, s in reversed(sents):                   # 'Your options:' over bullets without letters, one of them recommended
        b = bullets(lines, i) if MENU.search(clean(s)) else []
        if any(MINE.search(t) for _, t in b):
            return out(s, b, "options", i)
    return None
