"""Charaka Samhita, Part 2 (Chikitsa, Kalpa, Siddhi Sthana) with the Vaidyamanorama Hindi commentary.

Structure comes from the book itself:
* chapter list: the book's contents pages (विषयानुक्रमणिका), transcribed below with OCR slips corrected;
* chapter of each page: right-hand running heads ("ज्वरचिकित्साध्यायः ३ ] चिकित्सास्थानम् ६९");
* chapter starts: openings "अथातो … व्याख्यास्यामः"; padas of chapters 1–2 from the pada openings;
* colophons ("इत्यग्निवेशकृते तन्त्रे …") are excluded from verse text.
"""
from __future__ import annotations

import re
from pathlib import Path

from .common import Line, YogaMark, page_numbers, read_pages, segment_verses, similar

TEXT = {
    "id": "charaka", "name": "Charaka Samhita", "name_sa": "चरकसंहिता", "acharya": "Charaka (Agnivesha Tantra)",
    "abbreviation": "Ch.",
    "edition": "Vaidyamanorama Hindi commentary by Vidyadhar Shukla and Ravidatt Tripathi, Part 2 "
               "(the uploaded PDF covers Chikitsa Sthana, chapters 1–30)",
    "publisher": "Chaukhamba Sanskrit Pratishthan, Delhi", "year": "2006 (reprint)", "translator": "Vidyadhar Shukla, Ravidatt Tripathi",
    "license_note": "Edition and commentary © publisher (सर्वाधिकार प्रकाशकाधीन). Text extracted by OCR for reference use.",
    "citation_style": "sthana", "translation_lang": "hindi",
}

