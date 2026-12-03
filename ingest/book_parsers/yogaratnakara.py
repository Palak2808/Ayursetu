"""Yogaratnakar with Hindi commentary, uploaded as three PDFs (book pages 1–186, 160–351, 352–573).

Structure from the book itself:
* every topic opens with a heading line "अथ …" (e.g. अथ पाण्डुरोगनिदानम्, अथ पाण्डुरोगचिकित्सा);
* verse numbers restart within each topic, each verse followed by its Hindi translation;
* formulations are labelled "इति …" after their verses.
The book has no Sthana/Adhyaya numbering, so passages are cited by section, printed page and verse.
Pages present in two PDFs (160–186) are read once.
"""
from __future__ import annotations

import re
from pathlib import Path

from app.translit import phonetic_key

from . import catalogue
from .common import Line, Verse, YogaMark, clean, is_hindi, page_numbers, read_pages, segment_verses, similar, OCR_MARKER

TEXT = {
    "id": "yogaratnakara", "name": "Yogaratnakara", "name_sa": "योगरत्नाकरः", "acharya": "Yogaratnakara (author not named)",
    "abbreviation": "Y.R.",
    "edition": "Purvardha (first half), Sanskrit text with Hindi commentary; uploaded as three PDFs (book pages "
               "1–186, 160–351, 352–573) ending with 'योगरत्नाकरे पूर्वार्धे आमवातचिकित्सा समाप्ता'; title page not included",
    "publisher": "Not stated in the uploaded PDFs", "year": None, "translator": "Not stated in the uploaded PDFs",
    "license_note": "Hindi commentary may be copyrighted; extracted by OCR for reference use.",
    "citation_style": "page", "translation_lang": "hindi",
}

HEADING = re.compile(r"^\W{0,3}अथ\s*([ऀ-ॿ][^॥|।]{1,45}?)\s*[।|॥:.\-—]*\s*$")
DISEASE_SUFFIX = re.compile(r"(निदान|चिकित्सा|चिकित्सित|लक्षण|सम्प्राप्ति|संप्राप्ति|रूप|उपद्रव|असाध्य)")


def _section_kind(title: str) -> str:
    if re.search(r"चिकित्स", title):
        return "chikitsa"
    if re.search(r"निदान|लक्षण|सम्प्राप्ति|संप्राप्ति|पूर्वरूप|रूपाणि|असाध्य|साध्या", title):
        return "nidana"
    if re.search(r"पथ्य", title):
        return "pathya"
    return "chikitsa"   # formulations and procedures inside a disease block


# OCR misreadings seen in this book's headings (lost initial vowel, ख for श्व, र्च्छ/ष्ण damage)
HEADING_OCR_FIXES = [(r"^\W*न्\W*माद", "उन्माद"), ("खास", "श्वास"), ("मूच्छो", "मूर्च्छा"), ("तृध्णा", "तृष्णा"),
                     ("दाह्न", "दाह"), ("बावव्याधि", "वातव्याधि"), ("वाचरक्त", "वातरक्त"), ("अमबात", "आमवात"),
                     ("अमवात", "आमवात"), ("अस्मक", "भस्मक")]


def _okey(text: str) -> str:
    """Phonetic key made tolerant of frequent OCR confusions in these scans."""
    for pat, rep in HEADING_OCR_FIXES:
        text = re.sub(pat, rep, text)
    text = text.replace(" ", "")
    k = phonetic_key(text)
    k = k.replace("b", "v")
    k = re.sub(r"(?<=[aeiou])[mn](?=[^aeiou])", "", k)       # stray anusvara: कांस → कास
    return k


def _forms(known: dict[str, tuple[str, str, list[str]]]) -> list[tuple[str, str]]:
    out = []
    for did, (name, name_sa, aliases) in known.items():
        for f in [name_sa] + [a for a in aliases if re.search(r"[\u0900-\u097F]", a)]:
            k = _okey(f)
            k = re.sub(r"(?:an|ah|a|n|h)$", "", k) if len(k) >= 5 else k
            if len(k) >= 3:
                out.append((k, did))
    out.sort(key=lambda t: -len(t[0]))
    return out


CUE_WORDS = re.compile(r"(रोग)?(निदान\S*|चिकित्स\S*|लक्षण\S*|सम्प्राप्ति\S*|संप्राप्ति\S*|व्याख्या\S*|प्रारम्भ\S*|माह\S*)")


def _grams(k: str) -> set[str]:
    return {k[i:i + 3] for i in range(len(k) - 2)} or {k}


def disease_in(title: str, forms: list[tuple[str, str]]) -> str | None:
    """The longest disease name contained in a heading; for cue headings, a fuzzy match on the stem."""
    tk = _okey(title)
    for k, did in forms:
        if (len(k) >= 4 and k in tk) or tk == k or tk.startswith(k):
            return did      # short names (3 letters) only at the start
    stem = CUE_WORDS.sub("", title.replace(" ", ""))
    if stem == title.replace(" ", "") or len(stem) < 3:
        return None
    sk = _okey(stem)
    best, bid = 0.0, None
    for k, did in forms:
        if len(k) < 4:
            continue
        g1, g2 = _grams(sk), _grams(k)
        sc = len(g1 & g2) / len(g1 | g2)
        if sc > best:
            best, bid = sc, did
    return bid if best >= 0.45 else None


def match_disease(title: str, known: dict[str, tuple[str, str, list[str]]]) -> str | None:
    return disease_in(title, _forms(known))


