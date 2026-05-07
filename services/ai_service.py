import json
import re
from pathlib import Path
from typing import Any

from PIL import Image

from models.schemas import AnalyseRequest, AnalyseResponse
from utils.config import settings


def _build_prompt(req: AnalyseRequest) -> str:
    style_labels = {
        "seamless_tile": "classic seamless tile repeat",
        "half_drop": "half-drop staggered repeat",
        "mirror": "mirror / reflect symmetry",
        "diagonal": "diagonal flow repeat",
        "ogee": "ogee / medallion repeat",
    }
    color_labels = {
        "preserve": "preserve original colours",
        "harmonise": "harmonise and balance the colour palette",
        "mono": "convert to monochromatic",
        "invert": "invert light and dark tones",
        "vintage": "apply a vintage faded look",
    }
    scale_map = {"1x": "200px", "2x": "400px", "3x": "600px"}

    pattern_style = req.pattern_style.value
    color_treatment = req.color_treatment.value
    scale = req.scale.value
    desc_line = f'described by the user as: "{req.description}"' if req.description else ""

    return f"""You are an expert textile pattern designer specialising in seamless repeat patterns.

Analyse the uploaded textile image {desc_line}.

The user wants:
- Pattern style: {style_labels[pattern_style]}
- Colour treatment: {color_labels[color_treatment]}
- Scale: {scale} ({scale_map[scale]} background-size)

Respond ONLY with a valid JSON object - no markdown, no backticks, no extra text:
{{
  "pattern_identified": "one sentence describing the detected motif or weave",
  "seamless_technique": "step-by-step instructions (2-4 sentences) for making this specific image tile seamlessly using {style_labels[pattern_style]}",
  "color_notes": "one sentence on applying {color_labels[color_treatment]} to this design",
  "css_code": ".pattern {{ background-image: url('tile.png'); background-repeat: repeat; background-size: {scale_map[scale]}; }}",
  "design_tips": ["tip 1", "tip 2", "tip 3"]
}}"""


def _load_gemini_model():
    try:
        import google.generativeai as genai
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "google-generativeai is not installed. Run 'pip install -r requirements.txt' in the project venv."
        ) from exc

    genai.configure(api_key=settings.GEMINI_API_KEY)
    return genai.GenerativeModel(settings.GEMINI_MODEL)


def _strip_json_fences(text: str) -> str:
    return re.sub(r"```(?:json)?|```", "", text, flags=re.IGNORECASE).strip()


def _normalise_tips(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def analyse_textile(req: AnalyseRequest, file_path: Path) -> AnalyseResponse:
    model = _load_gemini_model()

    with Image.open(file_path) as image:
        response = model.generate_content(
            [_build_prompt(req), image],
            generation_config={
                "temperature": 0.2,
                "max_output_tokens": 1024,
                "response_mime_type": "application/json",
            },
        )

    try:
        raw = response.text.strip()
    except ValueError as exc:
        raise RuntimeError("Gemini returned no text response for the uploaded image.") from exc

    raw_clean = _strip_json_fences(raw)

    try:
        data = json.loads(raw_clean)
    except json.JSONDecodeError:
        data = {
            "pattern_identified": "Could not parse AI response.",
            "seamless_technique": raw_clean,
            "color_notes": "",
            "css_code": "",
            "design_tips": [],
        }

    return AnalyseResponse(
        file_id=req.file_id,
        pattern_identified=data.get("pattern_identified", ""),
        seamless_technique=data.get("seamless_technique", ""),
        color_notes=data.get("color_notes", ""),
        css_code=data.get("css_code", ""),
        design_tips=_normalise_tips(data.get("design_tips", [])),
        raw_analysis=raw,
    )
