from clob_types import MarketOrderArgs
from datetime import datetime
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from py_clob_client.client import ClobClient
from py_clob_client.clob_types import OrderArgs, OrderType as ClobOrderType
from py_clob_client.order_builder.constants import BUY, SELL

from app.core.config import settings
from app.models.trade import Trade

class TradeExecutor:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.client = None
        if not settings.PAPER_TRADE:
            self.client = ClobClient(
                host=settings.HOST,
                key=settings.PRIVATE_KEY,
                chain_id=settings.CHAIN_ID,
                creds=None 
            )

    async def _get_api_creds(self):
        if self.client and not self.client.creds:
            self.client.creds = await self.client.create_or_derive_api_key()

    async def execute_buy(self, title: str, token_id: str, token_side: str, price: float):
        # 1. Check Limits (Total spent < 5 USD) - Updated limit from user edit
        LIMIT_SPEND = 5.0
        stmt = select(func.sum(Trade.size)).where(
            Trade.token_id == token_id,
            Trade.action == "BUY",
            Trade.status.in_(["PLACED", "SIMULATED"]) 
        )
        result_spend = await self.db.execute(stmt)

        stmt_position = select(func.sum(Trade.size)).where(
            Trade.token_id == token_id,
            Trade.action == "SELL",
            Trade.status.in_(["PLACED", "SIMULATED"]) 
        )

        result_position = await self.db.execute(stmt_position)

        total_spent = (result_spend.scalar() or 0.0) - (result_position.scalar() or 0.0)

        if total_spent >= LIMIT_SPEND:
            await self._record_trade(title, token_id, "BUY", token_side, price, 0, "SKIPPED_LIMIT_REACHED")
            return {"status": "SKIPPED_LIMIT_REACHED", "action": "BUY", "token_id": token_id, "details": "Limit >= 10 USD"}

        # 2. Execute
        trade_size = 1.0 # Fixed $1 buy as per UR
        status = "FAILED"
        tx_hash = None
        error_msg = None

        if settings.PAPER_TRADE:
            status = "SIMULATED"
            details = "Paper trade buy successful"
        else:
            try:
                await self._get_api_creds()
                # Place Market Order
                order = MarketOrderArgs(token_id=token_id, amount=trade_size, side=BUY, order_type=OrderType.FOK)

                signed = await self.client.create_market_order(order)
                resp = await self.client.post_order(signed, OrderType.FOK)

                status = "PLACED"
                tx_hash = resp.get("transactionHash") or resp.get("orderID") 
                details = "Trade placed successfully"
            except Exception as e:
                status = "FAILED"
                error_msg = str(e)
                details = f"Trade failed: {error_msg}"

        # 3. Record
        await self._record_trade(title, token_id, "BUY", token_side, price, trade_size, status, tx_hash, error_msg)
        return {"status": status, "action": "BUY", "token_id": token_id, "details": details}

    async def execute_sell(self, title: str, token_id: str, token_side: str, price: float):
        # 1. Check Position
        stmt_buys = select(Trade.size).where(
            Trade.token_id == token_id,
            Trade.action == "BUY",
            Trade.status.in_(["PLACED", "SIMULATED"])
        )
        buys = await self.db.execute(stmt_buys)
        total_bought_shares = sum([r.size for r in buys.all()])

        stmt_sells = select(Trade.size).where(
            Trade.token_id == token_id,
            Trade.action == "SELL",
            Trade.status.in_(["PLACED", "SIMULATED"])
        )
        sells = await self.db.execute(stmt_sells)
        total_sold_shares = sum([r.size for r in sells.all()]) 

        net_shares = total_bought_shares - total_sold_shares

        if net_shares <= 0:
             await self._record_trade(title, token_id, "SELL", token_side, price, 0, "SKIPPED_NO_POSITION")
             return {"status": "SKIPPED_NO_POSITION", "action": "SELL", "token_id": token_id, "details": "No position to sell"}

        # 2. Execute
        status = "FAILED"
        tx_hash = None
        error_msg = None
        
        if settings.PAPER_TRADE:
            status = "SIMULATED"
            details = f"Paper trade sell {net_shares:.4f} shares"
        else:
            try:
                await self._get_api_creds()
                # Place Market Order
                order = MarketOrderArgs(token_id=token_id, amount=net_shares, side=SELL, order_type=OrderType.FOK)

                signed = await self.client.create_market_order(order)
                resp = await self.client.post_order(signed, OrderType.FOK)
                status = "PLACED"
                tx_hash = resp.get("transactionHash") or resp.get("orderID")
                details = f"Sold {net_shares:.4f} shares"
            except Exception as e:
                status = "FAILED"
                error_msg = str(e)
                details = f"Sell failed: {error_msg}"

        # 3. Record
        await self._record_trade(title, token_id, "SELL", token_side, price, net_shares, status, tx_hash, error_msg)
        return {"status": status, "action": "SELL", "token_id": token_id, "details": details}

    async def _record_trade(self, title, token_id, action, token_side, price, size, status, tx_hash=None, error_reason=None):
        trade = Trade(
            title=title,
            token_id=token_id,
            action=action,
            token_side=token_side,
            price=price,
            size=size,
            status=status,
            tx_hash=tx_hash,
            error_reason=error_reason
        )
        self.db.add(trade)
        await self.db.commit()
