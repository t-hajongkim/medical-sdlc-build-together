from importlib import import_module
from io import BytesIO

import pytest
from PIL import Image, PngImagePlugin

images = import_module("data.container-example.images")


def encode(image, **options):
    stream = BytesIO()
    image.save(stream, "PNG", **options)
    return stream.getvalue()


@pytest.mark.parametrize("index,mode", [(0, "L"), (1, "RGBA")])
def test_synthetic_shapes_and_clean_output(index, mode):
    blob = images.synthetic_png(index)
    with Image.open(BytesIO(blob)) as original:
        assert original.mode == mode and original.text
        size = original.size
    with Image.open(BytesIO(images.prepare_png(blob))) as clean:
        clean.load()
        assert (clean.format, clean.mode, clean.size) == ("PNG", "L", size)
        assert clean.info == {}
        assert clean.getextrema()[0] < clean.getextrema()[1]


def test_rgba_on_black_preserves_non_square_resolution():
    image = Image.new("RGBA", (3, 1))
    image.putdata([(255, 255, 255, 0), (255, 255, 255, 128), (255, 0, 0, 255)])
    with Image.open(BytesIO(images.prepare_png(encode(image)))) as clean:
        assert clean.size == (3, 1)
        assert clean.tobytes() == bytes([0, 128, 76])


def test_grayscale_transparency_and_metadata():
    image = Image.frombytes("L", (2, 1), bytes([100, 200]))
    meta = PngImagePlugin.PngInfo()
    meta.add_itxt("Comment", "DUMMY")
    blob = encode(image, transparency=100, pnginfo=meta, dpi=(72, 72))
    with Image.open(BytesIO(images.prepare_png(blob))) as clean:
        assert clean.tobytes() == bytes([0, 200])
        assert clean.info == {}


@pytest.mark.parametrize("mode", ["RGB", "P", "LA", "1", "I;16"])
def test_unsupported_modes(mode):
    with pytest.raises(ValueError):
        images.prepare_png(encode(Image.new(mode, (3, 2))))


def test_invalid_truncated_or_corrupted_input():
    blob = images.synthetic_png(0)
    damaged = bytearray(blob)
    damaged[blob.index(b"IDAT") + 5] ^= 1
    jpeg = BytesIO()
    Image.new("L", (2, 2)).save(jpeg, "JPEG")
    for data in (b"", b"not png", jpeg.getvalue(), blob[:-5], bytes(damaged)):
        with pytest.raises(ValueError):
            images.prepare_png(data)


def test_multiple_frames():
    second = Image.new("L", (4, 4), 255)
    blob = encode(Image.new("L", (4, 4)), save_all=True, append_images=[second])
    with pytest.raises(ValueError):
        images.prepare_png(blob)


def test_input_limits(monkeypatch):
    blob = encode(Image.new("L", (5, 4)))
    monkeypatch.setattr(images, "MAX_PIXELS", 19)
    with pytest.raises(ValueError, match="픽셀"):
        images.prepare_png(blob)
    monkeypatch.setattr(images, "MAX_BYTES", len(blob) - 1)
    with pytest.raises(ValueError, match="바이트"):
        images.prepare_png(blob)
