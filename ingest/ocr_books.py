"""OCR the uploaded book PDFs into per-page text (step 1 of building the database).

    python -m ingest.ocr_books --workers 4
    python -m ingest.ocr_books --only charak_ci

Each PDF page is rendered (pdftoppm), two-page spreads are split at the gutter so
every text file is one printed page, and Tesseract (Hindi model; Hindi+English for
Ashtanga Sangraha) writes  data/ocr/<book>/pNNNN{L,R,S}.txt  plus a .tsv with
word confidences. Finished pages are skipped, so the job can be resumed.
Requires: poppler-utils, tesseract-ocr, tesseract-ocr-hin.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from app.config import ROOT

BOOKS_DIR = ROOT / "data" / "books"
OUT = ROOT / "data" / "ocr"

# folder: (PDF file in data/books/, dpi, tesseract languages, two-page spreads?)
JOBS = {
    "charak_ci": ("charak_chikitsasthan.pdf", 300, "hin", True),
    "yogaratnakar_1": ("yogratnakar_1-186.pdf", 300, "hin", True),
    "yogaratnakar_2": ("yogratnakar_160-351.pdf", 300, "hin", True),
    "yogaratnakar_3": ("yogratnakar_352-573.pdf", 300, "hin", True),
    "bhela_ci": ("bhela_samhita_chikitsasthan.pdf", 300, "hin", False),
    "ashtanga_sangraha_2": ("ashtanga_sangraha_vol2.pdf", 300, "hin+eng", False),
    "susruta_ut": ("Susrta_samhita_2.pdf", 144, "hin", True),     # scanned at 96 ppi; more dpi adds nothing
    "susruta_ad": ("sushrut_1_ambika_dutt_shastri.pdf", 300, "hin", False),   # two-column: --psm 3
}
PSM = {"susruta_ad": "3"}


def gutter(img) -> int:
    from PIL import ImageOps

    g = ImageOps.grayscale(img)
    w, h = g.size
    small = g.resize((max(1, w // 4), max(1, h // 4)))
    sw, sh = small.size
    px = small.load()
    best, bx = None, sw // 2
    for x in range(int(sw * 0.40), int(sw * 0.60)):
        ink = sum(255 - px[x, y] for y in range(int(sh * 0.08), int(sh * 0.92)))
        if best is None or ink < best:
            best, bx = ink, x
    return bx * 4


def ocr_page(book: str, pdf: str, page: int, dpi: int, lang: str, spread: bool, outdir: str) -> str:
    from PIL import Image

    out = Path(outdir) / book
    out.mkdir(parents=True, exist_ok=True)
    stem = out / f"p{page:04d}"
    if (out / f"p{page:04d}.done").exists():
        return "skip"
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(["pdftoppm", "-r", str(dpi), "-gray", "-png", "-f", str(page), "-l", str(page), pdf, f"{td}/i"],
                       check=True, capture_output=True)
        img = Image.open(next(Path(td).glob("i*.png")))
        if spread:
            x = gutter(img)
            w, h = img.size
            parts = [("L", img.crop((0, 0, x, h))), ("R", img.crop((x, 0, w, h)))]
        else:
            parts = [("S", img)]
        for tag, im in parts:
            p = f"{td}/{tag}.png"
            im.save(p)
            subprocess.run(["tesseract", p, f"{stem}{tag}", "-l", lang, "--psm", PSM.get(book, "4"), "txt", "tsv"],
                           check=True, capture_output=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    (out / f"p{page:04d}.done").write_text("ok")
    return "ok"


def page_count(pdf: Path) -> int:
    info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True, check=True).stdout
    return int(next(l for l in info.splitlines() if l.startswith("Pages:")).split()[1])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--books-dir", type=Path, default=BOOKS_DIR)
    args = ap.parse_args(argv)
    tasks = []
    for book, (fname, dpi, lang, spread) in JOBS.items():
        if args.only and book not in args.only:
            continue
        pdf = args.books_dir / fname
        if not pdf.exists():
            print(f"missing {pdf}; rename your file to this name or edit JOBS")
            continue
        tasks += [(book, str(pdf), p, dpi, lang, spread, str(OUT)) for p in range(1, page_count(pdf) + 1)]
    print(f"{len(tasks)} pages to OCR with {args.workers} workers")
    done = 0
    with ProcessPoolExecutor(args.workers) as ex:
        futs = [ex.submit(ocr_page, *t) for t in tasks]
        for f in as_completed(futs):
            f.result()
            done += 1
            if done % 25 == 0:
                print(f"{done}/{len(tasks)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
