from sqlalchemy import Text
from sqlmodel import Field

from core.base_model import BaseTable


class Faq(BaseTable, table=True):
    """A question customers often ask, with the shop's answer. The AI agent answers from these."""

    __tablename__ = "faqs"

    organization_id: int = Field(foreign_key="organizations.id", index=True)
    question: str
    answer: str = Field(sa_type=Text)
