from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .config import MAX_QUESTION_LENGTH


class User(BaseModel):
    user_id: str
    display_name: str
    tenant_id: str
    department: str
    roles: list[str]


class LoginRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=120)


class PasswordLoginRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=1024)


class AuthOptions(BaseModel):
    demo_login: bool
    password_login: bool


class LoginResponse(BaseModel):
    token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: User


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_LENGTH)
    # Deprecated: send "Authorization: Bearer <token>" instead. Kept so older clients keep working.
    token: str | None = None

    @field_validator("question")
    @classmethod
    def question_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Câu hỏi không được để trống")
        return value


class Candidate(BaseModel):
    document_id: str
    title: str
    # Score and excerpt are only returned for allowed documents: for denied ones they would let a
    # caller probe the content of a document they cannot read.
    score: float | None = None
    decision: Literal["allowed", "denied"]
    reason: str
    classification: str
    department: str
    excerpt: str | None = None
    # PDF page the excerpt comes from, when the document was ingested from a PDF.
    page: int | None = None


class AuditEvent(BaseModel):
    timestamp: str
    user_id: str
    tenant_id: str
    question: str
    allowed_document_ids: list[str]
    denied_document_ids: list[str]


class AskResponse(BaseModel):
    user: User
    answer: str
    sources: list[str]
    candidates: list[Candidate]
    # Blocked documents listed for this question. When SHOW_DENIED_DOCUMENTS hides them, this is
    # instead how many documents of the tenant the user may not read, which does not depend on the
    # question (so it cannot be used to probe a document's content).
    denied_count: int
    audit_event: AuditEvent


class HealthResponse(BaseModel):
    status: str
    documents: int
    users: int
    database: str
