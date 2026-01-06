from fastapi import FastAPI, Depends, HTTPException
from contextlib import asynccontextmanager
from sqlalchemy.ext.asyncio import AsyncSession

from database import init_db, get_db
from schemas import PlaceTradeRequest, TradeResponse
from service import TradeExecutor
from config import settings

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_db()
    yield
    # Shutdown
    pass

app = FastAPI(lifespan=lifespan)

@app.post("/place_trade", response_model=TradeResponse)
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
        # Catch-all strictly required by UR Item 9
        # But we also returned structured errors from executor. 
        # If executor raises, we catch here.
        # Ideally, we should log this and perhaps persist if not already persisted.
        # For simplicity, we assume executor handles most logic errors.
        # Unexpected crashes:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/health")
async def health():
    return {"status": "ok", "paper_trade": settings.PAPER_TRADE}
