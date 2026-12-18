from datetime import UTC, datetime

from .config import ANSWER_SOURCE_LIMIT, CANDIDATE_LIMIT
from .policy import decide
from .retrieval import excerpt, rank, title_matches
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
    """Authorize, then rank, then answer.

    Access is decided before any content is read:
    - documents of other tenants are dropped and never shown or counted;
    - only documents the user may read are searched, so whether a blocked document is listed can
      never depend on its content (which would let a user probe it one word at a time);
    - a blocked document is listed only when the question names its title.
    With ``hide_denied`` the blocked documents are left out of the candidates; the audit event
    still lists them.
    """
    tenant_documents = [document for document in documents if document["tenant_id"] == user.tenant_id]
    permitted, denied = [], []
    for document in tenant_documents:
        allowed, reason = decide(user, document)
        (permitted if allowed else denied).append((document, reason))

    ranked = rank(question, [document for document, _ in permitted])
    reasons = {document["document_id"]: reason for document, reason in permitted}
    blocked = sorted(
        ((document, reason) for document, reason in denied if title_matches(question, document)),
        key=lambda item: item[0]["title"],
    )

    context = ranked[:answer_source_limit]
    candidates = [
        Candidate(
            document_id=document["document_id"],
            title=document["title"],
            score=value,
            decision="allowed",
            reason=reasons[document["document_id"]],
            classification=document["classification"],
            department=document["department"],
            excerpt=excerpt(passage["text"]),
            page=passage.get("page"),
        )
        for document, value, passage in ranked[:candidate_limit]
    ]
    if not hide_denied:
        candidates += [
            Candidate(
                document_id=document["document_id"],
                title=document["title"],
                decision="denied",
                reason=reason,
                classification=document["classification"],
                department=document["department"],
            )
            for document, reason in blocked[:candidate_limit]
        ]

    answer = " ".join(excerpt(passage["text"]) for _, _, passage in context) if context else NO_SOURCE_ANSWER
    sources = [document["document_id"] for document, _, _ in context]
    # The audit records every decision behind this answer, not only what fitted on screen.
    event = AuditEvent(
        timestamp=datetime.now(UTC).isoformat(),
        user_id=user.user_id,
        tenant_id=user.tenant_id,
        question=question,
        allowed_document_ids=[document["document_id"] for document, _, _ in ranked],
        denied_document_ids=[document["document_id"] for document, _ in blocked],
    )
    return answer, sources, candidates, event


def unreadable_count(user: User, documents: list[dict]) -> int:
    """How many documents of the user's tenant they may not read. Does not depend on the question."""
    return sum(
        1 for document in documents
        if document["tenant_id"] == user.tenant_id and not decide(user, document)[0]
    )