# (sthana_code, sthana, sthana_sa, number, title as in the book's contents, roman title, disease_id or None)
CHAPTERS = [
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 1, "रसायनाध्यायः", "Rasayana Adhyaya", None),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 2, "वाजीकरणाध्यायः", "Vajikarana Adhyaya", None),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 3, "ज्वरचिकित्साध्यायः", "Jvara Chikitsa", "jvara"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 4, "रक्तपित्तचिकित्साध्यायः", "Raktapitta Chikitsa", "raktapitta"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 5, "गुल्मचिकित्साध्यायः", "Gulma Chikitsa", "gulma"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 6, "प्रमेहचिकित्साध्यायः", "Prameha Chikitsa", "prameha"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 7, "कुष्ठचिकित्साध्यायः", "Kushtha Chikitsa", "kushtha"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 8, "राजयक्ष्मचिकित्साध्यायः", "Rajayakshma Chikitsa", "rajayakshma"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 9, "उन्मादचिकित्साध्यायः", "Unmada Chikitsa", "unmada"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 10, "अपस्मारचिकित्साध्यायः", "Apasmara Chikitsa", "apasmara"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 11, "क्षतक्षीणचिकित्साध्यायः", "Kshatakshina Chikitsa", "kshatakshina"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 12, "श्वयथुचिकित्साध्यायः", "Shvayathu Chikitsa", "shvayathu"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 13, "उदरचिकित्साध्यायः", "Udara Chikitsa", "udara"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 14, "अर्शश्चिकित्साध्यायः", "Arsha Chikitsa", "arsha"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 15, "ग्रहणीदोषचिकित्साध्यायः", "Grahanidosha Chikitsa", "grahani"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 16, "पाण्डुरोगचिकित्साध्यायः", "Panduroga Chikitsa", "pandu"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 17, "हिक्काश्वासचिकित्साध्यायः", "Hikka-Shvasa Chikitsa", "hikka_shvasa"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 18, "कासचिकित्साध्यायः", "Kasa Chikitsa", "kasa"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 19, "अतिसारचिकित्साध्यायः", "Atisara Chikitsa", "atisara"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 20, "छर्दिचिकित्साध्यायः", "Chhardi Chikitsa", "chhardi"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 21, "विसर्पचिकित्साध्यायः", "Visarpa Chikitsa", "visarpa"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 22, "तृष्णारोगचिकित्साध्यायः", "Trishna Chikitsa", "trishna"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 23, "विषचिकित्साध्यायः", "Visha Chikitsa", "visha"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 24, "मदात्ययचिकित्साध्यायः", "Madatyaya Chikitsa", "madatyaya"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 25, "द्विव्रणीयचिकित्साध्यायः", "Dvivraniya Chikitsa", "vrana"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 26, "त्रिमर्मीयचिकित्साध्यायः", "Trimarmiya Chikitsa", None),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 27, "ऊरुस्तम्भचिकित्साध्यायः", "Urustambha Chikitsa", "urustambha"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 28, "वातव्याधिचिकित्साध्यायः", "Vatavyadhi Chikitsa", "vatavyadhi"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 29, "वातशोणितचिकित्साध्यायः", "Vatashonita Chikitsa", "vatarakta"),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 30, "योनिव्यापच्चिकित्साध्यायः", "Yonivyapat Chikitsa", "yonivyapat"),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 1, "मदनकल्पाध्यायः", "Madanakalpa", None),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 2, "जीमूतककल्पाध्यायः", "Jimutakakalpa", None),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 3, "इक्ष्वाकुकल्पाध्यायः", "Ikshvakukalpa", None),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 4, "धामार्गवकल्पाध्यायः", "Dhamargavakalpa", None),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 5, "वत्सककल्पाध्यायः", "Vatsakakalpa", None),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 6, "कृतवेधनकल्पाध्यायः", "Kritavedhanakalpa", None),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 7, "श्यामात्रिवृत्कल्पाध्यायः", "Shyamatrivritkalpa", None),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 8, "चतुरङ्गुलकल्पाध्यायः", "Chaturangulakalpa", None),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 9, "तिल्वककल्पाध्यायः", "Tilvakakalpa", None),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 10, "सुधाकल्पाध्यायः", "Sudhakalpa", None),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 11, "सप्तलाशङ्खिनीकल्पाध्यायः", "Saptalashankhinikalpa", None),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 12, "दन्तीद्रवन्तीकल्पाध्यायः", "Dantidravantikalpa", None),
    ("si", "Siddhi Sthana", "सिद्धिस्थानम्", 1, "कल्पनासिद्धिरध्यायः", "Kalpana Siddhi", None),
    ("si", "Siddhi Sthana", "सिद्धिस्थानम्", 2, "पञ्चकर्मीयसिद्धिरध्यायः", "Panchakarmiya Siddhi", None),
    ("si", "Siddhi Sthana", "सिद्धिस्थानम्", 3, "बस्तिसूत्रीयासिद्धिरध्यायः", "Bastisutriya Siddhi", None),
    ("si", "Siddhi Sthana", "सिद्धिस्थानम्", 4, "स्नेहव्यापत्सिद्धिरध्यायः", "Snehavyapat Siddhi", None),
    ("si", "Siddhi Sthana", "सिद्धिस्थानम्", 5, "नेत्रबस्तिव्यापत्सिद्धिरध्यायः", "Netrabastivyapat Siddhi", None),
    ("si", "Siddhi Sthana", "सिद्धिस्थानम्", 6, "वमनविरेचनव्यापत्सिद्धिरध्यायः", "Vamanavirechanavyapat Siddhi", None),
    ("si", "Siddhi Sthana", "सिद्धिस्थानम्", 7, "बस्तिव्यापत्सिद्धिरध्यायः", "Bastivyapat Siddhi", None),
    ("si", "Siddhi Sthana", "सिद्धिस्थानम्", 8, "प्रासृतयोगीयसिद्धिरध्यायः", "Prasritayogiya Siddhi", None),
    ("si", "Siddhi Sthana", "सिद्धिस्थानम्", 9, "त्रिमर्मीयसिद्धिरध्यायः", "Trimarmiya Siddhi", None),
    ("si", "Siddhi Sthana", "सिद्धिस्थानम्", 10, "बस्तिसिद्धिरध्यायः", "Basti Siddhi", None),
    ("si", "Siddhi Sthana", "सिद्धिस्थानम्", 11, "फलमात्रासिद्धिरध्यायः", "Phalamatra Siddhi", None),
    ("si", "Siddhi Sthana", "सिद्धिस्थानम्", 12, "उत्तरबस्तिसिद्धिरध्यायः", "Uttarabasti Siddhi", None),
]
PADA_CHAPTERS = {("ci", 1), ("ci", 2)}
STHANA_WORDS = {"ci": "चिकित्सास्थान", "ka": "कल्पस्थान", "si": "सिद्धिस्थान"}

