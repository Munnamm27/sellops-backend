from typing import Optional

from sqlmodel import Field

from core.base_model import BaseTable, unique_active


class Role(BaseTable, table=True):
    __tablename__ = "roles"
    __table_args__ = (unique_active("uq_roles_org_name_active", "organization_id", "name"),)

    organization_id: int = Field(foreign_key="organizations.id", index=True)
    name: str
    description: Optional[str] = None
    is_system: bool = False  # the Owner role: cannot be edited or deleted


class Permission(BaseTable, table=True):
    __tablename__ = "permissions"
    __table_args__ = (unique_active("uq_permissions_code_active", "code"),)

    code: str
    module: str
    description: str


class RolePermission(BaseTable, table=True):
    __tablename__ = "role_permissions"
    __table_args__ = (unique_active("uq_role_permissions_active", "role_id", "permission_id"),)

    role_id: int = Field(foreign_key="roles.id", index=True)
    permission_id: int = Field(foreign_key="permissions.id", index=True)
