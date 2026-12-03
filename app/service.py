"""Framework-independent request handlers (used by app/main.py)."""
from __future__ import annotations

from typing import Any

from . import db
from .config import settings
from .chikitsa import chikitsa_report
from .pipeline import get_pipeline
from .retrieval.query import analyse


class NotFound(Exception):
    pass


class Forbidden(Exception):
    pass


def health() -> dict[str, Any]:
    pl = get_pipeline()
    return {"status": "ok", "backend": pl.backend_name, "retrieval": pl.retriever.status,
            "verified_only": settings.verified_only, "stats": db.stats()}


def texts() -> list[dict[str, Any]]:
    return db.list_texts()


def diseases() -> list[dict[str, Any]]:
    return db.list_diseases()


def disease(did: str) -> dict[str, Any]:
    d = db.get_disease(did)
    if not d:
        raise NotFound(f"disease '{did}'")
    return d


def yogas() -> list[dict[str, Any]]:
    return db.list_yogas()


def yoga(yid: str) -> dict[str, Any]:
    y = db.get_yoga(yid)
    if not y:
        raise NotFound(f"yoga '{yid}'")
    return y


def disease_formulations(did: str) -> dict[str, Any]:
    d = db.get_conn().execute("SELECT id, name, name_sa FROM diseases WHERE id = ?", (did,)).fetchone()
    if not d:
        raise NotFound(f"disease '{did}'")
    return dict(d) | {"by_acharya": db.formulations_by_acharya(did)}


def disease_chikitsa(did: str) -> dict[str, Any]:
    r = chikitsa_report(did)
    if not r:
        raise NotFound(f"disease '{did}'")
    return r


def chikitsa_search(q: str) -> dict[str, Any]:
    """Resolve a typed disease name (any spelling: 'Aamvata', 'पाण्डु', 'Jwar') to its Chikitsa report."""
    if not q or not q.strip():
        raise ValueError("query is empty")
    qa = analyse(q.strip()[:200], get_pipeline().retriever.dictionary)
    dis = [e for e in qa.entities if e.kind == "disease"]
    if not dis:
        raise NotFound(f"no disease in the books matches '{q}'")
    return disease_chikitsa(dis[0].id)


def formulation_search(q: str, limit: int = 12) -> dict[str, Any]:
    if not q or not q.strip():
        raise ValueError("query is empty")
    return {"query": q, "results": db.search_formulations(q.strip()[:200], limit)}


def passage(pid: str) -> dict[str, Any]:
    p = db.get_passage(pid)
    if not p:
        raise NotFound(f"passage '{pid}'")
    return p | db.passage_entities(pid)


def search(q: str, k: int = 10) -> dict[str, Any]:
    pl = get_pipeline()
    qa = analyse(q, pl.retriever.dictionary)
    rr = pl.retriever.retrieve(qa, k=k)
    cards = pl._source_cards([(f"R{i}", h.passage) for i, h in enumerate(rr.hits, start=1)])
    for c, h in zip(cards, rr.hits):
        c["retrieval"] = h.summary()
    return {"query": q, "analysis": qa.as_dict(), "evidence": rr.evidence.__dict__, "results": cards}


def ask(q: str) -> dict[str, Any]:
    if not q or not q.strip():
        raise ValueError("query is empty")
    if len(q) > 1000:
        raise ValueError("query is too long (max 1000 characters)")
    res = get_pipeline().answer(q)
    # Acharya-wise formulations for the disease asked about, and the books that give a formulation asked about
    ents = (res.get("analysis") or {}).get("entities") or []
    dis = [e["id"] for e in ents if e.get("kind") == "disease"]
    if dis:
        res["chikitsa_report"] = chikitsa_report(dis[0])
        res["formulations_by_acharya"] = [{"disease_id": d, "disease": e["name"], "by_acharya": db.formulations_by_acharya(d)}
                                          for d, e in ((e["id"], e) for e in ents if e.get("kind") == "disease")][:2]
    yids = list(dict.fromkeys(e["id"] for e in ents if e.get("kind") == "yoga"))
    matches = []
    for e in ents:                                   # the formulation named in the query, any spelling
        if e.get("kind") == "yoga":
            matches += [m for m in db.search_formulations(e["surface"], limit=6) if m["score"] >= 0.75]
    if not matches and not dis:
        matches = [m for m in db.search_formulations(q, limit=6) if m["score"] >= 0.8]
    for yid in yids:
        if not any(m["id"] == yid for m in matches):
            y = db.get_conn().execute("SELECT id, name, name_sa, kalpana FROM yogas WHERE id = ?", (yid,)).fetchone()
            if y:
                matches.append(dict(y) | {"score": 0.75, "labelled": not yid.startswith("n_"),
                                          "by_acharya": db.yoga_by_acharya(yid)})
    seen: set[str] = set()
    matches = [m for m in sorted(matches, key=lambda m: -m["score"]) if not (m["id"] in seen or seen.add(m["id"]))]
    if matches:
        res["formulation_matches"] = matches[:6]
    return res


# ---------------------------------------------------------------- admin
def _check(token: str | None) -> None:
    if not token or token != settings.admin_token:
        raise Forbidden("invalid admin token")


def reload(token: str | None) -> dict[str, Any]:
    _check(token)
    get_pipeline().reload_index()
    return health()
