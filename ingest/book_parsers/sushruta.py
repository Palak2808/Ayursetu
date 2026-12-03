"""Sushruta Samhita with Dr. Ambika Dutt Shastri's Hindi commentary, two uploaded volumes:

* sushrut_1 (Ambika Dutt Shastri)  – Part 1: Sutra, Nidana, Sharira, Chikitsa, Kalpa Sthana (two-column pages)
* Susrta_samhita_2                 – Uttara Tantra (two-page spreads)

Structure from the books themselves:
* running heads "अध्यायः १८ ] उत्तरतन्त्रम् १०१" / "अध्यायः १४ ] सूत्रस्थानम् ७०" give Sthana and Adhyaya
  (5-page majority vote, so one misread head cannot move the chapter);
* chapter openings "अथातो … व्याख्यास्यामः" place chapter breaks inside a page and give the chapter title;
* colophons "इति सुश्रुतसंहितायां …" are excluded from verse text;
* verses close with ॥n॥ and the book's Hindi translation follows, repeating the number;
* for chapters whose title names no disease, the disease is taken from the book's own contents
  description of that chapter (e.g. Uttara Tantra 3 "… वर्त्मरोगों की संख्या …").
"""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from . import catalogue
from .common import to_int, Line, YogaMark, clean, is_hindi, page_numbers, read_pages, segment_verses
from .yogaratnakara import _forms, _okey, disease_in

STHANAS = [  # Sushruta's own order
    ("su", "Sutra Sthana", "सूत्रस्थानम्", r"सूत्रस्थान|सुत्रस्थान|सूत्रस्थ"),
    ("ni", "Nidana Sthana", "निदानस्थानम्", r"निदानस्थान|निदानस्थ"),
    ("sha", "Sharira Sthana", "शारीरस्थानम्", r"शारीरस्थान|शरीरस्थान|शारीरस्थ"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", r"चिकित्सितस्थान|चिकित्सास्थान|चिकित्सितस्थ|चिकित्सास्थ"),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", r"कल्पस्थान|कल्पस्थ"),
    ("u", "Uttara Tantra", "उत्तरतन्त्रम्", r"उत्तरतन्त्र|त्तरतन्त्र|उत्तरतस्र|त्तरतस्र|उत्तरतन्‍त्र|तन्त्रम"),
]
VOLUMES = {
    "susruta_ad": {"pdf": "sushrut_1 (ambika dutt shastri).pdf", "sthanas": ["su", "ni", "sha", "ci", "ka"],
                   "part": "Part 1 (Sutra, Nidana, Sharira, Chikitsa, Kalpa Sthana)"},
    "susruta_ut": {"pdf": "Susrta_samhita_2.pdf", "sthanas": ["u"], "part": "Part 2 (Uttara Tantra)"},
}
TEXT = {
    "id": "sushruta", "name": "Sushruta Samhita", "name_sa": "सुश्रुतसंहिता", "acharya": "Sushruta",
    "abbreviation": "Su.",
    "edition": "Hindi commentary by Dr. Ambika Dutt Shastri; uploaded as two volumes: Part 1 (Sutra, Nidana, Sharira, "
               "Chikitsa, Kalpa Sthana) and Part 2 (Uttara Tantra). Publisher details on the imprint page are not "
               "legible in the scan.",
    "publisher": "Not legible in the uploaded scan", "year": None, "translator": "Dr. Ambika Dutt Shastri",
    "license_note": "Hindi commentary is copyrighted; extracted by OCR for reference use.",
    "citation_style": "sthana", "translation_lang": "hindi",
}

