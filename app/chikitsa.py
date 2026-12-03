"""Chikitsa of one disease, Acharya-wise, built only from the books.

For every book that has a chapter or section on the disease, the report gathers:

* the chapters (Sthana, Adhyaya, title as printed),
* the treatment, sorted into the parts of Chikitsa (principles, purification, dosha-wise treatment,
  external treatment, diet and regimen, complications, prognosis). Each part quotes the book's own
  verses with the book's translation. A verse is placed by the heading the commentary gives it
  ("पाण्डुरोग चिकित्सासूत्र--", "कामला रोग में पथ्य--") or, failing that, by the words of the
  translation itself ("विरेचन", "purgation", "diet"),
* the formulations the book gives in those chapters (see db.formulations_by_acharya).

Nothing is written by the app: every line shown is a quotation with its citation. Verses are OCR'd and
unverified, so each one links to its full record for checking against the printed page.
"""
from __future__ import annotations

import re
from typing import Any

from . import db

# part key → (title, Devanagari cues, English cues). The order is the order shown, and a verse goes to the
# first part whose heading matches (or, without a matching heading, the part with the most cues).
PARTS: list[tuple[str, str, list[str], list[str]]] = [
    ("sutra", "Chikitsa Sutra: principles and line of treatment",
     ["चिकित्सासूत्र", "चिकित्सा सूत्र", "चिकित्सासुत्र", "चिकित्सा-सूत्र", "उपक्रम", "चिकित्सा का सिद्धान्त", "चिकित्सासिद्धान्त",
      "सामान्य चिकित्सा", "चिकित्साक्रम", "चिकित्सा-क्रम", "चिकित्सा विधि", "चिकित्साविधि"],
     ["line of treatment", "principle of treatment", "principles of treatment", "treatment in general", "general treatment",
      "should be treated", "mode of treatment", "plan of treatment"]),
    ("shodhana", "Shodhana: purification (Vamana, Virechana, Basti, Nasya, Raktamokshana)",
     ["वमन", "विरेचन", "विरिचन", "संशोधन", "शोधन", "बस्ति", "वस्ति", "निरूह", "अनुवासन", "नस्य", "रक्तमोक्षण", "सिरावेध",
      "सिराव्यध", "जलौका", "स्नेहन", "स्वेदन"],
     ["emesis", "emetic", "purgation", "purgative", "purificatory", "purification", "enema", "nasal medication",
      "nasya", "bloodletting", "blood-letting", "venesection", "leech", "oleation"]),
    ("doshaja", "Dosha-wise treatment (Vataja, Pittaja, Kaphaja, Sannipataja)",
     ["वातज", "पित्तज", "कफज", "श्लेष्मज", "सन्निपातज", "सान्निपातिक", "दोषानुसार", "वातिक", "पैत्तिक", "श्लैष्मिक"],
     ["vataja", "pittaja", "kaphaja", "sannipataja", "of vata origin", "of pitta origin", "of kapha origin",
      "caused by vata", "caused by pitta", "caused by kapha"]),
    ("bahya", "External treatment (Lepa, Abhyanga, Sveda, Parisheka)",
     ["लेप", "प्रलेप", "अभ्यङ्ग", "अभ्यंग", "मालिश", "परिषेक", "सेक", "अवगाह", "धूपन", "उद्वर्तन"],
     ["paste", "massage", "anointing", "fomentation", "sudation", "bath", "fumigation", "external application"]),
    ("pathya", "Pathya-Apathya: diet and regimen",
     ["पथ्य", "अपथ्य", "पथ्यापथ्य", "आहार", "भोजन", "यूष", "पेया", "यवागू", "मांसरस", "विलेपी", "सेव्य", "वर्ज्य", "त्याज्य"],
     ["diet", "food", "foods", "soup", "gruel", "meat juice", "meat soup", "should avoid", "should be avoided",
      "wholesome", "unwholesome", "regimen"]),
    ("upadrava", "Upadrava: complications and their treatment",
     ["उपद्रव"], ["complication", "complications"]),
    ("sadhya", "Sadhya-Asadhya: prognosis",
     ["असाध्य", "कष्टसाध्य", "याप्य", "साध्यासाध्य", "साध्य", "अरिष्ट लक्षण"],
     ["incurable", "curable", "prognosis", "difficult to cure", "fatal", "palliable"]),
]
TITLES = {k: t for k, t, _, _ in PARTS}

