"""The screen as an agent reads it, and the gestures it asks for. Pure functions over
WebDriverAgent's accessibility tree (`SOURCE_PATH`, XML), so they're testable without a phone.

An element line looks like:
    e12 button "Log in" id=login-button @24,610 354x48
Positions and sizes are in points (the phone's coordinate space, what taps use).
Format and vocabulary: docs/AGENT-TOOLS.md §3.
"""
import contextvars
import json
import math
import re
from dataclasses import dataclass, field
from contextvars import ContextVar
from typing import Callable, NamedTuple, TypeVar
from xml.etree import ElementTree as ET

from . import accounts, fromothers, trace
from .control import TAP_MS, Refused
from .device import DeviceError

# True while a call runs for an agent that is in a journey in a user's eyes (AGENT-TOOLS §17.1; set by the daemon for
# that call only): the formatting below then shows only what is on the glass: no ids, icon-only buttons without their
# label, `more below` instead of counts. One filter here, so every answer that prints an element follows it.
USERS_EYES: contextvars.ContextVar[bool] = contextvars.ContextVar("tapwright_users_eyes", default=False)
# True while explore or a bug check reads a screen's issues for a finding (PR #21): an input's line then never shows what is
# in it, also when it has no label and its value would be the quoted text (`input "what was typed"`); its value is
# `value=<field value>` (findings.FIELD_VALUE). Ordinary answers show fields as they are.
FIELD_VALUES_HIDDEN: contextvars.ContextVar[bool] = contextvars.ContextVar("tapwright_field_values_hidden", default=False)
FIELD_VALUE = "<field value>"

# The tree read, measured in Task 0: 0.1-0.4 s where plain JSON took 0.5-9 s. It has no `visible`
# or focus attribute, so visibility comes from the rect. The fork's compact read (route version 5) says which element
# has the keyboard focus: xml_of_tree writes it as FOCUSED_ATTR, which `read` turns into Element.focused.
SOURCE_PATH = "/source?format=xml&excluded_attributes=visible,accessible"
FOCUSED_ATTR = "focused"  # (only ever "true", and only from the compact read: /source on iOS never writes it)

# Element types worth listing even without a label (things an agent can act on).
INTERACTIVE = {"Button", "TextField", "SecureTextField", "TextView", "SearchField", "Switch", "Slider",
               "Cell", "Link", "Tab", "TabBar", "SegmentedControl", "PickerWheel", "Stepper", "Toggle",
               "MenuItem", "Image", "Icon", "Key"}
# Containers whose own label repeats their children's text: listed only with an identifier.
# Scroll containers are the exception: they are always listed, so `scroll` can name its area.
# An Alert is never listed; the header describes it and its buttons stay in the list.
CONTAINERS = {"Application", "Window", "Other", "Group", "ScrollView", "Table", "CollectionView",
              "NavigationBar", "Toolbar", "StatusBar", "Keyboard", "WebView", "Sheet", "Alert"}
MAX_ELEMENTS = 200
MAX_OFFSCREEN = 300  # elements kept from outside the screen, for an `off_screen` answer instead of `not_found`
TEXT_LIMIT = 200  # AGENT-TOOLS v1.5: at 80, a first-time agent spent a third of its calls reading one cut state line
# Views that clip their children: what is scrolled out of them is still in the tree, but not on screen.
CLIPPING = {"ScrollView", "Table", "CollectionView", "WebView"}
# Characters XML 1.0 forbids, raw or as references; WebDriverAgent sometimes sends them in labels.
_RAW_CONTROLS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_CONTROL_REFS = re.compile(r"&#(?:[xX]([0-9a-fA-F]+)|([0-9]+));")

# XCUIElementType (without the prefix) -> role, docs/AGENT-TOOLS.md §3.3. Anything else: the type lowercased.
# A StaticText with the Header trait is a `header`; a Button inside a TabBar is a `tab`.
ROLES = {"Button": "button", "Key": "button", "Link": "link", "StaticText": "text",
         "TextField": "input", "SecureTextField": "input", "SearchField": "input", "TextView": "input",
         "Switch": "switch", "Toggle": "switch", "Slider": "slider", "Image": "image", "Icon": "image",
         "Tab": "tab", "Cell": "cell", "ScrollView": "scroll", "Table": "scroll", "CollectionView": "scroll"}
# What an agent can do with an element, inferred from its role.
ROLE_ACTIONS = {"button": ("tap",), "link": ("tap",), "cell": ("tap",), "tab": ("tap",), "input": ("tap", "type"),
                "switch": ("toggle",), "scroll": ("scroll",)}
# The actions an element line leaves out because the instructions say them (AGENT-TOOLS 1.8 §13 rule 4): a
# button, tab or link taps, an input taps and types, a switch toggles, a scroll view scrolls. A cell's `[tap]`
# and any other set are listed.
IMPLIED_ACTIONS = {role: acts for role, acts in ROLE_ACTIONS.items() if role != "cell"}

_BIDI_MARKS = accounts.BIDI_MARKS  # (what iOS puts around numbers; an account value shown without them is redacted too)


def _text(v) -> str:
    """The text, without the invisible direction marks iOS puts around numbers ("‎42")."""
    return "" if v is None else str(v).translate(_BIDI_MARKS).strip()


MARK_OTHERS = "(from others)"  # AGENT-TOOLS §21.1

REDACT: ContextVar[Callable[[str], str] | None] = ContextVar("tapwright_redact", default=None)


def shown(text: str) -> str:
    """Screen text as an answer may show it: a test account's username or password is replaced by its placeholder
    (AGENT-TOOLS §18.6). Every string from the screen goes through this before it is escaped, collapsed or cut."""
    redact = REDACT.get()
    return redact(text) if redact is not None else text


# the placeholder an account's value is shown as (accounts.Loaded.scrub): `<tester2's password>`
PRIVATE = re.compile(r"<[A-Za-z0-9_-]{1,40}'s (?:username|password)>")


def private(text: str) -> bool:
    """Does the text hold a test account's value, or the placeholder it is shown as? Such text is never saved as a
    selector, a name or a step (a recording, a route, a map): the value is private, and the placeholder is no text an
    app shows."""
    return bool(text) and (shown(text) != text or PRIVATE.search(text) is not None)


def redacted(data: object, redact: Callable[[str], str] | None = None, keep: frozenset[str] = frozenset()) -> object:
    """`data` (strings, lists, tuples, dicts) with every string VALUE redacted (`redact`, else this call's REDACT). A
    dict's keys are never touched (they are the data's structure, not the screen's words: an account whose username is
    `tap` must not rename a key), nor the values under the keys in `keep` (a file's path, a format's name). For what
    is written to a file, after the screen's own words have been redacted where they were put in."""
    redact = redact or REDACT.get()
    if redact is None:
        return data

    def walk(v: object) -> object:
        if isinstance(v, str):
            return redact(v)
        if isinstance(v, dict):
            return {k: (x if k in keep else walk(x)) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            if isinstance(v, list):
                return [walk(x) for x in v]
            return type(v)(*(walk(x) for x in v)) if hasattr(v, "_fields") else tuple(walk(x) for x in v)
        return v
    return walk(data)


def quoted(text: str) -> str:
    """Screen text as a JSON string, redacted first (no collapsing or cutting)."""
    return json.dumps(shown(text), ensure_ascii=False)


def clip(text: str, limit: int = TEXT_LIMIT) -> str:
    """One line, at most `limit` characters, as a JSON string. A cut ends, inside the quotes, with how many
    characters are missing: `…(+57)` (AGENT-TOOLS v1.5)."""
    flat = shown(" ".join(shown(text).split()))  # a value is redacted before escaping, collapsing or cutting
    missing = len(flat) - limit
    return json.dumps(flat[:limit] + (f"…(+{missing})" if missing > 0 else ""), ensure_ascii=False)


@dataclass(frozen=True)
class Bar:
    """A tab bar, toolbar or navigation bar iOS draws over the content: its kind (the XCUIElementType
    without its prefix), its rect, and its element line (without a ref or actions) for messages."""
    kind: str
    rect: tuple[float, float, float, float]
    line: str


@dataclass
class Element:
    ref: str
    role: str
    label: str = ""
    identifier: str = ""  # testID in React Native, accessibilityIdentifier in UIKit
    value: str = ""
    rect: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)  # x, y, width, height in points
    enabled: bool = True
    selected: bool = False
    checked: bool | None = None  # a switch's state; None for everything else
    actions: tuple[str, ...] = ()
    type: str = ""  # the XCUIElementType without its prefix
    in_alert: bool = False  # inside an OS alert
    # the keyboard's target, as the runner's compact read says (route version 5: the node or, for an input, one inside
    # it has XCTest's hasKeyboardFocus). False when the read can't tell (/source, an older runner)
    focused: bool = False
    name: str = ""  # WebDriverAgent's raw name: what `id` matches, even when it only mirrors the label
    secure: bool = False  # a password field: its value is never shown
    covered_by: tuple[Bar, ...] = ()  # bars over this element's centre that aren't its ancestors
    placeholder: str = ""  # an input's placeholder: its value while it's empty, as WebDriverAgent reports it
    icon_only: bool = False  # a button whose label isn't visible text (see icon_only_button): a user's eyes show no label
    no_trait: bool = False  # a radio or checkbox that React Native types Other (see _no_trait): VoiceOver gets no control from it
    others: bool = False  # text the tool knows other people wrote (AGENT-TOOLS §21.1, fromothers.py); False claims nothing
    # (1.7.8) inside a view another process draws (a share sheet, a photo picker), whose frames XCTest gives in that
    # view's own space: "moved" (put on the screen by its host's place, see _place_hosted; `raw_rect` is the frame as
    # XCTest gave it, which the hit test answers too), "unknown" (where it is can't be told), "" (an ordinary element)
    placed: str = ""
    raw_rect: tuple[float, float, float, float] | None = None
    # (1.9.0) in the keyboard's window but not one of its keys: an input accessory or toolbar the keyboard brings
    by_keyboard: bool = False
    # (1.10.0) the name of the Window the element lies in, from the raw tree, whether or not that window is listed ("" for
    # an unnamed one); None: in no window, or not known (an element not read from a tree). The passcode unlock types only
    # on keys inside the lock screen's own window (unlock.find_entry; review R192 M1)
    window: str | None = None

    @property
    def x(self) -> float:
        return self.rect[0]

    @property
    def y(self) -> float:
        return self.rect[1]

    @property
    def width(self) -> float:
        return self.rect[2]

    @property
    def height(self) -> float:
        return self.rect[3]

    @property
    def center(self) -> tuple[float, float]:
        return self.x + self.width / 2, self.y + self.height / 2

    @property
    def text(self) -> str:
        """What the screen shows for it: the label, else the value."""
        return self.label or self.value

    @property
    def shows_placeholder(self) -> bool:
        """An empty input showing its placeholder: WebDriverAgent reports the placeholder as its value
        (AGENT-TOOLS v1.7: the line says `placeholder=`, so an agent doesn't take the field for filled in)."""
        return bool(self.placeholder) and self.value == self.placeholder

    def line(self, ref: bool = True, actions: bool = True, place: bool = True) -> str:
        """`<ref> <role> "<text>" [id=…] [value="…"] [disabled] [selected] [checked=…] @x,y WxH [actions]`.
        `ref=False` leaves the ref out (a gone element has no ref any more); `actions=False` leaves
        out the `[actions]`; `place=False` leaves out `@x,y WxH` (an action's first line, AGENT-TOOLS 1.8 §13
        rule 1). The actions a role implies are never listed (rule 4). The label is the quoted text, so there
        is no separate `label=`."""
        eyes = USERS_EYES.get()
        hidden = self.role == "input" and FIELD_VALUES_HIDDEN.get()  # (a finding's line: what is in a field isn't shown)
        text = self.label if hidden else self.text
        parts = [self.ref] if ref else []
        parts.append(self.role)
        if self.others and text:
            parts.append(MARK_OTHERS)  # between the role and the quoted text, never cut (§21.1)
        if eyes and self.icon_only and text:  # AGENT-TOOLS §17.1: the label is VoiceOver's, not on the glass
            parts.append("(icon only)")
            parts.append(f"(VoiceOver: {clip(text)})")
        elif text:
            parts.append(clip(text))
        if self.identifier and not eyes:  # a user sees no ids
            parts.append(f"id={shown(self.identifier)}")
        # a switch's value ("1", "0") is already `checked=`; an empty input's placeholder is `placeholder=` (v1.7)
        if self.shows_placeholder:
            parts.append(f"placeholder={clip(self.placeholder)}")
        elif self.value and self.value != text and self.checked is None:
            parts.append(f"value={FIELD_VALUE if hidden else clip(self.value)}")
        if not self.enabled:
            parts.append("disabled")
        if self.selected:
            parts.append("selected")
        if self.checked is not None:
            parts.append(f"checked={'true' if self.checked else 'false'}")
        if place:
            parts.append(f"@{round(self.x)},{round(self.y)} {round(self.width)}x{round(self.height)}")
        if actions and self.actions and self.actions != IMPLIED_ACTIONS.get(self.role):
            parts.append(f"[{', '.join(self.actions)}]")
        return " ".join(parts)


_PLACE_AT_END = re.compile(r" @-?\d+,-?\d+ \d+x\d+(?=\.$)")


def without_place(answer: str) -> str:
    """An action's first line without the element's `@x,y WxH` at its end (AGENT-TOOLS 1.8 §13 rule 1), for a
    line Session wrote with the position in it. A line with none comes back as it was."""
    return _PLACE_AT_END.sub("", answer)


@dataclass(frozen=True)
class Alert:
    """An OS alert on screen: its title, its button labels, and where it is."""
    title: str
    buttons: tuple[str, ...]
    rect: tuple[float, float, float, float]
    message: str = ""  # the body text under the title (AGENT-TOOLS 1.14 §3.2), "" when the alert has none


@dataclass(frozen=True)
class Structure:
    """What a screen is made of, apart from its content (for places.py, AGENT-TOOLS §18.1): the kinds of its
    top-level containers in reading order (`nav`, `tabs`, `toolbar`, `list`, `form`, `web`), the identifiers of the
    elements that aren't list rows (sorted, each once), and the navigation bar's title. The title is the only content
    here; places.py keeps it as a hash, and never in a key."""
    kinds: tuple[str, ...] = ()
    ids: tuple[str, ...] = ()
    title: str = ""
    # (1.8.0, W168) what scrolls and what doesn't, so a list scrolled differently is still one place: `lists` holds the
    # top-level scrolling containers on screen (a list, a scroll view, a web view), each by its identifier, "" for one
    # without; `scrolled` holds those of `ids` that lie inside one (an RN row's testID, a header that scrolls away)
    lists: tuple[str, ...] = ()
    scrolled: tuple[str, ...] = ()


@dataclass
class Tree:
    """One read of the accessibility tree."""
    items: list[Element]
    more: int = 0  # elements past MAX_ELEMENTS, not listed
    alert: Alert | None = None
    keyboard: bool = False
    top_inset: float | None = None  # where the bars along the top edge end (y), None when there are none
    bottom_inset: float | None = None  # how far the bars along the bottom edge reach up from it
    app: tuple[str, str] | None = None  # (label, bundle id) from the root Application, when it says
    # what would be listed but lies outside the screen or its scroll view (a target naming one is off_screen)
    offscreen: list[Element] = field(default_factory=list)
    # how many elements lie wholly above and wholly below the screen, for the header (AGENT-TOOLS v1.5): every
    # one, not only the first MAX_OFFSCREEN, with duplicates folded as in the list; none under an open sheet
    above: int = 0
    below: int = 0
    # what an open sheet or other layer hides, each with the line of what is in front of it (a target naming
    # one is covered); what is off screen under a presented sheet is here too
    behind: list[tuple[Element, Element | None]] = field(default_factory=list)  # (hidden, what is in front)
    structure: Structure = field(default_factory=Structure)  # what the screen is made of, for places.py
    back: "Back | None" = None  # what `back` would do on this screen (back_button), when the screen's size is known
    # (2.0, runner route version 9) how much of the tree the read got: "full"; "shallow" (the runner's budget ran out
    # part way: what it read is here, more may be missing); "root" (the application node alone: none of the screen's
    # elements were read in the time given, as on TikTok's For You feed)
    tier: str = "full"

    @property
    def truncated(self) -> bool:
        return self.tier != "full"


BARS = {"NavigationBar", "StatusBar", "Toolbar", "TabBar"}  # what iOS draws over the content's edges
ACCESSORY_MAX = 60.0  # (1.9.0) the tallest bar taken for the keyboard's input accessory
COVERING_BARS = {"NavigationBar", "Toolbar", "TabBar", "Keyboard"}  # what a touch at an element's centre can land on instead
# A layer is a later child of some node, at most LAYER_MAX_DEPTH levels below the Application (deeper is React
# Native's own nesting, where a header and a body both fill the screen), covering LAYER_COVER of the screen.
# It hides what is under it in its earlier siblings by one of two paths:
#   presentation: it has a backdrop before its other listed content (an empty Button or Other at its top-left,
#     BACKDROP_WIDTH of the screen's width and BACKDROP_HEIGHT of its height: UIKit's dimming view, an RN Modal's
#     backdrop) and something with actions in it: what is inside its rect is hidden;
#   opaque content: no backdrop, and what it lists fills LAYER_FILL of the screen: what is inside those
#     listed rects is hidden.
LAYER_MAX_DEPTH = 6
INPUT_VIEW = "inputView"  # UIKit's own name for the view that hosts the keyboard in the accessory bar's window
LAYER_COVER = 0.95
LAYER_FILL = 0.5
BACKDROP_WIDTH = 0.95
BACKDROP_HEIGHT = 0.4
# A label or picture drawn over a button (React Native) lets the touch through, so it isn't a cover. Known limit:
# XCUITest can't see gesture recognisers, so a text or image with a tap handler isn't detected as a cover either.
PASSIVE = {"text", "header", "image"}
OVERLAY_MAX = 0.95  # a later element covers an earlier one like a bar, unless it takes this share of the screen (a layer)
WRAPPER = 0.9  # a layer's listed descendant this big, and not a scroll view, is a transparent wrapper: no content
# A scroll drags fast, then eases over its last stretch and rests before the finger lifts, so the content stops
# where the finger does instead of flinging: a drifting list would make the next tap land on the wrong row. iOS
# judges a flick by the finger's speed over that last stretch: ending at 330 pt/s or slower stopped in place every
# time, 440 pt/s flung, whatever the speed before. A plain 600 ms drag with a 150 ms rest slid 50-130 pt on after
# 410 pt and flung off the list after 655 pt (lab, iPhone 14 Pro Max, iOS 26.5, 2026-11-10).
SCROLL_FAST_MS = 300  # the drag up to its last stretch
SCROLL_EASE_MS = 150  # the last stretch
SCROLL_EASE_PT = 37.5  # at most this long (250 pt/s over SCROLL_EASE_MS)
SCROLL_EASE_SHARE = 0.15  # and at most this share of the drag
SCROLL_HOLD_MS = 80  # the rest before the finger lifts
# W3C actions pause this long (ms) after a swipe's or scroll's press, before its move. A pause adds no touch event,
# so XCTest moves the finger from the press on and reaches the move's end at this plus the move's duration. The fast
# drag route is sent the same times.
SWIPE_PRESS_MS = 50
BAR_EDGE = 0.15  # a bar counts as a top or bottom bar when it starts in the top, or ends in the bottom, 15% of the screen


def _rect(node: ET.Element) -> tuple[float, float, float, float]:
    """The node's frame; anything unreadable (not a number, inf, nan) makes it zero-size."""
    try:
        rect = tuple(float(node.get(key, 0)) for key in ("x", "y", "width", "height"))
    except ValueError:
        return 0.0, 0.0, 0.0, 0.0
    return rect if all(math.isfinite(v) for v in rect) else (0.0, 0.0, 0.0, 0.0)  # type: ignore[return-value]


