"""
Authentication routes and helpers for Rumbo — JSON API.

Routes: POST /auth/register, POST /auth/login, POST /auth/logout, GET /auth/me
"""
from __future__ import annotations

import os
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, EmailStr, ValidationError, field_validator
from slowapi import Limiter
from slowapi.util import get_remote_address

from src.core import storage

SECRET_KEY: str = os.environ.get("RUMBO_SECRET_KEY") or secrets.token_hex(32)

ALGORITHM = "HS256"
COOKIE_NAME = "access_token"
_COOKIE_SECURE: bool = os.environ.get("RUMBO_COOKIE_SECURE", "true").lower() != "false"

_pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")
limiter = Limiter(key_func=get_remote_address)

_SUBSTACK_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,38}$")
_INVALID_MSG = "Invalid email or password."


# ── Password helpers ───────────────────────────────────────────────────────────

def hash_password(password: str) -> str:
    result: str = _pwd_ctx.hash(password)
    return result


def verify_password(plain: str, hashed: str) -> bool:
    result: bool = _pwd_ctx.verify(plain, hashed)
    return result


# ── JWT helpers ────────────────────────────────────────────────────────────────

def create_access_token(user_id: int, email: str, expires_delta: timedelta) -> str:
    expire = datetime.now(UTC) + expires_delta
    jti = secrets.token_hex(16)
    payload: dict[str, Any] = {"sub": str(user_id), "email": email, "exp": expire, "jti": jti}
    token: str = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
    return token


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        payload: dict[str, Any] = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        return None


# ── FastAPI dependency ─────────────────────────────────────────────────────────

async def get_current_user(request: Request, response: Response) -> dict[str, Any]:
    """Read JWT cookie → verify → check denylist → fetch user. Raises 401 if not authenticated.
    Refreshes the cookie when less than 4 hours remain, implementing a sliding session."""
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    jti = payload.get("jti")
    if jti and storage.is_token_revoked(jti):
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token payload")
    user = storage.get_user_by_id(user_id)
    if not user or not user.get("is_active"):
        raise HTTPException(status_code=401, detail="User not found or inactive")

    # Sliding session: refresh cookie when less than 4 hours remain
    exp = payload.get("exp", 0)
    remaining = exp - datetime.now(UTC).timestamp()
    if remaining < 4 * 3600:
        new_token = create_access_token(user_id, str(user["email"]), timedelta(hours=8))
        _set_auth_cookie(response, new_token, 60 * 60 * 8)

    return _safe_user(user)


# ── Pydantic schemas ───────────────────────────────────────────────────────────

class RegisterBody(BaseModel):
    name: str
    email: EmailStr
    password: str
    substack_handle: str | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name is required.")
        if len(v) > 100:
            raise ValueError("Name must be 100 characters or fewer.")
        return v

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        if len(v) < 15:
            raise ValueError("Password must be at least 15 characters.")
        return v

    @field_validator("substack_handle")
    @classmethod
    def validate_substack_handle(cls, v: str | None) -> str | None:
        if v is None or v.strip() == "":
            return None
        v = v.strip().lower()
        if not _SUBSTACK_RE.match(v):
            raise ValueError(
                "Substack handle may only contain lowercase letters, numbers, and hyphens."
            )
        return v


class LoginBody(BaseModel):
    email: str
    password: str
    remember_me: bool = False


# ── Cookie helper ──────────────────────────────────────────────────────────────

def _set_auth_cookie(response: Response, token: str, max_age: int) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=max_age,
        httponly=True,
        secure=_COOKIE_SECURE,
        samesite="lax",
        path="/",
    )


def _safe_user(user: dict[str, Any]) -> dict[str, Any]:
    return {"id": user["id"], "name": user.get("name"), "email": user["email"]}


# ── Auth router ────────────────────────────────────────────────────────────────

auth_router = APIRouter(prefix="/auth")


@auth_router.post("/register", status_code=201)
@limiter.limit("5/minute")
async def register(request: Request, body: RegisterBody) -> JSONResponse:
    try:
        form = RegisterBody.model_validate(body.model_dump())
    except ValidationError as exc:
        first_msg = exc.errors()[0]["msg"].replace("Value error, ", "")
        raise HTTPException(status_code=422, detail=first_msg)

    hashed = hash_password(form.password)
    user_id = storage.create_user(
        name=form.name,
        email=str(form.email),
        hashed_password=hashed,
        substack_handle=form.substack_handle,
    )
    if user_id is None:
        raise HTTPException(status_code=409, detail="Email already registered.")

    token = create_access_token(user_id, str(form.email), timedelta(hours=8))
    user = storage.get_user_by_id(user_id)
    resp = JSONResponse({"user": _safe_user(user)}, status_code=201)
    _set_auth_cookie(resp, token, 60 * 60 * 8)
    return resp


@auth_router.post("/login")
@limiter.limit("5/minute")
async def login(request: Request, body: LoginBody) -> JSONResponse:
    normalised = body.email.strip().lower()
    user = storage.get_user_by_email(normalised)
    hashed = user.get("hashed_password") if user else None

    # Always run bcrypt to equalise response time regardless of whether the
    # email exists — prevents timing-based user enumeration.
    if hashed:
        valid = verify_password(body.password, str(hashed))
    else:
        _pwd_ctx.dummy_verify()
        valid = False

    if not user or not valid or not user.get("is_active"):
        raise HTTPException(status_code=401, detail=_INVALID_MSG)

    max_age = 60 * 60 * 24 * 30 if body.remember_me else 60 * 60 * 8
    token = create_access_token(int(user["id"]), str(user["email"]), timedelta(seconds=max_age))
    resp = JSONResponse({"user": _safe_user(user)})
    _set_auth_cookie(resp, token, max_age)
    return resp


@auth_router.post("/logout")
async def logout(request: Request) -> JSONResponse:
    token = request.cookies.get(COOKIE_NAME)
    if token:
        payload = decode_access_token(token)
        if payload:
            jti = payload.get("jti")
            exp = payload.get("exp")
            if jti and exp:
                expires_at = datetime.fromtimestamp(int(exp), tz=UTC).strftime("%Y-%m-%dT%H:%M:%S+00:00")
                storage.revoke_token(jti, expires_at)
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(key=COOKIE_NAME, path="/")
    return resp


@auth_router.get("/me")
async def me(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    return {"user": _safe_user(current_user)}
