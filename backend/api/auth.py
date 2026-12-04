from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..schemas import LoginRequest, TokenResponse, UserCreate, UserOut
from ..security import Admin, CurrentUser, authenticate, create_access_token, hash_password, login_rate_limiter

router = APIRouter(tags=["auth"])
logger = logging.getLogger("kumbhrakshak.auth")

DB = Annotated[Session, Depends(get_db)]


@router.post("/api/auth/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request, db: DB) -> TokenResponse:
    login_rate_limiter.check(request)
    user = authenticate(db, body.username, body.password)
    if user is None:
        logger.warning("Failed login for username=%r", body.username)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
    token, expires_in = create_access_token(user)
    logger.info("User %s logged in", user.username)
    return TokenResponse(access_token=token, expires_in=expires_in, user=UserOut.model_validate(user))


@router.get("/api/auth/me", response_model=UserOut)
def me(user: CurrentUser) -> User:
    return user


@router.get("/api/users", response_model=list[UserOut])
def list_users(_: Admin, db: DB) -> list[User]:
    return list(db.scalars(select(User).order_by(User.username)))


@router.post("/api/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, admin: Admin, db: DB) -> User:
    if db.scalar(select(User).where(User.username == body.username)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")
    user = User(
        username=body.username,
        full_name=body.full_name,
        password_hash=hash_password(body.password),
        role=body.role,
    )
    db.add(user)
    db.commit()
    logger.info("Admin %s created user %s (%s)", admin.username, user.username, user.role)
    return user
