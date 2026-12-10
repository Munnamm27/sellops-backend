from datetime import datetime
from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, StringConstraints

from api.v1.common import PageMeta, Text
from api.v1.facebook_page.schema import PageId

SenderId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


class HandoffCreate(BaseModel):
    page_id: PageId
    sender_id: SenderId
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    last_message: Text = None


class HandoffPage(BaseModel):
    page_id: str
    name: str


class HandoffRead(BaseModel):
    uuid: str
    page: HandoffPage
    sender_id: str
    reason: str
    last_message: Optional[str]
    status: Literal["open", "resolved"]
    created_at: datetime
    resolved_at: Optional[datetime]
    resolved_by: Optional[str]


class HandoffList(BaseModel):
    items: List[HandoffRead]
    meta: PageMeta
