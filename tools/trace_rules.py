"""Rules that stop a rewritten resume line from saying more than its approved lines.

Used by rewrite_resume.py. An adversarial test on 25 Dec 2026 got 62 untrue lines past a plain
word check; each rule here answers one kind of trick. A pass is not proof: someone still reads the line.

  act     "Directly managed" is no source for "Director", "training" none for "Trained": an act needs an act
  object  the act keeps its object: "Lead commercial reporting" does not lend "Lead" to an SAP project
  limit   "supporting", "exposure to", "part of", "contributed to" may not fall away
  number  a number keeps its currency, scale, % and what it counts, all from one approved line
  tool    a tool is only tied to work that an approved line ties it to
  join    a number of one programme is not told as a result of another
"""
import html
import re

LIMIT = re.compile(r"\b(support\w*|contribut\w*|participat\w*|member of|part of|exposure|work(?:s|ed)? with|assist\w*|basic)\b", re.I)
TOOLS = ("Microsoft Project", "MS Project", "Primavera", "Concerto", "SAP", "Teamcenter", "Power BI", "CATIA", "Excel")
NUMBER_WORDS = set("""two three four five six seven eight nine ten eleven twelve fifteen twenty thirty forty fifty sixty seventy
eighty ninety dozen dozens hundred hundreds thousand thousands million millions billion billions half double triple twice""".split())
SCALE = {"million": "m", "millions": "m", "billion": "b", "billions": "b", "crore": "cr", "crores": "cr", "lakh": "l", "lakhs": "l"}
# Words that name a thing or a field, not something he did.
NOUNS = set("""management manager managers development design designs training delivery deliveries deliverable deliverables directly
leadership commissioning implementation installation inspection inspections audit audits governance building creation introduction
launch approval approvals""".split())
EXTRA_ACTS = {"commission", "inspect", "audit", "implement", "install", "oversee", "spearhead", "hire", "save", "win"}
TITLES = {"manager", "director", "head", "lead", "owner", "chief", "president", "engineer"}
# Every part a reader takes as something he did; skills, headline and profile are lists, so a lost limit is only a warning there.
STORY = re.compile(r"^(highlights|role|P\d)")


def parts(text):
    text = html.unescape(text)
    return [s for s in re.split(r"(?<=[.;])\s+|\s[–—]\s", text) if s.strip()]


def quantities(text, words, stem, glue):
    """(number, percent, currency, scale, next words) for each number; a digit inside a name such as P6 is no number."""
    text, out = html.unescape(text), []
    for m in re.finditer(r"(?<![A-Za-z\d])(\d[\d,.]*)\+?\s*(%?)", text):
        cur = re.search(r"(USD|INR|EUR|GBP|[$£€₹])\s*$", text[:m.start()])
        rest = re.split(r"[(),;.]", text[m.end():])[0]
        after = words(rest)[:14]
        scale = SCALE.get(after[0], "") if after else ""
        nxt = [stem(w) for w in after if w not in SCALE and (w not in glue or w in ("year", "years")) and not w[0].isdigit()]
        out.append((m[1].rstrip(".,").replace(",", ""), m[2], cur and cur[1], scale, nxt))
    return out


def programme_of(source, lines, words, stem, glue):
    """The programme an approved line belongs to; a highlight belongs to the programme that states its number."""
    if re.fullmatch(r"P\d+(\.\d+)?", source):
        return source.split(".")[0]
    if not re.fullmatch(r"H\d+", source):
        return None
    mine = {q[0] for q in quantities(lines[source], words, stem, glue)}
    homes = {i.split(".")[0] for i, t in lines.items() if re.fullmatch(r"P\d+\.\d+", i)
             and mine & {q[0] for q in quantities(t, words, stem, glue)}}
    return homes.pop() if len(homes) == 1 else None


