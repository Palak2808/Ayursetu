"""Deterministic answer composer.

Builds the answer only from database fields (citations, curated interpretations,
ingredient tables). It is the default when no model is configured and the
fallback whenever a model's answer fails verification, so the user always gets
something traceable.
"""
from __future__ import annotations

from typing import Any

from .. import db
from ..retrieval.query import QueryAnalysis

SECTION_TITLES = {
    "chikitsa": "Chikitsa (treatment chapters)",
    "chikitsa_sutra": "Chikitsa Siddhanta (treatment principles)",
    "yoga": "Classical formulations (Yoga)",
    "nidana": "Nidana (diagnosis chapters)", "samprapti": "Samprapti (pathogenesis)", "rupa": "Rupa (symptoms)",
    "purvarupa": "Purvarupa (prodromal signs)", "pathya": "Pathya (diet and regimen)", "other": "Other passages that mention it",
}
NOT_DOCUMENTED = "not documented in the indexed sources"


def _excerpt(text: str, limit: int = 300) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " …"


def _point(p: dict[str, Any], label: str) -> str:
    if p.get("english"):
        return f"- **{p['citation']}** [{label}]: {_excerpt(p['english'])}"
    if p.get("hindi"):
        return f"- **{p['citation']}** [{label}]: {_excerpt(p['hindi'])}"
    if p.get("interpretation"):
        return f"- **{p['citation']}** [{label}]: {_excerpt(p['interpretation'])}"
    return f"- **{p['citation']}** [{label}]: the book gives no translation for this verse; see the original shloka."


def _yoga_section(yoga: dict[str, Any], label_of: dict[str, str], intents: list[str]) -> list[str]:
    src = yoga.get("primary_passage_id")
    lab = f" [{label_of[src]}]" if src in label_of else ""
    out = [f"**{yoga['name']}**" + (f" · Kalpana: {yoga['kalpana']}" if yoga.get("kalpana") else "")]
    if yoga.get("primary_passage"):
        out.append(f"Source: {yoga['primary_passage']['citation']}{lab}")
    if yoga["ingredients"]:
        quantities = {i.get("quantity_as_stated") for i in yoga["ingredients"]}
        names = ", ".join(i["dravya"] for i in yoga["ingredients"])
        if len(quantities) == 1 and None not in quantities:
            out.append(f"Ingredients as stated{lab}: {names}; each {quantities.pop()}.")
        else:
            out.append(f"Ingredients as stated{lab}: " + "; ".join(
                f"{i['dravya']} ({i['quantity_as_stated']})" if i.get("quantity_as_stated") else i["dravya"]
                for i in yoga["ingredients"]) + ".")
    structured = yoga["ingredients"] or yoga.get("preparation") or yoga.get("matra") or yoga.get("anupana")
    if structured:
        out.append(f"Preparation (Kalpana): {yoga['preparation'] + lab if yoga.get('preparation') else NOT_DOCUMENTED}.")
        out.append(f"Matra (dose): {yoga['matra'] + lab if yoga.get('matra') else NOT_DOCUMENTED}.")
        out.append(f"Anupana (vehicle): {yoga['anupana'] + lab if yoga.get('anupana') else NOT_DOCUMENTED}.")
    else:
        for p in yoga["passages"]:
            if p["id"] not in label_of:
                continue
            tr = p.get("english") or p.get("hindi")
            what = "the book's English translation" if p.get("english") else "the book's Hindi translation"
            if tr:
                out.append(f"- **{p['citation']}** [{label_of[p['id']]}], {what}: {_excerpt(tr, 600)}")
            else:
                out.append(f"- **{p['citation']}** [{label_of[p['id']]}]: the book gives no translation; see the original verses.")
    if "dose" in intents:
        out.append("_Doses are shown only as written in the text; this tool does not give personal dosage._")
    return out


def compose(qa: QueryAnalysis, sources: list[tuple[str, dict[str, Any]]]) -> str:
    label_of = {p["id"]: label for label, p in sources}
    lines: list[str] = []
    intents = qa.intents
    yogas = [e for e in qa.entities if e.kind == "yoga"]
    diseases = [e for e in qa.entities if e.kind == "disease"]

    for e in yogas:
        y = db.get_yoga(e.id)
        if y:
            lines += _yoga_section(y, label_of, intents) + [""]

    formulation_question = any(i in intents for i in ("formulation", "ingredients", "preparation", "dose"))
    if yogas and formulation_question and "compare" not in intents:
        diseases = []  # the formulation itself is the answer; avoid repeating the disease's yoga list

    for e in diseases:
        d = db.get_disease(e.id)
        if not d:
            continue
        if "compare" in intents:
            lines.append(f"**{d['name']}: references by Acharya**")
            for text_name, plist in d["by_text"].items():
                in_ctx = [p for p in plist if p["id"] in label_of]
                if in_ctx:
                    lines.append(f"*{text_name}*")
                    lines += [_point(p, label_of[p["id"]]) for p in in_ctx]
            lines.append("")
            continue
        lines.append(f"**{d['name']}: indexed classical references**")
        wanted = None
        if intents and intents[0] in ("chikitsa",):
            wanted = {"chikitsa_sutra", "chikitsa"}
        elif intents and intents[0] in ("nidana", "lakshana", "samprapti"):
            wanted = {"nidana", "rupa", "samprapti", "purvarupa"}
        elif any(i in intents for i in ("formulation", "ingredients", "preparation", "dose")):
            wanted = {"yoga"}
        if wanted and not any(p["id"] in label_of for sec, pl in d["sections"].items() if sec in wanted for p in pl):
            wanted = None   # the books only mention this disease elsewhere: show those passages
        order = sorted(d["sections"].items(), key=lambda kv: kv[0] == "other")
        for sec, plist in order:
            if wanted and sec not in wanted:
                continue
            in_ctx = [p for p in plist if p["id"] in label_of]
            if not in_ctx:
                continue
            lines.append(f"*{SECTION_TITLES.get(sec, sec)}* ({len(plist)} indexed passages; most relevant shown)")
            for p in in_ctx:
                pt = _point(p, label_of[p["id"]])
                if sec == "yoga" and p.get("link_note"):
                    pt = pt.replace(f"**{p['citation']}**", f"**{p['link_note']}**, {p['citation']}", 1)
                lines.append(pt)
        lines.append("")

    if not lines:  # no entity: list the best passages
        lines.append("**Most relevant indexed passages**")
        lines += [_point(p, label) for label, p in sources]

    lines.append("Open each source card to read the original shloka and its exact reference.")
    return "\n".join(lines).strip()