# commentary headings: "पाण्डुरोग चिकित्सासूत्र--", "कामला रोग में पथ्य—", "हलीमक रोग की चिकित्सा---"
HEADING = re.compile("([\u0900-\u0963\u0966-\u097F][\u0900-\u0963\u0966-\u097F ()]{2,60}?)\\s*(?:-{2,}|\u2014+|\u2013{2,})")
# headings about diagnosis rather than treatment: kept only for prognosis
DIAGNOSIS = re.compile(r"निदान|तिदान|लक्षण|सम्प्राप्ति|संप्राप्ति|पूर्वरूप|संख्या|भेद|परिभाषा|उत्पत्ति")
TREATMENT = re.compile(r"चिकित्सा|चिकित्सि|प्रतिषेध|उपचार|उपक्रम|शमन|प्रयोग|विधि|पथ्य|सेव्य|हितकर")
FORM_WORDS = re.compile(r"(?:घृत|तैल|चूर्ण|वटक|वटी|गुटिका|अवलेह|लेह|क्वाथ|काथ|कषाय|आसव|अरिष्ट|मोदक|मण्डूर|रस|योग|पाक|"
                        r"प्राश|गुग्गुलु|लौह|भस्म)(?:म्|ः)?\s*$")
PER_PART = 4


def _headings(text: str) -> list[str]:
    return [h.strip(" -()") for h in HEADING.findall(text or "")]


def _translation(p: dict[str, Any]) -> tuple[str, str]:
    if p.get("hindi"):
        return p["hindi"], "Hindi"
    if p.get("english"):
        return p["english"], "English"
    return "", ""


def _classify(p: dict[str, Any]) -> tuple[str | None, int, str | None]:
    """(part, score, heading) for one verse."""
    text, lang = _translation(p)
    if not text:
        return None, 0, None
    heads = _headings(text) if lang == "Hindi" else []
    # a heading naming a formulation belongs to the formulations table, not to the parts
    for h in heads:
        diagnostic = bool(DIAGNOSIS.search(h)) and not TREATMENT.search(h)
        for key, _, deva, _ in PARTS:
            if any(c in h for c in deva) and not FORM_WORDS.search(h):
                if diagnostic and key != "sadhya":
                    continue
                return key, 10 + sum(text.count(c) for c in deva), h
    if heads and any(DIAGNOSIS.search(h) for h in heads) and not any(TREATMENT.search(h) for h in heads):
        # a diagnosis verse: only its prognosis is relevant here
        n = sum(text.count(c) for c in PARTS[-1][2])
        return ("sadhya", n, heads[0]) if n >= 2 else (None, 0, None)
    low = text.lower()
    best, score = None, 0
    for key, _, deva, eng in PARTS:
        n = sum(text.count(c) for c in deva) + sum(low.count(c) for c in eng)
        if n > score:
            best, score = key, n
    if heads and all(FORM_WORDS.search(h) for h in heads):
        return None, 0, None                   # a formulation recipe
    return (best, score, heads[0] if heads else None) if score >= 2 else (None, 0, None)


def _excerpt(p: dict[str, Any], heading: str | None, part: str, limit: int = 420) -> str:
    text, lang = _translation(p)
    text = re.sub(r"\s+", " ", text).strip()
    if heading and heading in text:
        start = text.index(heading)
        body = text[start:]
    else:
        # start at the first sentence that carries a cue for this part
        _, _, deva, eng = next(x for x in PARTS if x[0] == part)
        cues = [c for c in deva] + eng
        sentences = re.split(r"(?<=[।.?!])\s+", text)
        hit = next((i for i, s in enumerate(sentences) if any(c in s or c in s.lower() for c in cues)), 0)
        body = " ".join(sentences[hit:])
    if len(body) > limit:
        cut = body[:limit]
        m = max(cut.rfind("।"), cut.rfind(". "))
        body = (cut[:m + 1] if m > limit * 0.5 else cut.rstrip()) + " …"
    return body


