-- AyurSetu classical knowledge base schema (SQLite)
-- SQLite is the single source of truth. The BM25 and Chroma vector indexes
-- are derived from it and can be rebuilt at any time (python -m ingest.build_index).

PRAGMA foreign_keys = ON;

-- A classical text *in a specific edition*. Lineage starts here.
CREATE TABLE IF NOT EXISTS texts (
    id              TEXT PRIMARY KEY,          -- e.g. 'charaka'
    name            TEXT NOT NULL,             -- 'Charaka Samhita'
    name_sa         TEXT,                      -- 'चरकसंहिता'
    acharya         TEXT,                      -- 'Charaka (redacted by Dridhabala)'
    abbreviation    TEXT,                      -- 'Ch.'
    edition         TEXT,                      -- edition / commentary used
    publisher       TEXT,
    year            TEXT,
    translator      TEXT,
    source_file     TEXT,                      -- original PDF file name
    source_sha256   TEXT,                      -- hash of the PDF the text came from
    license_note    TEXT,
    citation_style  TEXT NOT NULL DEFAULT 'sthana', -- 'sthana' (Sthana Adhyaya/Shloka) | 'page' (section, book page, verse)
    translation_lang TEXT,                     -- language of the book's own translation: 'hindi' | 'english' | NULL
    created_at      TEXT DEFAULT (datetime('now'))
);

-- One shloka or a contiguous verse range, with exact location identifiers.
CREATE TABLE IF NOT EXISTS passages (
    id                  TEXT PRIMARY KEY,      -- e.g. 'charaka.ci.16.40'
    text_id             TEXT NOT NULL REFERENCES texts(id),
    sthana              TEXT NOT NULL,         -- 'Chikitsa Sthana' / 'Uttara Tantra'
    sthana_sa           TEXT,
    adhyaya             INTEGER NOT NULL,
    pada                INTEGER,               -- quarter-chapter, e.g. Charaka Chikitsa 1 and 2
    adhyaya_title       TEXT,
    shloka_start        INTEGER NOT NULL,
    shloka_end          INTEGER NOT NULL,
    sanskrit            TEXT NOT NULL,         -- original Devanagari, never machine-edited
    translit            TEXT,                  -- IAST, generated
    hindi               TEXT,                  -- translation (NULL until available)
    english             TEXT,                  -- translation (NULL until available)
    interpretation      TEXT,                  -- curated explanatory note
    interpretation_source TEXT,                -- who wrote the interpretation
    page                INTEGER,               -- PDF page the verse was read from
    book_page           INTEGER,               -- printed page number in the book
    extraction_method   TEXT,                  -- 'curated' | 'pdf_text' | 'ocr'
    ocr_confidence      REAL,
    verification_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK (verification_status IN ('verified','unverified','demo_unverified','rejected')),
    reviewer            TEXT,
    reviewed_at         TEXT,
    notes               TEXT,
    created_at          TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_passages_loc ON passages(text_id, sthana, adhyaya, shloka_start);

CREATE TABLE IF NOT EXISTS diseases (
    id              TEXT PRIMARY KEY,          -- 'pandu'
    name            TEXT NOT NULL,             -- 'Pandu Roga'
    name_sa         TEXT,
    aliases         TEXT NOT NULL DEFAULT '[]',-- JSON list (roman, Devanagari, English)
    description     TEXT
);

CREATE TABLE IF NOT EXISTS disease_passages (
    disease_id      TEXT NOT NULL REFERENCES diseases(id),
    passage_id      TEXT NOT NULL REFERENCES passages(id),
    section         TEXT NOT NULL
        CHECK (section IN ('nidana','purvarupa','rupa','samprapti','chikitsa','chikitsa_sutra','yoga','pathya','other')),
    note            TEXT,
    PRIMARY KEY (disease_id, passage_id, section)
);

-- Classical formulations (Yoga)
CREATE TABLE IF NOT EXISTS yogas (
    id                  TEXT PRIMARY KEY,      -- 'punarnava_mandura'
    name                TEXT NOT NULL,
    name_sa             TEXT,
    kalpana             TEXT,                  -- dosage form (Churna, Mandura, Ghrita…)
    aliases             TEXT NOT NULL DEFAULT '[]',
    primary_passage_id  TEXT REFERENCES passages(id),
    preparation         TEXT,                  -- only as documented in the source
    matra               TEXT,                  -- only as documented in the source
    anupana             TEXT,                  -- only as documented in the source
    verification_status TEXT NOT NULL DEFAULT 'unverified',
    notes               TEXT
);

CREATE TABLE IF NOT EXISTS yoga_passages (
    yoga_id     TEXT NOT NULL REFERENCES yogas(id),
    passage_id  TEXT NOT NULL REFERENCES passages(id),
    role        TEXT NOT NULL DEFAULT 'ingredients', -- ingredients | preparation | indication | dose | text | mention (named in a verse)
    PRIMARY KEY (yoga_id, passage_id, role)
);

CREATE TABLE IF NOT EXISTS yoga_ingredients (
    yoga_id             TEXT NOT NULL REFERENCES yogas(id),
    seq                 INTEGER NOT NULL,
    dravya              TEXT NOT NULL,         -- 'Punarnava'
    dravya_sa           TEXT,                  -- 'पुनर्नवा' (as written in shloka)
    part_used           TEXT,
    quantity_as_stated  TEXT,                  -- never normalised into modern units
    source_passage_id   TEXT REFERENCES passages(id),
    note                TEXT,
    PRIMARY KEY (yoga_id, seq)
);

CREATE TABLE IF NOT EXISTS yoga_diseases (
    yoga_id     TEXT NOT NULL REFERENCES yogas(id),
    disease_id  TEXT NOT NULL REFERENCES diseases(id),
    passage_id  TEXT REFERENCES passages(id),
    PRIMARY KEY (yoga_id, disease_id)
);

-- Things the ingestion pipeline *suspects* (e.g. a formulation name) but which
-- must be confirmed by an expert before becoming a yoga / disease link.
CREATE TABLE IF NOT EXISTS candidate_mentions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    passage_id  TEXT NOT NULL REFERENCES passages(id),
    kind        TEXT NOT NULL,                 -- 'yoga' | 'disease'
    surface     TEXT NOT NULL,                 -- text as found
    suggested_id TEXT,
    status      TEXT NOT NULL DEFAULT 'pending' -- pending | accepted | rejected
);

-- Every answer is logged with its evidence for audit and evaluation.
CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          TEXT DEFAULT (datetime('now')),
    query       TEXT NOT NULL,
    intent      TEXT,
    safety_flag TEXT,
    retrieved   TEXT,                          -- JSON list of passage ids + scores
    answer      TEXT,
    verifier    TEXT,                          -- JSON verification report
    backend     TEXT,
    abstained   INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS review_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          TEXT DEFAULT (datetime('now')),
    entity      TEXT NOT NULL,                 -- 'passage' | 'yoga'
    entity_id   TEXT NOT NULL,
    reviewer    TEXT,
    action      TEXT NOT NULL,                 -- 'verify' | 'reject' | 'edit'
    changes     TEXT                           -- JSON diff
);
