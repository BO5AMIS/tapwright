"""Tapwright 2.1.0, round PF3: an action on a slow app's picture view makes none of its own tree reads (each costs seconds
there). type_text checks its field by the keyboard in the picture and its text in the answer's picture, toggle judges a
switch by its green, scroll looks for its target's text in the picture, back taps the picture's back control, wait_for and
a run's `if` poll the picture's text. Ids and labels keep the tree; the safety rules still refuse."""
import asyncio
import io

import pytest
from PIL import Image, ImageDraw

from fakes import FrameFeeder, el
from test_daemon import finish, make, started
from test_picture_first_210 import LINES, SHOP, PictureSession

from tapwright import daemon as daemon_module
from tapwright import ocr, switchlook
from tapwright.control import Refused
from tapwright.session import Front, FRONT_APP, FieldFocus

KEYS = [ocr.Seen("q w e r t y u i o p", (5.0, 600.0, 390.0, 40.0), 1.0),
        ocr.Seen("a s d f g h j k l", (20.0, 650.0, 360.0, 40.0), 1.0),
        ocr.Seen("space", (120.0, 750.0, 160.0, 40.0), 1.0)]
FIELD = (20.0, 110.0, 350.0, 36.0)  # o1 "Search products": its centre (195, 128)
ROW_Y = 250.0  # o2 "Groceries" (24, 240, 96, 20): a switch's row
PILL = (330.0, 235.0, 51.0, 31.0)
GREEN, GREY, WHITE = (52, 199, 89), (233, 233, 234), (255, 255, 255)


def run(go):
    asyncio.run(go())


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(daemon_module, "BONUS_DELAY", 0.01)
    monkeypatch.setattr(daemon_module, "KEYS_SHOW_POLL", 0.02)
    monkeypatch.setattr(daemon_module, "KEYS_SHOW_WAIT", 0.1)
    monkeypatch.setattr(daemon_module, "SWITCH_SHOW_WAIT", 0.1)


def picture(on: bool | None, dark: bool = False, size=(400, 800)) -> bytes:
    """A screen of `size` points (one pixel each) with a switch track at PILL: green (on), grey (off) or none."""
    img = Image.new("RGB", size, (0, 0, 0) if dark else WHITE)
    if on is not None:
        draw = ImageDraw.Draw(img)
        x, y, w, h = PILL
        draw.rounded_rectangle((x, y, x + w, y + h), radius=h / 2, fill=GREEN if on else ((57, 57, 61) if dark else GREY))
        knob = x + w - h + 2 if on else x + 2
        draw.ellipse((knob, y + 2, knob + h - 4, y + h - 2), fill=WHITE)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=92)
    return out.getvalue()


class ActSession(PictureSession):
    """PictureSession with what PF3's actions use: the keyboard shows in the picture's text once a field is tapped
    (`field_at`), WebDriverAgent's focused field (`focused_field`, its proof `focus_proof`), the phone's own shot (a
    switch at PILL: `switch`, flipped by a tap on it) and back_point recorded."""

    def __init__(self) -> None:
        super().__init__()
        self.field_at = FIELD
        self.focus_proof = True  # (a point asked about: the focused field's frame holds it: True, False, or None, can't say)
        self.focus_any = True  # (no point: a field has the focus: True, False, or None)
        self.focus_rect = FIELD
        self.focus_before: str | None = "auto"  # (focus_now: "auto" says a field has it while the keys show, else none)
        self.clears = True  # (WebDriverAgent's clear succeeds)
        self.focus_asks: list = []
        self.switch: bool | None = None
        self.switch_flips = True
        self.typed_shows = True

    def tree_reads(self) -> int:
        return sum(1 for c in self.calls if c in ("look", "snapshot", "refresh", "back_point"))

    async def tap(self, target, hold_ms=60):
        done = await super().tap(target, hold_ms)
        point = self.tap_points[-1] if self.tap_points else None  # (where it went: a point, or a ref's centre)
        if point is not None and self.field_at is not None:
            x, y, w, h = self.field_at
            if x <= point[0] <= x + w and y <= point[1] <= y + h and not any(k in self.runner_text for k in KEYS):
                self.runner_text = [*self.runner_text, *KEYS]
        if point is not None and self.switch is not None and self.switch_flips:
            x, y, w, h = PILL
            if x <= point[0] <= x + w and y <= point[1] <= y + h:
                self.switch = not self.switch
        return done

    async def type_text(self, text, replace=False, submit=False, target=None, at=None, no_tap=False):
        done = await super().type_text(text, replace, submit, target, at, no_tap)
        if self.typed_shows:
            self.runner_text = [*self.runner_text, ocr.Seen(text, (24.0, 116.0, 200.0, 22.0), 1.0)]
        return done

    async def focus_now(self):
        self._record("focus_now")
        if self.focus_before == "auto":
            return "f-other" if any(k in self.runner_text for k in KEYS) else ""
        return self.focus_before

    async def focused_field(self, at, clear=False):
        self._record("focused_field")
        self.focus_asks.append((at, clear))
        proven = self.focus_any if at is None else self.focus_proof
        return FieldFocus(proven, self.focus_rect if proven is not None else None,
                          cleared=bool(clear and proven is True and self.clears))

    async def screen_picture(self, width=None):
        self._record("screen_picture")
        return picture(self.switch)

    async def read_text_and_picture(self, level="accurate", width=None):
        """(PF3b) The text and the very capture it was read from: the screen with the switch as it is now (an answer's
        picture judges a picture-aimed toggle after the settle)."""
        seen = await self.read_text(level)
        self.picture_widths.append(width)
        return seen, picture(self.switch)

    async def back_point(self):
        self._record("back_point")
        return await super().back_point()


