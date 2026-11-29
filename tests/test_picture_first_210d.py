"""Tapwright 2.1.0, round PF3b: review PF3's findings fixed. Keys go only into a field proven to be the one aimed at (the
keyboard before the tap known down, known up or not known; the runner's focused field); a green button is no switch, and a
switch's state is said only when the answer's own picture after the settle agrees; a scroll at a point drags through it;
`back` never swipes blind on a slow app; `wait_for … gone` needs two picture reads; a picture is owed after `look: false`
(a run keeps the picture rules); an app that turned fast reads its tree for a point. The reviewer's runs A-S as the fixed
behaviour, and the rules the review found untested (dry_run on each new path, the gate, personal mode, the front)."""
import asyncio
import io

import pytest
from PIL import Image, ImageDraw

from fakes import FrameFeeder, el
from test_daemon import finish, make, started
from test_picture_first_210 import LINES, SHOP, fast
from test_picture_first_210c import FIELD, GREEN, KEYS, PILL, WHITE, ActSession, picture, picture_view
from test_session import Recorder

from tapwright import daemon as daemon_module
from tapwright import ocr, switchlook
from tapwright import session as session_module
from tapwright import veil as veillib
from tapwright.control import Refused
from tapwright.device import DeviceError
from tapwright.session import FRONT_APP, FRONT_HOME, FRONT_OVER, FieldFocus, Front, Session


def run(go):
    asyncio.run(go())


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(daemon_module, "BONUS_DELAY", 0.01)
    monkeypatch.setattr(daemon_module, "KEYS_SHOW_POLL", 0.02)
    monkeypatch.setattr(daemon_module, "KEYS_SHOW_WAIT", 0.1)
    monkeypatch.setattr(daemon_module, "SWITCH_SHOW_WAIT", 0.1)
    monkeypatch.setattr(daemon_module, "TOGGLE_POLL", 0.01)


async def call(d, name, args):
    try:
        r = await d.run_tool("a", name, args)
        return "ok", r["text"]
    except Refused as e:
        return e.code, str(e)


def keys_up(s):
    s.runner_text = [*LINES, *KEYS]


def failing_first_read(d, misses_keys=False):
    """The picture read before the focusing tap fails (None), or (misses_keys) reads the screen without the keyboard's rows."""
    plain = d._picture_text_or_none
    n = [0]

    async def flaky():
        n[0] += 1
        if n[0] == 1:
            if not misses_keys:
                return None
            return [x for x in await plain() if x not in KEYS]
        return await plain()
    d._picture_text_or_none = flaky


# ---- finding 2: the keyboard before the tap, and the focus proof ----

@pytest.mark.parametrize("replace", [False, True])
def test_a_first_picture_read_that_fails_with_a_field_focused_touches_and_types_nothing(replace):
    """Run A1/A2: the keyboard is up for another field and the picture before the tap can't be read: the point may be a key."""
    async def go():
        s = ActSession()
        keys_up(s)
        s.field_at, s.focus_proof = None, False
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        failing_first_read(d)
        taps = len(s.tap_points)
        got = await call(d, "type_text", {"target": {"x": 195, "y": 128}, "text": "milk", "replace": replace,
                                          "screenshot": False})
        assert got[0] == "not_actionable" and "may be one of its keys" in got[1] and "Nothing was touched" in got[1]
        assert s.typed == [] and len(s.tap_points) == taps
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("replace", [False, True])
def test_a_first_read_that_fails_is_never_known_down_on_the_runners_word_alone(replace):
    """(PF3c, the lead's decision 1; review PF3b run Z2) Restated: "down" needs both witnesses. The picture unread and the
    runner saying no field has the focus is "not known": with the picture unread nothing is touched (the keyboard may be
    up for another field, which the runner missed; `replace` would clear it). Before PF3c this case was typed into."""
    async def go():
        s = ActSession()
        keys_up(s)  # (the keyboard is up for another field)
        s.field_at = None
        s.focus_before = ""  # (the runner says no element has the focus: wrong)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        failing_first_read(d)
        taps = len(s.tap_points)
        got = await call(d, "type_text", {"target": {"x": 195, "y": 128}, "text": "milk", "replace": replace,
                                          "screenshot": False})
        assert got[0] == "not_actionable" and "may be one of its keys" in got[1] and "Nothing was touched" in got[1]
        assert s.typed == [] and s.focus_asks == [] and len(s.tap_points) == taps
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("replace", [False, True])
def test_a_first_read_that_misses_the_keys_is_no_proof_of_down(replace):
    """Run A3: the runner says a field has the focus: the tapped field must be proven at the point, replace or not."""
    async def go():
        s = ActSession()
        keys_up(s)
        s.field_at, s.focus_proof = None, False
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        failing_first_read(d, misses_keys=True)
        got = await call(d, "type_text", {"target": {"x": 195, "y": 128}, "text": "milk", "replace": replace,
                                          "screenshot": False})
        assert got[0] == "stale" and "Nothing was typed" in got[1] and s.typed == []
        assert s.focus_asks == [((195.0, 128.0), replace)]
        await finish(stop, task)
    run(go)


