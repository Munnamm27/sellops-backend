from string import Formatter
from typing import Dict, List, Optional

from fastapi import HTTPException
from sqlmodel import Session

from core.soft_delete import select_active, soft_delete
from modules.bot_prompt.models import BotPrompt
from modules.user.models import User


def _rows(session: Session, organization_id: Optional[int]) -> Dict[str, BotPrompt]:
    owner = BotPrompt.organization_id.is_(None) if organization_id is None else BotPrompt.organization_id == organization_id
    return {p.key: p for p in session.exec(select_active(BotPrompt).where(owner)).all()}


def list_prompts(session: Session, organization_id: int) -> List[dict]:
    """Every prompt this shop's agent uses: its own text where it has one, else the default."""
    defaults, own = _rows(session, None), _rows(session, organization_id)
    return [
        {"key": key, "text": (own.get(key) or default).text, "custom": key in own, "default": default.text}
        for key, default in sorted(defaults.items())
    ]


def _placeholders(value: str) -> set:
    try:
        return {name for _, name, _, _ in Formatter().parse(value) if name is not None}
    except ValueError:  # a lone { or }
        return {"<broken braces>"}


def set_prompt(session: Session, actor: User, key: str, value: str) -> List[dict]:
    default = _rows(session, None).get(key)
    if not default:
        raise HTTPException(status_code=404, detail="Prompt not found")
    # the agent fills these in at run time; anything else would break that step
    if _placeholders(value) != _placeholders(default.text):
        needed = ", ".join("{" + n + "}" for n in sorted(_placeholders(default.text))) or "none"
        raise HTTPException(status_code=422, detail=f"Keep the same {{placeholders}} as the default: {needed}. Write other braces as {{{{ }}}}.")
    _reset(session, actor.organization_id, key)  # the old text stays, soft-deleted
    session.add(BotPrompt(organization_id=actor.organization_id, key=key, text=value))
    session.commit()
    return list_prompts(session, actor.organization_id)


def reset_prompt(session: Session, actor: User, key: str) -> List[dict]:
    _reset(session, actor.organization_id, key)
    session.commit()
    return list_prompts(session, actor.organization_id)


def _reset(session: Session, organization_id: int, key: str) -> None:
    own = _rows(session, organization_id).get(key)
    if own:
        soft_delete(session, own)
        session.flush()
