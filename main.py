import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from routers import analyse, health, process, upload
from utils.config import settings


def _ensure_upload_dir() -> None:
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    _ensure_upload_dir()
    print(f"Upload directory ready: {settings.UPLOAD_DIR}")
    print(f"Gemini API key loaded: {'Yes' if settings.GEMINI_API_KEY else 'No - check .env'}")
    yield
    print("Shutting down...")


app = FastAPI(
    title="Textile Seamless Converter API",
    description="Upload textile images and convert them into seamless tileable patterns using AI",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_ensure_upload_dir()
app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")
app.mount("/ui", StaticFiles(directory="static", html=True), name="ui")

app.include_router(health.router, prefix="/api", tags=["Health"])
app.include_router(upload.router, prefix="/api", tags=["Upload"])
app.include_router(analyse.router, prefix="/api", tags=["Analyse"])
app.include_router(process.router, prefix="/api", tags=["Process"])


@app.get("/", tags=["Root"])
async def root():
    return {
        "message": "Textile Seamless Converter API",
        "docs": "/docs",
        "health": "/api/health",
        "ui": "/ui/",
    }
