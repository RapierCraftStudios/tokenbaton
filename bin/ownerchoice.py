"""Does a session's final message put a choice to the owner? Text in, the choice out; no state, no I/O.

A session that ends its turn with 'The owner can choose one of these: (a) … (b) … (c) … I recommend (a)' shows no prompt
on screen, so its state is plain 'your move' (2026-12-23: a release waited 1 h 40 min on such a message). find() reads it:

  reply(option, listed, q) → the words the owner's tap on that option types into the session
  reply_all(qs, picks, listed) → the same for several questions, answered together in one reply

  find(text) → None, or {"q": the sentence that asks, "options": [[key, text], …] (may be empty), "rec": the recommended
      option's key (its text when it has none) or "", "why": rule}, and when there is one:
      "say"   the recommendation in the session's words, when it says more than which option
      "text"  no options were found: the lines that ask, as plain text, so that the card is never empty
      "qs"    it asks several questions, and each has options: [{"k": its number or "", "q", "options", "rec", "say"?}, …].
              All or nothing: one open question among them ('How should …?') and there is no "qs"

Two rules, both on prose only (code, quotes and tables are not read):
  asked    a sentence hands the choice over ('the owner can choose', 'decision for the owner', 'your call', 'which do you
           want?', 'do you want A or B?'), not denied ('no decision for the owner') and not about the past
  options  a list of options (a, b, c / 1, 2, 3) next to a recommendation that names one of them ('I recommend (a)'), or
           introduced as a choice ('Two options:') with a recommendation under it. A numbered list of steps is neither

What the question is decides what its options are (2026-12-28): 'A or B?' has two; 'may I …?' has Yes and No, and a list under
it only explains; a list of questions ('Two decisions for you: 1. Can I …? 2. May I …?') has options per question ("qs",
2026-12-30); things to do together have none.
"""
import re

TEXT_LINES, TEXT_CHARS = 4, 300     # of a message whose options were not found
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
    r"(?:\b(?:is|are|it['’]s|that['’]s|remains?)\s+(?:still\s+|entirely\s+)?|^)your\s+(?:call|choice|decision)\b(?!-|\s+(?:to|of|from|was|and|in|at|letters?|logs?|cent(?:er|re)|records?)\b)",
    r"\b(?:is|it['’]s|that['’]s)\s+up\s+to\s+(?:you|the\s+owner)\b",
    r"\b(?:tell\s+me|let\s+me\s+know|say)\s+which(?:\s+(?:one|you|way|option|of|to|i\s+should|version)\b|\s*(?:[,.:;]|$))",
    r"\byou\s+(?:can|need\s+to|have\s+to|should|must)\s+(?:choose|pick|decide)\b",
    r"\bneeds?\s+your\s+(?:yes\s+or\s+no|ok|go-ahead)\s*:",
    r"^for\s+your\s+(?:ok|approval|decision)\s*:",
    r"^(?:please\s+)?(?:pick|choose)\s+(?:one|a|b|1|2)(?:,?\s+(?:b\s+)?(?:of\s+(?:these|them|the)|or)\b|\s*[:.]|$)",
)), re.I)
# a question that offers alternatives: it must end in '?'
WHICH = re.compile(r"\bwhich\b[^?,;]{0,60}\b(?:do|would|should|shall)\s+(?:you|we|i|the\s+owner)\b|"
                   r"\bwhich\s+(?:one|option|of\s+(?:these|the|them))\b[^?]{0,120}\?|"
                   r"\b(?:do|would)\s+you\s+(?:want|like|prefer)\b[^?]{0,300}(?:\bor\b|,\s*or\b)[^?]{2,}|"
                   r"\bwant\s+me\s+to\b[^?]{0,300}\bor\b[^?]{2,}|"
                   r"\b(?:should|shall)\s+(?:i|we)\b[^?]{0,300}\bor\b[^?]{2,}", re.I)