HEAD_CHAPTER = re.compile(r"अध्याय[ःः:;]?\s*[|।]?\s*([०-९0-9]{1,2})\s*[|।]?\s*[\]|)]")
OPENING = re.compile(r"अथा?त[ःो]?\s*([ऽड5षःं]्?)?\s*(.{2,60}?)\s*(?:मध्यायं|अध्यायं|ध्यायं|व्याख्या|याख्या)")
COLOPHON = re.compile(r"सुश्रुतसंहिताया|सुश्रुतसंहितायां|सुश्रुते\s|इति\s+श्री|इत्यायुर्वेद|नामाध्याय|नाम\s*\S*ध्याय")
# chapter counts as the book itself states them (Sutra 46, Nidana 16, Sharira 10, Chikitsa 40,
# Kalpa 8; the Uttara Tantra's last colophon is "षट्षष्टितमोऽध्यायः", 66)
MAX_CHAPTERS = {"su": 46, "ni": 16, "sha": 10, "ci": 40, "ka": 8, "u": 66}
DEV = str.maketrans("०१२३४५६७८९", "0123456789")
# chapter-end colophon carrying the chapter number: "… चतुश्चत्वारिंशत्तमोऽध्यायः ॥४४॥"
# "… शालाक्यतन्त्रे वाताभिष्यन्दप्रतिषेधो नाम नवमोऽध्यायः" — the chapter's own name
COLOPHON_TITLE = re.compile(r"([\u0900-\u097F]{5,}?)(?:ो|ं|:|ः)\s*नाम")
COLOPHON_NUM = re.compile(r"[ऽड5$]?\s*ध्याय[ःः:]?\s*[|।॥]+\s*([०-९0-9]{1,2})\s*[|।॥]")


def _sthana_of(head: str, allowed: list[str]) -> int | None:
    for i, (code, _, _, rx) in enumerate(STHANAS):
        if code in allowed and re.search(rx, head):
            return i
    return None


def _head_label(text: str, allowed: list[str]) -> tuple[int | None, int | None]:
    head = " ".join([l for l in text.splitlines() if l.strip()][:2])
    m = HEAD_CHAPTER.search(head)
    chap = int(m.group(1).translate(DEV)) if m else None
    sth = _sthana_of(head, allowed)
    if sth is None and len(allowed) == 1 and m:
        sth = next(i for i, s in enumerate(STHANAS) if s[0] == allowed[0])
    return sth, chap


def _labels(pages, allowed):
    """Smoothed (sthana_idx, chapter) per page from running heads."""
    raw = []
    last_sth = None
    for pdf, half, text in pages:
        sth, chap = _head_label(text, allowed)
        if sth is not None:
            last_sth = sth
        elif chap is not None:
            sth = last_sth
        raw.append((sth, chap) if (sth is not None and chap) else None)
    # monotonic pass; a head that jumps ahead and is contradicted by the next head is an OCR misread
    # (e.g. १ read as ९), so it is ignored
    idx = [i for i, x in enumerate(raw) if x is not None]
    nxt_of = {i: (raw[idx[k + 1]] if k + 1 < len(idx) else None) for k, i in enumerate(idx)}
    out, cur = [], None
    for i in range(len(raw)):
        lab = raw[i]
        if lab is not None:
            nxt = nxt_of[i]
            if cur is None:
                if nxt is not None and (nxt < lab or (nxt[0] == lab[0] and nxt[1] - lab[1] > 1)):
                    lab = None
            elif lab < cur:
                lab = None
            elif lab > cur:
                jump = lab[1] - cur[1] if lab[0] == cur[0] else 0
                if jump > 1 and (nxt is None or nxt < lab or (nxt[0] == lab[0] and nxt[1] - lab[1] > 1)):
                    lab = None          # unconfirmed jump: an OCR misread of the head
        if lab is not None:
            cur = lab
        out.append(cur)
    return out


