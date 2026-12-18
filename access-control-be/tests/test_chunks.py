import json

import pytest

from app.catalog import DatasetError, current, load_chunks, load_documents
from app.services import secure_retrieval

USERS = current().users
DOCUMENTS = current().documents


def _write(path, rows):
    path.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")


def test_no_chunks_file_means_markdown_only(tmp_path):
    assert load_chunks(tmp_path / "missing.jsonl") == {}
    assert not any(document["pages"] for document in DOCUMENTS)


def test_chunks_replace_markdown_text_and_keep_manifest_metadata(tmp_path):
    chunks = tmp_path / "chunks.jsonl"
    _write(chunks, [
        # Metadata inside a chunk line must be ignored: the manifest decides access.
        {"document_id": "nova_finance_bonus_plan", "page": 2, "classification": "public",
         "text": "Ngân sách thưởng Finance năm 2026 là 1,2 tỷ đồng."},
        {"document_id": "nova_finance_bonus_plan", "page": 1, "text": "Trang bìa kế hoạch."},
        {"document_id": "unknown_doc", "page": 1, "text": "ignored"},
    ])
    documents = load_documents(chunks)
    plan = next(item for item in documents if item["document_id"] == "nova_finance_bonus_plan")
    assert plan["pages"] and [page["page"] for page in plan["passages"]] == [1, 2]
    assert plan["classification"] == "confidential"
    assert "unknown_doc" not in {item["document_id"] for item in documents}
    handbook = next(item for item in documents if item["document_id"] == "nova_company_handbook")
    assert not handbook["pages"] and "Nova" in handbook["text"]


def test_answer_cites_best_page(tmp_path):
    chunks = tmp_path / "chunks.jsonl"
    _write(chunks, [
        {"document_id": "nova_finance_bonus_plan", "page": 1, "text": "Trang bìa kế hoạch."},
        {"document_id": "nova_finance_bonus_plan", "page": 2, "text": "Ngân sách thưởng Finance năm 2026 là 1,2 tỷ đồng."},
    ])
    documents = load_documents(chunks)
    answer, sources, candidates, _ = secure_retrieval(USERS["mai.finance.manager"], "Ngân sách thưởng Finance 2026", documents)
    plan = next(item for item in candidates if item.document_id == "nova_finance_bonus_plan")
    assert plan.page == 2 and "1,2 tỷ" in plan.excerpt
    assert "nova_finance_bonus_plan" in sources and "1,2 tỷ" in answer

    _, _, candidates, _ = secure_retrieval(USERS["an.finance"], "Ngân sách thưởng Finance 2026", documents)
    denied = next(item for item in candidates if item.document_id == "nova_finance_bonus_plan")
    assert denied.decision == "denied" and denied.page is None and denied.excerpt is None


def test_bad_chunk_line_is_reported(tmp_path):
    chunks = tmp_path / "chunks.jsonl"
    chunks.write_text('{"document_id": "x"}\n', encoding="utf-8")
    with pytest.raises(DatasetError, match="chunks.jsonl:1"):
        load_chunks(chunks)


def test_ingest_script_output_is_searchable(tmp_path):
    fitz = pytest.importorskip("fitz")
    from scripts import ingest_pdfs

    pdf_dir = tmp_path / "pdfs"
    pdf_dir.mkdir()
    with fitz.open() as pdf:
        pdf.new_page().insert_text((72, 72), "Cover page")
        pdf.new_page().insert_text((72, 72), "Finance bonus budget 2026: 1.2 billion VND")
        pdf.save(pdf_dir / "nova_finance_bonus_plan.pdf")

    out = tmp_path / "chunks.jsonl"
    assert ingest_pdfs.main(["--pdf-dir", str(pdf_dir), "--out", str(out)]) == 0
    documents = load_documents(out)
    _, sources, candidates, _ = secure_retrieval(USERS["mai.finance.manager"], "finance bonus budget", documents)
    plan = next(item for item in candidates if item.document_id == "nova_finance_bonus_plan")
    assert plan.page == 2 and "1.2 billion" in plan.excerpt
    assert sources[0] == "nova_finance_bonus_plan"
