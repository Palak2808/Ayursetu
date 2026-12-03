"""Import curated records (JSON) into the SQLite knowledge base.

This is the path for expert-prepared data: the format is the one used in
data/books_export.json. Records are upserted, so re-importing an edited
file updates the database in place.

    python -m ingest.import_curated data/books_export.json
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from app import db
from app.config import settings
from app.translit import to_iast


def _upsert(conn: sqlite3.Connection, table: str, row: dict, pk: list[str]) -> None:
    cols = list(row)
    placeholders = ",".join("?" for _ in cols)
    updates = ",".join(f"{c}=excluded.{c}" for c in cols if c not in pk) or f"{pk[0]}=excluded.{pk[0]}"
    conn.execute(
        f"INSERT INTO {table} ({','.join(cols)}) VALUES ({placeholders}) "
        f"ON CONFLICT({','.join(pk)}) DO UPDATE SET {updates}",
        [row[c] for c in cols],
    )


TEXT_COLS = ["id", "name", "name_sa", "acharya", "abbreviation", "edition", "publisher", "year",
             "translator", "source_file", "source_sha256", "license_note", "citation_style", "translation_lang"]
PASSAGE_COLS = ["id", "text_id", "sthana", "sthana_sa", "adhyaya", "pada", "adhyaya_title", "shloka_start", "shloka_end",
                "sanskrit", "hindi", "english", "interpretation", "interpretation_source", "page", "book_page",
                "extraction_method", "ocr_confidence", "verification_status", "notes"]


def import_data(data: dict, conn: sqlite3.Connection) -> dict[str, int]:
    counts = {"texts": 0, "passages": 0, "diseases": 0, "yogas": 0}
    for t in data.get("texts", []):
        row = {c: t.get(c) for c in TEXT_COLS}
        row["citation_style"] = row["citation_style"] or "sthana"
        _upsert(conn, "texts", row, ["id"])
        counts["texts"] += 1
    for p in data.get("passages", []):
        row = {c: p.get(c) for c in PASSAGE_COLS}
        row["extraction_method"] = row["extraction_method"] or "curated"
        row["verification_status"] = row["verification_status"] or "unverified"
        row["translit"] = to_iast(row["sanskrit"])
        _upsert(conn, "passages", row, ["id"])
        counts["passages"] += 1
    for d in data.get("diseases", []):
        _upsert(conn, "diseases", {
            "id": d["id"], "name": d["name"], "name_sa": d.get("name_sa"),
            "aliases": json.dumps(d.get("aliases", []), ensure_ascii=False), "description": d.get("description"),
        }, ["id"])
        conn.execute("DELETE FROM disease_passages WHERE disease_id = ?", (d["id"],))
        for link in d.get("links", []):
            conn.execute("INSERT OR REPLACE INTO disease_passages (disease_id, passage_id, section, note) VALUES (?,?,?,?)",
                         (d["id"], link["passage_id"], link["section"], link.get("note")))
        counts["diseases"] += 1
    for y in data.get("yogas", []):
        _upsert(conn, "yogas", {
            "id": y["id"], "name": y["name"], "name_sa": y.get("name_sa"), "kalpana": y.get("kalpana"),
            "aliases": json.dumps(y.get("aliases", []), ensure_ascii=False),
            "primary_passage_id": y.get("primary_passage_id"), "preparation": y.get("preparation"),
            "matra": y.get("matra"), "anupana": y.get("anupana"),
            "verification_status": y.get("verification_status", "unverified"), "notes": y.get("notes"),
        }, ["id"])
        for tbl in ("yoga_passages", "yoga_ingredients", "yoga_diseases"):
            conn.execute(f"DELETE FROM {tbl} WHERE yoga_id = ?", (y["id"],))
        for link in y.get("passages", []):
            conn.execute("INSERT INTO yoga_passages (yoga_id, passage_id, role) VALUES (?,?,?)",
                         (y["id"], link["passage_id"], link.get("role", "ingredients")))
        for i, ing in enumerate(y.get("ingredients", []), start=1):
            conn.execute(
                "INSERT INTO yoga_ingredients (yoga_id, seq, dravya, dravya_sa, part_used, quantity_as_stated, source_passage_id, note) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (y["id"], i, ing["dravya"], ing.get("dravya_sa"), ing.get("part_used"), ing.get("quantity_as_stated"),
                 ing.get("source_passage_id", y.get("primary_passage_id")), ing.get("note")))
        for link in y.get("diseases", []):
            conn.execute("INSERT INTO yoga_diseases (yoga_id, disease_id, passage_id) VALUES (?,?,?)",
                         (y["id"], link["disease_id"], link.get("passage_id")))
        counts["yogas"] += 1
    conn.commit()
    return counts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--db", type=Path, default=settings.db_path)
    args = ap.parse_args(argv)
    conn = db.connect(args.db)
    db.init_db(conn)
    for f in args.files:
        counts = import_data(json.loads(f.read_text(encoding="utf-8")), conn)
        print(f"{f}: imported {counts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
