import hmac
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlmodel import Session

import modules.auth.crud as crud
import modules.facebook_page.crud as facebook_page_crud
from api.v1.auth.schema import (
    ChangePasswordRequest,
    LoginRequest,
    MeRead,
    RefreshRequest,
    TokenResponse,
)
from api.v1.facebook_page.schema import BotTokenRequest
from core.config import settings
from core.database import get_session
from modules.auth.dependencies import get_current_user
from modules.user.models import User

auth_router = APIRouter(prefix="/auth", tags=["Auth"])


@auth_router.post("/login", response_model=TokenResponse)
def login(data: LoginRequest, request: Request, session: Session = Depends(get_session)):
    return crud.login(
        session=session,
        identifier=data.identifier,
        password=data.password,
        user_agent=request.headers.get("user-agent"),
        ip=request.client.host if request.client else None,
    )


@auth_router.post("/refresh", response_model=TokenResponse)
def refresh(data: RefreshRequest, request: Request, session: Session = Depends(get_session)):
    return crud.refresh(
        session=session,
        refresh_token=data.refresh_token,
        user_agent=request.headers.get("user-agent"),
        ip=request.client.host if request.client else None,
    )


@auth_router.post("/logout")
def logout(data: RefreshRequest, session: Session = Depends(get_session)):
    return crud.logout(session, data.refresh_token)


@auth_router.get("/me", response_model=MeRead)
def me(session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    return crud.get_me(session, current_user)


@auth_router.post("/change-password")
def change_password(
    data: ChangePasswordRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    return crud.change_password(session, current_user, data.old_password, data.new_password)


@auth_router.post("/bot-token")
def bot_token(
    data: BotTokenRequest,
    secret: Optional[str] = Header(None, alias="X-Bot-Secret"),
    session: Session = Depends(get_session),
):
    """For the AI agent: a short-lived access token for the bot user of the page's organization."""
    expected = settings.bot_service_secret
    if not expected or not secret or not hmac.compare_digest(secret, expected):
        raise HTTPException(status_code=401, detail="Unknown caller")
    return facebook_page_crud.bot_token(session, data.page_id)
