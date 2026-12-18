from fastapi import APIRouter, Depends, HTTPException, Query, status

from . import config
from .auth import authenticated_user, bearer_token, current_user, encode_token
from .catalog import DOCUMENTS, USERS
from .database import engine
from .repositories import document_count, latest_audits, save_audit
from .schemas import AskRequest, AskResponse, AuditEvent, HealthResponse, LoginRequest, LoginResponse, User
from .services import secure_retrieval

router = APIRouter()


def _require_demo_login() -> None:
    if not config.DEMO_LOGIN_ENABLED:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Demo login đang tắt")


@router.get("/health", response_model=HealthResponse)
def health():
    return HealthResponse(status="ok", documents=document_count(), users=len(USERS), database=engine.dialect.name)


@router.get("/users", response_model=list[User], dependencies=[Depends(_require_demo_login)])
def users():
    return list(USERS.values())


@router.post("/auth/demo-login", response_model=LoginResponse, dependencies=[Depends(_require_demo_login)])
def login(request: LoginRequest):
    user = USERS.get(request.user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy demo user")
    return LoginResponse(token=encode_token(user), expires_in=config.TOKEN_TTL_MINUTES * 60, user=user)


@router.post("/ask", response_model=AskResponse)
def ask(request: AskRequest, token: str | None = Depends(bearer_token)):
    user = authenticated_user(token or request.token)
    hide_denied = not config.SHOW_DENIED_DOCUMENTS and "tenant_admin" not in user.roles
    answer, sources, candidates, event = secure_retrieval(user, request.question, DOCUMENTS, hide_denied=hide_denied)
    save_audit(event)
    denied_count = len(event.denied_document_ids)
    if hide_denied:
        # The audit log keeps the blocked ids; this user only learns how many there were.
        event = event.model_copy(update={"denied_document_ids": []})
    return AskResponse(user=user, answer=answer, sources=sources, candidates=candidates,
                       denied_count=denied_count, audit_event=event)


@router.get("/audit", response_model=list[AuditEvent])
def audit(user: User = Depends(current_user), limit: int = Query(30, ge=1, le=config.AUDIT_LIMIT_MAX)):
    events = latest_audits(user, limit)
    if not config.SHOW_DENIED_DOCUMENTS and "tenant_admin" not in user.roles:
        events = [event.model_copy(update={"denied_document_ids": []}) for event in events]
    return events
