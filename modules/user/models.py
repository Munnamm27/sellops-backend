from datetime import datetime
from typing import Optional

from sqlalchemy import CheckConstraint, DateTime
from sqlmodel import Field, Relationship

from core.base_model import BaseTable, unique_active
from modules.organization.models import Organization
from modules.role.models import Role


class User(BaseTable, table=True):
    __tablename__ = "users"
    __table_args__ = (
        unique_active("uq_users_email_active", "email"),
        unique_active("uq_users_phone_active", "phone"),
        CheckConstraint("email IS NOT NULL OR phone IS NOT NULL", name="ck_users_email_or_phone"),
        CheckConstraint(
            "is_superadmin OR (organization_id IS NOT NULL AND role_id IS NOT NULL)",
            name="ck_users_org_and_role",
        ),
    )

    # both empty only for the platform superadmin
    organization_id: Optional[int] = Field(default=None, foreign_key="organizations.id", index=True)
    role_id: Optional[int] = Field(default=None, foreign_key="roles.id", index=True)

    name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    hashed_password: str
    is_superadmin: bool = False
    is_bot: bool = False  # the AI agent; signs in only through /auth/bot-token
    is_active: bool = True
    last_login_at: Optional[datetime] = Field(default=None, sa_type=DateTime(timezone=True))
    created_by: Optional[int] = Field(default=None, foreign_key="users.id")

    organization: Optional[Organization] = Relationship()
    role: Optional[Role] = Relationship()
