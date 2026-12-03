"""Formulation names that the books mention inside verses and translations.

Only some formulations close with a label ("इति पिप्पल्यादिघृतम्"); those come from the book parsers.
Many more are named in running text, by the book or its translator:

    Devanagari  "…पिप्पल्यादिघृतम्", "दार्व्यादि घृत", "वासादिघृत"  (X + आदि/आद्य + dosage form)
                "कल्याणक घृत", "तिक्तक घृत", "अजित अगद"              (a named preparation + dosage form)
    English     "Tilvaka ghrta", "Bala taila", "Talisadi curna"     (Ashtanga Sangraha's translation)

This module picks such names out of one passage. It adds nothing that is not printed in the book: the
name is the book's own spelling (OCR-corrected only for frequent misreadings), and the passage it occurs
in is kept as the reference.
"""
from __future__ import annotations

import re

from app.translit import strip_diacritics, to_iast

from . import catalogue

DEVA = "ऀ-ॿ"
# dosage forms (Devanagari) → label
FORMS_SA = [
    ("घृत", "Ghrita (घृत)"), ("सर्पि", "Ghrita (सर्पि)"), ("तैल", "Taila (तैल)"), ("चूर्ण", "Churna (चूर्ण)"),
    ("गुटिका", "Gutika (गुटिका)"), ("गुलिका", "Gutika (गुलिका)"), ("वटिका", "Vati (वटिका)"), ("वटक", "Vataka (वटक)"),
    ("अवलेह", "Avaleha (अवलेह)"), ("लेह", "Leha (लेह)"), ("प्राश", "Prasha (प्राश)"), ("क्वाथ", "Kvatha (क्वाथ)"),
    ("काथ", "Kvatha (क्वाथ)"), ("कषाय", "Kashaya (कषाय)"), ("आसव", "Asava (आसव)"), ("अरिष्ट", "Arishta (अरिष्ट)"),
    ("मोदक", "Modaka (मोदक)"), ("गुग्गुलु", "Guggulu (गुग्गुलु)"), ("अगद", "Agada (अगद)"), ("अञ्जन", "Anjana (अञ्जन)"),
]
_F = "|".join(f for f, _ in FORMS_SA)

# "पिप्पल्यादिघृतम्", "दार्व्यादि घृत", "अमृताद्यं तैलम्"
ADI = re.compile(rf"(?<![{DEVA}])([{DEVA}]{{2,16}}?(?:ादि|ाद्य|आदि|आद्य)(?:क)?[ंमः]?)\s?({_F})(?:म्|ं|ः|मु|म)?(?![{DEVA}]{{2}})")
# "कल्याणक घृत", "षट्पलकं सर्पिः", "अजित अगद", "महातिक्तक सर्पि"
NAMED = re.compile(rf"(?<![{DEVA}])((?:महा)?[{DEVA}]{{3,14}}?क)[ंम]?\s({_F})(?:म्|ं|ः)?(?![{DEVA}]{{2}})")
# "च्यवनप्राशः", "अमृतप्राश" — प्राश is itself the dosage form
PRASHA = re.compile(rf"(?<![{DEVA}])([{DEVA}]{{3,12}}?)(प्राश)(?:ः|म्|े)?(?![{DEVA}]{{2}})")
AGADA = re.compile(rf"(?<![{DEVA}])((?:महा)?[{DEVA}]{{3,14}})\s(अगद)(?:ः|म्)?(?![{DEVA}]{{2}})")

# words that are not names: sentence words before "आदि" ("केचिद् … आदि"), quantities, plain adjectives
STOP_PREFIX = re.compile(r"^(?:इति|इत्य|केचि|पूरये|तस्मि|एवम|तथा|यथा|अथ|एव|तत|अन्य|सर्व|उक्त|पूर्व|उपर्यु|उपरो|इन|उन|इस|उस|"
                         r"एक|द्वि|त्रि[^फवकल]|चतु[^र]|अधिक|केवल|सम्यक|पृथक|प्रत्येक|मात्र|शेष|पक्व|सिद्ध|शीत|उष्ण|अल्प|बहु|"
                         r"जल|दुग्ध|मधु$|कटु$|तिक्त$|लवण$|मधुर$|अम्ल$|कषाय$)")
