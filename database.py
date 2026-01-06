from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, Text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker, declarative_base
from config import settings

Base = declarative_base()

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

engine = create_async_engine(settings.DATABASE_URL, echo=False)

AsyncSessionLocal = sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session