# the clause that makes it a question: 'once it is green, may I …' is a yes or no, 'how should …' is not
CLAUSE = re.compile(r"(?:^|[,:;]\s+)(?:(?:and|so|then)\s+)*(?:(which|how|what|when|where|who|why)|(can|may|should|shall|could|do|does|is|are|will|would|want|ok|okay|merge|approve))\b", re.I)
WH = re.compile(r"\b(?:which|how|what|when|where|who|whom|whose|why)\b", re.I)
OR = re.compile(r"\bor\b(?!\s+(?:so|more|less|fewer|not|later|two)\b)", re.I)
LEAD = re.compile(r"(?:^|[,:;]\s+)(?:and\s+)?(?:(?:should|shall|(can|may|could))\s+(?:i|we)|(?:do|would)\s+you\s+(?:want|like|prefer)(?:\s+(?:me|us))?(?:\s+to\b)?|want\s+me\s+to)\s+", re.I)
LABEL = re.compile(r"^(?:[\w’']+\s+){0,3}?(?:call|decisions?|choices?|questions?|ok|approval)(?:\s+(?:for|needed|required|pending)(?:\s+(?:you|the\s+owner|owner))?)?(?:[\s,][^:?]{0,40})?:\s*", re.I)
TOGETHER = re.compile(r"\b(?:both|all|each)\s+(?:of\s+)?(?:these|them|the\s+following|two|three|four|five)\b|\bthese\s+(?:two|three|four|five)\s+(?:approvals|steps|changes|things)\b", re.I)
MARK = re.compile(r"\s*\((?:(?:my\s+)?(?:recommended|recommendation|pick|preference|choice)|i['’]d\s+(?:pick|choose)\s+(?:this|it))\)", re.I)
KEYMARK = re.compile(r"^(\s*(?:[-*•]\s+)?(?:\*\*|__)?(?:option\s+|choice\s+)?\(?(?:[a-h]|[1-9])\)?)\s+(\((?:my\s+)?(?:recommended|recommendation|pick|preference|choice)\))\s*[:.]\s*(\*\*|__)?", re.I)
# somebody else's: 'Others wait for an owner decision', 'The release session says … It's waiting for your decision'
OTHERS = re.compile(r"^(?:others|some|several|the\s+rest)\b[^.?!]*$", re.I)
WAITING = re.compile(r"^(?:still\s+)?waiting\s+(?:on|for)\s+you\s*:$", re.I)      # a status line, unless questions stand under it
SEVERAL = re.compile(r"\b(?:decisions|questions)\b", re.I)                        # 'Decisions for you': each has its own answer
IDLE = re.compile(r"\b(?:you\s+(?:don['’]t|do\s+not)\s+(?:need|have)\s+to\s+do\s+anything|nothing\s+(?:for\s+you\s+to\s+do|to\s+answer|needed\s+from\s+you))\b", re.I)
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
MINE = re.compile(r"(?<!not )\brecommended\b|\bmy\s+(?:pick|recommendation|preference|choice)\b|\bi\s+recommend\s+(?:this|it)\b|\bi['’]d\s+(?:pick|choose)\s+(?:this|it)\b|\bthe\s+one\s+i(?:['’]d|\s+would)?\s+recommend\b|\bwhich\s+i(?:['’]d|\s+would)?\s+recommend\b", re.I)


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


def reply(opt, listed=True, q=""):
    """what the owner's tap on an option types: its number when the session's last message lists it under one, else its
    text (with its letter or number in front). Never a text the session would take as a command"""
    k, t = opt
    if k.isdigit() and listed:
        return k
    if not k and t in ("Yes", "No") and not listed and q:          # its last message is another one: say what the answer is to
        return f'{t}, about your question "{q}"'
    return f"({k}) {t}" if k else f"My choice: {t}" if t[:1] in tuple("/!#@&") else t


def reply_all(qs, picks, listed=True):
    """what the owner's answers to several questions type, on one line: '1. Yes; 2. No' when the session's last message
    numbers them, else each with its question"""
    a = [q["options"][i][1].rstrip(" .") for q, i in zip(qs, picks)]
    if listed and all(q["k"] for q in qs):
        return "; ".join(f"{q['k']}. {t}" for q, t in zip(qs, a))
    s = "; ".join(f'about "{cut(q["q"], 120)}": {t}' for q, t in zip(qs, a))
    return s[:1].upper() + s[1:]


