from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session

from core.database import get_session
from core.security import decode_access_token
from core.soft_delete import select_active
from modules.auth.crud import can_sign_in
from modules.role import crud as role_crud
from modules.role.catalogue import ALL_PERMISSIONS
from modules.user.models import User

_bearer = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
    session: Session = Depends(get_session),
) -> User:
    user_uuid = decode_access_token(credentials.credentials)
    user = (
        session.exec(select_active(User).where(User.uuid == user_uuid)).first() if user_uuid else None
    )
    if not can_sign_in(user):
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return user


def require_permission(code: str):
    """For endpoints that act inside the caller's own organization."""
    assert code in ALL_PERMISSIONS, f"Unknown permission: {code}"

    def check(
        current_user: User = Depends(get_current_user),
        session: Session = Depends(get_session),
    ) -> User:
        if current_user.organization_id is None:
            raise HTTPException(status_code=403, detail="Only organization users can do this")
        if code not in role_crud.get_user_permissions(session, current_user):
            raise HTTPException(status_code=403, detail=f"Missing permission: {code}")
        return current_user

    return check


def require_superadmin(current_user: User = Depends(get_current_user)) -> User:
    if not current_user.is_superadmin:
        raise HTTPException(status_code=403, detail="Superadmin only")
    return current_user
