import asyncio
import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
import io

from models.schemas import ProcessRequest, ProcessResponse
from services.image_service import process_image, get_png_bytes
from utils.config import settings

router = APIRouter()
logger = logging.getLogger("textile_api.process")


def _resolve_file(file_id: str) -> Path:
    path = Path(settings.UPLOAD_DIR) / file_id
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"File '{file_id}' not found. Upload it first.")
    return path


@router.post("/process", response_model=ProcessResponse)
async def process_textile(req: ProcessRequest):
    """
    Process the uploaded textile image and return the seamless tile as base64 JSON.
    """
    
    file_path = _resolve_file(req.file_id)
    logger.info(
        "PROCESS start file_id=%s style=%s color=%s size=%s use_gemini=%s",
        req.file_id,
        req.pattern_style.value,
        req.color_treatment.value,
        req.output_size,
        req.use_gemini,
    )
    try:
        result = await asyncio.to_thread(process_image, req, file_path)
        logger.info(
            "PROCESS done file_id=%s source=%s output=%sx%s",
            result.file_id,
            result.generation_source,
            result.width,
            result.height,
        )
        return result
    except Exception as exc:
        logger.exception("PROCESS failed file_id=%s", req.file_id)
        raise HTTPException(status_code=500, detail=f"Image processing failed: {str(exc)}")


@router.post("/process/download")
async def process_and_download(req: ProcessRequest):
    """
    Process the textile image and return the seamless tile as a downloadable PNG file.
    """
    file_path = _resolve_file(req.file_id)
    logger.info(
        "DOWNLOAD start file_id=%s style=%s color=%s size=%s use_gemini=%s",
        req.file_id,
        req.pattern_style.value,
        req.color_treatment.value,
        req.output_size,
        req.use_gemini,
    )
    try:
        png_bytes = await asyncio.to_thread(get_png_bytes, req, file_path)
    except Exception as exc:
        logger.exception("DOWNLOAD failed file_id=%s", req.file_id)
        raise HTTPException(status_code=500, detail=f"Image processing failed: {str(exc)}")

    logger.info("DOWNLOAD done file_id=%s bytes=%s", req.file_id, len(png_bytes))

    return StreamingResponse(
        io.BytesIO(png_bytes),
        media_type="image/png",
        headers={"Content-Disposition": f"attachment; filename=seamless-tile-{req.file_id}.png"},
    )
