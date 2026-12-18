"""Load the users, document manifest and optional PDF page chunks from disk.

The data is read once at startup and reloaded when one of the files changes, so editing the
manifest, a document or users.json does not need an API restart. If a reload fails (for example a
half-saved JSON file), the API keeps serving the last good data and logs the error.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from . import config
from .passwords import is_valid_hash
from .policy import CLASSIFICATIONS
from .retrieval import normalize, tokens
from .schemas import User

logger = logging.getLogger("access_control")

_REQUIRED_DOCUMENT_FIELDS = ("document_id", "tenant_id", "department", "classification")


class DatasetError(RuntimeError):
    """The dataset folder is missing or malformed."""


@dataclass(frozen=True)
class Snapshot:
    users: dict[str, User]
    documents: list[dict]
    # Kept apart from User so a hash can never end up in an API response.
    password_hashes: dict[str, str] = field(default_factory=dict)
    files: tuple[Path, ...] = ()


def _read_json(path: Path):
    try:
        with path.open(encoding="utf-8") as source:
            return json.load(source)
    except FileNotFoundError as error:
        raise DatasetError(f"Không tìm thấy {path}. Kiểm tra DATASET_DIR (hiện là {path.parent}).") from error
    except json.JSONDecodeError as error:
        raise DatasetError(f"{path} không phải JSON hợp lệ: {error}") from error


def _passage(text: str, page: int | None) -> dict:
    text = normalize(text, casefold=False)
    return {"page": page, "text": text, "counts": Counter(tokens(text))}


def _document_path(dataset_dir: Path, item: dict) -> Path:
    root = dataset_dir.resolve()
    path = (root / item["path"]).resolve()
    if not path.is_relative_to(root):
        raise DatasetError(f"Đường dẫn tài liệu nằm ngoài DATASET_DIR: {item['path']}")
    return path


def _document_text(path: Path, document_id: str) -> str:
    try:
        return path.read_text(encoding="utf-8").replace("#", " ").replace("\n", " ").strip()
    except FileNotFoundError as error:
        raise DatasetError(f"Thiếu file tài liệu {path} (document_id={document_id}).") from error


def _string_list(item: dict, name: str) -> list[str]:
    value = item.get(name, [])
    if not isinstance(value, list) or not all(isinstance(entry, str) for entry in value):
        raise DatasetError(f"{name} của {item.get('document_id')} phải là danh sách chuỗi")
    return value


def _load_document(dataset_dir: Path, item: dict, pages: list[dict] | None, files: list[Path]) -> dict:
    missing = [name for name in _REQUIRED_DOCUMENT_FIELDS if not item.get(name)]
    if not pages and not item.get("path"):
        missing.append("path")
    if missing:
        raise DatasetError(f"Manifest thiếu trường {', '.join(missing)}: {item}")
    if item["classification"] not in CLASSIFICATIONS:
        raise DatasetError(
            f"classification '{item['classification']}' của {item['document_id']} không hợp lệ; "
            f"chỉ nhận {', '.join(CLASSIFICATIONS)}"
        )
    if pages:
        passages = pages  # A document ingested from PDF is read page by page; its .md file is optional.
    else:
        path = _document_path(dataset_dir, item)
        files.append(path)
        passages = [_passage(_document_text(path, item["document_id"]), None)]
    title = normalize(item.get("title") or item["document_id"].replace("_", " ").title(), casefold=False)
    return {
        **item,
        "allowed_roles": _string_list(item, "allowed_roles"),
        "allowed_users": _string_list(item, "allowed_users"),
        "title": title,
        "title_terms": frozenset(tokens(title)),
        "text": " ".join(passage["text"] for passage in passages),
        "passages": passages,
        "pages": bool(pages),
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
                pages.setdefault(document_id, []).append(_passage(text, page))
    for items in pages.values():
        items.sort(key=lambda item: item["page"])
    return pages


def load_users(dataset_dir: Path | None = None) -> tuple[dict[str, User], dict[str, str]]:
    path = (dataset_dir or config.DATASET_DIR) / "users.json"
    users: dict[str, User] = {}
    hashes: dict[str, str] = {}
    for item in _read_json(path):
        item = dict(item)
        password_hash = item.pop("password_hash", None)
        user = User(**item)
        if user.user_id in users:
            raise DatasetError(f"user_id bị trùng trong {path}: {user.user_id}")
        if password_hash is not None:
            if not isinstance(password_hash, str) or not is_valid_hash(password_hash):
                raise DatasetError(f"password_hash của {user.user_id} không hợp lệ; tạo bằng scripts/hash_password.py")
            hashes[user.user_id] = password_hash
        users[user.user_id] = user
    return users, hashes


def load_documents(chunks_path: Path | None = None, dataset_dir: Path | None = None,
                   files: list[Path] | None = None) -> list[dict]:
    dataset_dir = dataset_dir or config.DATASET_DIR
    path = config.CHUNKS_PATH if chunks_path is None else chunks_path
    files = [] if files is None else files
    chunks = load_chunks(path)
    manifest = _read_json(dataset_dir / "document_manifest.json")
    documents = [_load_document(dataset_dir, item, chunks.get(str(item.get("document_id"))), files) for item in manifest]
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


def load_snapshot() -> Snapshot:
    dataset_dir = config.DATASET_DIR
    files = [dataset_dir / "users.json", dataset_dir / "document_manifest.json", config.CHUNKS_PATH]
    users, hashes = load_users(dataset_dir)
    documents = load_documents(config.CHUNKS_PATH, dataset_dir, files)
    return Snapshot(users=users, documents=documents, password_hashes=hashes, files=tuple(files))


def _signature(files: tuple[Path, ...]) -> tuple:
    signature = []
    for path in files:
        try:
            stat = path.stat()
            signature.append((str(path), stat.st_mtime_ns, stat.st_size))
        except FileNotFoundError:
            signature.append((str(path), None, None))
    return tuple(signature)


class Catalog:
    """Holds the current snapshot and reloads it when a source file changes."""

    def __init__(self, loader: Callable[[], Snapshot] = load_snapshot):
        self._loader = loader
        self._lock = threading.Lock()
        self._listeners: list[Callable[[Snapshot], None]] = []
        self._snapshot = loader()
        self._signature = _signature(self._snapshot.files)
        self._checked_at = time.monotonic()

    def on_reload(self, listener: Callable[[Snapshot], None]) -> None:
        self._listeners.append(listener)

    def get(self) -> Snapshot:
        if time.monotonic() - self._checked_at >= config.CATALOG_CHECK_SECONDS:
            self.refresh()
        return self._snapshot

    def refresh(self, force: bool = False) -> bool:
        """Reload when a file changed (or always with ``force``). Returns True if data was reloaded."""
        with self._lock:
            self._checked_at = time.monotonic()
            signature = _signature(self._snapshot.files)
            if not force and signature == self._signature:
                return False
            try:
                snapshot = self._loader()
            except (DatasetError, ValueError) as error:
                logger.error("Không nạp lại được dữ liệu, giữ bản cũ: %s", error)
                self._signature = signature  # do not retry until the files change again
                return False
            self._snapshot, self._signature = snapshot, _signature(snapshot.files)
        logger.info("Đã nạp lại dữ liệu: %d user, %d tài liệu", len(snapshot.users), len(snapshot.documents))
        for listener in self._listeners:
            try:
                listener(snapshot)
            except Exception:  # a failing listener must not break the request that noticed the change
                logger.exception("Lỗi khi xử lý dữ liệu vừa nạp lại")
        return True


CATALOG = Catalog()


def current() -> Snapshot:
    return CATALOG.get()
