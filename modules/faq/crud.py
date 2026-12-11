from fastapi import HTTPException
from sqlmodel import Session, func, select

from core.soft_delete import select_active, soft_delete
from modules.faq.models import Faq
from modules.user.models import User

# every FAQ goes to the AI agent in each FAQ answer; more would make that slow and costly
MAX_FAQS = 100


def list_faqs(session: Session, organization_id: int):
    return session.exec(select_active(Faq).where(Faq.organization_id == organization_id).order_by(Faq.id)).all()


def _get(session: Session, actor: User, faq_uuid: str) -> Faq:
    faq = session.exec(select_active(Faq).where(Faq.uuid == faq_uuid, Faq.organization_id == actor.organization_id)).first()
    if not faq:
        raise HTTPException(status_code=404, detail="FAQ not found")
    return faq


def add_faq(session: Session, actor: User, question: str, answer: str) -> Faq:
    count = session.exec(
        select(func.count()).select_from(Faq).where(Faq.organization_id == actor.organization_id, Faq.deleted_at.is_(None))
    ).one()
    if count >= MAX_FAQS:
        raise HTTPException(status_code=409, detail=f"A shop can have up to {MAX_FAQS} FAQs. Delete or merge some first.")
    faq = Faq(organization_id=actor.organization_id, question=question, answer=answer)
    session.add(faq)
    session.commit()
    session.refresh(faq)
    return faq


def update_faq(session: Session, actor: User, faq_uuid: str, question: str, answer: str) -> Faq:
    faq = _get(session, actor, faq_uuid)
    faq.question, faq.answer = question, answer
    session.add(faq)
    session.commit()
    session.refresh(faq)
    return faq


def delete_faq(session: Session, actor: User, faq_uuid: str) -> dict:
    soft_delete(session, _get(session, actor, faq_uuid))
    session.commit()
    return {"message": "FAQ deleted"}
