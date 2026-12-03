"""SQLite access layer. All reads used by the API and the retrievers live here."""
from __future__ import annotations

import json
import re
import sqlite3
import threading
from pathlib import Path
from typing import Any, Iterable

from .config import settings
from .translit import to_iast

SCHEMA = Path(__file__).with_name("schema.sql")
_local = threading.local()


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = Path(db_path or settings.db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_conn() -> sqlite3.Connection:
    """One connection per thread, opened lazily."""
    conn = getattr(_local, "conn", None)
    if conn is None or getattr(_local, "path", None) != str(settings.db_path):
        conn = connect()
        _local.conn, _local.path = conn, str(settings.db_path)
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    conn.commit()


# ---------------------------------------------------------------- formatting
def shloka_range(start: int, end: int) -> str:
    return f"{start}" if start == end else f"{start}–{end}"


def _loc(p: dict[str, Any]) -> str:
    chap = f"{p['adhyaya']}.{p['pada']}" if p.get("pada") else f"{p['adhyaya']}"
    return f"{chap}/{shloka_range(p['shloka_start'], p['shloka_end'])}"


def citation(p: dict[str, Any]) -> str:
    """Full citation.
    sthana style: 'Charaka Samhita, Chikitsa Sthana 16/93–94' (pada chapters: 'Chikitsa Sthana 1.2/15')
    page style:   'Yogaratnakara, Pandurogachikitsa, p. 368, verse 4'"""
    if p.get("citation_style") == "page":
        where = p.get("adhyaya_title") or p["sthana"]
        page = f", p. {p['book_page']}" if p.get("book_page") else ""
        return f"{p['text_name']}, {where}{page}, verse {shloka_range(p['shloka_start'], p['shloka_end'])}"
    return f"{p['text_name']}, {p['sthana']} {_loc(p)}"


def short_citation(p: dict[str, Any]) -> str:
    """Short form used on chips: 'Charaka Chikitsa 16/40'."""
    acharya = p["text_name"].replace(" Samhita", "").replace(" Hridaya", "")
    if p.get("citation_style") == "page":
        return f"{acharya} p. {p.get('book_page') or '?'}, v. {shloka_range(p['shloka_start'], p['shloka_end'])}"
    sthana = p["sthana"].replace(" Sthana", "")
    return f"{acharya} {sthana} {_loc(p)}"


def _row(r: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(r) if r is not None else None


_PASSAGE_SELECT = """
SELECT p.*, t.name AS text_name, t.name_sa AS text_name_sa, t.acharya AS acharya,
       t.edition AS edition, t.publisher AS publisher, t.year AS year,
       t.citation_style AS citation_style, t.translation_lang AS translation_lang
FROM passages p JOIN texts t ON t.id = p.text_id
"""


def enrich(p: dict[str, Any]) -> dict[str, Any]:
    p["citation"] = citation(p)
    p["short_citation"] = short_citation(p)
    return p


# ---------------------------------------------------------------- passages
def get_passage(pid: str, conn: sqlite3.Connection | None = None) -> dict[str, Any] | None:
    conn = conn or get_conn()
    r = _row(conn.execute(_PASSAGE_SELECT + " WHERE p.id = ?", (pid,)).fetchone())
    return enrich(r) if r else None


def get_passages(ids: Iterable[str], conn: sqlite3.Connection | None = None) -> list[dict[str, Any]]:
    out = []
    for pid in ids:
        p = get_passage(pid, conn)
        if p:
            out.append(p)
    return out


def all_passages(conn: sqlite3.Connection | None = None) -> list[dict[str, Any]]:
    """Passages plus the names of diseases / yogas linked to them (used for indexing)."""
    conn = conn or get_conn()
    rows = [enrich(dict(r)) for r in conn.execute(_PASSAGE_SELECT + " ORDER BY p.text_id, p.sthana, p.adhyaya, p.pada, p.shloka_start")]
    links: dict[str, list[str]] = {}
    for r in conn.execute(
        "SELECT dp.passage_id, d.name, d.aliases FROM disease_passages dp JOIN diseases d ON d.id = dp.disease_id"
    ):
        links.setdefault(r["passage_id"], []).extend([r["name"], *json.loads(r["aliases"])])
    for r in conn.execute(
        "SELECT yp.passage_id, y.name, y.name_sa, y.aliases FROM yoga_passages yp JOIN yogas y ON y.id = yp.yoga_id"
    ):
        links.setdefault(r["passage_id"], []).extend([r["name"], r["name_sa"] or "", *json.loads(r["aliases"])])
    for p in rows:
        p["linked_terms"] = sorted(set(t for t in links.get(p["id"], []) if t))
    return rows


def passage_entities(pid: str, conn: sqlite3.Connection | None = None) -> dict[str, list[dict[str, str]]]:
    conn = conn or get_conn()
    diseases = [dict(r) for r in conn.execute(
        "SELECT d.id, d.name, dp.section FROM disease_passages dp JOIN diseases d ON d.id = dp.disease_id WHERE dp.passage_id = ?",
        (pid,))]
    yogas = [dict(r) for r in conn.execute(
        "SELECT y.id, y.name, yp.role FROM yoga_passages yp JOIN yogas y ON y.id = yp.yoga_id WHERE yp.passage_id = ?",
        (pid,))]
    return {"diseases": diseases, "yogas": yogas}


# ---------------------------------------------------------------- texts
def list_texts(conn: sqlite3.Connection | None = None) -> list[dict[str, Any]]:
    conn = conn or get_conn()
    return [dict(r) | {"passage_count": r["n"]} for r in conn.execute(
        "SELECT t.*, (SELECT COUNT(*) FROM passages p WHERE p.text_id = t.id) AS n FROM texts t ORDER BY t.name")]


# ---------------------------------------------------------------- diseases
def list_diseases(conn: sqlite3.Connection | None = None) -> list[dict[str, Any]]:
    conn = conn or get_conn()
    out = []
    for r in conn.execute(
        """SELECT d.*, (SELECT COUNT(DISTINCT passage_id) FROM disease_passages dp WHERE dp.disease_id = d.id) AS n_refs,
                  (SELECT COUNT(*) FROM yoga_diseases yd WHERE yd.disease_id = d.id) AS n_yogas
           FROM diseases d ORDER BY d.name"""):
        d = dict(r)
        d["aliases"] = json.loads(d["aliases"])
        out.append(d)
    return out


def get_disease(did: str, conn: sqlite3.Connection | None = None) -> dict[str, Any] | None:
    conn = conn or get_conn()
    r = _row(conn.execute("SELECT * FROM diseases WHERE id = ?", (did,)).fetchone())
    if not r:
        return None
    r["aliases"] = json.loads(r["aliases"])
    sections: dict[str, list[dict[str, Any]]] = {}
    for row in conn.execute(
        "SELECT passage_id, section, note FROM disease_passages WHERE disease_id = ? ORDER BY section", (did,)):
        p = get_passage(row["passage_id"], conn)
        if p:
            p["link_note"] = row["note"]
            sections.setdefault(row["section"], []).append(p)
    for lst in sections.values():
        lst.sort(key=lambda p: (p["text_name"], p["sthana"], p["adhyaya"], p.get("pada") or 0, p["shloka_start"]))
    r["sections"] = sections
    r["formulations_by_acharya"] = formulations_by_acharya(did, conn)
    seen: dict[str, dict[str, Any]] = {}
    for g in r["formulations_by_acharya"]:
        for f in g["formulations"]:
            seen.setdefault(f["id"], {k: f[k] for k in ("id", "name", "name_sa", "kalpana", "labelled")})
    r["yogas"] = list(seen.values())
    # Acharya-wise grouping for comparison view
    by_text: dict[str, list[dict[str, Any]]] = {}
    for sec, lst in sections.items():
        for p in lst:
            by_text.setdefault(p["text_name"], []).append(p | {"section": sec})
    r["by_text"] = by_text
    return r


# ---------------------------------------------------------------- yogas
def list_yogas(conn: sqlite3.Connection | None = None) -> list[dict[str, Any]]:
    """Every formulation, compact: name, form, diseases, the Acharyas who name it, first reference."""
    conn = conn or get_conn()
    dis: dict[str, list[dict[str, str]]] = {}
    for x in conn.execute("SELECT yd.yoga_id, d.id, d.name FROM yoga_diseases yd JOIN diseases d ON d.id = yd.disease_id"):
        dis.setdefault(x["yoga_id"], []).append({"id": x["id"], "name": x["name"]})
    books: dict[str, list[str]] = {}
    for x in conn.execute("SELECT DISTINCT yp.yoga_id, t.name FROM yoga_passages yp JOIN passages p ON p.id = yp.passage_id "
                          "JOIN texts t ON t.id = p.text_id"):
        books.setdefault(x["yoga_id"], []).append(x["name"])
    out = []
    for r in conn.execute("SELECT * FROM yogas ORDER BY name"):
        y = dict(r)
        y["aliases"] = json.loads(y["aliases"])
        y["labelled"] = not y["id"].startswith("n_")
        p = get_passage(y["primary_passage_id"], conn) if y["primary_passage_id"] else None
        y["primary_passage"] = {k: p[k] for k in ("id", "text_name", "citation", "short_citation")} if p else None
        y["diseases"] = dis.get(y["id"], [])
        y["texts"] = sorted(books.get(y["id"], []), key=_text_rank_name)
        out.append(y)
    return out


# Acharyas in the order the app shows them (the Brihattrayi first, then Bhela, then the later compendium)
TEXT_ORDER = ["charaka", "sushruta", "ashtanga_sangraha", "bhela", "yogaratnakara"]


def _text_rank(tid: str) -> int:
    return TEXT_ORDER.index(tid) if tid in TEXT_ORDER else len(TEXT_ORDER)


def _text_rank_name(name: str) -> int:
    for i, t in enumerate(["Charaka", "Sushruta", "Ashtanga", "Bhela", "Yogaratnakara"]):
        if name.startswith(t):
            return i
    return 9


def formulations_by_acharya(did: str, conn: sqlite3.Connection | None = None) -> list[dict[str, Any]]:
    """The formulations each Acharya's book gives for one disease.

    A formulation counts for a book when the book names or labels it in the disease's own chapters or
    sections (or in the verse that links it to the disease). Each entry carries the verses it is in."""
    conn = conn or get_conn()
    rows = conn.execute(
        """SELECT DISTINCT y.id, y.name, y.name_sa, y.kalpana, yp.role, p.id AS pid
           FROM yoga_diseases yd
           JOIN yogas y ON y.id = yd.yoga_id
           JOIN yoga_passages yp ON yp.yoga_id = yd.yoga_id
           JOIN passages p ON p.id = yp.passage_id
           WHERE yd.disease_id = ?
             AND (p.id = yd.passage_id OR EXISTS (SELECT 1 FROM disease_passages dp WHERE dp.disease_id = yd.disease_id
                                                  AND dp.passage_id = p.id AND dp.section != 'other'))""", (did,)).fetchall()
    groups: dict[str, dict[str, Any]] = {}
    for r in rows:
        p = get_passage(r["pid"], conn)
        if not p:
            continue
        g = groups.setdefault(p["text_id"], {"text_id": p["text_id"], "text_name": p["text_name"],
                                            "acharya": p["acharya"], "formulations": {}})
        f = g["formulations"].setdefault(r["id"], {"id": r["id"], "name": r["name"], "name_sa": r["name_sa"],
                                                   "kalpana": r["kalpana"], "labelled": not r["id"].startswith("n_"),
                                                   "refs": []})
        if not any(x["passage_id"] == p["id"] for x in f["refs"]):
            f["refs"].append({"passage_id": p["id"], "citation": p["short_citation"], "full_citation": p["citation"],
                              "chapter": p.get("adhyaya_title"), "book_page": p.get("book_page"),
                              "role": "labelled" if r["role"] != "mention" else "named in the text",
                              "_k": (p["sthana"], p["adhyaya"], p.get("pada") or 0, p["shloka_start"])})
    out = []
    for tid in sorted(groups, key=_text_rank):
        g = groups[tid]
        fl = list(g["formulations"].values())
        for f in fl:
            f["refs"].sort(key=lambda x: x["_k"])
            for x in f["refs"]:
                x.pop("_k", None)
        fl.sort(key=lambda f: (not f["labelled"], -len(f["refs"]), f["name_sa"] or f["name"]))
        g["formulations"] = fl
        g["count"] = len(fl)
        out.append(g)
    return out


def _fkey(s: str) -> str:
    from ingest.book_parsers.formulations import _merge_key
    k = _merge_key(s or "")
    return k.replace("ghee", "ghrta").replace("ghrit", "ghrt")


def search_formulations(q: str, limit: int = 12, conn: sqlite3.Connection | None = None) -> list[dict[str, Any]]:
    """Formulations whose name (in any spelling the books use) matches q, each with the Acharyas who give it
    and the diseases each one gives it for."""
    import difflib
    conn = conn or get_conn()
    qk = _fkey(q)
    if len(qk) < 4:
        return []
    qs = re.sub(r"[aeiou]", "", qk)
    scored = []
    for r in conn.execute("SELECT id, name, name_sa, aliases FROM yogas"):
        best = 0.0
        for form in [r["name"], r["name_sa"], *json.loads(r["aliases"])]:
            k = _fkey(form or "")
            if not k:
                continue
            ks = re.sub(r"[aeiou]", "", k)
            if k == qk or ks == qs:
                sc = 1.0
            elif (len(qk) >= 5 and qk in k) or (len(qs) >= 4 and qs in ks):
                sc = 0.66 + 0.3 * len(qs) / max(len(ks), 1)     # the query is part of the name
            else:
                ratio = difflib.SequenceMatcher(None, qk, k).ratio()
                sc = ratio * 0.85 if ratio >= 0.78 else 0.0
            best = max(best, sc)
        if best >= 0.62:
            scored.append((best, r["id"]))
    scored.sort(key=lambda t: -t[0])
    out = []
    for sc, yid in scored[:limit]:
        y = conn.execute("SELECT id, name, name_sa, kalpana FROM yogas WHERE id = ?", (yid,)).fetchone()
        out.append(dict(y) | {"score": round(sc, 2), "labelled": not yid.startswith("n_"), "by_acharya": yoga_by_acharya(yid, conn)})
    return out


def yoga_by_acharya(yid: str, conn: sqlite3.Connection | None = None) -> list[dict[str, Any]]:
    """Where one formulation appears: per book, the verses and the diseases of their chapters."""
    conn = conn or get_conn()
    groups: dict[str, dict[str, Any]] = {}
    for x in conn.execute("SELECT passage_id, role FROM yoga_passages WHERE yoga_id = ?", (yid,)):
        p = get_passage(x["passage_id"], conn)
        if not p:
            continue
        g = groups.setdefault(p["text_id"], {"text_id": p["text_id"], "text_name": p["text_name"],
                                            "acharya": p["acharya"], "diseases": [], "refs": []})
        g["refs"].append({"passage_id": p["id"], "citation": p["short_citation"], "chapter": p.get("adhyaya_title"),
                          "role": "labelled" if x["role"] != "mention" else "named in the text"})
        for d in conn.execute(
                """SELECT DISTINCT d.id, d.name FROM disease_passages dp JOIN diseases d ON d.id = dp.disease_id
                   WHERE dp.passage_id = ? AND dp.section != 'other'""", (p["id"],)):
            if not any(e["id"] == d["id"] for e in g["diseases"]):
                g["diseases"].append({"id": d["id"], "name": d["name"]})
    return [groups[t] for t in sorted(groups, key=_text_rank)]


def get_yoga(yid: str, conn: sqlite3.Connection | None = None) -> dict[str, Any] | None:
    conn = conn or get_conn()
    r = _row(conn.execute("SELECT * FROM yogas WHERE id = ?", (yid,)).fetchone())
    if not r:
        return None
    r["aliases"] = json.loads(r["aliases"])
    r["primary_passage"] = get_passage(r["primary_passage_id"], conn) if r["primary_passage_id"] else None
    r["passages"] = [get_passage(x["passage_id"], conn) | {"role": x["role"]} for x in conn.execute(
        "SELECT passage_id, role FROM yoga_passages WHERE yoga_id = ?", (yid,))]
    r["ingredients"] = [dict(x) for x in conn.execute(
        "SELECT * FROM yoga_ingredients WHERE yoga_id = ? ORDER BY seq", (yid,))]
    r["diseases"] = [dict(x) for x in conn.execute(
        "SELECT d.id, d.name FROM yoga_diseases yd JOIN diseases d ON d.id = yd.disease_id WHERE yd.yoga_id = ?", (yid,))]
    r["labelled"] = not yid.startswith("n_")
    r["by_acharya"] = yoga_by_acharya(yid, conn)
    return r


# ---------------------------------------------------------------- entity dictionary
def entity_dictionary(conn: sqlite3.Connection | None = None) -> list[dict[str, Any]]:
    """Every surface form of every disease and yoga, for query understanding."""
    conn = conn or get_conn()
    out = []
    for r in conn.execute("SELECT id, name, name_sa, aliases FROM diseases"):
        forms = [r["name"], r["name_sa"] or "", *json.loads(r["aliases"])]
        out.append({"kind": "disease", "id": r["id"], "name": r["name"], "forms": [f for f in forms if f]})
    for r in conn.execute("SELECT id, name, name_sa, aliases FROM yogas"):
        forms = [r["name"], r["name_sa"] or "", *json.loads(r["aliases"])]
        out.append({"kind": "yoga", "id": r["id"], "name": r["name"], "forms": [f for f in forms if f]})
    return out


def translated_passage_ids(conn: sqlite3.Connection | None = None) -> set[str]:
    """Return IDs for passages with translations without loading every passage."""
    conn = conn or get_conn()
    return {r[0] for r in conn.execute(
        "SELECT id FROM passages WHERE COALESCE(hindi, '') != '' OR COALESCE(english, '') != ''"
    )}


def passages_for_entity(kind: str, eid: str, conn: sqlite3.Connection | None = None) -> list[tuple[str, str]]:
    conn = conn or get_conn()
    if kind == "disease":
        return [(r["passage_id"], r["section"]) for r in conn.execute(
            "SELECT passage_id, section FROM disease_passages WHERE disease_id = ?", (eid,))]
    return [(r["passage_id"], r["role"]) for r in conn.execute(
        "SELECT passage_id, role FROM yoga_passages WHERE yoga_id = ?", (eid,))]


# ---------------------------------------------------------------- audit & review
def log_answer(entry: dict[str, Any], conn: sqlite3.Connection | None = None) -> None:
    conn = conn or get_conn()
    conn.execute(
        "INSERT INTO audit_log (query, intent, safety_flag, retrieved, answer, verifier, backend, abstained) VALUES (?,?,?,?,?,?,?,?)",
        (entry["query"], entry.get("intent"), entry.get("safety_flag"), json.dumps(entry.get("retrieved", []), ensure_ascii=False),
         entry.get("answer"), json.dumps(entry.get("verifier", {}), ensure_ascii=False), entry.get("backend"),
         int(bool(entry.get("abstained")))))
    conn.commit()


def stats(conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    conn = conn or get_conn()
    q = lambda sql: conn.execute(sql).fetchone()[0]  # noqa: E731
    return {
        "texts": q("SELECT COUNT(*) FROM texts"),
        "passages": q("SELECT COUNT(*) FROM passages"),
        "verified_passages": q("SELECT COUNT(*) FROM passages WHERE verification_status = 'verified'"),
        "diseases": q("SELECT COUNT(*) FROM diseases"),
        "yogas": q("SELECT COUNT(*) FROM yogas"),
        "pending_candidates": q("SELECT COUNT(*) FROM candidate_mentions WHERE status = 'pending'"),
        "answers_logged": q("SELECT COUNT(*) FROM audit_log"),
    }
