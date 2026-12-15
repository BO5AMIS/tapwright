"""(2.1.0 rounds PF2, PF2b, PF2c) A system layer over the app in the screen's picture: a notification banner, a timer's or
a call's banner, Notification Center, Control Center or the lock screen's style of overlay. Their text is another app's (a
message's sender and preview) and never reaches an answer, and the picture an answer sends has it blacked out (the
guide's rule: no private content of other apps; and no words of another app's in the agent's context to follow).

(PF2c, the lead's rule, stated once; PF2d) Text in the top band of a picture answer (the status bar to TOP_BAND points;
TOP_BAND_LANDSCAPE in landscape) is shown only when it is proven the app's own: the app's own tree says it there, or it
was seen at the same place in a read of this app with no layer signal at least daemon.OWN_AGE s before, or the agent's
touch aimed at its box and it stands in place on a screen that stayed (stayed(), in_place()), or it is the agent's typing.
Everything else in the band is cut, and painted black in the picture sent. The detectors below only ever add cuts (and a
read with a layer signal proves none of its lines, and unlearns those its region covers):

- the hit test at the status bar's clock, asked once in a call (Session.clock_layer): SpringBoard's whole screen there
  is Notification Center or Control Center; a banner's or a call's frame there is a layer's region;
- the hit test's witness: a touch's gate said "over" a moment ago (Session.banner_said, with the hit's frame);
- a plate in the picture: a panel whose two sides sit at a banner's margins (plate()) starting where a banner starts,
  of any contrast; lower down only with new text inside it;
- the lock screen's large centred clock with a short centred line beside it, in any language (overlay());
- the lines of the agent's last answer's layer still there, and lines that appeared in the band while the rest of the
  screen stayed (appeared()).

No capture of the text's own moment at all: the top band is cut whatever was proven. Nothing here keeps a line's text:
what is remembered between answers is a keyed digest of it, its length and its place (Mark)."""
from __future__ import annotations

import dataclasses
import hashlib
import io
import os
import re
from typing import Callable, Iterable

from PIL import Image, ImageChops, ImageDraw

from . import ocr, ui

# points from the top: where a banner, a timer's or a call's banner, or a pulled-down panel's top shows over an app in
# portrait. A layer that can't be bounded cuts every line whose centre lies above it
TOP_BAND = 220.0
# (PF2b, review PF2 finding 6) in landscape a banner is a narrow plate from the screen's top edge: the band is a fixed
# height in points there too, not a share of the screen (220 pt was more than half of a landscape screen)
TOP_BAND_LANDSCAPE = 120.0
# (round G, phone 2026-11-27, iOS 26.5) an ordinary banner's plate: [8, 56, 414, 73] on a 430 pt wide screen, 8 pt in from
# each side; a timer's [11, 11, 408, 490], 11 pt in. Looked for at one scale (one pixel per point, PF2b): OUTER is the
# screen's edge strip beside the plate, INNER a strip just inside both margins, read as two halves that must be alike (an
# app's card 16 pt in has its edge inside the strip: the halves differ, no side shows)
PLATE_OUTER, PLATE_INNER = (1.0, 5.0), (12.0, 16.0)
PLATE_MIN_H, PLATE_MAX_H = 40.0, 180.0  # a plate's height in points (one to three lines of text, a timer's controls)
PLATE_STEP = 2.0  # points between the rows looked at
PLATE_GAP = 2  # rows in a run that show neither a side nor the plate's own grey (a row of text touching the strip)
PLATE_CONTRAST = 5  # grey levels between the strip beside a plate and the strip inside it (a light banner on white: 6-27)
PLATE_STRONG = 12  # a plate this far from what is beside it, starting where a banner starts, counts on its own
PLATE_TOP_MAX = 72.0  # points: where a banner's plate starts at the latest (an ordinary one at 56, a timer's at 11)
PLATE_HALVES = 4  # grey levels the two halves of one inner strip may differ by (the plate is one material across it)
PLATE_SAME_SIDES = 14  # grey levels the two inner strips may differ by (one plate, one material)
PLATE_HOLD = 4  # a row with no contrast (the app's top crossing the plate's grey) continues a plate this near its grey
PLATE_MIN_SIDES = 6  # rows that show both sides at least (12 pt)
PLATE_PAD = 12.0  # points added above and below a plate found: its rounded corners (no side shows there), a line on its edge
# lines that appeared: the box cut around them (points above and below; it spans the screen's width, as a banner does)
APPEARED_PAD = 14.0
# a line now at the place of a line of the app's before, as a changed count or a rotating promo is: the same row (its
# centre within SAME_ROW, its height within SAME_HEIGHT) and one edge or the centre within SAME_EDGE (PF2b, finding 6)
SAME_ROW, SAME_HEIGHT, SAME_EDGE = 4.0, 6.0, 8.0
SAME_WIDTH = 0.35  # (and its width within this share of the wider one, or 2 * SAME_EDGE)
SAME_CHARS = 3  # (PF2c, review PF2b L9) characters a line in place may differ by from the one before (or half of that one's)
APPEARED_NEAR = 40.0  # points: a line in place is new after all when another new line sits this near it (a banner's)
# the lock screen's clock, also shown at the top of Notification Center: a time in the top 45 % of the screen, drawn at
# least this tall. (PF2b, finding 7) iOS 26's glass clock is read without its colon now and then ("941")
CLOCK_MIN_H = 48.0
CLOCK_TOP_SHARE = 0.45
_CLOCK = re.compile(r"^\s*\d{1,2}\s*[:.٫]?\s*\d{2}\s*$")
DATE_NEAR = 90.0  # points between the clock and the date line above or below it
# (PF2c, review PF2b finding 8) the date line, in any language: a short line centred over or under the clock (its centre
# within CENTRED of the clock's), lower than half the clock, no wider than DATE_WIDE of the screen; the clock is centred on
# the screen too (its centre within CENTRED of the screen's middle)
CENTRED = 24.0
DATE_WIDE = 0.8
# a hit frame this much of the screen (both ways) is a layer over the whole app (Notification Center, Control Center)
WHOLE_SHARE = 0.9
# how near (points, both axes) a line now must be to one before to be the same line (as daemon.PICTURE_SAME)
SAME_PLACE = 12.0
# (PF2e, the lead's decision 5) seconds a banner may rest at its place, the one constant for it: an ordinary banner shows
# about five seconds; nobody measured the longest yet (the phone's measurement may set it: the longest plus 2 s). It is
# the age rule's (daemon.OWN_AGE), the carry's (daemon.VEIL_CARRY), the hit test's witness (WITNESS_FOR) and the touch's
# banner wait (session.BANNER_WAIT)
BANNER_REST = 8.0
# the hit test's "over" stands this long for a picture answer
WITNESS_FOR = BANNER_REST
# (PF2e, the lead's decision 7) a line of this many characters or more read one letter otherwise (one edit) is the same
# line for the age rule: one misread doesn't restart it
MISREAD_MIN = 6

