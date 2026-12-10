from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime
from sqlmodel import Field

from core.base_model import BaseTable, unique_active


class RefreshToken(BaseTable, table=True):
    __tablename__ = "refresh_tokens"
    __table_args__ = (unique_active("uq_refresh_tokens_hash_active", "token_hash"),)

    user_id: int = Field(foreign_key="users.id", index=True)
    token_hash: str
    expires_at: datetime = Field(sa_type=DateTime(timezone=True))
    user_agent: Optional[str] = None
    ip: Optional[str] = None
