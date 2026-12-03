"""Shared tools for turning OCR'd book pages into verse records.

Every parser in this package reads only the OCR text of the uploaded book
(produced by ingest/ocr_books.py) and the book's own structure: running heads,
contents pages, chapter openings and colophons. Nothing is added from outside
the book; translations are the book's own Hindi or English.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from app.translit import devanagari_ratio, phonetic_key, words

DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
DANDA = r"[|।॥#]"
# Verse-end marker as OCR renders it: ॥ १२॥  ।। १२॥  || 12 ||  | १२॥  ॥१२-१३॥ …
OCR_MARKER = re.compile(
    rf"{DANDA}{{1,3}}\s*([०-९0-9]{{1,3}})(?:\s*[-–]\s*([०-९0-9]{{1,3}}))?\s*(?:{DANDA}{{1,3}}|(?=\s*$))", re.M)
# English translation paragraphs end with "(14)" or "(14-15)"
EN_MARKER = re.compile(r"\(\s*([0-9]{1,3})(?:\s*[-–]\s*([0-9]{1,3}))?\s*\)\s*$")

HINDI_CUES = {
    "है", "हैं", "था", "थे", "थी", "का", "की", "के", "में", "से", "को", "और", "लिए", "चाहिए", "करना", "करें", "करे",
    "होता", "होती", "होते", "जाता", "जाती", "जाते", "यह", "वह", "इसका", "इसकी", "उसका", "उसकी", "भी", "जो", "कि",
    "तक", "बाद", "साथ", "द्वारा", "वाले", "वाली", "वाला", "किया", "दिया", "सभी", "लेने", "लेना", "लें", "देना", "देने",
    "करके", "होने", "चाहिये", "नहीं", "इसे", "इससे", "उसे", "हुए", "हुआ", "गया", "गई", "रहा", "रही", "सकता", "सकते",
    "बताया", "कहा", "हो", "कर", "ने", "पर", "एक", "दो", "तीन", "प्रकार", "बढ़ाने", "करने", "नाश", "गुण", "लक्षण",
}


def to_int(s: str) -> int:
    return int(s.translate(DEV_DIGITS))


def clean(line: str) -> str:
    line = unicodedata.normalize("NFC", line).replace("‌", "").replace("‍", "")
    line = re.sub(r"(?<=[ऀ-ॿ]):", "ः", line)          # ASCII colon → visarga
    line = re.sub(r"[॒॑]", "", line)                 # stray accent marks
    line = re.sub(r"(?<=[ऀ-ॿ])5(?=[ऀ-ॿ])", "ऽ", line)  # OCR '5' for avagraha
    return re.sub(r"\s+", " ", line).strip()


def is_hindi(line: str) -> bool:
    toks = re.findall(r"[ऀ-ॣ०-ॿ]+", line)
    if not toks:
        return False
    hits = sum(1 for t in toks if t in HINDI_CUES)
    return hits >= 2 or (hits >= 1 and len(toks) <= 8)


def is_english(line: str) -> bool:
    letters = [c for c in line if c.isalpha()]
    return len(letters) >= 8 and sum(c.isascii() for c in letters) / len(letters) > 0.85


def is_devanagari(line: str, min_ratio: float = 0.75) -> bool:
    return len(line) >= 3 and devanagari_ratio(line) >= min_ratio


def similar(a: str, b: str) -> float:
    """Phonetic similarity of two Devanagari/roman strings (0–1), robust to OCR slips."""
    ka, kb = "".join(phonetic_key(w) for w in words(a)), "".join(phonetic_key(w) for w in words(b))
    if not ka or not kb:
        return 0.0
    ga = {ka[i:i + 3] for i in range(len(ka) - 2)} or {ka}
    gb = {kb[i:i + 3] for i in range(len(kb) - 2)} or {kb}
    return len(ga & gb) / len(ga | gb)


ITI_LINE = re.compile(r"^\W*इति\s+(?!ह\s)(.{2,45}?)\s*[।|॥]*\s*$")
ITI_EXCLUDE = re.compile(r"स्माह|भगवा|अध्याय|ध्याय|अग्निवेश|सिद्धि|स्थान|पाद|आत्रेय|तत्र")


@dataclass
class Line:
    text: str
    pdf_page: int
    half: str            # 'L' | 'R' | 'S'
    book_page: int | None
    ctx: tuple           # chapter context key assigned by the book parser


@dataclass
class Verse:
    ctx: tuple
    start: int
    end: int
    sanskrit: str
    pdf_page: int
    book_page: int | None
    translation: str = ""
    notes: list[str] = field(default_factory=list)


def read_pages(ocr_dir: Path) -> list[tuple[int, str, str]]:
    """[(pdf_page, half, text)] in reading order."""
    out = []
    for f in sorted(ocr_dir.glob("p*[LRS].txt")):
        m = re.match(r"p(\d+)([LRS])\.txt", f.name)
        out.append((int(m.group(1)), m.group(2), f.read_text(encoding="utf-8")))
    order = {"L": 0, "S": 0, "R": 1}
    out.sort(key=lambda t: (t[0], order[t[1]]))
    return out


@dataclass
class YogaMark:
    """'इति <name>' line: the book labels the preceding verse(s) as formulation <name>."""
    ctx: tuple
    name: str
    verse_start: int | None     # last closed verse before the label
    pdf_page: int
    book_page: int | None


def segment_verses(lines: list[Line], translation: str | None = "hindi", max_verse: int = 300,
                   yoga_marks: list[YogaMark] | None = None, marker: re.Pattern = OCR_MARKER
                   ) -> tuple[list[Verse], list[str]]:
    """Group a chapter-labelled line stream into verses with their translations.

    * Sanskrit lines accumulate until a verse-end marker closes a verse (or range).
    * Translation lines (Hindi, or English for translation='english') accumulate until
      their own closing number, and are attached to the verse with that number.
    """
    verses: list[Verse] = []
    warnings: list[str] = []
    by_key: dict[tuple, Verse] = {}
    skt: list[str] = []
    skt_page: tuple[int, int | None] | None = None
    tr: list[str] = []
    ctx = None
    last_num = 0

    merges: list[tuple[tuple, int, int]] = []
    claimed: set[tuple] = set()
    in_tr = False

    def attach(n: int | None, n2: int | None = None):
        """Attach the pending translation to the verse it numbers. If the printed range overlaps
        several verses, prefer the first overlapping verse that has no translation yet."""
        nonlocal tr
        if not tr:
            return
        text = " ".join(tr).strip()
        tr = []
        target = None
        if n is not None:
            hi = n2 if n2 is not None else n
            recent = [v for v in verses[-20:] if v.ctx == ctx]
            cands = [v for v in recent if v.start <= hi and v.end >= n]
            free = [v for v in cands if not v.translation and (ctx, v.start) not in claimed]
            target = free[0] if free else (cands[-1] if cands else None)
            for k in range(n, hi + 1):
                if target is not None and k >= target.start:
                    claimed.add((ctx, k))
            if target is not None and n2 is not None and n < n2 <= n + 12:
                merges.append((ctx, max(n, target.start), n2))
        if target is None:
            target = verses[-1] if verses and verses[-1].ctx == ctx else None
        if target is not None:
            target.translation = (target.translation + "\n" + text).strip()

    for ln in lines:
        if ln.ctx != ctx:  # new chapter: flush
            attach(None)
            if skt:
                warnings.append(f"{ctx}: unfinished verse text dropped at chapter end ({len(skt)} lines)")
            ctx, skt, skt_page, tr, last_num = ln.ctx, [], None, [], 0
        text = clean(ln.text)
        text = re.sub(r"^(?:[|।]\s*|ह\s+)+", "", text)       # OCR specks at line start
        text = re.sub(r"\s+(?:ह|[|])$", "", text)
        if not text or re.match(r"^\S{0,3}\s*[च]०", text):     # page signature marks (e.g. 'च० द्वि०')
            continue
        if len(text) < 12 and not OCR_MARKER.search(text):
            continue
        m_iti = ITI_LINE.match(text)
        if m_iti and not ITI_EXCLUDE.search(text) and yoga_marks is not None:
            last = verses[-1] if verses and verses[-1].ctx == ctx else None
            yoga_marks.append(YogaMark(ctx, m_iti.group(1).strip(" -—:"), last.start if last else None,
                                       ln.pdf_page, ln.book_page))
            continue
        if translation is None:
            tr_line = False
        elif translation == "english":
            tr_line = is_english(text)
        else:
            dev = is_devanagari(text)
            has_danda = bool(re.search(r"[।॥|]", text))
            tr_line = dev and (is_hindi(text) or "," in text or "?" in text
                               or (in_tr and not has_danda and not OCR_MARKER.search(text)))
        in_tr = tr_line
        if tr_line:
            body = text
            m = (EN_MARKER if translation == "english" else OCR_MARKER).search(body)
            if m:
                body = body[:m.start()].strip()
            if body:
                tr.append(body)
            if m:
                attach(to_int(m.group(1)), to_int(m.group(2)) if m.group(2) else None)
            continue
        if not is_devanagari(text):
            continue  # page furniture, OCR noise, English when translation is Hindi
        # Sanskrit line: a pending translation without its own number belongs to the previous verse
        if tr:
            attach(None)
        pos = 0
        for m in marker.finditer(text):
            chunk = text[pos:m.start()].strip(" -—।|")
            pos = m.end()
            if chunk:
                skt.append(chunk)
                skt_page = skt_page or (ln.pdf_page, ln.book_page)
            if not skt:
                continue
            a = to_int(m.group(1))
            b = to_int(m.group(2)) if m.group(2) else a
            if a == 0 or a > max_verse or b < a or b - a > 12:
                warnings.append(f"{ctx}: implausible verse number {m.group(0).strip()} on PDF page {ln.pdf_page}")
                skt, skt_page = [], None
                continue
            body = "\n".join(skt)
            if devanagari_ratio(body) < 0.8 or len(re.sub(r"\s", "", body)) < 8:
                skt, skt_page = [], None
                continue
            if (ctx, a) in by_key:
                warnings.append(f"{ctx}: verse {a} appears again on PDF page {ln.pdf_page}; kept the first")
            else:
                if last_num and a > last_num + 1:
                    warnings.append(f"{ctx}: verses {last_num + 1}–{a - 1} not found (before PDF page {ln.pdf_page})")
                pg = skt_page or (ln.pdf_page, ln.book_page)
                v = Verse(ctx, a, b, body + f" ॥{_dev(a)}{'-' + _dev(b) if b != a else ''}॥", pg[0], pg[1])
                verses.append(v)
                for n in range(a, b + 1):
                    by_key[(ctx, n)] = v
                last_num = max(last_num, b)
            skt, skt_page = [], None
        rest = text[pos:].strip(" -—")
        if rest:
            skt.append(rest)
            skt_page = skt_page or (ln.pdf_page, ln.book_page)
    attach(None)
    return _merge(verses, merges), warnings


def _dev(n: int) -> str:
    return str(n).translate(str.maketrans("0123456789", "०१२३४५६७८९"))


def _merge(verses: list[Verse], merges: list[tuple[tuple, int, int]]) -> list[Verse]:
    """When the book translates verses a–b together, keep them as one passage."""
    for ctx, a, b in merges:
        group = [v for v in verses if v.ctx == ctx and a <= v.start and v.end <= b]
        if len(group) < 2:
            continue
        first = group[0]
        merged = Verse(ctx, min(v.start for v in group), max(v.end for v in group),
                       "\n".join(v.sanskrit for v in group), first.pdf_page, first.book_page,
                       "\n".join(v.translation for v in group if v.translation).strip())
        idx = verses.index(first)
        ids = {id(v) for v in group}
        verses = [v for v in verses if id(v) not in ids]
        verses.insert(idx, merged)
    return verses


def page_numbers(pages: list[tuple[int, str, str]], header_lines: int = 2) -> dict[tuple[int, str], int]:
    """Infer printed page numbers from running heads, then fill gaps by linear fit.

    For spreads, book_page(pdf, L) = 2*pdf + c and R = L + 1; c is the most common
    value among pages whose head yields a number."""
    from collections import Counter

    votes: Counter = Counter()
    halves = {h for _, h, _ in pages}
    for pdf, half, text in pages:
        head = " ".join([l for l in text.splitlines() if l.strip()][:header_lines])
        nums = re.findall(r"(?<![०-९0-9])([०-९0-9]{1,3})(?![०-९0-9])", head)
        for n in nums:
            v = to_int(n)
            if half == "S":
                votes[v - pdf] += 1
            else:
                votes[v - (2 * pdf + (1 if half == "R" else 0))] += 1
    if not votes:
        return {}
    c = votes.most_common(1)[0][0]
    out = {}
    for pdf, half, _ in pages:
        bp = pdf + c if half == "S" else 2 * pdf + (1 if half == "R" else 0) + c
        out[(pdf, half)] = bp if bp > 0 else None
    return out
