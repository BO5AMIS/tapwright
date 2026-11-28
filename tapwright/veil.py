"""(2.1.0 round PF2) A system layer over the app in the screen's picture: a notification banner, a timer's or a call's
banner, Notification Center, Control Center or the lock screen's style of overlay. Their text is another app's (a
message's sender and preview) and never reaches an answer: lines inside a detected layer are cut before they become o
refs, change lines, {text} targets or anything an answer keeps (the guide's rule: no private content of other apps; and
no words of another app's in the agent's context to follow).

Several cheap signals, each enough on its own (the caller combines them, Daemon._veil):

- the hit test's witness: the session's latest banner verdict was "over" a moment ago (Session.banner_said; asked by a
  touch's gate, never asked here: a question to a slow app holds the runner);
- a plate in the picture: a panel in the top band whose two sides sit at the banner's margins (plate());
- a full overlay: the lock screen's large clock in the top of the picture (overlay());
- lines that appeared in the top band that nothing the agent did explains (appeared()): fail closed.

A layer with a box cuts the lines inside it; one with none cuts every line of the top band (status bar to TOP_BAND);
a whole one cuts every line. Nothing here keeps a line's text: what is remembered between answers is a keyed digest of
it and its place (Mark), so a banner's words never sit in a view either."""
from __future__ import annotations

import dataclasses
import hashlib
import os
import re
from typing import Callable, Iterable

from PIL import Image, ImageStat

from . import ocr, ui

# points from the top: where a banner, a timer's or a call's banner, or a pulled-down panel's top shows over an app.
# A layer that can't be bounded cuts every line above it
TOP_BAND = 220.0
# (round G, phone 2026-11-27, iOS 26.5) an ordinary banner's plate: [8, 56, 414, 73] on a 430 pt wide screen, so 8 pt in
# from each side. The sides are looked for there: OUTER is the screen's edge strip beside the plate, INNER a strip just
# inside it (an app's inset card sits 16 pt or more in: its edge falls between the two, so it shows no side here)
PLATE_OUTER, PLATE_INNER = (1.0, 5.0), (10.0, 14.0)
PLATE_MIN_H, PLATE_MAX_H = 40.0, 180.0  # a plate's height in points (one to three lines of text, a timer's controls)
PLATE_STEP = 2.0  # points between the rows looked at
PLATE_GAP = 2  # rows in a run that may show no side (a row of text touching the edge strip)
PLATE_CONTRAST = 10  # grey levels between the strip beside a plate and the strip inside it
PLATE_SAME_SIDES = 14  # grey levels the two inner strips may differ by (one plate, one material)
PLATE_PAD = 12.0  # points added above and below a plate found: its rounded corners (no side shows there), a line on its edge
# the lock screen's clock, also shown at the top of Notification Center: a time in the top 45 % of the screen, drawn at
# least this tall (an app's own times are far smaller)
CLOCK_MIN_H = 48.0
CLOCK_TOP_SHARE = 0.45
_CLOCK = re.compile(r"^\s*\d{1,2}\s*[:.٫]\s*\d{2}\s*$")
# how near (points, both axes) a line now must be to one before to be the same line (as daemon.PICTURE_SAME)
SAME_PLACE = 12.0
# the hit test's "over" stands this long for a picture answer (a banner shows about five seconds; BANNER_WAIT is 8)
WITNESS_FOR = 8.0

# a key for this process only: a Mark's digest can't be looked up against a list of likely words elsewhere
_KEY = os.urandom(16)


@dataclasses.dataclass(frozen=True)
class Veil:
    """A system layer over the app. `box` (x, y, w, h in points) is the layer's region; None: it can't be bounded, every
    line of the top band is cut. `whole`: it covers the app (Notification Center, Control Center, the lock screen):
    every line is cut. `why` names the signal (traces and tests; never any text). `by`: the marks of the lines it was
    found by, when it was found by their appearing (it stays found while one of them is still there)."""
    box: "tuple[float, float, float, float] | None"
    why: str
    whole: bool = False
    by: "tuple[Mark, ...]" = ()

    def covers(self, rect: "tuple[float, float, float, float]") -> bool:
        """Is a line with this rect (x, y, w, h) inside the layer: its centre in the box, or (no box) its top above
        TOP_BAND?"""
        if self.whole:
            return True
        x, y, w, h = rect
        if self.box is None:
            return y < TOP_BAND
        bx, by, bw, bh = self.box
        cx, cy = x + w / 2, y + h / 2
        return bx <= cx <= bx + bw and by <= cy <= by + bh

    def covers_point(self, at: "tuple[float, float]") -> bool:
        return self.covers((at[0], at[1], 0.0, 0.0))


@dataclasses.dataclass(frozen=True)
class Mark:
    """A line remembered without its text: a keyed digest of its words (as ui.norm_text has them) and its place."""
    digest: bytes
    rect: "tuple[float, float, float, float]"

    def center(self) -> "tuple[float, float]":
        x, y, w, h = self.rect
        return x + w / 2, y + h / 2


def mark(line: "ocr.Seen") -> Mark:
    words = ui.norm_text(line.text).encode("utf-8")
    return Mark(hashlib.blake2b(words, digest_size=12, key=_KEY).digest(), tuple(line.rect))  # type: ignore[arg-type]


def marks(lines: "Iterable[ocr.Seen]") -> "tuple[Mark, ...]":
    return tuple(mark(line) for line in lines)


def _near(a: "tuple[float, float]", b: "tuple[float, float]") -> bool:
    return abs(a[0] - b[0]) < SAME_PLACE and abs(a[1] - b[1]) < SAME_PLACE


