from typing import List, Optional

from pydantic import BaseModel, ConfigDict

from api.v1.common import Name


class RoleCreate(BaseModel):
    name: Name
    description: Optional[str] = None
    permissions: List[str] = []


class RoleUpdate(BaseModel):
    name: Optional[Name] = None
    description: Optional[str] = None


class RolePermissionsUpdate(BaseModel):
    # replaces the role's whole permission list
    permissions: List[str]


class RoleRead(BaseModel):
    uuid: str
    name: str
    description: Optional[str]
    is_system: bool
    permissions: List[str]


class PermissionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    module: str
    description: str
