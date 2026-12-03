"""Devanagari → IAST transliteration and a loose phonetic key.

Why: users search with "pandu", "pāṇḍu", "पाण्डु" or "Panduroga". All of these must
reach the same passages. We index a *phonetic key* of every word, so roman,
IAST and Devanagari queries meet in one space. No external dependency.
"""
from __future__ import annotations

import re
import unicodedata

_VOWELS = {
    "अ": "a", "आ": "ā", "इ": "i", "ई": "ī", "उ": "u", "ऊ": "ū", "ऋ": "ṛ", "ॠ": "ṝ",
    "ऌ": "ḷ", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऍ": "e", "ऑ": "o",
}
_MATRAS = {
    "ा": "ā", "ि": "i", "ी": "ī", "ु": "u", "ू": "ū", "ृ": "ṛ", "ॄ": "ṝ", "ॢ": "ḷ",
    "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॅ": "e", "ॉ": "o",
}
_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ṅ",
    "च": "c", "छ": "ch", "ज": "j", "झ": "jh", "ञ": "ñ",
    "ट": "ṭ", "ठ": "ṭh", "ड": "ḍ", "ढ": "ḍh", "ण": "ṇ",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "ळ": "ḷ",
    "श": "ś", "ष": "ṣ", "स": "s", "ह": "h",
    "क़": "q", "ख़": "kh", "ग़": "g", "ज़": "z", "ड़": "ṛ", "ढ़": "ṛh", "फ़": "f",
}
_OTHER = {"ं": "ṃ", "ः": "ḥ", "ँ": "m̐", "ऽ": "'", "।": "|", "॥": "||", "ॐ": "oṃ"}
_DIGITS = {chr(0x0966 + i): str(i) for i in range(10)}
_VIRAMA = "्"
_NUKTA = "़"

DEVANAGARI_RE = re.compile(r"[ऀ-ॿ]")


def has_devanagari(s: str) -> bool:
    return bool(DEVANAGARI_RE.search(s or ""))


_DEV_LETTER_RE = re.compile(r"[ऀ-ॣ॰-ॿ]")  # Devanagari letters and signs, not digits/dandas


def devanagari_ratio(s: str) -> float:
    """Share of Devanagari letters among all letters and Latin digits.

    Devanagari digits and dandas are ignored, so OCR noise such as '/6॥06 [9#9' scores low
    while a clean shloka with verse numbers scores ~1.0."""
    dev = other = 0
    for c in s or "":
        if _DEV_LETTER_RE.match(c):
            dev += 1
        elif c.isascii() and c.isalnum() or (c.isalpha() and not DEVANAGARI_RE.match(c)):
            other += 1
    total = dev + other
    return dev / total if total else 0.0


def to_iast(text: str) -> str:
    """Transliterate Devanagari to IAST. Non-Devanagari characters pass through."""
    if not text:
        return ""
    text = unicodedata.normalize("NFC", text)
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        # consonant (possibly with nukta)
        cons = None
        if i + 1 < n and text[i + 1] == _NUKTA and (ch + _NUKTA) in _CONSONANTS:
            cons, i = _CONSONANTS[ch + _NUKTA], i + 2
        elif ch in _CONSONANTS:
            cons, i = _CONSONANTS[ch], i + 1
        if cons is not None:
            out.append(cons)
            nxt = text[i] if i < n else ""
            if nxt == _VIRAMA:
                i += 1
            elif nxt in _MATRAS:
                out.append(_MATRAS[nxt])
                i += 1
            else:
                out.append("a")
            continue
        if ch in _VOWELS:
            out.append(_VOWELS[ch])
        elif ch in _OTHER:
            out.append(_OTHER[ch])
        elif ch in _DIGITS:
            out.append(_DIGITS[ch])
        elif ch in (_VIRAMA, _NUKTA):
            pass
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def strip_diacritics(s: str) -> str:
    s = unicodedata.normalize("NFD", s)
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


# Common ways people romanise Sanskrit casually, mapped to one key.
_PHONETIC_RULES = [
    (r"chh", "c"), (r"ch", "c"), (r"sh", "s"), (r"ri", "r"), (r"ru", "r"),
    (r"aa", "a"), (r"ee", "i"), (r"ii", "i"), (r"oo", "u"), (r"uu", "u"),
    (r"w", "v"), (r"([kgcjtdpb])h", r"\1"), (r"ph", "p"), (r"ksh", "ks"),
    (r"x", "ks"), (r"(.)\1", r"\1"), (r"m(?=[^aeiou]|$)", "n"),
]


def phonetic_key(word: str) -> str:
    """Loose key: 'Pāṇḍvāmayī' / 'pandvamayi' / 'पाण्ड्वामयी' → same key."""
    if has_devanagari(word):
        word = to_iast(word)
    w = strip_diacritics(word).lower()
    w = re.sub(r"[^a-z]", "", w)
    for pat, rep in _PHONETIC_RULES:
        w = re.sub(pat, rep, w)
    return w


# Devanagari block minus the danda (।) and double danda (॥) punctuation.
_WORD_RE = re.compile(r"[\wऀ-ॣ०-ॿ']+", re.UNICODE)


def words(text: str) -> list[str]:
    return _WORD_RE.findall(text or "")
