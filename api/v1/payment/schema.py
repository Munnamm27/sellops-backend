from decimal import Decimal
from typing import Annotated, Optional

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from api.v1.common import Name, Phone, Text

TransactionId = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_upper=True, max_length=64),
    AfterValidator(lambda value: value or None),  # "" would collide as a repeated ID
]


class MethodCreate(BaseModel):
    name: Name
    requires_transaction_id: bool = False
    requires_phone: bool = False
    is_active: bool = True


class MethodUpdate(BaseModel):
    # send only what changes
    name: Name = None
    requires_transaction_id: bool = None
    requires_phone: bool = None
    is_active: bool = None


class MethodRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    uuid: str
    name: str
    requires_transaction_id: bool
    requires_phone: bool
    is_active: bool


class PaymentCreate(BaseModel):
    method_uuid: str
    amount: Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]
    transaction_id: Optional[TransactionId] = None
    phone: Optional[Phone] = None
    note: Text = None
