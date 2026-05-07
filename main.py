import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from routers import analyse, health, process, upload
from utils.config import settings

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s - %(message)s"
logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)

logger = logging.getLogger("textile_api")
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    logger.addHandler(handler)
logger.propagate = False


def _ensure_upload_dir() -> None:
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    _ensure_upload_dir()
    logger.info("Upload directory ready: %s", settings.UPLOAD_DIR)
    logger.info("Gemini API key loaded: %s", "Yes" if settings.GEMINI_API_KEY else "No - check .env")
    yield
    logger.info("Shutting down...")


app = FastAPI(
    title="Textile Seamless Converter API",
    description="Upload textile images and convert them into seamless tileable patterns using AI",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    started = time.perf_counter()
    logger.info("REQUEST %s %s", request.method, request.url.path)

    try:
        response = await call_next(request)
    except Exception:
        elapsed_ms = (time.perf_counter() - started) * 1000
        logger.exception("ERROR %s %s %.1fms", request.method, request.url.path, elapsed_ms)
        raise

    elapsed_ms = (time.perf_counter() - started) * 1000
    logger.info(
        "RESPONSE %s %s %s %.1fms",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )
    return response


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
