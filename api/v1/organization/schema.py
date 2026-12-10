from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr

from api.v1.common import Name, PageMeta
from api.v1.user.schema import UserFields


class OrganizationCreate(BaseModel):
    name: Name
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    owner: UserFields


class OrganizationSelfUpdate(BaseModel):
    name: Optional[Name] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    logo_url: Optional[str] = None


class OrganizationUpdate(OrganizationSelfUpdate):
    # only the platform superadmin can switch an organization off
    is_active: Optional[bool] = None


class OrganizationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    uuid: str
    name: str
    email: Optional[str]
    phone: Optional[str]
    address: Optional[str]
    logo_url: Optional[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class OrganizationPage(BaseModel):
    items: List[OrganizationRead]
    meta: PageMeta
