from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .catalog import current
from .config import JWT_ALGORITHM, JWT_SECRET, TOKEN_TTL_MINUTES
from .schemas import User

_bearer = HTTPBearer(auto_error=False)
_INVALID = "Token không hợp lệ hoặc đã hết hạn"


def encode_token(user: User) -> str:
    now = datetime.now(UTC)
    claims = {"sub": user.user_id, "tid": user.tenant_id, "iat": now, "exp": now + timedelta(minutes=TOKEN_TTL_MINUTES)}
    return jwt.encode(claims, JWT_SECRET, algorithm=JWT_ALGORITHM)


def authenticated_user(token: str | None) -> User:
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Thiếu token", headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM], options={"require": ["exp", "sub"]})
        user = current().users[payload["sub"]]
    except (jwt.PyJWTError, KeyError) as error:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, _INVALID, headers={"WWW-Authenticate": "Bearer"}) from error
    # A token minted for one tenant must not be replayed after the user moves to another one.
    if payload.get("tid", user.tenant_id) != user.tenant_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, _INVALID, headers={"WWW-Authenticate": "Bearer"})
    return user


def bearer_token(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> str | None:
    return credentials.credentials if credentials else None


def current_user(token: str | None = Depends(bearer_token)) -> User:
    return authenticated_user(token)