async def picture_view(s, d):
    """The agent's look: answered from the picture (the app is slow), o1 the field, o2 the row. (2.1.0 round PF2c, the
    lead's rule) Two looks: the first proves the top band's lines the app's own (seen with no layer signal), the second
    lists them; the field at the top is o1 only then."""
    await d.run_tool("a", "look", {"screenshot": False})
    r = await d.run_tool("a", "look", {"screenshot": False})
    assert daemon_module.PICTURE_HEAD in r["text"], r["text"]
    return s.tree_reads()


# ---- type_text ----

def test_type_text_by_o_ref_types_with_no_tree_read_and_checks_the_text_in_the_answers_picture():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        began = asyncio.get_running_loop().time()
        r = await d.run_tool("a", "type_text", {"target": {"ref": "o1"}, "text": "milk", "screenshot": False})
        assert asyncio.get_running_loop().time() - began < 1.5
        assert s.tree_reads() == before, s.calls  # no tree request in the call
        assert r["text"].splitlines()[0] == "Typed 4 characters into the field at (195, 128) (read from the picture)."
        assert s.tap_points[-1] == (195.0, 128.0) and s.typed == [("milk", False, False, None)]
        # (PF3b: no field had the focus before, so the keyboard the tap brought is the tapped field's: replace clears it
        # wherever the keyboard moved it, review PF3 finding 4)
        assert s.focus_asks == [(None, True)]
        assert "Note: the field wasn't cleared" not in r["text"]
        await finish(stop, task)
    run(go)


def test_type_text_says_sent_when_the_answers_picture_doesnt_show_the_text():
    async def go():
        s = ActSession()
        s.typed_shows = False
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        r = await d.run_tool("a", "type_text", {"target": {"ref": "o1"}, "text": "milk", "screenshot": False})
        assert r["text"].startswith("Sent 4 characters to the field at (195, 128), but the text doesn't show")
        assert s.tree_reads() == before
        await finish(stop, task)
    run(go)


def test_type_text_types_nothing_when_no_keyboard_shows_after_the_tap():
    async def go():
        s = ActSession()
        s.field_at = None  # (the point is no field: no keyboard comes)
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "type_text", {"target": {"ref": "o1"}, "text": "milk", "screenshot": False})
        assert e.value.code == "not_actionable" and "no keyboard showed" in str(e.value)
        assert s.typed == [] and s.tree_reads() == before and s.tap_points[-1] == (195.0, 128.0)
        await finish(stop, task)
    run(go)


def test_with_the_keyboard_up_already_the_field_must_be_proven_and_a_key_is_never_aimed_at():
    async def go():
        s = ActSession()
        s.runner_text = [*LINES, *KEYS]  # (the keyboard is up: a field has the focus)
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        taps = len(s.tap_points)
        with pytest.raises(Refused) as e:  # a point on the keys is a key, never a field
            await d.run_tool("a", "type_text", {"target": {"x": 200, "y": 660}, "text": "milk", "screenshot": False})
        assert e.value.code == "not_actionable" and "on the keyboard" in str(e.value) and len(s.tap_points) == taps
        s.focus_proof = False  # the focus stayed in another field
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "type_text", {"target": {"x": 195, "y": 128}, "text": "milk", "screenshot": False})
        assert e.value.code == "stale" and "Nothing was typed" in str(e.value) and s.typed == []
        assert s.tree_reads() == before
        await finish(stop, task)
    run(go)


