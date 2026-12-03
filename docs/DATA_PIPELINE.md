# Data Pipeline: from Samhita PDF to verified records

## 0. How the shipped database was built (the uploaded books)

```
PDF (scan / legacy font) ──► ingest/ocr_books.py: render 300 dpi, split two-page spreads at the gutter,
                             Tesseract Hindi (+English for Ashtanga Sangraha) → one text file per printed page
                         ──► ingest/book_parsers/<book>.py: structure from the book itself
                               charaka.py        running heads "पाण्डुरोगचिकित्साध्यायः १६ ] चिकित्सास्थानम् ३९९"
                                                 (5-page majority vote), chapter openings, colophons skipped
                               ashtanga.py       "Chapter N" pages + the book's English chapter glosses
                               bhela.py          verse numbers at line end, "इति भेले चिकित्सिते …ऽध्यायः"
                               yogaratnakara.py  "अथ …" section headings, page-based citations,
                                                 formulation headings ("अथ सितोपलादिचूर्णम्")
                               sushruta.py       two volumes; Sthana from running heads, chapters counted from
                                                 openings ("अथातो … व्याख्यास्यामः") and anchored on numbered
                                                 colophons ("… नवमोऽध्यायः ॥९॥"); out-of-order leaves skipped
                         ──► common.segment_verses: Sanskrit verses closed by ॥n॥; the book's Hindi/English
                               translation attached to the verse number it repeats; verses translated
                               together (॥२४-३२॥) merged into one passage; "इति X" labels → formulations
                         ──► book_parsers/formulations.py: formulation names printed inside verses and
                               translations (…आदिघृतम्, कल्याणक घृत, Tilvaka ghrta), spelling variants merged,
                               each linked to the disease of its chapter (shown Acharya-wise in the app)
                         ──► ingest/build_from_books.py → data/ayursetu.db + data/books_export.json
```

The general-purpose `pdf_ingest.py` described below remains available for new, text-layer PDFs.

```
PDF ──► page text (pdfplumber) ──► OCR fallback (Tesseract hin/san) ──► line filter (Devanagari ratio)
    ──► verse segmenter (॥n॥ markers, chapter colophons, Hindi/Sanskrit split)
    ──► passages (unverified) + disease links + formulation candidates ──► SQLite
    ──► curated JSON export (for expert editing) ──► expert review ──► verified
    ──► build_index (ChromaDB vectors; BM25 rebuilt at server start)
```

## 1. Book configuration

Create one JSON file per PDF (copy `ingest/books/charaka.example.json`):

```json
{
  "id_prefix": "charaka",
  "text": {"id": "charaka", "name": "Charaka Samhita", "name_sa": "चरकसंहिता", "acharya": "Charaka",
           "edition": "Vidyotini Hindi commentary", "publisher": "Chaukhambha Bharati Academy", "year": "2019"},
  "auto_adhyaya": true,
  "max_verse": 400,
  "sections": [{
    "sthana": "Chikitsa Sthana", "sthana_code": "ci", "sthana_sa": "चिकित्सास्थानम्",
    "start_page": 512, "end_page": 548, "start_adhyaya": 16,
    "adhyayas": [{"number": 16, "title": "Pandurogachikitsitam", "start_page": 512, "end_page": 548}],
    "disease_map": {"16": {"disease_id": "pandu", "section": "chikitsa_sutra"}}
  }]
}
```

* **Page numbers are PDF page numbers** (the first page of the file is 1), not printed page numbers.
* `adhyayas` with page ranges gives exact chapter numbering. Without it, chapters advance at each colophon
  (`इति … अध्यायः` / `इत्यग्निवेशकृते …`) starting at `start_adhyaya`, and titles are read from
  `अथातः … व्याख्यास्यामः` and `… नाम … अध्यायः`.
* `disease_map` links every verse of an Adhyaya to a disease, so the disease-wise view works immediately.
  The links still display as unverified until reviewed. Diseases must exist (add them via a curated JSON).
