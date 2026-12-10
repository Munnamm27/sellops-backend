from sqlmodel import Field

from core.base_model import BaseTable, unique_active


class FacebookPage(BaseTable, table=True):
    """A Facebook page whose Messenger chats the AI agent answers for this organization."""

    __tablename__ = "facebook_pages"
    # a page can belong to only one organization at a time
    __table_args__ = (unique_active("uq_facebook_pages_page_active", "page_id"),)

    organization_id: int = Field(foreign_key="organizations.id", index=True)
    page_id: str  # Facebook's numeric page id, as text
    name: str
    is_active: bool = True
