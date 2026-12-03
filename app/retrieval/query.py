"""Step 02 of the workflow: query understanding.

Finds the disease / formulation the user means (in any script or spelling)
and the search intent (chikitsa, formulation, nidana …).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ..translit import phonetic_key, words

INTENT_PATTERNS: dict[str, list[str]] = {
    "compare": [r"\bcompar", r"\bdifferen", r"\bvs\.?\b", r"\bversus\b", r"acharya-?wise", r"तुलना", r"अन्तर|अंतर"],
    "preparation": [r"\bprepar", r"\bhow (is|to) (it )?(made|make)", r"\bmethod\b", r"\bkalpana\b", r"निर्माण", r"विधि", r"बनाने"],
    "dose": [r"\bdos(e|age)\b", r"\bmatra\b", r"\bhow much\b", r"\banupana\b", r"मात्रा", r"खुराक", r"अनुपान"],
    "ingredients": [r"\bingredient", r"\bdravya", r"\bcomposition\b", r"\bcontents?\b", r"\bconstituent", r"घटक", r"द्रव्य"],
    "formulation": [r"\byoga\b", r"\bformulation", r"\bchurn", r"\bmandur", r"\bghrit", r"\bvati\b", r"\bkashay", r"\barisht",
                    r"\basav", r"\bavaleh", r"\bmedicine", r"\bremed", r"योग", r"चूर्ण", r"मण्डूर", r"औषध"],
    "nidana": [r"\bnidan", r"\bcause", r"\betiolog", r"निदान", r"कारण"],
    "samprapti": [r"\bsamprapti\b", r"\bpathogenesis\b", r"सम्प्राप्ति"],
    "lakshana": [r"\bsymptom", r"\blakshan", r"\brupa\b", r"\bsigns?\b", r"लक्षण"],
    "chikitsa": [r"\btreat", r"\bchikits", r"\bmanag", r"\btherap", r"\bcure\b", r"\bsiddhant", r"\bsutra\b", r"\bshodhan",
                 r"\bvirechan", r"\bsnehan", r"चिकित्सा", r"उपचार", r"इलाज"],
}

# Which disease_passages.section a given intent should favour
INTENT_SECTIONS = {
    "chikitsa": {"chikitsa_sutra", "chikitsa"}, "formulation": {"yoga"}, "ingredients": {"yoga"}, "preparation": {"yoga"},
    "dose": {"yoga"}, "nidana": {"nidana"}, "samprapti": {"samprapti", "nidana"}, "lakshana": {"rupa", "purvarupa", "nidana"},
}


@dataclass
class EntityMatch:
    kind: str
    id: str
    name: str
    surface: str


@dataclass
class QueryAnalysis:
    query: str
    intents: list[str] = field(default_factory=list)
    entities: list[EntityMatch] = field(default_factory=list)

    @property
    def primary_intent(self) -> str:
        return self.intents[0] if self.intents else "general"

    def as_dict(self) -> dict[str, Any]:
        return {"intents": self.intents or ["general"],
                "entities": [e.__dict__ for e in self.entities]}


def _strip_case(key: str) -> str:
    """Drop Sanskrit nominative endings so 'cūrṇam' / 'cūrṇa' / 'rasaḥ' / 'rasa' meet."""
    return re.sub(r"(?:an|ah|a|n|h)$", "", key) if len(key) >= 6 else key


def _form_key(form: str) -> str:
    return _strip_case("".join(phonetic_key(w) for w in words(form)))


def detect_intents(q: str) -> list[str]:
    ql = q.lower()
    found = [name for name, pats in INTENT_PATTERNS.items() if any(re.search(p, ql) for p in pats)]
    # Ingredients / preparation / dose imply 'formulation'
    if any(i in found for i in ("ingredients", "preparation", "dose")) and "formulation" not in found:
        found.append("formulation")
    return found


def _skeleton(key: str) -> str:
    """Key without short/long 'a', so Hindi-style spellings meet Sanskrit ones:
    Āmavāta / Aamvata / Amvata → 'mvt', Raktapitta / Raktpitt → 'rktpit', Prameha / Prameh → 'prmeh'."""
    key = key.replace("n", "m").rstrip("h")      # the phonetic key writes final/pre-consonant m as n
    return key[:1] + re.sub("a", "", key[1:]) if key[:1] == "a" else re.sub("a", "", key)


def _skel_match(gram_key: str, form_key: str) -> bool:
    if not gram_key or not form_key or gram_key[0] != form_key[0]:
        return False          # first letter must agree ('rasa' never matches 'arsha')
    gs, fs = _skeleton(gram_key), _skeleton(form_key)
    if gs != fs and _skeleton(gram_key + "a") != fs:
        return False
    return len(fs) >= 3 or abs(len(gram_key) - len(form_key)) <= 1


def detect_entities(q: str, dictionary: list[dict[str, Any]]) -> list[EntityMatch]:
    qwords = words(q)
    qkeys = [phonetic_key(w) for w in qwords]
    grams: list[tuple[str, str, int]] = []  # (joined key, surface, n)
    for n in range(1, 5):
        for i in range(len(qkeys) - n + 1):
            grams.append((_strip_case("".join(qkeys[i:i + n])), " ".join(qwords[i:i + n]), n))
    matches: dict[tuple[str, str], EntityMatch] = {}
    best_len: dict[tuple[str, str], int] = {}
    for ent in dictionary:
        for form in ent["forms"]:
            fk = _form_key(form)
            if len(fk) < 3:
                continue
            for gk, surface, n in grams:
                hit = gk == fk or (n == 1 and len(fk) >= 5 and gk.startswith(fk) and len(gk) - len(fk) <= 5) \
                    or (n >= 2 and len(gk) >= 8 and fk.startswith(gk) and len(fk) - len(gk) <= 3) \
                    or _skel_match(gk, fk) \
                    or (n == 1 and len(fk) >= 5 and _skel_match(gk[:len(fk) + 1], fk) and len(gk) - len(fk) <= 4)
                if hit:
                    key = (ent["kind"], ent["id"])
                    if len(fk) > best_len.get(key, 0):
                        matches[key] = EntityMatch(ent["kind"], ent["id"], ent["name"], surface)
                        best_len[key] = len(fk)
    # If a yoga matched, drop a disease whose surface is contained in the yoga surface
    # (e.g. 'Punarnava' should not also trigger an ingredient-like disease name).
    return sorted(matches.values(), key=lambda m: (m.kind != "yoga", m.name))


def analyse(q: str, dictionary: list[dict[str, Any]]) -> QueryAnalysis:
    return QueryAnalysis(query=q, intents=detect_intents(q), entities=detect_entities(q, dictionary))