def lists(lines):
    """the option lists: [{"from", "to" (lines), "opts": [[key, text], …]}]. Keys run a, b, c… or 1, 2, 3… from the first"""
    out, run = [], None

    def close():
        nonlocal run
        if run and len(run["opts"]) >= 2:
            out.append(run)
        run = None
    for i, l in enumerate(lines):
        l = KEYMARK.sub(r"\1: \3\2 ", l)          # '**1 (recommended):** deploy' is option 1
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
    """the bullet list right under line i, as options without a letter; its own bullets under a list item"""
    out, j, ind = [], i + 1, None
    while j < len(lines):
        l = lines[j]
        m, n = BULLET.match(l), len(l) - len(l.lstrip())
        if m and (ind is None or n == ind) and (n < 2 or ind == n or OPT.match(lines[i]) or BULLET.match(lines[i])):
            ind = n
            out.append(["", m.group(1)])
        elif l.strip() and not (out and n >= ind + 2):
            break
        elif not l.strip() and j > i + 1 and not (j + 1 < len(lines) and BULLET.match(lines[j + 1])):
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
    return not (DENIED.search(c[:m.start()]) or DENIED_IN.search(c) or PAST.search(c[:m.end()]) or LATER.search(c[m.end():])
                or OTHERS.search(c[:m.end()]) or re.match(r"\s+(?:is|was|are|were)\s+(?:now\s+)?(?:recorded|noted|saved|in\b)", c[m.end():]))


def _others(n, sents):
    """a statement about somebody else's decision, or one for later: 'Before anyone switches it on: the owner has to …'"""
    i, s = sents[n]
    p = clean(sents[n - 1][1]) if n and sents[n - 1][0] == i else ""
    return bool(re.match(r"(?:before|after|once|when)\b.*:$", p, re.I) or re.match(r"(?:it|they)\b", clean(s), re.I) and re.search(r"\bsession\b", p, re.I))


def _kind(q):
    """what a question asks for: 'or' (one of the things it names), 'yes' (a yes or no), 'open', '' (it is no question)"""
    c = re.sub(r"\([^)]*\)|[\"“][^\"”]*[\"”]", " ", clean(q))
    if not c.rstrip().endswith("?"):
        return ""
    if OR.search(c):
        return "or"
    m = list(CLAUSE.finditer(c))
    return "yes" if m and m[-1].group(2) else "open"


def _cap(s):
    s = clean(s)
    return s[:1].upper() + s[1:] if re.match(r"[a-z]+(?:\s|$)", s) else s


def either(q, given=False):
    """the options a question names itself: 'Should I merge it now, or wait?' → merge it now / wait. [] when it isn't clear
    where one starts. given: it stood behind 'Your call:', so it needs no question's form"""
    c = clean(q)
    lab = LABEL.match(c)
    c = (c[lab.end():] if lab else c).rstrip(" ?.")
    leads = list(LEAD.finditer(c))
    which = re.match(r"(?:.*[,:;]\s+)?which\b", c, re.I)
    tail = c[leads[-1].end():] if leads else c
    m = re.search(r",\s*or\s+", tail, re.I)
    if not m:
        ms = list(OR.finditer(tail))
        if len(ms) != 1 or leads and leads[-1].group(1) or given and not q.rstrip(" *_").endswith("?"):
            return []
        m = ms[0]
    a, b = tail[:m.start()].strip(), re.sub(r"^(?:should|shall|do|can)\s+(?:i|we)\s+", "", tail[m.end():].strip(), flags=re.I)
    if not a or not b or len(a.split()) > (40 if "," in m.group() else 16):
        return []
    ok = bool(leads) or given or len(tail) <= 40
    if which and "," in a:                         # 'Which one do you want, the blue or the green?'
        a, ok = a[a.rindex(",") + 1:].strip(), True
    w = re.escape(b.split()[0])                    # the same word starts both: '… live in our repository, or in its own'
    same = [x for x in re.finditer(rf"(?<![\w-]){w}(?![\w-])", a, re.I) if not re.search(r"\band\s+$", a[:x.start()], re.I)]
    if same:
        a, ok = a[same[-1].start():], True
    elif which and "," not in tail[:m.start()]:
        return []
    p = [x.strip() for x in a.split(",")]          # 'red, green, or blue'
    opts = [*p, b] if 1 < len(p) < MAX_OPTS and all(0 < len(x.split()) <= 4 for x in p) else [a, b]
    return [["", _cap(x.strip(" ,;."))] for x in opts] if ok and all(len(x) <= 200 and x.lower() not in ("it", "that", "this", "them", "not") for x in opts) else []


def _questions(opts):
    """a list of separate questions, each with its own answer"""
    return sum("?" in t for _, t in opts) * 2 > len(opts)