def test_type_text_without_a_target_needs_the_keyboard_in_the_picture():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "type_text", {"text": "milk", "screenshot": False})
        assert e.value.code == "not_actionable" and str(e.value).startswith(daemon_module.KEYBOARD_NOT_SHOWN)
        s.runner_text = [*LINES, *KEYS]
        await picture_view(s, d)
        r = await d.run_tool("a", "type_text", {"text": "milk", "screenshot": False})
        assert r["text"].splitlines()[0].startswith("Typed 4 characters into the field with the keyboard's focus")
        assert s.typed == [("milk", False, False, None)] and s.focus_asks == [(None, True)]
        assert s.tree_reads() == before
        await finish(stop, task)
    run(go)


def test_type_text_by_a_text_in_the_picture_goes_to_its_point_with_no_tree_read():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        r = await d.run_tool("a", "type_text", {"target": {"text": "Search products"}, "text": "milk",
                                                "screenshot": False})
        assert "Typed 4 characters into the field at (195, 128)" in r["text"] and s.tree_reads() == before
        await finish(stop, task)
    run(go)


def test_type_text_never_types_a_saved_accounts_value_on_a_picture_view():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "type_text", {"target": {"ref": "o1"}, "text": "${account.email}", "screenshot": False})
        assert e.value.code == "not_found" and "saved account" in str(e.value) and s.typed == []
        await finish(stop, task)
    run(go)


def test_type_text_by_an_id_keeps_the_tree_and_a_fast_app_types_as_before():
    async def go():
        s = ActSession()
        s.tree = [el("e1", "input", "Search", "search", rect=FIELD)]
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        await d.run_tool("a", "type_text", {"target": {"id": "search"}, "text": "milk", "screenshot": False})
        assert s.tree_reads() == before + 1  # (PF1b: an id reads the tree once; no landing polls after it)
        assert s.focus_asks == []
        await finish(stop, task)
    run(go)


def test_the_o_refs_check_still_refuses_a_moved_text_before_typing():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        s.runner_text = [LINES[0], ocr.Seen("Search products", (20.0, 400.0, 350.0, 36.0), 0.9), LINES[2]]
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "type_text", {"target": {"ref": "o1"}, "text": "milk", "screenshot": False})
        assert e.value.code == "stale" and s.typed == [] and "tap" not in s.calls
        await finish(stop, task)
    run(go)


def test_a_dry_run_types_nothing_and_touches_nothing():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        r = await d.run_tool("a", "type_text", {"target": {"ref": "o1"}, "text": "milk", "dry_run": True})
        assert r["text"].startswith("Would tap (195, 128) and type 4 characters") and s.typed == [] and "tap" not in s.calls
        await finish(stop, task)
    run(go)


# ---- toggle ----

def test_toggle_by_a_rows_o_ref_finds_the_green_switch_and_sees_it_turn_off():
    async def go():
        s = ActSession()
        s.switch = True
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        r = await d.run_tool("a", "toggle", {"target": {"ref": "o2"}, "screenshot": False})
        # (PF3b, review PF3 findings 1 and 5: the look proves no switch, so no "now false"; the state is said once the
        # answer's own picture after the settle agrees with the first reading)
        assert r["text"].splitlines()[0] == ("Tapped the switch at (356, 251); it no longer shows green (read from the "
                                             "picture after the tap and once it settled).")
        assert s.tap_points[-1] == (356.0, 251.0) and s.tree_reads() == before
        await finish(stop, task)
    run(go)


def test_toggle_to_the_state_the_picture_shows_touches_nothing():
    async def go():
        s = ActSession()
        s.switch = True
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        r = await d.run_tool("a", "toggle", {"target": {"ref": "o2"}, "value": True, "screenshot": False})
        assert r["text"] == "The switch at (356, 251) is already true (read from the picture)." and "tap" not in s.calls
        await finish(stop, task)
    run(go)


