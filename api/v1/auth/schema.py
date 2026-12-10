from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    identifier: str = Field(description="Email or phone")
    password: str = Field(max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class NamedRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    uuid: str
    name: str


class MeRead(BaseModel):
    uuid: str
    name: str
    email: Optional[str]
    phone: Optional[str]
    is_superadmin: bool
    organization: Optional[NamedRef]
    role: Optional[NamedRef]
    permissions: List[str]
