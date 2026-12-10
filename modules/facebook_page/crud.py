import secrets

from fastapi import HTTPException
from sqlmodel import Session

from core.security import create_access_token
from core.soft_delete import select_active, soft_delete
from modules.auth.crud import can_sign_in
from modules.facebook_page.models import FacebookPage
from modules.organization.models import Organization
from modules.role import crud as role_crud
from modules.role.models import Role
from modules.user import crud as user_crud
from modules.user.models import User

BOT_ROLE = "Page Bot"
# what the AI agent may do: read the catalogue and orders, and take orders. Never approve money.
BOT_PERMISSIONS = {
    "organization.view",
    "category.view",
    "product.view",
    "stock.view",
    "order.view",
    "order.create",
}


def list_pages(session: Session, organization_id: int):
    return session.exec(
        select_active(FacebookPage)
        .where(FacebookPage.organization_id == organization_id)
        .order_by(FacebookPage.id)
    ).all()


def connect_page(session: Session, actor: User, page_id: str, name: str) -> FacebookPage:
    if session.exec(select_active(FacebookPage).where(FacebookPage.page_id == page_id)).first():
        raise HTTPException(status_code=409, detail="This page is already connected")
    ensure_bot_user(session, actor.organization_id, actor.id)
    page = FacebookPage(organization_id=actor.organization_id, page_id=page_id, name=name)
    session.add(page)
    session.commit()
    session.refresh(page)
    return page


def disconnect_page(session: Session, actor: User, page_uuid: str) -> dict:
    page = session.exec(
        select_active(FacebookPage).where(
            FacebookPage.uuid == page_uuid, FacebookPage.organization_id == actor.organization_id
        )
    ).first()
    if not page:
        raise HTTPException(status_code=404, detail="Page not found")
    soft_delete(session, page)
    session.commit()
    return {"message": "Page disconnected"}


def ensure_bot_user(session: Session, organization_id: int, created_by: int) -> User:
    """The organization's one bot user, with the Page Bot role.
    Made when the first page is connected. Does not commit."""
    bot = session.exec(
        select_active(User).where(User.organization_id == organization_id, User.is_bot)
    ).first()
    if bot:
        return bot

    role = session.exec(
        select_active(Role).where(Role.organization_id == organization_id, Role.name == BOT_ROLE)
    ).first()
    if not role:
        role = Role(
            organization_id=organization_id,
            name=BOT_ROLE,
            description="The AI agent that answers Facebook Messenger",
        )
        session.add(role)
        session.flush()
        role_crud._set_permissions(session, role, BOT_PERMISSIONS)

    organization = session.get(Organization, organization_id)
    bot = user_crud.add_user(
        session,
        organization_id=organization_id,
        role_id=role.id,
        name=BOT_ROLE,
        email=f"page-bot-{organization.uuid}@bot.sellops.local",
        # nobody ever learns it: the bot signs in only through bot_token
        password=secrets.token_urlsafe(32),
        created_by=created_by,
    )
    bot.is_bot = True
    session.add(bot)
    session.flush()
    return bot


def bot_token(session: Session, page_id: str) -> dict:
    """An access token for the bot user of the organization that owns this page."""
    page = session.exec(
        select_active(FacebookPage).where(FacebookPage.page_id == page_id, FacebookPage.is_active)
    ).first()
    bot = page and session.exec(
        select_active(User).where(User.organization_id == page.organization_id, User.is_bot)
    ).first()
    if not page or not can_sign_in(bot):
        raise HTTPException(status_code=404, detail="No active page with this id")
    return {"access_token": create_access_token(bot.uuid), "token_type": "bearer"}
