from fastapi import FastAPI
from contextlib import asynccontextmanager

from app.core.database import init_db
from app.api.routes import router as api_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_db()
    yield
    # Shutdown
    pass

app = FastAPI(lifespan=lifespan)
app.include_router(api_router)
