from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from . import config
from .auth import authenticated_user, bearer_token, current_user, encode_token
from .catalog import current
from .database import engine
from .passwords import verify_password
from .ratelimit import RateLimiter
from .repositories import document_count, latest_audits, save_audit
from .schemas import (
    AskRequest,
    AskResponse,
    AuditEvent,
    AuthOptions,
    HealthResponse,
    LoginRequest,
    LoginResponse,
    PasswordLoginRequest,
    User,
)
from .services import secure_retrieval, unreadable_count

router = APIRouter()
limiter = RateLimiter(window_seconds=60)
_BAD_LOGIN = "Sai tài khoản hoặc mật khẩu"


def _client(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _limit(key: str, per_minute: int) -> None:
    wait = limiter.hit(key, per_minute)
    if wait:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Quá nhiều yêu cầu, thử lại sau ít phút",
                            headers={"Retry-After": str(wait)})


def _require_demo_login() -> None:
    if not config.DEMO_LOGIN_ENABLED:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Demo login đang tắt")


def _sees_denied(user: User) -> bool:
    return config.SHOW_DENIED_DOCUMENTS or "tenant_admin" in user.roles


def _login_response(user: User) -> LoginResponse:
    return LoginResponse(token=encode_token(user), expires_in=config.TOKEN_TTL_MINUTES * 60, user=user)


@router.get("/health", response_model=HealthResponse)
def health():
    return HealthResponse(status="ok", documents=document_count(), users=len(current().users), database=engine.dialect.name)


@router.get("/auth/options", response_model=AuthOptions)
def auth_options():
    return AuthOptions(demo_login=config.DEMO_LOGIN_ENABLED, password_login=bool(current().password_hashes))


@router.get("/users", response_model=list[User], dependencies=[Depends(_require_demo_login)])
def users():
    snapshot = current()
    # Users with a password can only sign in with it, so they are not offered for demo login.
    return [user for user_id, user in snapshot.users.items() if user_id not in snapshot.password_hashes]


@router.post("/auth/demo-login", response_model=LoginResponse, dependencies=[Depends(_require_demo_login)])
def demo_login(body: LoginRequest, request: Request):
    _limit(f"login:{_client(request)}", config.LOGIN_RATE_LIMIT_PER_MINUTE)
    snapshot = current()
    user = snapshot.users.get(body.user_id)
    if not user or body.user_id in snapshot.password_hashes:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy demo user")
    return _login_response(user)


@router.post("/auth/login", response_model=LoginResponse)
def password_login(body: PasswordLoginRequest, request: Request):
    _limit(f"login:{_client(request)}", config.LOGIN_RATE_LIMIT_PER_MINUTE)
    _limit(f"login-user:{body.user_id}", config.LOGIN_RATE_LIMIT_PER_MINUTE)
    snapshot = current()
    password_hash = snapshot.password_hashes.get(body.user_id)
    if not verify_password(body.password, password_hash) or body.user_id not in snapshot.users:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, _BAD_LOGIN)
    return _login_response(snapshot.users[body.user_id])


@router.post("/ask", response_model=AskResponse)
def ask(body: AskRequest, token: str | None = Depends(bearer_token)):
    user = authenticated_user(token or body.token)
    _limit(f"ask:{user.user_id}", config.ASK_RATE_LIMIT_PER_MINUTE)
    documents = current().documents
    sees_denied = _sees_denied(user)
    answer, sources, candidates, event = secure_retrieval(user, body.question, documents, hide_denied=not sees_denied)
    save_audit(event)
    if sees_denied:
        denied_count = len(event.denied_document_ids)
    else:
        # The audit log keeps the blocked ids; this user only learns a count that is the same for
        # every question.
        denied_count = unreadable_count(user, documents)
        event = event.model_copy(update={"denied_document_ids": []})
    return AskResponse(user=user, answer=answer, sources=sources, candidates=candidates,
                       denied_count=denied_count, audit_event=event)


@router.get("/audit", response_model=list[AuditEvent])
def audit(user: User = Depends(current_user), limit: int = Query(30, ge=1, le=config.AUDIT_LIMIT_MAX)):
    events = latest_audits(user, limit)
    if not _sees_denied(user):
        events = [event.model_copy(update={"denied_document_ids": []}) for event in events]
    return events
