"""Build the AyurSetu database from the OCR text of the uploaded books.

    python -m ingest.ocr_books            # 1. OCR the PDFs in data/books/ (see that module)
    python -m ingest.build_from_books     # 2. parse every book, build data/ayursetu.db

Only the books' own text is used: verses, the books' Hindi/English translations,
chapter titles, running heads and the books' own formulation labels.
Every record is stored as 'unverified' (OCR output, pending expert review).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

from app import db
from app.config import ROOT, settings

from .book_parsers import catalogue
from .import_curated import import_data

OCR_ROOT = ROOT / "data" / "ocr"

# book key → (parser module, OCR folder names, PDF file name as uploaded)
BOOKS = {
    "charaka": ("charaka", ["charak_ci"], "Charak Chikitsasthan (Vaidyamanorama).pdf"),
    "ashtanga_sangraha": ("ashtanga", ["ashtanga_sangraha_2"], "Ashtanga_sangrah_vo__2.pdf"),
    "bhela": ("bhela", ["bhela_ci"], "BhelSamhita_Chikitsasthan.pdf"),
    "yogaratnakara": ("yogaratnakara", ["yogaratnakar_1", "yogaratnakar_2", "yogaratnakar_3"],
                      "Yogratnakar (1-186), (160-351), (352-573).pdf"),
    "sushruta": ("sushruta", ["susruta_ad", "susruta_ut"],
                 "sushrut_1 (ambika dutt shastri).pdf; Susrta_samhita_2.pdf"),
}


def link_mentions(passages: list[dict], known: dict, chapter_links: list[tuple[str, str, str]]
                  ) -> list[tuple[str, str, str]]:
    """Link every passage whose verse or translation names a disease (section 'other').

    Matching is on whole words of the verse/translation, by phonetic key (tolerant of
    OCR slips and Sanskrit inflection), so a disease discussed inside another disease's
    chapter (e.g. Kamala inside Pandu, Mutrakrichchhra inside Trimarmiya) is found too."""
    import re as _re

    from app.translit import strip_diacritics, to_iast

    def key(w: str) -> str:
        """Strict key for mentions: plain transliteration (no letter collapsing), ब/व merged."""
        k = strip_diacritics(to_iast(w)).lower()
        k = _re.sub(r"[^a-z]", "", k).replace("b", "v")
        return _re.sub(r"(?:am|ah|a|m|h)$", "", k) if len(k) >= 5 else k

    forms: list[tuple[str, str]] = []
    english: list[tuple[_re.Pattern, str]] = []
    for did, (name, name_sa, aliases) in known.items():
        if did in catalogue.NO_MENTION_LINKS:
            continue
        for f in [name_sa] + aliases:
            if _re.search(r"[\u0900-\u097F]", f):
                k = key(f.replace(" ", ""))
                if len(k) >= 4:
                    forms.append((k, did))
            elif f.lower() == f and len(f) >= 4:          # the book's English terms (lower-case aliases)
                english.append((_re.compile(rf"\b{_re.escape(f)}\b", _re.I), did))
    forms.sort(key=lambda t: -len(t[0]))
    have = {(d, pid) for d, pid, _ in chapter_links}
    out = []
    for p in passages:
        found: set[str] = set()
        text = " ".join(filter(None, [p.get("sanskrit"), p.get("hindi")]))
        for w in set(_re.findall(r"[\u0900-\u0963\u0966-\u097F]{3,}", text)):
            tk = key(w)
            if len(tk) < 4:
                continue
            for k, did in forms:
                if tk == k or (tk.startswith(k) and (len(k) >= 5 or len(tk) - len(k) <= 4)):
                    found.add(did)
                    break
        if p.get("english"):
            for rx, did in english:
                if rx.search(p["english"]):
                    found.add(did)
        for did in found:
            if (did, p["id"]) not in have:
                out.append((did, p["id"], "other"))
    return out


def add_named_formulations(passages: list[dict], yogas: dict[str, dict],
                           links: list[tuple[str, str, str]]) -> int:
    """Formulations the books name inside verses and translations (see book_parsers/formulations.py).

    Each name is linked to the disease(s) of the chapter or section it is printed in, so a disease can be
    shown with every formulation each Acharya gives for it. Labelled formulations ("इति …") also get the
    diseases of their chapters. Returns the number of formulations added."""
    from ingest.book_parsers import formulations as F

    chap: dict[str, set[str]] = defaultdict(set)      # passage → diseases of its chapter/section
    for d, pid, sec in links:
        if sec != "other":
            chap[pid].add(d)
    # labelled formulations: diseases of the chapters their verses are in
    by_key: dict[str, str] = {}
    for yid, y in yogas.items():
        by_key.setdefault(F._merge_key(y["name_sa"]), yid)
        for pr in y["passages"]:
            for d in chap.get(pr["passage_id"], ()):
                if not any(x["disease_id"] == d for x in y["diseases"]):
                    y["diseases"].append({"disease_id": d, "passage_id": pr["passage_id"]})

    found: list[tuple[dict, dict]] = []
    counts: dict[tuple[str, str], int] = defaultdict(int)
    for p in passages:
        for m in F.mentions(p):
            found.append((p, m))
            counts[(p["text_id"], m["key"])] += 1
    # spelling variants (OCR, sandhi) are merged across all books; labelled names lead their cluster
    total: dict[str, int] = defaultdict(int)
    for (t, k), n in counts.items():
        total[k] += n
    for k in by_key:
        total[k] += 1000
    heads = F.cluster(dict(total))
    rep: dict[tuple[str, str], str] = {(t, k): heads[k] for (t, k) in counts}
    spelling: dict[str, dict] = {}                     # merged key → the spelling seen most often
    for p, m in found:
        key = rep[(p["text_id"], m["key"])]
        if key == m["key"]:
            spelling.setdefault(key, m)
    added = 0
    for p, m in found:
        key = rep[(p["text_id"], m["key"])]
        yid = by_key.get(key)
        if yid is None:
            s = spelling.get(key, m)
            yid = "n_" + key[:58]
            by_key[key] = yid
            yogas[yid] = {
                "id": yid, "name": s["name"], "name_sa": s["name_sa"] or s["name"], "kalpana": s["kalpana"],
                "aliases": [], "primary_passage_id": p["id"], "preparation": None, "matra": None, "anupana": None,
                "verification_status": "unverified",
                "notes": "Named inside the book's verse or translation (not a labelled section). Ingredients, "
                         "preparation and dose are in the cited verses and the book's translation.",
                "passages": [], "diseases": [], "ingredients": [],
            }
            added += 1
        y = yogas[yid]
        alias = m["name_sa"] or m["name"]
        if alias not in (y["name"], y["name_sa"]) and alias not in y["aliases"] and len(y["aliases"]) < 8:
            y["aliases"].append(alias)
        if not any(x["passage_id"] == p["id"] for x in y["passages"]):
            y["passages"].append({"passage_id": p["id"], "role": "mention"})
        for d in chap.get(p["id"], ()):
            if not any(x["disease_id"] == d for x in y["diseases"]):
                y["diseases"].append({"disease_id": d, "passage_id": p["id"]})
    return added


def build(ocr_root: Path, only: list[str] | None = None) -> tuple[dict, dict]:
    import importlib

    curated = {"texts": [], "passages": [], "diseases": [], "yogas": []}
    report: dict = {}
    links: list[tuple[str, str, str]] = []
    yogas: dict[str, dict] = {}
    extra_diseases: dict[str, tuple[str, str, list[str]]] = {}
    for key, (module, folders, pdf) in BOOKS.items():
        if only and key not in only:
            continue
        dirs = [ocr_root / f for f in folders]
        if key == "sushruta":
            dirs = [d for d in dirs if d.exists() and any(d.glob("p*.txt"))]   # either volume alone is fine
            if not dirs:
                report[key] = "skipped: OCR text not found"
                continue
        elif not all(d.exists() and any(d.glob("p*.txt")) for d in dirs):
            report[key] = "skipped: OCR text not found in " + ", ".join(str(d) for d in dirs)
            continue
        mod = importlib.import_module(f"ingest.book_parsers.{module}")
        res = mod.parse(dirs if key in ("sushruta", "yogaratnakara") else dirs[0], pdf)
        curated["texts"].append(res["text"])
        curated["passages"].extend(res["passages"])
        links.extend(res["disease_links"])
        extra_diseases.update(res.get("new_diseases", {}))
        for y in res.get("yogas", []):
            name = catalogue.clean_label(y["name_sa"])
            if not catalogue.is_yoga_label(name):
                continue
            yid = catalogue.yoga_id(name)
            rec = yogas.setdefault(yid, {
                "id": yid, "name": catalogue.roman_name(name), "name_sa": name, "kalpana": catalogue.kalpana_of(name),
                "aliases": [], "primary_passage_id": y["passage_id"], "preparation": None, "matra": None, "anupana": None,
                "verification_status": "unverified",
                "notes": "Name and verses as labelled in the book ('इति …'). Ingredients, preparation and dose are in the "
                         "source verses and the book's translation.",
                "passages": [], "diseases": [], "ingredients": [],
            })
            if name not in rec["aliases"] and name != rec["name_sa"]:
                rec["aliases"].append(name)
            for pid in y.get("all_passages") or [y["passage_id"]]:
                if not any(p["passage_id"] == pid for p in rec["passages"]):
                    rec["passages"].append({"passage_id": pid, "role": "text"})
            if y.get("disease_id") and not any(d["disease_id"] == y["disease_id"] for d in rec["diseases"]):
                rec["diseases"].append({"disease_id": y["disease_id"], "passage_id": y["passage_id"]})
        report[key] = {"passages": len(res["passages"]),
                       "with_translation": sum(1 for p in res["passages"] if p.get("hindi") or p.get("english")),
                       "formulation_labels": len(res.get("yogas", [])), "warnings": len(res["warnings"])}

    # sub-diseases mentioned inside a parent disease's chapters (e.g. Kamala inside Pandu)
    by_pid = {p["id"]: p for p in curated["passages"]}
    for sub, (parent, words) in catalogue.SUB_DISEASES.items():
        for d, pid, sec in list(links):
            if d != parent:
                continue
            p = by_pid.get(pid, {})
            blob = " ".join(filter(None, [p.get("sanskrit"), p.get("hindi"), p.get("english")]))
            if any(w in blob for w in words):
                links.append((sub, pid, sec))

    catalogue_all = {**catalogue.DISEASES, **catalogue.EXTRA_DISEASES, **extra_diseases}
    mention_links = link_mentions(curated["passages"], catalogue_all, links)
    links.extend(mention_links)
    report["mention_links"] = len(mention_links)
    grouped: dict[str, list] = defaultdict(list)
    seen = set()
    for d, pid, sec in links:
        if (d, pid, sec) in seen or pid not in by_pid:
            continue
        seen.add((d, pid, sec))
        grouped[d].append({"passage_id": pid, "section": sec})
    for did, (name, name_sa, aliases) in catalogue_all.items():
        if not grouped.get(did):
            continue  # only diseases the books actually cover
        books = sorted({by_pid[l["passage_id"]]["text_id"] for l in grouped[did]})
        n_main = sum(1 for l in grouped[did] if l["section"] != "other")
        curated["diseases"].append({"id": did, "name": name, "name_sa": name_sa, "aliases": aliases,
                                    "description": f"{n_main} passages in chapters/sections on {name} and "
                                                   f"{len(grouped[did]) - n_main} other passages that mention it, in: "
                                                   + ", ".join(books),
                                    "links": grouped[did]})
    named = add_named_formulations(curated["passages"], yogas, links)
    report["formulations_named_in_text"] = named
    known_d = {x["id"] for x in curated["diseases"]}
    for y in yogas.values():
        y["diseases"] = [d for d in y["diseases"] if d["disease_id"] in known_d]
    curated["yogas"] = list(yogas.values())
    report["totals"] = {"texts": len(curated["texts"]), "passages": len(curated["passages"]),
                        "diseases": len(curated["diseases"]), "formulations": len(curated["yogas"])}
    return curated, report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ocr", type=Path, default=OCR_ROOT, help="folder containing one OCR sub-folder per book")
    ap.add_argument("--only", nargs="*", help="limit to these book keys")
    ap.add_argument("--export", type=Path, default=ROOT / "data" / "books_export.json")
    ap.add_argument("--db", type=Path, default=settings.db_path)
    args = ap.parse_args(argv)
    curated, report = build(args.ocr, args.only)
    args.export.write_text(json.dumps(curated, ensure_ascii=False), encoding="utf-8")
    if args.db.exists():
        args.db.unlink()
    conn = db.connect(args.db)
    db.init_db(conn)
    import_data(curated, conn)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(db.stats(conn), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
