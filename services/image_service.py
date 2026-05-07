import base64
import io
import logging
import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from models.schemas import ColorTreatment, PatternStyle, ProcessRequest, ProcessResponse
from utils.config import settings

logger = logging.getLogger("textile_api.image_service")


def _apply_color_treatment(img: Image.Image, treatment: ColorTreatment) -> Image.Image:
    img = img.convert("RGBA")

    if treatment == ColorTreatment.mono:
        gray = ImageOps.grayscale(img)
        img = gray.convert("RGBA")

    elif treatment == ColorTreatment.invert:
        rgb = img.convert("RGB")
        inverted = ImageOps.invert(rgb)
        img = inverted.convert("RGBA")

    elif treatment == ColorTreatment.vintage:
        rgb = img.convert("RGB")
        rgb = ImageEnhance.Color(rgb).enhance(0.6)
        rgb = ImageEnhance.Brightness(rgb).enhance(0.92)
        rgb = ImageEnhance.Contrast(rgb).enhance(0.85)
        img = rgb.convert("RGBA")

    elif treatment == ColorTreatment.harmonise:
        rgb = img.convert("RGB")
        rgb = ImageEnhance.Color(rgb).enhance(1.25)
        rgb = ImageEnhance.Contrast(rgb).enhance(1.08)
        img = rgb.convert("RGBA")

    return img


def _prepare_square(img: Image.Image, size: int) -> Image.Image:
    return ImageOps.fit(img.convert("RGBA"), (size, size), method=Image.LANCZOS, centering=(0.5, 0.5))


def _alpha_composite(base: Image.Image, overlay: Image.Image, mask: Image.Image) -> Image.Image:
    return Image.composite(overlay.convert("RGBA"), base.convert("RGBA"), mask.convert("L"))


def _tiled_canvas(img: Image.Image, tiles: int = 3) -> Image.Image:
    width, height = img.size
    canvas = Image.new("RGBA", (width * tiles, height * tiles))

    for y in range(tiles):
        for x in range(tiles):
            piece = img
            if x % 2:
                piece = ImageOps.mirror(piece)
            if y % 2:
                piece = ImageOps.flip(piece)
            canvas.paste(piece, (x * width, y * height))

    return canvas


def _center_crop(img: Image.Image, size: int) -> Image.Image:
    left = (img.width - size) // 2
    top = (img.height - size) // 2
    return img.crop((left, top, left + size, top + size))