def test_the_phone_that_cant_say_which_field_has_the_focus_is_no_proof():
    async def go():
        s = ActSession()
        keys_up(s)
        s.focus_proof = None
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"x": 195, "y": 128}, "text": "milk", "replace": False,
                                          "screenshot": False})
        assert got[0] == "stale" and s.typed == []
        s.focus_proof = True
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"x": 195, "y": 128}, "text": "milk", "replace": False,
                                          "screenshot": False})
        assert got[0] == "ok" and s.typed == [("milk", False, False, None)]
        assert s.focus_asks[-1] == ((195.0, 128.0), False)  # (replace false: proven, never cleared)
        await finish(stop, task)
    run(go)


def test_the_runner_that_cant_say_whether_a_field_is_focused_is_not_known_down():
    async def go():
        s = ActSession()
        s.focus_before = None  # (element/active failed)
        s.focus_proof = False  # (and after the tap the field at the point isn't proven)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"ref": "o1"}, "text": "milk", "screenshot": False})
        assert got[0] == "stale" and s.typed == [] and s.focus_asks == [((195.0, 128.0), True)]
        await finish(stop, task)
    run(go)


# ---- finding 4: replace ----

def test_replace_clears_the_field_the_tap_opened_the_keyboard_for_even_when_it_moved_up():
    """Run B: no field had the focus; the keyboard pushed the field up, so its frame no longer holds the point."""
    async def go():
        s = ActSession()
        s.focus_proof = False  # (the frame moved off the point: never asked about the point now)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"ref": "o1"}, "text": "milk", "screenshot": False})
        assert got[0] == "ok" and got[1].startswith("Typed 4 characters into the field at (195, 128)")
        assert "wasn't cleared" not in got[1] and s.focus_asks == [(None, True)]
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("target", [{"ref": "o1"}, None])
def test_replace_that_cant_clear_refuses_before_any_key(target):
    async def go():
        s = ActSession()
        s.clears = False
        if target is None:
            keys_up(s)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        args = {"text": "milk", "screenshot": False, **({"target": target} if target else {})}
        got = await call(d, "type_text", args)
        assert got[0] == "not_actionable" and "couldn't be cleared first" in got[1] and "replace: false" in got[1]
        assert s.typed == []
        await picture_view(s, d)
        got = await call(d, "type_text", {**args, "replace": False})  # (adding to the old text is the agent's choice)
        assert got[0] == "ok" and s.typed == [("milk", False, False, None)]
        await finish(stop, task)
    run(go)


def test_replace_with_the_keyboard_up_clears_only_the_proven_field():
    async def go():
        s = ActSession()
        keys_up(s)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"x": 195, "y": 128}, "text": "milk", "screenshot": False})
        assert got[0] == "ok" and s.focus_asks == [((195.0, 128.0), True)]
        await finish(stop, task)
    run(go)


# ---- finding 12 and the no-target path ----

@pytest.mark.parametrize("front", [Front(FRONT_HOME, None), Front(FRONT_OVER, SHOP), None,
                                   Front(FRONT_APP, "com.example.other")])
def test_typing_without_a_target_needs_the_app_typed_into_in_front(front):
    """Run J: the home screen (Spotlight's keyboard), the system over the app, no answer, another app: refused."""
    async def go():
        s = ActSession()
        keys_up(s)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        s.front_now = front
        got = await call(d, "type_text", {"text": "milk", "screenshot": False})
        assert got[0] == "stale" and "Nothing was typed" in got[1] and s.typed == [] and s.focus_asks == []
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("any_focus, why", [(False, "no field has its focus"),
                                            (None, "the phone can't say which field has its focus")])
def test_typing_without_a_target_needs_a_field_with_the_focus(any_focus, why):
    async def go():
        s = ActSession()
        keys_up(s)
        s.focus_any = any_focus
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"text": "milk", "replace": False, "screenshot": False})
        assert got[0] == "not_actionable" and why in got[1] and s.typed == []
        await finish(stop, task)
    run(go)


def test_typing_without_a_target_dry_run_sends_nothing_and_clears_nothing():
    async def go():
        s = ActSession()
        keys_up(s)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        r = await d.run_tool("a", "type_text", {"text": "milk", "dry_run": True})
        assert r["text"].startswith("Would type 4 characters into the field with the keyboard's focus")
        assert s.typed == [] and s.focus_asks == []
        await finish(stop, task)
    run(go)


def test_typing_into_a_field_at_the_top_isnt_taken_for_a_notification():
    """Run S (finding 6, the lead's word): the typed text appears inside the focused field's box: listed, no note, and the
    next {text} touch finds it."""
    async def go():
        s = ActSession()
        keys_up(s)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        r = await d.run_tool("a", "type_text", {"text": "milk", "screenshot": False})
        assert r["text"].splitlines()[0].startswith("Typed 4 characters into the field with the keyboard's focus")
        assert '+ o6 "milk"' in r["text"] and "notification" not in r["text"]
        got = await call(d, "tap", {"target": {"text": "milk"}, "screenshot": False})
        assert got[0] == "ok"
        await finish(stop, task)
    run(go)


