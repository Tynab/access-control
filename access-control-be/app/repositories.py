from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select

from .database import AuditRow, Base, DocumentRow, SessionLocal, engine
from .schemas import AuditEvent, User


def initialize_database(documents: list[dict]) -> None:
    """Create tables and sync the document catalog (insert new rows, update changed ones)."""
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        for item in documents:
            session.merge(DocumentRow(
                document_id=item["document_id"], title=item["title"], tenant_id=item["tenant_id"],
                department=item["department"], classification=item["classification"],
                allowed_roles=item.get("allowed_roles", []), allowed_users=item.get("allowed_users", []),
            ))
        session.commit()


def document_count() -> int:
    with SessionLocal() as session:
        return session.scalar(select(func.count()).select_from(DocumentRow)) or 0


def save_audit(event: AuditEvent) -> None:
    with SessionLocal() as session:
        session.add(AuditRow(timestamp=datetime.fromisoformat(event.timestamp), user_id=event.user_id,
                             tenant_id=event.tenant_id, question=event.question,
                             allowed_document_ids=event.allowed_document_ids,
                             denied_document_ids=event.denied_document_ids))
        session.commit()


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
