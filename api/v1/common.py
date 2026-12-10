"""Types shared by v1 schemas."""

from typing import Annotated, Optional

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+?\d{6,15}$")]
Password = Annotated[str, Field(min_length=8, max_length=128)]
Text = Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]]


class NamedRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    uuid: str
    name: str


class PageMeta(BaseModel):
    totalItems: int
    itemCount: int
    itemsPerPage: int
    totalPages: int
    currentPage: int
