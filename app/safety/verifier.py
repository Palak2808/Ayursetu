"""Post-generation verification (step 'VERIFY').

Checks a generated answer against the sources it was given:

1. Citation markers: every [S#] must refer to a supplied source.
2. Invented references: any 'adhyaya/shloka' style reference in the text must
   match a supplied source.
3. Unsupported quantities: numbers with units must appear in a source.
4. Sentence support: each content sentence must share enough topic words with
   the sources it cites (or with any source, if uncited).

If the answer fails, the pipeline discards it and falls back to the extractive answer.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from ..config import settings
from ..retrieval.text_utils import content_keys, coverage
from ..translit import to_iast

MARKER_RE = re.compile(r"\[S(\d+)\]")
# 'adhyaya/shloka', optionally with pada ('1.2/15') or a verse range ('16/93-94')
REF_RE = re.compile(r"(?<![\d.])(\d{1,3})(?:\.(\d))?\s*/\s*(\d{1,3})(?:\s*[-–]\s*(\d{1,3}))?(?![\d/])")
QTY_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(g|gm|gms|grams?|mg|ml|kg|tola|tolas|masha|ratti|pala|palas|karsha|tablets?|capsules?|"
    r"teaspoons?|tsp|tablespoons?|times|days|weeks)\b", re.I)
SENT_SPLIT = re.compile(r"(?<=[.!?।])\s+|\n+")


@dataclass
class SentenceCheck:
    sentence: str
    cited: list[str]
    support: float
    supported: bool


@dataclass
class VerificationReport:
    passed: bool
    status: str  # "passed" | "failed" | "skipped"
    reasons: list[str] = field(default_factory=list)
    unknown_markers: list[str] = field(default_factory=list)
    invented_references: list[str] = field(default_factory=list)
    unsupported_quantities: list[str] = field(default_factory=list)
    sentences: list[SentenceCheck] = field(default_factory=list)
    supported_ratio: float = 1.0
    cited_labels: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["sentences"] = [asdict(s) for s in self.sentences]
        return d


def source_text(p: dict[str, Any]) -> str:
    parts = [p.get("sanskrit", ""), p.get("translit") or to_iast(p.get("sanskrit", "")), p.get("english") or "",
             p.get("hindi") or "", p.get("interpretation") or "", p.get("citation", ""), p.get("adhyaya_title") or "",
             " ".join(p.get("linked_terms", [])), p.get("yoga_summary") or ""]
    return "\n".join(parts)


def verify(answer: str, sources: dict[str, dict[str, Any]]) -> VerificationReport:
    """`sources` maps labels ('S1') to passage dicts (with optional 'yoga_summary')."""
    rep = VerificationReport(passed=True, status="passed")
    texts = {lab: source_text(p) for lab, p in sources.items()}
    keysets = {lab: set(content_keys(t, min_len=2)) for lab, t in texts.items()}
    all_keys = set().union(*keysets.values()) if keysets else set()
    all_text = "\n".join(texts.values()).lower()

    # 1. markers
    cited = []
    for m in MARKER_RE.finditer(answer):
        lab = f"S{m.group(1)}"
        if lab not in sources:
            rep.unknown_markers.append(lab)
        else:
            cited.append(lab)
    rep.cited_labels = sorted(set(cited), key=lambda s: int(s[1:]))

    # 2. invented references (e.g. '16/40', '44.16', '16/93-94')
    for m in REF_RE.finditer(MARKER_RE.sub("", answer)):
        adh, s1, s2 = int(m.group(1)), int(m.group(3)), int(m.group(4) or m.group(3))
        ok = any(p.get("adhyaya") == adh and not (s2 < p.get("shloka_start", 0) or s1 > p.get("shloka_end", 0))
                 for p in sources.values())
        if not ok:
            rep.invented_references.append(m.group(0))

    # 3. quantities
    for m in QTY_RE.finditer(answer):
        if m.group(1) not in all_text:
            rep.unsupported_quantities.append(m.group(0))

    # 4. sentence support
    content_sentences = 0
    supported = 0
    for sent in SENT_SPLIT.split(answer):
        s = sent.strip()
        if not s:
            continue
        labs = [f"S{x}" for x in MARKER_RE.findall(s) if f"S{x}" in sources]
        keys = content_keys(MARKER_RE.sub("", s))
        if len(keys) < 3:
            continue  # headings, fragments
        content_sentences += 1
        pool = set().union(*(keysets[lab] for lab in labs)) if labs else all_keys
        sup = coverage(keys, pool)
        ok = sup >= settings.sentence_support_threshold and bool(labs)
        supported += ok
        rep.sentences.append(SentenceCheck(s, labs, round(sup, 2), ok))
    rep.supported_ratio = (supported / content_sentences) if content_sentences else 0.0

    if rep.unknown_markers:
        rep.reasons.append(f"cites sources that were not supplied: {', '.join(rep.unknown_markers)}")
    if rep.invented_references:
        rep.reasons.append(f"mentions references not in the sources: {', '.join(rep.invented_references)}")
    if rep.unsupported_quantities:
        rep.reasons.append(f"states quantities not found in the sources: {', '.join(rep.unsupported_quantities)}")
    if content_sentences == 0:
        rep.reasons.append("answer has no checkable content")
    elif rep.supported_ratio < settings.min_supported_ratio:
        rep.reasons.append(f"only {rep.supported_ratio:.0%} of sentences are supported by a cited source "
                           f"(minimum {settings.min_supported_ratio:.0%})")
    if rep.reasons:
        rep.passed, rep.status = False, "failed"
    return rep