# (2.1.0 round PF4, findings 1 and 3) a line that holds still: the same words, its box within STILL_BOX points each way,
# and the picture around its box (STILL_PAD points around it, at one pixel per point) alike within STILL_TOLERANCE grey
# levels, in reads at most STILL_GAP s apart. A banner's line over it, or a neighbour line within STILL_PAD that
# changed, changes those pixels. (PF4b, review PF4 H2: not always a second preview under a banner's sender, whose ink
# may lie outside the sender's patch; the block rule below judges that case)
STILL_PAD = 6.0
STILL_BOX = 4.0
STILL_TOLERANCE = 24
STILL_GAP = 3.0
# (2.1.0 round PF5, phone session 2: a header's lines read in some reads and not in others) a run goes on across at most
# this many reads in a row that don't read its line, while each of them shows the picture around its box unchanged (no
# other line there, no sign but the carry): the line is there and only its words went unread. Read again with the same
# words in its box, it keeps its first time; a line that left changed those pixels and begins anew. (PF5b, review PF5
# L2) And at most STILL_DROPOUT s since the line was last read (StillLine.read_at; a missed read doesn't move it): two
# reads each at most STILL_GAP after the one before, so the stream's witness, which lets a run go on across a longer gap
# (StillWatch.bridges), never stretches a dropout further. At the agent's pace (a look every 1.5 s; 1.8 s in phone
# session 2's s2a4) two missed reads are 3-3.6 s without the words. The guard each missed read checks is the pixels: a
# line that left, or a layer over it, changes them and ends the run
STILL_MISSES = 2
STILL_DROPOUT = STILL_MISSES * STILL_GAP
# seconds: a line that first held still within this long of a layer's sign, while new to the band, came with that layer
# (a banner's own lines): the group rule judges it, never its stillness alone
STILL_SIGN = 1.0
# (2.1.0 round PF4b, review PF4 H2, the lead's decision) lines stacked as one block of text (a banner's sender over its
# preview): their left edges within STACK_EDGE points and the gap between their boxes under STACK_GAP points. They hold
# still as one: a new, changed or gone line in the block restarts every run in it (a line's box holds its ascenders'
# and descenders' room, so a second preview under an unchanged sender need not touch the sender's own pixels)
STACK_EDGE = 4.0
STACK_GAP = 12.0
# (2.1.0 round PF4d, review PF4b Q2, the lead's decision) or lines of about one size on neighbouring rows (the gap under
# STACK_GAP, the taller line's height at most STACK_SIZE times the shorter's), whatever their left edges: a right-aligned
# preview (a right-to-left message under a left-to-right name), one whose box starts after an emoji the OCR left out. A
# promo's taller line under a header is no block with it by size. The factor is to be measured on the phone (a banner's
# sender and preview, the app's header and its promo: phone session 2, item 4)
STACK_SIZE = 1.3
# (2.1.0 round PF4d, review PF4b Q1c, the lead's choice: privacy first) points: a line younger than OWN_AGE that nothing
# proved, of about one size (STACK_SIZE) with a sign's own line and this near that sign's region, is taken into its
# layer (cut and carried with it)
SIGN_NEAR = 40.0
# (2.1.0 round PF4b, review PF4 H4, the lead's decision) stillness witnessed between reads from the live stream's frames
# (already received, never asked for): a run goes on across a gap longer than STILL_GAP when frames were seen at least
# every WITNESS_EVERY s of it (the read's end and the next read's start included) and each was alike around the line's
# box (daemon._witness_frame: the frames' thumbs, as _alike_at compares them). Frames are looked at WITNESS_SAMPLE s
# apart at most (a thumb decode each)
WITNESS_EVERY = 1.5
WITNESS_SAMPLE = 0.5