def test_new_top_text_outside_the_typed_field_is_still_a_layer_and_never_cuts_the_typed_text():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        before = d._caller_view() or d.control.client("a")
        typed = ocr.Seen("milk", (24.0, 116.0, 200.0, 22.0), 1.0)
        banner = ocr.Seen("Your order is on its way", (20.0, 60.0, 300.0, 20.0), 1.0)
        listed = [LINES[1], typed, banner, LINES[2]]
        view = d.control.client("a")
        found = d._veil(listed, picture(None), view.picture, [], typed=[(FIELD, "milk")])
        assert found is not None and found.covers(banner.rect) and not found.covers(typed.rect)
        # (new lines above and below the field: their box spans it, and still never cuts the typed text)
        below = ocr.Seen("Free delivery today", (20.0, 170.0, 300.0, 20.0), 1.0)
        found = d._veil([LINES[1], typed, banner, below, LINES[2]], picture(None), view.picture, [], typed=[(FIELD, "milk")])
        assert found is not None and found.covers(below.rect) and not found.covers(typed.rect)
        # (PF2c: the layer is never None, the band is cut by the rule; what matters is whether a detector found one)
        alone = d._veil([LINES[1], typed, LINES[2]], picture(None), view.picture, [], typed=[(FIELD, "milk")])
        assert not alone.signal and not alone.covers(typed.rect)
        assert d._veil([LINES[1], typed, LINES[2]], picture(None), view.picture, []).signal  # (no typing: a layer)
        assert before is not None
        await finish(stop, task)
    run(go)


# ---- finding 11, L14, L16: the typed-text check ----

def test_digits_the_status_bars_clock_shows_are_seen_typed():
    """Run C: the clock reads 12:31 and "12" is typed: the status bar counts on neither side."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"ref": "o1"}, "text": "12", "screenshot": False})
        assert got[1].startswith("Typed 2 characters into the field at (195, 128)")
        await finish(stop, task)
    run(go)


def test_the_typed_word_in_the_suggestion_bar_is_no_proof_it_landed():
    async def go():
        s = ActSession()
        s.typed_shows = False
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        plain = s.type_text

        async def type_text(text, *a, **k):
            done = await plain(text, *a, **k)
            s.runner_text = [*s.runner_text, ocr.Seen(text, (150.0, 560.0, 60.0, 22.0), 1.0)]  # (a suggestion only)
            return done
        s.type_text = type_text
        got = await call(d, "type_text", {"target": {"ref": "o1"}, "text": "milk", "screenshot": False})
        assert got[1].startswith("Sent 4 characters to the field at (195, 128), but the text doesn't show")
        await finish(stop, task)
    run(go)


def test_a_point_on_the_suggestion_bar_is_the_keyboards_and_just_above_it_is_a_field():
    """Run N (L14): the bar above the keys is the keyboard's; a field above it is tapped."""
    async def go():
        s = ActSession()
        keys_up(s)
        s.runner_text = [*s.runner_text, ocr.Seen("milk", (150.0, 560.0, 60.0, 22.0), 1.0)]
        s.field_at = (20.0, 520.0, 350.0, 26.0)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        taps = len(s.tap_points)
        got = await call(d, "type_text", {"target": {"text": "milk"}, "text": "eggs", "screenshot": False})
        assert got[0] == "not_actionable" and "suggestions" in got[1] and len(s.tap_points) == taps and s.typed == []
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"x": 200, "y": 600 - daemon_module.KEYS_BAR - 2}, "text": "eggs",
                                          "replace": False, "screenshot": False})
        assert got[0] == "ok" and s.typed == [("eggs", False, False, None)]
        await finish(stop, task)
    run(go)


def test_submit_says_no_verdict_on_the_picture():
    async def go():
        s = ActSession()
        s.typed_shows = False
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"ref": "o1"}, "text": "milk", "submit": True, "screenshot": False})
        assert got[1].startswith("Typed 4 characters and pressed return into the field at (195, 128)")
        await finish(stop, task)
    run(go)


def test_typing_by_an_id_on_a_slow_app_is_checked_in_the_answers_picture():
    """L16: an id keeps its one tree read, and the answer's picture says whether the text shows."""
    async def go():
        s = ActSession()
        s.typed_shows = False
        s.tree = [el("e1", "input", "Search", "search", rect=FIELD)]
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"id": "search"}, "text": "milk", "screenshot": False})
        assert got[1].startswith('Sent 4 characters to e1 input "Search" id=search, but the text doesn\'t show')
        await finish(stop, task)
    run(go)


def test_the_focusing_tap_at_a_point_goes_through_the_touchs_last_checks():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        plain = d._last_checks
        asked: list = []

        async def gate(name, args, element, *a, **k):
            # (the action's own check before the handler passes; the handler's, right before the touch or the keys, says
            # a banner came over: the handler must ask it, not only act)
            if name == "type_text" and element is None and k.get("police") is False:
                asked.append(name)
                raise Refused("not_actionable", "covered: a banner is over the point")
            return await plain(name, args, element, *a, **k)
        d._last_checks = gate
        taps = len(s.tap_points)
        got = await call(d, "type_text", {"target": {"ref": "o1"}, "text": "milk", "screenshot": False})
        assert got[0] == "not_actionable" and len(s.tap_points) == taps and s.typed == [] and asked
        keys_up(s)
        await picture_view(s, d)
        asked.clear()
        got = await call(d, "type_text", {"text": "milk", "screenshot": False})
        assert got[0] == "not_actionable" and s.typed == [] and asked
        await finish(stop, task)
    run(go)