OPENING = re.compile(r"अथा?त[ःो]?.{0,60}व्याख्या")
COLOPHON = re.compile(r"इत्यग्निवेश|अग्निवेशकृते|प्रतिसंस्कृते|दृढबल")
HINDI_END = re.compile(r"समाप्त हु")


def _header_label(text: str, current: int | None) -> tuple[int, int] | None:
    """(chapter index, pada) from a right-hand running head, e.g. 'रसायनाध्यायः १|२ ] चिकित्सास्थानम् १९'."""
    head = " ".join([l for l in text.splitlines() if l.strip()][:2])
    if not re.search(r"स्थान", head):
        return None
    m = re.search(r"([\u0900-\u097F]{3,}(?:ध्याय|ध्याये|ध्यायः|ध्याय:|ध्यायं))", head)
    num = re.search(r"([०-९0-9])\s*[|।॥l/]?\s*([०-९0-9])?\s*\|?\s*\]", head)
    best, bi = 0.0, None
    if m:
        for i, ch in enumerate(CHAPTERS):
            if ch[0] != "ci":
                continue
            sc = similar(m.group(1), ch[4])
            if current is not None and 0 <= i - current <= 1:
                sc += 0.05
            if sc > best:
                best, bi = sc, i
    if bi is None or best < 0.45:
        return None
    pada = 0
    if (CHAPTERS[bi][0], CHAPTERS[bi][3]) in PADA_CHAPTERS:
        pada = 1
        if num and num.group(2):
            d2 = int(num.group(2).translate(str.maketrans("०१२३४५६७८९", "0123456789")))
            if 1 <= d2 <= 4:
                pada = d2
    return bi, pada


def parse(ocr_dir: Path, pdf_name: str) -> dict:
    pages = read_pages(ocr_dir)
    bp = page_numbers(pages)
    # 1. label of every right-hand page from its running head, smoothed by a 5-page majority
    #    vote (one misread head cannot move the chapter) and never moving backwards
    from collections import Counter

    raw: dict[int, tuple[int, int] | None] = {}
    for pdf, half, text in pages:
        if half == "R":
            raw[pdf] = _header_label(text, None)
    rpdfs = sorted(raw)
    rlab: dict[int, tuple[int, int] | None] = {}
    cur = None
    for i, pdf in enumerate(rpdfs):
        h = raw[pdf]
        if h is not None:
            window = [raw[q] for q in rpdfs[max(0, i - 2): i + 3] if raw[q] is not None]
            top, n = Counter(window).most_common(1)[0]
            if n >= 2 and top != h:
                h = top
        if h is not None and cur is not None and (h < cur or h[0] - cur[0] > 2):
            h = None
        rlab[pdf] = h
        if h is not None:
            cur = h
    # fill gaps: a page without a readable head takes the next known label if that is the next
    # chapter/pada *and* the page has an opening; otherwise the previous label
    pdfs = sorted(rlab)
    last = None
    filled: dict[int, tuple[int, int] | None] = {}
    for i, pdf in enumerate(pdfs):
        if rlab[pdf] is not None:
            last = rlab[pdf]
        filled[pdf] = last
    # 2. walk all pages in reading order. Within a page, an opening line moves to the label
    #    that the running heads say comes next.
    lines: list[Line] = []
    in_colophon = False
    state = None
    page_text = {(pdf, half): text for pdf, half, text in pages}
    for pdf, half, text in pages:
        target = filled.get(pdf) if half == "R" else (filled.get(pdf) or filled.get(pdf - 1))
        # the next label the running heads announce within the next few pages
        nxt = next((rlab[q] for q in range(pdf, pdf + 4) if rlab.get(q) is not None and state is not None
                    and rlab[q] > state), None)
        if state is None:
            state = target
        body = [l for l in text.splitlines() if l.strip()]
        if body and (re.search(r"चरकसंहिता|स्थानम|ध्याय", body[0]) or len(body[0]) < 6):
            body = body[1:]  # running head
        has_opening = any(_is_opening(l) for l in body)
        # if no opening on this page, catch up with the head (opening was lost to OCR)
        if target is not None and state is not None and target > state and not has_opening:
            if half == "R" or not any(_is_opening(l) for l in page_text.get((pdf, "R"), "").splitlines()):
                state = target
        for raw in body:
            if COLOPHON.search(raw):
                in_colophon = True
            if in_colophon or HINDI_END.search(raw):
                if re.search(r"[|।॥]\s*[०-९0-9]{1,3}\s*[|।॥]", raw) or HINDI_END.search(raw):
                    in_colophon = False
                continue
            if _is_opening(raw) and state is not None:
                for cand in (target, nxt):
                    if cand is not None and cand > state:
                        state = cand
                        break
            if state is None:
                continue
            lines.append(Line(raw, pdf, half, bp.get((pdf, half)), state))
    marks: list[YogaMark] = []
    verses, warnings = segment_verses(lines, translation="hindi", yoga_marks=marks)
    return _to_records(verses, warnings, pdf_name, marks)


