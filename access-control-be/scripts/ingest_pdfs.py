"""Extract PDFs that match the document manifest into JSONL chunks (one line per page).

When data/chunks.jsonl exists (or CHUNKS_PATH points to a file), the API searches these pages
instead of the .md files, cites the page number, and falls back to the .md file for any document
without a PDF. Access-control metadata is always taken from the manifest. A running API picks up
the new file by itself within a few seconds.

Usage (from access-control-be/):
    pip install -r requirements-dev.txt
    python scripts/ingest_pdfs.py --pdf-dir /path/to/pdfs
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DATASET = Path(os.getenv("DATASET_DIR") or BACKEND_DIR / "sample_data")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pdf-dir", type=Path, required=True, help="Folder holding <document_id>.pdf files")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_DATASET / "document_manifest.json")
    parser.add_argument("--out", type=Path, default=BACKEND_DIR / "data" / "chunks.jsonl")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    import fitz  # PyMuPDF, imported here so --help works without it.

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    found = [doc for doc in manifest if (args.pdf_dir / f"{doc['document_id']}.pdf").is_file()]
    missing = [doc["document_id"] for doc in manifest if doc not in found]
    if not found:
        raise SystemExit(f"No <document_id>.pdf files from the manifest were found in {args.pdf_dir}")
    if missing:
        print("No PDF for (the API keeps using their .md text): " + ", ".join(missing))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    pages = 0
    with args.out.open("w", encoding="utf-8") as stream:
        for doc in found:
            with fitz.open(args.pdf_dir / f"{doc['document_id']}.pdf") as pdf:
                for page_number, page in enumerate(pdf, start=1):
                    text = page.get_text("text").strip()
                    if text:
                        stream.write(json.dumps({**doc, "page": page_number, "text": text}, ensure_ascii=False) + "\n")
                        pages += 1
    print(f"Wrote {pages} page chunks to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
