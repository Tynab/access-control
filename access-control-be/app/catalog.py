"""Load the demo users and document manifest from DATASET_DIR at startup."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from .config import CHUNKS_PATH, DATASET_DIR
from .schemas import User

logger = logging.getLogger("access_control")

_REQUIRED_DOCUMENT_FIELDS = ("document_id", "tenant_id", "department", "classification")


class DatasetError(RuntimeError):
    """The dataset folder is missing or malformed."""


def _read_json(name: str):
    path = DATASET_DIR / name
    try:
        with path.open(encoding="utf-8") as source:
            return json.load(source)
    except FileNotFoundError as error:
        raise DatasetError(f"Không tìm thấy {path}. Kiểm tra DATASET_DIR (hiện là {DATASET_DIR}).") from error
    except json.JSONDecodeError as error:
        raise DatasetError(f"{path} không phải JSON hợp lệ: {error}") from error


def _document_text(item: dict) -> str:
    root = DATASET_DIR.resolve()
    path = (root / item["path"]).resolve()
    if not path.is_relative_to(root):
        raise DatasetError(f"Đường dẫn tài liệu nằm ngoài DATASET_DIR: {item['path']}")
    try:
        return path.read_text(encoding="utf-8").replace("#", " ").replace("\n", " ").strip()
    except FileNotFoundError as error:
        raise DatasetError(f"Thiếu file tài liệu {path} (document_id={item['document_id']}).") from error


def _load_document(item: dict, pages: list[dict] | None = None) -> dict:
    missing = [field for field in _REQUIRED_DOCUMENT_FIELDS if not item.get(field)]
    if not pages and not item.get("path"):
        missing.append("path")
    if missing:
        raise DatasetError(f"Manifest thiếu trường {', '.join(missing)}: {item}")
    # A document ingested from PDF is read page by page; its .md file is then optional.
    text = " ".join(page["text"] for page in pages) if pages else _document_text(item)
    return {
        "allowed_roles": [],
        "allowed_users": [],
        **item,
        "text": text,
        "search_text": text.lower(),
        "title": item.get("title") or item["document_id"].replace("_", " ").title(),
        **({"pages": pages} if pages else {}),
    }


def load_chunks(path: Path) -> dict[str, list[dict]]:
    """Read page chunks from scripts/ingest_pdfs.py, grouped by document_id and sorted by page.

    Only the document_id, page and text of each line are used. Access-control metadata always
    comes from the manifest, so an outdated chunks file cannot widen anyone's access.
    """
    if not path.is_file():
        return {}
    pages: dict[str, list[dict]] = {}
    with path.open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
                document_id, page, text = str(item["document_id"]), int(item["page"]), str(item["text"]).strip()
            except (json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
                raise DatasetError(f"{path}:{line_number} không phải chunk hợp lệ: {error}") from error
            if text:
                pages.setdefault(document_id, []).append({"page": page, "text": text, "search_text": text.lower()})
    for items in pages.values():
        items.sort(key=lambda item: item["page"])
    return pages


def load_users() -> dict[str, User]:
    return {item["user_id"]: User(**item) for item in _read_json("users.json")}


def load_documents(chunks_path: Path | None = None) -> list[dict]:
    path = CHUNKS_PATH if chunks_path is None else chunks_path
    chunks = load_chunks(path)
    manifest = _read_json("document_manifest.json")
    documents = [_load_document(item, chunks.get(str(item.get("document_id")))) for item in manifest]
    ids = [item["document_id"] for item in documents]
    duplicates = sorted({document_id for document_id in ids if ids.count(document_id) > 1})
    if duplicates:
        raise DatasetError(f"document_id bị trùng: {', '.join(duplicates)}")
    unknown = sorted(set(chunks) - set(ids))
    if unknown:
        logger.warning("Bỏ qua chunk của tài liệu không có trong manifest: %s", ", ".join(unknown))
    if chunks:
        logger.info("Đọc %d tài liệu theo trang từ %s", len(set(chunks) & set(ids)), path)
    return documents


USERS = load_users()
DOCUMENTS = load_documents()
