"""Bhela Samhita, Chikitsa Sthana (Sanskrit text only; Maharishi University of Management,
Vedic Literature Collection).

The PDF's own text layer uses a legacy (non-Unicode) font, so the pages are OCR'd.
Structure from the book itself: verse numbers printed at the end of the verse line,
chapter openings "अथातो …चिकित्सितं व्याख्यास्यामः" and colophons
"इति भेले चिकित्सिते …ऽध्यायः". The book gives no translation.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import catalogue
from .common import Line, YogaMark, clean, read_pages, segment_verses
from .yogaratnakara import match_disease

TEXT = {
    "id": "bhela", "name": "Bhela Samhita", "name_sa": "भेलसंहिता", "acharya": "Bhela", "abbreviation": "Bh.",
    "edition": "Chikitsa Sthana, Sanskrit text (Maharishi University of Management, Vedic Literature Collection)",
    "publisher": "Maharishi University of Management (Vedic Literature Collection)", "year": None, "translator": None,
    "license_note": "As distributed in the Vedic Literature Collection; extracted by OCR for reference use.",
    "citation_style": "sthana", "translation_lang": None,
}

# verse number printed at the end of the line, without dandas (also tolerate dandas)
END_NUMBER = re.compile(r"(?:(?<=\s)|(?<=[।॥|]))[|।॥]{0,2}\s*([0-9०-९]{1,3})(?:\s*[-–]\s*([0-9०-९]{1,3}))?\s*[|।॥]{0,2}\s*$")
OPENING = re.compile(r"अथा?त?[ःो5ड]?\s*(.{2,40}?)\s*(?:\S?\S?याख्या|ध्यायः|ताध्याय)")
COLOPHON = re.compile(r"इति\s*भेले|भेले\s*चिकित्सिते")
# chapter head line "<ordinal>ऽध्यायः", OCR'd as …ड्थ्यायः / …ष्थ्यायः / …ड्ध्यायः / …ड्घ्यायः
CHAPTER_HEAD = re.compile(r"^\W*[ऀ-ॿ]{2,16}?(?:[ऽडषज5]्?)?[धथघ]्यायः?\W*$")
# OCR variants of ordinal words seen in this PDF (ड्वितीय → द्वितीय, पद्चनदश → पञ्चदश, घोडश → षोडश …)
ORDINAL_OCR = [("ड्वि", "द्वि"), ("ट्वा", "द्वा"), ("ट्वि", "द्वि"), ("पश्ञ", "पञ्च"), ("पद्चन", "पञ्च"), ("पद्जन", "पञ्च"),
               ("पदच्न", "पञ्च"), ("पद्च", "पञ्च"), ("सप्तर", "सप्त"), ("सप्र", "सप्त"), ("घोड", "षोड"), ("षडिवं", "षड्विं"),
               ("अष्टला", "अष्टा"), ("विशो", "विंशो")]
RUNNING_HEAD = re.compile(r"चिकित्सास्थान|Bhela|MAHARISHI|VEDIC", re.I)
ORDINALS = ["प्रथम", "द्वितीय", "तृतीय", "चतुर्थ", "पञ्चम", "षष्ठ", "सप्तम", "अष्टम", "नवम", "दशम", "एकादश", "द्वादश",
            "त्रयोदश", "चतुर्दश", "पञ्चदश", "षोडश", "सप्तदश", "अष्टादश", "एकोनविंश", "विंश", "एकविंश", "द्वाविंश",
            "त्रयोविंश", "चतुर्विंश", "पञ्चविंश", "षड्विंश", "सप्तविंश", "अष्टाविंश", "एकोनत्रिंश", "त्रिंश"]


def ordinal(text: str) -> int | None:
    for a, b in ORDINAL_OCR:
        text = text.replace(a, b)
    text = text.replace("विंंश", "विंश")
    for i, w in sorted(enumerate(ORDINALS, start=1), key=lambda t: -len(t[1])):
        if w in text:
            return i
    return None


TITLE_FIXES = [("धथातो ", ""), ("अशसां", "अर्शसां"), ("वबण", "व्रण"), ("मूत्रकृच्छु", "मूत्रकृच्छ्र")]
OPEN_PREFIX = re.compile(r"^\W*अ?ध?था?त?[ःो5डऽ]?\s*")


def _opening_title(t: str) -> str | None:
    """Title from an opening line 'अथातो Xचिकित्सितं व्याख्यास्यामः इति ह स्माह …' (OCR-tolerant)."""
    if not re.match(r"^\W*अ?ध?थ", t) or not re.search(r"स्माह|चिकित्स|याख्य|यार्या|ध्यायः", t):
        return None
    m = OPEN_PREFIX.match(t)
    elided = bool(re.match(r"^\W*अध?था?तो?\s*[5डऽ]", t))       # अथातोऽपस्मार… → अपस्मार
    rest = re.split(r"\s+\S*(?:याख्य|यार्य|याखय|ख्यास्य)|\s+इति\b|ध्यायः", t[m.end():])[0]
    rest = re.sub(r"^[ऽड5]", "", rest).strip()
    if elided and rest and not rest.startswith("अ"):
        rest = "अ" + rest
    for a, b in TITLE_FIXES:
        rest = rest.replace(a, b)
    return catalogue.clean_label(rest) or None


def parse(ocr_dir: Path, pdf_name: str) -> dict:
    pages = read_pages(ocr_dir)
    lines: list[Line] = []
    chap = None          # chapter number
    titles: dict[int, str] = {}
    lines_since_head = 99
    for pdf, half, text in pages:
        for raw in text.splitlines():
            t = clean(raw)
            if not t or RUNNING_HEAD.search(t):
                continue
            if COLOPHON.search(t):
                continue           # chapter heads (below) are more reliable than colophons
            if CHAPTER_HEAD.match(t):
                n = ordinal(t)
                if n:
                    chap, lines_since_head = n, 0
                continue
            title = _opening_title(t)
            if title:
                if chap is None:
                    chap = 1
                if title and (chap not in titles or lines_since_head <= 3):
                    titles[chap] = title
                continue
            lines_since_head += 1
            # no opening formula: the book's first heading under the chapter head names the topic
            if chap is not None and chap not in titles and lines_since_head <= 2 and len(t.split()) <= 5 \
                    and not END_NUMBER.search(t):
                titles[chap] = catalogue.clean_label(t)
            if chap is None:
                continue
            lines.append(Line(raw, pdf, half, None, (chap,)))
    marks: list[YogaMark] = []
    verses, warnings = segment_verses(lines, translation=None, yoga_marks=marks, marker=END_NUMBER)
    passages, links = [], []
    disease_of = {c: match_disease(t, {**catalogue.DISEASES, **catalogue.EXTRA_DISEASES}) for c, t in titles.items()}
    for v in verses:
        c = v.ctx[0]
        title = titles.get(c, "")
        pid = f"bhela.ci.{c}.{v.start}" + (f"-{v.end}" if v.end != v.start else "")
        passages.append({
            "id": pid, "text_id": "bhela", "sthana": "Chikitsa Sthana", "sthana_sa": "चिकित्सास्थानम्", "adhyaya": c,
            "pada": None, "adhyaya_title": title or None, "shloka_start": v.start, "shloka_end": v.end,
            "sanskrit": v.sanskrit, "hindi": None, "english": None, "interpretation": None,
            "page": v.pdf_page, "book_page": None, "extraction_method": "ocr",
            "verification_status": "unverified", "notes": None,
        })
        if disease_of.get(c):
            links.append((disease_of[c], pid, "chikitsa"))
    yogas = []
    for mk in marks:
        c = mk.ctx[0]
        v = next((x for x in verses if x.ctx == mk.ctx and mk.verse_start and x.start <= mk.verse_start <= x.end), None)
        if v is None or not disease_of.get(c):
            continue
        yogas.append({"name_sa": mk.name, "disease_id": disease_of[c], "book_page": None,
                      "passage_id": f"bhela.ci.{c}.{v.start}" + (f"-{v.end}" if v.end != v.start else "")})
    return {"text": dict(TEXT, source_file=pdf_name), "passages": passages, "disease_links": links, "yogas": yogas,
            "warnings": warnings, "chapters": titles}
