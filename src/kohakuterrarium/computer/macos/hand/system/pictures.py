"""The picture of one window as the window server has it, without the driver."""

import ctypes
from ctypes import c_long, c_size_t, c_uint32, c_void_p

from PIL import Image

from kohakuterrarium.computer.macos.hand.system import core

_THIS_WINDOW, _WITHOUT_SHADOW, _ALL_PIXELS = 1 << 3, 1 << 0, 1 << 3
_NO_RECT = core.Rect(core.Point(float("inf"), float("inf")), core.Size(0, 0))
_BITS = 32

_cg = core.library("CoreGraphics")
_cf = core.library("CoreFoundation")
_taken = core.function(
    *(_cg, "CGWindowListCreateImage", c_void_p),
    *(core.Rect, c_uint32, c_uint32, c_uint32),
)
_width = core.function(_cg, "CGImageGetWidth", c_size_t, c_void_p)
_height = core.function(_cg, "CGImageGetHeight", c_size_t, c_void_p)
_bits = core.function(_cg, "CGImageGetBitsPerPixel", c_size_t, c_void_p)
_row = core.function(_cg, "CGImageGetBytesPerRow", c_size_t, c_void_p)
_source = core.function(_cg, "CGImageGetDataProvider", c_void_p, c_void_p)
_data = core.function(_cg, "CGDataProviderCopyData", c_void_p, c_void_p)
_bytes = core.function(_cf, "CFDataGetBytePtr", c_void_p, c_void_p)
_length = core.function(_cf, "CFDataGetLength", c_long, c_void_p)


def of_window(window: int) -> Image.Image | None:
    """Without what lies on it; ``None`` when macOS gives none, or an empty one."""
    if _taken is None:
        return None
    how = _WITHOUT_SHADOW | _ALL_PIXELS
    with core.owned(_taken(_NO_RECT, _THIS_WINDOW, window, how)) as image:
        if not image or _bits(image) != _BITS:
            return None
        size, row = (_width(image), _height(image)), _row(image)
        with core.owned(_data(_source(image))) as data:
            if not data or min(size) < 1 or _length(data) < row * size[1]:
                return None
            pixels = ctypes.string_at(_bytes(data), row * size[1])
    picture = Image.frombytes("RGBA", size, pixels, "raw", "BGRA", row)
    if not picture.getchannel("A").getextrema()[1]:
        return None
    return picture.convert("RGB")
