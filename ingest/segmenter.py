"""Split extracted Samhita text into numbered shlokas.

Typical printed editions look like:

    पुनर्नवा त्रिवृद्व्योषविडङ्गं दारु चित्रकम्॥९३॥
    कुष्ठं हरिद्रे त्रिफला दन्ती चव्यं कलिङ्गकाः।
    पिप्पली पिप्पलीमूलं मुस्तं चेति पलोन्मितम्॥९४॥
    पुनर्नवा, निशोथ, … (Hindi translation)
    इति … पाण्डुरोगचिकित्सितं नाम षोडशोऽध्यायः॥१६॥

The segmenter:
* closes a verse at every ``॥ number ॥`` marker (Devanagari or Arabic digits, ranges allowed);
* separates Sanskrit from Hindi lines using Hindi function-word cues, and attaches
  the Hindi that follows a verse to it as the translation;
* detects chapter ends (colophons beginning with इति … अध्यायः) and chapter openings
  (अथातो … व्याख्यास्यामः) to advance the Adhyaya counter and capture its title.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from app.translit import devanagari_ratio

DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
# ॥९३॥  ॥ 93 ॥  ।।९३।।  ||93||  ॥९३-९४॥
MARKER_RE = re.compile(r"(?:॥|।।|\|\|)\s*([०-९0-9]{1,3})(?:\s*[-–]\s*([०-९0-9]{1,3}))?\s*(?:॥|।।|\|\|)")
COLOPHON_RE = re.compile(r"(?:^|\s)(?:इति|इत्य)\S*.{0,250}?(?:अध्यायः|ऽध्यायः|अध्याय:|ऽध्याय:)")
COLOPHON_TITLE_RE = re.compile(r"([ऀ-ॿ]+?)\s+नाम\s")
OPENING_RE = re.compile(r"अथा?त(?:ः|ो)?\s*([ऀ-ॿ]+?)\s*व्याख्यास्यामः")

# Hindi words that essentially never occur in classical Sanskrit verse
# (deliberately excludes words shared with Sanskrit such as तथा, एवं, यदि, अथवा, पर)
HINDI_CUES = {
    "है", "हैं", "था", "थे", "थी", "का", "की", "के", "में", "से", "को", "और", "लिए", "चाहिए", "करना", "करें", "करे",
    "होता", "होती", "होते", "जाता", "जाती", "जाते", "यह", "वह", "इसका", "इसकी", "उसका", "उसकी", "इन", "उन", "भी",
    "अर्थात्", "जो", "कि", "तक", "बाद", "साथ", "द्वारा", "वाले", "वाली", "किया", "दिया",
    "सभी", "लेने", "लेना", "लें", "देना", "देने", "करके", "होने", "चाहिये", "नहीं", "इसे", "इससे", "उसे", "हुए", "हुआ",
    "गया", "गई", "रहा", "रही", "सकता", "सकते", "तो", "बताया", "कहा",
}
YOGA_SUFFIX_RE = re.compile(
    r"^[ऀ-ॿ]{3,}(?:चूर्णम्|चूर्ण|मण्डूरम्|मण्डूर|गुटिका|गुटिकाः|वटी|वटिका|अवलेहः|अवलेह|आसवः|अरिष्टः|घृतम्)$")


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = text.replace("‌", "").replace("‍", "")
    text = re.sub(r"(?<=\S)\s*\|\s*\|", "॥", text)   # OCR: '| |' → ॥
    text = re.sub(r"(?<=[ऀ-ॿ])\s*\|(?!\|)", "।", text)  # OCR: '|' after Devanagari → ।
    text = text.replace("।।", "॥")
    text = re.sub(r"(?<=[\u0900-\u097F]):", "ः", text)   # OCR: ASCII colon → visarga
    text = re.sub(r"[\u0951\u0952]", "", text)          # stray Vedic accent marks from OCR
    text = re.sub(r"(?<=[\u0900-\u097F])S(?=[\u0900-\u097F])", "ऽ", text)  # OCR: 'S' → avagraha
    return text


def to_int(s: str) -> int:
    return int(s.translate(DEV_DIGITS))


def is_hindi(line: str) -> bool:
    toks = re.findall(r"[ऀ-ॿ]+", line)
    if not toks:
        return False
    hits = sum(1 for t in toks if t in HINDI_CUES)
    return hits >= 2 or (hits >= 1 and len(toks) <= 10)


@dataclass
class Verse:
    adhyaya: int
    adhyaya_title: str | None
    start: int
    end: int
    sanskrit: str
    page: int
    hindi: str = ""
    notes: list[str] = field(default_factory=list)


@dataclass
class SegmentResult:
    verses: list[Verse]
    adhyaya_titles: dict[int, str]
    warnings: list[str]


def segment(pages: list[tuple[int, str]], start_adhyaya: int = 1, auto_adhyaya: bool = True,
            page_to_adhyaya: dict[int, int] | None = None, titles: dict[int, str] | None = None,
            max_verse: int = 400, min_devanagari: float = 0.8) -> SegmentResult:
    """`pages` is a list of (page_number, text). Returns verses in reading order."""
    verses: list[Verse] = []
    warnings: list[str] = []
    titles = dict(titles or {})
    adhyaya = start_adhyaya
    buf: list[str] = []
    buf_page: int | None = None
    last_num = 0
    seen: set[tuple[int, int]] = set()

    def flush_hindi_into_last(line: str) -> None:
        if verses and verses[-1].adhyaya == adhyaya:
            verses[-1].hindi = (verses[-1].hindi + "\n" + line).strip()

    for page_no, raw in pages:
        if page_to_adhyaya and page_no in page_to_adhyaya and page_to_adhyaya[page_no] != adhyaya:
            adhyaya, last_num, buf = page_to_adhyaya[page_no], 0, []
        for line in normalise(raw).splitlines():
            line = line.strip()
            if not line:
                continue
            m_open = OPENING_RE.search(line)
            if m_open and adhyaya not in titles:
                titles[adhyaya] = m_open.group(1)
            if COLOPHON_RE.search(line):
                m_t = COLOPHON_TITLE_RE.search(line)
                if m_t:
                    titles.setdefault(adhyaya, m_t.group(1))
                if auto_adhyaya and not page_to_adhyaya:
                    adhyaya += 1
                    last_num = 0
                buf, buf_page = [], None
                continue
            if is_hindi(line):
                # Hindi translation. Some editions repeat the verse number after it.
                m_num = MARKER_RE.search(line)
                clean = MARKER_RE.sub("", line).strip()
                target = None
                if m_num:
                    n = to_int(m_num.group(1))
                    target = next((v for v in reversed(verses) if v.adhyaya == adhyaya and v.start <= n <= v.end), None)
                if target is not None:
                    target.hindi = (target.hindi + "\n" + clean).strip()
                else:
                    flush_hindi_into_last(clean)
                continue
            # Sanskrit (or mixed) line: split on verse markers inside it
            pos = 0
            for m in MARKER_RE.finditer(line):
                chunk = line[pos:m.start()].strip()
                if chunk:
                    buf.append(chunk)
                    buf_page = buf_page or page_no
                start = to_int(m.group(1))
                end = to_int(m.group(2)) if m.group(2) else start
                pos = m.end()
                if not buf:
                    continue
                if start > max_verse or end < start or end - start > 10:
                    warnings.append(f"Adhyaya {adhyaya}: implausible verse number {m.group(0)} on page {page_no} ignored")
                    buf, buf_page = [], None
                    continue
                if devanagari_ratio("".join(buf)) < min_devanagari:
                    warnings.append(f"Adhyaya {adhyaya}: verse {start} on page {page_no} skipped (mostly non-Devanagari, likely OCR noise)")
                    buf, buf_page = [], None
                    continue
                text = "\n".join(buf).strip() + f"॥{m.group(1)}{'-' + m.group(2) if m.group(2) else ''}॥"
                # A marker that closes a half-verse continuation (e.g. ॥९३॥ in the middle of a line)
                v = Verse(adhyaya, titles.get(adhyaya), start, end, text, buf_page or page_no)
                if (adhyaya, start) in seen:
                    v.notes.append("duplicate verse number in source; kept first occurrence")
                    warnings.append(f"Adhyaya {adhyaya}: duplicate verse {start} on page {page_no}")
                else:
                    if last_num and start > last_num + 1:
                        warnings.append(f"Adhyaya {adhyaya}: verses {last_num + 1}–{start - 1} missing before page {page_no}")
                    if last_num and start < last_num:
                        warnings.append(f"Adhyaya {adhyaya}: numbering goes back from {last_num} to {start} on page {page_no}")
                    seen.add((adhyaya, start))
                    verses.append(v)
                    last_num = max(last_num, end)
                buf, buf_page = [], None
            rest = line[pos:].strip()
            if rest:
                buf.append(rest)
                buf_page = buf_page or page_no
    if buf:
        warnings.append(f"Adhyaya {adhyaya}: trailing text without a verse number was not saved ({len(buf)} lines)")
    for v in verses:
        v.adhyaya_title = v.adhyaya_title or titles.get(v.adhyaya)
    return SegmentResult(verses, titles, warnings)


def yoga_candidates(sanskrit: str) -> list[str]:
    """Words that look like formulation names (…चूर्ण, …मण्डूर, …घृतम्, …गुटिका, …)."""
    out = []
    for w in re.findall(r"[ऀ-ॣ०-ॿ]+", sanskrit):
        w = w.strip("॥।")
        if YOGA_SUFFIX_RE.match(w) and w not in out:
            out.append(w)
    return out
