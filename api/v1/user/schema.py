from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, model_validator

from api.v1.common import Name, NamedRef, PageMeta, Password, Phone


class UserFields(BaseModel):
    name: Name
    email: Optional[EmailStr] = None
    phone: Optional[Phone] = None
    password: Password

    @model_validator(mode="after")
    def email_or_phone(self):
        if not self.email and not self.phone:
            raise ValueError("Give an email or a phone number")
        return self


class UserCreate(UserFields):
    role_uuid: str


class UserUpdate(BaseModel):
    name: Optional[Name] = None
    email: Optional[EmailStr] = None
    phone: Optional[Phone] = None
    password: Optional[Password] = None
    role_uuid: Optional[str] = None
    is_active: Optional[bool] = None


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    uuid: str
    name: str
    email: Optional[str]
    phone: Optional[str]
    is_active: bool
    role: Optional[NamedRef]
    last_login_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class UserPage(BaseModel):
    items: List[UserRead]
    meta: PageMeta
