from typing import Annotated

from pydantic import BaseModel, StringConstraints


class PromptUpdate(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]


class PromptRead(BaseModel):
    key: str
    text: str
    custom: bool  # this shop's own text, not the default
    default: str