def _same_rect(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
    """Equal within a point: WebDriverAgent rounds frames to whole points."""
    return all(abs(p - q) <= 1.0 for p, q in zip(a, b))


def _duplicate(parent: Element, child: Element) -> bool:
    """Is `child` only the parent listed a second time? The same quoted text and rect (within a point), whatever
    the roles. Identifier, value and checked only keep both when both carry one and they differ; selected and
    enabled always compare. Elements without text are never collapsed."""
    def clash(a: object, b: object) -> bool:
        return a not in ("", None) and b not in ("", None) and a != b
    return bool(child.text and parent.text == child.text and _same_rect(parent.rect, child.rect)
                and (parent.selected, parent.enabled) == (child.selected, child.enabled)
                and not clash(parent.identifier, child.identifier) and not clash(parent.value, child.value)
                and not clash(parent.checked, child.checked))


def _overlap(a: tuple[float, ...], b: tuple[float, ...]) -> tuple[float, float, float, float]:
    """The part of rect `a` inside rect `b` (zero-size when they don't meet)."""
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
    return (x0, y0, max(0.0, x1 - x0), max(0.0, y1 - y0))


def _union_area(rects: list[tuple[float, float, float, float]]) -> float:
    """The area the rects cover together (no double counting)."""
    rects = [r for r in rects if r[2] > 0 and r[3] > 0]
    xs = sorted({v for r in rects for v in (r[0], r[0] + r[2])})
    total = 0.0
    for left, right in zip(xs, xs[1:]):
        spans = sorted((r[1], r[1] + r[3]) for r in rects if r[0] <= left and r[0] + r[2] >= right)
        end = -math.inf
        for top, bottom in spans:
            total += (right - left) * max(0.0, bottom - max(top, end))
            end = max(end, bottom)
    return total


def _distance(point: tuple[float, float], rect: tuple[float, float, float, float]) -> float:
    """How far a point is from a rect (0 inside it)."""
    dx = max(rect[0] - point[0], 0.0, point[0] - rect[0] - rect[2])
    dy = max(rect[1] - point[1], 0.0, point[1] - rect[1] - rect[3])
    return math.hypot(dx, dy)


def visible_part(rect: tuple[float, float, float, float], bars: tuple[Bar, ...],
                 screen: tuple[float, float] | None = None) -> tuple[float, float, float, float]:
    """What of `rect` a finger could reach: the rect inside the screen, minus every bar. Where a bar
    leaves several strips (a bar across the middle), the strip holding the rect's centre, or else the
    nearest one, stays. Zero-size when nothing is left."""
    centre = (rect[0] + rect[2] / 2, rect[1] + rect[3] / 2)
    part = _overlap(rect, (0.0, 0.0, *screen)) if screen else rect
    for bar in bars:
        cut = _overlap(part, bar.rect)
        if cut[2] <= 0 or cut[3] <= 0:
            continue
        x, y, w, h = part
        strips = [r for r in ((x, y, w, cut[1] - y), (x, cut[1] + cut[3], w, y + h - cut[1] - cut[3]),
                              (x, y, cut[0] - x, h), (cut[0] + cut[2], y, x + w - cut[0] - cut[2], h))
                  if r[2] > 0 and r[3] > 0]
        if not strips:
            return (x, y, 0.0, 0.0)
        part = min(strips, key=lambda r: (_distance(centre, r), -r[2] * r[3]))
    return part


def _clean(source: str) -> str:
    """The XML without characters XML 1.0 forbids."""
    def drop(m: re.Match) -> str:
        code = int(m.group(1), 16) if m.group(1) else int(m.group(2))
        return "" if code < 0x20 and code not in (9, 10, 13) else m.group(0)
    return _CONTROL_REFS.sub(drop, _RAW_CONTROLS.sub("", source))


TYPE_PREFIX = "XCUIElementType"
_TYPE_NAME = re.compile(r"[A-Za-z][A-Za-z0-9]*")
# what an attribute value must escape: the XML specials, and the whitespace an attribute would otherwise turn into spaces
_ATTR_ESCAPES = str.maketrans({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;",
                               "\n": "&#10;", "\r": "&#13;", "\t": "&#9;"})
_NEEDS_ESCAPE = re.compile(r'[&<>"\n\r\t]')
# the compact node's string keys, in the order /source writes those attributes (value, name, label; placeholderValue
# and traits after the frame)
_TEXT_KEYS = (("v", "value"), ("n", "name"), ("l", "label"))


def _attr(value: object) -> str:
    text = value if isinstance(value, str) else ""
    return text.translate(_ATTR_ESCAPES) if _NEEDS_ESCAPE.search(text) else text


def _coordinate(value: object) -> str:
    """A frame number as /source writes it: whole points without a decimal part."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"a frame number is {value!r}")
    if isinstance(value, int):
        return str(value)
    return str(int(value)) if value.is_integer() else repr(value)


def xml_of_tree(root: object) -> str:
    """The fork's compact tree (GET /wda/tw/tree, route version 4: WebDriverAgentLib/Commands/TWTreeCommands.m) as the
    XML `SOURCE_PATH` sends for the same screen: the same elements and the same attributes this module reads, in
    /source's order, so `read`, `back_button` and the session's checks on the text work on it unchanged. Raises
    ValueError when the answer isn't such a tree (the caller reads /source instead)."""
    if not isinstance(root, dict):
        raise ValueError("the compact tree has no root element")
    out = ['<?xml version="1.0" encoding="UTF-8"?>']
    stack: list[object] = [root]  # nodes still to write, and the closing tags (str) of the ones open
    while stack:
        node = stack.pop()
        if isinstance(node, str):
            out.append(node)
            continue
        if not isinstance(node, dict):
            raise ValueError("a compact tree node isn't an object")
        kind = node.get("t")
        if not isinstance(kind, str) or not _TYPE_NAME.fullmatch(kind):
            raise ValueError(f"a compact tree node has the type {kind!r}")
        tag = kind if kind.startswith(TYPE_PREFIX) else TYPE_PREFIX + kind
        rect = node.get("r")
        if not isinstance(rect, list) or len(rect) != 4:
            raise ValueError("a compact tree node has no frame")
        x, y, w, h = (_coordinate(v) for v in rect)
        parts = [f'<{tag} type="{tag}"']
        for key, name in _TEXT_KEYS:
            if key in node:
                parts.append(f' {name}="{_attr(node[key])}"')
        parts.append(f' enabled="{"false" if node.get("d") else "true"}" x="{x}" y="{y}" width="{w}" height="{h}"')
        if "p" in node:
            parts.append(f' placeholderValue="{_attr(node["p"])}"')
        parts.append(f' traits="{_attr(node.get("tr", ""))}"')
        pid = node.get("pid")
        if isinstance(pid, int) and not isinstance(pid, bool):
            parts.append(f' processId="{pid}"')
        if "b" in node:
            parts.append(f' bundleId="{_attr(node["b"])}"')
        if node.get("f") == 1 and not isinstance(node.get("f"), bool):
            parts.append(f' {FOCUSED_ATTR}="true"')  # (version 5) the keyboard focus
        children = node.get("c")
        if children:
            if not isinstance(children, list):
                raise ValueError("a compact tree node's children aren't a list")
            parts.append(">")
            out.append("".join(parts))
            stack.append(f"</{tag}>")
            stack.extend(reversed(children))
        else:
            parts.append("/>")
            out.append("".join(parts))
    return "\n".join(out)


@dataclass(frozen=True)
class Hit:
    """What the fork's hit test (GET /wda/tw/hit, route version 5) says a touch at a point lands on: the element's
    type (without the prefix), name, label and frame as the tree has them, and its app's bundle id ("" unknown)."""
    type: str
    name: str
    label: str
    rect: tuple[float, float, float, float]
    bundle: str = ""


def hit_of(value: object) -> Hit | None:
    """The runner's hit test answer as a Hit; None when it isn't one (the touch then goes unchecked)."""
    if not isinstance(value, dict):
        return None
    kind, rect = value.get("t"), value.get("r")
    if not isinstance(kind, str) or not _TYPE_NAME.fullmatch(kind) or not isinstance(rect, list) or len(rect) != 4:
        return None
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in rect):
        return None
    name, label, bundle = (value.get(k) for k in ("n", "l", "b"))
    return Hit(kind.removeprefix(TYPE_PREFIX), _text(name) if isinstance(name, str) else "",
               _text(label) if isinstance(label, str) else "", tuple(float(v) for v in rect),  # type: ignore[arg-type]
               bundle if isinstance(bundle, str) else "")


def _is_node(node: ET.Element, kind: str, rect: tuple[float, ...], name: str, label: str | None = None) -> bool:
    """Is the node the element of this type, name and frame and, when `label` is given, with that label (XCTest's raw
    one, or as `elements` words an RN radio's: rn_label)?"""
    if not (_kind(node) == kind and _text(node.get("name")) == name and _same_rect(_rect(node), rect)):
        return False
    return label is None or _same_label(_text(node.get("label")), label)


def _same_label(raw: str, label: str) -> bool:
    """Is XCTest's raw label `raw` the label `label` (the tree's, or a hit's)? An RN radio's or checkbox's role and state
    words count as left out, as the tree leaves them out (rn_label)."""
    return raw == label or rn_label(raw) == label or raw == rn_label(label)


HOLDER_KINDS = frozenset({"Window", "Application"})
# the processes that draw the keyboard out of the app's own (a hit on the keys there is not something over the app)
KEYBOARD_HOSTS = frozenset({"com.apple.InputUI", "com.apple.TextInput.kbd", "com.apple.KeyboardUI"})


def hit_relation(source: str | None, target: Element, hit: Hit) -> str:
    """Where the element a touch at the target's point lands on (`hit`) stands to the target, by the tree `source`
    (the latest read's XML): "same" (the target itself), "inside" (an element within it), "ancestor" (one that holds
    it: iOS found nothing deeper there, so nothing else is over it), "holder" (what holds it is a Window, the
    Application, the tree's root or a view of (nearly) the whole screen: a view with no accessibility node of its own,
    a dimming view or an overlay, falls back to that, so it proves nothing either way), "other" (something else
    takes the touch: the target is covered), or "unplaced" (the tree can't place both, and the hit lies within the
    target's frame). Elements are told apart by type, name and frame (within a point), as both reads give them.
    "unplaced" proves nothing: an overlay or another process's control drawn over the target after the read fits its
    frame as well as a label inside it does, so only the tree makes a hit "inside" (Codex, PR #12 cycle 1, M1). Where the
    tree can't place both and the hit isn't within the target's frame: "other".
    An element is the same one only with the same label too: an app that reuses a control's identifier and frame for
    another action (Terms became Delete account) is "changed", never "same", and a hit is placed in the tree only by a
    node with its label (Codex, PR #12 cycle 2, M1): what the policy judged is what the touch lands on."""
    if hit.type == target.type and hit.name == target.name and _same_rect(hit.rect, target.rect):
        return "same" if _same_label(hit.label, target.label) else "changed"
    root = None
    if source:
        try:
            root = ET.fromstring(_clean(source))
        except ET.ParseError:
            root = None
    if root is not None:
        targets = [n for n in root.iter() if _is_node(n, target.type, target.rect, target.name, target.label)]
        hits = [n for n in root.iter() if _is_node(n, hit.type, hit.rect, hit.name, hit.label)]
        if targets and hits:
            parents = {child: up for up in root.iter() for child in up}
            for node in hits:
                up: ET.Element | None = node
                while up is not None:
                    if any(up is t for t in targets):
                        return "same" if up is node else "inside"
                    up = parents.get(up)
            sx, sy, sw, sh = _rect(next((n for n in root.iter() if _kind(n) == "Application"), root))
            whole = sw * sh
            for node in targets:
                up = parents.get(node)
                while up is not None:
                    if any(up is h for h in hits):
                        o = _overlap(_rect(up), (sx, sy, sw, sh)) if whole > 0 else (0.0, 0.0, 0.0, 0.0)
                        if (up is root or _kind(up) in HOLDER_KINDS or parents.get(up) is None
                                or (whole > 0 and o[2] * o[3] >= LAYER_COVER * whole)):
                            return "holder"
                        return "ancestor"
                    up = parents.get(up)
            return "other"
    x, y, w, h = hit.rect
    tx, ty, tw, th = target.rect
    inside = x >= tx - 1 and y >= ty - 1 and x + w <= tx + tw + 1 and y + h <= ty + th + 1
    return "unplaced" if inside else "other"


def hit_line(hit: Hit, items: list[Element]) -> str:
    """The hit element as an agent's list shows it: its line with its ref when the list has it (type, name and frame
    agree), else a line without a ref."""
    for e in items:
        if _listed_as(e, hit):
            return e.line(actions=False)
    identifier = "" if hit.name == hit.label else hit.name
    return Element("", ROLES.get(hit.type, hit.type.lower()), hit.label, identifier, rect=hit.rect,
                   type=hit.type, name=hit.name).line(ref=False, actions=False)


def current_button(source: str | None, target: Element, bundle: str) -> bool:
    """A fresh compact read still contains this one enabled button in this app, with no alert.

    Used only for the bounded background-hit recovery, whose extra proof is stricter than an ordinary tap.
    Missing app ownership, duplicate nodes, an unreadable tree or a changed/disabled target prove nothing.
    """
    return button_source_check(source, target, bundle) == "current"


def button_source_check(source: str | None, target: Element, bundle: str) -> str:
    """Only a fixed diagnostic code, never source words or identifiers, for the recovery's fresh target proof."""
    if target.type != "Button" or target.role not in ("button", "tab") or not target.enabled:
        return "not_enabled_button"
    if not source:
        return "missing_source"
    if not bundle:
        return "unknown_app"
    try:
        root = ET.fromstring(_clean(source))
    except ET.ParseError:
        return "invalid_source"
    apps = [n for n in root.iter() if _kind(n) == "Application"]
    if len(apps) != 1:
        return "source_app_count"
    if _text(apps[0].get("bundleId")) != bundle:
        return "source_app_mismatch" if apps[0].get("bundleId") else "source_app_unknown"
    if any(_kind(n) == "Alert" for n in root.iter()):
        return "source_alert"
    found = [n for n in root.iter() if _is_node(n, target.type, target.rect, target.name, target.label)]
    if len(found) != 1:
        return "source_target_count"
    if found[0].get("enabled", "true") == "false" or "NotEnabled" in {
            t.strip() for t in (found[0].get("traits") or "").split(",")}:
        return "source_disabled"
    return "current"


def current_button_bars(source: str | None, target: Element,
                        screen: tuple[float, float]) -> tuple[Bar, ...] | None:
    """Fresh hard-cover geometry, or no proof when the target is no longer in the visible list.

    An exact recipient cannot override the tool's bars/keyboard protections. Inferred sibling covers are not
    included here: only their live hit test can distinguish an oversized frame from an actual obstruction.
    """
    if not source:
        return None
    try:
        tree = read(source, screen)
    except Exception:
        return None
    identity = Hit(target.type, target.name, target.label, target.rect)
    found = [e for e in tree.items if _listed_as(e, identity)]
    if len(found) != 1:
        return None
    return tuple(b for b in found[0].covered_by if b.kind in COVERING_BARS)


def button_background_points(source: str | None, target: Element, hit: Hit, bundle: str,
                             screen: tuple[float, float], *, diagnostic: dict | None = None) -> list[tuple[float, float]]:
    """At most four inset points to *hit-test*, never permission to touch by geometry alone.

    XCTest can hit-test a button's private icon/text although the application snapshot omits that node. Only an
    otherwise current native button and a same-app passive hit qualify. A flattened sibling is not treated as a
    descendant: only a later live hit on the exact button can authorize a different point outside that content.
    A child may carry one part of a compound accessibility label ("Language, English" -> "English").
    """
    def fail(reason: str) -> list[tuple[float, float]]:
        if diagnostic is not None:
            diagnostic["recovery"] = reason
        return []

    if not hit.bundle or not bundle or hit.bundle != bundle:
        return fail("hit_owner")
    if hit.type not in ("Other", "StaticText"):
        return fail("hit_kind")
    if hit.label and not (_same_label(hit.label, target.label)
                          or any(_same_label(hit.label, part.strip()) for part in target.label.split(",")
                                 if part.strip())):
        return fail("hit_label")
    if hit.name and hit.name not in (hit.label, target.name):
        return fail("hit_name")
    source_check = button_source_check(source, target, bundle)
    if source_check != "current":
        return fail(source_check)
    if hit_relation(source, target, hit) not in ("unplaced", "other"):
        return fail("hit_relation")
    fresh_bars = current_button_bars(source, target, screen)
    if fresh_bars is None:
        return fail("source_target_hidden")
    tx, ty, tw, th = target.rect
    hx, hy, hw, hh = hit.rect
    if (min(tw, th) < 24 or min(hw, hh) <= 0 or not _holds(hit.rect, target.center)
            or hx < tx or hy < ty or hx + hw > tx + tw or hy + hh > ty + th):
        return fail("content_geometry")
    # Stay three points inside the visible button and two away from its unplaced content. Every cover remains
    # excluded: this helper never clears one of the tree's guesses, a real bar, the keyboard or the status bar.
    visible = visible_part(target.rect, (*target.covered_by, *fresh_bars), screen)
    x, y, w, h = _overlap(visible, (tx + 3, ty + 3, tw - 6, th - 6))
    strips = ((x, y, min(x + w, hx - 2) - x, h),
              (max(x, hx + hw + 2), y, x + w - max(x, hx + hw + 2), h),
              (x, y, w, min(y + h, hy - 2) - y),
              (x, max(y, hy + hh + 2), w, y + h - max(y, hy + hh + 2)))
    areas = sorted((r for r in strips if min(r[2:]) >= 4), key=lambda r: r[2] * r[3], reverse=True)
    if diagnostic is not None:
        diagnostic["recovery"] = "probing" if areas else "no_background"
        diagnostic["candidates"] = len(areas)
    return [(rx + rw / 2, ry + rh / 2) for rx, ry, rw, rh in areas]


def _listed_as(e: Element, hit: Hit) -> bool:
    return e.type == hit.type and e.name == hit.name and _same_rect(e.rect, hit.rect) and _same_label(hit.label, e.label)


def listed(hit: Hit, items: list[Element]) -> bool:
    """Is the hit an element of the agent's list (type, name, frame and label agree)?"""
    return any(_listed_as(e, hit) for e in items)


def foreign_hit_line(hit: Hit) -> str:
    """What another app's element over the target is, without any of its words (Codex, PR #12 cycle 2, M2): a banner, a
    sheet or a control of another app shown by its kind and frame only. Its label, value and identifier are that app's
    content, and personal mode never passes them on."""
    x, y, w, h = (round(v) for v in hit.rect)
    return f"another app's {ROLES.get(hit.type, 'view')} @{x},{y} {w}x{h}"


def _has_focus(node: ET.Element, role: str) -> bool:
    """Does the runner's read say this element has the keyboard focus (FOCUSED_ATTR)? An input counts when the focus
    is on a node inside it too, as XCTest's own typing check counts it (a text view's inner text)."""
    if node.get(FOCUSED_ATTR) == "true":
        return True
    return role == "input" and any(n.get(FOCUSED_ATTR) == "true" for n in node.iter())


def _kind(node: ET.Element) -> str:
    return _text(node.get("type") or node.tag).removeprefix("XCUIElementType")


# React Native on iOS gives accessibilityRole radio and checkbox no accessibility trait, only the role's words after
# the label ("Daily, radio button, checked"), so XCUITest types such a view `Other`.
_RN_ROLES = {"radio button": "radio", "checkbox": "checkbox"}
_RN_STATES = {"checked": True, "selected": True, "unchecked": False, "not checked": False, "unselected": False,
              "not selected": False}


