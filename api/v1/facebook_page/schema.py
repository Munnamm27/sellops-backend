from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from api.v1.common import Name

PageId = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{5,30}$")]


class PageCreate(BaseModel):
    page_id: PageId
    name: Name


class PageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    uuid: str
    page_id: str
    name: str
    is_active: bool
    created_at: datetime


class BotTokenRequest(BaseModel):
    page_id: PageId