def parse_volume(ocr_dir: Path, key: str) -> tuple[list, list, dict, list]:
    vol = VOLUMES[key]
    pages = read_pages(ocr_dir)
    bp = page_numbers(pages)
    labels = _labels(pages, vol["sthanas"])
    titles: dict[tuple[int, int], str] = {}
    lines: list[Line] = []
    state = None
    in_colophon = False
    since_switch = 99
    anchor = 0              # index in `lines` where the current chapter started
    fresh = False           # a numbered colophon has just set the next chapter
    anchor_opened = False   # the current chapter began at an opening line
    closed: list[int] = []  # chapter numbers confirmed by colophons, in order
    heads: list = []        # raw running-head chapter number of each line's page
    last_t = ""
    skip = _misbound_pages(pages)
    for i, (pdf, half, text) in enumerate(pages):
        if (pdf, half) in skip:
            continue                    # leaves bound out of order; the same pages recur in place
        target = labels[i]
        _hm = HEAD_CHAPTER.search(" ".join([l for l in text.splitlines() if l.strip()][:5]))
        page_head = int(_hm.group(1).translate(DEV)) if _hm else None
        ahead = next((labels[j] for j in range(i, min(i + 4, len(labels)))
                      if labels[j] is not None and (state is None or labels[j] > state)), None)
        if state is None:
            state = target
        body = [l for l in text.splitlines() if l.strip()]
        if body and (HEAD_CHAPTER.search(body[0]) or re.search(r"स्थानम|तन्त्रम|विषयसूची|सुश्रुतसंहिता", body[0])
                     or len(clean(body[0])) < 8):
            body = body[1:]
        has_opening = any(_is_opening(l) for l in body)
        if target is not None and state is not None and target > state and not has_opening \
                and (target[0] != state[0] or target[1] - state[1] <= 4):
            state, since_switch, anchor = target, 0, len(lines)
            fresh, anchor_opened = False, False
        for raw in body:
            t = clean(raw)
            prev_t, last_t = last_t, t
            mc = COLOPHON_NUM.search(t)
            if mc and state is not None and not is_hindi(t):
                n = _colophon_number(mc.group(1), state[1])
                mt = COLOPHON_TITLE.search(prev_t + " " + t)
                col_title = None
                if mt:
                    raw_title = mt.group(1)
                    mm = re.match(r"^.*?(?:व्याख्याया|भाषाया|टीकाया|तन्त्रे|तन्रे)(म?)", raw_title)
                    if mm and len(raw_title) > mm.end() + 3:
                        # "…व्याख्यायामन्धपूतना…": the अ after म is elided in sandhi
                        raw_title = ("अ" if mm.group(1) else "") + raw_title[mm.end():]
                    col_title = catalogue.clean_label(raw_title)
                if closed and n == closed[-1]:
                    in_colophon = False                     # the commentary repeats the colophon
                    continue
                if n == state[1] - 1 and anchor_opened and len(lines) - anchor <= 15 and n not in closed:
                    closed.append(n)        # the previous chapter's colophon, OCR'd after the next opening
                    in_colophon = False
                    continue
                if n >= 1 and -3 <= n - state[1] <= 6:
                    if n in closed or (n < state[1] and state in titles and anchor_opened):
                        n = state[1]        # a misread number (the chapter began at its own opening)
                    same = None             # does the colophon name the chapter we are in?
                    if col_title and titles.get(state):
                        same = _similar(col_title, titles[state])
                    if n > state[1] and (n - state[1] >= 2 or same is False):
                        # openings were missed; pages whose own head names a chapter in between
                        # keep it, the rest of the run stays with the chapter it started in
                        cur = state[1]
                        for k in range(anchor, len(lines)):
                            h = heads[k]
                            if h is not None and cur < h <= n:
                                cur = h
                            lines[k].ctx = (state[0], cur)
                    elif n != state[1]:                     # the count drifted: relabel this chapter
                        for ln in lines[anchor:]:
                            ln.ctx = (state[0], n)
                        if state in titles and (state[0], n) not in titles:
                            titles[(state[0], n)] = titles.pop(state)
                    if col_title and (state[0], n) not in titles:
                        titles[(state[0], n)] = col_title
                    closed.append(n)
                    state = (state[0], n + 1)
                    anchor, since_switch, fresh, anchor_opened = len(lines), 0, True, False
                    in_colophon = False
                    continue
            if COLOPHON.search(t):
                in_colophon = True
            if in_colophon:
                if re.search(r"[|।॥]\s*[०-९0-9]{1,3}\s*[|।॥]", t) or len(t) < 60:
                    in_colophon = False
                continue
            if _is_opening(t) and state is None:
                # the volume's first opening, before any running head is legible: chapter 1
                first = next(i for i, st in enumerate(STHANAS) if st[0] == vol["sthanas"][0])
                state, since_switch, anchor, fresh = (first, 1), 0, len(lines), True
            if _is_opening(t) and state is not None:
                if ahead is not None and ahead[0] != state[0]:
                    state, anchor = ahead, len(lines)       # first chapter of the next Sthana
                    since_switch = 0
                elif since_switch > 12 and not fresh:
                    state = (state[0], state[1] + 1)        # each opening starts the next chapter
                    since_switch, anchor = 0, len(lines)
                fresh = False
                anchor_opened = True
                m = OPENING.search(t)
                if m and state not in titles:
                    title = re.sub(r"^[ऽड5षःं]्?", "", m.group(2))
                    if m.group(1) and not title.startswith("अ"):
                        title = "अ" + title            # अथातोऽपस्मार… (avagraha elides अ)
                    title = re.sub(r"(?:[मस]ध्[वय]ा?य?ा?य)[ंम्॑]*$", "", title) or title   # "…मध्यायं"
                    titles[state] = catalogue.clean_label(title)
            if state is None:
                continue
            lines.append(Line(raw, pdf, half, bp.get((pdf, half)), state))
            heads.append(page_head)
            since_switch += 1
    marks: list[YogaMark] = []
    verses, warnings = segment_verses(lines, translation="hindi", yoga_marks=marks)
    contents = _contents_descriptions(pages) if key == "susruta_ut" else {}
    return verses, warnings, titles, [contents]


