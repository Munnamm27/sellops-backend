from typing import Optional

from core.base_model import BaseTable


class Organization(BaseTable, table=True):
    __tablename__ = "organizations"

    name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    logo_url: Optional[str] = None
    is_active: bool = True