# a key for this process only: a Mark's digest can't be looked up against a list of likely words elsewhere
_KEY = os.urandom(16)

Rect = "tuple[float, float, float, float]"


def band(screen: "tuple[float, float] | None") -> float:
    """The top band's height in points: TOP_BAND upright, TOP_BAND_LANDSCAPE in landscape."""
    return TOP_BAND_LANDSCAPE if screen and screen[0] > screen[1] else TOP_BAND


UNPROVEN = "unproven"
# (2.2.0) the phone's owner started the service with `tapwright serve --privacy off`: no layer is found, nothing cut
OFF = "privacy off"


@dataclasses.dataclass(frozen=True)
class Veil:
    """A system layer over the app. `box` (x, y, w, h in points) is the layer's region; None: it can't be bounded, every
    line of the top band (`reach` points) is cut. `whole`: it covers the app (Notification Center, Control Center, the
    lock screen): every line is cut. `why` names the signal (traces and tests; never any text). `by`: the marks of the
    lines it was found by, when it was found by their appearing. `spare` (PF3b, review PF3 finding 6; PF2c): the boxes
    of the fields the agent typed into and of the lines proven the app's own: a line with its centre in one is shown,
    and the picture keeps it (mask paints around it). `why` UNPROVEN: no detector found anything, the band is cut by the
    rule alone (text not proven the app's own)."""
    box: "tuple[float, float, float, float] | None"
    why: str
    whole: bool = False
    by: "tuple[Mark, ...]" = ()
    reach: float = TOP_BAND
    spare: "tuple[tuple[float, float, float, float], ...]" = ()
    # (PF2d) the rows (top, bottom in points) where a detector found a layer: a line of the app's own top lying there is
    # unproven again (the lead's decision 1); `held`: the bottom of a layer known from a hit's frame (a timer's 490 pt
    # banner), kept as a cut while the clock gives no word (decision 7, review PF2c finding 5); 0: none
    signs: "tuple[tuple[float, float], ...]" = ()
    held: float = 0.0
    # (PF4) what the read's judging found of each line's stillness, for the daemon's still tracker (daemon.StillJudged;
    # None: nothing judged on a picture). Never compared: two layers are alike by what they cut
    judged: object = dataclasses.field(default=None, compare=False, repr=False)
    # (CodeRabbit, PR #32) the boxes of the lines this layer withholds (Daemon._veil): mask paints each whole, after the
    # spared boxes (a proven line's box overlapping a withheld line restores none of its pixels, and a withheld line
    # across the region's edge is painted below it too). Never compared, as `judged`
    withheld: "tuple[tuple[float, float, float, float], ...]" = dataclasses.field(default=(), compare=False, repr=False)
    # (CodeRabbit, PR #32) the band's own edge (band()), for a layer with no box: a line whose top is above it is the
    # band's (in_band), its centre below the edge or not; 0: none (a line is judged by its centre against `reach` only)
    edge: float = 0.0
    # (CodeRabbit, PR #32) a hit frame's layer whose text cut ends at the app's first line read again inside it: the
    # picture is painted down to the frame's bottom (`paint_to`; 0: to `reach`), but for `shown`, the boxes of the lines
    # the answer lists there (the text cut is unchanged: covers() never looks at either)
    paint_to: float = 0.0
    shown: "tuple[tuple[float, float, float, float], ...]" = dataclasses.field(default=(), compare=False, repr=False)
    # (2.2.0 round 3, review 220b M1) a layer found with privacy off (`tapwright serve --privacy off`): the lines it
    # covers are listed, marked as the system's, and the picture is sent as taken; but it is the touch and match side's
    # layer as with privacy on (cut() and covers() unchanged): its lines are never a ref, a {text}, wait_for, if or
    # expect match or the app's back button, and an o ref it covers is refused covered
    listed: bool = False

    @property
    def signal(self) -> bool:
        """(PF2c) Did a detector find a layer (not only the rule's cut of text not proven the app's own)?"""
        return self.why not in (UNPROVEN, OFF)

    def region(self, screen: "tuple[float, float]") -> "tuple[float, float, float, float]":
        """The region the layer covers, in points: its box, the band, or the whole screen."""
        if self.whole:
            return 0.0, 0.0, float(screen[0]), float(screen[1])
        if self.box is not None:
            return self.box
        return 0.0, 0.0, float(screen[0]), self.reach

    def covers(self, rect: "tuple[float, float, float, float]") -> bool:
        """Is a line with this rect (x, y, w, h) inside the layer? One rule for lines and points (PF2b, review PF2 L12):
        its centre in the box, or (no box) above the band's reach; (CodeRabbit, PR #32) or its top above the band's own
        `edge`, as in_band has it: a line that begins inside the band is the band's, its centre below the edge or not."""
        if self.whole:
            return True
        x, y, w, h = rect
        cx, cy = x + w / 2, y + h / 2
        if any(sx <= cx <= sx + sw and sy <= cy <= sy + sh for sx, sy, sw, sh in self.spare):
            return False
        if self.box is None:
            return cy < self.reach or y < self.edge
        bx, by, bw, bh = self.box
        return bx <= cx <= bx + bw and by <= cy <= by + bh

    def covers_point(self, at: "tuple[float, float]") -> bool:
        return self.covers((at[0], at[1], 0.0, 0.0))