# OCR misreadings in this scan's chapter names (ष read as प, र्श as श, ष्ठ as ए, व as ब …),
# corrected only where the reading is unambiguous; the verses themselves are left as OCR'd
TITLE_OCR = [("अशसां", "अर्शसां"), ("ऽशो", "ऽर्शो"), ("कुए", "कुष्ठ"), ("अमेंह", "प्रमेह"), ("निदाल", "निदान"),
             ("बिद्रधी", "विद्रधी"), ("विद्गधी", "विद्रधी"), ("अविसप", "विसर्प"), ("विसप", "विसर्प"),
             ("बातव्याधि", "वातव्याधि"), ("श्रास", "श्वास"), ("प्रतिपेध", "प्रतिषेध"), ("दोप", "दोष"),
             ("मूपिक", "मूषिक"), ("मुपिक", "मूषिक"), ("चिक्रित्सित", "चिकित्सित"), ("चिकित्मित", "चिकित्सित"),
             ("उदरागां", "उदराणां"), ("मुत्रकृच्छु", "मूत्रकृच्छ्र"), ("मूत्रकृच्छु", "मूत्रकृच्छ्र"),
             ("इलेष्मा", "श्लेष्मा"), ("एछेद्य", "छेद्य"), ("नयनाभिषात", "नयनाभिघात")]
KALPA_OCR = [("विप", "विष"), ("जड्रम", "जङ्गम")]


# "स्वस्थवृत्त" (regimen of the healthy) is not श्वास; "अमानुषोपसर्ग" (seizure by spirits) is not शोफ
NOT_DISEASE_TITLES = ("स्वस्थ", "अमानुषोपसर्ग")


def _strict_disease(title: str, forms) -> str | None:
    tk = _okey(title)
    for k, did in forms:
        if len(k) >= 4 and tk.startswith(k):    # "कृत्याकृत्य" contains yakrt but names no disease
            return did
    return None


def _fix_title(title: str | None, code: str) -> str | None:
    if not title:
        return title
    title = title.lstrip("&ा ").strip()
    for a, b in TITLE_OCR + (KALPA_OCR if code == "ka" else []):
        title = title.replace(a, b)
    return title


def _similar(a: str, b: str) -> bool:
    """Do two OCR'd chapter names (an opening's and a colophon's) name the same chapter?"""
    ka, kb = _okey(a), _okey(b)
    ga = {ka[i:i + 2] for i in range(len(ka) - 1)}
    gb = {kb[i:i + 2] for i in range(len(kb) - 1)}
    if not ga or not gb:
        return True
    return len(ga & gb) / min(len(ga), len(gb)) >= 0.5


def _colophon_number(digits: str, expected: int) -> int:
    """The chapter number of a colophon. OCR often reads १ as ९ and ५ as ७ in these scans
    ("एकादशोऽध्यायः ॥१९॥", "पञ्चमोऽध्यायः ॥७॥"); of the readings, the one nearest the running
    count wins."""
    cands = {digits}
    for a, b in (("९", "१"), ("७", "५")):
        for c in list(cands):
            for i, ch in enumerate(c):
                if ch == a:
                    cands.add(c[:i] + b + c[i + 1:])
    nums = sorted({int(c.translate(DEV)) for c in cands if c.translate(DEV).isdigit()},
                  key=lambda v: (abs(v - expected), v != int(digits.translate(DEV))))
    return nums[0]