# (2.1.1) the words a switch's value or a row's label says its state with ("1" and "0" are UIKit's)
SWITCH_ON = {"1", "on", "true", "checked", "selected"}
SWITCH_OFF = {"0", "off", "false", "unchecked", "not checked", "unselected", "not selected"}


ROW_ON, ROW_OFF = {"on", "checked"}, {"off", "unchecked", "not checked"}  # (a row's words: never a count's "1")


def state_words(text: str, row: bool = False) -> bool | None:
    """(2.1.1) The on/off state a value or a label says in words ("1", "On", "Checked", "Made with AI, Checked": a part
    between commas that is one of SWITCH_ON or SWITCH_OFF, the last such part deciding), else None. `row`: the words of
    another element on the switch's row, ROW_ON or ROW_OFF only (a badge's "1" or a list's "Selected" says nothing of
    the switch)."""
    on, off = (ROW_ON, ROW_OFF) if row else (SWITCH_ON, SWITCH_OFF)
    said = None
    for part in (p.strip().casefold() for p in (text or "").split(",")):
        if part in on:
            said = True
        elif part in off:
            said = False
    return said


def _switch_checked(role: str, value: str) -> bool | None:
    """(2.1.1) A switch's checked state from its value ("1", "On", "Checked": state_words), the same on screen and in
    the off-screen list (CodeRabbit, PR #33: the off-screen list took only "1"); None for any other role."""
    return (state_words(value) is True) if role == "switch" else None


class _NoTrait(NamedTuple):
    role: str
    label: str
    value: str
    checked: bool | None


def _is_scroll_indicator(text: str, value: str, traits: set[str]) -> bool:
    """iOS's scroll indicator: an `Other` named "Horizontal scroll bar, 1 page" / "Vertical scroll bar, 5 pages",
    adjustable, with a percentage value ("10%"). It is drawn over content and takes no touch, so it never covers
    anything. Where the name is not English, the adjustable trait with a percentage value is enough."""
    if re.match(r"(horizontal|vertical) scroll bar\b", text, re.I):
        return True
    return "Adjustable" in traits and re.fullmatch(r"\d+(\.\d+)?\s*%", value.strip()) is not None


def _no_trait(node: ET.Element, kind: str, label: str, value: str, identifier: str) -> _NoTrait | None:
    """An `Other` without an identifier whose label or value carries React Native's role words (`radio button`,
    `checkbox`, matched in any case, split at commas) is a radio or checkbox option that XCUITest gives no type. Its
    role is `radio` or `checkbox`, its checked state comes from `checked`, `selected`, `unchecked` and `not checked`,
    and the words are left out of the text. None for every other node: an `Other` without the words (a card, a scroll
    indicator, a plain labelled view) and anything with an identifier stay as they were. Which plain views are
    controls only the `accessible` attribute says, and it is not read."""
    if kind != "Other" or identifier or not (label or value):
        return None
    role, checked = "", None
    sources = [[p.strip() for p in whole.split(",") if p.strip()] for whole in (label, value)]
    at = [next((i for i, p in enumerate(parts) if p.casefold() in _RN_ROLES), None) for parts in sources]
    for parts, i in zip(sources, at):
        if i is not None:
            role = role or _RN_ROLES[parts[i].casefold()]
    if not role:
        return None
    words = {*_RN_ROLES, *_RN_STATES}
    kept: list[list[str]] = []
    for n, (parts, i) in enumerate(zip(sources, at)):
        # React Native says the role after the label and the state after the role: the words before the role token
        # are the label ("Selected, checkbox, unchecked" is an option named Selected, not checked). A label without
        # the role token stays whole; a value without it holds only state words (CodeRabbit, PR #8).
        if i is None and n == 0:
            kept.append(parts)
            continue
        head, tail = (parts[:i], parts[i + 1:]) if i is not None else ([], parts)
        for p in tail:
            if p.casefold() in _RN_STATES and checked is None:
                checked = _RN_STATES[p.casefold()]
        kept.append(head + [p for p in tail if p.casefold() not in words])
    return _NoTrait(role, ", ".join(kept[0]), ", ".join(kept[1]), checked)


def rn_label(label: str) -> str:
    """The label of an `Other` as `elements` words it: without React Native's role and state words ("Weekly, radio
    button" is "Weekly"). Anything else comes back as it is."""
    found = _no_trait(ET.Element("Other"), "Other", label, "", "")
    return found.label if found else label


def _parse(source: str, screen: tuple[float, float] | None) -> ET.Element:
    """WebDriverAgent's XML as a tree, with every frame in the screen's coordinates. Raises DeviceError.

    The tree keeps the screen's own words, a test account's value too: the policy, matching, typing and the recorder
    decide with them. Everything that leaves the process redacts them (`shown`, `clip`, `quoted`; AGENT-TOOLS §18.6;
    Codex, PR #10 cycle 3: redacting here hid a `Delete` from the policy and cut a field's erase short)."""
    try:
        root = ET.fromstring(_clean(source))
    except ET.ParseError as e:
        raise DeviceError("WebDriverAgent sent an unreadable element tree") from e
    trace.parsed()
    if screen is not None and screen[0] > screen[1]:
        _upright_keyboard(root, screen)
    _place_hosted(root)
    return root


HOSTED_SLACK = 2.0  # points a frame may be off from where it is checked (WebDriverAgent rounds frames)
HOSTED_OFFSET = 2 * HOSTED_SLACK  # points a host must be away from (0, 0), and a frame outside it, to count
_CLIPPING_TYPES = frozenset(f"XCUIElementType{k}" for k in CLIPPING) | frozenset(CLIPPING)
PLACED_ATTR, RAW_ATTR = "tw-placed", "tw-raw"  # what _place_hosted marks a node with


def _place_hosted(root: ET.Element) -> None:
    """Content another process draws (Safari's share sheet: ShareSheet.RemoteContainerView; X's photo picker) comes
    with frames in its host view's own space, not the screen's: the share sheet at (9, 531) lists its content view at
    (0, 0) with the host's own size, and "View More" 531 points above where it is (2026-11-17: the tap opened the video
    behind). Those frames are put on the screen here, in place, only on strong evidence; a host that shows the tell
    and whose frames can't all be in its own space is marked "unknown", and nothing in it is touched by its frame
    (Daemon._hosted_proof).

    A node C is such a host when:
    - a direct child of C is about C's own size at about (0, 0): the tell, which no screen-space child has;
    - C is really away from (0, 0) (more than HOSTED_OFFSET: a list scrolled 1 or 2 points under a bar isn't), on
      the screen (not above or left of it, as a header scrolled up is), and not inside a scroll view's content
      (a parallax header's pinned image is the tell's shape too; a share sheet or a picker is never scroll content);
    and, among its descendants' frames (with area; a scroll view's content is left out, since it runs past the view):
    - all fit inside (0, 0, C's width, C's height) (else "unknown");
    - one lies clearly outside C's frame on the screen (else nothing says the frames aren't the screen's: left as is).
    One walk finds the tells (linear: a deep React Native tree read 4x slower with a subtree walk at every node,
    Opus review 7); only the few hosts' subtrees are walked again. Bottom-up: an inner host is placed in its parent's
    space first, so an outer one sees screen frames, or its own space's when it is a host too."""
    slack, offset = HOSTED_SLACK, HOSTED_OFFSET
    hosts: dict[ET.Element, int] = {}  # host -> its depth
    # (node, its parent, its depth, inside a scroll view's content); the root's frame is never a tell
    stack: list[tuple[ET.Element, ET.Element | None, int, bool]] = [(root, None, 0, False)]
    while stack:
        node, parent, depth, scrolled = stack.pop()
        if len(node):
            inside = scrolled or (node.get("type") or node.tag) in _CLIPPING_TYPES
            stack.extend((child, node, depth + 1, inside) for child in node)
        if parent is None or scrolled or parent in hosts:
            continue
        try:  # (the cheap part first: nearly every node is away from (0, 0))
            if abs(float(node.get("x", 0))) > slack or abs(float(node.get("y", 0))) > slack:
                continue
        except ValueError:
            continue
        x, y, w, h = _rect(node)
        if w <= 0 or h <= 0 or abs(x) > slack or abs(y) > slack:
            continue
        px, py, pw, ph = _rect(parent)
        if (abs(pw - w) <= slack and abs(ph - h) <= slack and max(abs(px), abs(py)) > offset and px >= -slack
                and py >= -slack and _kind(parent) != "Application"):
            hosts[parent] = depth - 1

    def frames(node: ET.Element) -> list[tuple[float, float, float, float]]:
        out, pending = [], list(node)
        while pending:
            n = pending.pop()
            r = _rect(n)
            if r[2] > 0 and r[3] > 0:
                out.append(r)
            if _kind(n) not in CLIPPING:
                pending.extend(n)
        return out

    def mark(node: ET.Element, placed: str, dx: float = 0.0, dy: float = 0.0) -> None:
        for n in node.iter():
            if n is node:
                continue
            if n.get(RAW_ATTR) is None:
                n.set(RAW_ATTR, ",".join(repr(v) for v in _rect(n)))
            if n.get(PLACED_ATTR) != "unknown":
                n.set(PLACED_ATTR, placed)
            if dx or dy:
                x, y, _, _ = _rect(n)
                n.set("x", repr(x + dx))
                n.set("y", repr(y + dy))

    for host in sorted(hosts, key=lambda n: -hosts[n]):  # the deepest first
        x, y, w, h = _rect(host)
        inner = frames(host)
        fits = all(r[0] >= -slack and r[1] >= -slack and r[0] + r[2] <= w + slack and r[1] + r[3] <= h + slack
                   for r in inner)
        if not fits:
            mark(host, "unknown")
            continue
        if any(r[0] < x - offset or r[1] < y - offset or r[0] + r[2] > x + w + offset or r[1] + r[3] > y + h + offset
               for r in inner):
            mark(host, "moved", x, y)
        # (the tell, everything fitting, nothing outside: these may well be screen frames; an ordinary screen)

def _placed(node: ET.Element) -> tuple[str, tuple[float, float, float, float] | None]:
    """What _place_hosted found for a node: its mark and the frame XCTest gave."""
    placed, raw = node.get(PLACED_ATTR, ""), node.get(RAW_ATTR)
    if not placed or raw is None:
        return "", None
    try:
        values = tuple(float(v) for v in raw.split(","))
    except ValueError:
        return "unknown", None
    return placed, (values if len(values) == 4 else None)  # type: ignore[return-value]


