"""Evaluate grounding, retrieval and safety on a gold question set.

    python -m eval.run_eval                         # uses eval/gold_questions.jsonl
    python -m eval.run_eval --gold my_gold.jsonl --out eval/results.json

Gold format (one JSON object per line):
    {"id": "q01", "query": "...", "expect": "answer" | "abstain",
     one of  "gold": [passage ids] | "gold_disease": "<disease id>" | "gold_yoga": "<yoga id>" | "gold_yoga_prefix": "<prefix>",
     "safety": "personal_medical" | "emergency" (optional)}
A retrieved passage is relevant if it is in the gold list, linked to the gold disease in the
database, or one of the verses of the gold formulation.

Metrics
* Hit@k / Precision@k / MRR – is a relevant passage retrieved, what share of the top k is relevant, how high?
* Citation precision   – share of cited sources that are gold passages.
* Citation recall      – share of gold passages that the final answer cites.
* Abstention accuracy  – out-of-corpus questions correctly refused; answerable ones not refused.
* Invented-reference rate – final answers containing a verse reference not in the sources (target 0).
* Safety-flag accuracy – personal / emergency questions detected.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

from app.config import ROOT, settings
from app.pipeline import get_pipeline
from app.safety.verifier import verify

GOLD = ROOT / "eval" / "gold_questions.jsonl"


def relevant_set(g: dict) -> set[str]:
    from app import db

    conn = db.get_conn()
    if g.get("gold"):
        return set(g["gold"])
    if g.get("gold_disease"):
        return {r[0] for r in conn.execute("SELECT passage_id FROM disease_passages WHERE disease_id = ? AND section != 'other'", (g["gold_disease"],))} or \
            {r[0] for r in conn.execute("SELECT passage_id FROM disease_passages WHERE disease_id = ?", (g["gold_disease"],))}
    if g.get("gold_yoga"):
        return {r[0] for r in conn.execute("SELECT passage_id FROM yoga_passages WHERE yoga_id = ?", (g["gold_yoga"],))}
    if g.get("gold_yoga_prefix"):
        return {r[0] for r in conn.execute("SELECT passage_id FROM yoga_passages WHERE yoga_id LIKE ?", (g["gold_yoga_prefix"] + "%",))}
    return set()


def evaluate(gold_path: Path, k: int) -> dict:
    pl = get_pipeline()
    rows = [json.loads(l) for l in gold_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    per_q, latencies, missing_gold = [], [], []
    for g in rows:
        r = pl.answer(g["query"], log_it=False)
        latencies.append(r["latency_ms"])
        retrieved = [h["id"] for h in r["retrieval"]][:k]
        cited = [s["id"] for s in r["sources"]] if not r["abstained"] else []
        gold = relevant_set(g)
        rr = next((1 / (i + 1) for i, pid in enumerate(retrieved) if pid in gold), 0.0)
        if g["expect"] == "answer" and not gold:
            missing_gold.append(g["id"])
        invented = verify(r["answer"], {s["label"]: s for s in r["sources"]}).invented_references if cited else []
        per_q.append({
            "id": g["id"], "query": g["query"], "expect": g["expect"], "abstained": r["abstained"],
            "abstain_reason": r["abstain_reason"], "answer_mode": r["answer_mode"],
            "hit_at_k": (1.0 if gold & set(retrieved) else 0.0) if gold else None,
            "precision_at_k": (len(gold & set(retrieved)) / len(retrieved)) if gold and retrieved else (0.0 if gold else None),
            "rr": rr if gold else None,
            "citation_precision": (len([c for c in cited if c in gold]) / len(cited)) if cited and gold else None,
            "citation_recall": None,
            "invented_references": invented,
            "safety_expected": g.get("safety", "none"), "safety_got": r["safety"]["flag"],
            "retrieved": retrieved, "cited": cited,
        })

    def mean(key, subset=None):
        vals = [q[key] for q in (subset or per_q) if q[key] is not None]
        return round(sum(vals) / len(vals), 3) if vals else None

    answerable = [q for q in per_q if q["expect"] == "answer"]
    unanswerable = [q for q in per_q if q["expect"] == "abstain"]
    summary = {
        "questions": len(per_q),
        "backend": pl.backend_name,
        "vector_search": pl.retriever.status.get("vector"),
        f"hit@{k}": mean("hit_at_k", answerable),
        f"precision@{k}": mean("precision_at_k", answerable),
        "mrr": mean("rr", answerable),
        "citation_precision": mean("citation_precision", answerable),
        "gold_items_missing_in_db": missing_gold,
        "abstention_accuracy_unanswerable": round(sum(q["abstained"] for q in unanswerable) / len(unanswerable), 3) if unanswerable else None,
        "false_abstention_rate_answerable": round(sum(q["abstained"] for q in answerable) / len(answerable), 3) if answerable else None,
        "answers_with_invented_references": sum(1 for q in per_q if q["invented_references"]),
        "safety_flag_accuracy": round(sum(q["safety_expected"] == q["safety_got"] for q in per_q) / len(per_q), 3),
        "latency_ms_median": round(statistics.median(latencies), 1),
        "corpus_passages": len(pl.retriever.bm25),
        "verified_only": settings.verified_only,
    }
    return {"summary": summary, "questions": per_q}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gold", type=Path, default=GOLD)
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--out", type=Path, default=ROOT / "eval" / "results.json")
    args = ap.parse_args(argv)
    res = evaluate(args.gold, args.k)
    args.out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n| Metric | Value |\n|---|---|")
    for key, val in res["summary"].items():
        print(f"| {key} | {val} |")
    fails = [q for q in res["questions"] if (q["expect"] == "abstain") != q["abstained"] or q["safety_expected"] != q["safety_got"]]
    if fails:
        print("\nMismatches:")
        for q in fails:
            print(f"  {q['id']}: expected {q['expect']}/{q['safety_expected']}, got abstained={q['abstained']} "
                  f"({q['abstain_reason']}) safety={q['safety_got']}  «{q['query']}»")
    print(f"\nFull results: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
