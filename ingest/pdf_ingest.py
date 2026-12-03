"""Ingest a classical-text PDF into the knowledge base.

    python -m ingest.pdf_ingest --pdf data/books/charaka_chikitsa.pdf \\
        --config ingest/books/charaka.example.json [--ocr auto|always|never] [--dry-run]

What it does
1. Reads each page in the configured page ranges with pdfplumber.
2. Falls back to OCR (Tesseract, Hindi/Sanskrit model) when a page has no text layer
   or uses a legacy non-Unicode font (detected by a low Devanagari ratio).
3. Splits the text into numbered shlokas (see ingest/segmenter.py), keeping the page
   number, extraction method and OCR confidence of each verse for lineage.
4. Writes passages to SQLite as 'unverified', links them to diseases when the config
   says which Adhyaya covers which disease, and records formulation-name candidates
   for expert review.
5. Exports the same records as a curated-format JSON for expert editing, and prints
   a quality report (OCR pages, verses found, numbering gaps).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app import db
from app.config import ROOT, settings
from app.translit import devanagari_ratio, to_iast

from .segmenter import segment, yoga_candidates

log = logging.getLogger("ingest")


@dataclass
class PageText:
    page: int
    text: str
    method: str          # pdf_text | ocr
    confidence: float | None


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ocr_page(pdf: Path, page: int, lang: str, dpi: int = 300) -> tuple[str, float | None]:
    import pytesseract  # type: ignore
    from PIL import Image, ImageOps, ImageStat  # type: ignore

    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "p"
        subprocess.run(["pdftoppm", "-r", str(dpi), "-gray", "-png", "-f", str(page), "-l", str(page), str(pdf), str(out)],
                       check=True, capture_output=True)
        img_path = next(Path(td).glob("p*.png"))
        img = Image.open(img_path).convert("L")
        if ImageStat.Stat(img).mean[0] < 110:  # light text on dark background → invert
            img = ImageOps.invert(img)
        data = pytesseract.image_to_data(img, lang=lang, config="--psm 4", output_type=pytesseract.Output.DICT)
        confs = [float(c) for c, t in zip(data["conf"], data["text"]) if str(t).strip() and float(c) >= 0]
        text = pytesseract.image_to_string(img, lang=lang, config="--psm 4")
        return text, (sum(confs) / len(confs) / 100) if confs else None


def clean_lines(text: str, min_ratio: float = 0.75) -> str:
    """Keep only lines that are mostly Devanagari (drops English headers, page furniture, OCR noise)."""
    keep = []
    for line in text.splitlines():
        t = line.strip()
        if len(t) >= 3 and devanagari_ratio(t) >= min_ratio:
            keep.append(t)
    return "\n".join(keep)


def pick_ocr_lang(requested: str) -> str:
    try:
        import pytesseract  # type: ignore

        have = set(pytesseract.get_languages(config=""))
    except Exception:
        return requested
    langs = [l for l in requested.split("+") if l in have]
    if not langs:
        log.warning("None of the OCR languages %s are installed; using 'hin' if present", requested)
        return "hin" if "hin" in have else "eng"
    return "+".join(langs)


def extract_pages(pdf: Path, pages: list[int], ocr: str, lang: str, min_dev_ratio: float = 0.3) -> list[PageText]:
    import pdfplumber  # type: ignore

    out: list[PageText] = []
    lang = pick_ocr_lang(lang)
    with pdfplumber.open(str(pdf)) as doc:
        n_pages = len(doc.pages)
        for pno in pages:
            if pno < 1 or pno > n_pages:
                continue
            text = ""
            if ocr != "always":
                text = doc.pages[pno - 1].extract_text() or ""
            needs_ocr = ocr == "always" or (ocr == "auto" and (len(text.strip()) < 40 or devanagari_ratio(text) < min_dev_ratio))
            if needs_ocr and ocr != "never":
                try:
                    t, conf = ocr_page(pdf, pno, lang)
                    out.append(PageText(pno, clean_lines(t), "ocr", conf))
                    continue
                except Exception as e:
                    log.warning("OCR failed on page %s (%s); keeping text layer", pno, e)
            out.append(PageText(pno, clean_lines(text), "pdf_text", None))
            if pno % 25 == 0:
                log.info("…page %s", pno)
    return out


def page_list(section: dict[str, Any]) -> list[int]:
    return list(range(int(section["start_page"]), int(section["end_page"]) + 1))


def run(pdf: Path, cfg: dict[str, Any], ocr: str = "auto", lang: str = "san+hin", dry_run: bool = False,
        export: Path | None = None) -> dict[str, Any]:
    text_meta = dict(cfg["text"])
    text_meta.update(source_file=pdf.name, source_sha256=sha256(pdf))
    prefix = cfg.get("id_prefix", text_meta["id"])
    report: dict[str, Any] = {"pdf": pdf.name, "sha256": text_meta["source_sha256"], "sections": []}
    curated: dict[str, Any] = {"texts": [text_meta], "passages": [], "diseases": [], "yogas": []}
    candidates: list[tuple[str, str]] = []
    disease_links: list[tuple[str, str, str]] = []

    for section in cfg["sections"]:
        pages = extract_pages(pdf, page_list(section), ocr, lang)
        method_by_page = {p.page: (p.method, p.confidence) for p in pages}
        page_to_adhyaya, titles = None, {}
        if section.get("adhyayas"):
            page_to_adhyaya = {}
            for a in section["adhyayas"]:
                for pg in range(int(a["start_page"]), int(a["end_page"]) + 1):
                    page_to_adhyaya[pg] = int(a["number"])
                if a.get("title"):
                    titles[int(a["number"])] = a["title"]
        seg = segment([(p.page, p.text) for p in pages], start_adhyaya=int(section.get("start_adhyaya", 1)),
                      auto_adhyaya=cfg.get("auto_adhyaya", True), page_to_adhyaya=page_to_adhyaya, titles=titles,
                      max_verse=int(cfg.get("max_verse", 400)))
        disease_map = {int(k): v for k, v in (section.get("disease_map") or {}).items()}
        for v in seg.verses:
            pid = f"{prefix}.{section['sthana_code']}.{v.adhyaya}.{v.start}" + (f"-{v.end}" if v.end != v.start else "")
            method, conf = method_by_page.get(v.page, ("pdf_text", None))
            curated["passages"].append({
                "id": pid, "text_id": text_meta["id"], "sthana": section["sthana"], "sthana_sa": section.get("sthana_sa"),
                "adhyaya": v.adhyaya, "adhyaya_title": v.adhyaya_title, "shloka_start": v.start, "shloka_end": v.end,
                "sanskrit": v.sanskrit, "hindi": v.hindi or None, "english": None, "interpretation": None,
                "page": v.page, "extraction_method": method, "ocr_confidence": conf,
                "verification_status": "unverified", "notes": "; ".join(v.notes) or None,
            })
            for c in yoga_candidates(v.sanskrit):
                candidates.append((pid, c))
            if v.adhyaya in disease_map:
                dm = disease_map[v.adhyaya]
                disease_links.append((dm["disease_id"], pid, dm.get("section", "other")))
        report["sections"].append({
            "sthana": section["sthana"], "pages": len(pages),
            "ocr_pages": sum(1 for p in pages if p.method == "ocr"),
            "verses": len(seg.verses), "adhyayas": sorted({v.adhyaya for v in seg.verses}),
            "titles": seg.adhyaya_titles, "warnings": seg.warnings,
        })

    report["total_verses"] = len(curated["passages"])
    report["yoga_candidates"] = len(candidates)
    if export:
        export.parent.mkdir(parents=True, exist_ok=True)
        export.write_text(json.dumps(curated, ensure_ascii=False, indent=1), encoding="utf-8")
        report["exported"] = str(export)
    if dry_run:
        return report

    from .import_curated import import_data

    conn = db.connect()
    db.init_db(conn)
    import_data(curated, conn)
    for did, pid, sec in disease_links:
        if conn.execute("SELECT 1 FROM diseases WHERE id = ?", (did,)).fetchone():
            conn.execute("INSERT OR IGNORE INTO disease_passages (disease_id, passage_id, section) VALUES (?,?,?)", (did, pid, sec))
        else:
            report.setdefault("warnings", []).append(f"disease_map refers to unknown disease '{did}'")
    for pid, surface in candidates:
        conn.execute("INSERT INTO candidate_mentions (passage_id, kind, surface) VALUES (?, 'yoga', ?)", (pid, surface))
    conn.commit()
    report["written_to"] = str(settings.db_path)
    return report


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pdf", type=Path, required=True)
    ap.add_argument("--config", type=Path, required=True, help="book config JSON (see ingest/books/)")
    ap.add_argument("--ocr", choices=["auto", "always", "never"], default="auto")
    ap.add_argument("--lang", default="san+hin", help="Tesseract languages (san needs tesseract-ocr-san)")
    ap.add_argument("--dry-run", action="store_true", help="do not write to the database")
    ap.add_argument("--export", type=Path, help="also write curated-format JSON here for expert review")
    args = ap.parse_args(argv)
    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    export = args.export or ROOT / "data" / "ingested" / f"{cfg.get('id_prefix', cfg['text']['id'])}.json"
    report = run(args.pdf, cfg, ocr=args.ocr, lang=args.lang, dry_run=args.dry_run, export=export)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not args.dry_run:
        print("\nNext: python -m ingest.build_index   (refresh the vector index), then restart the server.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
