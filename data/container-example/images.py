"""합성 도형 실습 전용. 픽셀 속 글자는 지우지 않으며 임상 비식별 처리가 아니다."""
from io import BytesIO
from struct import error as StructError

from PIL import Image, ImageDraw, PngImagePlugin

MAX_BYTES = 16 * 1024 * 1024
MAX_PIXELS = 4096 * 4096


def synthetic_png(index: int) -> bytes:
    """실제 영상 대신 더미 메타데이터와 도형이 있는 PNG를 메모리에서 만든다."""
    rgba = index % 2 == 1
    image = Image.new("RGBA" if rgba else "L", (256, 192))
    draw = ImageDraw.Draw(image)
    x = 12 + index * 17 % 112
    y = 12 + index * 13 % 64
    draw.rectangle((x, y, x + 80, y + 60), fill=(255, 255, 255, 128) if rgba else 128)
    draw.ellipse((x + 50, y + 30, x + 120, y + 100), fill=(240, 200, 80, 255) if rgba else 220)
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("Comment", f"DUMMY-SHAPES-{index}")
    output = BytesIO()
    image.save(output, "PNG", pnginfo=metadata)
    return output.getvalue()


def prepare_png(blob: bytes) -> bytes:
    """단일 8비트 L/RGBA PNG의 픽셀만 검정 배경의 회색조 PNG로 다시 인코딩한다."""
    if not isinstance(blob, bytes) or not blob:
        raise ValueError("비어 있지 않은 PNG 바이트가 필요합니다.")
    if len(blob) > MAX_BYTES:
        raise ValueError(f"PNG 입력이 {MAX_BYTES}바이트를 초과합니다.")
    # Pillow는 저비트 회색조도 L로 열고 verify()는 IEND의 CRC를 확인하지 않는다.
    if not blob.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82"):
        raise ValueError("PNG 끝 표시가 없거나 손상되었습니다.")
    if blob[24:26] not in (b"\x08\x00", b"\x08\x06"):
        raise ValueError("8비트 L 또는 RGBA PNG만 지원합니다.")
    try:
        with Image.open(BytesIO(blob), formats=["PNG"]) as image:
            if image.width * image.height > MAX_PIXELS:
                raise ValueError(f"PNG가 {MAX_PIXELS}픽셀을 초과합니다.")
            if image.n_frames != 1 or image.mode not in ("L", "RGBA"):
                raise ValueError("단일 프레임 L 또는 RGBA PNG만 지원합니다.")
            image.verify()

        with Image.open(BytesIO(blob), formats=["PNG"]) as image:
            image.load()
            if image.mode == "RGBA" or "transparency" in image.info:
                rgba = image if image.mode == "RGBA" else image.convert("RGBA")
                background = Image.new("RGB", image.size)
                background.paste(rgba, mask=rgba.getchannel("A"))
                clean = background.convert("L")
            else:
                clean = Image.new("L", image.size)
                clean.paste(image)
    except (OSError, SyntaxError, StructError, Image.DecompressionBombError) as exc:
        raise ValueError("손상되었거나 지원하지 않는 PNG입니다.") from exc

    output = BytesIO()
    clean.save(output, "PNG")
    return output.getvalue()