def judge(where, line, lines, words, stem, strong, glue):
    """(problems, warnings) for one rewritten line whose sources are known to exist."""
    text, ids, means = html.unescape(line["text"]), line["from"], line.get("means") or {}
    problems, warnings = [], []
    bad = lambda why: problems.append(f"{where}: {why}")
    flat = lambda t: words(re.sub(r"[-–—]", " ", t))
    content = lambda t: {stem(w) for w in flat(t)} - glue
    sources = [html.unescape(lines[i]) for i in ids]
    pool = " ".join(sources)
    odd = sorted({c for c in text if ord(c) > 126 and c.isalnum()} | {c for c in text if c in "\u200b\u200c\u200d\ufeff\u00ad"})
    if odd:
        bad(f"unusual characters {odd}; use plain letters and digits")
    for w in sorted(set(flat(text)) & NUMBER_WORDS - set(flat(pool))):
        bad(f"number word '{w}' is not in its sources")
    if [i for i in ids if re.fullmatch(r"C\d+", i)] and not any(s.rstrip(".") in text for i, s in zip(ids, sources) if i[0] == "C"):
        bad("certificate lines (C) are quoted whole or not at all")
    for part in parts(re.sub(r"B\.Tech", "BTech", text)):
        if re.search(r"electronics", part, re.I) and re.search(r"BTech|degree|electronics engineer", part, re.I) and "iploma" not in part:
            bad("Power Electronics is the Diploma; the B.Tech is in Engineering Technology")
    if re.search(r"Primavera|\bP6\b", text) and re.search(r"\d+\+?\s+years?", text) and "basic" not in text.casefold():
        bad("Primavera years are only written together with 'basic'")
    if re.search(r"\bManagement Professional\b", text):
        bad("'Management Professional' reads as the PMP certificate, which is not held")
    if where == "headline":
        for w in sorted(set(flat(text)) & TITLES - set(flat(pool))):
            bad(f"'{w}' in the headline reads as a job title that is not his")
    given = [q for s in sources for q in quantities(s, words, stem, glue)]
    for n, pc, cur, scale, nxt in quantities(text, words, stem, glue):
        if not any((n, pc, cur, scale) == q[:4] and (not nxt or not q[4] or nxt[0] in q[4]) for q in given):
            bad(f"number {n}{pc} does not count the same thing in any one source")
    for n, field in re.findall(r"(\d+)\+?\s+years?(?:[’'] experience)?\s+(?:in|of|as)\s+(?:an?\s+|the\s+)?([\w-]+)", text):
        if not any(n == q[0] and stem(flat(field)[0]) in q[4] for q in given if flat(field)):
            bad(f"no source gives {n} years in {field}")
    acts = {stem(w) for w in strong} | EXTRA_ACTS
    source_parts = [p for s in sources for p in parts(s)]
    is_act = lambda w: stem(w) in acts and w not in NOUNS
    for part in parts(text):
        mine = content(part)
        if part.strip().startswith("Approved ") and not any(p.strip().startswith("Approved ") for p in source_parts):
            bad("no source says he approved this")
        for w in sorted({w for w in flat(part) if is_act(w)}):
            root = stem(w)
            same = [p for p in source_parts if any(stem(z) == root and z not in NOUNS for z in flat(p))]
            if not same:
                bad(f"act '{w}' is not something a source says he did")
            elif not any((content(p) & mine) - {root} for p in same):
                bad(f"act '{w}' belongs to other work in its source")
        named = [t for t in TOOLS if t.casefold() in part.casefold()]
        if STORY.match(where) or where == "profile":
            first = part.strip().split()[0].casefold() if part.strip() else ""
            tool_words = {stem(w) for t in TOOLS for w in flat(t)} | {"project", "erp", "plm", "enterpris", "resourc"}
            for t in named:
                keep = [content(p) - tool_words for p in source_parts if t.casefold() in p.casefold()
                        or t in ("Microsoft Project", "MS Project") and re.search("MS Project|Microsoft Project", p)]
                if keep and not first.startswith("tool") and mine - tool_words and not any(k & mine for k in keep):
                    bad(f"no source ties {t} to this work; name the tools in a sentence of their own")
        homes = {}
        for i in ids:
            home = programme_of(i, lines, words, stem, glue)
            for q in quantities(lines[i], words, stem, glue):
                homes.setdefault(q[0], set()).add(home)
        names = {p: {stem(w) for w in flat(html.unescape(lines[p]).split("|")[0])} for p in lines if re.fullmatch(r"P\d+", p)}
        for i, t in lines.items():  # "on a marine programme" in a highlight names its programme too
            home = programme_of(i, lines, words, stem, glue) if re.fullmatch(r"H\d+", i) else None
            if home:
                names[home] |= {stem(w) for m in re.findall(r"\bon an? ([^.,]+)", t) for w in flat(m)}
        spoken = {p for p, own in names.items() if (own - set().union(*[o for q, o in names.items() if q != p] or [set()])
                                                   - {"system", "equipment", "support", "upgrade", "testing", "test"}) & mine}
        for n, *_ in quantities(part, words, stem, glue):
            if spoken and homes.get(n) and None not in homes[n] and not homes[n] & spoken:
                bad(f"number {n} belongs to another programme than the one named")
    for own in source_parts:
        m = LIMIT.search(own)
        if not m:
            continue
        others = set().union(*[content(p) for p in source_parts if p != own] or [set()])
        only = content(own[m.end():]) - others
        for part in parts(text):
            hit = sorted(only & content(part))
            if len(hit) >= 2 and not LIMIT.search(part):
                note = f"the source says '{m[0]}' about {', '.join(hit[:3])}; that word is gone"
                (problems if STORY.match(where) else warnings).append(f"{where}: {note}")
    for new, old in means.items():
        if not [w for w in flat(str(old)) if w not in glue and len(w) > 2 and not w[0].isdigit()]:
            bad(f"'{old}' is too little to explain '{new}'")
    return problems, warnings