def _yesno(say):
    """which of Yes and No a recommendation names, or ''"""
    w = clean(say)
    return "No" if re.search(r"\brecommend\s+(?:no\b|against|not\b|waiting|leaving)", w, re.I) else "Yes" if re.search(r"\brecommend\s+(?:yes|it|this|approving|doing)\b|\bi['’]d\s+say\s+yes\b", w, re.I) else ""


def _items(lines, frm, stop):
    """the list on these lines as [[key, text], …], what stands under an item in its text. [] when an item has lettered or
    numbered options of its own"""
    out, ind = [], None
    for l in lines[frm:stop]:
        if not l.strip():
            continue
        m, b, n = OPT.match(l), BULLET.match(l), len(l) - len(l.lstrip())
        if (m or b) and (ind is None or n <= ind):
            ind = n
            out.append([m.group(1), m.group(2)] if m else ["", b.group(1)])
        elif m or not out:
            return []
        else:
            out[-1][1] += " " + (b.group(1) if b else l.strip())
    return out


def each(items):
    """a list of questions, each with its own options; [] unless every one is a yes or no, or names its options"""
    out = []
    for k, t in items:
        ss = [x for _, x in _sentences([t])]
        ask = [j for j, x in enumerate(ss) if clean(x).endswith("?")]
        if len(ask) != 1:
            return []
        at = ask[0]
        bare = re.sub(r"^[^?:]{1,40}:\s+", "", clean(ss[at]))
        frm = at - 1 if at and re.match(r"[^:]{1,40}:$", clean(ss[at - 1])) else at      # 'Retry limit: 3 or 5?'
        q = clean(" ".join(ss[frm:at + 1]))
        kind = _kind(bare)
        if kind == "or":
            opts = either(bare)
        elif kind == "yes" or not WH.search(bare):     # 'Publish the benchmark?' too
            opts = [["", "Yes"], ["", "No"]]
        else:
            opts = []
        if not opts:
            return []
        say = " ".join(clean(x) for x in ss[:frm] + ss[at + 1:])
        out.append({"k": k, "q": cut(_cap(q), Q_CHARS), "options": opts, "rec": _yesno(say) if opts[0][1] == "Yes" else "", **({"say": cut(say, OPT_CHARS)} if say else {})})
    return out if 2 <= len(out) <= MAX_OPTS else []


def _options_of(i, kind, lines, L, sents, reco):
    """(the options of the question on line i, is it a list of questions, its first line): the list right after it, else the
    one before it when that is a list of options and not the report it closes"""
    def choice(r):
        intro = next((x for j, x in reversed(sents) if j < r["from"] or r["inline"] and j == r["from"]), "")
        return r["opts"][0][0] in "aA" or MENU.search(clean(intro)) or any(MINE.search(t) for _, t in r["opts"]) \
            or any(named(x, r["opts"]) for j, x in reco if r["from"] - 6 <= j <= r["to"] + 6)

    def got(opts, at, sure):
        if _questions(opts) or not kind and SEVERAL.search(clean(next((x for j, x in sents if j == i), ""))):
            return [], True, at
        if any(TOGETHER.search(clean(x)) for j, x in sents if i <= j < at) or kind in ("yes", "or") and not sure:
            return [], False, i                    # what it takes, or what follows from a yes: not what to choose from
        return opts, False, at
    L = [r for r in L if len(r["opts"]) <= MAX_OPTS]
    here = next((r for r in L if r["from"] <= i <= r["to"]), None)
    b = bullets(lines, i)
    if here:                                       # asked inside a list: its options are the list only when it is one
        if b and _questions(b):
            return [], True, i + 1
        if _questions(here["opts"]):
            return [], True, here["from"]
        if here["inline"] or choice(here):
            return here["opts"], False, i
        return [], False, i
    after = next((r for r in L if r["from"] > i), None)
    if after:
        gap = sum(1 for l in lines[i + 1:after["from"]] if l.strip())
        if gap == 0 or gap <= 12 and choice(after):
            return got(after["opts"], after["from"], choice(after))
    if b and (clean(lines[i]).endswith((":", "?")) or any(MINE.search(t) for _, t in b)):
        return got(b, i + 1, any(MINE.search(t) for _, t in b))
    before = next((r for r in reversed(L) if r["to"] < i), None)
    if before and i - before["to"] <= 14 and choice(before) and not _questions(before["opts"]):
        return before["opts"], False, i
    j = i - 1                                      # 'Which do you want?' under bullets, one of them recommended
    while j >= 0 and (not lines[j].strip() or BULLET.match(lines[j]) or re.match(r"\s{2,}", lines[j])):
        j -= 1
    b = bullets(lines, next((n for n in range(j + 1, i) if lines[n].strip()), i) - 1) if kind == "open" else []
    return (b if any(MINE.search(t) for _, t in b) else []), False, i