def chikitsa_report(did: str) -> dict[str, Any] | None:
    conn = db.get_conn()
    d = conn.execute("SELECT id, name, name_sa, aliases FROM diseases WHERE id = ?", (did,)).fetchone()
    if not d:
        return None
    rows = conn.execute("SELECT passage_id, section FROM disease_passages WHERE disease_id = ?", (did,)).fetchall()
    books: dict[str, dict[str, Any]] = {}
    for r in rows:
        p = db.get_passage(r["passage_id"], conn)
        if not p:
            continue
        b = books.setdefault(p["text_id"], {"text_id": p["text_id"], "text_name": p["text_name"], "acharya": p["acharya"],
                                            "edition": p.get("edition"), "chapters": {}, "own": [], "mentions": []})
        if r["section"] == "other":
            b["mentions"].append(p)
            continue
        b["own"].append((r["section"], p))
        ck = (p["sthana"], p["adhyaya"], p.get("pada") or 0)
        ch = b["chapters"].setdefault(ck, {"sthana": p["sthana"], "adhyaya": p["adhyaya"], "pada": p.get("pada"),
                                           "title": p.get("adhyaya_title"), "section": r["section"], "verses": 0,
                                           "first_passage": p["id"], "book_page": p.get("book_page")})
        ch["verses"] += 1
    formulations = {g["text_id"]: g for g in db.formulations_by_acharya(did, conn)}
    import json as _json
    forms = [f[:4] for f in [d["name_sa"] or "", *_json.loads(d["aliases"] or "[]")]
             if re.search("[\u0900-\u097F]", f) and len(f) >= 3]

    out = []
    for tid in sorted(books, key=db._text_rank):
        b = books[tid]
        buckets: dict[str, list[tuple[int, dict]]] = {k: [] for k in TITLES}
        pool = b["own"] or [("other", p) for p in b["mentions"]]
        for sec, p in pool:
            part, score, heading = _classify(p)
            if part is None:
                continue
            if sec == "nidana" and part not in ("sadhya", "upadrava"):
                continue                                   # Nidana chapters: only prognosis is treatment-relevant
            if sec == "other" and (score < 10 or not heading or not any(f in heading for f in forms)):
                continue                                   # other chapters: only verses headed as this disease's treatment
            order = (p["sthana"], p["adhyaya"], p.get("pada") or 0, p["shloka_start"])
            buckets[part].append((score, order, p, heading))
        parts = []
        for key, title, _, _ in PARTS:
            items = sorted(buckets[key], key=lambda t: -t[0])[:PER_PART]
            items.sort(key=lambda t: t[1])                 # book order
            if items:
                parts.append({"key": key, "title": title, "total": len(buckets[key]), "items": [
                    {"passage_id": p["id"], "citation": p["short_citation"], "full_citation": p["citation"],
                     "heading": h, "translation": _excerpt(p, h, key), "translation_lang": _translation(p)[1],
                     "sanskrit": (p.get("sanskrit") or "")[:260], "verification_status": p["verification_status"]}
                    for _, _, p, h in items]})
        chapters = sorted(b["chapters"].values(), key=lambda c: (c["section"] != "chikitsa", c["sthana"], c["adhyaya"],
                                                                 c.get("pada") or 0))
        f = formulations.get(tid)
        out.append({"text_id": tid, "text_name": b["text_name"], "acharya": b["acharya"], "edition": b["edition"],
                    "has_own_chapter": bool(b["own"]), "chapters": chapters, "parts": parts,
                    "formulations": f["formulations"] if f else [], "mention_count": len(b["mentions"])})
    # books with neither treatment verses nor formulations add nothing here
    out = [g for g in out if g["parts"] or g["formulations"]]
    return {"id": d["id"], "name": d["name"], "name_sa": d["name_sa"], "by_acharya": out,
            "note": "Every line is quoted from the uploaded books (verse and the book's own translation), sorted into "
                    "the parts of Chikitsa by the book's headings and wording. OCR text, not yet expert-verified: "
                    "open a reference to check it against the printed page. For study, not for self-treatment."}
