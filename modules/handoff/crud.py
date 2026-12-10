from typing import Optional

from fastapi import HTTPException
from sqlmodel import Session

from core.base_model import utcnow
from core.pagination import paginate
from core.soft_delete import select_active
from modules.facebook_page.models import FacebookPage
from modules.handoff.models import Handoff
from modules.user.models import User


def list_handoffs(
    session: Session,
    organization_id: int,
    page: int,
    limit: int,
    status: str = "open",
    page_id: Optional[str] = None,
    sender_id: Optional[str] = None,
) -> dict:
    statement = (
        select_active(Handoff)
        .join(FacebookPage, FacebookPage.id == Handoff.facebook_page_id)
        .where(Handoff.organization_id == organization_id)
    )
    if status == "open":
        statement = statement.where(Handoff.resolved_at.is_(None))
    elif status == "resolved":
        statement = statement.where(Handoff.resolved_at.is_not(None))
    if page_id:
        statement = statement.where(FacebookPage.page_id == page_id)
    if sender_id:
        statement = statement.where(Handoff.sender_id == sender_id)
    result = paginate(session, statement.order_by(Handoff.id.desc()), page, limit)
    result["items"] = [details(session, h) for h in result["items"]]
    return result


def open_handoff(
    session: Session,
    actor: User,
    page_id: str,
    sender_id: str,
    reason: str,
    last_message: Optional[str],
) -> dict:
    """Opens a handoff, or returns the one already open for this customer."""
    page = session.exec(
        select_active(FacebookPage).where(
            FacebookPage.page_id == page_id, FacebookPage.organization_id == actor.organization_id
        )
    ).first()
    if not page:
        raise HTTPException(status_code=404, detail="Page not found")
    handoff = session.exec(
        select_active(Handoff).where(
            Handoff.facebook_page_id == page.id,
            Handoff.sender_id == sender_id,
            Handoff.resolved_at.is_(None),
        )
    ).first()
    if not handoff:
        handoff = Handoff(
            organization_id=actor.organization_id,
            facebook_page_id=page.id,
            sender_id=sender_id,
            reason=reason,
            last_message=last_message,
        )
        session.add(handoff)
        session.commit()
        session.refresh(handoff)
    return details(session, handoff)


def resolve_handoff(session: Session, actor: User, handoff_uuid: str) -> dict:
    handoff = session.exec(
        select_active(Handoff)
        .where(Handoff.uuid == handoff_uuid, Handoff.organization_id == actor.organization_id)
        .with_for_update()
    ).first()
    if not handoff:
        raise HTTPException(status_code=404, detail="Handoff not found")
    if handoff.resolved_at is None:
        handoff.resolved_at = utcnow()
        handoff.resolved_by = actor.id
        session.add(handoff)
        session.commit()
        session.refresh(handoff)
    return details(session, handoff)


def details(session: Session, handoff: Handoff) -> dict:
    page = session.get(FacebookPage, handoff.facebook_page_id)
    resolver = session.get(User, handoff.resolved_by) if handoff.resolved_by else None
    return {
        **handoff.model_dump(),
        "page": {"page_id": page.page_id, "name": page.name},
        "status": "open" if handoff.resolved_at is None else "resolved",
        "resolved_by": resolver.name if resolver else None,
    }
