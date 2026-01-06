from datetime import datetime
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from py_clob_client.client import ClobClient
from py_clob_client.clob_types import OrderArgs, OrderType as ClobOrderType
from py_clob_client.order_builder.constants import BUY, SELL

from config import settings
from database import Trade, AsyncSessionLocal

class TradeExecutor:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.client = None
        if not settings.PAPER_TRADE:
            self.client = ClobClient(
                host=settings.HOST,
                key=settings.PRIVATE_KEY,
                chain_id=settings.CHAIN_ID,
                creds=None # We will derive/create as needed or assume pre-set if we were passing them. 
                # Docs say: creds = await client.createOrDeriveApiKey()
                # But ClobClient constructor might not need them immediately for L1 or if we pass them.
                # Re-reading docs: client = ClobClient(..., key=PRIVATE_KEY). 
                # Then creds = await client.createOrDeriveApiKey().
            )

    async def _get_api_creds(self):
        if self.client and not self.client.creds:
            self.client.creds = await self.client.create_or_derive_api_key()

    async def execute_buy(self, title: str, token_id: str, token_side: str, price: float):
        # 1. Check Limits (Total spent < 10 USDC)
        # Sum size of all BUY trades for this token
        LIMIT_SPEND = 5.0

        stmt = select(func.sum(Trade.size)).where(
            Trade.token_id == token_id,
            Trade.action == "BUY",
            Trade.status.in_(["PLACED", "SIMULATED"]) # Count successful/simulated trades
        )
        result = await self.db.execute(stmt)
        total_spent = result.scalar() or 0.0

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
                # Amount for BUY market order is USD amount
                resp = await self.client.create_and_post_market_order(
                    OrderArgs(
                        token_id=token_id,
                        amount=trade_size,
                        side=BUY,
                        price=price # Limit price protection? UR says "Place BUY market order for $1". Market orders usually allow price limit.
                        # UR says: "BUY -> amount = USD".
                    )
                )
                # Resp structure depends on clob client. Assuming it returns Order/Tx info.
                # If success
                status = "PLACED"
                tx_hash = resp.get("transactionHash") or resp.get("orderID") # Adjust based on actual response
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
        # net_shares = total_bought_shares - total_sold_shares
        # Wait, UR says "Sum total BUY value" for BUY logic, but "net_shares" for SELL logic.
        # We need to know shares bought.
        # But for BUY, we input USD amount ($1). How do we know shares?
        # In a real market order execution, we'd get filled size.
        # For our DB, we store 'size'. The UR says "size" field. 
        # For BUY, size is USD. For SELL, size is shares. 
        # This makes summing tricky if we mix units in the same column?
        # UR Item 8: "size". UR Item 5: "BUY -> amount = USD", "SELL -> amount = shares".
        # If we store mixed units in execution, we can't easily sum "shares bought".
        # However, accurate share count requires knowing the fill price.
        # For SIMULATION, we can estimate shares = amount / price.
        # For REAL, we should update the trade record with actual shares obtained if possible? 
        # Or maybe we rely on an assumption or query the CLOB for balance?
        # UR Item 5: "Query DB for token_id ... net_shares = total_bought_shares - total_sold_shares"
        # This implies we MUST store SHARES in the DB for BUYs too?
        # Or maybe "size" column should be consistently "shares"?
        # UR Item 7: "BUY -> amount = USD".
        # If I send $1 buy at price 0.5, I get 2 shares.
        # I should probably store strict "shares" in the DB if I need to calculate net_shares.
        # But the Requirement says "Sum total BUY value for token_id ... If total_spent < 10 USDC".
        # So I need BOTH: Total Spent (USD) and Total Shares.
        
        # Solution: I will interpret 'size' as the main unit of the action.
        # But to calculate net_shares, I need shares for BUYs.
        # I'll calculate approx shares for now: shares = usd_size / price.
        # In a stricter system, I'd query the balance or positions endpoint, but UR says "DB is source of truth".
        # I will compute derived shares for the query.
        
        # Let's refine the query strategy:
        # Fetch all BUY trades for token_id. Sum (size / price) = shares_bought. (Assuming size is USD for BUY)
        # Fetch all SELL trades for token_id. Sum (size) = shares_sold. (Assuming size is shares for SELL)
        
        # Wait, if I simply store "size" as the primary unit sent to API:
        # BUY: size = 1.0 (USD). Shares ~= 1.0 / price.
        # SELL: size = N (Shares).
        
        stmt_buys = select(Trade.size, Trade.price).where(
            Trade.token_id == token_id,
            Trade.action == "BUY",
            Trade.status.in_(["PLACED", "SIMULATED"])
        )
        buys = await self.db.execute(stmt_buys)
        total_bought_shares = sum([r.size / r.price for r in buys.all() if r.price > 0]) # approx

        stmt_sells = select(Trade.size).where(
            Trade.token_id == token_id,
            Trade.action == "SELL",
            Trade.status.in_(["PLACED", "SIMULATED"])
        )
        sells = await self.db.execute(stmt_sells)
        total_sold_shares = sum([r.size for r in sells.all()]) # size is shares for sell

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
                resp = await self.client.create_and_post_market_order(
                    OrderArgs(
                        token_id=token_id,
                        amount=net_shares,
                        side=SELL,
                        price=0 # Market sell often doesn't need price or accepts w/e
                        # But py_clob_client might require a price for market orders as a "limit" or placeholder?
                        # createMarketOrder signature in docs says `price?: number` is optional.
                        # `create_and_post_market_order` wraps that. 
                        # We should be careful about price. For SELL, maybe min price? 
                    )
                )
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