# ---- findings 1, 5, 10, L16: toggle ----

def button_picture(box, text=True, knob=None) -> bytes:
    img = Image.new("RGB", (400, 800), WHITE)
    draw = ImageDraw.Draw(img)
    x, y, w, h = box
    draw.rounded_rectangle((x, y, x + w, y + h), radius=h / 2, fill=GREEN)
    if text:
        draw.text((x + w / 2 - 10, y + h / 2 - 6), "ADD", fill=WHITE)
    if knob == "left":
        draw.ellipse((x + 2, y + 2, x + h - 2, y + h - 2), fill=WHITE)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=92)
    return out.getvalue()


@pytest.mark.parametrize("box", [(300, 235, 64, 30), (300, 236, 56, 28), (310, 238, 44, 24), (40, 236, 60, 28),
                                 (300, 233, 72, 36), (330, 235, 51, 31)])
@pytest.mark.parametrize("text", [True, False])
def test_a_green_capsule_button_or_badge_is_no_switch(box, text):
    """Run E1: no knob (a word, or nothing, in the middle)."""
    assert switchlook.pills(switchlook.decode(button_picture(box, text), (400, 800)), 250.0) == []


def test_a_switch_has_a_knob_at_either_end_and_no_word_inside():
    on = switchlook.decode(picture(True), (400, 800))
    assert len(switchlook.pills(on, 250.0)) == 1
    assert switchlook.knob(on, (330.0, 235.0, 52.0, 32.0)) == "right"
    assert switchlook.pills(on, 250.0, lines=[(340.0, 240.0, 20.0, 20.0)]) == []  # (a word read inside: a button)
    assert switchlook.pills(on, 285.0) == []  # (the next row: its middle is past ROW_REACH, though the band holds it)
    assert len(switchlook.pills(on, 250.0, lines=[(24.0, 240.0, 96.0, 20.0)])) == 1  # (the row's label beside it)
    rtl = switchlook.decode(button_picture((40, 235, 51, 31), text=False, knob="left"), (400, 800))
    assert len(switchlook.pills(rtl, 250.0)) == 1


def test_a_switch_track_half_green_is_neither_state():
    img = Image.new("RGB", (400, 800), WHITE)
    ImageDraw.Draw(img).rectangle((330, 235, 343, 266), fill=GREEN)  # (the knob mid-slide: a quarter green)
    assert switchlook.is_on(img, PILL) is None
    assert switchlook.is_on(None, PILL) is None


def test_toggle_by_a_rows_o_ref_never_takes_a_green_button_for_its_switch():
    """Run E2: one normal read decides; nothing is tapped by the picture."""
    async def go():
        s = ActSession()
        s.switch = None

        async def screen_picture(width=None):
            s._record("screen_picture")
            return button_picture((300, 235, 64, 30))
        s.screen_picture = screen_picture
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        taps = len(s.tap_points)
        got = await call(d, "toggle", {"target": {"ref": "o2"}, "screenshot": False})
        assert got[0] == "not_actionable" and len(s.tap_points) == taps and s.tree_reads() == before + 1
        await finish(stop, task)
    run(go)


def two_switches(s, xs):
    async def screen_picture(width=None):
        s._record("screen_picture")
        img = Image.new("RGB", (400, 800), WHITE)
        draw = ImageDraw.Draw(img)
        for x in xs:
            draw.rounded_rectangle((x, 235, x + 51, 266), radius=15, fill=GREEN)
            draw.ellipse((x + 22, 237, x + 49, 264), fill=WHITE)
        out = io.BytesIO()
        img.save(out, "JPEG", quality=92)
        return out.getvalue()
    s.screen_picture = screen_picture


def test_the_row_rule_needs_the_one_switch_at_the_rows_trailing_end():
    async def go():
        s = ActSession()
        s.switch = True
        two_switches(s, [150])  # (one green switch, mid-row: not the row's)
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        got = await call(d, "toggle", {"target": {"ref": "o2"}, "screenshot": False})
        assert got[0] == "not_actionable" and "tap" not in s.calls and s.tree_reads() == before + 1
        two_switches(s, [200, 330])  # (two on the row: neither is the row's)
        before = await picture_view(s, d)
        got = await call(d, "toggle", {"target": {"ref": "o2"}, "screenshot": False})
        assert got[0] == "not_actionable" and "tap" not in s.calls and s.tree_reads() == before + 1
        before = await picture_view(s, d)  # (but a point on one of them is that one)
        got = await call(d, "toggle", {"target": {"x": 225, "y": 250}, "screenshot": False})
        assert got[0] == "ok" and abs(s.tap_points[-1][0] - 225.5) <= 1 and s.tree_reads() == before
        await finish(stop, task)
    run(go)


