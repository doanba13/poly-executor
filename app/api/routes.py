from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.trade import PlaceTradeRequest, TradeResponse
from app.services.trade_executor import TradeExecutor
from app.core.config import settings

router = APIRouter()

@router.post("/place_trade", response_model=TradeResponse)
async def place_trade(req: PlaceTradeRequest, db: AsyncSession = Depends(get_db)):
    try:
        executor = TradeExecutor(db)
        if req.action == "BUY":
            result = await executor.execute_buy(
                title=req.title,
                token_id=req.token_id,
                token_side=req.token_side,
                price=req.price
            )
        elif req.action == "SELL":
            result = await executor.execute_sell(
                title=req.title,
                token_id=req.token_id,
                token_side=req.token_side,
                price=req.price
            )
        else:
            raise HTTPException(status_code=400, detail="Invalid action")
        
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/health")
async def health():
    return {"status": "ok", "paper_trade": settings.PAPER_TRADE}
