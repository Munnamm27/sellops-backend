from fastapi import APIRouter, Depends, Request
from sqlmodel import Session

import modules.auth.crud as crud
from api.v1.auth.schema import (
    ChangePasswordRequest,
    LoginRequest,
    MeRead,
    RefreshRequest,
    TokenResponse,
)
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