def test_toggle_says_so_when_the_switch_still_shows_on():
    async def go():
        s = ActSession()
        s.switch, s.switch_flips = True, False
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        r = await d.run_tool("a", "toggle", {"target": {"ref": "o2"}, "screenshot": False})
        assert r["text"].startswith("Tapped the switch at (356, 251); the picture shows green there once the screen "
                                    "settled. Look to check it.")
        await finish(stop, task)
    run(go)


def test_toggle_with_no_green_switch_reads_the_tree_once_and_sees_it_turn_on():
    async def go():
        s = ActSession()
        s.switch = False
        s.tree = [el("e1", "switch", "Groceries", "groceries", rect=PILL, checked=False)]
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        r = await d.run_tool("a", "toggle", {"target": {"x": 355, "y": 250}, "screenshot": False})
        assert s.tree_reads() == before + 1  # the one read: an off switch can't be told from the picture
        assert r["text"].splitlines()[0] == 'Toggled e1 switch "Groceries" id=groceries: now true (read from the picture).'
        await finish(stop, task)
    run(go)


def test_toggle_claims_no_off_where_the_switch_never_showed_green():
    """A switch tinted another colour shows no green before or after: nothing is claimed."""
    async def go():
        s = ActSession()
        s.switch = None  # (no green track anywhere)
        s.tree = [el("e1", "switch", "Groceries", "groceries", rect=PILL, checked=True)]
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        r = await d.run_tool("a", "toggle", {"target": {"x": 355, "y": 250}, "screenshot": False})
        first = r["text"].splitlines()[0]
        assert first.startswith('Tapped e1 switch "Groceries"') and "wasn't seen in the picture" in first
        await finish(stop, task)
    run(go)


# ---- scroll ----

def test_scroll_to_a_text_drags_until_the_picture_shows_it_with_no_tree_read():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        plain = s.scroll

        async def scroll(x0, y0, x1, y1):
            s.runner_text = [*LINES, ocr.Seen("Milk", (24.0, 500.0, 60.0, 20.0), 1.0)]
            return await plain(x0, y0, x1, y1)
        s.scroll = scroll
        r = await d.run_tool("a", "scroll", {"target": {"text": "Milk"}, "to": "target", "screenshot": False})
        assert r["text"].splitlines()[0] == 'Scrolled the screen down to "Milk" at (54, 510) (read from the picture).'
        assert len(s.scrolls) == 1 and s.tree_reads() == before
        r = await d.run_tool("a", "scroll", {"target": {"text": "Milk"}, "to": "target", "screenshot": False})
        assert r["text"].startswith('"Milk" is already on screen at (54, 510)') and len(s.scrolls) == 1
        await finish(stop, task)
    run(go)


def test_scroll_to_a_text_that_never_comes_ends_where_the_picture_stops_moving():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        feeder = FrameFeeder(d.hub).start(then=b"A")  # (the screen never changes)
        await asyncio.sleep(0.05)
        before = await picture_view(s, d)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "scroll", {"target": {"text": "Milk"}, "to": "target", "screenshot": False})
        assert e.value.code == "not_found" and "stopped moving after 1 drag" in str(e.value)
        assert len(s.scrolls) == 1 and s.tree_reads() == before
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_scroll_to_the_end_on_a_picture_view_reads_no_tree_and_ignores_an_older_reads_edges():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        feeder = FrameFeeder(d.hub).start(then=b"A")
        await asyncio.sleep(0.05)
        before = await picture_view(s, d)
        s.offscreen = [el("e9", "cell", "Far", "far", rect=(0, 2000, 400, 40))]  # (an older read's rows past the edge)
        r = await d.run_tool("a", "scroll", {"to": "end", "screenshot": False})
        assert r["text"].startswith("Scrolled the screen down.") and s.tree_reads() == before
        assert len(s.scrolls) == 1  # (the drag left the picture as it was before it: the end)
        r = await d.run_tool("a", "scroll", {"target": {"x": 200, "y": 300}, "screenshot": False})
        # (PF3b, review PF3 finding 3: the drag goes through the agent's point)
        assert r["text"].startswith("Scrolled the screen down at x 200.") and s.tree_reads() == before
        await feeder.stop()
        await finish(stop, task)
    run(go)


# ---- back ----