def _upright_keyboard(root: ET.Element, screen: tuple[float, float]) -> None:
    """In landscape the keyboard's window holds a view of the portrait screen's size (430x932 on a 932x430
    screen), and everything in it is framed as if the phone were upright: seen on the phone 2026-11-11, the
    keyboard at (2, 117, 162, 698) turned left and (266, 117, 162, 698) turned right, where it is drawn as the
    bottom strip (0, 266, 932, 164) either way. Its frames are turned into the screen's, in place. Which way the
    phone is turned shows in which edge of that view the keys hug, as they are at the bottom of the screen."""
    width, height = screen
    parents = {child: up for up in root.iter() for child in up}
    for view in list(root.iter()):
        x, y, w, h = _rect(view)
        up = parents.get(view)
        if not (_same_rect((x, y, w, h), (0, 0, height, width)) and up is not None
                and _same_rect(_rect(up), (0, 0, width, height))):
            continue
        keys = next((_rect(n) for n in view.iter() if _kind(n) == "Keyboard" and _rect(n)[2] > 0), None)
        if keys is None:
            continue  # nothing shows which way it is turned
        hug_left = keys[0] + keys[2] / 2 < height / 2

        def turn(r: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
            x, y, w, h = r
            return (y, height - x - w, h, w) if hug_left else (width - y - h, x, h, w)
        for n in view.iter():
            for key, value in zip(("x", "y", "width", "height"), turn(_rect(n))):
                n.set(key, f"{value:g}")


def _alert(node: ET.Element) -> Alert:
    buttons = [_text(n.get("label")) or _text(n.get("name")) for n in node.iter() if _kind(n) == "Button"]
    title = _text(node.get("label")) or _text(node.get("name"))
    return Alert(title, tuple(b for b in buttons if b), _rect(node), _alert_message(node, title))


def _alert_message(node: ET.Element, title: str) -> str:
    """The alert's body: the text of its StaticTexts that are neither the title nor inside a button, in reading order,
    each once, joined by a space (AGENT-TOOLS §3.2). WDA gives an alert's title as its label and the title and the message as
    StaticTexts, so the title's own StaticText is left out."""
    parts: list[str] = []

    def walk(n: ET.Element) -> None:
        for child in n:
            kind = _kind(child)
            if kind == "Button":
                continue
            if kind == "StaticText":
                text = _text(child.get("value")) or _text(child.get("label")) or _text(child.get("name"))
                if text and text != title and text not in parts:
                    parts.append(text)
            walk(child)
    walk(node)
    return " ".join(parts)


def read(source: str, screen: tuple[float, float] | None = None, keyboard: bool = False) -> Tree:
    """Flatten WDA's XML tree into the elements worth showing, in reading order, numbered e1...
    Skips what has no size or whose centre (where a tap would land) is clipped by the screen or a
    scroll container, and the keyboard's keys unless `keyboard`. Raises DeviceError on a broken tree."""
    tree = Tree([])
    bars: list[tuple[bool, float]] = []  # (at the top?, how far it reaches in) of each bar seen
    # Everything below is numbered by visit order, so "what is inside this node" is a range of numbers.
    found: list[tuple[Element, int, tuple[int, ...]]] = []  # each listed element, its number, the bars it is inside
    covering: list[tuple[int, Bar]] = []  # the bars iOS draws over content, by number
    # Named plain views that are not listed (an `Other` whose label only repeats its identifier: React Native's
    # `testID` with the same `accessibilityLabel`), by number: drawn over an earlier element they still take the touch.
    veils: list[tuple[int, Bar]] = []
    # number ranges a later layer covers, where, whether it is a presentation (which hides bars too), and the
    # layer's own range
    hidden: list[tuple[int, int, tuple[float, float, float, float], bool, tuple[int, int]]] = []
    off_numbers: list[int] = []  # where in the visit order each entry of tree.offscreen lies
    beyond: list[tuple[int, bool]] = []  # (its place in the visit order, below?) of each element past the top or bottom

    def tally(plain: Element | None, over: Element | None, number: int) -> None:
        """Count an element that would be listed but lies wholly above or below the screen."""
        if plain is None or screen is None or (over is not None and _duplicate(over, plain)):
            return
        if plain.y + plain.height <= 0:
            beyond.append((number, False))
        elif plain.y >= screen[1]:
            beyond.append((number, True))

    def tally_all(node: ET.Element, over: Element | None, number: int) -> None:
        if _kind(node) == "Keyboard":
            return
        plain = _plain(node)
        tally(plain, over, number)
        for child in node:
            tally_all(child, plain or over, number)
    visits = [0]
    numbered: dict[int, ET.Element] = {}  # each visited node by its number...
    ends: dict[int, int] = {}  # ...and the number after its subtree
    screen_rect = (0.0, 0.0, *screen) if screen else None

    def walk(node: ET.Element, clip: tuple[float, float, float, float], in_keyboard: bool, in_tab_bar: bool,
             in_alert: bool, parent: Element | None = None, inside: tuple[int, ...] = (), depth: int = -1,
             keys_top: float | None = None, holders: tuple[tuple[float, float], ...] = ()) -> None:
        kind = _kind(node)
        depth = 0 if kind == "Application" else depth  # levels below the application
        x, y, w, h = rect = _rect(node)
        label, name, value = _text(node.get("label")), _text(node.get("name")), _text(node.get("value"))
        traits = {t.strip() for t in (node.get("traits") or "").split(",")}
        left, top, right, bottom = clip
        # The keyboard's window holds more than the Keyboard node: the views around it, and the globe and
        # dictation keys beside or below the keys. None of that is the app's (seen on the phone 2026-11-10: four
        # such lines in every answer that showed or hid the keyboard). What sits above the keys there stays
        # listed: an app's own bar over the keyboard ("Done") lives in the same window.
        keys_top = keyboard_windows.get(node, keys_top)
        in_keyboard = in_keyboard or (keys_top is not None and y >= keys_top - 1 and node not in keyboard_holders)
        if w > 0 and h > 0 and (x + w <= left or y + h <= top or x >= right or y >= bottom):
            # Wholly left or right of the screen is not content waiting off screen but another screen's: a stack
            # navigator keeps the previous one mounted at a negative x (V1.6 finding 6). Only a horizontal scroll view
            # on the screen has real content out there: what lies beyond its own width, a carousel's cards or a pager's
            # pages, whatever it is nested in.
            aside = screen_rect is not None and (x + w <= 0 or x >= screen[0]) and not any(
                x + w > h1 + 1 or x < h0 - 1 for h0, h1 in holders)
            if screen_rect is not None and not in_keyboard and not aside:
                before = len(tree.offscreen)
                tally_all(node, parent, visits[0])
                _offscreen(node, tree.offscreen, parent)
                off_numbers.extend([visits[0]] * (len(tree.offscreen) - before))
                visits[0] += 1  # the subtree takes a place in the order, so a later layer's range holds it
            return  # nothing in this subtree is on screen
        number = visits[0]
        visits[0] += 1
        numbered[number] = node
        cx, cy = x + w / 2, y + h / 2
        visible = w > 0 and h > 0 and left <= cx < right and top <= cy < bottom
        if kind == "Alert" and visible and tree.alert is None:
            tree.alert = _alert(node)
        if kind == "Keyboard" and w > 0 and h > 0:
            tree.keyboard = True  # it meets the screen (a node wholly off it returned above): a parked one doesn't
        if kind in BARS and visible and screen:
            if y < screen[1] * BAR_EDGE:
                bars.append((True, y + h))
            elif y + h > screen[1] * (1 - BAR_EDGE):
                bars.append((False, screen[1] - y))
        in_keyboard = in_keyboard or kind == "Keyboard"
        in_alert = in_alert or kind == "Alert"
        # WDA mirrors the label into name when there is no identifier
        identifier = "" if name == label else name
        role = ROLES.get(kind, kind.lower())
        loose = _no_trait(node, kind, label, value, identifier)
        if loose:
            role, label, value = loose.role, loose.label, loose.value
        if kind in COVERING_BARS:
            inside += (number,)  # a bar's own contents and the bar itself aren't covered by it
            if visible:
                cover = _keyboard_view(node, parents, screen_rect) if kind == "Keyboard" else rect
                covering.append((number, Bar(kind, cover, Element("", role, label, identifier, rect=cover)
                                             .line(ref=False, actions=False))))
                if kind == "Keyboard" and screen and cover[1] < screen[1]:
                    bars.append((False, screen[1] - cover[1]))  # a swipe on the keys scrolls nothing: stay above
        if kind == "Button" and in_tab_bar:
            role = "tab"
        elif kind == "StaticText" and "Header" in traits:
            role = "header"
        if kind == "Alert":
            worth = False
        elif role == "scroll":
            worth = True
        else:
            worth = loose is not None or ((kind in INTERACTIVE or label or value or identifier)
                                          and not (kind in CONTAINERS and not identifier))
        # ...nor is a view of that window that reaches down into the keys (`inputView` on the phone, around the
        # keys but not above them in the tree); a bar that ends where the keys begin is the app's
        worth = worth and identifier not in IOS_NOISE and node not in keyboard_holders and not (
            keys_top is not None and not in_keyboard and y + h > keys_top + 1)
        # ...nor a plain view of exactly the keyboard's size and place in another window (`inputView`, in the
        # text effects window on the phone)
        if worth and kind == "Other" and not label and not value and any(_same_rect(rect, r) for r in keyboard_rects):
            worth = False
        if (visible and not worth and kind == "Other" and (label or value or name) and not inside
                and not _is_scroll_indicator(label or name, value, traits)
                and not in_keyboard and not in_alert and node not in keyboard_holders
                and not any(_same_rect(rect, r) for r in keyboard_rects)):
            veils.append((number, Bar(kind, rect, Element("", role, label, name, value, rect)
                                      .line(ref=False, actions=False))))
        listed = parent  # the nearest listed ancestor, for what this node's children are compared with
        if visible and worth and (keyboard or not in_keyboard):
            enabled = node.get("enabled", "true") != "false" and "NotEnabled" not in traits
            # (2.1.1) a switch's value in words too ("On", "Checked"): only "1" was on, so a switch whose value said
            # "Checked" read checked=false
            checked = loose.checked if loose else _switch_checked(role, value)
            candidate = Element("", role, label, identifier, value, rect, enabled,
                                "Selected" in traits, checked, ("tap",) if loose else ROLE_ACTIONS.get(role, ()), kind,
                                in_alert, _has_focus(node, role), name, kind == "SecureTextField",
                                placeholder=_text(node.get("placeholderValue")),
                                icon_only=icon_only_button(node, kind, label, rect, in_tab_bar),
                                no_trait=loose is not None)
            candidate.placed, candidate.raw_rect = _placed(node)
            candidate.by_keyboard = keys_top is not None and not in_keyboard and _accessory_bar(node, keys_top)
            candidate.window = node.get(WINDOW_ATTR)
            if parent and _duplicate(parent, candidate):
                # the same thing as its parent, exposed twice (React Native does): list it once, the one
                # that takes an action; both or neither, the ancestor. The one listed has the focus either had
                parent.focused = candidate.focused = parent.focused or candidate.focused
                if candidate.actions and not parent.actions:
                    i = next(i for i, f in enumerate(found) if f[0] is parent)
                    found[i] = (candidate, found[i][1], found[i][2])  # in the parent's place and span
                    listed = candidate
            else:
                listed = candidate
                found.append((listed, number, inside))
        elif worth and not visible and screen_rect is not None and not in_keyboard and kind != "Alert":
            plain = _plain(node)
            tally(plain, parent, number)
            if (plain is not None and len(tree.offscreen) < MAX_OFFSCREEN
                    and not (tree.offscreen and _duplicate(tree.offscreen[-1], plain))):
                tree.offscreen.append(plain)  # its centre is past the screen or its scroll view's edge
                off_numbers.append(number)
        if kind in CLIPPING:
            clip = (max(left, x), max(top, y), min(right, x + w), min(bottom, y + h))
            if screen and w > 0 and x >= -1 and x + w <= screen[0] + 1:  # (one that is itself on the screen)
                holders += ((x, x + w),)
        spans = []  # the numbers each child's subtree used
        for child in node:
            start = visits[0]
            walk(child, clip, in_keyboard, in_tab_bar or kind == "TabBar", in_alert, listed, inside, depth + 1, keys_top,
                 holders)
            spans.append((start, visits[0]))
        ends[number] = visits[0]
        if screen_rect and depth + 1 <= LAYER_MAX_DEPTH:
            for k, child in enumerate(node):
                if k and spans[k][1] > spans[k][0]:  # the earlier children, under what the layer hides
                    rects, presented = _layer(child, spans[k], found, screen_rect, numbered, ends, kind)
                    hidden.extend((spans[0][0], spans[k][0], r, presented, spans[k]) for r in rects)

    inf = math.inf
    root = _parse(source, screen)
    parents = {child: up for up in root.iter() for child in up}
    _tag_windows(root)
    # On the phone the keyboard has a window of its own: Window > a full-screen view > [an empty view, the strip
    # with the globe key, the views holding the Keyboard node].
    keyboard_holders: set[ET.Element] = set()  # the views a keyboard sits in, below its window
    keyboard_windows: dict[ET.Element, float] = {}  # the highest of them, and where its keys begin
    for n in root.iter():
        if _kind(n) == "Keyboard" and _rect(n)[3] > 0:
            window, up = n, parents.get(n)
            while up is not None and _kind(up) not in ("Window", "Application"):
                keyboard_holders.add(up)
                window, up = up, parents.get(up)
            if window is not n:
                keyboard_windows[window] = min(_rect(n)[1], keyboard_windows.get(window, math.inf))
    app_window = next((c for c in root if _kind(c) == "Window"), None)  # the app's own window: the first

    def _accessory_bar(node: ET.Element, keys_top: float) -> bool:
        """(1.9.0; CodeRabbit, PR #22 cycles 1 and 2) Is this node in the keyboard's input accessory: in a window of the
        keyboard's own (never the app's first window, whatever its toolbar), below it an ancestor that is a Toolbar, or a
        bar at most ACCESSORY_MAX tall, whose bottom touches the keys' top (2 pt)? The one edge every Done check uses."""
        up, bar = parents.get(node), False
        while up is not None and _kind(up) not in ("Window", "Application"):
            _, y, _, h = _rect(up)
            if (_kind(up) == "Toolbar" or 0 < h <= ACCESSORY_MAX) and abs(y + h - keys_top) <= 2:
                bar = True
            up = parents.get(up)
        return bar and up is not None and _kind(up) == "Window" and up is not app_window
    keyboard_rects = [_keyboard_view(n, parents, screen_rect) for n in root.iter()
                      if _kind(n) == "Keyboard" and _rect(n)[3] > 0]
    if _kind(root) == "Application" and (bundle := _text(root.get("bundleId"))):
        tree.app = (_text(root.get("label")) or _text(root.get("name")) or bundle, bundle)
    walk(root,(0.0, 0.0, screen[0], screen[1]) if screen else (-inf, -inf, inf, inf), False, False, False)
    if tree.app and tree.app[1] in fromothers.KNOWN_APPS:  # §21.1: only where the tool can know
        theirs = fromothers.mark(root, tree.app[1], screen)
        for e, number, _ in found:
            if e.role in fromothers.MARKED_ROLES and numbered.get(number) in theirs:
                e.others = True
    tree.structure = _structure(root, screen_rect)
    tree.back = _back_of(root, screen, parents) if screen else None

    # The field iOS says has the keyboard focus is in front: a layer that would hide it is no layer there (seen on the
    # phone 2026-11-14: Calendar's search results, a full-screen container that starts with an empty full-screen view
    # like a sheet's backdrop, hid the search bar whose field had the keyboard). Only the runner's focus says so.
    # Only the focused element is exempt: the rest of what the layer covers stays hidden (a modal over a form whose
    # field kept the focus still hides the form's buttons).
    focused = {number for e, number, _ in found if e.focused}
    keyboards = {n for n, bar in covering if bar.kind == "Keyboard"}

    def over(number: int, point: tuple[float, float], barlike: bool) -> tuple[int, int] | None:
        """The range of the layer that hides it, else None. Opaque content leaves bars and their children alone
        (the cover logic handles touches near them); a presentation dims them. The keyboard is always in front."""
        return next((layer for a, b, rect, presented, layer in hidden
                     if a <= number < b and _holds(rect, point) and (presented or not barlike)), None)
    shown: list[tuple[Element, int, tuple[int, ...]]] = []
    under: list[tuple[Element, tuple[int, int]]] = []  # what a layer hides, with that layer's range
    for e, number, inside in found:
        layer = None if number in focused or keyboards & set(inside) else over(number, e.center,
                                                                               bool(inside) or e.type in BARS)
        if layer is None:
            shown.append((e, number, inside))
        else:
            under.append((e, layer))
    live = [(n, bar) for n, bar in covering if bar.kind == "Keyboard"
            or over(n, (bar.rect[0] + bar.rect[2] / 2, bar.rect[1] + bar.rect[3] / 2), False) is None]
    bar_numbers = {n for n, _ in covering}
    area = screen[0] * screen[1] if screen else math.inf
    ahead = [(o, m, set(within)) for o, m, within in shown]
    for e, number, inside in shown[:MAX_ELEMENTS]:
        node = numbered.get(number)
        bars_over = [(n, bar) for n, bar in live if n not in inside and _meets(e.rect, bar.rect)
                     and not (bar.kind in ON_BAR_KINDS and node is not None and _is_back(node)
                              and number >= ends.get(n, number + 1) and _on_bar(node, bar.rect, parents))]
        over = {n for n, _ in bars_over}
        # then every later listed element that is neither its descendant nor a layer, nor part of a bar over it
        later = tuple(Bar(o.type, o.rect, o.line(ref=False, actions=False)) for o, m, within in ahead
                      if m >= ends[number] and m not in bar_numbers and not over & within
                      and o.role not in PASSIVE and o.width * o.height < OVERLAY_MAX * area and _meets(e.rect, o.rect))
        # ...and every later unlisted named view over its centre (`later` only knows what the list holds)
        named = tuple(bar for m, bar in veils if m >= ends[number] and bar.rect[2] * bar.rect[3] < OVERLAY_MAX * area
                      and _holds(bar.rect, e.center))
        e.covered_by = tuple(bar for _, bar in bars_over) + later + named
    tree.items = [e for e, _, _ in shown[:MAX_ELEMENTS]]
    tree.more = max(0, len(shown) - MAX_ELEMENTS)
    for i, e in enumerate(tree.items, 1):
        e.ref = f"e{i}"

    def front(layer: tuple[int, int]) -> Element | None:
        """What the layer shows first with a name: what the agent closes or answers. The element, not its
        line: its ref here is this read's, and the agent's list may know it under another."""
        inside = [e for e, n, _ in shown[:MAX_ELEMENTS] if layer[0] <= n < layer[1]]
        return next((e for e in inside if e.label or e.identifier), inside[0] if inside else None)
    tree.behind = [(e, front(layer)) for e, layer in under[:MAX_OFFSCREEN]]
    presented = [(a, b, layer) for a, b, _, is_presented, layer in hidden if is_presented]
    open_side = [below for n, below in beyond if not any(a <= n < b for a, b, _ in presented)]
    tree.below = sum(open_side)
    tree.above = len(open_side) - tree.below
    for e, n in zip(tree.offscreen, off_numbers):  # off screen and under a sheet: closing the sheet comes first
        layer = next((layer for a, b, layer in presented if a <= n < b), None)
        if layer is not None and len(tree.behind) < MAX_OFFSCREEN:
            tree.behind.append((e, front(layer)))
    for top, reach in ([] if tree.alert else bars):  # bars behind an alert aren't what a swipe would meet
        if top:
            tree.top_inset = max(tree.top_inset or 0.0, reach)
        else:
            tree.bottom_inset = max(tree.bottom_inset or 0.0, reach)
    trace.built()
    return tree


STRUCTURE_KINDS = {"NavigationBar": "nav", "TabBar": "tabs", "Toolbar": "toolbar", "Table": "list",
                   "CollectionView": "list", "ScrollView": "list", "WebView": "web"}
INPUT_TYPES = {"TextField", "SecureTextField", "TextView"}  # a scroll view holding one of these is a form
SCROLLERS = {"ScrollView", "Table", "CollectionView", "WebView"}  # what moves its content: what lies inside scrolls


def _on_screen(node: ET.Element, screen: tuple[float, float, float, float] | None) -> bool:
    x, y, w, h = _rect(node)
    if w <= 0 or h <= 0:
        return False
    return screen is None or (screen[0] <= x + w / 2 < screen[0] + screen[2] and screen[1] <= y + h / 2 < screen[1] + screen[3])


def _reaches(node: ET.Element, screen: tuple[float, float, float, float] | None) -> bool:
    """Does the node's frame reach into the screen, or has it no frame at all (a root that doesn't render)? Its
    children may be on screen when its own centre isn't (a tall wrapper of scroll content)."""
    x, y, w, h = _rect(node)
    if w <= 0 or h <= 0:
        return True
    return screen is None or (x < screen[0] + screen[2] and x + w > screen[0] and y < screen[1] + screen[3] and y + h > screen[1])


_CONTENT_ID = re.compile(r"[:@/\\]|\d{6}|[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}")
_ID_SHAPE = re.compile(r"[A-Za-z0-9._\- ]+")  # (an allow-list, review 1.7 B-L4: what developers write; iOS's own ids too)
STRUCTURAL_ID_MAX = 64


def structural_id(name: str) -> bool:
    """Is this identifier one a developer wrote (kept in a place's key, and so in the map file), not one that carries
    content? An id with a `:`, `@`, `/` or `\\` (a prefix and then content: seen on the phone 2026-11-14, Calendar's
    `event-shown:<the event's title>`), six digits in a row, a UUID, a letter outside ASCII, or more than 64 characters is
    left out, and so is any character but ASCII letters, digits, `.`, `_`, `-` and the space (an allow-list, review 1.7
    B-L4: a name such as "O'Brien", or a title with a `,`, `?`, `!`, `#` or `&`, is content). Spaces are kept: iOS's own
    ids have them ("Quick Entry Title Field")."""
    return (0 < len(name) <= STRUCTURAL_ID_MAX and _ID_SHAPE.fullmatch(name) is not None
            and _CONTENT_ID.search(name) is None)


def _structure(root: ET.Element, screen: tuple[float, float, float, float] | None) -> Structure:
    """What the screen is made of (see Structure), from the parsed tree. Only what is on screen counts; the keyboard
    and an alert are not part of the app's screen. A list row is a Cell and everything inside it: its identifier and
    text are content, so they take no part."""
    kinds: list[str] = []
    ids: set[str] = set()
    lists: list[str] = []
    scrolled: set[str] = set()
    bars: list[ET.Element] = []

    def visit(node: ET.Element, in_container: bool, in_scroll: bool) -> None:
        kind = _kind(node)
        if kind in ("Keyboard", "Alert", "Cell"):
            return
        centred = kind == "Application" or _on_screen(node, screen)
        if not centred and not _reaches(node, screen):
            return  # wholly off screen
        label, name = _text(node.get("label")), _text(node.get("name"))
        named = (centred and bool(name) and name != label and name not in IOS_NOISE and name not in KEYBOARD_IDS
                 and kind not in ("Application", "Window", "NavigationBar") and structural_id(name))
        if named:
            ids.add(name)  # (an id that carries content never goes into a key: structural_id)
            if in_scroll:
                scrolled.add(name)
        shown = STRUCTURE_KINDS.get(kind)
        if shown == "list" and kind == "ScrollView" and any(_kind(n) in INPUT_TYPES for n in node.iter()):
            shown = "form"
        if shown is not None and not (centred or _rect(node)[2] > 0 and _rect(node)[3] > 0):
            shown = None  # (a node with no frame shows nothing of its own)
        if shown is not None and not in_container:
            kinds.append(shown)
        scrolls = kind in SCROLLERS
        if scrolls and shown is not None and not in_scroll:
            lists.append(name if named else "")  # (the list itself doesn't move when its rows do)
        if kind == "NavigationBar" and centred:
            bars.append(node)
        for child in node:
            visit(child, in_container or shown is not None, in_scroll or scrolls)

    visit(root, False, False)
    title = ""
    if bars:
        bar = min(bars, key=lambda n: _rect(n)[1])
        texts = [n for n in bar.iter() if _kind(n) == "StaticText" and (_text(n.get("label")) or _text(n.get("value")))]
        heads = [n for n in texts if "Header" in (n.get("traits") or "")]
        pick = (heads or texts or [None])[0]
        title = (_text(pick.get("label")) or _text(pick.get("value"))) if pick is not None else _text(bar.get("name"))
    return Structure(tuple(kinds), tuple(sorted(ids)), title, tuple(sorted(lists)), tuple(sorted(scrolled)))


WINDOW_ATTR = "tw-window"  # (1.10.0) set on each node of a read's raw tree: the name of the Window it lies in (_tag_windows)


def _tag_windows(root: ET.Element) -> None:
    """Mark every node with the raw name of the nearest Window above it (itself, for a window): "" for a window with no
    name, no mark outside any window. From the raw XML, so a window that isn't listed (no identifier, or a name that
    only repeats its label) still counts (review R192 M1). Iterative: a deep tree doesn't reach the recursion limit."""
    stack: list[tuple[ET.Element, str | None]] = [(root, None)]
    while stack:
        node, window = stack.pop()
        if _kind(node) == "Window":
            window = _text(node.get("name"))
        if window is not None:
            node.set(WINDOW_ATTR, window)
        stack.extend((child, window) for child in node)


def _plain(node: ET.Element) -> Element | None:
    """The element a node would be listed as, without what only a visible one gets (covers, duplicate folding):
    for the off-screen list. None when it wouldn't be listed."""
    kind = _kind(node)
    _, _, w, h = rect = _rect(node)
    label, name, value = _text(node.get("label")), _text(node.get("name")), _text(node.get("value"))
    traits = {t.strip() for t in (node.get("traits") or "").split(",")}
    identifier = "" if name == label else name
    role = "header" if kind == "StaticText" and "Header" in traits else ROLES.get(kind, kind.lower())
    loose = _no_trait(node, kind, label, value, identifier)
    if loose:
        role, label, value = loose.role, loose.label, loose.value
    worth = role == "scroll" or loose is not None or ((kind in INTERACTIVE or label or value or identifier)
                                                       and not (kind in CONTAINERS and not identifier))
    worth = worth and identifier not in IOS_NOISE
    if not worth or w <= 0 or h <= 0 or kind in ("Alert", "Keyboard"):
        return None
    enabled = node.get("enabled", "true") != "false" and "NotEnabled" not in traits
    placed, raw = _placed(node)
    return Element("", role, label, identifier, value, rect, enabled, "Selected" in traits,
                   loose.checked if loose else _switch_checked(role, value),
                   ("tap",) if loose else ROLE_ACTIONS.get(role, ()), kind, False, _has_focus(node, role), name,
                   kind == "SecureTextField", placeholder=_text(node.get("placeholderValue")),
                   no_trait=loose is not None, placed=placed, raw_rect=raw,  # (a hosted one keeps its mark: CodeRabbit, PR #18)
                   window=node.get(WINDOW_ATTR))


def _offscreen(node: ET.Element, out: list[Element], over: Element | None = None) -> None:
    """Add a subtree that lies wholly outside the screen (or its scroll view) to `out`, in reading order, up to
    MAX_OFFSCREEN. A keyboard's keys are never targets: its subtree is skipped (a parked one sits below the screen).
    An element that only repeats the one it is in (`over`; React Native exposes a text twice) is added once, as
    on screen: seen on the phone 2026-11-10 as every off-screen change said twice."""
    if len(out) >= MAX_OFFSCREEN or _kind(node) == "Keyboard":
        return
    plain = _plain(node)
    if plain is not None and over is not None and _duplicate(over, plain):
        plain = None
    if plain is not None:
        out.append(plain)
    for child in node:
        _offscreen(child, out, plain or over)


def _keyboard_view(keyboard: ET.Element, parents: dict[ET.Element, ET.Element],
                   screen: tuple[float, float, float, float] | None) -> tuple[float, float, float, float]:
    """Where the keyboard is drawn: its highest ancestor smaller than the screen. The strip of suggestions above
    the keys and the globe and dictation keys below them are the keyboard's too, outside its own rect."""
    rect = _rect(keyboard)
    if screen is None:
        return rect
    up = parents.get(keyboard)
    while up is not None and _kind(up) not in ("Window", "Application"):
        r = _rect(up)
        if r[2] * r[3] >= LAYER_COVER * screen[2] * screen[3]:
            break
        rect, up = r, parents.get(up)
    return rect


def _holds(rect: tuple[float, float, float, float], point: tuple[float, float]) -> bool:
    return rect[0] <= point[0] < rect[0] + rect[2] and rect[1] <= point[1] < rect[1] + rect[3]


def _meets(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
    """Do two rects share some area?"""
    o = _overlap(a, b)
    return o[2] > 0 and o[3] > 0


def _backdrop(span: tuple[int, int], found: list[tuple[Element, int, tuple[int, ...]]],
              screen: tuple[float, float, float, float], numbered: dict[int, ET.Element], ends: dict[int, int]) -> int | None:
    """The number of the backdrop the layer (its nodes numbered `span`) holds before its other listed content,
    else None. A childless Button or Other (it may itself be listed) at the top-left, nearly as wide as the
    screen and a good part as tall. Listed content that wraps it doesn't come before it."""
    listed = [number for _, number, _ in found if span[0] <= number < span[1]]
    for n in range(span[0], span[1]):
        node = numbered.get(n)
        if node is None or _kind(node) not in ("Button", "Other") or len(node):
            continue
        x, y, w, h = _rect(node)
        if (x <= 1 and y <= 1 and w >= BACKDROP_WIDTH * screen[2] and h >= BACKDROP_HEIGHT * screen[3]
                and not any(m < n and ends[m] <= n for m in listed)):
            return n
    return None


def _accessory_window(child: ET.Element, parent_kind: str, span: tuple[int, int],
                      found: list[tuple[Element, int, tuple[int, ...]]], numbered: dict[int, ET.Element],
                      screen: tuple[float, float, float, float]) -> bool:
    """Is this layer UIKit's window for the keyboard's accessory bar, in the shape UIKit gives it: a Window (or a
    full-screen view right inside one) holding plain views, one of which is the bar's container: a plain view, not
    full-screen, whose children are its toolbar(s) and the plain view named `inputView`. Everything the layer lists
    is inside that container. An app's own element named `inputView` (a React Native testID) inside a modal is not
    that shape, so the modal stays a layer."""
    if _kind(child) != "Window" and not (parent_kind == "Window" and _kind(child) == "Other"):
        return False
    area = screen[2] * screen[3]
    holders = [n for n in child.iter() if _kind(n) == "Other" and n.get("name") == INPUT_VIEW and not len(n)]
    parents = {c: up for up in child.iter() for c in up}
    for view in holders:
        container = parents.get(view)
        if container is None or container is child or _kind(container) != "Other":
            continue
        if (o := _overlap(_rect(container), screen))[2] * o[3] >= LAYER_COVER * area:
            continue
        # its other children are toolbars, or plain views wrapping one (seen on the phone 2026-11-14: Reminders' bar is a
        # labelled plain view holding the Toolbar)
        if any(c is not view and not (_kind(c) == "Toolbar" or (_kind(c) == "Other" and any(
                _kind(n) == "Toolbar" for n in c.iter()))) for c in container):
            continue
        up = parents.get(container)  # between the container and the layer: plain views only
        while up is not None and up is not child and _kind(up) == "Other":
            up = parents.get(up)
        if up is not child:
            continue
        own = set(container.iter())
        if all(numbered.get(number) in own for _, number, _ in found if span[0] <= number < span[1]):
            return True
    return False


def _layer(child: ET.Element, span: tuple[int, int], found: list[tuple[Element, int, tuple[int, ...]]],
           screen: tuple[float, float, float, float], numbered: dict[int, ET.Element], ends: dict[int, int],
           parent_kind: str = "") -> tuple[list[tuple[float, float, float, float]], bool]:
    """The places a later sibling hides in the earlier ones (empty when it is no layer; see LAYER_MAX_DEPTH, the
    caller checks the depth), and whether it is a presentation. With a backdrop and something to act on: its whole
    rect, and bars are hidden too (a sheet dims them). With no backdrop: the rects of what it lists, when they
    fill half the screen, and bars stay. The keyboard's window is no layer: it starts with an empty full-screen
    view and has keys outside the keyboard ("Next keyboard"), yet it hides nothing but the keys' own area.
    One holding a Popover (the share sheet) is a presentation even with nothing listed to act on: its share
    targets list as text."""
    area = screen[2] * screen[3]
    if area <= 0 or (a := _overlap(_rect(child), screen))[2] * a[3] < LAYER_COVER * area:
        return [], False
    kinds = {_kind(n) for n in child.iter()}
    if "Keyboard" in kinds:
        return [], False
    if _accessory_window(child, parent_kind, span, found, numbered, screen):
        # the window of the keyboard's accessory bar (UIKit hosts it in a full-screen window that starts with an empty
        # full-screen view, like a sheet's backdrop): it hides nothing but its own bar (seen on the phone 2026-11-14:
        # Reminders' bar over the keyboard hid the whole New Reminder sheet, its title field too)
        return [], False
    if "Popover" in kinds:  # a share sheet or popover: a touch outside it closes it, never reaches the app
        return [_rect(child)], True
    # what the layer lists below itself, and itself when it is a scroll view (a scroll view is content)
    inner = [e for e, number, _ in found if (span[0] < number < span[1] or (number == span[0] and e.role == "scroll"))
             and (e.role == "scroll" or (o := _overlap(e.rect, screen))[2] * o[3] < WRAPPER * area)]
    if (dim := _backdrop(span, found, screen, numbered, ends)) is not None:
        acts = any(e.actions for e, number, _ in found if span[0] < number < span[1] and number != dim)
        return ([_rect(child)] if acts else []), True
    if _union_area([_overlap(e.rect, screen) for e in inner]) >= LAYER_FILL * area:
        return [e.rect for e in inner], False
    return [], False


def elements(source: str, screen: tuple[float, float] | None = None, keyboard: bool = False) -> list[Element]:
    return read(source, screen, keyboard).items


def alert_line(alert: Alert) -> str:
    """`Alert: "<title>" "<message>" [b1] [b2]`. The message is redacted, then cut like element text (`clip`), and left out
    when empty. A policy word is never matched on it (policy matches buttons only)."""
    message = f" {clip(alert.message)}" if alert.message.strip() else ""
    return f"Alert: {quoted(alert.title)}{message} " + " ".join(f"[{shown(b)}]" for b in alert.buttons)


ICON_MAX = 64.0  # points: a button this small and square, with a label and no visible text of its own, is an icon
ICON_SHAPE = (0.7, 1.4)  # its width over its height


def icon_only_button(node: ET.Element, kind: str, label: str, rect: tuple[float, float, float, float],
                     in_tab_bar: bool = False) -> bool:
    """Is this button an icon with no visible text (AGENT-TOOLS §17.1)? Its label then is VoiceOver's, which a user
    looking at the glass doesn't read. The tree doesn't say what is drawn, so this is a heuristic: a button (not a
    tab) that has a label, and no StaticText with text inside it, and either holds an image, or is small and
    roughly square (at most ICON_MAX points, width over height within ICON_SHAPE). A text button has its words as
    a StaticText child (React Native) or is wider than it is tall (UIKit), so it isn't taken for an icon."""
    if kind != "Button" or in_tab_bar or not label:
        return False
    inside = [n for n in node.iter() if n is not node]
    if any(_kind(n) == "StaticText" and (_text(n.get("label")) or _text(n.get("value"))) for n in inside):
        return False
    if any(_kind(n) == "Image" for n in inside):
        return True
    w, h = rect[2], rect[3]
    return 0 < w <= ICON_MAX and 0 < h <= ICON_MAX and ICON_SHAPE[0] <= w / h <= ICON_SHAPE[1]


def on_glass(items: list[Element]) -> list[Element]:
    """`items` without what the keyboard covers at its centre: a user can't see those (AGENT-TOOLS §17.1). What
    lies past a scroll view's edge or behind a sheet is not in the list to begin with."""
    return [e for e in items
            if not any(b.kind == "Keyboard" and b.rect[0] <= e.center[0] < b.rect[0] + b.rect[2]
                       and b.rect[1] <= e.center[1] < b.rect[1] + b.rect[3] for b in e.covered_by)]


# (review R200v H1) said as known: the read ran out of the time it was given (a short budget may be why), not that the
# screen never answers
ELEMENTS_NONE = "Elements: none (the screen's elements weren't read within the time given)"
ELEMENTS_PART = "Elements: partly read (not all of the screen's elements were read within the time given; more may be missing)"


# (2.0) a target by id, label, text or element ref on a screen that gave no elements, or only some (the daemon's
# not_found says it; a repair and a route's count read it: review R200v M1)
# (CodeRabbit, PR #26) the o refs only when the picture's text could be read; else a point of a fresh screenshot
HINT_NO_ELEMENTS = ("This screen's elements weren't read within the time given, so there are none to find: look shows "
                    "the text read from its picture as o refs when it can read it; touch one of them or a text it "
                    "shows ({text}, with tap or long_press), else a point {x, y} of a fresh screenshot.")
HINT_PART_ELEMENTS = ("Not all of this screen's elements were read within the time given, so the element may be among "
                      "those left out: look shows the text read from its picture as o refs when it can read it; touch "
                      "one of them or a text it shows ({text}, with tap or long_press), else a point {x, y} of a fresh "
                      "screenshot.")


def cut_hint(text: str) -> bool:
    """Does a refusal's text carry the hint of a screen read in part (not_found only because elements weren't read)?"""
    return HINT_NO_ELEMENTS in text or HINT_PART_ELEMENTS in text


def tier_line(tier: str) -> str | None:
    """The header line that says a read was cut short (route version 9), or None for a whole tree."""
    return {"root": ELEMENTS_NONE + ".", "shallow": ELEMENTS_PART + "."}.get(tier)


def describe(items: list[Element], screen: tuple[float, float], scale: float | None = None,
             app: tuple[str, str] | None = None, alert: Alert | None = None, keyboard: bool = False,
             more: int = 0, off: tuple[int, int] = (0, 0), tier: str = "full") -> str:
    """The full list (docs/AGENT-TOOLS.md §3.2): the header lines, then one line per element.
    `app` is (name, bundle id); `off` is how many elements lie (above, below) the screen; `tier`: how much of the
    tree was read (Tree.tier)."""
    head, shown, tail = describe_parts(items, screen, scale, app, alert, keyboard, more, off, tier)
    return "\n".join([*head, *(e.line() for e in shown), *tail])


def describe_parts(items: list[Element], screen: tuple[float, float], scale: float | None = None,
                   app: tuple[str, str] | None = None, alert: Alert | None = None, keyboard: bool = False,
                   more: int = 0, off: tuple[int, int] = (0, 0),
                   tier: str = "full") -> tuple[list[str], list[Element], list[str]]:
    """`describe` in three parts: the header lines, the elements that are listed, and the lines after them. (A brief
    answer, §13.4, lists only some of the elements between the first two and the last.)"""
    eyes = USERS_EYES.get()
    if eyes:
        items = on_glass(items)
    size = f"{round(screen[0])}x{round(screen[1])} pt" + (f" @{scale:g}x" if scale else "")
    # a user sees no counts: `more below` / `more above` where a scroll view has more beyond the glass (§17.1)
    beyond = ", ".join((f"more {side}" if eyes else f"+{n} {side}") for n, side in ((off[1], "below"), (off[0], "above"))
                       if n > 0)
    lines = [f"Screen {size} · {len(items)} elements" + (f" ({beyond})" if beyond else "")]
    if app:
        lines.append(f"App: {app[0]} ({app[1]})")
    if alert:
        lines.append(alert_line(alert))
    if keyboard:
        lines.append("Keyboard: shown")
    if (cut := tier_line(tier)) is not None:
        lines.append(cut)
    tail = []
    if more:
        tail.append("(more below; scroll)" if eyes else f"(+{more} more below; scroll)")
    if not items and cut is None:
        tail.append("(nothing visible; the app may still be loading)")
    return lines, items, tail


@dataclass(frozen=True)
class Target:
    """What a tool acts on (docs/AGENT-TOOLS.md §2): exactly one of `ref`, `id`, `label`, `text`,
    or the point `x`, `y`; `index` (0-based, reading order) only with id, label or text."""
    ref: str | None = None
    id: str | None = None
    label: str | None = None
    text: str | None = None
    x: float | None = None
    y: float | None = None
    index: int | None = None

    @property
    def kind(self) -> str:
        """"ref", "id", "label", "text" or "point"."""
        for name in ("ref", "id", "label", "text"):
            if getattr(self, name) is not None:
                return name
        return "point"

    @property
    def point(self) -> tuple[float, float] | None:
        return None if self.x is None or self.y is None else (self.x, self.y)


_TARGET_KEYS = ("ref", "id", "label", "text", "x", "y", "index")
TARGET_HELP = ('a target is exactly one of {"ref": "e3"}, {"id": "login-button"}, {"label": "Log in"}, '
               '{"text": "Log in"} or {"x": 120, "y": 300}, plus an optional "index" with id, label or text')


def _number(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def parse_target(raw: dict | None) -> Target:
    """A target from a tool's arguments. Raises Refused("bad_params") for anything else: no target,
    two kinds, half a point, `index` with a ref or a point, a wrong type, an unknown key."""
    if not isinstance(raw, dict):
        raise Refused("bad_params", f"target must be an object; {TARGET_HELP}")
    given = {k: v for k, v in raw.items() if v is not None}  # a JSON null is the same as absent
    unknown = sorted(set(given) - set(_TARGET_KEYS))
    if unknown:
        raise Refused("bad_params", f"unknown target key {unknown[0]!r}; {TARGET_HELP}")
    kinds = [k for k in ("ref", "id", "label", "text") if k in given]
    if ("x" in given) != ("y" in given):
        raise Refused("bad_params", f"a point needs both x and y; {TARGET_HELP}")
    if "x" in given:
        kinds.append("point")
    if len(kinds) != 1:
        raise Refused("bad_params", f"a target takes exactly one kind, not {len(kinds)}; {TARGET_HELP}")
    for k in ("ref", "id", "label", "text"):
        if k in given and (not isinstance(given[k], str) or not given[k].strip()):
            raise Refused("bad_params", f"target {k} must be a non-empty string")
    for k in ("x", "y"):
        if k in given and not _number(given[k]):
            raise Refused("bad_params", f"target {k} must be a number in points")
    index = given.get("index")
    if index is not None:
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            raise Refused("bad_params", "target index must be a whole number, 0 or more")
        if kinds[0] in ("ref", "point"):
            raise Refused("bad_params", f"target index goes with id, label or text, not with {kinds[0]}")
    return Target(**{k: (float(v) if k in ("x", "y") else v) for k, v in given.items()})


MAX_CANDIDATES = 5


# (2.0.4) Arabic as people write it and as a picture's text reads it: the marks that carry no letter (short vowels and the
# like, the stretching tatweel, the bidi controls) are dropped, the forms of alef, ya, ta marbuta and kaf are one, and
# the Arabic-Indic and the Persian digits are the ASCII ones. Applied to both sides of every text match.
_ARABIC_FOLD = {**{c: None for c in (*range(0x064B, 0x0660), 0x0670, 0x0640, 0x061C, 0x200E, 0x200F, 0x200B, 0x200C,
                                     0x200D, *range(0x202A, 0x202F), *range(0x2066, 0x206A), 0xFEFF)},
                **{c: "ا" for c in (0x0622, 0x0623, 0x0625, 0x0671)},  # آ أ إ ٱ -> ا
                0x06CC: "ي",  # (Persian) ی -> ي
                0x06A9: "ك",  # ک -> ك
                **{0x0660 + i: str(i) for i in range(10)},  # ٠-٩
                **{0x06F0 + i: str(i) for i in range(10)}}  # ۰-۹
# (2.0.4 part 3, review L1) alef maqsura and ya, ta marbuta and ha are real word pairs (على "on" / علي a name, كتابة "writing"
# / كتابه "his book"): one only where nothing matched as written (FOLD_LETTERS), and a match found so must be the only one
_ARABIC_LETTERS = {**_ARABIC_FOLD, 0x0649: "ي", 0x0629: "ه"}  # ى -> ي, ة -> ه
T = TypeVar("T")
FOLD_LETTERS: "contextvars.ContextVar[bool]" = contextvars.ContextVar("tapwright_fold_letters", default=False)
# (CodeRabbit, PR #32) a selector's words matched as written first (white space and case aside, no Arabic folded): two
# controls whose words fold to one (سأل and سال) are told apart by the one the agent wrote
LITERAL: "contextvars.ContextVar[bool]" = contextvars.ContextVar("tapwright_literal", default=False)


def fold_arabic(text: str) -> str:
    """(2.0.4) `text` with Arabic written one way (see _ARABIC_FOLD; with FOLD_LETTERS set, _ARABIC_LETTERS too); text with
    no Arabic character in it is returned as it is."""
    if LITERAL.get() or not any("؀" <= c <= "ۿ" or c in "‎‏؜﻿" for c in text):
        return text
    return text.translate(_ARABIC_LETTERS if FOLD_LETTERS.get() else _ARABIC_FOLD)


def as_written(find: "Callable[[], list[T]]") -> "list[T]":
    """(CodeRabbit, PR #32) What `find` finds with no Arabic folded (LITERAL): the selector's words as written, first."""
    token = LITERAL.set(True)
    try:
        return find()
    finally:
        LITERAL.reset(token)


def folding_letters(find: "Callable[[], list[T]]") -> "list[T]":
    """(2.0.4 part 3, review L1) What `find` finds with alef maqsura and ya, ta marbuta and ha one (FOLD_LETTERS), kept only
    when it is one thing: a fallback for a text that matched nothing as written."""
    token = FOLD_LETTERS.set(True)
    try:
        found = find()
    finally:
        FOLD_LETTERS.reset(token)
    return found if len(found) == 1 else []


def norm_letters(text: str) -> str:
    """(2.0.4 part 3, review L1) _norm with FOLD_LETTERS set."""
    token = FOLD_LETTERS.set(True)
    try:
        return _norm(text)
    finally:
        FOLD_LETTERS.reset(token)


def _norm(text: str) -> str:
    """A selector's text and the screen's as they are compared: casefolded, every run of white space (a no-break or
    narrow no-break space too: iOS writes U+202F before "PM") one plain space, as an element's line shows it, Arabic
    written one way (fold_arabic, 2.0.4). Otherwise exact (1.7.8, X item 3: a photo cell's label as listed was not_found)."""
    return " ".join(fold_arabic(text).split()).casefold()


def norm_text(text: str) -> str:
    """(2.0.4) _norm for the callers that match a picture's text against a selector (the daemon)."""
    return _norm(text)


def _inside(inner: Element, outer: Element) -> bool:
    return (outer.x <= inner.x and outer.y <= inner.y and inner.x + inner.width <= outer.x + outer.width
            and inner.y + inner.height <= outer.y + outer.height)


def _actionable(e: Element) -> bool:
    return any(a in e.actions for a in ("tap", "type", "toggle"))


def _without_nested(hits: list[Element]) -> list[Element]:
    """Of two matches where one's rect contains the other's, only the actionable one stays (a button
    and its own text child are one match). Both or neither actionable: both stay."""
    drop = set()
    for a in hits:
        for b in hits:
            if a is not b and _inside(b, a) and _actionable(a) != _actionable(b):
                drop.add(id(b if _actionable(a) else a))
    return [e for e in hits if id(e) not in drop]


def more_candidates(total: int, shown: int) -> list[str]:
    """The closing line of an `ambiguous` message that lists only some of the matches."""
    return [f'  (+{total - shown} more; use a ref or "index")'] if total > shown else []


def _forms(text: str) -> set[str]:
    """A text as a selector may name it: the screen's own words, and as an answer shows them (a test account's value
    as its placeholder), each stripped and casefolded. An agent that read `<tester2's username>` finds the element by
    it, and a script saved before with the words themselves still does (Codex, PR #10 cycle 3)."""
    return {_norm(text), _norm(shown(text))} if text else {""}


def _same_id(e: Element, want: str) -> bool:
    return bool(e.identifier) and want in (e.identifier, shown(e.identifier))


def _hits(items: list[Element], target: Target) -> tuple[list[Element], str, str]:
    """The elements an id, label or text target matches, in reading order, with how a message names the target and
    what it says when nothing matches. The matches before the alert rule (`resolve` applies that). A target matches
    the screen's words or the placeholder an answer shows for a test account's value in them (`_forms`)."""
    if target.id is not None:
        # a real identifier first; WebDriverAgent's raw name (it mirrors the label) only if none match
        hits = [e for e in items if _same_id(e, target.id)] or             [e for e in items if e.name and target.id in (e.name, shown(e.name))]
        what, miss = f'id "{target.id}"', f'nothing on screen has id "{target.id}"; look, then pick another target.'
    elif target.label is not None:
        def by_label() -> list[Element]:
            want = _norm(target.label)
            if not want and target.label.strip():
                return []  # (CodeRabbit, PR #32: words that fold to nothing never match an element with no label)
            return _without_nested([e for e in items if want in _forms(e.label)])
        # (CodeRabbit, PR #32: the words as written, then folded; part 3, L1: the letter pairs last)
        hits = as_written(by_label) or by_label() or folding_letters(by_label)
        what = f'label "{target.label}"'
        miss = f'nothing on screen has label "{target.label}"; use {{text}} for a partial match, or look.'
    else:
        # in a user's eyes (a journey) text is what shows on the glass: an icon-only button's label is VoiceOver's
        pool = [e for e in items if not (USERS_EYES.get() and e.icon_only)]

        def stage(step: int) -> list[Element]:
            want = _norm(target.text)
            if not want and target.text.strip():
                return []  # (CodeRabbit, PR #32: words that fold to nothing never match an element with no text)
            if step == 0:
                hits = [e for e in pool if want in _forms(e.label) | _forms(e.value)]
            elif step == 1:  # (2.0.4) a field named by the words it shows while empty: after its label and value
                hits = [e for e in pool if _shows_placeholder(e) and want in _forms(e.placeholder)]
            elif step == 2:
                hits = [e for e in pool if shows(e, want)]
            else:
                hits = [e for e in pool if _shows_placeholder(e) and any(want in form for form in _forms(e.placeholder))]
            return _without_nested(hits)

        def by_text() -> list[Element]:
            return next((hits for step in range(4) if (hits := stage(step))), [])
        # (CodeRabbit, PR #32: the words as written, then folded; part 3, L1: the letter pairs last). (Last review M1)
        # step by step, the words as written before folded at each: a folded exact match ("سال" for a button "سأل")
        # beats a partial one as written (a message "رسالة جديدة"), as before the written words came first
        hits = next((found for step in range(4)
                     if (found := as_written(lambda step=step: stage(step)) or stage(step))), []) \
            or folding_letters(by_text)
        what, miss = f'text "{target.text}"', f'nothing on screen shows "{target.text}"; look, then pick another target.'
    return hits, what, miss


def _shows_placeholder(e: Element) -> bool:
    """(2.0.4 part 3, review L8) Does the field show its placeholder: it has one, and no value (a filled field shows what
    it holds, not the placeholder: a user's eyes don't see it)?"""
    return bool(e.placeholder) and (not e.value or e.value == e.placeholder)


def shows(e: Element, want: str) -> bool:
    """Does the element's label or value hold `want` (stripped and casefolded) as a part, in the screen's words or as
    an answer shows them?"""
    return any(want in form for form in _forms(e.label) | _forms(e.value))


def _in_alert(hits: list[Element]) -> tuple[list[Element], str]:
    """AGENT-TOOLS v1.5: an alert's own Cancel, not the Cancel behind it. When some matches are in the alert, only
    those count, and `index` picks among them."""
    if len(hits) > 1 and any(e.in_alert for e in hits):
        return [e for e in hits if e.in_alert], " in the alert (matches behind it don't count)"
    return hits, ""


def candidates(items: list[Element], target: Target) -> list[Element]:
    """The elements `resolve` picks among for an id, label or text target, in its order: what `index` counts in. A
    recording uses it to save an `index` that finds the same element again."""
    return _in_alert(_hits(items, target)[0])[0] if target.kind in ("id", "label", "text") else []


def switch_first(items: list[Element], target: Target) -> Element:
    """The element a target names, preferring a switch: a row and its switch often share a label (what `toggle` resolves)."""
    if target.ref is None:
        try:
            return resolve([e for e in items if e.role == "switch"], target)  # type: ignore[return-value]
        except Refused as e:
            if e.code != "not_found":
                raise  # several switches match: the agent picks one
    return resolve(items, target)  # type: ignore[return-value]


def replayed_candidates(items: list[Element], target: Target, tool: str | None) -> list[Element]:
    """`candidates` as the tool that will replay the step picks among them: `toggle` counts `index` among the switches
    first (Codex, PR #10 cycle 8), every other tool among all the matches."""
    if tool == "toggle" and target.ref is None:
        hits = candidates([e for e in items if e.role == "switch"], target)
        if hits:
            return hits
    return candidates(items, target)


def replayed(items: list[Element], target: Target, tool: str | None) -> Element | tuple[float, float]:
    """`resolve` as the tool that will replay the step resolves a target."""
    return switch_first(items, target) if tool == "toggle" else resolve(items, target)


SAME_THING_SLACK = 2.0  # points two listings of one thing may differ by at each edge (frames are rounded, a wrapper pads)
SAME_THING_COVER = 0.9  # ...or the share of the larger frame the smaller one covers, one inside the other


def _same_place(a: Element, b: Element) -> bool:
    """Are the two the same thing listed twice: frames alike within SAME_THING_SLACK points, or one inside the other
    covering nearly all of it (a wrapper and its control)? An element without a size is never one."""
    if a.width <= 0 or a.height <= 0 or b.width <= 0 or b.height <= 0:
        return False
    if _same_rect(a.rect, b.rect) or all(abs(p - q) <= SAME_THING_SLACK for p, q in zip(a.rect, b.rect)):
        return True
    small, big = sorted((a, b), key=lambda e: e.width * e.height)
    return _inside(small, big) and small.width * small.height >= SAME_THING_COVER * big.width * big.height


def one_thing(hits: list[Element]) -> Element | None:
    """(2.0.3) When every match is one thing listed more than once (a React Native view and its own wrapper, both given
    the same testID: `e3 other id=closeButton @16,81 40x40` and `e4 button id=closeButton @16,81 40x40`, phone
    2026-11-26), the one to act on: the one that takes a touch, typing or a toggle; of several, a button's or a field's
    role over a bare `other`, then the innermost (the last listed, drawn on top). None when any two are at different
    places: those stay `ambiguous`. A touch on either lands on the same spot; this only spares the agent a needless
    question. `index` still counts every match (resolve answers it before asking this)."""
    if len(hits) < 2 or not all(_same_place(a, b) for i, a in enumerate(hits) for b in hits[i + 1:]):
        return None
    acting = [e for e in hits if _actionable(e)] or hits
    named = [e for e in acting if e.role != "other"] or acting
    return named[-1]


# (2.1.1) The home indicator's strip at the bottom of the screen (points). A tab bar's item reaches into it, and its
# centre lands on the label or below it: two apps ignored taps there (frame y 843-918 on a 932 pt screen: taps at y 870
# and 887 did nothing, y 852-862, the icon, worked; phone 2026-11-30).
HOME_ZONE = 34.0
TAB_AIM = 0.25  # an element touch on a tab-bar item aims this far down its frame (the icon), not at its centre
TAB_AIM_MAX = 20.0  # ... at most this many points below its top
TAB_TALL = 100.0  # an element taller than this that reaches the strip is no tab item: its centre, as before


def touch_point(el: Element, screen: tuple[float, float] | None = None) -> tuple[float, float]:
    """(2.1.1) Where an element touch lands: its centre, except on a tab-bar item (a `tab`, or an element no taller than
    TAB_TALL whose frame reaches into the home indicator's strip, the bottom HOME_ZONE points): there the upper part of
    its frame, where the icon is (TAB_AIM of its height, at most TAB_AIM_MAX points below its top)."""
    cx, cy = el.center
    if el.height <= 0:
        return cx, cy
    bottom = screen[1] if screen and len(screen) > 1 and screen[1] else None
    tab = el.role == "tab" or (bottom is not None and el.height <= TAB_TALL and el.y + el.height > bottom - HOME_ZONE
                               and el.y < bottom - HOME_ZONE)
    if not tab:
        return cx, cy
    return cx, min(cy, el.y + min(el.height * TAB_AIM, TAB_AIM_MAX))


def resolve(items: list[Element], target: Target) -> Element | tuple[float, float]:
    """The element a target names on the agent's list, or its point (a touch at x, y hits whatever
    is there, so a point never becomes an element). Several matches without an `index` are
    `ambiguous`, with candidates, unless they are one thing listed twice (one_thing); none, or an `index` past the
    matches, are `not_found`."""
    if target.point is not None:
        return target.point
    if target.ref is not None:
        for e in items:
            if e.ref == target.ref:
                return e
        raise Refused("not_found", f"{target.ref} isn't on screen any more; look again.")
    hits, what, miss = _hits(items, target)
    if not hits:
        raise Refused("not_found", miss)
    hits, where = _in_alert(hits)
    if target.index is not None:
        if target.index >= len(hits):
            raise Refused("not_found", f"index {target.index} is out of range: only {len(hits)} "
                                       f"element{'s' if len(hits) != 1 else ''} match{'es' if len(hits) == 1 else ''} "
                                       f"{what}{where}")
        return hits[target.index]

    if len(hits) > 1 and (one := one_thing(hits)) is not None:
        return one
    if len(hits) > 1:
        shown = hits[:MAX_CANDIDATES]
        raise Refused("ambiguous", f"{len(hits)} elements match {what}.\nCandidates:\n"
                      + "\n".join([*(f"  {e.line()}" for e in shown), *more_candidates(len(hits), len(shown)),
                                   'Retry with one of the refs, or add "index" (0-based).']))
    return hits[0]


class Back(NamedTuple):
    bar: bool  # a NavigationBar is on screen
    point: tuple[float, float] | None  # the centre of its back button, if it has one
    dismiss: tuple[float, float] | None = None  # where a touch closes the popover that is open on top, if one is
    # (1.7.8) the bar on top is in a view another process draws (_place_hosted): its button isn't touched by its frame
    hosted: bool = False


DISMISS_MARGIN = 60.0  # points a closing touch keeps from the screen's top (the status bar) and from the sheet


# Buttons that sit at a bar's left edge but do something other than go back.
NOT_BACK = {"cancel", "close", "done", "save", "edit", "delete", "clear", "discard", "menu", "sign out"}


def back_button(source: str, screen: tuple[float, float]) -> Back:
    """Where to tap to go back, from WebDriverAgent's XML. NavigationBar is a container, so it isn't in
    the element list. In the top bar, in order: a Button named `BackButton` or labelled "Back"; else the
    leftmost Button in the bar's left quarter, unless it is Cancel, Done, Menu or another button that
    does something else; else no point (a bar without a back button is usually a root screen)."""
    return _back_of(_parse(source, screen), screen)


def is_back(element: Element, back: Back | None) -> bool:
    """Is the element exactly the button `back_button` presses (a button of a real NavigationBar, in its order of
    choice: named BackButton or labelled Back, else the leftmost button of its left quarter that isn't Cancel, Done, Menu
    and the like), with no id of its own (`BackButton` is iOS's; an id the app gave it says the app means it as itself)?
    What a recording saves as `back` is this element and no other: replay then does what the tap did."""
    return (back is not None and back.point is not None and element.type == "Button" and element.role != "cell"
            and element.identifier in ("", "BackButton")
            and abs(element.center[0] - back.point[0]) < 1 and abs(element.center[1] - back.point[1]) < 1)


ON_BAR_KINDS = ("NavigationBar", "Toolbar")  # bars an app may lay its own controls on, as siblings (see _on_bar)
SCROLLING_KINDS = ("ScrollView", "Table", "CollectionView", "Cell", "WebView")


def _on_bar(node: ET.Element, bar: tuple[float, float, float, float], parents: dict[ET.Element, ET.Element]) -> bool:
    """Is this control laid on the bar rather than under it? The caller checks that the tree lists it after the bar (what
    is under a bar comes before it); here: wholly within the bar's frame, and not scrolling content (a scroll view, a
    table, a collection view, a cell or a web view, itself or an ancestor). Seen on the phone 2026-11-16: X draws its
    Back button as a sibling over its navigation bar, not inside it."""
    x, y, w, h = _rect(node)
    bx, by, bw, bh = bar
    if w <= 0 or h <= 0 or x < bx - 1 or y < by - 1 or x + w > bx + bw + 1 or y + h > by + bh + 1:
        return False
    if _kind(node) in SCROLLING_KINDS:  # (a row itself is content)
        return False
    up = parents.get(node)
    while up is not None:
        if _kind(up) in SCROLLING_KINDS:
            return False
        up = parents.get(up)
    return True


def _says_back(name: str) -> bool:
    """Does an identifier name a Back button: it ends in the word Back, or Back Button (`NavigationBackButton`,
    `nav-back-button`, `BackButton`, `Back`), never "back" inside another word (`FeedbackButton`, `backgroundView`) or
    leading other words (`Back to top`)?"""
    words = [w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name)]
    return words[-1:] == ["back"] or words[-2:] == ["back", "button"]


# (2.0.3) where a screen's own back control sits when there is no navigation bar's: wholly within this many points
# across and down from the top-left corner, upright; in landscape the status bar is gone and the left safe area (the
# camera's side, about 60 pt) comes first, so the corner is wider and shorter
OWN_BACK_UPRIGHT = (120.0, 140.0)
OWN_BACK_LANDSCAPE = (180.0, 100.0)


# (review RF M1) a label in words is a back control only when "back" is its whole meaning: these, case-folded and trimmed.
# The repo keeps no translations of the bar's back button; Arabic's two are the owner's apps'
BACK_LABELS = frozenset({"back", "go back", "back button", "navigate back", "رجوع", "عودة"})
# the generic parts at the end of an id or asset name, left out before its last part is looked at
# ("arrow" too: `go_back_arrow`, a back arrow's asset, is a back control as `backButton` is)
BACK_GENERIC = frozenset({"button", "btn", "icon", "ic", "image", "img", "view", "item", "control", "id", "arrow"})
# a part before "back" that makes it something else: "callBack", "sendBack", "playBack", "cashBack", "cameraBack"...
NOT_BEFORE_BACK = frozenset({"call", "send", "bring", "give", "pay", "cash", "get", "take", "write", "talk", "play",
                             "feed", "roll", "cut", "push", "pull", "step", "fall", "hold", "set", "look", "flash", "kick",
                             "turn", "come", "switch", "camera", "money"})


def name_parts(text: str) -> list[str]:
    """An id or asset name in its parts, lower case: split at case changes, digits, `_`, `-` and `.` (digits dropped)."""
    return [w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", text)]


def _back_meaning(text: str, label: bool) -> bool | None:
    """(review RF M1) Is "back" this id's or label's whole meaning? True: yes. False: it says "back" as part of something
    else ("Call back", `callBackButton`, `backCamera`): the element is then never a back control. None: it says
    nothing of back."""
    plain = text.strip().casefold()
    if not plain:
        return None
    if label and plain in BACK_LABELS:
        return True
    if label and (" " in plain or not plain.isascii()):  # human words: only the list above
        return False if "back" in re.findall(r"[a-z]+", plain) or any(w in plain for w in ("رجوع", "عودة")) else None
    parts = name_parts(text)
    if "back" not in parts:
        return None
    while parts and parts[-1] in BACK_GENERIC:
        parts.pop()
    return bool(parts) and parts[-1] == "back" and (len(parts) == 1 or parts[-2] not in NOT_BEFORE_BACK)


def names_back(text: str, label: bool = False) -> bool:
    """(2.0.3, review RF M1) Does an id (or, `label`, a label) say back and nothing else? A label: exactly one of
    BACK_LABELS ("Back", "Go back"); one without spaces is read as a name. An id or a name: its parts (name_parts) with
    the generic ones at the end left out (BACK_GENERIC) end in `back`, not after a part that makes it something else
    (NOT_BEFORE_BACK): `searchResultBackButton`, `icBrutalBack`, `nav_back`, `backButton` yes; `callBackButton`,
    `backCamera`, `backupButton`, `playbackButton`, `feedback`, `backgroundPicker`, "Call back", "Back up" no."""
    return _back_meaning(text, label) is True


def _means_back(e: Element) -> bool:
    """(review RF M1) Its id or its label says back and nothing else, and neither says back as part of something else."""
    said = (_back_meaning(e.identifier, False), _back_meaning(e.label, True))
    return True in said and False not in said


CHEVRONS = "<>‹›〈〉❮❯⟨⟩«»←→"
# (2.0.4 part 3, review L2) a back chevron points toward the screen's leading edge: left in a left-to-right layout (its
# back control in the top left corner), right in a right-to-left one (top right). One pointing the other way is a "next"
# or an expand control
LEADING_LEFT = "<‹❮⟨〈«←"
LEADING_RIGHT = ">›❯⟩〉»→"


def picture_back(text: str, right: bool = False) -> bool:
    """(2.0.4) Does a line of the picture's text say "back" and nothing else: a chevron or arrow alone, or one of BACK_LABELS
    ("Back", "رجوع", "عودة"), with a chevron before or after it ("< Back", "‹ Back", "رجوع >") or none? (Part 3, review
    L2) only a chevron that points toward the corner it is in: `right`, the top right corner (a right-to-left layout's)."""
    wrong = LEADING_LEFT if right else LEADING_RIGHT
    if any(c in wrong for c in text):
        return False
    bare = _norm("".join(" " if c in CHEVRONS else c for c in text))
    if not bare:
        return len(text.strip()) == 1 and text.strip() in CHEVRONS
    return bare in {_norm(label) for label in BACK_LABELS}


def chevron_only(text: str) -> bool:
    """(2.0.4 last review L1) Is a line of the picture's text one chevron or arrow and nothing else?"""
    return len(text.strip()) == 1 and text.strip() in CHEVRONS


# (2.0.4 last review L2) languages written right to left, by their primary subtag: an app started in one lays out its
# screens from the right (its back control in the top right corner, its pop edge the right one)
RTL_LANGUAGES = frozenset({"ar", "he", "iw", "fa", "ur", "ps", "yi", "dv", "ckb", "sd", "ug"})


def rtl_language(code: str | None) -> bool | None:
    """True for a language written right to left ("ar", "ar-SA", "he_IL"), False for another, None when unknown."""
    if not code or not code.strip():
        return None
    return code.strip().replace("_", "-").split("-")[0].lower() in RTL_LANGUAGES


def _back_candidates(items: list[Element], screen: tuple[float, float], rtl: bool | None) -> list[Element]:
    """The elements own_back takes from: in the top-left corner, the top-right one (`rtl`), or either (None)."""
    across, down = OWN_BACK_LANDSCAPE if screen[0] > screen[1] else OWN_BACK_UPRIGHT
    right = screen[0] - across

    def corner(e: Element) -> bool:
        on_right = e.x >= right and e.x + e.width <= screen[0] + 1
        on_left = e.x >= -1 and e.x + e.width <= across
        return on_right if rtl else on_left if rtl is False else on_left or on_right
    return [e for e in items
            if (e.role == "button" or "tap" in e.actions) and e.enabled and not e.in_alert and not e.placed
            and e.width > 0 and e.height > 0 and e.y >= -1 and corner(e)
            and e.y + e.height <= down and not e.covered_by
            and _means_back(e)]


def back_side(items: list[Element], screen: tuple[float, float]) -> bool | None:
    """(2.0.4 part 3, review H2) The layout's leading edge as the screen's back controls show it: True (right to left) when
    every element own_back would take lies in the top-right corner, False when all lie in the top left, None when there is
    none or both corners have one. Never from the language of the screen's words: an English app with Arabic content
    keeps its back control on the left."""
    found = _back_candidates(items, screen, None)
    sides = {e.center[0] > screen[0] / 2 for e in found}
    return next(iter(sides)) if len(sides) == 1 else None


def own_back(items: list[Element], screen: tuple[float, float], rtl: bool | None = None) -> Element | None:
    """(2.0.3) The screen's own back control, for a screen with no navigation bar's back button (a shopping app's search
    results: `button "icBrutalBack" id=searchResultBackButton @16,59 40x40`, phone 2026-11-26): the one element that
    takes a tap (a button, or anything with the tap action), enabled, not in an alert nor in a view another process draws,
    whose frame lies wholly in the top-left corner (OWN_BACK_UPRIGHT, OWN_BACK_LANDSCAPE), nothing drawn over it, and whose
    id or label says back and nothing else (_means_back, review RF M1). One thing listed twice (one_thing) counts once.
    None when none or several qualify: nothing is guessed. (2.0.4) `rtl`: in a right-to-left layout the corner is the top
    right one. (Part 3, review H2) None: either corner, and the one control found in both says which layout it is (never
    the language of the screen's words: an English app with Arabic content lost its top-left back button)."""
    found = _back_candidates(items, screen, rtl)
    return found[0] if len(found) == 1 else one_thing(found)


# (2.2.0) how an agent asks to touch the system layer itself, said at the end of every refusal a layer makes (kept here,
# where the MCP server can leave it out of 1.8.5's answers: their listing has no `system`, round 2 L2)
SYSTEM_ASK = ("To touch the system layer itself (close a timer's pill, stop an alarm), tap its point with system: true: "
              "a person must allow it.")


# (2.2.0) A sheet's close control, what `back` takes when the screen has no back button (a shopping app's product page
# shown as a sheet, a round X at its top left, phone 2026-12-03). (Round 2, M2) an allow-list: a label that is exactly one
# of CLOSE_LABELS (case-folded and trimmed: Close, Dismiss, an X glyph, "Close" in a few languages), or an id whose whole
# last word is close or dismiss, or that ends in closeButton / dismissButton (`closeButton`, `ic_close`, `sheet_close`,
# `modalDismiss`, `btnDismiss`), never an id with a word of CLOSE_NOT anywhere (`bannerClose`, `chip-close`,
# `filterChipClose`, `tab_close`, `deleteX`). "Done" only as a known sheet's own top bar's control (sheet_close)
CLOSE_LABELS = frozenset(w.casefold() for w in (
    "close", "dismiss", "x", "×", "✕", "✖", "⨯", "إغلاق", "اغلاق", "schließen", "fermer", "cerrar", "chiudi", "fechar",
    "sluiten", "stäng", "lukk", "luk", "sulje", "zamknij", "kapat", "закрыть", "閉じる", "关闭", "關閉", "닫기", "סגור"))
CLOSE_WORDS = frozenset({"close", "dismiss"})
# a word anywhere in an id that makes its close something else's: a banner's, a promo's, a chip's or a filter's, a
# tab's, a player's, or a control that deletes, removes or clears
CLOSE_NOT = frozenset({"banner", "promo", "ad", "ads", "toast", "tooltip", "tip", "snackbar", "notification", "cookie",
                       "coupon", "offer", "chip", "tag", "filter", "search", "tab", "trash", "delete", "remove", "clear",
                       "video", "player", "account", "window", "door", "trade", "deal", "position", "store", "shop",
                       "auto"})
CLOSE_ROLES_NOT = frozenset({"tab", "cell", "link"})  # a tab bar's item, a row or a link is never a close control
CLOSE_GLYPHS = frozenset({"x", "×", "✕", "✖", "╳", "⨯"})  # a close control's glyph as the picture's text reads it
CLOSE_MAX = (120.0, 80.0)  # points across and down a close control fits in (a round X is about 30 to 44 pt)
CLOSE_GLYPH_MAX = 48.0  # points: a picture's X glyph larger than this is a letter or a logo, not a close control
SHEET_TOP_BAR = 64.0  # points below a sheet's top edge that are its top bar (where its Done sits)
INPUT_SLACK = 8.0  # points around a text field within which a control on its row is the field's (a search's clear X)


def _close_id(text: str) -> bool:
    """(2.2.0 round 2, M2) Does an id say close and nothing else: its whole last word close or dismiss, or its last two
    close button / dismiss button, and no word of CLOSE_NOT in it?"""
    parts = name_parts(text)
    if not parts or any(p in CLOSE_NOT for p in parts):
        return False
    return parts[-1] in CLOSE_WORDS or (len(parts) >= 2 and parts[-1] == "button" and parts[-2] in CLOSE_WORDS)


def means_close(e: Element) -> bool:
    """(2.2.0) Its label is exactly a close word (CLOSE_LABELS) or its id says close (_close_id), its id names nothing
    else (CLOSE_NOT), and neither says back."""
    if any(p in CLOSE_NOT for p in name_parts(e.identifier)):
        return False
    return (_close_id(e.identifier) or e.label.strip().casefold() in CLOSE_LABELS) and not _means_back(e)


def _field_part(e: Element, items: list[Element]) -> bool:
    """(2.2.0) Is the control a text field's own (a search field's clear button): inside a field's frame, or on its row
    within INPUT_SLACK of its ends?"""
    cx, cy = e.center
    for f in items:
        if f is e or f.role != "input" or f.width <= 0 or f.height <= 0:
            continue
        same_row = abs(f.center[1] - cy) <= max(f.height, e.height) / 2
        if same_row and e.x <= f.x + f.width + INPUT_SLACK and e.x + e.width >= f.x - INPUT_SLACK:
            return True
    return False


def _corner_size(screen: tuple[float, float]) -> tuple[float, float]:
    return OWN_BACK_LANDSCAPE if screen[0] > screen[1] else OWN_BACK_UPRIGHT


def _corner_of(rect: tuple[float, float, float, float], box: tuple[float, float, float, float],
               screen: tuple[float, float], right: bool = True) -> bool:
    """(2.2.0) Does the rect lie wholly in a top corner of the box (a sheet's frame, or the screen): within the corner's
    OWN_BACK size across and down from the box's top-left (or, `right`, top-right) corner?"""
    across, down = _corner_size(screen)
    x, y, w, h = rect
    bx, by, bw, _ = box
    if not (y >= by - 1 and y + h <= by + down):
        return False
    return (x >= bx - 1 and x + w <= bx + across) or (right and x >= bx + bw - across and x + w <= bx + bw + 1)


def _takes_close(e: Element) -> bool:
    """A control a close control can be: takes a tap, enabled, no tab, row or link, not in an alert nor in a view another
    process draws, nothing drawn over it, no bigger than CLOSE_MAX."""
    return ((e.role == "button" or "tap" in e.actions) and e.role not in CLOSE_ROLES_NOT and e.enabled
            and not e.in_alert and not e.placed and 0 < e.width <= CLOSE_MAX[0] and 0 < e.height <= CLOSE_MAX[1]
            and not e.covered_by)


def sheet_close(items: list[Element], screen: tuple[float, float],
                sheet: tuple[float, float, float, float] | None = None) -> Element | None:
    """(2.2.0) The one close control of the sheet in front, for `back` when the screen has no back button: an element
    that takes a tap (_takes_close) whose label or id says close (means_close), never a text field's own control (a
    search field's clear X). One thing listed twice (one_thing) counts once; None when none or several qualify: nothing
    is guessed. (Round 2, M3) With a sheet known (`sheet`, its frame), only the sheet's own top corners count (never the
    screen behind it), and a "Done" in its own top bar (SHEET_TOP_BAR below its top edge, anywhere across). (Round 2, M2)
    With none known (an ordinary screen), only the screen's top-left corner counts, and only when the control is the
    one control there: another control whose centre lies in that corner (a menu, a filter chip, a title button) means the
    X is the header's own, and `back` swipes as before 2.2.0."""
    def done_on_sheet(e: Element) -> bool:
        if sheet is None or e.label.strip().casefold() != "done":
            return False
        x, y, w, _ = sheet
        return y - 1 <= e.y and e.y + e.height <= y + SHEET_TOP_BAR and x - 1 <= e.x and e.x + e.width <= x + w + 1
    if sheet is not None:
        found = [e for e in items if _takes_close(e) and not _field_part(e, items)
                 and ((means_close(e) and _corner_of(e.rect, sheet, screen)) or done_on_sheet(e))]
        return found[0] if len(found) == 1 else one_thing(found)
    whole = (0.0, 0.0, screen[0], screen[1])
    found = [e for e in items if _takes_close(e) and not _field_part(e, items) and means_close(e)
             and _corner_of(e.rect, whole, screen, right=False)]
    one = found[0] if len(found) == 1 else one_thing(found)
    if one is None:
        return None
    across, down = _corner_size(screen)
    # (PR #36, CodeRabbit) a switch or a slider there is a control too: their actions are toggle and adjust, not tap
    others = [e for e in items
              if e is not one and (e.role in ("button", "input", "switch", "slider") or "tap" in e.actions
                                   or "toggle" in e.actions) and e.enabled
              and not e.in_alert and e.width > 0 and e.height > 0 and not _same_place(e, one)
              and 0 <= e.center[0] <= across and 0 <= e.center[1] <= down]
    return None if others else one


def typed_field(items: list[Element], sheet: tuple[float, float, float, float] | None = None) -> Element | None:
    """(2.2.0 round 2, L5) A text field (in the sheet's frame, when one is known) that holds typed text (a value that
    isn't its placeholder) or the keyboard's focus: closing the sheet by its X may throw that draft away."""
    for e in items:
        if e.role != "input" or e.in_alert or e.width <= 0 or e.height <= 0:
            continue
        if sheet is not None and not _holds(sheet, e.center):
            continue
        if e.focused or (e.value.strip() and not e.shows_placeholder):
            return e
    return None


def picture_close(text: str) -> bool:
    """(2.2.0) Is a line of the picture's text a close control's glyph alone ("X", "×", "✕")?"""
    return text.strip().casefold() in CLOSE_GLYPHS


GRABBER_LABELS = frozenset({"sheet grabber", "grabber"})
GRABBER_MAX = (80.0, 30.0)


def sheet_grabber(items: list[Element]) -> Element | None:
    """(2.2.0) iOS's sheet grabber (the short bar at a sheet's top a person pulls down): by its label ("Sheet Grabber") or
    an id with the part `grabber`, small, not in an alert nor another process's view. The one found, else None."""
    found = [e for e in items
             if (e.label.strip().casefold() in GRABBER_LABELS or "grabber" in name_parts(e.identifier))
             and not e.in_alert and not e.placed and 0 < e.width <= GRABBER_MAX[0] and 0 < e.height <= GRABBER_MAX[1]]
    return found[0] if len(found) == 1 else one_thing(found)


def _is_back(node: ET.Element) -> bool:
    """A Back control by its own id or label (_says_back): the only control a bar's cover is lifted from (_on_bar). The
    tree's order can't tell a control laid on a bar from content under it (both come after the bar in real trees), so
    the exception stays this narrow (Opus review of 1.7.6)."""
    return _kind(node) == "Button" and (_says_back(_text(node.get("name"))) or _text(node.get("label")).lower() == "back")


def _back_of(root: ET.Element, screen: tuple[float, float],
             parents: "dict[ET.Element, ET.Element] | None" = None) -> Back:
    def on_screen(rect: tuple[float, float, float, float]) -> bool:
        x, y, w, h = rect
        return w > 0 and h > 0 and 0 <= x + w / 2 < screen[0] and 0 <= y + h / 2 < screen[1]

    if (dismiss := _dismiss_point(root, screen)) is not None:
        return Back(False, None, dismiss)  # what is open on top closes first; the bar behind it can't be reached
    bars = [n for n in root.iter() if _kind(n) == "NavigationBar" and on_screen(_rect(n))]
    if not bars:
        return Back(False, None)
    if any(n.get(PLACED_ATTR) == "unknown" for n in bars):
        return Back(True, None, hosted=True)  # its frame isn't the screen's: which bar is on top can't be told
    bar = min(bars, key=lambda n: _rect(n)[1])
    if bar.get(PLACED_ATTR):
        return Back(True, None, hosted=True)  # (Opus review 5: never pressed without the phone's hit test)
    bar_x, _, bar_w, _ = _rect(bar)
    buttons = [n for n in bar.iter() if _kind(n) == "Button" and on_screen(_rect(n))]

    def centre(n: ET.Element) -> tuple[float, float]:
        x, y, w, h = _rect(n)
        return x + w / 2, y + h / 2

    def chosen(n: ET.Element) -> Back:
        # a button of a hosted view inside an ordinary bar: its frame isn't the screen's, never pressed by it
        # (CodeRabbit, PR #18)
        return Back(True, None, hosted=True) if n.get(PLACED_ATTR) else Back(True, centre(n))

    for n in buttons:
        if _text(n.get("name")) == "BackButton" or _text(n.get("label")).lower() == "back":
            return chosen(n)
    # A Back button the app lays on the bar as a sibling (X's profile page): listed after the bar, wholly on it, not
    # scrolling content (_on_bar), and told by its own name or label only: never a left-most guess (an avatar)
    order = {n: i for i, n in enumerate(root.iter())}
    after = max(order[n] for n in bar.iter())
    parents = parents if parents is not None else {child: up for up in root.iter() for child in up}
    for n in root.iter():
        if (_kind(n) == "Button" and order[n] > after and not n.get(PLACED_ATTR) and on_screen(_rect(n))
                and _on_bar(n, _rect(bar), parents) and _is_back(n)):
            return Back(True, centre(n))
    left = [n for n in buttons if centre(n)[0] < bar_x + bar_w / 4]
    left.sort(key=lambda n: centre(n)[0])
    for n in left[:1]:
        if (_text(n.get("label")) or _text(n.get("name"))).lower() not in NOT_BACK:
            return chosen(n)
    return Back(True, None)


def _dismiss_point(root: ET.Element, screen: tuple[float, float]) -> tuple[float, float] | None:
    """Where a person taps to close an open popover (iOS 26's share sheet): on its "dismiss popup" region, in the
    middle of the part above the sheet, or below it when there is no room above. None when no popover is open."""
    region = next((n for n in root.iter() if _text(n.get("name")) == "PopoverDismissRegion"), None)
    sheets = [n for n in root.iter() if _kind(n) == "Popover" and _rect(n)[2] > 0 and _rect(n)[3] > 0]
    if region is None or not sheets:
        return None
    rx, ry, rw, rh = _overlap(_rect(region), (0.0, 0.0, *screen))
    _, sy, _, sh = _rect(sheets[-1])
    above, below = sy - ry, (ry + rh) - (sy + sh)
    if above >= 2 * DISMISS_MARGIN:
        return rx + rw / 2, ry + max(above / 2, DISMISS_MARGIN)
    if below >= 2 * DISMISS_MARGIN:
        return rx + rw / 2, sy + sh + below / 2
    return None


def at_point(items: list[Element], point: tuple[float, float], role: str) -> Element | None:
    """The front-most listed element of `role` whose rect contains the point (a later element in
    reading order is drawn over an earlier one), or None. The far edge is outside, so two fields that
    share an edge don't both claim it. For tools that act on an element, not a touch."""
    x, y = point
    for e in reversed(items):
        if e.role == role and e.x <= x < e.x + e.width and e.y <= y < e.y + e.height:
            return e
    return None


BLANK_GRID = 40.0  # points between the points blank_point tries when no label offers one
# how far a text's centre must be from any image for blank_point to rest a finger there: a
# floating button takes touches well outside its icon (Expo's dev tools gear, a 26 pt image, took them 20-30 pt
# around it on the phone 2026-11-11, and opened the developer menu)
BLANK_CLEAR = 44.0


# iOS's own views that carry an identifier but nothing to read or act on: listing them is noise (a first-time agent
# asked what `image id=AdditionalDimmingOverlay` was, 2026-11-11; it is the dimming under the navigation bar)
IOS_NOISE = frozenset({"AdditionalDimmingOverlay"})
# (1.9.0, the phone check) what the keyboard and the text selection put in the tree while a field is being edited: never
# part of a place's key, so a form with the keyboard up is the same place as without it
KEYBOARD_IDS = frozenset({"dictation", "inputView", "_UITextSelectionRangeAdjustmentContainerView",
                          "com.apple.text.grabber.leading", "com.apple.text.grabber.trailing"})
SPRINGBOARD_ROOT = 'bundleId="com.apple.springboard"'  # in the tree's first element when SpringBoard is in front
SHEET_BESIDE = 60.0  # points of screen a sheet must leave free on a side for a touch beside it
SHEET_GRIP = 14.0  # how far below a sheet's top edge a finger takes hold to pull it down
SHEET_PULL = 0.7  # the pull, in sheet heights (at least SHEET_PULL_MIN points, and not past the screen)
SHEET_PULL_MIN = 250.0
SHEET_MIN_TOP = 20.0  # a sheet's top edge is below the status bar; what starts higher fills the screen


def sheet_box(front: Element | None, items: list[Element],
              screen: tuple[float, float] | None = None) -> tuple[float, float, float, float] | None:
    """The frame of the sheet that is open in front: the largest listed element that holds another listed
    element and doesn't fill the screen. What is first in front is often the sheet's backdrop, which does fill
    it (seen on the phone 2026-11-10: `lab-sheet2-backdrop @0,0 430x932`, then `lab-sheet2 @0,690 430x242`); the
    sheet is then the panel inside. With no such element, the front element's own frame, else the frame around
    everything listed. None with nothing to go by."""
    def fills(e: Element) -> bool:
        return screen is not None and e.width * e.height >= LAYER_COVER * screen[0] * screen[1]

    def holds_another(e: Element) -> bool:
        return any(o is not e and o.rect != e.rect and _holds(e.rect, o.center) for o in items)
    panels = [e for e in items if e.width > 0 and e.height > 0 and not fills(e) and holds_another(e)]
    if front is not None and not fills(front) and holds_another(front):
        return front.rect
    if panels:
        return max(panels, key=lambda e: e.width * e.height).rect
    if front is not None:
        return front.rect
    rects = [e.rect for e in items if e.width > 0 and e.height > 0]
    if not rects:
        return None
    x0, y0 = min(r[0] for r in rects), min(r[1] for r in rects)
    return x0, y0, max(r[0] + r[2] for r in rects) - x0, max(r[1] + r[3] for r in rects) - y0


SHEET_TALL = 0.3  # (review RF M3) of the screen's height: a box this tall, or one that reaches the bottom, is a sheet
SHEET_BOTTOM = 2.0  # points from the screen's bottom edge within which a box "reaches" it
BESIDE_CLEAR = 8.0  # points the tap beside a sheet keeps from anything that takes a touch


def sheet_like(box: tuple[float, float, float, float], screen: tuple[float, float]) -> bool:
    """(review RF M3) Does the box look like a sheet: it reaches the screen's bottom edge, or covers at least SHEET_TALL
    of its height? A strip along the top (a shopping app's 54 pt header, read as a layer, phone 2026-11-26) isn't one."""
    _, y, _, h = box
    return y + h >= screen[1] - SHEET_BOTTOM or h >= SHEET_TALL * screen[1]


def clear_of_touches(point: tuple[float, float], box: tuple[float, float, float, float], items: list[Element]) -> bool:
    """(review RF M3) Is the point inside no element of the read that takes a touch, and BESIDE_CLEAR from each? What
    holds the whole sheet (its backdrop, a container) is left out: a touch on it beside the sheet is what closes it."""
    def holds_box(e: Element) -> bool:
        return (e.x <= box[0] + 1 and e.y <= box[1] + 1 and e.x + e.width >= box[0] + box[2] - 1
                and e.y + e.height >= box[1] + box[3] - 1)
    blocks = [e.rect for e in items if e.actions and e.role != "scroll" and not e.in_alert and not holds_box(e)]
    return _clearance(point[0], point[1], blocks) >= BESIDE_CLEAR


def beside_sheet(box: tuple[float, float, float, float], screen: tuple[float, float], top: float,
                 bottom: float) -> tuple[float, float] | None:
    """Where a person taps to close a sheet from outside it: the middle of the screen it leaves free above it,
    else below it (between `top` and `bottom`, the bars' edges). None when it leaves less than SHEET_BESIDE
    points either way: a full-screen one has no outside."""
    x, y, w, h = box
    across = min(max(x + w / 2, 0.0), screen[0] - 1)
    if y - top >= SHEET_BESIDE:
        return across, (top + y) / 2
    if bottom - (y + h) >= SHEET_BESIDE:
        return across, (y + h + bottom) / 2
    return None


def sheet_pull(box: tuple[float, float, float, float],
               screen: tuple[float, float]) -> tuple[float, float, float, float] | None:
    """The drag that pulls a sheet down to close it, as x0, y0, x1, y1: from just inside its top edge, straight
    down. None for something that starts at the top of the screen: that is no sheet to pull, and a drag from
    the screen's top edge opens Notification Center, which is the owner's."""
    x, y, w, h = box
    if y < SHEET_MIN_TOP:
        return None
    across = min(max(x + w / 2, 0.0), screen[0] - 1)
    start = min(y + SHEET_GRIP, screen[1] - 2)
    return across, start, across, min(start + max(SHEET_PULL * h, SHEET_PULL_MIN), screen[1] - 2)


DRAG_CLEAR = 12.0  # how far the keyboard reflex's drag keeps from anything that takes a touch (1.7.8, X item 1)
DRAG_LENGTH = 40.0  # the keyboard reflex's pull down, in points
DRAG_MIN = 20.0  # a shorter pull than this isn't tried


def _touch_blocks(items: list[Element]) -> list[tuple[float, float, float, float]]:
    """The frames a touch meant to do nothing must keep out of: what takes an action (a scroll view's empty area
    does nothing), the text edit menu's items, and the bars that cover content."""
    blocks = [e.rect for e in items if e.actions and e.role != "scroll" and not e.in_alert]
    # the text edit menu over a field (Select, Paste) lists its items as `menuitem`, with no action: a touch on one
    # selects or pastes (blank_point picked "Select" on the phone 2026-11-11, both orientations)
    blocks += [e.rect for e in items if e.role == "menuitem" and not e.in_alert]
    blocks += [e.rect for e in items if e.type in COVERING_BARS]
    blocks += [bar.rect for e in items for bar in e.covered_by if bar.kind in COVERING_BARS]
    return blocks


def _clearance(x: float, y: float, rects: list[tuple[float, float, float, float]]) -> float:
    """How far the point is from the nearest of `rects` (0 inside one)."""
    return min((math.hypot(max(r[0] - x, 0.0, x - r[0] - r[2]), max(r[1] - y, 0.0, y - r[1] - r[3]))
                for r in rects), default=math.inf)


def dismiss_drag(items: list[Element], screen: tuple[float, float], top: float,
                 bottom: float) -> tuple[float, float, float, float] | None:
    """The keyboard reflex's short pull down in a scroll view above the keyboard (x0, y0, x1, y1), on passive content
    only: every point of it at least DRAG_CLEAR from what takes a touch and BLANK_CLEAR from any image (a floating
    button can show as only its icon). A short drag can land as a tap, so it must never start or end on a control:
    in X's reply composer one opened the photo picker (2026-11-17). Near the top of the biggest such view first, then
    across it and lower down; None when no such line fits, and the reflex doesn't drag."""
    blocks, icons = _touch_blocks(items), [e.rect for e in items if e.role == "image" and not e.in_alert]
    # (a view another process draws is left out: the drag has no hit test, and an unknown one's frame isn't the
    # screen's: CodeRabbit, PR #18)
    views = sorted((e for e in items if e.role == "scroll" and not e.in_alert and not e.placed and e.y + 60 < bottom
                    and e.y + e.height > top), key=lambda e: e.width * e.height, reverse=True)

    def passive(x: float, y: float, view: Element) -> bool:
        return (view.x <= x < view.x + view.width and view.y <= y < view.y + view.height
                and 0 <= x < screen[0] and top <= y < bottom
                and _clearance(x, y, blocks) >= DRAG_CLEAR and _clearance(x, y, icons) >= BLANK_CLEAR)
    for v in views:
        middle = v.x + v.width / 2
        xs = sorted({min(max(v.x + DRAG_CLEAR + i * BLANK_GRID / 2, v.x), v.x + v.width - 1)
                     for i in range(int(v.width // (BLANK_GRID / 2)) + 1)} | {middle}, key=lambda x: abs(x - middle))
        y0 = max(v.y, top) + 20
        while y0 + DRAG_MIN <= min(v.y + v.height, bottom - 10):
            y1 = min(y0 + DRAG_LENGTH, bottom - 10, v.y + v.height - 1)
            for x in xs:
                if y1 - y0 >= DRAG_MIN and all(passive(x, y0 + (y1 - y0) * k / 8, v) for k in range(9)):
                    return x, y0, x, y1
            y0 += BLANK_GRID / 2
    return None


def blank_point(items: list[Element], screen: tuple[float, float], top: float,
                bottom: float) -> tuple[float, float] | None:
    """A point to touch that does nothing but take focus away from a text field: between `top` and `bottom` (the
    bars' edges, y), inside no element that takes an action and no bar that covers content. The centre of the
    first passive label or header there that is free and BLANK_CLEAR from every image (a finger rests on text
    without pressing anything; a floating button can show as only its icon, and takes touches around it), else
    the free point of a coarse grid farthest from what takes a touch, images and the band's edges (floating
    buttons sit near edges and corners), else None. A scroll view doesn't count as one that takes a touch: its
    empty area does nothing, and one often fills the whole screen."""
    blocks = _touch_blocks(items)
    icons = [e.rect for e in items if e.role == "image" and not e.in_alert]

    def free(x: float, y: float) -> bool:
        return (0 <= x < screen[0] and top <= y < bottom and not any(_holds(r, (x, y)) for r in blocks))
    clearance = _clearance
    # a touch inside a scroll view closes the keyboard in React Native (keyboardShouldPersistTaps defaults to
    # "never"); one on a header outside it often does nothing (seen on the phone 2026-11-12: 4 s lost each time)
    scrolls = [e.rect for e in items if e.role == "scroll" and not e.in_alert]

    def in_scroll(point: tuple[float, float]) -> bool:
        return any(_holds(r, point) for r in scrolls)
    passive = [e.center for e in items if e.role in ("text", "header") and not e.in_alert and free(*e.center)
               and clearance(*e.center, icons) >= BLANK_CLEAR]
    for point in [*(c for c in passive if in_scroll(c)), *passive]:
        return point
    best, room = None, (False, -1.0)
    y = top + BLANK_GRID / 2
    while y < bottom:
        x = BLANK_GRID / 2
        while x < screen[0]:
            if free(x, y):
                r = (in_scroll((x, y)), min(clearance(x, y, blocks + icons), x, screen[0] - x, y - top, bottom - y))
                if r > room:
                    best, room = (x, y), r
            x += BLANK_GRID
        y += BLANK_GRID
    return best


def _pointer(steps: list[dict]) -> dict:
    return {"actions": [{"type": "pointer", "id": "finger", "parameters": {"pointerType": "touch"}, "actions": steps}]}


def tap(x: float, y: float, hold_ms: int = TAP_MS) -> dict:
    """W3C actions for a tap (or a long press with a longer hold)."""
    return _pointer([{"type": "pointerMove", "duration": 0, "x": round(x), "y": round(y)},
                     {"type": "pointerDown", "button": 0},
                     {"type": "pause", "duration": hold_ms},
                     {"type": "pointerUp", "button": 0}])


def swipe(x0: float, y0: float, x1: float, y1: float, duration_ms: int = 350, hold_ms: int = 0) -> dict:
    """W3C actions for a drag from one point to another. With `hold_ms` the finger rests at the end before it
    lifts, so a scroll stops where the finger does instead of flinging."""
    return _pointer([{"type": "pointerMove", "duration": 0, "x": round(x0), "y": round(y0)},
                     {"type": "pointerDown", "button": 0},
                     {"type": "pause", "duration": SWIPE_PRESS_MS},
                     {"type": "pointerMove", "duration": duration_ms, "x": round(x1), "y": round(y1)},
                     *([{"type": "pause", "duration": hold_ms}] if hold_ms else []),
                     {"type": "pointerUp", "button": 0}])


def _ease_start(x0: float, y0: float, x1: float, y1: float) -> tuple[float, float]:
    """Where a scroll drag's slow last stretch begins (SCROLL_EASE_PT, SCROLL_EASE_SHARE)."""
    length = math.hypot(x1 - x0, y1 - y0)
    share = min(SCROLL_EASE_PT, SCROLL_EASE_SHARE * length) / length if length else 0.0
    return x1 - (x1 - x0) * share, y1 - (y1 - y0) * share


def scroll_drag(x0: float, y0: float, x1: float, y1: float) -> dict:
    """W3C actions for a scroll that stops where the finger does: a fast drag to the last stretch, that stretch
    slowly, then a rest (see SCROLL_EASE_MS)."""
    mx, my = _ease_start(x0, y0, x1, y1)
    return _pointer([{"type": "pointerMove", "duration": 0, "x": round(x0), "y": round(y0)},
                     {"type": "pointerDown", "button": 0},
                     {"type": "pause", "duration": SWIPE_PRESS_MS},
                     {"type": "pointerMove", "duration": SCROLL_FAST_MS, "x": round(mx), "y": round(my)},
                     {"type": "pointerMove", "duration": SCROLL_EASE_MS, "x": round(x1), "y": round(y1)},
                     {"type": "pause", "duration": SCROLL_HOLD_MS},
                     {"type": "pointerUp", "button": 0}])


def swipe_points(x0: float, y0: float, x1: float, y1: float, duration_ms: int = 350,
                 hold_ms: int = 0) -> list[tuple[float, float, float]]:
    """The finger path [(t_ms, x, y), ...] that swipe()'s W3C actions describe (for the fork's fast drag route)."""
    end = SWIPE_PRESS_MS + duration_ms
    return [(0, x0, y0), (end, x1, y1), *([(end + hold_ms, x1, y1)] if hold_ms else [])]


def scroll_drag_points(x0: float, y0: float, x1: float, y1: float) -> list[tuple[float, float, float]]:
    """The finger path [(t_ms, x, y), ...] that scroll_drag()'s W3C actions describe: the same eased end and rest."""
    mx, my = _ease_start(x0, y0, x1, y1)
    fast = SWIPE_PRESS_MS + SCROLL_FAST_MS
    return [(0, x0, y0), (fast, mx, my), (fast + SCROLL_EASE_MS, x1, y1),
            (fast + SCROLL_EASE_MS + SCROLL_HOLD_MS, x1, y1)]


def path_points(points: list) -> list[tuple[float, float, float]]:
    """The finger path that path()'s W3C actions describe: each step at least 10 ms after the one before."""
    t0, x0, y0 = points[0]
    out, now, prev = [(0, x0, y0)], 0, t0
    for t, x, y in points[1:]:
        now += max(int(t - prev), 10)
        prev = t
        out.append((now, x, y))
    return out


def path(points: list) -> dict:
    """W3C actions replaying a finger path: [(t_ms from 0, x, y), ...] in points, at its own pace."""
    _, x0, y0 = points[0]
    steps = [{"type": "pointerMove", "duration": 0, "x": round(x0), "y": round(y0)},
             {"type": "pointerDown", "button": 0}]
    prev = points[0][0]
    for t, x, y in points[1:]:
        steps.append({"type": "pointerMove", "duration": max(int(t - prev), 10), "x": round(x), "y": round(y)})
        prev = t
    steps.append({"type": "pointerUp", "button": 0})
    return _pointer(steps)


def scroll_points(direction: str, screen: tuple[float, float], amount: float = 0.5) -> tuple[float, ...]:
    """Swipe endpoints that scroll the content `direction` by `amount` of the screen.
    "down" shows what is below (the finger moves up)."""
    w, h = screen
    d = max(0.1, min(amount, 0.8))
    cx, cy = w / 2, h / 2
    if direction == "down":
        return cx, cy + h * d / 2, cx, cy - h * d / 2
    if direction == "up":
        return cx, cy - h * d / 2, cx, cy + h * d / 2
    if direction == "right":
        return cx + w * d / 2, cy, cx - w * d / 2, cy
    if direction == "left":
        return cx - w * d / 2, cy, cx + w * d / 2, cy
    raise Refused("bad_params", f"direction must be up, down, left or right, not {direction!r}")


SCROLL_USABLE = 0.84  # a scroll never spans more than this share of its area: the finger stays off the edges


def scroll_area_points(direction: str, rect: tuple[float, float, float, float], amount: float = 0.8,
                       band: tuple[float, float] | None = None) -> tuple[float, ...]:
    """Swipe endpoints that scroll the content of `rect` (x, y, w, h in points) by `amount` of it,
    centred in it and at most SCROLL_USABLE of it. "down" shows what is below (the finger moves up).
    `band` is the (top, bottom) y between the bars: `rect` is cut to it first, so a swipe never starts
    or ends on a navigation, tab or tool bar."""
    x, y, w, h = rect
    if band is not None:
        top, bottom = max(y, band[0]), min(y + h, band[1])
        if bottom > top:
            y, h = top, bottom - top
    cx, cy = x + w / 2, y + h / 2
    length = w if direction in ("left", "right") else h
    half = min(max(amount, 0.1) * length, length * SCROLL_USABLE) / 2
    if direction == "down":
        return cx, cy + half, cx, cy - half
    if direction == "up":
        return cx, cy - half, cx, cy + half
    if direction == "right":
        return cx + half, cy, cx - half, cy
    if direction == "left":
        return cx - half, cy, cx + half, cy
    raise ValueError(f"direction must be up, down, left or right, not {direction!r}")


SCROLL_MARGIN = 8.0  # points an element is brought past the edge it came in over, so it isn't flush with a bar
SCROLL_MIN_DRAG = 20.0  # a shorter drag may land as a tap


def scroll_move(element: tuple[float, float, float, float], view: tuple[float, float, float, float],
                margin: float = SCROLL_MARGIN) -> tuple[float, float]:
    """How far the content must move (dx, dy; down and right are positive) for the element's rect to lie inside
    the view's: (0, 0) when it already does. An element larger than the view is brought to the view's start."""
    def along(lo: float, size: float, start: float, room: float) -> float:
        if size > room:
            return 0.0 if abs(lo - start) <= 1.0 else start - lo
        gap = min(margin, (room - size) / 2)
        if lo < start:
            return start - lo + gap
        if lo + size > start + room:
            return start + room - (lo + size) - gap
        return 0.0
    ex, ey, ew, eh = element
    vx, vy, vw, vh = view
    return along(ex, ew, vx, vw), along(ey, eh, vy, vh)


def scroll_step(move: tuple[float, float], view: tuple[float, float, float, float]) -> tuple[float, ...]:
    """The drag (x0, y0, x1, y1) that moves the content toward `move`, along the axis that needs more: the finger
    goes the way the content must, centred in the view, at most SCROLL_USABLE of it and at least SCROLL_MIN_DRAG."""
    vx, vy, vw, vh = view
    cx, cy = vx + vw / 2, vy + vh / 2
    dx, dy = move
    vertical = abs(dy) >= abs(dx)
    want, room = (dy, vh) if vertical else (dx, vw)
    length = min(max(abs(want), SCROLL_MIN_DRAG), room * SCROLL_USABLE)
    half = math.copysign(length, want) / 2
    return (cx, cy - half, cx, cy + half) if vertical else (cx - half, cy, cx + half, cy)


def scroll_holding(items: list[Element], element: Element, screen: tuple[float, float]) -> Element | None:
    """The scroll view that brings an element into view: the one around it; else, for an element above or below
    the screen, the largest scroll view in its column (the page; a carousel in that column isn't its parent);
    else, for one to the left or right, the smallest in its row. None when there is none."""
    cx, cy = element.center
    scrolls = [e for e in items if e.role == "scroll"]
    if not element.ref and 0 <= cx < screen[0] and 0 <= cy < screen[1]:
        # Not listed, though its centre is on the screen: a scroll view inside the screen cuts it off (a card
        # peeking in at a carousel's edge). That one holds it: the smallest whose row or column it lies in while
        # its centre is outside.
        def cuts(e: Element) -> bool:
            in_x, in_y = e.x <= cx <= e.x + e.width, e.y <= cy <= e.y + e.height
            return in_x != in_y
        cutting = [e for e in scrolls if cuts(e)]
        if cutting:
            return min(cutting, key=lambda e: e.width * e.height)
    inside = scroll_of(items, element)
    if inside is not None:
        return inside
    if 0 <= cx < screen[0]:
        column = [e for e in scrolls if e.x <= cx <= e.x + e.width]
        return max(column, key=lambda e: e.width * e.height, default=None)
    row = [e for e in scrolls if e.y <= cy <= e.y + e.height]
    return min(row, key=lambda e: e.width * e.height, default=None)


def scroll_container(items: list[Element], screen: tuple[float, float]) -> Element | None:
    """The innermost (smallest) `scroll` element whose rect holds the centre of the screen, else None."""
    return scroll_at(items, (screen[0] / 2, screen[1] / 2))


def scroll_at(items: list[Element], point: tuple[float, float]) -> Element | None:
    """The innermost (smallest) `scroll` element whose rect holds the point, else None."""
    x, y = point
    around = [e for e in items if e.role == "scroll" and e.x <= x <= e.x + e.width and e.y <= y <= e.y + e.height]
    return min(around, key=lambda e: e.width * e.height, default=None)


def scroll_of(items: list[Element], element: Element) -> Element | None:
    """The scroll view an element is, or else the smallest one around it; None when it isn't in any."""
    if element.role == "scroll":
        return element
    around = [e for e in items if e.role == "scroll" and _inside(element, e)]
    return min(around, key=lambda e: e.width * e.height, default=None)


def scroll_swipe(x: float, y: float, dx: float, dy: float, screen: tuple[float, float],
                 minimum: float = 20.0) -> tuple[float, ...]:
    """Swipe endpoints, in points, for a wheel scroll at x, y (0..1) by dx, dy (fractions of the
    screen, each at most 0.8). dy > 0 shows content further down, so the finger moves up.
    The finger keeps the full distance: near an edge the start moves inward instead of the
    end being cut short. A scroll shorter than `minimum` points is stretched to it, so it
    never lands as a tap."""
    w, h = screen

    def inside(v: float, size: float) -> float:
        return min(max(v, 1.0), size - 1.0)

    def place(start: float, move: float, size: float) -> tuple[float, float]:
        start = inside(start, size)
        end = start + move
        if end > size - 1.0:
            end = size - 1.0
            start = end - move
        elif end < 1.0:
            end = 1.0
            start = end - move
        return inside(start, size), inside(end, size)
    dx, dy = max(min(dx, 0.8), -0.8), max(min(dy, 0.8), -0.8)
    mx, my = -dx * w, -dy * h
    length = math.hypot(mx, my)
    if length == 0:
        raise ValueError("a scroll needs dx or dy")
    if length < minimum:
        mx, my = mx * minimum / length, my * minimum / length
    x0, x1 = place(x * w, mx, w)
    y0, y1 = place(y * h, my, h)
    return x0, y0, x1, y1