NAMED_BAD_END = ("पूर्वक", "पूवक", "पू्वंक", "पृर्वक", "पूदेक", "नाशक", "कारक", "नामक", "वर्धक", "शामक", "ढक", "साधक",
                 "हारक", "जनक", "दायक", "कार्षिक", "ढ़क", "लोक", "धिक", "पाचक", "ल््क", "ल्क", "क्क", "रीक", "पक")
STOP_NAMED = {"बारीक", "कल्क", "लावणिक", "साक्षिक", "चिकित्सक", "वातक", "पित्तक", "कफक", "सूक्ष्मक", "मोटक", "ठीक",
              "अनेक", "प्रत्येक", "थोडक", "तक", "धिक", "अधिक", "केवल", "उक्त", "एक", "प्रत्येक", "सम्यक", "पृथक", "मात्रक", "अनेक", "कुछ", "थोडक", "शोधक",
              "नाशक", "वर्धक", "दीपक", "पाचक", "रोचक", "उत्तेजक", "प्रयोजक", "बालक", "कारक", "वाचक", "सूचक",
              "लेखक", "टीकाकारक", "पाठक", "स्नेहक", "मारक", "हारक"}
STOP_AGADA = {"में", "यह", "वह", "यही", "इस", "उस", "तथा", "और", "एक", "उक्त", "महा", "सर्व", "श्रेष्ठ", "उत्तम",
              "दिव्य", "परम", "दूसरा", "अन्य", "विष", "विषघ्न", "प्रभावशाली", "उत्तमोत्तम"}

# Ashtanga Sangraha's English translation transliterates names: "Tilvaka ghrta", "Talisadi curna"
FORMS_EN = {"ghrta": "Ghrita (घृत)", "ghṛta": "Ghrita (घृत)", "ghrita": "Ghrita (घृत)", "taila": "Taila (तैल)",
            "tailam": "Taila (तैल)", "curna": "Churna (चूर्ण)", "cūrṇa": "Churna (चूर्ण)", "churna": "Churna (चूर्ण)",
            "kasaya": "Kashaya (कषाय)", "kaṣāya": "Kashaya (कषाय)", "avaleha": "Avaleha (अवलेह)",
            "leha": "Leha (लेह)", "gutika": "Gutika (गुटिका)", "guṭikā": "Gutika (गुटिका)", "vati": "Vati (वटी)",
            "vataka": "Vataka (वटक)", "vaṭaka": "Vataka (वटक)", "modaka": "Modaka (मोदक)", "asava": "Asava (आसव)",
            "āsava": "Asava (आसव)", "arista": "Arishta (अरिष्ट)", "ariṣṭa": "Arishta (अरिष्ट)",
            "agada": "Agada (अगद)", "anjana": "Anjana (अञ्जन)", "añjana": "Anjana (अञ्जन)",
            "guggulu": "Guggulu (गुग्गुलु)", "prasa": "Prasha (प्राश)", "prāśa": "Prasha (प्राश)"}
EN = re.compile(r"\b((?:[Mm]ah[aā][ -]?)?[A-Za-zāīūṛṣṇśṭḍñṅṃḥ]{4,22}?)[ -](" + "|".join(FORMS_EN) + r")\b")
EN_STOP = {"with", "this", "that", "these", "drink", "from", "judiciously", "purified", "maha", "mahā", "medicated",
           "fermented", "added", "mixed", "prepared", "should", "taken", "other", "same", "such", "their", "into",
           "good", "best", "also", "then", "make", "made", "cooked", "boiled", "drinking", "use", "using", "each",
           "along", "after", "before", "katu", "tikta", "madhura", "amla", "lavana", "kasaya", "both", "only", "like",
           "which", "where", "when", "given", "apply", "applied", "anoint", "licked", "lick", "known", "called",
           "pancavidha", "five", "kinds", "many", "different", "various", "suitable", "proper", "hot", "warm", "cold"}


