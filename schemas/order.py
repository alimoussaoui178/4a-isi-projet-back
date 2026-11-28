from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class OrderItemIn(BaseModel):
    kind: Literal["product", "menu"]
    item_id: int
    quantity: int = Field(ge=1)


class OrderIn(BaseModel):
    pickup_date: date
    items: list[OrderItemIn] = Field(min_length=1)


class OrderItemOut(BaseModel):
    kind: Literal["product", "menu"]
    item_id: int
    name: str
    quantity: int
    unit_price_cents: int


class OrderOut(BaseModel):
    id: int
    user_id: int
    pickup_date: date
    status: str
    created_at: str
    items: list[OrderItemOut]
    total_cents: int


class StatusIn(BaseModel):
    status: Literal["picked_up", "no_show"]
