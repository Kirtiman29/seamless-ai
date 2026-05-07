from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum


class PatternStyle(str, Enum):
    seamless_tile = "seamless_tile"
    half_drop = "half_drop"
    mirror = "mirror"
    diagonal = "diagonal"
    ogee = "ogee"


class ColorTreatment(str, Enum):
    preserve = "preserve"
    harmonise = "harmonise"
    mono = "mono"
    invert = "invert"
    vintage = "vintage"


class ScaleOption(str, Enum):
    one_x = "1x"
    two_x = "2x"
    three_x = "3x"


# --- Upload ---
class UploadResponse(BaseModel):
    file_id: str
    filename: str
    preview_url: str
    width: int
    height: int
    size_kb: float
    content_type: str


# --- Analyse ---
class AnalyseRequest(BaseModel):
    file_id: str
    description: Optional[str] = Field(default="", max_length=500)
    pattern_style: PatternStyle = PatternStyle.seamless_tile
    color_treatment: ColorTreatment = ColorTreatment.preserve
    scale: ScaleOption = ScaleOption.two_x


class AnalyseResponse(BaseModel):
    file_id: str
    pattern_identified: str
    seamless_technique: str
    color_notes: str
    css_code: str
    design_tips: list[str]
    raw_analysis: str


# --- Process ---
class ProcessRequest(BaseModel):
    file_id: str
    pattern_style: PatternStyle = PatternStyle.seamless_tile
    color_treatment: ColorTreatment = ColorTreatment.preserve
    scale: ScaleOption = ScaleOption.two_x
    output_size: int = Field(default=512, ge=128, le=2048)
    use_gemini: Optional[bool] = None


class ProcessResponse(BaseModel):
    file_id: str
    tile_base64: str
    width: int
    height: int
    pattern_style: str
    color_treatment: str
    generation_source: str


# --- Health ---
class HealthResponse(BaseModel):
    status: str
    api_key_configured: bool
    upload_dir: str
    version: str


# --- Error ---
class ErrorResponse(BaseModel):
    detail: str
    code: Optional[str] = None
