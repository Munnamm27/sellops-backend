from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints


class FaqWrite(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    answer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class FaqRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    uuid: str
    question: str
    answer: str
    updated_at: datetime