def _misbound_pages(pages) -> set:
    """Pages whose printed page numbers agree with each other but not with their neighbours.

    The Uttara Tantra scan has printed pages 544-556 bound a second time inside
    chapter 39; the running heads give them away. Such a run is skipped, and the
    pages are read where they belong. OCR noise in heads is scattered, so only a
    run of at least four sides with a consistent offset counts."""
    import statistics
    obs = []            # (pdf, half, offset)
    for pdf, half, text in pages:
        head = " ".join([l for l in text.splitlines() if l.strip()][:2])
        nums = [to_int(n) for n in re.findall(r"(?<![०-९0-9])([०-९0-9]{3})(?![०-९0-9])", head)]
        if nums:
            obs.append((pdf, half, nums[0] - (2 * pdf + (1 if half == "R" else 0))))
    cand = []
    for pdf, half, o in obs:
        near = [v for q, _, v in obs if abs(q - pdf) <= 12]
        if len(near) >= 8 and abs(o - statistics.median(near)) > 100:
            cand.append((pdf, half, o))
    out: set = set()
    used = set()
    for pdf, half, o in cand:
        if (pdf, half) in used:
            continue
        run = [(q, h) for q, h, v in cand if abs(v - o) <= 6 and abs(q - pdf) <= 8]
        if len(run) >= 4:
            lo, hi = min(q for q, _ in run), max(q for q, _ in run)
            if hi > lo:
                used |= set(run)
                for q in range(lo, hi + 1):
                    out |= {(q, "L"), (q, "R"), (q, "S")}
    return out


def _is_opening(line: str) -> bool:
    t = clean(line)
    if not OPENING.search(t) or is_hindi(t) or not re.match(r"^[\W]{0,3}[आअ]?अथ|^[\W]{0,3}अथ", t):
        return False
    # a comma before "व्याख्या…" means the opening is quoted inside a sentence
    head = t.split("व्याख्या")[0] if "व्याख्या" in t else t
    return "," not in head


HINDI_ORDINAL_LINE = re.compile(r"^\W*\S{2,14}\s*अध्याय\b|^\W*\S{2,14}अध्याय")


def _contents_descriptions(pages) -> dict[int, str]:
    """Chapter number → the book's own contents description (Uttara Tantra volume, 'विषय उपोद्घात')."""
    blocks: list[str] = []
    started = False
    for pdf, half, text in pages:
        if pdf > 20:
            break
        for raw in text.splitlines():
            t = clean(raw)
            if not t:
                continue
            if "उपोद" in t or "प्रथमअध्याय" in t.replace(" ", ""):
                started = True
            if not started:
                continue
            if HINDI_ORDINAL_LINE.match(t) and len(t.split()) <= 5:
                blocks.append("")
                continue
            if blocks:
                blocks[-1] += " " + t
    return {i + 1: b for i, b in enumerate(blocks)}


ORGANS = {  # organ words the book's text uses → disease group
    "netraroga": ["नेत्र", "नयन", "दृष्टि", "अक्षि", "आँख", "वर्त्म"],
    "karnaroga": ["कर्ण", "कान"],
    "nasaroga": ["नासा", "नासिका", "नाक"],
    "shiroroga": ["शिरोरोग", "शिरःशूल", "शिर"],
    "mukharoga": ["मुखरोग", "दन्त", "ओष्ठ", "जिह्वा", "तालु", "कण्ठ"],
    "balaroga": ["बालक", "शिशु", "बालरोग"],
}


def _dominant_disease(verses, forms, title: str | None = None, other: bool = True) -> str | None:
    """For a chapter whose title names no disease:
    * an organ chapter (title or ≥40% of passages name the organ) → that organ's disease group;
    * otherwise a disease named in at least half of the chapter's passages (and ≥5 of them)."""
    if not verses:
        return None
    organ_hits: Counter = Counter()
    for organ, words_ in ORGANS.items():
        if title and any(w in title for w in words_):
            return organ
        organ_hits[organ] = sum(1 for v in verses if any(w in (v.sanskrit + " " + v.translation) for w in words_))
    organ, n = organ_hits.most_common(1)[0]
    if n >= 4 and n >= 0.5 * len(verses):
        return organ
    if not other:
        return None
    per: Counter = Counter()
    for v in verses:
        found = set()
        for w in re.findall(r"[\u0900-\u0963\u0966-\u097F]{3,}", v.sanskrit + " " + v.translation):
            wk = _okey(w)
            for k, did in forms:
                if len(k) >= 4 and did not in catalogue.NO_MENTION_LINKS and wk.startswith(k):
                    found.add(did)
                    break
        per.update(found)
    if not per:
        return None
    did, n = per.most_common(1)[0]
    return did if n >= 5 and n >= len(verses) / 2 else None


