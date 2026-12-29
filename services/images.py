import json
from base64 import b64encode
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps, PngImagePlugin

from app.config import atomic_write


def png(data: bytes, metadata: dict | None = None) -> bytes:
    with Image.open(BytesIO(data)) as original:
        output = BytesIO()
        info = PngImagePlugin.PngInfo()
        if metadata:
            info.add_itxt("Local AI Studio", json.dumps(metadata, ensure_ascii=False))
        ImageOps.exif_transpose(original).convert("RGBA").save(output, "PNG", pnginfo=info)
        return output.getvalue()


def import_image(
    source: Path,
    mask: Path | None = None,
    size: tuple[int, int] | None = None,
    preserve_frame: bool = False,
) -> bytes:
    with Image.open(source) as original:
        image = ImageOps.exif_transpose(original).convert("RGBA")
    alpha = None
    if mask:
        with Image.open(mask) as original_mask:
            alpha = ImageOps.exif_transpose(original_mask).convert("L")
            if alpha.size != image.size:
                raise ValueError("Размер маски должен совпадать с размером изображения.")
    if size and image.size != size and preserve_frame:
        image = image.resize(size, Image.Resampling.LANCZOS)
        if alpha is not None:
            alpha = alpha.resize(size, Image.Resampling.BILINEAR)
    elif size and image.size != size:
        image = ImageOps.fit(image, size, Image.Resampling.LANCZOS)
        if alpha is not None:
            alpha = ImageOps.fit(alpha, size, Image.Resampling.NEAREST)
    if alpha is not None:
        image.putalpha(ImageOps.invert(alpha))
    output = BytesIO()
    image.save(output, "PNG")
    return output.getvalue()


EXPORT_FORMATS = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}


def vision_image(source: Path) -> str:
    with Image.open(source) as original:
        image = ImageOps.exif_transpose(original).convert("RGBA")
        image.thumbnail((1536, 1536), Image.Resampling.LANCZOS)
        background = Image.new("RGB", image.size, "white")
        background.paste(image, mask=image.getchannel("A"))
        output = BytesIO()
        background.save(output, "JPEG", quality=90)
    return b64encode(output.getvalue()).decode("ascii")


def export_image(source: Path, target: Path, *, clean: bool = False) -> None:
    image_format = EXPORT_FORMATS.get(target.suffix.lower())
    if image_format is None:
        raise ValueError("Выберите формат PNG, JPEG или WebP.")
    if image_format == "PNG":
        if clean:
            with Image.open(source) as image:
                pixels = ImageOps.exif_transpose(image).convert("RGBA")
                pixels.info.clear()
                buffer = BytesIO()
                pixels.save(buffer, "PNG")
                atomic_write(target, buffer.getvalue())
        else:
            atomic_write(target, source.read_bytes())
        return
    with Image.open(source) as image:
        output = BytesIO()
        if image_format == "JPEG":
            background = Image.new("RGB", image.size, "white")
            rgba = image.convert("RGBA")
            background.paste(rgba, mask=rgba.getchannel("A"))
            background.save(output, "JPEG", quality=95)
        else:
            image.save(output, "WEBP", lossless=True)
    atomic_write(target, output.getvalue())


def transform(
    source: Path,
    target: Path,
    width: int,
    height: int,
    crop: tuple[int, int, int, int] | None = None,
) -> None:
    with Image.open(source) as original:
        image = ImageOps.exif_transpose(original).convert("RGBA")
        if crop:
            if not (
                0 <= crop[0] < crop[2] <= image.width and 0 <= crop[1] < crop[3] <= image.height
            ):
                raise ValueError("Область обрезки выходит за границы изображения.")
            image = image.crop(crop)
        image = image.resize((width, height), Image.Resampling.LANCZOS)
        output = BytesIO()
        image.save(output, "PNG")
    atomic_write(target, output.getvalue())


def detail_patch(source, mask):
    """Prepare a bounded crop only when the selected area benefits from magnification."""
    with Image.open(mask) as raw:
        alpha = ImageOps.exif_transpose(raw).convert("L")
    bounds = alpha.getbbox()
    if not bounds:
        raise ValueError("Маска пустая. Отметьте область коррекции белым.")
    x, y, r, b = bounds
    side = min(768, max(160, int(max(r - x, b - y) * 1.6)))
    w, h = alpha.size
    if side >= min(w, h) or max(r - x, b - y) > side or w * h < 512**2:
        return None
    left = min(w - side, max(0, (x + r - side) // 2))
    top = min(h - side, max(0, (y + b - side) // 2))
    box = (left, top, left + side, top + side)
    size = 512 if side < 448 else 768
    with Image.open(source) as raw:
        base = ImageOps.exif_transpose(raw).convert("RGBA")
    if base.size != alpha.size:
        raise ValueError("Размер маски не совпадает с изображением.")
    crop = base.crop(box)
    region = alpha.crop(box)
    crop = crop.convert("RGB").resize((size, size), Image.Resampling.LANCZOS)
    crop.putalpha(ImageOps.invert(region.resize((size, size), Image.Resampling.BILINEAR)))
    output = BytesIO()
    crop.save(output, "PNG")
    return output.getvalue(), (base, region, box)


def restore_detail(data, patch):
    base, region, box = patch
    with Image.open(BytesIO(data)) as raw:
        face = raw.convert("RGB").resize(region.size, Image.Resampling.LANCZOS)
    output = base.copy()
    output.paste(face, box, region)
    buf = BytesIO()
    output.save(buf, "PNG")
    return buf.getvalue()


def component_patch(source, mask, size):
    """Keep original pixels outside the edited area at the source resolution."""
    with Image.open(source) as raw:
        base = ImageOps.exif_transpose(raw).convert("RGBA")
    with Image.open(mask) as raw:
        region = ImageOps.exif_transpose(raw).convert("L")
    if region.size != base.size:
        raise ValueError("Размер маски должен совпадать с исходным изображением.")
    if not region.getbbox():
        raise ValueError("Выделите часть изображения белым.")
    frame = base.convert("RGB").resize(size, Image.Resampling.LANCZOS)
    frame.putalpha(ImageOps.invert(region.resize(size, Image.Resampling.BILINEAR)))
    buffer = BytesIO()
    frame.save(buffer, "PNG")
    return buffer.getvalue(), (base, region, (0, 0, *base.size))
