"""SQLite-backed BM25 index for deployments with a small RAM limit."""
from __future__ import annotations

import json
import math
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

from ..config import settings
from .lexical import LexicalHit, passage_search_text
from .text_utils import content_keys, coverage, coverage_keys, index_tokens


class DiskBM25Index:
    """BM25 postings and per-document keys stay on disk; query state stays small."""

    def __init__(self, path: Path):
        self.path = path
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.execute("PRAGMA query_only = ON")
        self.conn.execute("PRAGMA cache_size = -2048")  # cap SQLite's page cache at about 2 MiB
        self.conn.execute("PRAGMA mmap_size = 0")
        meta = dict(self.conn.execute("SELECT key, value FROM meta"))
        self.n = int(meta["doc_count"])
        self.avgdl = float(meta["avgdl"])

    @classmethod
    def open_if_exists(cls, path: Path) -> "DiskBM25Index | None":
        if not path.is_file():
            return None
        try:
            return cls(path)
        except (OSError, sqlite3.Error, KeyError, ValueError):
            return None

    def __len__(self) -> int:
        return self.n

    def has_key(self, query_key: str) -> bool:
        if self.conn.execute("SELECT 1 FROM vocab WHERE key = ? LIMIT 1", (query_key,)).fetchone():
            return True
        if len(query_key) >= 4 and self.conn.execute(
            "SELECT 1 FROM vocab WHERE key LIKE ? LIMIT 1", (query_key + "%",)
        ).fetchone():
            return True
        return len(query_key) >= 8 and self.conn.execute(
            "SELECT 1 FROM vocab WHERE instr(key, ?) > 0 AND length(key) > ? LIMIT 1",
            (query_key, len(query_key)),
        ).fetchone() is not None

    def search(self, query: str, k: int = 20, allowed: set[str] | None = None) -> list[LexicalHit]:
        q_tf = Counter(index_tokens(query))
        if not q_tf or not self.n:
            return []

        allowed_docs: set[int] | None = None
        if allowed is not None:
            allowed_docs = set()
            allowed_ids = list(allowed)
            for start in range(0, len(allowed_ids), 800):
                batch = allowed_ids[start:start + 800]
                marks = ",".join("?" for _ in batch)
                allowed_docs.update(row[0] for row in self.conn.execute(
                    f"SELECT doc_idx FROM docs WHERE passage_id IN ({marks})", batch
                ))
            if not allowed_docs:
                return []

        scores: dict[int, float] = {}
        avg = self.avgdl or 1.0
        for term, qn in q_tf.items():
            row = self.conn.execute("SELECT df FROM term_stats WHERE term = ?", (term,)).fetchone()
            if row is None:
                continue
            df = int(row[0])
            weight = (2.0 if term.startswith("w:") else 1.0) * qn * math.log(
                1 + (self.n - df + 0.5) / (df + 0.5)
            )
            for doc_idx, tf, doclen in self.conn.execute(
                "SELECT p.doc_idx, p.tf, d.doclen FROM postings p "
                "JOIN docs d ON d.doc_idx = p.doc_idx WHERE p.term = ?", (term,)
            ):
                if allowed_docs is not None and doc_idx not in allowed_docs:
                    continue
                scores[doc_idx] = scores.get(doc_idx, 0.0) + weight * tf * 2.4 / (
                    tf + 1.4 * (0.25 + 0.75 * doclen / avg)
                )

        if not scores:
            return []
        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)[:k]
        q_keys = coverage_keys(query)
        hits: list[LexicalHit] = []
        for doc_idx, score in ranked:
            row = self.conn.execute(
                "SELECT passage_id, keys_json FROM docs WHERE doc_idx = ?", (doc_idx,)
            ).fetchone()
            if row is None:
                continue
            doc_keys = set(json.loads(row[1]))
            hits.append(LexicalHit(row[0], score, coverage(q_keys, doc_keys)))
        return hits


def build_disk_index(passages: list[dict[str, Any]], path: Path) -> int:
    """Build the persistent lexical index during the image build, not app startup."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(str(path))
    conn.execute("PRAGMA journal_mode = OFF")
    conn.execute("PRAGMA synchronous = OFF")
    conn.execute("PRAGMA temp_store = FILE")
    conn.executescript("""
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE docs (
            doc_idx INTEGER PRIMARY KEY,
            passage_id TEXT NOT NULL UNIQUE,
            doclen INTEGER NOT NULL,
            keys_json TEXT NOT NULL
        );
        CREATE TABLE postings (
            term TEXT NOT NULL,
            doc_idx INTEGER NOT NULL,
            tf INTEGER NOT NULL,
            PRIMARY KEY (term, doc_idx)
        ) WITHOUT ROWID;
        CREATE TABLE term_stats (term TEXT PRIMARY KEY, df INTEGER NOT NULL) WITHOUT ROWID;
        CREATE TABLE vocab (key TEXT PRIMARY KEY) WITHOUT ROWID;
    """)

    term_df: Counter[str] = Counter()
    vocab: set[str] = set()
    doc_rows: list[tuple[int, str, int, str]] = []
    posting_rows: list[tuple[str, int, int]] = []
    total_len = 0

    for doc_idx, passage in enumerate(passages):
        text = passage_search_text(passage)
        tokens = index_tokens(text)
        counts = Counter(tokens)
        keys = set(content_keys(text, min_len=2))
        doc_rows.append((doc_idx, passage["id"], len(tokens), json.dumps(list(keys), ensure_ascii=False)))
        posting_rows.extend((term, doc_idx, tf) for term, tf in counts.items())
        term_df.update(counts.keys())
        vocab.update(keys)
        total_len += len(tokens)
        if len(doc_rows) >= 100:
            conn.executemany("INSERT INTO docs VALUES (?, ?, ?, ?)", doc_rows)
            conn.executemany("INSERT INTO postings VALUES (?, ?, ?)", posting_rows)
            conn.commit()
            doc_rows.clear()
            posting_rows.clear()

    if doc_rows:
        conn.executemany("INSERT INTO docs VALUES (?, ?, ?, ?)", doc_rows)
        conn.executemany("INSERT INTO postings VALUES (?, ?, ?)", posting_rows)
    conn.executemany("INSERT INTO term_stats VALUES (?, ?)", term_df.items())
    conn.executemany("INSERT INTO vocab VALUES (?)", ((key,) for key in vocab))
    conn.executemany("INSERT INTO meta VALUES (?, ?)", [
        ("doc_count", str(len(passages))),
        ("avgdl", str(total_len / len(passages) if passages else 0.0)),
    ])
    conn.commit()
    conn.close()
    return len(passages)


def main() -> None:
    from .. import db

    count = build_disk_index(db.all_passages(), settings.index_dir / "bm25.sqlite3")
    print(f"Built disk-backed BM25 index for {count} passages")


if __name__ == "__main__":
    main()
