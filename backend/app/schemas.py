from pydantic import BaseModel, Field
from datetime import date
from decimal import Decimal
from typing import Literal

class TransactionIn(BaseModel):
    operation_date: date
    payment_date: date | None = None
    point: str = Field(min_length=1, max_length=80)
    category: str = Field(min_length=1, max_length=80)
    direction: Literal["income", "expense"]
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    description: str | None = None
    source: str = "manual"

class TransactionOut(TransactionIn):
    id: int
    class Config:
        from_attributes = True
