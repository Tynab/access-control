import json
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from app import config
from app.catalog import Catalog, DatasetError, load_documents, load_users
from app.database import AuditRow, DocumentRow, SessionLocal
from app.passwords import hash_password, is_valid_hash, verify_password
from app.ratelimit import RateLimiter
from app.repositories import purge_old_audits, sync_documents

SAMPLE = Path(config.BACKEND_DIR / "sample_data")


@pytest.fixture()
def dataset(tmp_path, monkeypatch):
    target = tmp_path / "dataset"
    shutil.copytree(SAMPLE, target)
    monkeypatch.setattr(config, "DATASET_DIR", target)
    monkeypatch.setattr(config, "CHUNKS_PATH", tmp_path / "none.jsonl")
    monkeypatch.setattr(config, "CATALOG_CHECK_SECONDS", 0)
    return target


def _manifest(dataset):
    return json.loads((dataset / "document_manifest.json").read_text(encoding="utf-8"))


def _write_manifest(dataset, items):
    (dataset / "document_manifest.json").write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")


def test_classification_typo_is_rejected(dataset):
    items = _manifest(dataset)
    items[0]["classification"] = "Public"
    _write_manifest(dataset, items)
    with pytest.raises(DatasetError, match="classification 'Public'"):
        load_documents(dataset_dir=dataset)


def test_catalog_reloads_changed_files_and_keeps_last_good_data(dataset):
    catalog = Catalog()
    seen = []
    catalog.on_reload(seen.append)
    assert len(catalog.get().documents) == 7

    _write_manifest(dataset, _manifest(dataset)[:5])
    assert len(catalog.get().documents) == 5 and len(seen) == 1

    (dataset / "document_manifest.json").write_text("{ half saved", encoding="utf-8")
    assert len(catalog.get().documents) == 5  # the broken file is logged and ignored

    document = dataset / "documents" / "nova_company_handbook.md"
    _write_manifest(dataset, _manifest_from_sample())
    document.write_text("# Sổ tay mới\\n\\nNội dung đã sửa", encoding="utf-8")
    handbook = next(d for d in catalog.get().documents if d["document_id"] == "nova_company_handbook")
    assert "Nội dung đã sửa" in handbook["text"]


def _manifest_from_sample():
    return json.loads((SAMPLE / "document_manifest.json").read_text(encoding="utf-8"))


def test_password_hash_is_validated_and_never_part_of_user(dataset):
    users = json.loads((dataset / "users.json").read_text(encoding="utf-8"))
    users[0]["password_hash"] = hash_password("a long enough password", iterations=100_000)
    (dataset / "users.json").write_text(json.dumps(users), encoding="utf-8")
    loaded, hashes = load_users(dataset)
    assert set(hashes) == {users[0]["user_id"]}
    assert "password_hash" not in loaded[users[0]["user_id"]].model_dump()

    users[0]["password_hash"] = "plaintext"
    (dataset / "users.json").write_text(json.dumps(users), encoding="utf-8")
    with pytest.raises(DatasetError, match="password_hash"):
        load_users(dataset)


def test_passwords():
    encoded = hash_password("s3cret password", iterations=100_000)
    assert is_valid_hash(encoded) and encoded.startswith("pbkdf2_sha256$100000$")
    assert verify_password("s3cret password", encoded)
    assert not verify_password("wrong", encoded)
    assert not verify_password("s3cret password", None)
    assert not is_valid_hash(hash_password("weak", iterations=1_000))


def test_rate_limiter_window():
    now = [0.0]
    limiter = RateLimiter(window_seconds=60, clock=lambda: now[0])
    assert [limiter.hit("k", 2) for _ in range(3)] == [0, 0, 60]
    now[0] = 61
    assert limiter.hit("k", 2) == 0
    assert limiter.hit("k", 0) == 0  # 0 turns the limit off


def test_sync_removes_documents_dropped_from_the_manifest(client):
    sync_documents([{"document_id": "temp_doc", "title": "T", "tenant_id": "nova", "department": "x",
                     "classification": "public"}])
    with SessionLocal() as session:
        assert session.scalars(select(DocumentRow.document_id)).all() == ["temp_doc"]
    from app.catalog import current
    sync_documents(current().documents)
    assert client.get("/health").json()["documents"] == 7


def test_old_audit_rows_are_purged(client, monkeypatch):
    monkeypatch.setattr(config, "AUDIT_RETENTION_DAYS", 30)
    with SessionLocal() as session:
        session.add(AuditRow(timestamp=datetime.now(UTC) - timedelta(days=31), user_id="old", tenant_id="nova",
                             question="old", allowed_document_ids=[], denied_document_ids=[]))
        session.commit()
    assert purge_old_audits(force=True) >= 1
    with SessionLocal() as session:
        assert session.scalars(select(AuditRow).where(AuditRow.user_id == "old")).first() is None