@dataclasses.dataclass(frozen=True)
class Mark:
    """A line remembered without its text: a keyed digest of its words (as ui.norm_text has them), its place, and (PF2c,
    review PF2b L9) how many characters it has. (PF2e, decision 7) For a sighting of the age rule (own_mark): the keyed
    digests of its words with one character left out (`dels`) and with one character's place marked (`subs`), so one
    line read a letter otherwise is told by them (alike()), never by its text."""
    digest: bytes
    rect: "tuple[float, float, float, float]"
    chars: int = 0
    dels: frozenset = frozenset()
    subs: frozenset = frozenset()

    def center(self) -> "tuple[float, float]":
        x, y, w, h = self.rect
        return x + w / 2, y + h / 2


def digest(words: str) -> bytes:
    """The keyed digest of words as ui.norm_text has them (this process's key only)."""
    return hashlib.blake2b(words.encode("utf-8"), digest_size=12, key=_KEY).digest()


def mark(line: "ocr.Seen") -> Mark:
    norm = ui.norm_text(line.text)
    return Mark(digest(norm), tuple(line.rect), len(norm))  # type: ignore[arg-type]


def own_mark(line: "ocr.Seen") -> Mark:
    """(PF2e, the lead's decision 7) A sighting's mark: mark() and, for a line of MISREAD_MIN characters or more, the
    digests that tell it read one letter otherwise (one character changed, added or left out)."""
    norm = ui.norm_text(line.text)
    found = mark(line)
    if len(norm) < MISREAD_MIN:
        return found
    dels = frozenset(digest(norm[:i] + norm[i + 1:]) for i in range(len(norm)))
    subs = frozenset(digest(f"{i}\x00{norm[:i]}\x00{norm[i + 1:]}") for i in range(len(norm)))
    return dataclasses.replace(found, dels=dels, subs=subs)


def alike(a: Mark, b: Mark) -> bool:
    """(PF2e, decision 7) The same words, or (both own_mark()s of MISREAD_MIN characters or more) one edit apart: one
    character changed (the same place marked in both), added or left out (one is the other with a character left out).
    Not the place: the caller compares it."""
    if a.digest == b.digest:
        return True
    if not (a.subs and b.subs):
        return False
    if a.chars == b.chars:
        return bool(a.subs & b.subs)
    return a.digest in b.dels or b.digest in a.dels


def near(a: Mark, b: Mark) -> bool:
    """Are two marks at about the same place (SAME_PLACE both ways)?"""
    return _near(a.center(), b.center())


def marks(lines: "Iterable[ocr.Seen]") -> "tuple[Mark, ...]":
    return tuple(mark(line) for line in lines)


def joined(*groups: "Iterable[Mark]") -> "tuple[Mark, ...]":
    """The marks of every group once each, in order."""
    out: list[Mark] = []
    for group in groups:
        out.extend(m for m in group if m not in out)
    return tuple(out)


def _near(a: "tuple[float, float]", b: "tuple[float, float]") -> bool:
    return abs(a[0] - b[0]) < SAME_PLACE and abs(a[1] - b[1]) < SAME_PLACE


def matches(line: "ocr.Seen", known: "Iterable[Mark]") -> bool:
    """Is this line one of `known`: the same words at about the same place? (A line read a letter otherwise is not: it
    counts as new, which only ever cuts more.)"""
    m = mark(line)
    return any(k.digest == m.digest and _near(k.center(), line.center) for k in known)


def matches_in(line: "ocr.Seen", known: "Iterable[Mark]", layer: Veil) -> bool:
    """(PF2b, review PF2 finding 2) Is this line one of `known` by its words, anywhere inside the layer's region? A
    banner read while it slid in sits lower on the next answer: the same words in the same layer are the same line."""
    m = mark(line)
    return layer.covers(line.rect) and any(k.digest == m.digest for k in known)


def in_band(line: "ocr.Seen", screen: "tuple[float, float] | None" = None) -> bool:
    return line.rect[1] < band(screen)


