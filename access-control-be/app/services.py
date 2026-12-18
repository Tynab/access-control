from datetime import UTC, datetime

from .config import ANSWER_SOURCE_LIMIT, CANDIDATE_LIMIT
from .policy import decide
from .retrieval import best_passage, excerpt, rank
from .schemas import AuditEvent, Candidate, User

NO_SOURCE_ANSWER = "Không tìm thấy nguồn mà tài khoản hiện tại được phép truy cập."


def secure_retrieval(
    user: User,
    question: str,
    documents: list[dict],
    *,
    candidate_limit: int = CANDIDATE_LIMIT,
    answer_source_limit: int = ANSWER_SOURCE_LIMIT,
    hide_denied: bool = False,
) -> tuple[str, list[str], list[Candidate], AuditEvent]:
    """Rank, authorize and answer. With ``hide_denied`` the blocked documents are left out of the
    returned candidates (the audit event still lists them)."""
    # Tenant isolation happens before ranking: documents of other tenants are never scored,
    # never shown and never counted, so their titles and existence cannot leak.
    tenant_documents = [document for document in documents if document["tenant_id"] == user.tenant_id]

    decisions = []
    for document, value in rank(question, tenant_documents):
        permitted, reason = decide(user, document)
        decisions.append((document, value, permitted, reason))

    # Answer from the best permitted documents, even if denied documents rank above them.
    context = [(document, value) for document, value, permitted, _ in decisions if permitted][:answer_source_limit]
    context_ids = {document["document_id"] for document, _ in context}

    shown = decisions[:candidate_limit]
    shown_ids = {document["document_id"] for document, *_ in shown}
    shown += [item for item in decisions if item[0]["document_id"] in context_ids - shown_ids]

    # The best matching page of each permitted document; never computed for denied ones.
    passage = {
        document["document_id"]: best_passage(question, document)[0]
        for document, _, permitted, _ in shown
        if permitted
    }

    candidates = [
        Candidate(
            document_id=document["document_id"],
            title=document["title"],
            score=value if permitted else None,
            decision="allowed" if permitted else "denied",
            reason=reason,
            classification=document["classification"],
            department=document["department"],
            excerpt=excerpt(passage[document["document_id"]]["text"]) if permitted else None,
            page=passage[document["document_id"]].get("page") if permitted else None,
        )
        for document, value, permitted, reason in shown
    ]

    answer = (
        " ".join(excerpt(passage[document["document_id"]]["text"]) for document, _ in context)
        if context else NO_SOURCE_ANSWER
    )
    sources = [document["document_id"] for document, _ in context]
    event = AuditEvent(
        timestamp=datetime.now(UTC).isoformat(),
        user_id=user.user_id,
        tenant_id=user.tenant_id,
        question=question,
        allowed_document_ids=[item.document_id for item in candidates if item.decision == "allowed"],
        denied_document_ids=[item.document_id for item in candidates if item.decision == "denied"],
    )
    if hide_denied:
        candidates = [item for item in candidates if item.decision == "allowed"]
    return answer, sources, candidates, event
