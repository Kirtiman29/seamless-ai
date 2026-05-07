from fastapi import APIRouter
from models.schemas import HealthResponse
from utils.config import settings

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health_check():
    return HealthResponse(
        status="ok",
        api_key_configured=bool(settings.GEMINI_API_KEY),
        upload_dir=settings.UPLOAD_DIR,
        version="1.0.0",
    )