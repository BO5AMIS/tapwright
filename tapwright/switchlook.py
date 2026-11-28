"""(2.1.0 round PF3) A switch's state in the screen's picture, for `toggle` on an app whose tree reads slowly: an iOS switch
that is on is a pill of the system's green (light #34C759, dark #30D158), 51x31 pt on iOS 18, a little wider and lower on
iOS 26. Only the green is looked for: an off switch is light grey on white, or dark grey on near black, which tells it from
nothing else in a picture, and an app that tints its switches another colour has none to find here (the caller reads the
tree once then). Pillow only; the picture is scaled to points first, so every size here is in points."""
from __future__ import annotations

import io

from PIL import Image, ImageChops

GREEN_OVER_RED, GREEN_OVER_BLUE, GREEN_MIN = 60, 45, 140  # a pixel of the system's green (both modes)
PILL_W, PILL_H = (36.0, 72.0), (20.0, 40.0)  # a switch's track, points
PILL_ASPECT = (1.3, 2.6)  # its width over its height
PILL_FILL = 0.45  # the share of its box that is green (the knob covers a third; a green word's strokes much less)
ROW_REACH = 24.0  # points between a row's middle (the agent's point) and its switch's middle
COLUMN_GAP = 3  # columns with no green inside one pill (the knob's edge)

Rect = tuple[float, float, float, float]


def decode(picture: bytes, screen: tuple[float, float]) -> "Image.Image | None":
    """A JPEG or PNG of the screen as an RGB picture of one pixel per point; None when it can't be read."""
    try:
        img = Image.open(io.BytesIO(picture))
        size = (max(1, round(screen[0])), max(1, round(screen[1])))
        img.draft("RGB", size)
        return img.convert("RGB").resize(size)
    except Exception:  # noqa: BLE001 - a picture that can't be read shows no switch
        return None


def _green(img: "Image.Image") -> "Image.Image":
    """255 where a pixel is the switch's green, else 0."""
    r, g, b = img.split()
    over_red = ImageChops.subtract(g, r).point(lambda v: 255 if v > GREEN_OVER_RED else 0)
    over_blue = ImageChops.subtract(g, b).point(lambda v: 255 if v > GREEN_OVER_BLUE else 0)
    bright = g.point(lambda v: 255 if v >= GREEN_MIN else 0)
    return ImageChops.multiply(ImageChops.multiply(over_red, over_blue), bright)


def _fill(mask: "Image.Image", box: tuple[int, int, int, int]) -> float:
    part = mask.crop(box)
    hist = part.histogram()
    total = part.width * part.height
    return hist[255] / total if total else 0.0


def pills(img: "Image.Image | None", y: float, reach: float = ROW_REACH) -> list[Rect]:
    """The green switch tracks (x, y, width, height in points) whose middle lies within `reach` of `y`, left to right."""
    if img is None:
        return []
    top, bottom = max(0, int(y - reach - PILL_H[1] / 2)), min(img.height, int(y + reach + PILL_H[1] / 2) + 1)
    if bottom - top < PILL_H[0]:
        return []
    band = img.crop((0, top, img.width, bottom))
    mask = _green(band)
    columns = list(mask.resize((mask.width, 1), Image.BOX).getdata())
    runs: list[tuple[int, int]] = []
    start = gap = None
    for x, value in enumerate([*columns, 0]):
        if value > 0:
            start = x if start is None else start
            gap = None
        elif start is not None:
            gap = x if gap is None else gap
            if x - gap >= COLUMN_GAP or x == len(columns):
                runs.append((start, gap))
                start = gap = None
    found: list[Rect] = []
    for x0, x1 in runs:
        box = mask.crop((x0, 0, x1, mask.height)).getbbox()
        if box is None:
            continue
        left, upper, right, lower = x0 + box[0], box[1], x0 + box[2], box[3]
        w, h = right - left, lower - upper
        if not (PILL_W[0] <= w <= PILL_W[1] and PILL_H[0] <= h <= PILL_H[1] and PILL_ASPECT[0] <= w / h <= PILL_ASPECT[1]):
            continue
        if abs(top + upper + h / 2 - y) > reach or _fill(mask, (left, upper, right, lower)) < PILL_FILL:
            continue
        found.append((float(left), float(top + upper), float(w), float(h)))
    return found


def is_on(img: "Image.Image | None", rect: Rect) -> bool | None:
    """Does the picture show the switch at `rect` green (on)? None with no picture."""
    if img is None:
        return None
    x, y, w, h = rect
    box = (max(0, int(x)), max(0, int(y)), min(img.width, int(x + w)), min(img.height, int(y + h)))
    if box[2] <= box[0] or box[3] <= box[1]:
        return None
    part = _green(img.crop(box))
    return _fill(part, (0, 0, part.width, part.height)) >= PILL_FILL