def test_toggle_by_the_picture_dry_run_touches_nothing_and_value_false_taps():
    async def go():
        s = ActSession()
        s.switch = True
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        r = await d.run_tool("a", "toggle", {"target": {"ref": "o2"}, "dry_run": True})
        assert r["text"].startswith("Would toggle the switch at (356, 251)") and "tap" not in s.calls
        await picture_view(s, d)
        got = await call(d, "toggle", {"target": {"ref": "o2"}, "value": False, "screenshot": False})
        assert got[0] == "ok" and "tap" in s.calls and s.switch is False
        await finish(stop, task)
    run(go)


def test_a_switch_the_app_turns_back_is_never_said_off():
    """Run F2 (finding 5): off at the first frame, on again by the answer's picture: look to check it."""
    async def go():
        s = ActSession()
        s.switch = True
        plain, shot, paired = s.tap, s.screen_picture, s.read_text_and_picture
        tapped, observed, answered = [], [], []

        async def tap(target, hold_ms=60):
            done = await plain(target, hold_ms)
            tapped.append(True)
            return done

        async def screen_picture(width=None):
            # (CodeRabbit, PR #32) the app turns the switch back right after the first picture taken after the tap
            # showed it off: the first observation sees off, whatever the timing
            out = await shot(width)
            if tapped:
                observed.append(s.switch)
                s.switch = True
            return out

        async def read_text_and_picture(level="accurate", width=None):
            answered.append(s.switch)  # (the answer's own capture)
            return await paired(level, width)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        s.tap, s.screen_picture, s.read_text_and_picture = tap, screen_picture, read_text_and_picture
        got = await call(d, "toggle", {"target": {"x": 355, "y": 250}, "screenshot": False})
        first = got[1].splitlines()[0]
        assert observed[:1] == [False] and answered[-1:] == [True], (observed, answered)  # (the disagreement)
        assert got[0] == "ok" and "no longer" not in first and "Look to check it" in first and s.switch is True
        await finish(stop, task)
    run(go)


def test_toggle_look_false_claims_no_state():
    async def go():
        s = ActSession()
        s.switch = True
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        r = await d.run_tool("a", "toggle", {"target": {"ref": "o2"}, "look": False})
        assert r["text"] == "Tapped the switch at (356, 251) (it showed green); look to check its new state."
        await finish(stop, task)
    run(go)


def test_an_off_switch_by_its_rows_o_ref_is_found_on_the_row_after_the_one_read():
    """Run M2 (finding 10): the same row, off or on, is toggled."""
    async def go():
        s = ActSession()
        s.switch = False
        s.tree = [el("e1", "switch", "Groceries", "groceries", rect=PILL, checked=False)]
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        got = await call(d, "toggle", {"target": {"ref": "o2"}, "screenshot": False})
        assert got[0] == "ok" and got[1].startswith('Toggled e1 switch "Groceries"') and s.tree_reads() == before + 1
        assert s.switch is True
        await finish(stop, task)
    run(go)


def test_an_off_switch_on_a_cut_read_says_how_to_go_on():
    """Run M (finding 10)."""
    async def go():
        s = ActSession()
        s.switch = False
        s.tier, s.tree = "root", []
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "toggle", {"target": {"ref": "o2"}, "screenshot": False})
        assert got[0] == "not_actionable" and "weren't read whole" in got[1] and "tap the switch at its own point" in got[1]
        await finish(stop, task)
    run(go)


def test_toggle_by_a_label_on_a_slow_app_claims_no_state():
    """L16: no tree poll after it, and the answer is the picture's."""
    async def go():
        s = ActSession()
        s.tree = [el("e1", "switch", "Groceries", "groceries", rect=PILL, checked=False)]
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "toggle", {"target": {"id": "groceries"}, "screenshot": False})
        assert got[0] == "ok" and "look to check it" in got[1].splitlines()[0]
        await finish(stop, task)
    run(go)


# ---- finding 3, L15: scroll ----

def test_a_scroll_at_a_point_drags_through_it():
    """Run G."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "scroll", {"target": {"x": 200, "y": 650}, "direction": "left", "screenshot": False})
        assert got[1].startswith("Scrolled the screen left at y 650.") and s.scrolls[-1][1] == s.scrolls[-1][3] == 650.0
        await picture_view(s, d)
        got = await call(d, "scroll", {"target": {"x": 60, "y": 300}, "direction": "down", "screenshot": False})
        assert got[1].startswith("Scrolled the screen down at x 60.") and s.scrolls[-1][0] == s.scrolls[-1][2] == 60.0
        await picture_view(s, d)
        got = await call(d, "scroll", {"target": {"x": 60, "y": 10}, "direction": "right", "screenshot": False})
        assert s.scrolls[-1][1] >= daemon_module.SCROLL_TOP_INSET  # (between the bars)
        await finish(stop, task)
    run(go)


def test_a_scroll_at_a_point_dry_run_drags_nothing():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        r = await d.run_tool("a", "scroll", {"target": {"x": 200, "y": 650}, "direction": "left", "dry_run": True})
        assert r["text"].startswith("Would scroll left: swipe from (40, 650)") and s.scrolls == []
        await finish(stop, task)
    run(go)


def test_scroll_to_a_text_index_past_its_matches_is_not_found():
    """Run L."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "scroll", {"target": {"text": "Groceries", "index": 5}, "to": "target", "screenshot": False})
        assert got[0] == "not_found" and "index 5 is past the 1" in got[1] and s.scrolls == []
        await finish(stop, task)
    run(go)


