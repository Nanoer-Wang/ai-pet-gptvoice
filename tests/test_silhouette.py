"""The native mask must keep detached buttons and pass through empty space."""
import struct

from PIL import Image, ImageDraw

from src.silhouette import mask_rects


def test_separate_hit_targets_and_holes():
    image = Image.new('RGB', (280, 289), '#141c27')
    draw = ImageDraw.Draw(image)
    draw.rectangle((100, 80, 199, 230), fill='#fff4da')
    draw.rectangle((125, 90, 155, 125), fill='#141c27')
    draw.ellipse((236, 84, 268, 116), fill='#fff4da')
    region = mask_rects(image)
    size, kind, count, length, *bounds = struct.unpack('<4I4i', region[:32])
    assert (size, kind, length, bounds) == (32, 1, count * 16, [0, 0, 280, 289])
    rects = list(struct.iter_unpack('<4i', region[size:]))
    assert len(rects) == count

    def hit(x, y):
        return any(l <= x < r and t <= y < b for l, t, r, b in rects)

    assert hit(140, 181) and hit(252, 100)
    assert not hit(4, 4) and not hit(140, 105) and not hit(211, 103)


def test_empty_frame_does_not_erase_last_live_mask():
    assert mask_rects(Image.new('RGB', (224, 231), '#141c27')) is None
