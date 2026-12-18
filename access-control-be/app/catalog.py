"""Load the demo users and document manifest from DATASET_DIR at startup."""

from __future__ import annotations

import json
from pathlib import Path

from .config import DATASET_DIR
from .schemas import User

_REQUIRED_DOCUMENT_FIELDS = ("document_id", "path", "tenant_id", "department", "classification")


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


def _load_document(item: dict) -> dict:
    missing = [field for field in _REQUIRED_DOCUMENT_FIELDS if not item.get(field)]
    if missing:
        raise DatasetError(f"Manifest thiếu trường {', '.join(missing)}: {item}")
    text = _document_text(item)
    return {
        "allowed_roles": [],
        "allowed_users": [],
        **item,
        "text": text,
        "search_text": text.lower(),
        "title": item.get("title") or item["document_id"].replace("_", " ").title(),
    }


def load_users() -> dict[str, User]:
    return {item["user_id"]: User(**item) for item in _read_json("users.json")}


def load_documents() -> list[dict]:
    documents = [_load_document(item) for item in _read_json("document_manifest.json")]
    ids = [item["document_id"] for item in documents]
    duplicates = sorted({document_id for document_id in ids if ids.count(document_id) > 1})
    if duplicates:
        raise DatasetError(f"document_id bị trùng: {', '.join(duplicates)}")
    return documents


USERS = load_users()
DOCUMENTS = load_documents()
