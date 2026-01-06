from pydantic import BaseModel, Field
from typing import Literal, Optional

class PlaceTradeRequest(BaseModel):
    title: str
    token_id: str
    action: Literal["BUY", "SELL"]
    token_side: Literal["YES", "NO"]
    price: float = Field(..., gt=0, description="Price must be greater than 0")

class TradeResponse(BaseModel):
    status: str
    action: str
    token_id: str
    details: str
