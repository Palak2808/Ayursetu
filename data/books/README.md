Put the source PDFs of the Samhitas here (they are git-ignored, because printed
editions and their translations are usually copyrighted).

Then create a config per book (copy `ingest/books/charaka.example.json`) and run:

    python -m ingest.pdf_ingest --pdf data/books/<file>.pdf --config ingest/books/<book>.json
    python -m ingest.build_index

See docs/DATA_PIPELINE.md.