def _make_seamless(img: Image.Image, size: int) -> Image.Image:
    source = _prepare_square(img, size)
    edge_margin = max(40, min(120, size // 5))
    seamless_edges = _mirror_edge_base(source, size)
    return _clone_original_center(seamless_edges, source, edge_margin)


def _mirror_edge_base(img: Image.Image, size: int) -> Image.Image:
    source = _prepare_square(img, size)
    half = size // 2
    center = _center_crop(source, half)

    tile = Image.new("RGBA", (size, size))
    tile.paste(center, (0, 0))
    tile.paste(ImageOps.mirror(center), (half, 0))
    tile.paste(ImageOps.flip(center), (0, half))
    tile.paste(ImageOps.mirror(ImageOps.flip(center)), (half, half))
    return tile


def _organic_center_mask(size: int, margin: int) -> Image.Image:
    points = []
    center = size / 2
    half_w = center - margin
    half_h = center - margin
    exponent = 4
    count = 160

    for index in range(count):
        theta = (2 * math.pi * index) / count
        cos_t = math.cos(theta)
        sin_t = math.sin(theta)
        denom = (abs(cos_t / half_w) ** exponent + abs(sin_t / half_h) ** exponent) ** (1 / exponent)
        radius = 1 / denom
        wobble = 1 + 0.055 * math.sin(theta * 5.0) + 0.035 * math.sin(theta * 9.0 + 1.4)
        radius *= wobble
        points.append((center + radius * cos_t, center + radius * sin_t))

    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    draw.polygon(points, fill=255)
    return mask.filter(ImageFilter.GaussianBlur(max(4, margin // 18)))


def _clone_original_center(base: Image.Image, original: Image.Image, margin: int) -> Image.Image:
    try:
        import cv2
        import numpy as np
    except ModuleNotFoundError:
        mask = _organic_center_mask(base.width, margin)
        return _alpha_composite(base, original, mask)

    size = base.width
    mask = _organic_center_mask(size, margin).point(lambda value: 255 if value > 18 else 0)
    src = cv2.cvtColor(np.array(original.convert("RGB")), cv2.COLOR_RGB2BGR)
    dst = cv2.cvtColor(np.array(base.convert("RGB")), cv2.COLOR_RGB2BGR)
    mask_array = np.array(mask.convert("L"))
    center = (size // 2, size // 2)

    cloned = cv2.seamlessClone(src, dst, mask_array, center, cv2.MIXED_CLONE)
    result = Image.fromarray(cv2.cvtColor(cloned, cv2.COLOR_BGR2RGB)).convert("RGBA")
    return _match_outer_edges(result)


def _center_repair_mask(size: int, width: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    center = size // 2
    half = width // 2
    wobble = max(4, width // 8)

    vertical_left = []
    vertical_right = []
    horizontal_top = []
    horizontal_bottom = []

    for y in range(size):
        drift = int(wobble * math.sin(y * 0.053) + wobble * 0.45 * math.sin(y * 0.137))
        vertical_left.append((center - half + drift, y))
        vertical_right.append((center + half + drift, y))

    for x in range(size):
        drift = int(wobble * math.sin(x * 0.061) + wobble * 0.45 * math.sin(x * 0.121))
        horizontal_top.append((x, center - half + drift))
        horizontal_bottom.append((x, center + half + drift))

    vertical_polygon = vertical_left + list(reversed(vertical_right))
    horizontal_polygon = horizontal_top + list(reversed(horizontal_bottom))
    draw.polygon(vertical_polygon, fill=255)
    draw.polygon(horizontal_polygon, fill=255)

    hard_mask = mask.filter(ImageFilter.MaxFilter(max(3, width // 16) | 1))
    return hard_mask.point(lambda value: 255 if value > 16 else 0)


def _offset_and_repair_center_seam(img: Image.Image, width: int) -> Image.Image:
    size = img.width
    shifted = ImageChops.offset(img, size // 2, size // 2)
    mask = _center_repair_mask(size, width)
    return _inpaint_masked_area(shifted, mask, width)


def _inpaint_masked_area(img: Image.Image, mask: Image.Image, width: int) -> Image.Image:
    try:
        import cv2
        import numpy as np
    except ModuleNotFoundError:
        fill = img.filter(ImageFilter.MedianFilter(max(3, width // 6) | 1))
        return _alpha_composite(img, fill, mask)

    size = img.width
    rgb = img.convert("RGB")
    image_array = np.array(rgb)
    mask_array = np.array(mask.convert("L"))
    tiled_image = np.tile(image_array, (3, 3, 1))
    tiled_mask = np.tile(mask_array, (3, 3))
    radius = max(3, min(12, width // 4))

    inpainted = cv2.inpaint(tiled_image, tiled_mask, radius, cv2.INPAINT_TELEA)
    center = inpainted[size : size * 2, size : size * 2]
    result = Image.fromarray(center).convert("RGBA")
    return _match_outer_edges(result)


def _match_outer_edges(img: Image.Image) -> Image.Image:
    size = img.width
    result = img.copy()

    left_col = result.crop((0, 0, 1, size))
    right_col = result.crop((size - 1, 0, size, size))
    shared_col = Image.blend(left_col, right_col, 0.5)
    result.paste(shared_col, (0, 0))
    result.paste(shared_col, (size - 1, 0))

    top_row = result.crop((0, 0, size, 1))
    bottom_row = result.crop((0, size - 1, size, size))
    shared_row = Image.blend(top_row, bottom_row, 0.5)
    result.paste(shared_row, (0, 0))
    result.paste(shared_row, (0, size - 1))

    corners = [
        result.getpixel((0, 0)),
        result.getpixel((size - 1, 0)),
        result.getpixel((0, size - 1)),
        result.getpixel((size - 1, size - 1)),
    ]
    shared_corner = tuple(int(sum(pixel[channel] for pixel in corners) / len(corners)) for channel in range(4))

    for point in ((0, 0), (size - 1, 0), (0, size - 1), (size - 1, size - 1)):
        result.putpixel(point, shared_corner)

    return result


def _mirror_pattern(img: Image.Image, size: int) -> Image.Image:
    return _mirror_edge_base(img, size)


def _half_drop_pattern(img: Image.Image, size: int) -> Image.Image:
    source = _make_seamless(img, size)
    tile = source.copy()
    right_half = source.crop((size // 2, 0, size, size))
    right_half = ImageChops.offset(right_half, 0, size // 2)

    mask = Image.new("L", (size // 2, size), 255)
    mask = mask.filter(ImageFilter.GaussianBlur(max(8, size // 32)))
    tile.paste(right_half, (size // 2, 0), mask)
    return _make_seamless(tile, size)


def _diagonal_pattern(img: Image.Image, size: int) -> Image.Image:
    source = _make_seamless(img, size)
    canvas = _tiled_canvas(source, 3)
    rotated = canvas.rotate(18, resample=Image.BICUBIC, expand=False)
    return _make_seamless(_center_crop(rotated, size), size)


def _ogee_pattern(img: Image.Image, size: int) -> Image.Image:
    source = _make_seamless(img, size)
    mirrored = _mirror_pattern(source, size)

    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    pad = size // 9
    draw.ellipse((pad, pad, size - pad, size - pad), fill=235)
    draw.arc((pad, -size // 2, size - pad, size // 2), 0, 180, fill=255, width=max(6, size // 32))
    draw.arc((pad, size // 2, size - pad, size + size // 2), 180, 360, fill=255, width=max(6, size // 32))
    draw.arc((-size // 2, pad, size // 2, size - pad), -90, 90, fill=255, width=max(6, size // 32))
    draw.arc((size // 2, pad, size + size // 2, size - pad), 90, 270, fill=255, width=max(6, size // 32))
    mask = mask.filter(ImageFilter.GaussianBlur(max(6, size // 40)))

    ogee = _alpha_composite(source, mirrored, mask)
    return _make_seamless(ogee, size)


def _apply_pattern_style(img: Image.Image, style: PatternStyle, size: int) -> Image.Image:
    if style == PatternStyle.mirror:
        return _mirror_pattern(img, size)

    if style == PatternStyle.half_drop:
        return _half_drop_pattern(img, size)

    if style == PatternStyle.diagonal:
        return _diagonal_pattern(img, size)

    if style == PatternStyle.ogee:
        return _ogee_pattern(img, size)

    return _make_seamless(img, size)


def _render_tile(req: ProcessRequest, file_path: Path) -> tuple[Image.Image, str]:
    with Image.open(file_path) as img:
        treated = _apply_color_treatment(img, req.color_treatment)
        use_gemini = settings.USE_GEMINI_IMAGE_GENERATION if req.use_gemini is None else req.use_gemini
        logger.info(
            "RENDER route file_id=%s source=%s global_gemini=%s request_use_gemini=%s",
            req.file_id,
            "gemini" if use_gemini else "local",
            settings.USE_GEMINI_IMAGE_GENERATION,
            req.use_gemini,
        )
        if use_gemini:
            return _generate_gemini_tile(treated, req), "gemini"
        return _apply_pattern_style(treated, req.pattern_style, req.output_size), "local"


def _generate_gemini_tile(img: Image.Image, req: ProcessRequest) -> Image.Image:
    if not settings.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise RuntimeError("google-genai is not installed. Run 'pip install -r requirements.txt'.") from exc

    client = genai.Client(
        api_key=settings.GEMINI_API_KEY,
        http_options=types.HttpOptions(
            client_args={"trust_env": settings.GEMINI_TRUST_ENV},
            async_client_args={"trust_env": settings.GEMINI_TRUST_ENV},
            timeout=120000,
        ),
    )
    prompt = _build_gemini_image_prompt(req)
    image = _prepare_square(img, min(max(req.output_size, 512), 1024)).convert("RGB")
    logger.info(
        "GEMINI image generation start model=%s input_size=%sx%s output_size=%s trust_env=%s",
        settings.GEMINI_IMAGE_MODEL,
        image.width,
        image.height,
        req.output_size,
        settings.GEMINI_TRUST_ENV,
    )

    response = client.models.generate_content(
        model=settings.GEMINI_IMAGE_MODEL,
        contents=[prompt, image],
        config=types.GenerateContentConfig(
            response_modalities=[types.Modality.TEXT, types.Modality.IMAGE],
            image_config=types.ImageConfig(
                aspect_ratio="1:1",
                image_size="1K",
            ),
        ),
    )

    generated = _extract_gemini_image(response)
    if generated is None:
        raise RuntimeError("Gemini did not return an image. Try another Gemini image model or prompt.")

    final = _prepare_square(generated, req.output_size)
    logger.info(
        "GEMINI image generation done model=%s generated_size=%sx%s final_size=%sx%s",
        settings.GEMINI_IMAGE_MODEL,
        generated.width,
        generated.height,
        final.width,
        final.height,
    )
    return final


def _build_gemini_image_prompt(req: ProcessRequest) -> str:
    style_labels = {
        PatternStyle.seamless_tile: "a straight square seamless repeat tile",
        PatternStyle.half_drop: "a half-drop textile repeat tile with staggered motif flow",
        PatternStyle.mirror: "a mirror-repeat textile tile with reflected symmetry",
        PatternStyle.diagonal: "a diagonal-flow seamless textile repeat tile",
        PatternStyle.ogee: "an ogee / medallion seamless textile repeat tile",
    }
    color_labels = {
        ColorTreatment.preserve: "preserve the original colors exactly",
        ColorTreatment.harmonise: "harmonise the palette while keeping the same color family",
        ColorTreatment.mono: "convert the palette to a refined monochrome textile version",
        ColorTreatment.invert: "invert light and dark tones in a tasteful textile way",
        ColorTreatment.vintage: "apply a soft vintage faded textile look",
    }

    return f"""You are a senior textile surface-pattern designer creating a production repeat tile.

Use the uploaded image only as motif/style reference. Do not crop, paste, resize, mirror, frame, or tile the uploaded image itself. Redraw a new seamless textile tile from scratch in the same visual language.

Requirements:
- Output exactly one square tile image only. Do not output a 3x3 preview grid.
- No border, no frame, no labels, no mockup, no visible tile outline.
- Make {style_labels[req.pattern_style]}.
- {color_labels[req.color_treatment]}.
- Keep the same textile/print style, motif scale, brush texture, color balance, and design character.
- Design the full square as a true repeat tile, not as a cropped illustration.
- The left edge must continue perfectly into the right edge. The top edge must continue perfectly into the bottom edge.
- If any flower, leaf, branch, stem, line, texture, shadow, or background wash touches one edge, draw its exact natural continuation on the opposite edge.
- Avoid cutting important motifs at an edge unless the matching continuation appears on the opposite edge.
- No visible join line, no hard square seam, no box shape, no transparent ghosting, no blurred border band, no repeated pasted patch.
- Before finalizing, mentally test the tile repeated in a 3 by 3 grid. The repeated fabric must look like one continuous image.
"""


def _extract_gemini_image(response) -> Image.Image | None:
    for part in getattr(response, "parts", []) or []:
        as_image = getattr(part, "as_image", None)
        if callable(as_image):
            image = as_image()
            if image is not None:
                converted = _coerce_to_pil_image(image)
                if converted is not None:
                    return converted

        inline_data = getattr(part, "inline_data", None)
        data = getattr(inline_data, "data", None)
        if data:
            return Image.open(io.BytesIO(data)).convert("RGBA")

    return None


def _coerce_to_pil_image(image) -> Image.Image | None:
    if isinstance(image, Image.Image):
        return image.convert("RGBA")

    image_bytes = getattr(image, "image_bytes", None)
    if image_bytes:
        return Image.open(io.BytesIO(image_bytes)).convert("RGBA")

    loaded = getattr(image, "_loaded_image", None)
    if isinstance(loaded, Image.Image):
        return loaded.convert("RGBA")

    return None


def _png_bytes(tile: Image.Image) -> bytes:
    buffer = io.BytesIO()
    tile.convert("RGB").save(buffer, format="PNG", optimize=True)
    buffer.seek(0)
    return buffer.getvalue()


def process_image(req: ProcessRequest, file_path: Path) -> ProcessResponse:
    tile, generation_source = _render_tile(req, file_path)
    tile_b64 = base64.standard_b64encode(_png_bytes(tile)).decode("utf-8")

    return ProcessResponse(
        file_id=req.file_id,
        tile_base64=tile_b64,
        width=tile.width,
        height=tile.height,
        pattern_style=req.pattern_style.value,
        color_treatment=req.color_treatment.value,
        generation_source=generation_source,
    )

def get_png_bytes(req: ProcessRequest, file_path: Path) -> bytes:
    tile, _generation_source = _render_tile(req, file_path)
    return _png_bytes(tile)
