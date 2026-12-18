from __future__ import annotations

import threading
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select

from . import config
from .database import AuditRow, Base, DocumentRow, SessionLocal, engine
from .schemas import AuditEvent, User

REDACTED_QUESTION = "[không lưu]"
_PURGE_INTERVAL_SECONDS = 3600
_purge_lock = threading.Lock()
_last_purge = 0.0


def sync_documents(documents: list[dict]) -> None:
    """Make the documents table match the catalog: insert new rows, update changed ones and delete
    rows whose document was removed from the manifest."""
    ids = [item["document_id"] for item in documents]
    with SessionLocal() as session:
        for item in documents:
            session.merge(DocumentRow(
                document_id=item["document_id"], title=item["title"], tenant_id=item["tenant_id"],
                department=item["department"], classification=item["classification"],
                allowed_roles=item.get("allowed_roles", []), allowed_users=item.get("allowed_users", []),
            ))
        session.execute(delete(DocumentRow).where(DocumentRow.document_id.not_in(ids)))
        session.commit()


def initialize_database(documents: list[dict]) -> None:
    Base.metadata.create_all(engine)
    sync_documents(documents)
    purge_old_audits(force=True)


def document_count() -> int:
    with SessionLocal() as session:
        return session.scalar(select(func.count()).select_from(DocumentRow)) or 0


def purge_old_audits(*, force: bool = False) -> int:
    """Delete audit rows older than AUDIT_RETENTION_DAYS (at most once an hour unless forced)."""
    global _last_purge
    if config.AUDIT_RETENTION_DAYS <= 0:
        return 0
    with _purge_lock:
        if not force and time.monotonic() - _last_purge < _PURGE_INTERVAL_SECONDS:
            return 0
        _last_purge = time.monotonic()
    cutoff = datetime.now(UTC) - timedelta(days=config.AUDIT_RETENTION_DAYS)
    with SessionLocal() as session:
        result = session.execute(delete(AuditRow).where(AuditRow.timestamp < cutoff))
        session.commit()
        return result.rowcount or 0


def save_audit(event: AuditEvent) -> None:
    question = event.question if config.AUDIT_STORE_QUESTIONS else REDACTED_QUESTION
    with SessionLocal() as session:
        session.add(AuditRow(timestamp=datetime.fromisoformat(event.timestamp), user_id=event.user_id,
                             tenant_id=event.tenant_id, question=question,
                             allowed_document_ids=event.allowed_document_ids,
                             denied_document_ids=event.denied_document_ids))
        session.commit()
    purge_old_audits()


def _as_utc(value: datetime) -> datetime:
    # SQLite drops the timezone; every timestamp is written in UTC.
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def latest_audits(viewer: User, limit: int = 30) -> list[AuditEvent]:
    """Newest audit events the viewer may see: the whole tenant for tenant admins, otherwise their own."""
    query = select(AuditRow).where(AuditRow.tenant_id == viewer.tenant_id)
    if "tenant_admin" not in viewer.roles:
        query = query.where(AuditRow.user_id == viewer.user_id)
    with SessionLocal() as session:
        rows = session.scalars(query.order_by(AuditRow.timestamp.desc(), AuditRow.id.desc()).limit(limit)).all()
    return [AuditEvent(timestamp=_as_utc(row.timestamp).isoformat(), user_id=row.user_id, tenant_id=row.tenant_id,
                       question=row.question, allowed_document_ids=row.allowed_document_ids,
                       denied_document_ids=row.denied_document_ids) for row in rows]