def _disease_from_description(desc: str, forms) -> str | None:
    counts: Counter = Counter()
    for w in re.findall(r"[ऀ-ॣ०-ॿ]{3,}", desc):
        wk = _okey(w)
        for k, did in forms:
            if len(k) >= 4 and wk.startswith(k):
                counts[did] += 1
                break
    if not counts:
        return None
    did, n = counts.most_common(1)[0]
    return did if n >= 2 else None


def parse(ocr_dirs: list[Path], pdf_name: str) -> dict:
    forms = _forms({**catalogue.DISEASES, **catalogue.EXTRA_DISEASES})
    passages, links, warnings_all, chapter_info = [], [], [], {}
    for d in ocr_dirs:
        if d.name not in VOLUMES:
            continue
        verses, warnings, titles, (contents,) = parse_volume(d, d.name)
        for v in verses:                    # the book's own chapter counts (Uttara Tantra ends at 66)
            code = STHANAS[v.ctx[0]][0]
            if v.ctx[1] > MAX_CHAPTERS[code]:
                v.ctx = (v.ctx[0], MAX_CHAPTERS[code])
        titles = {k: _fix_title(t, STHANAS[k[0]][0]) for k, t in titles.items()
                  if k[1] <= MAX_CHAPTERS[STHANAS[k[0]][0]]}
        warnings_all += warnings
        chap_disease: dict[tuple[int, int], tuple[str, str]] = {}
        by_chap: dict[tuple[int, int], list] = {}
        for v in verses:
            by_chap.setdefault(v.ctx, []).append(v)
        for key_ in by_chap:
            titles.setdefault(key_, None)
        for (sth, chap), title in titles.items():
            code = STHANAS[sth][0]
            organ = next((o for o, ws in ORGANS.items() if title and code == "u" and any(w in title for w in ws)), None)
            if code == "sha" or not title or title.startswith(NOT_DISEASE_TITLES):
                did = organ             # Sharira (anatomy) chapters name no disease
            elif code == "su":
                did = _strict_disease(title, forms)     # only a disease named outright in the title
            else:
                did = organ or disease_in(title, forms)
            if did is None and code in ("ni", "ci", "u"):
                # the disease the chapter's own verses and Hindi translation name most often
                did = _dominant_disease(by_chap.get((sth, chap), []), forms, title, other=title is None)
            if did:
                section = "nidana" if code == "ni" else ("chikitsa" if code in ("ci", "u") else "other")
                chap_disease[(sth, chap)] = (did, section)
            chapter_info[(code, chap)] = title
        for v in verses:
            sth, chap = v.ctx
            code, sthana, sthana_sa, _ = STHANAS[sth]
            pid = f"sushruta.{code}.{chap}.{v.start}" + (f"-{v.end}" if v.end != v.start else "")
            title = titles.get((sth, chap))
            passages.append({
                "id": pid, "text_id": "sushruta", "sthana": sthana, "sthana_sa": sthana_sa, "adhyaya": chap,
                "pada": None, "adhyaya_title": title, "shloka_start": v.start, "shloka_end": v.end,
                "sanskrit": v.sanskrit, "hindi": v.translation or None, "english": None, "interpretation": None,
                "page": v.pdf_page, "book_page": v.book_page, "extraction_method": "ocr",
                "verification_status": "unverified",
                "notes": f"Volume: {VOLUMES[d.name]['part']}",
            })
            if (sth, chap) in chap_disease:
                did, section = chap_disease[(sth, chap)]
                links.append((did, pid, section))
    # duplicate ids across volumes cannot happen (different Sthanas), but guard anyway
    seen, uniq = set(), []
    for p in passages:
        if p["id"] not in seen:
            seen.add(p["id"])
            uniq.append(p)
    return {"text": dict(TEXT, source_file=pdf_name), "passages": uniq, "disease_links": links, "yogas": [],
            "warnings": warnings_all, "chapters": chapter_info}