* Passage ids follow `{prefix}.{sthana_code}.{adhyaya}.{shloka}` or `…{start}-{end}`,
  e.g. `charaka.ci.16.93-94`.

## 2. Running ingestion

```bash
python -m ingest.pdf_ingest --pdf data/books/charaka_chikitsa.pdf --config ingest/books/charaka.json \
       --ocr auto --lang san+hin --dry-run          # inspect first; nothing is written
python -m ingest.pdf_ingest --pdf … --config …      # write to the database
python -m ingest.build_index                        # refresh vectors (if enabled), then restart the server
```

`--ocr auto` OCRs a page when it has under 40 characters of text, or when less than 30 % of its letters are
Devanagari. The second case catches **legacy-font PDFs** (Kruti Dev and similar), whose text layer is Latin
gibberish. `--ocr always` forces OCR. Dark pages are inverted before OCR.

Install OCR support: `apt install tesseract-ocr tesseract-ocr-hin tesseract-ocr-san poppler-utils`
(the Docker image already has these).

## 3. Quality report

The command prints a JSON report per section, for example:

```json
{"sthana": "Chikitsa Sthana", "pages": 37, "ocr_pages": 37, "verses": 131, "adhyayas": [16],
 "warnings": ["Adhyaya 16: verses 58–59 missing before page 527",
              "Adhyaya 16: implausible verse number ॥985॥ on page 530 ignored"]}
```

* **Missing ranges** usually mean an OCR miss on a verse marker or a verse printed as prose. Check those pages.
* **Numbering goes back** usually means commentary quoting earlier verses, or a mis-assigned chapter.
* **Skipped (mostly non-Devanagari)** means OCR noise was rejected instead of saved.

Hindi translation lines that follow a verse (or repeat its number) are attached to that verse's `hindi`
field. Lines are classified as Hindi using function words that do not occur in classical Sanskrit
(है, का, की, के, में, को, चाहिए…).

## 4. Checking records

Everything ingested starts as `unverified`, and the app shows that status on every verse. A qualified
reader checks a record against the printed page (book page and PDF page are stored), corrects OCR errors
or translations in the exported curated JSON (`data/ingested/<prefix>.json`), sets
`verification_status` to `verified`, and re-imports it with `python -m ingest.import_curated`
(re-importing upserts records by id). `AYUR_VERIFIED_ONLY=true` then restricts answers to checked records.

Formulation names spotted during ingestion (words ending in चूर्ण, मण्डूर, घृतम्, गुटिका, वटी, अवलेह,
आसव, अरिष्ट) are stored in `candidate_mentions` . Formulations are created
only through curated JSON, so ingredient tables are always entered by a person from the verse.

## 5. Curated JSON format

See `data/books_export.json` (or the small `tests/fixtures/demo_records.json`). Top-level keys: `texts`, `passages`, `diseases` (with `links`) and
`yogas` (with `passages`, `ingredients`, `diseases`). Rules:

* `sanskrit` exactly as printed in the edition, verse number included.
* `quantity_as_stated` copies the text's own measure (e.g. `पलोन्मितम् (one pala)`). Do not convert units.
* Leave `matra`, `anupana` and `preparation` **null** unless the cited verses state them. The app then shows
  "not documented in the indexed sources" rather than inventing them.

## 6. Data lineage, end to end

| Field | Where it comes from |
|---|---|
| `texts.edition / publisher / year / translator` | book config (human) |
| `texts.source_file / source_sha256` | computed from the PDF at ingestion |
| `passages.page / extraction_method / ocr_confidence` | ingestion |
| `passages.sanskrit` | PDF text or OCR, then corrections made in curated JSON |
| `passages.hindi` | edition's Hindi lines (ingestion) or reviewer |
| `passages.english / interpretation / interpretation_source` | reviewer or curated JSON |
| `passages.verification_status / reviewer / reviewed_at` | curated JSON re-import |
| answers | `audit_log` (query, retrieved ids, verifier report, backend) |
