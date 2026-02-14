from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from config import get_settings
from routers import auth, chat, calendar
from services.redis_service import redis_manager


settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await redis_manager.connect()
    yield
    # Shutdown
    await redis_manager.disconnect()


app = FastAPI(
    title=settings.app_name,
    description="Chat-based meeting scheduler with Google Calendar and Google Meet integration",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth.router, prefix="/auth", tags=["Authentication"])
app.include_router(chat.router, prefix="/chat", tags=["Chat"])
app.include_router(calendar.router, prefix="/calendar", tags=["Calendar"])


@app.get("/")
async def root():
    return {"message": "Meeting Scheduler API", "status": "running"}


@app.get("/health")
async def health_check():
    redis_status = await redis_manager.ping()
    return {
        "status": "healthy",
        "redis": "connected" if redis_status else "disconnected"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