def test_scroll_to_a_text_dry_run_drags_nothing_and_a_layers_or_a_bars_line_is_no_match():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        r = await d.run_tool("a", "scroll", {"target": {"text": "Milk"}, "to": "target", "dry_run": True})
        assert r["text"].startswith('Would scroll down until "Milk" shows in the picture') and s.scrolls == []
        s.runner_text = [*LINES, ocr.Seen("Milk", (24.0, 785.0, 60.0, 12.0), 1.0)]  # (under the bottom bar)
        await picture_view(s, d)
        await call(d, "scroll", {"target": {"text": "Milk"}, "to": "target", "screenshot": False})
        assert len(s.scrolls) >= 1
        real = d._veil_now
        d._veil_now = lambda lines, seen: veillib.Veil(None, "unseen")  # (a layer over the top band: its lines no match)
        try:
            assert d._picture_hits([ocr.Seen("Search products", (20.0, 110.0, 350.0, 36.0), 1.0)], "Search products") == []
            assert d._picture_hits([ocr.Seen("Search products", (20.0, 300.0, 350.0, 36.0), 1.0)], "Search products") != []
        finally:
            d._veil_now = real
        await finish(stop, task)
    run(go)


# ---- finding 13, L19: wait_for ----

def missing_on(s, reads):
    plain = s.read_text
    n = [0]

    async def read_text(level="accurate"):
        n[0] += 1
        seen = await plain(level)
        return [x for x in seen if x.text != "Groceries"] if n[0] in reads else seen
    s.read_text = read_text


def test_wait_for_gone_isnt_done_on_one_read_that_missed_the_line():
    """Run K."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        missing_on(s, {1})
        got = await call(d, "wait_for", {"text": "Groceries", "gone": True, "timeout": 1, "look": False})
        assert got[0] == "timeout"
        missing_on(s, {1, 2})
        got = await call(d, "wait_for", {"text": "Groceries", "gone": True, "timeout": 2, "look": False})
        assert got[0] == "ok" and got[1].startswith("Done after")
        await finish(stop, task)
    run(go)


def test_wait_for_gone_with_a_layer_cutting_lines_cant_say():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        missing_on(s, set(range(1, 100)))
        d._veil_now = lambda lines, seen: veillib.Veil(None, "unseen")
        got = await call(d, "wait_for", {"text": "Groceries", "gone": True, "timeout": 1, "look": False})
        assert got[0] == "timeout" and "isn't known" in got[1]
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("front", [Front(FRONT_OVER, SHOP), None, Front(FRONT_HOME, None)])
def test_wait_for_leaves_the_picture_unless_the_app_is_plainly_in_front(front):
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        s.front_now = front
        reads, texts = s.tree_reads(), s.calls.count("read_text")
        await call(d, "wait_for", {"text": "Groceries", "timeout": 1, "look": False})
        assert s.tree_reads() > reads and s.calls.count("read_text") == texts
        await finish(stop, task)
    run(go)


def test_wait_for_asks_the_front_again_after_the_text_in_the_same_turn():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        plain = s.read_text

        async def read_text(level="accurate"):
            seen = await plain(level)
            s.front_now = Front(FRONT_APP, "com.example.other")  # (another app came forward as it was read)
            return seen
        s.read_text = read_text
        reads = s.tree_reads()
        await call(d, "wait_for", {"text": "Groceries", "timeout": 1, "look": False})
        assert s.tree_reads() > reads  # (that read's words were never used: the tree's rules)
        await finish(stop, task)
    run(go)


def test_wait_for_in_personal_mode_reads_no_picture_of_an_app_it_wasnt_given():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        texts = s.calls.count("read_text")
        token = daemon_module._GIVEN.set({"com.example.other": "Other"})
        try:
            await call(d, "wait_for", {"text": "Groceries", "timeout": 1, "look": False})
        finally:
            daemon_module._GIVEN.reset(token)
        assert s.calls.count("read_text") == texts
        await finish(stop, task)
    run(go)


def test_a_runs_if_in_personal_mode_or_with_the_system_in_front_reads_no_picture():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        view = d.control.client("a")
        texts = s.calls.count("read_text")
        outer = daemon_module._OUTER_TOOL.set("run")
        try:
            assert d._pictured(view) == SHOP
            with pytest.raises(Refused) as e:
                await d._skipped(view, daemon_module.Scope(("com.example.other",)), {"if": {"text": "Checkout"}})
            assert e.value.code == "not_allowed" and s.calls.count("read_text") == texts
        finally:
            daemon_module._OUTER_TOOL.reset(outer)
        await finish(stop, task)
    run(go)


def test_a_runs_if_with_the_system_over_the_app_reads_no_picture():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        view = d.control.client("a")
        outer = daemon_module._OUTER_TOOL.set("run")
        try:
            s.front_now = Front(FRONT_OVER, SHOP)
            texts, reads = s.calls.count("read_text"), s.tree_reads()
            await d._skipped(view, None, {"if": {"text": "Checkout"}})
            assert s.calls.count("read_text") == texts and s.tree_reads() > reads
        finally:
            daemon_module._OUTER_TOOL.reset(outer)
        await finish(stop, task)
    run(go)


def test_a_runs_if_on_an_unreadable_picture_decides_nothing():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        view = d.control.client("a")

        async def none(*a, **k):
            return [], "no reader"
        d._screen_text = none
        outer = daemon_module._OUTER_TOOL.set("run")  # (inside a run, as the step's check is)
        try:
            with pytest.raises(Refused) as e:
                await d._skipped(view, None, {"if": {"text": "Checkout"}})
        finally:
            daemon_module._OUTER_TOOL.reset(outer)
        assert e.value.code == "timeout"
        await finish(stop, task)
    run(go)


# ---- finding 7: a picture owed after look: false ----

def test_a_run_types_after_a_tap_with_no_tree_read():
    """Runs D and D2."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        r = await d.run_tool("a", "run", {"steps": [{"tool": "tap", "target": {"ref": "o1"}},
                                                    {"tool": "type_text", "text": "milk"}], "screenshot": False})
        assert r["text"].startswith("Ran 2 of 2 steps") and s.typed == [("milk", False, False, None)]
        assert s.tree_reads() == before
        await finish(stop, task)
    run(go)


