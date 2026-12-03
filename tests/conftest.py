import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture()
def fresh_db(tmp_path, monkeypatch):
    """A seeded database in a temp dir, with a fresh pipeline."""
    from app import config, pipeline
    from app import db as dbmod
    from ingest.import_curated import import_data

    path = tmp_path / "test.db"
    monkeypatch.setattr(config.settings, "db_path", path)
    monkeypatch.setattr(config.settings, "use_vectors", False)
    monkeypatch.setattr(config.settings, "llm_backend", "extractive")
    monkeypatch.setattr(config.settings, "index_dir", tmp_path / "index")
    dbmod._local.__dict__.clear()
    conn = dbmod.connect(path)
    dbmod.init_db(conn)
    import_data(json.loads((ROOT / "tests/fixtures/demo_records.json").read_text(encoding="utf-8")), conn)
    pipeline.reset_pipeline()
    yield path
    pipeline.reset_pipeline()
    dbmod._local.__dict__.clear()