def test_back_taps_the_pictures_back_control_with_no_tree_read():
    async def go():
        s = ActSession()
        s.runner_text = [*LINES, ocr.Seen("< Back", (8.0, 60.0, 60.0, 22.0), 1.0)]
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        r = await d.run_tool("a", "back", {"screenshot": False})
        assert r["text"].startswith("Tapped the screen's back control, read from its picture:")
        assert s.tap_points[-1] == (38.0, 71.0) and s.tree_reads() == before
        await finish(stop, task)
    run(go)


def test_back_with_no_control_in_the_picture_touches_nothing_and_says_how_to_go_on():
    """(PF3b, review PF3 finding 8, the lead's word) no blind edge swipe on a slow app: no_action with words, nothing
    touched, no tree read; a dry run says the same."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        feeder = FrameFeeder(d.hub).start(then=b"A")
        await asyncio.sleep(0.05)
        before = await picture_view(s, d)
        for args in ({"look": False}, {"screenshot": False}, {"dry_run": True}):
            with pytest.raises(Refused) as e:
                await d.run_tool("a", "back", args)
            assert e.value.code == "not_actionable" and "shows no back control" in str(e.value)
            assert "swipe from the left edge yourself" in str(e.value) and "Nothing was touched" in str(e.value)
            await picture_view(s, d)
        assert "swipe" not in s.calls and "tap" not in s.calls and s.tree_reads() == before
        await feeder.stop()
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("language, edge", [("ar-SA", "right"), (None, "left")])
def test_back_on_a_right_to_left_screen_names_the_edge_by_the_apps_language(language, edge):
    """(Merge of 2.0.4, last review L2 and part 3 H2) with no back control in the picture, the edge named is the app's
    language's (open_app's `language`), never the words': Arabic words in an app of unknown language name the left."""
    async def go():
        s = ActSession()
        s.runner_text = [ocr.Seen("البقالة والمشتريات", (100.0, 240.0, 200.0, 20.0), 1.0),
                         ocr.Seen("ابحث عن المنتجات", (20.0, 110.0, 350.0, 36.0), 1.0)]
        d = make(s)
        if language is not None:
            d._language[SHOP] = language  # (open_app started it in this language)
        stop, task = await started(d)
        await picture_view(s, d)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "back", {"screenshot": False})
        assert f"swipe from the {edge} edge yourself" in str(e.value) and "swipe" not in s.calls
        await finish(stop, task)
    run(go)


def _back_control(s):
    s.runner_text = [*LINES, ocr.Seen("< Back", (8.0, 60.0, 60.0, 22.0), 1.0)]


def test_back_look_false_after_a_tap_that_moved_the_picture_is_no_refusal():
    async def go():
        s = ActSession()
        _back_control(s)
        d = make(s)
        stop, task = await started(d)
        feeder = FrameFeeder(d.hub).start(then=b"A")
        await asyncio.sleep(0.05)
        before = await picture_view(s, d)
        plain = s.tap

        async def tap(*a, **k):
            feeder.then = b"B"  # (the page went back: another picture)
            return await plain(*a, **k)
        s.tap = tap
        r = await d.run_tool("a", "back", {"look": False})
        assert r["text"].startswith("Tapped the screen's back control, read from its picture:") and s.tree_reads() == before
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_back_look_false_whose_tap_changed_nothing_is_no_action_by_the_frames_alone():
    async def go():
        s = ActSession()
        _back_control(s)
        d = make(s)
        stop, task = await started(d)
        feeder = FrameFeeder(d.hub).start(then=b"A")  # (nothing changes after the tap)
        await asyncio.sleep(0.05)
        before = await picture_view(s, d)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "back", {"look": False})
        assert e.value.code == "not_actionable" and "nothing changed after back" in str(e.value)
        assert "tap" in s.calls and s.tree_reads() == before
        await feeder.stop()
        await finish(stop, task)
    run(go)


# ---- wait_for and a run's `if` ----

def test_wait_for_a_text_polls_the_picture_and_answers_from_it():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        r = await d.run_tool("a", "wait_for", {"text": "Groceries", "timeout": 2})
        assert r["text"].startswith("Done after") and s.tree_reads() == before
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "wait_for", {"text": "Checkout", "timeout": 0.6})
        assert e.value.code == "timeout" and s.tree_reads() == before
        await finish(stop, task)
    run(go)


