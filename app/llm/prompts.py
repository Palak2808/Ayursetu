"""Step 05: context assembly — turn retrieved passages into a compact, numbered context."""
from __future__ import annotations

from typing import Any

from ..config import settings

ABSTAIN_TOKEN = "INSUFFICIENT_EVIDENCE"

RULES = (
    "You are a reference assistant for classical Ayurveda texts. Rules: "
    "1) Use ONLY the numbered sources below. "
    "2) After every sentence, cite the source it comes from as [S1], [S2] … "
    "3) Never mention a text, chapter or verse number that is not in the sources. "
    "4) Do not add ingredients, doses or procedures that are not in the sources. "
    "5) Do not give personal diagnosis or dosage advice. "
    f"6) If the sources do not answer the question, reply only: {ABSTAIN_TOKEN}"
)


def source_block(label: str, p: dict[str, Any], include_sanskrit: bool) -> str:
    lines = [f"[{label}] {p['citation']}"]
    if include_sanskrit:
        lines.append("Shloka: " + p["sanskrit"].replace("\n", " "))
    if p.get("english"):
        lines.append("Translation: " + p["english"])
    if p.get("interpretation"):
        lines.append("Meaning: " + p["interpretation"])
    if p.get("yoga_summary"):
        lines.append(p["yoga_summary"])
    return "\n".join(lines)


def build_prompt(question: str, sources: list[tuple[str, dict[str, Any]]]) -> tuple[str, list[str]]:
    """Return the AyurParam prompt and the labels that fitted inside the context budget."""
    budget = settings.max_context_chars
    blocks, used = [], []
    for label, p in sources:
        block = source_block(label, p, include_sanskrit=True)
        if sum(len(b) for b in blocks) + len(block) > budget:
            block = source_block(label, p, include_sanskrit=False)  # drop the shloka text first
        if sum(len(b) for b in blocks) + len(block) > budget:
            break
        blocks.append(block)
        used.append(label)
    context = RULES + "\n\nSOURCES:\n" + "\n\n".join(blocks)
    user = f"{question}\nAnswer in English in 3 to 6 sentences and cite each sentence with [S#]."
    return f"<context> {context} <user> {user} <assistant>", used