def _sentences(lines):
    """[(line, sentence)]; a quoted text of more than one sentence stays in one"""
    out = []
    for i, l in enumerate(lines):
        if not l.strip():
            continue
        held = ""
        for p in SENT.split(re.sub(r"^\s*(?:#+|[-*•])\s+", "", l)):
            held = f"{held} {p}" if held else p
            if held.count('"') % 2 and len(held) < 400:
                continue
            if held.strip():
                out.append((i, held))
            held = ""
        if held.strip():
            out.append((i, held))
    return out


def _numberless(s):
    return re.sub(r"^\s*(?:\*\*|__)?\(?(?:[a-h]|[1-9])[.)]\s+", "", s, flags=re.I)


def find(text):
    lines = prose(text)
    L = lists(lines)
    sents = _sentences(lines)
    reco = [(i, s) for i, s in sents if RECO.search(s)]
    full = [i for i, l in enumerate(lines) if clean(l)]

    def plain(i):
        """the lines that ask: the message's last ones, or those from line i on when it asks further up"""
        at, n = full.index(i) if i in full else len(full), TEXT_LINES
        return [cut(re.sub(r"^\s*(?:#+|[-*•])\s+", "", lines[j]), TEXT_CHARS) for j in full[max(0, min(at, len(full) - n)):][:n]]

    def out(q, opts, why, near, say=""):
        mine = [o for o in opts if MINE.search(o[1]) and not re.search(r"\bnot\s+recommended\b", o[1], re.I)]      # '(a) Keep it (recommended)'
        rec = mine[0] if len(mine) == 1 else next((o for i, s in reco if abs(i - near) <= 12 for k in [named(s, opts)] if k for o in opts if o[0] == k), None)
        if rec and MARK.search(rec[1]):            # the card says it is the recommended one
            rec = [rec[0], MARK.sub("", rec[1], count=1)]
            opts = [rec if o is mine[0] else o for o in opts] if mine else opts
        r = {"q": cut(q, Q_CHARS), "options": [[k, cut(_cap(t) if not k else t, OPT_CHARS)] for k, t in opts[:MAX_OPTS]],
             "rec": (rec[0] or cut(_cap(rec[1]), OPT_CHARS)) if rec else "", "why": why}
        if say and not rec:
            r["say"] = cut(say, Q_CHARS)
        return r

    def asked(n):
        i, s = sents[n]
        rest = [(m, x) for m, (j, x) in enumerate(sents) if m > n and (j == i or not OPT.match(lines[j]) and sum(1 for l in lines[i + 1:j + 1] if l.strip()) <= 2)]
        lab = LABEL.match(clean(s))
        bare = len(clean(s)) < 60 and (lab and lab.end() >= len(clean(s)) or len(clean(s)) < 40 and clean(s).endswith((":", "you", "owner", "call", "decision", "decisions")))
        q, at = _numberless(s), n
        if bare and rest and re.match(r"(?:none|nothing)(?:\s+(?:right\s+now|for\s+now|yet|today|new|open|at\s+the\s+moment))?\s*[.!]?$", clean(rest[0][1]), re.I):
            return None                            # 'Decisions for you: none right now.'
        if bare and rest and rest[0][1] and sents[rest[0][0]][0] != i and BULLET.match(lines[sents[rest[0][0]][0]]) and bullets(lines, i):
            pass                                   # it stands over its options
        elif bare and _options_of(i, "", lines, L, sents, reco)[1]:
            pass                                   # it stands over a list of questions
        elif bare and rest:                        # a heading: with the question it stands over, else with what it is about
            m, x = next(((m, x) for m, x in rest if sents[m][0] == i and clean(x).endswith("?")), rest[0])
            if clean(x).endswith("?") or sents[m][0] == i or not (L and any(r["from"] > i for r in L)):
                at, q = m, f"{_numberless(s)} {x}"
        elif not clean(s).endswith("?"):           # a statement: the yes-or-no question before it that says what it is about
            m = next((m for m in range(n - 1, -1, -1) if _kind(sents[m][1]) == "yes" and i - sents[m][0] <= 6 and _advised(m)), None)
            if m is not None:
                at, i, q = m, sents[m][0], sents[m][1]
        c = clean(q)
        if at and len(c) < 60 and re.match(r"(?:that|this|it)(?:['’]s|\s+is)\b|your\s+\w+\.?$", c, re.I) and sents[at - 1][0] == sents[at][0]:
            c = f"{clean(sents[at - 1][1])} {c}"   # 'That's your call.': what is
        lab = LABEL.match(c)
        kind = _kind(c[lab.end():] if lab else c)
        near = sents[at][0]
        opts, many, frm = _options_of(near, kind, lines, L, sents, reco)
        if many:                                   # each has its own answer: they are shown, not offered as options
            head = next((x for j, x in reversed(sents) if j < frm), q)
            r = out(_numberless(head), [], "asked", near)
            stop = next((k for k in range(frm, len(lines)) if lines[k].strip() and not OPT.match(lines[k]) and not BULLET.match(lines[k]) and not re.match(r"\s{2,}", lines[k])), len(lines))
            r["text"] = [cut(re.sub(r"^\s*[-*•]\s+", "", lines[j]), TEXT_CHARS) for j in full if frm <= j < stop][:MAX_OPTS]
            qs = each(_items(lines, frm, stop))
            return {**r, "qs": qs} if qs else r
        say = next((x for m, (j, x) in enumerate(sents) if m > at and j - near <= 4 and (j == near or not OPT.match(lines[j]) and not BULLET.match(lines[j])) and clean(x)[-1:] in ".!?:)" and (RECO.search(x) or m == at + 1 and re.match(r"I['’]d\s", clean(x)))), "")
        if not opts and (kind == "or" or lab and not kind and OR.search(c)):
            opts = either(q, bool(lab))
        rec, qs = "", []
        more = [m for m, (_, x) in enumerate(sents) if m >= at and clean(x).endswith("?")]
        if not opts and kind == "yes" and len(more) == 1:      # a yes to one question only
            opts = [["", "Yes"], ["", "No"]]
            rec = _yesno(say)
        elif not opts and kind == "yes" and more and sents[more[-1]][0] - near <= 4:       # several in a row: each its own, with the rest of its line
            qs = each([["", " ".join([c[lab.end():] if lab and m == at else sents[m][1]] + [x for n_, (j, x) in enumerate(sents) if m < n_ < e and j == sents[m][0]])]
                       for m, e in zip(more, more[1:] + [len(sents)])])
        if lab and kind and len(c) - lab.end() >= 20:
            c = c[lab.end():]
            c = c[:1].upper() + c[1:]
        r = out(c, opts, "asked", near, say)
        if rec:
            r["rec"] = rec
            if len(clean(say)) < 30:
                r.pop("say", None)
        if not opts and not (kind and r.get("say")):
            r["text"] = plain(near)
        if qs:
            r["qs"] = qs
        b = LABEL.match(r["q"])
        if not opts and b and b.end() >= len(r["q"]):
            return None                            # 'Your call:' and nothing else
        return r

    def _advised(m):
        """a yes-or-no question answered with a recommendation right after it"""
        return m + 1 < len(sents) and sents[m + 1][0] - sents[m][0] <= 2 and re.search(r"\bi(?:['’]d)?\s+recommend\s+(?:yes|no|it)\b", clean(sents[m + 1][1]), re.I)

    idle = any(IDLE.search(clean(x)) for _, x in sents)
    asks = [n for n, (i, s) in enumerate(sents) if _asks(s) or WAITING.match(clean(s)) and _options_of(i, "", lines, L, sents, reco)[1]
            and _questions([["", x] for j, x in enumerate(lines) if j > i and OPT.match(x)] or [["", ""]])]
    said = lambda n: clean(sents[n][1]).endswith(("?", ":"))
    asks = [n for n in asks if said(n) or not idle and not _others(n, sents)]
    if asks:                                       # the last one that asks; a question or a heading before a remark
        r = asked(next((n for n in reversed(asks) if said(n) or LABEL.match(clean(sents[n][1])) or re.match(r"#+\s", lines[sents[n][0]])), asks[-1]))
        if r:
            return r
    for r in reversed(L):
        if len(r["opts"]) > MAX_OPTS or _questions(r["opts"]):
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