def _merge_key(name: str) -> str:
    """One key for one formulation however it is written: 'pippalyadighrta'."""
    if re.search(f"[{DEVA}]", name or ""):
        name = to_iast(name).replace("ṃ", "").replace("ḥ", "")
    key = re.sub(r"[^a-z]", "", strip_diacritics(name or "").lower())
    for a, b in (("ghrita", "ghrta"), ("churna", "curna"), ("chh", "ch"), ("ch", "c"), ("adya", "adi"), ("sh", "s"),
                 ("aa", "a"), ("ii", "i"), ("uu", "u"), ("oo", "u"), ("ee", "i"), ("w", "v"), ("kwath", "kvath"), ("kvatha", "kvath")):
        key = key.replace(a, b)
    return re.sub(r"(?:am|a|m|h)$", "", key)


def _fix_en(word: str) -> str:
    # OCR of the English pages reads ñ as "fi" ("paficagavya", "dhanvafitara")
    return re.sub(r"(?<=[a-z])fi(?=[a-z])", "n", word)


def mentions(passage: dict) -> list[dict]:
    """Formulation names in one passage: [{'key','name','name_sa','kalpana'}]."""
    out: dict[str, dict] = {}
    deva = " ".join(filter(None, [passage.get("sanskrit"), passage.get("hindi")]))
    for rx, stop in ((ADI, None), (NAMED, STOP_NAMED), (AGADA, STOP_AGADA), (PRASHA, None)):
        for m in rx.finditer(deva):
            pre, form = m.group(1), m.group(2)
            pre = re.sub(r"[ंमः]$", "", pre)
            if STOP_PREFIX.match(pre) or (stop and pre in stop) or len(re.sub(r"[ा-्ंः]", "", pre)) < 2:
                continue
            if rx is PRASHA:
                if len(pre) < 3 or pre.endswith(("भोजन", "मुख")):
                    continue
            elif rx is not ADI and (pre.endswith(NAMED_BAD_END) or len(pre) < 4 or re.search(r"नामक|पूर्वक|विधि|विभि|विधिं", pre)):
                continue
            if rx is AGADA and re.search(r"(?:ा|ाया|ें|ों|थ|ी|े|ये|ाली|शक|र|स|द्द)$", pre):
                continue        # Hindi words before "अगद" ("बनाया अगद", "साथ अगद", "फिर अगद")
            name_sa = catalogue.clean_label(pre + form)
            if len(name_sa) < 5:
                continue
            kal = dict(FORMS_SA)[form]
            out.setdefault(_merge_key(name_sa), {"name": catalogue.roman_name(name_sa), "name_sa": name_sa,
                                                 "kalpana": kal})
    for m in EN.finditer(passage.get("english") or ""):
        words = _fix_en(m.group(1).lower()).replace("-", " ").split()
        if not words or words[-1] in EN_STOP or words[0] in EN_STOP:
            continue
        pre = " ".join(words)
        form = m.group(2).lower()
        name = (pre + " " + form).strip()
        name = name[:1].upper() + name[1:]
        out.setdefault(_merge_key(pre + form), {"name": name, "name_sa": None, "kalpana": FORMS_EN[form]})
    return [dict(v, key=k) for k, v in out.items()]


def cluster(counts: dict[str, int]) -> dict[str, str]:
    """Map OCR spelling variants of one name onto its most frequent spelling.

    'pippalyadighrta' (4×), 'pispasyadighrta', 'pippavyadighrta' → 'pippalyadighrta'. Only keys of the same
    dosage form and nearly the same letters are merged."""
    import difflib
    rep: dict[str, str] = {}
    heads: list[str] = []
    for k in sorted(counts, key=lambda k: (-counts[k], k)):
        best = None
        for h in heads:
            if len(k) >= 9 and h[-4:] == k[-4:] and h[:1] == k[:1] \
                    and difflib.SequenceMatcher(None, h, k).ratio() >= (0.86 if len(k) >= 14 else 0.92):
                best = h
                break
        if best is None:
            heads.append(k)
            best = k
        rep[k] = best
    return rep