def test_after_a_look_false_step_a_point_types_by_the_picture_and_a_text_is_found_in_a_fresh_one():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        await d.run_tool("a", "tap", {"target": {"ref": "o2"}, "look": False})
        view = d.control.client("a")
        assert view.picture is None and view.picture_owed and view.picture_app == SHOP
        got = await call(d, "type_text", {"target": {"x": 195, "y": 128}, "text": "milk", "screenshot": False})
        assert got[0] == "ok" and s.tree_reads() == before
        await d.run_tool("a", "tap", {"target": {"x": 10, "y": 700}, "look": False})
        texts = s.calls.count("read_text")
        got = await call(d, "tap", {"target": {"text": "Groceries"}, "screenshot": False})
        assert got[0] == "ok" and s.tree_reads() == before and s.calls.count("read_text") > texts
        await finish(stop, task)
    run(go)


def test_after_a_look_false_step_an_id_reads_the_tree_and_an_answer_with_elements_ends_the_owed_picture():
    async def go():
        s = ActSession()
        s.tree = [el("e1", "input", "Search", "search", rect=FIELD)]
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        await d.run_tool("a", "tap", {"target": {"ref": "o2"}, "look": False})
        await call(d, "type_text", {"target": {"id": "search"}, "text": "milk", "screenshot": False})
        assert s.tree_reads() > before  # (PF1b M6: an id on a new screen is never answered from an old picture)
        fast(s)
        await d.run_tool("a", "look", {"screenshot": False})
        view = d.control.client("a")
        assert not view.picture_owed and view.picture_app is None and d._pictured(view) is None
        await finish(stop, task)
    run(go)


def test_an_owed_picture_ends_when_the_app_reads_fast():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        await d.run_tool("a", "tap", {"target": {"ref": "o2"}, "look": False})
        view = d.control.client("a")
        outer = daemon_module._OUTER_TOOL.set("tap")
        try:
            assert d._pictured(view) == SHOP
            fast(s)
            assert d._pictured(view) is None
        finally:
            daemon_module._OUTER_TOOL.reset(outer)
        await finish(stop, task)
    run(go)


# ---- Session.focused_field and focus_now against a runner's answers ----

def _runner(monkeypatch, active, rect=(20.0, 110.0, 350.0, 36.0), clear_error=None):
    monkeypatch.setattr(session_module.store, "load_state", lambda: {"runner_id": "runner"})
    phone = Recorder()
    original = phone.http

    async def http(method, path, payload=None, timeout=30.0):
        if path.endswith(("/element/active", "/rect", "/clear")):
            phone.requests.append((method, path, payload))
        if path.endswith("/element/active"):
            if isinstance(active, Exception):
                raise active
            return {"value": {"ELEMENT": active}}
        if path.endswith("/rect"):
            x, y, w, h = rect
            return {"value": {"x": x, "y": y, "width": w, "height": h}}
        if path.endswith("/clear"):
            if clear_error is not None:
                raise clear_error
            return {"value": None}
        return await original(method, path, payload, timeout)
    phone.http = http
    return phone


def _clears(phone) -> int:
    return sum(1 for r in phone.requests if r[1].endswith("/clear"))


