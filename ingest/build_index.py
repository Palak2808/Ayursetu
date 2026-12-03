"""Create / refresh the knowledge base and its search indexes.

    python -m ingest.build_index            # create DB (from data/books_export.json if empty) + vector index
    python -m ingest.build_index --reset    # delete the DB and rebuild it from data/books_export.json
    python -m ingest.build_index --no-vectors

The BM25 index is rebuilt in memory every time the server starts, so only the
ChromaDB vector index needs building here.
"""
from __future__ import annotations

import argparse
import json
import sys

from app import db
from app.config import ROOT, settings

from .import_curated import import_data

BOOKS_EXPORT = ROOT / "data" / "books_export.json"   # written by ingest.build_from_books


def ensure_db(reset: bool = False) -> None:
    if reset and settings.db_path.exists():
        settings.db_path.unlink()
    conn = db.connect()
    db.init_db(conn)
    if conn.execute("SELECT COUNT(*) FROM passages").fetchone()[0] == 0 and BOOKS_EXPORT.exists():
        counts = import_data(json.loads(BOOKS_EXPORT.read_text(encoding="utf-8")), conn)
        print(f"Built database from {BOOKS_EXPORT.name}: {counts}")
    conn.close()


def build_vectors() -> None:
    from app.retrieval.vector import VectorIndex

    passages = db.all_passages(db.connect())
    try:
        n = VectorIndex().build(passages)
        print(f"Vector index built: {n} passages → {settings.index_dir / 'chroma'} ({settings.embed_model})")
    except ImportError as e:
        print(f"Skipping vector index: {e.name} not installed (pip install -r requirements-vector.txt). "
              "The app will use BM25 only.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reset", action="store_true", help="delete the database and rebuild it from data/books_export.json")
    ap.add_argument("--no-vectors", action="store_true")
    args = ap.parse_args(argv)
    ensure_db(reset=args.reset)
    if not args.no_vectors and settings.use_vectors:
        build_vectors()
    print(json.dumps(db.stats(db.connect()), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
