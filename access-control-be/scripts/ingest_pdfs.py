"""Extract the department PDFs into JSONL chunks while preserving manifest metadata.

Usage: python scripts/ingest_pdfs.py --pdf-dir /path/to/pdfs
"""
import argparse
import json
from pathlib import Path
import fitz

ROOT = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser(description="Extract optional PDFs matching the bundled document manifest")
parser.add_argument("--pdf-dir", type=Path, required=True, help="Directory containing <document_id>.pdf files")
args = parser.parse_args()
manifest = json.loads((ROOT / "sample_data" / "document_manifest.json").read_text(encoding="utf-8"))
missing = [doc["document_id"] for doc in manifest if not (args.pdf_dir / f"{doc['document_id']}.pdf").is_file()]
if missing:
    parser.error("Missing PDF files for: " + ", ".join(missing))
out = ROOT / "data" / "chunks.jsonl"
out.parent.mkdir(exist_ok=True)
with out.open("w", encoding="utf-8") as stream:
    for doc in manifest:
        pdf = args.pdf_dir / f"{doc['document_id']}.pdf"
        for page_number, page in enumerate(fitz.open(pdf), start=1):
            text = page.get_text("text").strip()
            if text:
                stream.write(json.dumps({**doc, "page": page_number, "text": text}, ensure_ascii=False) + "\n")
print(f"Wrote {out}")
