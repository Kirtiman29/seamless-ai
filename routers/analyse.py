import asyncio
from pathlib import Path

from fastapi import APIRouter, HTTPException

from models.schemas import AnalyseRequest, AnalyseResponse
from services.ai_service import analyse_textile
from utils.config import settings

router = APIRouter()


def _resolve_file(file_id: str) -> Path:
    path = Path(settings.UPLOAD_DIR) / file_id
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"File '{file_id}' not found. Upload it first.")
    return path


@router.post("/analyse", response_model=AnalyseResponse)
async def analyse_image(req: AnalyseRequest):
    if not settings.GEMINI_API_KEY:
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY is not configured on the server.")

    file_path = _resolve_file(req.file_id)

    try:
        result = await asyncio.to_thread(analyse_textile, req, file_path)
        return result
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI analysis failed: {str(exc)}")
