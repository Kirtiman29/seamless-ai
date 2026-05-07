import uuid
import shutil
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, HTTPException
from PIL import Image

from models.schemas import UploadResponse
from utils.config import settings

router = APIRouter()

ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_BYTES = settings.MAX_FILE_SIZE_MB * 1024 * 1024


@router.post("/upload", response_model=UploadResponse)
async def upload_image(file: UploadFile = File(...)):
    # Validate content type
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type '{file.content_type}'. Allowed: JPEG, PNG, WEBP.",
        )

    contents = await file.read()

    # Validate size
    if len(contents) > MAX_BYTES:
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
        raise HTTPException(status_code=400, detail="Could not read image. File may be corrupted.")

    return UploadResponse(
        file_id=f"{file_id}{suffix}",
        filename=file.filename,
        preview_url=f"/uploads/{file_id}{suffix}",
        width=width,
        height=height,
        size_kb=round(len(contents) / 1024, 2),
        content_type=file.content_type,
    )