def _is_opening(line: str) -> bool:
    """'अथातो … व्याख्यास्यामः' in Sanskrit (not a Hindi line quoting it)."""
    from .common import clean, is_hindi

    t = clean(line)
    return bool(OPENING.search(t)) and not is_hindi(t) and "," not in t


def _has_verses(lines: list[Line], chap: int) -> bool:
    return sum(1 for l in lines if l.ctx[0] == chap) > 40


def _pid(ctx, start, end):
    idx, pada = ctx
    code, num = CHAPTERS[idx][0], CHAPTERS[idx][3]
    chap_id = f"{num}.{pada}" if pada else f"{num}"
    return f"charaka.{code}.{chap_id}.{start}" + (f"-{end}" if end != start else "")


def _to_records(verses, warnings, pdf_name, marks):
    passages, links = [], []
    for v in verses:
        idx, pada = v.ctx
        code, sthana, sthana_sa, num, title, roman, disease = CHAPTERS[idx]
        pid = _pid(v.ctx, v.start, v.end)
        passages.append({
            "id": pid, "text_id": "charaka", "sthana": sthana, "sthana_sa": sthana_sa, "adhyaya": num,
            "pada": pada or None, "adhyaya_title": f"{roman} ({title})" + (f", Pada {pada}" if pada else ""),
            "shloka_start": v.start, "shloka_end": v.end, "sanskrit": v.sanskrit,
            "hindi": v.translation or None, "english": None, "interpretation": None,
            "page": v.pdf_page, "book_page": v.book_page, "extraction_method": "ocr",
            "verification_status": "unverified", "notes": "; ".join(v.notes) or None,
        })
        if disease:
            links.append((disease, pid, "chikitsa"))
    # formulations labelled by the book ("इति … गुटिका / घृतम् / चूर्णम् …")
    yogas = []
    for mk in marks:
        if mk.verse_start is None:
            continue
        v = next((x for x in verses if x.ctx == mk.ctx and x.start <= mk.verse_start <= x.end), None)
        if v is None:
            continue
        disease = CHAPTERS[mk.ctx[0]][6]
        yogas.append({"name_sa": mk.name, "passage_id": _pid(v.ctx, v.start, v.end), "disease_id": disease,
                      "book_page": mk.book_page})
    return {"text": dict(TEXT, source_file=pdf_name), "passages": passages, "disease_links": links,
            "yogas": yogas, "warnings": warnings, "chapters": CHAPTERS}