def matches(line: "ocr.Seen", known: "Iterable[Mark]") -> bool:
    """Is this line one of `known`: the same words at about the same place? (A line read a letter otherwise is not: it
    counts as new, which only ever cuts more.)"""
    m = mark(line)
    return any(k.digest == m.digest and _near(k.center(), line.center) for k in known)


def in_band(line: "ocr.Seen") -> bool:
    return line.rect[1] < TOP_BAND


def overlay(lines: "Iterable[ocr.Seen]", screen: "tuple[float, float]") -> bool:
    """Does the picture show the lock screen's large clock near its top (the lock screen, Notification Center pulled
    over the app)? A time like 9:41, drawn at least CLOCK_MIN_H tall, its centre in the top CLOCK_TOP_SHARE."""
    height = max(screen) if screen else 0.0
    for line in lines:
        _, y, _, h = line.rect
        if h >= CLOCK_MIN_H and height and y + h / 2 <= height * CLOCK_TOP_SHARE and _CLOCK.match(line.text):
            return True
    return False


def _column(img: Image.Image, x0: float, x1: float, y0: float, y1: float, sx: float, sy: float) -> float | None:
    """The mean grey of the image over a strip given in points (at least one pixel each way)."""
    left, right = int(x0 * sx), max(int(x0 * sx) + 1, int(round(x1 * sx)))
    top, bottom = int(y0 * sy), max(int(y0 * sy) + 1, int(round(y1 * sy)))
    right, bottom = min(right, img.width), min(bottom, img.height)
    if right <= left or bottom <= top:
        return None
    return float(ImageStat.Stat(img.crop((left, top, right, bottom))).mean[0])


def plate(picture: "Image.Image | None", screen: "tuple[float, float]") -> "tuple[float, float, float, float] | None":
    """A banner's plate in the top band of an upright picture: a run of rows PLATE_MIN_H to PLATE_MAX_H tall where both
    sides show an edge at the banner's margin (the strip beside it unlike the strip inside it, the two inner strips
    alike), ending inside the band. Its box in points, padded (PLATE_PAD), or None. Any picture size: it is scaled to
    the screen's points. Landscape, or no picture: None (the other signals stand)."""
    if picture is None or not screen or not screen[0] or not screen[1] or screen[0] > screen[1]:
        return None
    try:
        img = picture if picture.mode == "L" else picture.convert("L")
    except Exception:  # noqa: BLE001 - a picture that can't be read shows no plate
        return None
    width, height = screen
    sx, sy = img.width / width, img.height / height
    if img.width < 20 or img.height < 40:
        return None
    rows: list[tuple[float, bool]] = []
    y = 0.0
    while y < TOP_BAND + PLATE_STEP * 3:
        y1 = y + PLATE_STEP
        lo, li = _column(img, *PLATE_OUTER, y, y1, sx, sy), _column(img, *PLATE_INNER, y, y1, sx, sy)
        ro = _column(img, width - PLATE_OUTER[1], width - PLATE_OUTER[0], y, y1, sx, sy)
        ri = _column(img, width - PLATE_INNER[1], width - PLATE_INNER[0], y, y1, sx, sy)
        side = (None not in (lo, li, ro, ri)
                and abs(lo - li) >= PLATE_CONTRAST and abs(ro - ri) >= PLATE_CONTRAST  # type: ignore[operator]
                and abs(li - ri) <= PLATE_SAME_SIDES)  # type: ignore[operator]
        rows.append((y, side))
        y = y1
    run_start: float | None = None
    gap = 0
    last = 0.0
    for y, side in [*rows, (rows[-1][0] + PLATE_STEP, False)] if rows else []:
        if side:
            if run_start is None:
                run_start = y
            last, gap = y + PLATE_STEP, 0
            continue
        if run_start is None:
            continue
        gap += 1
        if gap <= PLATE_GAP and y < TOP_BAND + PLATE_STEP * 2:
            continue
        tall = last - run_start
        if PLATE_MIN_H <= tall <= PLATE_MAX_H and last <= TOP_BAND:
            top = max(0.0, run_start - PLATE_PAD)
            return (0.0, top, width, min(TOP_BAND, last + PLATE_PAD) - top)
        run_start, gap = None, 0
    return None


def appeared(before: "Iterable[Mark]", before_below: "list[ocr.Seen]", now: "list[ocr.Seen]",
             same: "Callable[[ocr.Seen, ocr.Seen], bool]", before_shown: "Iterable[ocr.Seen]" = ()) -> "list[ocr.Seen]":
    """The lines of the top band now that weren't there before (`before`: the band's marks of the last answer, or
    `before_shown`: the lines it listed, matched by `same`, so a letter read otherwise is the same line), when the rest
    of the screen stayed (most of the lines below the band before, `before_below`, are still there: `same` says whether
    two lines are one). A new screen explains a new top; so does a screen that had no lines below the band and has
    some now. Empty: nothing unexplained."""
    known = tuple(before)
    shown = [line for line in before_shown if in_band(line)]
    below_now = [line for line in now if not in_band(line)]
    if before_below:
        kept = sum(1 for old in before_below if any(same(old, line) for line in below_now))
        if kept * 2 < len(before_below):
            return []  # (another screen, or most of it moved: the agent's move explains its top)
    elif below_now:
        return []
    return [line for line in now if in_band(line) and not matches(line, known)
            and not any(same(old, line) for old in shown)]


def cut(lines: "list[ocr.Seen]", veil: "Veil | None") -> "tuple[list[ocr.Seen], list[ocr.Seen]]":
    """(the lines kept, the lines cut) by the layer."""
    if veil is None:
        return list(lines), []
    kept = [line for line in lines if not veil.covers(line.rect)]
    return kept, [line for line in lines if veil.covers(line.rect)]
