from typing import List

from fastapi import APIRouter, Depends
from sqlmodel import Session

import modules.bot_prompt.crud as crud
from api.v1.bot_prompt.schema import PromptRead, PromptUpdate
from core.database import get_session
from modules.auth.dependencies import require_permission
from modules.user.models import User

bot_prompt_router = APIRouter(prefix="/bot-prompts", tags=["Bot prompts"])


@bot_prompt_router.get("", response_model=List[PromptRead])
def read_prompts(
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("bot_prompt.view")),
):
    return crud.list_prompts(session, current_user.organization_id)


@bot_prompt_router.put("/{key}", response_model=List[PromptRead])
def update_prompt(
    key: str,
    data: PromptUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("bot_prompt.update")),
):
    return crud.set_prompt(session, current_user, key, data.text)


@bot_prompt_router.delete("/{key}", response_model=List[PromptRead])
def reset_prompt(
    key: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_permission("bot_prompt.update")),
):
    return crud.reset_prompt(session, current_user, key)
