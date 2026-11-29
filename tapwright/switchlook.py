"""(2.1.0 round PF3) A switch's state in the screen's picture, for `toggle` on an app whose tree reads slowly: an iOS switch
that is on is a pill of the system's green (light #34C759, dark #30D158), 51x31 pt on iOS 18, a little wider and lower on
iOS 26. Only the green is looked for: an off switch is light grey on white, or dark grey on near black, which tells it from
nothing else in a picture, and an app that tints its switches another colour has none to find here (the caller reads the
tree once then). Pillow only; the picture is scaled to points first, so every size here is in points."""
from __future__ import annotations

import io
from typing import Iterable

from PIL import Image, ImageChops

GREEN_OVER_RED, GREEN_OVER_BLUE, GREEN_MIN = 60, 45, 140  # a pixel of the system's green (both modes)
PILL_W, PILL_H = (36.0, 72.0), (20.0, 40.0)  # a switch's track, points
PILL_ASPECT = (1.3, 2.6)  # its width over its height
PILL_FILL = 0.45  # the share of its box that is green (the knob covers a third; a green word's strokes much less)
ROW_REACH = 24.0  # points between a row's middle (the agent's point) and its switch's middle
COLUMN_GAP = 3  # columns with no green inside one pill (the knob's edge)
ROW_GAP = 2  # (CodeRabbit, PR #32) rows with no green between two tracks in the same columns
# (PF3b, review PF3 finding 1) an on switch's knob: a white disc at one end of the track (the inner square of its place
# KNOB_WHITE bright, at least KNOB_BRIGHT grey), and the rest of the track KNOB_GREEN green. A green button or badge of a
# switch's size has a word in its middle, no knob
KNOB_BRIGHT, KNOB_WHITE, KNOB_GREEN = 215, 0.7, 0.6
OFF_FILL = 0.1  # (PF3b) at most this share of a switch's track green: it shows off (between: sliding, judged again)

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


def pills(img: "Image.Image | None", y: float, reach: float = ROW_REACH,
          lines: "Iterable[Rect]" = ()) -> list[Rect]:
    """The green switch tracks (x, y, width, height in points) whose middle lies within `reach` of `y`, left to right.
    (PF3b, review PF3 finding 1) A switch, not a green button or badge of its size: a white knob about the track's height
    at one of its ends with green on the other side of it (knob()), and no line of the picture's text (`lines`, their
    boxes) with its centre inside it."""
    if img is None:
        return []
    top, bottom = max(0, int(y - reach - PILL_H[1] / 2)), min(img.height, int(y + reach + PILL_H[1] / 2) + 1)
    if bottom - top < PILL_H[0]:
        return []
    band = img.crop((0, top, img.width, bottom))
    mask = _green(band)
    columns = mask.resize((mask.width, 1), Image.BOX).tobytes()  # (one byte a column: mode L)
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
    texts = [(lx + lw / 2, ly + lh / 2) for lx, ly, lw, lh in lines]
    found: list[Rect] = []
    for left, upper, right, lower in _tracks(mask, runs):
        w, h = right - left, lower - upper
        if not (PILL_W[0] <= w <= PILL_W[1] and PILL_H[0] <= h <= PILL_H[1] and PILL_ASPECT[0] <= w / h <= PILL_ASPECT[1]):
            continue
        if abs(top + upper + h / 2 - y) > reach or _fill(mask, (left, upper, right, lower)) < PILL_FILL:
            continue
        rect = (float(left), float(top + upper), float(w), float(h))
        if any(rect[0] <= cx <= rect[0] + w and rect[1] <= cy <= rect[1] + h for cx, cy in texts):
            continue  # (a word inside: a button or a badge)
        if knob(img, rect) is None:
            continue
        found.append(rect)
    return found


def _tracks(mask: "Image.Image", runs: "list[tuple[int, int]]") -> "list[tuple[int, int, int, int]]":
    """(CodeRabbit, PR #32) The boxes (left, upper, right, lower) of the green in each run of columns, split where rows
    with no green lie between (ROW_GAP of them): two switches one above the other in the same columns (rows 44 pt
    apart) are two tracks, never one box too tall for a switch."""
    boxes: "list[tuple[int, int, int, int]]" = []
    for x0, x1 in runs:
        part = mask.crop((x0, 0, x1, mask.height))
        rows = part.resize((1, part.height), Image.BOX).tobytes()
        start = gap = None
        for y, value in enumerate([*rows, 0]):
            if value > 0:
                start = y if start is None else start
                gap = None
            elif start is not None:
                gap = y if gap is None else gap
                if y - gap >= ROW_GAP or y == len(rows):
                    box = part.crop((0, start, part.width, gap)).getbbox()
                    if box is not None:
                        boxes.append((x0 + box[0], start + box[1], x0 + box[2], start + box[3]))
                    start = gap = None
    return boxes


def knob(img: "Image.Image", rect: Rect) -> str | None:
    """(PF3b) The end of a green track where an on switch's knob sits ("right" or "left"): a white disc about the track's
    height there (KNOB_WHITE of its inner square bright), and green over KNOB_GREEN of the rest of the track. None: no
    knob (a button, a badge)."""
    x, y, w, h = rect
    mask = _green(img.crop((int(x), int(y), int(x + w), int(y + h))))
    for end in ("right", "left"):
        kx = x + w - h if end == "right" else x
        inner = img.crop((int(kx + h * 0.3), int(y + h * 0.3), int(kx + h * 0.7) + 1, int(y + h * 0.7) + 1))
        if inner.width < 2 or inner.height < 2:
            continue
        bright = inner.convert("L").point(lambda v: 255 if v >= KNOB_BRIGHT else 0)
        white = _fill(bright, (0, 0, bright.width, bright.height))
        rest = (0, int(h * 0.3), int(w - h), int(h * 0.7)) if end == "right" else (int(h), int(h * 0.3), int(w), int(h * 0.7))
        if rest[2] - rest[0] < 2:
            continue
        if white >= KNOB_WHITE and _fill(mask, rest) >= KNOB_GREEN:
            return end
    return None


def is_on(img: "Image.Image | None", rect: Rect) -> bool | None:
    """The state the picture shows of the switch track at `rect`: True green (on, PILL_FILL of it), False none of it green
    (OFF_FILL at most), None no picture or in between (the knob sliding, a page moving: judge again later)."""
    if img is None:
        return None
    x, y, w, h = rect
    box = (max(0, int(x)), max(0, int(y)), min(img.width, int(x + w)), min(img.height, int(y + h)))
    if box[2] <= box[0] or box[3] <= box[1]:
        return None
    part = _green(img.crop(box))
    share = _fill(part, (0, 0, part.width, part.height))
    return True if share >= PILL_FILL else False if share <= OFF_FILL else None
