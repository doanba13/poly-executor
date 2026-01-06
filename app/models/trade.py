from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Text
from app.core.database import Base

class Trade(Base):
    __tablename__ = "trades"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    token_id = Column(String, nullable=False, index=True)
    action = Column(String, nullable=False)  # BUY | SELL
    token_side = Column(String, nullable=False) # YES | NO
    price = Column(Float, nullable=False)
    size = Column(Float, nullable=False) # USD for BUY, Shares for SELL
    status = Column(String, nullable=False) # PLACED | SIMULATED | SKIPPED_* | FAILED
    tx_hash = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    error_reason = Column(Text, nullable=True) # To store failure details