def test_session_focused_field_proves_the_point_and_clears_only_when_asked(monkeypatch):
    phone = _runner(monkeypatch, "f0")
    s = Session(phone)
    asyncio.run(s.ensure())
    got = asyncio.run(s.focused_field((195.0, 128.0)))
    assert got == FieldFocus(True, (20.0, 110.0, 350.0, 36.0), cleared=False) and _clears(phone) == 0
    got = asyncio.run(s.focused_field((195.0, 128.0), clear=True))
    assert got.proven is True and got.cleared and _clears(phone) == 1
    got = asyncio.run(s.focused_field((195.0, 400.0), clear=True))  # (the frame doesn't hold the point)
    assert got.proven is False and got.rect == (20.0, 110.0, 350.0, 36.0) and _clears(phone) == 1
    got = asyncio.run(s.focused_field(None, clear=True))
    assert got.proven is True and got.cleared and _clears(phone) == 2
    assert asyncio.run(s.focus_now()) == "f0"


def test_session_focused_field_no_focus_is_false_and_an_error_is_cant_say(monkeypatch):
    phone = _runner(monkeypatch, DeviceError("WebDriverAgent: no such element: none has the focus"))
    s = Session(phone)
    asyncio.run(s.ensure())
    assert asyncio.run(s.focused_field(None, clear=True)) == FieldFocus(False) and _clears(phone) == 0
    assert asyncio.run(s.focus_now()) == ""
    phone = _runner(monkeypatch, DeviceError("WebDriverAgent: unknown error"))
    s = Session(phone)
    asyncio.run(s.ensure())
    assert asyncio.run(s.focused_field((1.0, 1.0))) == FieldFocus(None) and asyncio.run(s.focus_now()) is None


def test_session_focused_field_a_clear_that_fails_is_said(monkeypatch):
    phone = _runner(monkeypatch, "f0", clear_error=DeviceError("WebDriverAgent: invalid element state"))
    s = Session(phone)
    asyncio.run(s.ensure())
    got = asyncio.run(s.focused_field(None, clear=True))
    assert got.proven is True and not got.cleared


# ---- rules the mutation pass asked a test for ----

def test_back_by_the_pictures_control_dry_run_taps_nothing():
    async def go():
        s = ActSession()
        s.runner_text = [*LINES, ocr.Seen("< Back", (8.0, 60.0, 60.0, 22.0), 1.0)]
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        r = await d.run_tool("a", "back", {"dry_run": True})
        assert r["text"].startswith("Would tap the screen's back button:") and "tap" not in s.calls
        await finish(stop, task)
    run(go)


def test_the_slow_app_is_decided_once_for_an_action():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        view = d.control.client("a")
        token = daemon_module._PICTURED.set(SHOP)
        try:
            fast(s)  # (a read inside the action made the app fast: the action keeps its rules)
            assert d._pictured_now(view) == SHOP
            daemon_module._PICTURED.set("")
            assert d._pictured_now(view) is None
        finally:
            daemon_module._PICTURED.reset(token)
        await finish(stop, task)
    run(go)


def pill_picture(box, knob=True, block=None) -> "Image.Image":
    img = Image.new("RGB", (400, 800), WHITE)
    draw = ImageDraw.Draw(img)
    x, y, w, h = box
    draw.rounded_rectangle((x, y, x + w, y + h), radius=h / 2, fill=GREEN)
    if knob:
        draw.ellipse((x + w - h + 2, y + 2, x + w - 2, y + h - 2), fill=WHITE)
    if block is not None:
        draw.rectangle(block, fill=WHITE)
    return img


def test_a_knob_needs_green_beside_it_and_a_switch_has_a_switchs_size():
    # (a white disc at the end, but the rest of the capsule half white: an icon button, no switch)
    assert switchlook.pills(pill_picture((300, 235, 70, 31), block=(304, 245, 336, 256)), 250.0) == []
    assert len(switchlook.pills(pill_picture((300, 235, 70, 31)), 250.0)) == 1
    # (a knobbed capsule too big for a switch: a slider's or a large button's)
    assert switchlook.pills(pill_picture((250, 225, 100, 50)), 250.0) == []


def test_toggle_needs_the_pictures_text_to_tell_a_button_from_a_switch():
    async def go():
        s = ActSession()
        s.switch = True
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)

        async def none():
            return None
        d._picture_text_or_none = none
        taps = len(s.tap_points)
        got = await call(d, "toggle", {"target": {"x": 355, "y": 250}, "screenshot": False})
        assert got[0] == "not_actionable" and len(s.tap_points) == taps and s.tree_reads() == before + 1
        await finish(stop, task)
    run(go)


def test_a_switchs_state_is_said_only_when_both_readings_agree():
    seen = daemon_module.SwitchSeen(PILL, True, False, False, "the switch at (356, 251)", proven=False)
    assert "Look to check it" in seen.verdict(False) and "no longer" not in seen.verdict(False)
    seen = daemon_module.SwitchSeen(PILL, True, False, True, "the switch at (356, 251)", proven=False)
    assert "no longer shows green" in seen.verdict(False) and "Look to check it" in seen.verdict(True)
    assert "couldn't be read" in seen.verdict(None)
    seen = daemon_module.SwitchSeen(PILL, False, True, True, 'e1 switch "Groceries"', proven=True)
    assert seen.verdict(True) == 'Toggled e1 switch "Groceries": now true (read from the picture).'


# (2.1.0 round PF2d) each agent call 6 s after the one before, as far as the top's proof by sightings goes (conftest.paced)
pytestmark = pytest.mark.usefixtures("paced")
