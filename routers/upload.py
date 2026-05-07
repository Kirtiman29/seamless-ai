import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, HTTPException
from PIL import Image

from models.schemas import UploadResponse
from utils.config import settings

router = APIRouter()
logger = logging.getLogger("textile_api.upload")

ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_BYTES = settings.MAX_FILE_SIZE_MB * 1024 * 1024


@router.post("/upload", response_model=UploadResponse)
async def upload_image(file: UploadFile = File(...)):
    logger.info(
        "UPLOAD start filename=%s content_type=%s",
        file.filename,
        file.content_type,
    )

    # Validate content type
    if file.content_type not in ALLOWED_TYPES:
        logger.warning("UPLOAD rejected filename=%s reason=invalid_type", file.filename)
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type '{file.content_type}'. Allowed: JPEG, PNG, WEBP.",
        )

    contents = await file.read()

    # Validate size
    if len(contents) > MAX_BYTES:
        logger.warning("UPLOAD rejected filename=%s reason=file_too_large bytes=%s", file.filename, len(contents))
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size is {settings.MAX_FILE_SIZE_MB}MB.",
        )

    # Save to uploads dir with unique ID
    file_id = str(uuid.uuid4())
    suffix = Path(file.filename).suffix.lower() or ".jpg"
    save_path = Path(settings.UPLOAD_DIR) / f"{file_id}{suffix}"
    save_path.write_bytes(contents)

    # Get image dimensions
    try:
        with Image.open(save_path) as img:
            width, height = img.size
    except Exception:
        save_path.unlink(missing_ok=True)
        logger.exception("UPLOAD rejected filename=%s reason=image_read_failed", file.filename)
        raise HTTPException(status_code=400, detail="Could not read image. File may be corrupted.")

    logger.info(
        "UPLOAD done file_id=%s filename=%s size=%skb dimensions=%sx%s",
        f"{file_id}{suffix}",
        file.filename,
        round(len(contents) / 1024, 2),
        width,
        height,
    )

    return UploadResponse(
        file_id=f"{file_id}{suffix}",
        filename=file.filename,
        preview_url=f"/uploads/{file_id}{suffix}",
        width=width,
        height=height,
        size_kb=round(len(contents) / 1024, 2),
        content_type=file.content_type,
    )