def in_place(line: "ocr.Seen", known: "Iterable[Mark]") -> bool:
    """(PF2b, finding 6) Does this line sit where a line of `known` sat (the same row, one edge or the centre at the same
    place): a count that changed, a promo that turned? New words in a box that was there before are no layer's. (PF2c,
    review PF2b L9) Only when the line there before held about as much text (SAME_CHARS): a banner's sender over the
    title is another thing in that place."""
    x, y, w, h = line.rect
    chars = len(ui.norm_text(line.text))
    for k in known:
        if k.chars and abs(chars - k.chars) > max(SAME_CHARS, k.chars // 2):
            continue
        kx, ky, kw, kh = k.rect
        if abs((y + h / 2) - (ky + kh / 2)) > SAME_ROW or abs(h - kh) > SAME_HEIGHT:
            continue
        if abs(w - kw) > max(2 * SAME_EDGE, SAME_WIDTH * max(w, kw)):
            continue  # (a much wider or narrower line: another thing there, a banner's line over the title)
        if (abs(x - kx) <= SAME_EDGE or abs((x + w) - (kx + kw)) <= SAME_EDGE
                or abs((x + w / 2) - (kx + kw / 2)) <= SAME_EDGE):
            return True
    return False


def clock(lines: "Iterable[ocr.Seen]", screen: "tuple[float, float]") -> "ocr.Seen | None":
    """The lock screen's large clock near the picture's top (the lock screen, Notification Center pulled over the app):
    a time like 9:41 (or 941, its colon not read), drawn at least CLOCK_MIN_H tall, its centre in the top
    CLOCK_TOP_SHARE, centred on the screen (PF2c). An app's own large time looks the same: alone it never decides
    (PF2b, finding 7). The first of clocks()."""
    return next(iter(clocks(lines, screen)), None)


def clocks(lines: "Iterable[ocr.Seen]", screen: "tuple[float, float]") -> "list[ocr.Seen]":
    """(CodeRabbit, PR #32) Every line clock() would take, top to bottom as read: a date is looked for beside each
    (lock_clock), not only beside the first. The top share is of the displayed height (screen[1]: in landscape too)."""
    height = screen[1] if screen else 0.0
    middle = screen[0] / 2 if screen else 0.0
    out: "list[ocr.Seen]" = []
    for line in lines:
        x, y, w, h = line.rect
        if (h >= CLOCK_MIN_H and height and y + h / 2 <= height * CLOCK_TOP_SHARE
                and abs(x + w / 2 - middle) <= CENTRED and _CLOCK.match(line.text)):
            out.append(line)
    return out


def lock_clock(lines: "Iterable[ocr.Seen]", screen: "tuple[float, float]") -> "ocr.Seen | None":
    """(CodeRabbit, PR #32) The first clock (clocks()) with its date line beside it (date_near), else None."""
    lines = list(lines)
    return next((c for c in clocks(lines, screen) if date_near(lines, c, screen)), None)


def date_near(lines: "Iterable[ocr.Seen]", time_line: "ocr.Seen", screen: "tuple[float, float] | None" = None) -> bool:
    """Is there a date line just above or below the clock, as on the lock screen and Notification Center? (PF2c, review
    PF2b finding 8) In any language: a short line centred on the clock (CENTRED), lower than half of it, no wider than
    DATE_WIDE of the screen. It never decides alone: only beside a large centred clock (clock())."""
    x, y, w, h = time_line.rect
    centre = x + w / 2
    wide = (screen[0] if screen else 0.0) * DATE_WIDE
    for line in lines:
        if line is time_line or not line.text.strip():
            continue
        lx, ly, lw, lh = line.rect
        if not (y - DATE_NEAR <= ly + lh <= y + 4 or y + h - 4 <= ly <= y + h + DATE_NEAR):
            continue
        if abs(lx + lw / 2 - centre) <= CENTRED and lh * 2 < h and (not wide or lw <= wide):
            return True
    return False


def overlay(lines: "Iterable[ocr.Seen]", screen: "tuple[float, float]") -> bool:
    """The lock screen's clock with its date line: a whole overlay by the picture alone."""
    return lock_clock(lines, screen) is not None


def whole_frame(frame: "Iterable[float] | None", screen: "tuple[float, float]") -> bool:
    """Does a hit's frame (x, y, w, h in portrait points) cover the whole screen (Notification Center, Control Center)?"""
    if frame is None or not screen:
        return False
    try:
        x, y, w, h = (float(v) for v in frame)
    except (TypeError, ValueError):
        return False
    pw, ph = min(screen), max(screen)
    return x <= 1 and y <= 1 and w >= pw * WHOLE_SHARE and h >= ph * WHOLE_SHARE


def padded(frame: "Iterable[float]", screen: "tuple[float, float]") -> "tuple[float, float, float, float] | None":
    """A hit's frame as a layer's box: the screen's width, PLATE_PAD above and below. None for a frame that can't be read."""
    try:
        _, y, _, h = (float(v) for v in frame)
    except (TypeError, ValueError):
        return None
    top = max(0.0, y - PLATE_PAD)
    return 0.0, top, float(screen[0]), y + h + PLATE_PAD - top


@dataclasses.dataclass(frozen=True)
class Plate:
    """A banner's plate found in a picture: its box (padded), the median contrast of its sides, where it starts."""
    box: "tuple[float, float, float, float]"
    contrast: float
    top: float

    @property
    def strong(self) -> bool:
        """Does it count on its own: clear contrast, starting where a banner starts? (PF2b, finding 5: an app's own card
        8 pt in, lower down, needs a second signal.)"""
        return self.contrast >= PLATE_STRONG and self.top <= PLATE_TOP_MAX

    @property
    def at_banner(self) -> bool:
        """(PF2c, review PF2b finding 2) Does it start where a banner starts? Then it is a layer signal whatever its
        contrast (an app's own faint card there is cut too: the cost of failing closed)."""
        return self.top <= PLATE_TOP_MAX


def _profile(img: Image.Image, x0: float, x1: float, rows: int) -> "list[float]":
    """The mean grey of a strip (points, at one pixel per point) for each of `rows` rows: one crop and one resize."""
    left, right = int(x0), max(int(x0) + 1, int(round(x1)))
    strip = img.crop((left, 0, min(right, img.width), img.height)).resize((1, rows), Image.BOX)
    return [float(strip.getpixel((0, i))) for i in range(rows)]  # type: ignore[arg-type]


def plate(picture: "Image.Image | None", screen: "tuple[float, float]") -> "Plate | None":
    """A banner's plate in the top band of an upright picture: a run of rows PLATE_MIN_H to PLATE_MAX_H tall where both
    sides show an edge at a banner's margin (the strip beside it unlike the strip inside it, the inner strips alike and
    each one material), ending inside the band; rows where the app's top crosses the plate's grey continue it. Judged at
    one scale (the picture is made one pixel per point first). Landscape, or no picture: None (the other signals stand)."""
    if picture is None or not screen or not screen[0] or not screen[1] or screen[0] > screen[1]:
        return None
    try:
        img = picture if picture.mode == "L" else picture.convert("L")
        width, height = screen
        reach = TOP_BAND + PLATE_STEP * 4
        if img.width < 20 or img.height < 40:
            return None
        img = img.crop((0, 0, img.width, min(img.height, int(round(reach * img.height / height))))).resize(
            (max(20, int(round(width))), max(1, int(round(reach)))), Image.BOX)
    except Exception:  # noqa: BLE001 - a picture that can't be read shows no plate
        return None
    rows = max(1, int(reach / PLATE_STEP))
    lo = _profile(img, *PLATE_OUTER, rows)
    mid = (PLATE_INNER[0] + PLATE_INNER[1]) / 2
    l1, l2 = _profile(img, PLATE_INNER[0], mid, rows), _profile(img, mid, PLATE_INNER[1], rows)
    ro = _profile(img, width - PLATE_OUTER[1], width - PLATE_OUTER[0], rows)
    r1, r2 = _profile(img, width - PLATE_INNER[1], width - mid, rows), _profile(img, width - mid, width - PLATE_INNER[0], rows)

    start: float | None = None
    last, gap, sides, grey = 0.0, 0, 0, 0.0
    contrasts: list[float] = []

    def found() -> "Plate | None":
        tall = last - (start or 0.0)
        if start is None or sides < PLATE_MIN_SIDES or not PLATE_MIN_H <= tall <= PLATE_MAX_H or last > TOP_BAND + 2 * PLATE_STEP:
            return None
        top = max(0.0, start - PLATE_PAD)
        ordered = sorted(contrasts)
        # (its box is not cut at the band: a fifth line of a banner reaching below it is the banner's too)
        return Plate((0.0, top, float(width), last + PLATE_PAD - top), ordered[len(ordered) // 2], start)

    for i in range(rows + 1):
        y = i * PLATE_STEP
        if i < rows:
            li, ri = (l1[i] + l2[i]) / 2, (r1[i] + r2[i]) / 2
            one = abs(l1[i] - l2[i]) <= PLATE_HALVES and abs(r1[i] - r2[i]) <= PLATE_HALVES and \
                abs(li - ri) <= PLATE_SAME_SIDES
            contrast = min(abs(lo[i] - li), abs(ro[i] - ri))
            side = one and contrast >= PLATE_CONTRAST
            holds = one and start is not None and abs((li + ri) / 2 - grey) <= PLATE_HOLD
        else:
            side = holds = False
        if side:
            if start is None:
                start, sides, contrasts, grey = y, 0, [], (li + ri) / 2
            grey = (grey * sides + (li + ri) / 2) / (sides + 1)
            sides += 1
            contrasts.append(contrast)
            last, gap = y + PLATE_STEP, 0
            continue
        if start is None:
            continue
        if holds:
            continue
        gap += 1
        if gap <= PLATE_GAP and i < rows:
            continue
        got = found()
        if got is not None:
            return got
        start, gap = None, 0
    return None


def points(img: "Image.Image | None", screen: "tuple[float, float]", reach: float) -> "Image.Image | None":
    """(PF4) The top of an upright picture at one pixel per point, grey: the rows down to `reach` + STILL_PAD points.
    None: no picture, landscape, or one that can't be read (nothing holds still then)."""
    if img is None or not screen or not screen[0] or not screen[1] or screen[0] > screen[1]:
        return None
    try:
        grey = img if img.mode == "L" else img.convert("L")
        width, height = screen
        rows = min(height, reach + STILL_PAD)
        if grey.width < 20 or grey.height < 40:
            return None
        return grey.crop((0, 0, grey.width, min(grey.height, int(round(rows * grey.height / height))))).resize(
            (max(1, int(round(width))), max(1, int(round(rows)))), Image.BOX)
    except Exception:  # noqa: BLE001 - a picture that can't be read holds nothing still
        return None


def patch(top: "Image.Image | None", rect: "tuple[float, float, float, float]") -> "Image.Image | None":
    """(PF4) The picture around a line's box (STILL_PAD points around it) in points(): None when it can't be cut."""
    if top is None:
        return None
    x, y, w, h = rect
    box = (max(0, int(x - STILL_PAD)), max(0, int(y - STILL_PAD)), min(top.width, int(round(x + w + STILL_PAD))),
           min(top.height, int(round(y + h + STILL_PAD))))
    if box[2] <= box[0] or box[3] <= box[1] or y + h > top.height:
        return None
    return top.crop(box)


def patch_alike(a: "Image.Image | None", b: "Image.Image | None") -> bool:
    """(PF4) Two patches of one place alike: the same size, no pixel more than STILL_TOLERANCE grey levels apart."""
    if a is None or b is None or a.size != b.size:
        return False
    try:
        return ImageChops.difference(a, b).getextrema()[1] <= STILL_TOLERANCE
    except Exception:  # noqa: BLE001 - patches that can't be compared are unlike
        return False


def same_box(a: "tuple[float, float, float, float]", b: "tuple[float, float, float, float]") -> bool:
    """(PF4) One box read twice: each of its x, y, width and height within STILL_BOX points."""
    return all(abs(p - q) <= STILL_BOX for p, q in zip(a, b))


def stacked(a: "tuple[float, float, float, float]", b: "tuple[float, float, float, float]") -> bool:
    """(PF4b, H2; PF4d, Q2) Are two boxes lines of one block: the gap between them under STACK_GAP, and their left edges
    within STACK_EDGE or their heights within a factor STACK_SIZE (one size)? (Review PF4d M1) One size counts only
    between rows: two lines of one row (each one's middle within the other's height) are never one block by size, so a
    header with a changing item on its row (an ETA, a count) is still proven by itself."""
    gap = max(a[1], b[1]) - min(a[1] + a[3], b[1] + b[3])
    if gap >= STACK_GAP:
        return False
    one_row = abs((a[1] + a[3] / 2) - (b[1] + b[3] / 2)) < min(a[3], b[3]) / 2
    return abs(a[0] - b[0]) <= STACK_EDGE or (not one_row and same_size(a[3], b[3]))


def same_size(a: float, b: float) -> bool:
    """(PF4d, review PF4b Q2 and Q1c) Two line heights of about one size: the taller at most STACK_SIZE times the
    shorter (both above nothing)."""
    low, high = sorted((a, b))
    return low > 0 and high <= low * STACK_SIZE


def blocks(rects: "list[tuple[float, float, float, float]]") -> "list[int]":
    """(PF4b, H2) The block of each box (an index; boxes stacked with each other, at any remove, share one)."""
    group = list(range(len(rects)))

    def root(i: int) -> int:
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            if stacked(rects[i], rects[j]):
                group[root(i)] = root(j)
    return [root(i) for i in range(len(rects))]


def band_alike(a: "Image.Image | None", b: "Image.Image | None", top: float, reach: float) -> bool:
    """(PF4) The top band of two points() pictures alike below the status bar (`top`: its clock and battery change by
    themselves) down to `reach`."""
    if a is None or b is None or a.size != b.size:
        return False
    box = (0, int(top), a.width, min(a.height, int(round(reach))))
    if box[3] <= box[1]:
        return False
    return patch_alike(a.crop(box), b.crop(box))


# (2.1.0 round PF4c, the lead's decision) the band's picture as the stream's thumbnail compares it (_alike_at, H4's
# witness): BAND_THUMB points to a pixel (the phone's stream thumb is 1/8 of a 3x picture, 2.7 points to a pixel), and
# two alike when no pixel differs by more than stream.ALIKE_TOLERANCE grey levels. The carry lets go by stillness only
# once the band is again alike the band as it was before the carry's first sign (a RETURN), never at another change
BAND_THUMB = 3


def band_thumb(img: "Image.Image | None", top: float, reach: float) -> "Image.Image | None":
    """(PF4c) The band of a points() picture below the status bar (`top`) down to `reach`, at BAND_THUMB points to a
    pixel, grey. None: no picture, or a band that can't be cut."""
    if img is None:
        return None
    try:
        box = (0, int(top), img.width, min(img.height, int(round(reach))))
        if box[3] <= box[1] or box[2] <= 0:
            return None
        band_img = img.crop(box)
        return band_img.resize((max(1, band_img.width // BAND_THUMB), max(1, band_img.height // BAND_THUMB)), Image.BOX)
    except Exception:  # noqa: BLE001 - a band that can't be read returns to nothing
        return None


def band_returned(was: "Image.Image | None", now: "Image.Image | None", tolerance: int) -> bool:
    """(PF4c) Is the band (`now`, band_thumb) again what it was (`was`): the same size, no pixel more than `tolerance`
    grey levels apart? False when either is missing."""
    if was is None or now is None or was.size != now.size:
        return False
    try:
        return ImageChops.difference(was, now).getextrema()[1] <= tolerance
    except Exception:  # noqa: BLE001 - bands that can't be compared are unlike
        return False


def appeared(before: "Iterable[Mark]", before_below: "list[ocr.Seen]", now: "list[ocr.Seen]",
             same: "Callable[[ocr.Seen, ocr.Seen], bool]", before_shown: "Iterable[ocr.Seen]" = (),
             screen: "tuple[float, float] | None" = None) -> "list[ocr.Seen]":
    """The lines of the top band now that weren't there before (`before`: the band's marks of the last answer, or
    `before_shown`: the lines it listed, matched by `same`, so a letter read otherwise is the same line), when the rest
    of the screen stayed (most of the lines below the band before, `before_below`, are still there: `same` says whether
    two lines are one). A new screen explains a new top; so does a screen that had no lines below the band and has
    some now. (PF2b) A line at the place of one before (a changed count, a turned promo) is no new line. Empty:
    nothing unexplained."""
    known = tuple(before)
    shown = [line for line in before_shown if in_band(line, screen)]
    if not stayed(before_below, now, same, screen):
        return []  # (another screen, or most of it moved: the agent's move explains its top)
    new = [line for line in now if in_band(line, screen) and not matches(line, known)
           and not any(same(old, line) for old in shown)]
    # (a line in the place of one before is excused only when no other new line sits beside it: a banner brings two
    # lines or more, its sender's line may fall where the app's title was; a count or a promo changes alone)
    plain = [line for line in new if not in_place(line, known)]
    return [line for line in new if line in plain
            or any(abs(other.center[1] - line.center[1]) <= APPEARED_NEAR for other in plain)]


def stayed(before_below: "list[ocr.Seen]", now: "list[ocr.Seen]", same: "Callable[[ocr.Seen, ocr.Seen], bool]",
           screen: "tuple[float, float] | None" = None) -> bool:
    """(PF2d) Did the screen stay: most of the lines below the band before (`before_below`) still there now (`same` says
    whether two lines are one), or none before and none now? A new screen, or one most of which moved, did not."""
    below_now = [line for line in now if not in_band(line, screen)]
    if before_below:
        kept = sum(1 for old in before_below if any(same(old, line) for line in below_now))
        return kept * 2 >= len(before_below)
    return not below_now


def box_of(lines: "list[ocr.Seen]", screen: "tuple[float, float]") -> "tuple[float, float, float, float]":
    """(PF2b, finding 6) The box a layer found by its lines covers: the screen's width, from APPEARED_PAD above the
    highest to APPEARED_PAD below the lowest."""
    top = max(0.0, min(line.rect[1] for line in lines) - APPEARED_PAD)
    bottom = max(line.rect[1] + line.rect[3] for line in lines) + APPEARED_PAD
    return 0.0, top, float(screen[0]), bottom - top


def cut(lines: "list[ocr.Seen]", veil: "Veil | None") -> "tuple[list[ocr.Seen], list[ocr.Seen]]":
    """(the lines kept, the lines cut) by the layer."""
    if veil is None:
        return list(lines), []
    kept = [line for line in lines if not veil.covers(line.rect)]
    return kept, [line for line in lines if veil.covers(line.rect)]


def mask(picture: bytes, screen: "tuple[float, float]", veil: Veil) -> bytes:
    """(PF2b, review PF2 finding 3; PF2c) The picture with the layer's region painted black, nothing of it left readable,
    except the boxes of the lines proven the app's own and of the fields typed into (Veil.spare; never in a whole
    layer): a JPEG of the same size. Upright pictures in the screen's points, as an answer's are; (review PF2b L12) a
    picture whose sides don't run the screen's way (a portrait capture of a landscape screen) is painted black whole."""
    img = Image.open(io.BytesIO(picture))
    img = img.convert("RGB")
    draw = ImageDraw.Draw(img)
    if not screen or not screen[0] or not screen[1] or (img.width > img.height) != (screen[0] > screen[1]):
        draw.rectangle([0, 0, img.width, img.height], fill=(0, 0, 0))
    else:
        sx, sy = img.width / screen[0], img.height / screen[1]
        original = img.copy() if (veil.spare or veil.shown) and not veil.whole else None
        x, y, w, h = veil.region(screen)
        if not veil.whole and veil.box is None and veil.paint_to > y + h:
            h = veil.paint_to - y  # (CodeRabbit, PR #32: down to a hit frame's bottom, the listed lines kept below)
        draw.rectangle([int(x * sx) - 1, int(y * sy) - 1, int((x + w) * sx) + 1, int((y + h) * sy) + 1], fill=(0, 0, 0))
        for bx, by, bw, bh in ((*veil.spare, *veil.shown) if original is not None else ()):
            box = (max(0, int(bx * sx)), max(0, int(by * sy)), min(img.width, int((bx + bw) * sx)),
                   min(img.height, int((by + bh) * sy)))
            if box[2] > box[0] and box[3] > box[1]:
                img.paste(original.crop(box), box[:2])
        for bx, by, bw, bh in veil.withheld:  # (CodeRabbit, PR #32: no pixel of a withheld line, whatever was spared)
            draw.rectangle([int(bx * sx) - 1, int(by * sy) - 1, int((bx + bw) * sx) + 1, int((by + bh) * sy) + 1],
                           fill=(0, 0, 0))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=90)
    return out.getvalue()


def none_cut() -> Veil:
    """(2.2.0) The layer of an answer made with privacy off (`tapwright serve --privacy off`) when no detector found a
    system layer: it covers nothing (an empty box at the screen's corner, reaching nothing), is no detector's signal, and
    paints nothing. (Round 3, M1) A layer a detector found is kept with privacy off too (Veil.listed)."""
    return Veil((0.0, 0.0, 0.0, 0.0), OFF, reach=0.0)


def in_signs(rect: "tuple[float, float, float, float]", signs: "Iterable[tuple[float, float]]") -> bool:
    """(2.2.0 round 3) Is a line's centre in the rows (top, bottom in points) of one of a layer's detector regions
    (Veil.signs)?"""
    cy = rect[1] + rect[3] / 2
    return any(top <= cy <= bottom for top, bottom in signs)