def test_wait_for_an_id_keeps_the_tree_and_another_app_in_front_ends_the_picture_polls():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        await d.run_tool("a", "wait_for", {"id": "groceries", "timeout": 2, "look": False})
        assert s.tree_reads() > before
        await picture_view(s, d)
        s.front_now = Front(FRONT_APP, "com.example.other")
        reads = s.tree_reads()
        await d.run_tool("a", "wait_for", {"text": "Groceries", "timeout": 2, "look": False})
        assert s.tree_reads() > reads  # (never another app's words from the picture: the tree's rules)
        await finish(stop, task)
    run(go)


def test_a_runs_if_on_a_text_is_checked_in_the_picture():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        r = await d.run_tool("a", "run", {"steps": [
            {"tool": "tap", "target": {"ref": "o2"}, "if": {"text": "Checkout"}, "look": False}], "screenshot": False})
        assert 'if: "Checkout" isn\'t on screen' in r["text"] and "tap" not in s.calls
        assert s.tree_reads() == before
        await finish(stop, task)
    run(go)


# ---- the picture's helpers ----

@pytest.mark.parametrize("dark", [False, True])
def test_a_green_switch_track_is_found_on_its_row_and_an_off_one_is_not(dark):
    on = switchlook.decode(picture(True, dark), (400, 800))
    found = switchlook.pills(on, ROW_Y)
    assert len(found) == 1 and abs(found[0][0] - PILL[0]) <= 2 and abs(found[0][2] - PILL[2]) <= 3
    assert switchlook.pills(on, 500) == []  # (another row)
    assert switchlook.is_on(on, PILL) is True
    off = switchlook.decode(picture(False, dark), (400, 800))
    assert switchlook.pills(off, ROW_Y) == [] and switchlook.is_on(off, PILL) is False


def test_a_green_word_or_a_wide_green_button_is_no_switch():
    img = Image.new("RGB", (400, 800), WHITE)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((40, 235, 360, 266), radius=12, fill=GREEN)  # a wide button
    for i in range(6):  # a green word's thin strokes
        draw.line((330 + 8 * i, 300, 334 + 8 * i, 320), fill=GREEN, width=2)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=92)
    pic = switchlook.decode(out.getvalue(), (400, 800))
    assert switchlook.pills(pic, ROW_Y) == [] and switchlook.pills(pic, 310) == []
    assert switchlook.decode(b"not a picture", (400, 800)) is None and switchlook.pills(None, ROW_Y) == []


def test_the_keyboards_top_is_its_highest_row_of_keys():
    assert daemon_module.keys_top_in_text([*LINES, *KEYS], (400, 800)) == 600.0
    assert daemon_module.keys_top_in_text(LINES, (400, 800)) is None


def test_a_swipe_that_is_a_touch_reads_no_tree_on_a_picture_view():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        await d.run_tool("a", "swipe", {"x0": 200, "y0": 400, "x1": 202, "y1": 401, "screenshot": False})
        assert "swipe" in s.calls and s.tree_reads() == before
        await finish(stop, task)
    run(go)


def test_an_app_that_reads_fast_now_reads_its_tree_for_a_point_on_its_old_picture_view():
    """(PF3b, review PF3 finding 9, open point 6 of PF3) a point (an o ref is one by then) of type_text, toggle or scroll on
    a picture answer of an app that reads fast now: its tree is read (cheap now) and the element under the point found
    there, never a false "Nothing at …"; nothing is aimed by the picture."""
    async def go():
        from test_picture_first_210 import fast
        s = ActSession()
        s.tree = [el("e1", "switch", "Groceries", "groceries", rect=PILL, checked=False)]
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        fast(s)  # (a whole read since made it fast)
        plain = s.tap

        async def tap(target, hold_ms=60):
            done = await plain(target, hold_ms)
            s.tree = [el("e1", "switch", "Groceries", "groceries", rect=PILL, checked=True)]  # (the switch turned on)
            return done
        s.tap = tap
        r = await d.run_tool("a", "toggle", {"target": {"x": 355, "y": 250}, "screenshot": False})
        # (PF3c, review PF3b L8: one first line, the tree's verdict; type_text and scroll: test_picture_first_210e)
        assert r["text"].splitlines()[0] == 'Toggled e1 switch "Groceries" id=groceries checked=true.'
        assert "screen_picture" not in s.calls and s.tree_reads() > before
        await finish(stop, task)
    run(go)


# (2.1.0 round PF2d) each agent call 6 s after the one before, as far as the top's proof by sightings goes (conftest.paced)
pytestmark = pytest.mark.usefixtures("paced")