def parse(ocr_dirs: list[Path], pdf_name: str) -> dict:
    # 1. pages from the three PDFs in order, with printed page numbers; read overlapping pages once
    seq = []
    seen_pages: set[int] = set()
    for d in ocr_dirs:
        pages = read_pages(d)
        bp = page_numbers(pages)
        for pdf, half, text in pages:
            b = bp.get((pdf, half))
            if b is not None and b in seen_pages:
                continue
            if b is not None:
                seen_pages.add(b)
            seq.append((d.name, pdf, half, b, text))
    # 2. sections from "अथ …" headings
    lines: list[Line] = []
    titles: list[tuple[str, int | None]] = [("Opening pages", None)]
    sec = 0
    for dname, pdf, half, b, text in seq:
        body = [l for l in text.splitlines() if l.strip()]
        if body and (re.search(r"योगर", body[0]) or len(clean(body[0])) < 14):
            body = body[1:]  # running head
        for raw in body:
            t = clean(raw)
            m = HEADING.match(t)
            if m and not OCR_MARKER.search(t) and not is_hindi(t) and len(t.split()) <= 6:
                sec += 1
                title = catalogue.clean_label(m.group(1))
                if title and "\u093e" <= title[0] <= "\u094c":   # अथ + अ… sandhi: "अथाष्ट…" → "अष्ट…"
                    title = "अ" + title[1:] if title[0] == "\u093e" else title[1:]
                titles.append((title, b))
                continue
            lines.append(Line(raw, pdf, half, b, (sec, dname)))
    # verse numbering restarts per section; ctx carries the PDF folder so pages keep their PDF number
    for ln in lines:
        ln.ctx = (ln.ctx[0],)
    marks: list[YogaMark] = []
    verses, warnings = segment_verses(lines, translation="hindi", yoga_marks=marks)

    # 3. sections → diseases. A heading that names a disease starts that disease's block; headings
    #    without a disease name (formulations, sub-types, pathya) belong to the block they are in.
    known = {**catalogue.DISEASES, **catalogue.EXTRA_DISEASES}
    forms = _forms(known)
    used_extra: dict[str, tuple[str, str, list[str]]] = {}
    sec_disease: dict[int, tuple[str, str]] = {}
    current = None
    cue = re.compile(r"निदान|चिकित्स|लक्षण|सम्प्राप्ति|संप्राप्ति|रोग|पूर्वरूप|उपद्रव|भेद|ज्वर")
    for i, (title, _) in enumerate(titles):
        did = disease_in(title, forms)
        if did and not cue.search(title.replace(" ", "")):
            did = None      # a disease word without a cue does not start a block (e.g. आनाह in अन्नाहार)
        if did:
            current = did
            if did in catalogue.EXTRA_DISEASES:
                used_extra[did] = catalogue.EXTRA_DISEASES[did]
        if current:
            sec_disease[i] = (current, _section_kind(title))
    new_diseases = used_extra
    passages, links = [], []
    for v in verses:
        idx = v.ctx[0]
        title = titles[idx][0] if idx < len(titles) else ""
        pid = f"yogaratnakara.{idx}.{v.start}" + (f"-{v.end}" if v.end != v.start else "")
        passages.append({
            "id": pid, "text_id": TEXT["id"], "sthana": "Yogaratnakara", "sthana_sa": None, "adhyaya": idx,
            "pada": None, "adhyaya_title": title, "shloka_start": v.start, "shloka_end": v.end,
            "sanskrit": v.sanskrit, "hindi": v.translation or None, "english": None, "interpretation": None,
            "page": v.pdf_page, "book_page": v.book_page, "extraction_method": "ocr",
            "verification_status": "unverified", "notes": None,
        })
        if idx in sec_disease:
            did, kind = sec_disease[idx]
            links.append((did, pid, kind))
    yogas = []
    # formulation headings: "अथ सितोपलादिचूर्णम्", "अथ त्रिभुवनकीर्तिरसः" … → all verses of that section
    first_verse: dict[int, Verse] = {}
    for v in verses:
        first_verse.setdefault(v.ctx[0], v)
    for i, (title, b) in enumerate(titles):
        if i in sec_disease and catalogue.kalpana_of(title) and catalogue.is_yoga_label(title) and i in first_verse:
            v = first_verse[i]
            yogas.append({"name_sa": title, "disease_id": sec_disease[i][0], "book_page": b,
                          "passage_id": f"yogaratnakara.{i}.{v.start}" + (f"-{v.end}" if v.end != v.start else ""),
                          "all_passages": [f"yogaratnakara.{i}.{x.start}" + (f"-{x.end}" if x.end != x.start else "")
                                           for x in verses if x.ctx[0] == i]})
    for mk in marks:
        idx = mk.ctx[0]
        if idx not in sec_disease or sec_disease[idx][1] != "chikitsa" or mk.verse_start is None:
            continue
        v = next((x for x in verses if x.ctx == mk.ctx and x.start <= mk.verse_start <= x.end), None)
        if v is None:
            continue
        yogas.append({"name_sa": mk.name, "disease_id": sec_disease[idx][0], "book_page": mk.book_page,
                      "passage_id": f"yogaratnakara.{idx}.{v.start}" + (f"-{v.end}" if v.end != v.start else "")})
    return {"text": dict(TEXT, source_file=pdf_name), "passages": passages, "disease_links": links, "yogas": yogas,
            "new_diseases": new_diseases, "warnings": warnings, "sections": titles}
