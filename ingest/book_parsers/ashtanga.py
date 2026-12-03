"""Astanga Samgraha, Volume 2 (Sanskrit text with English translation).

The uploaded PDF begins directly at Sharira Sthana, chapter 1, with no title page, so
edition details are recorded as not stated. Structure is taken from the book itself:
each chapter opens with 'Chapter N', its title and the book's own English gloss, and
each section closes with 'Thus ends … sthana'. Chapter start pages below were read
from the book's text layer (PDF page numbers).
"""
from __future__ import annotations

from pathlib import Path

from .common import Line, page_numbers, read_pages, segment_verses

TEXT = {
    "id": "ashtanga_sangraha", "name": "Ashtanga Sangraha", "name_sa": "अष्टाङ्गसंग्रहः", "acharya": "Vagbhata",
    "abbreviation": "A.S.",
    "edition": "Volume 2: Sharira, Nidana, Chikitsa and Kalpa Sthana, Sanskrit text with English translation "
               "(title page not included in the uploaded PDF)",
    "publisher": "Not stated in the uploaded PDF", "year": None, "translator": "Not stated in the uploaded PDF",
    "license_note": "Translation is likely copyrighted; extracted by OCR for reference use.",
    "citation_style": "sthana", "translation_lang": "english",
}

# (sthana_code, sthana, sthana_sa, number, title as printed, the book's English gloss, start PDF page, disease ids)
CHAPTERS = [
    ("sa", "Sharira Sthana", "शारीरस्थानम्", 1, "Putrakamiya", "Desire for begetting a son", 5, []),
    ("sa", "Sharira Sthana", "शारीरस्थानम्", 2, "Garbhavakranti Sharira", "Formation of the foetus", 20, []),
    ("sa", "Sharira Sthana", "शारीरस्थानम्", 3, "Garbhopacharaniya", "Care of the pregnant woman", 36, []),
    ("sa", "Sharira Sthana", "शारीरस्थानम्", 4, "Garbhavyapat", "Disorders of pregnancy", 47, []),
    ("sa", "Sharira Sthana", "शारीरस्थानम्", 5, "Angavibhaga Sharira", "Human body and its parts", 61, []),
    ("sa", "Sharira Sthana", "शारीरस्थानम्", 6, "Siravibhaga", "Classification of veins", 79, []),
    ("sa", "Sharira Sthana", "शारीरस्थानम्", 7, "Marmavibhaga", "Classification of vital spots", 93, []),
    ("sa", "Sharira Sthana", "शारीरस्थानम्", 8, "Prakritibhediya Sharira", "Kinds of human constitution", 101, []),
    ("sa", "Sharira Sthana", "शारीरस्थानम्", 9, "Vikriti Vijnaniya", "Knowledge of fatal signs", 114, []),
    ("sa", "Sharira Sthana", "शारीरस्थानम्", 10, "Vikritehavijnaniya", "Knowledge of fatal signs", 120, []),
    ("sa", "Sharira Sthana", "शारीरस्थानम्", 11, "Vikritavyadhi Vijnaniya", "Fatal signs in diseases", 124, []),
    ("sa", "Sharira Sthana", "शारीरस्थानम्", 12, "Dutadi Vijnaniya", "Knowledge of messenger etc", 132, []),
    ("ni", "Nidana Sthana", "निदानस्थानम्", 1, "Sarvaroga Nidanam", "Diagnosis of diseases in general", 142, []),
    ("ni", "Nidana Sthana", "निदानस्थानम्", 2, "Jvara Nidanam", "Diagnosis of Fevers", 151, ["jvara"]),
    ("ni", "Nidana Sthana", "निदानस्थानम्", 3, "Raktapitta-Kasa Nidanam", "Diagnosis of Bleeding disease and Cough", 165, ["raktapitta", "kasa"]),
    ("ni", "Nidana Sthana", "निदानस्थानम्", 4, "Shvasa-Hidhma Nidanam", "Diagnosis of Dyspnoea and Hiccup", 171, ["hikka_shvasa"]),
    ("ni", "Nidana Sthana", "निदानस्थानम्", 5, "Rajayakshmadi Nidanam", "Diagnosis of Pulmonary Tuberculosis", 176, ["rajayakshma"]),
    ("ni", "Nidana Sthana", "निदानस्थानम्", 6, "Madatyaya Nidanam", "Diagnosis of Alcoholism", 184, ["madatyaya"]),
    ("ni", "Nidana Sthana", "निदानस्थानम्", 7, "Arshas Nidanam", "", 190, ["arsha"]),
    ("ni", "Nidana Sthana", "निदानस्थानम्", 8, "Atisara-Grahanidosha Nidanam", "Diagnosis of Diarrhoea and disease of the duodenum", 197, ["atisara", "grahani"]),
    ("ni", "Nidana Sthana", "निदानस्थानम्", 9, "Mutraghata Nidanam", "Diagnosis of Obstruction to micturation", 201, ["mutraghata"]),
    ("ni", "Nidana Sthana", "निदानस्थानम्", 10, "Prameha Nidanam", "Diagnosis of Diabetes", 207, ["prameha"]),
    ("ni", "Nidana Sthana", "निदानस्थानम्", 11, "Vidradhi, Vriddhi and Gulma Nidanam", "Diagnosis of abscess, scrotal enlargement and abdominal tumour", 214, ["vidradhi", "vriddhi", "gulma"]),
    ("ni", "Nidana Sthana", "निदानस्थानम्", 12, "Udara Nidanam", "Diagnosis of enlargement of the abdomen", 223, ["udara"]),
    ("ni", "Nidana Sthana", "निदानस्थानम्", 13, "Pandu-Shopha-Visarpa Nidanam", "Diagnosis of anaemia, dropsy and herpes", 229, ["pandu", "shvayathu", "visarpa"]),
    ("ni", "Nidana Sthana", "निदानस्थानम्", 14, "Kushtha-Shvitra-Krimi Nidanam", "Diagnosis of Leprosy, Leucoderma and Worms", 238, ["kushtha", "shvitra", "krimi"]),
    ("ni", "Nidana Sthana", "निदानस्थानम्", 15, "Vatavyadhi Nidanam", "Diagnosis of Nervous disorders", 245, ["vatavyadhi"]),
    ("ni", "Nidana Sthana", "निदानस्थानम्", 16, "Vatashonita Nidanam", "Diagnosis of Gout", 252, ["vatarakta"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 1, "Jvara Chikitsitam", "Treatment of fevers", 261, ["jvara"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 2, "Jirnajvara Chikitsitam", "Treatment of Chronic fevers", 275, ["jvara"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 3, "Raktapitta Chikitsitam", "Treatment of Bleeding diseases", 293, ["raktapitta"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 4, "Kasa Chikitsitam", "Treatment of Cough", 303, ["kasa"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 5, "Kshata-Kshaya Kasa Chikitsitam", "Treatment of traumatic and tubercular coughs", 314, ["kasa", "kshatakshina"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 6, "Shvasa-Hidhma Chikitsitam", "", 329, ["hikka_shvasa"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 7, "Rajayakshma Chikitsitam", "Treatment of pulmonary tuberculosis", 338, ["rajayakshma"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 8, "Chhardi-Hridroga-Trishna Chikitsitam", "Treatment of Vomitting, Heart diseases and Thirst", 353, ["chhardi", "hridroga", "trishna"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 9, "Madatyaya Chikitsitam", "Treatment of Alcoholic intoxication", 365, ["madatyaya"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 10, "Arshas Chikitsitam", "", 381, ["arsha"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 11, "Atisara Chikitsitam", "Treatment of Diarrhoea", 401, ["atisara"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 12, "Grahanidosha Chikitsitam", "Treatment of Duodenal disorder", 412, ["grahani"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 13, "Mutraghata Chikitsitam", "Treatment of Retention of urine", 422, ["mutraghata"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 14, "Prameha Chikitsitam", "Treatment of Diabetes", 432, ["prameha"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 15, "Vidradhi-Vriddhi Chikitsitam", "Treatment of Abscess and Scrotal enlargement", 441, ["vidradhi", "vriddhi"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 16, "Gulma Chikitsitam", "Treatment of Tumors of the abdomen", 448, ["gulma"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 17, "Udara Chikitsitam", "Treatment of Enlargement of the abdomen", 462, ["udara"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 18, "Panduroga Chikitsitam", "Treatment of Anaemia", 475, ["pandu"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 19, "Shvayathu Chikitsitam", "Treatment of Dropsy", 484, ["shvayathu"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 20, "Visarpa Chikitsitam", "Treatment of Herpes", 490, ["visarpa"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 21, "Kushtha Chikitsitam", "Treatment of Leprosy", 494, ["kushtha"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 22, "Shvitra-Krimi Chikitsitam", "", 515, ["shvitra", "krimi"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 23, "Vatavyadhi Chikitsitam", "Treatment of Nervous diseases", 523, ["vatavyadhi"]),
    ("ci", "Chikitsa Sthana", "चिकित्सास्थानम्", 24, "Vatashonita Chikitsitam", "Treatment of Gout", 541, ["vatarakta"]),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 1, "Vamanakalpa", "Preparation of Emetic recipes", 551, []),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 2, "Virechana Kalpa", "Preparation of Purgative recipes", 559, []),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 3, "Vamana-Virechana Vyapatsiddhi", "Management of complications of emesis and purgative therapies", 571, []),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 4, "Bastikalpa", "Preparation of recipes for enema", 582, []),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 5, "Siddha Basti Kalpa", "Preparation of enemas of proven efficacy", 590, []),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 6, "Bastivyapat Siddhi", "Management of complications of enema therapy", 599, []),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 7, "Snehadi Vyapat Siddhi", "Management of complications of oil-enema therapy etc", 610, []),
    ("ka", "Kalpa Sthana", "कल्पस्थानम्", 8, "Bheshaja Kalpa", "Pharmaceutics", 618, []),
]
LAST_PAGE = 629


def chapter_of_page(pdf_page: int) -> int | None:
    idx = None
    for i, ch in enumerate(CHAPTERS):
        if pdf_page >= ch[6]:
            idx = i
    return idx


def parse(ocr_dir: Path, pdf_name: str) -> dict:
    pages = read_pages(ocr_dir)
    bp = page_numbers(pages, header_lines=1)
    lines: list[Line] = []
    for pdf, half, text in pages:
        idx = chapter_of_page(pdf)
        if idx is None:
            continue
        for raw in text.splitlines():
            if raw.strip():
                lines.append(Line(raw, pdf, half, bp.get((pdf, half)), (idx,)))
    verses, warnings = segment_verses(lines, translation="english")
    passages, links = [], []
    for v in verses:
        code, sthana, sthana_sa, num, title, gloss, _, diseases = CHAPTERS[v.ctx[0]]
        pid = f"ashtanga_sangraha.{code}.{num}.{v.start}" + (f"-{v.end}" if v.end != v.start else "")
        passages.append({
            "id": pid, "text_id": TEXT["id"], "sthana": sthana, "sthana_sa": sthana_sa, "adhyaya": num, "pada": None,
            "adhyaya_title": title + (f" ({gloss})" if gloss else ""), "shloka_start": v.start, "shloka_end": v.end,
            "sanskrit": v.sanskrit, "hindi": None, "english": v.translation or None, "interpretation": None,
            "page": v.pdf_page, "book_page": v.book_page, "extraction_method": "ocr",
            "verification_status": "unverified", "notes": None,
        })
        section = "nidana" if code == "ni" else "chikitsa"
        for d in diseases:
            links.append((d, pid, section))
    return {"text": dict(TEXT, source_file=pdf_name), "passages": passages, "disease_links": links, "yogas": [],
            "warnings": warnings, "chapters": CHAPTERS}
