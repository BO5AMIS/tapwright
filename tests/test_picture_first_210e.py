"""Tapwright 2.1.0, round PF3c: review PF3b's findings fixed by the lead's decisions. "Keyboard known down" needs both
witnesses (the picture read with no keys, and the runner's "no field has the focus"); one front question between the
focusing tap and the keys; the slow-app rules follow the app in front now; in the typed field's box only the lines holding
the typed text are the agent's own; the keyboard's top is measured in the picture and a tap on the focused field is never
"on the keyboard". The reviewer's runs Z1-Z9 as the fixed behaviour, and a test for each rule the mutation pass found
untested."""
import asyncio
import io

import pytest
from PIL import Image, ImageDraw

from fakes import el
from test_daemon import finish, make, started
from test_picture_first_210 import LINES, SHOP, fast, new
from test_picture_first_210c import FIELD, GREEN, KEYS, PILL, WHITE, ActSession, picture, picture_view
from test_picture_first_210d import call, failing_first_read, keys_up, missing_on, two_switches
from test_session import Recorder

from tapwright import daemon as daemon_module
from tapwright import ocr
from tapwright import session as session_module
from tapwright import veil as veillib
from tapwright.device import DeviceError
from tapwright.session import FRONT_APP, FRONT_OVER, Front, Session

OTHER = "com.example.notes"


def run(go):
    asyncio.run(go())


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(daemon_module, "BONUS_DELAY", 0.01)
    monkeypatch.setattr(daemon_module, "KEYS_SHOW_POLL", 0.02)
    monkeypatch.setattr(daemon_module, "KEYS_SHOW_WAIT", 0.1)
    monkeypatch.setattr(daemon_module, "SWITCH_SHOW_WAIT", 0.1)
    monkeypatch.setattr(daemon_module, "TOGGLE_POLL", 0.01)


# ---- decision 1: "known down" needs both witnesses ----

@pytest.mark.parametrize("replace", [False, True])
def test_keys_in_the_picture_are_known_up_whatever_the_runner_says(replace):
    """Mutation T16: the runner says no field has the focus, the picture shows keys: known up, so the field at the point
    must be proven after the tap (never typed as "the keyboard came with this tap")."""
    async def go():
        s = ActSession()
        keys_up(s)
        s.focus_before = ""  # (the runner: no focused element; the picture: keys)
        s.focus_proof = False
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"x": 195, "y": 128}, "text": "milk", "replace": replace,
                                          "screenshot": False})
        assert got[0] == "stale" and s.typed == [] and s.focus_asks == [((195.0, 128.0), replace)]
        assert "The tap at (195, 128) was made" in got[1]
        await finish(stop, task)
    run(go)


def test_known_down_with_replace_false_asks_the_frame_and_never_clears():
    """Mutation T22 (replace: false never clears), and decision 5's frame: the known-down path asks the focused field once,
    with clear only for replace."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"ref": "o1"}, "text": "milk", "replace": False, "screenshot": False})
        assert got[0] == "ok" and got[1].startswith("Typed 4 characters into the field at (195, 128)")
        assert s.focus_asks == [(None, False)] and s.typed == [("milk", False, False, None)]
        await picture_view(s, d)
        s.runner_text = list(LINES)
        got = await call(d, "type_text", {"target": {"ref": "o1"}, "text": "eggs", "screenshot": False})
        assert got[0] == "ok" and s.focus_asks[-1] == (None, True)
        await finish(stop, task)
    run(go)


def test_known_down_keys_before_needs_the_picture_read():
    async def go():
        s = ActSession()
        s.focus_before = ""
        d = make(s)
        stop, task = await started(d)
        assert await d._keys_before(list(LINES), None) is True
        assert await d._keys_before(None, None) is None  # (the runner's word alone)
        s.focus_before = "f1"
        assert await d._keys_before(None, None) is False and await d._keys_before(list(LINES), None) is False
        s.focus_before = None
        assert await d._keys_before(list(LINES), None) is None
        assert await d._keys_before([*LINES, *KEYS], 600.0) is False
        await finish(stop, task)
    run(go)


# ---- decision 2: one front question between the focusing tap and the keys ----

def opens(s, bundle, name, lines):
    plain = s.tap

    async def tap(*a, **k):
        done = await plain(*a, **k)
        s.app, s.front_now = (name, bundle), Front(FRONT_APP, bundle)
        s.runner_text = [LINES[0], *lines, *KEYS]
        return done
    s.tap = tap


@pytest.mark.parametrize("replace", [False, True])
def test_a_tap_that_opens_another_app_with_a_keyboard_types_nothing_and_clears_nothing(replace):
    """Run Z6: the tap at an o ref opens another app whose keyboard is up within the wait."""
    async def go():
        s = ActSession()
        s.field_at = None
        opens(s, "com.example.chat", "Chat", [ocr.Seen("To:", (20.0, 110.0, 40.0, 22.0), 1.0)])
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"ref": "o2"}, "text": "milk", "replace": replace, "look": False})
        assert got[0] == "stale" and "The tap was made; nothing was typed" in got[1] and "Shop (com.example.shop)" in got[1]
        assert s.typed == [] and s.focus_asks == []
        await finish(stop, task)
    run(go)


def test_personal_mode_a_tap_that_leaves_the_app_types_nothing_and_names_no_other_app():
    """Run Z6b: only the shop given; the calls after the tap are the keyboard's poll and the front question."""
    async def go():
        s = ActSession()
        s.field_at = None
        opens(s, "com.example.chat", "Chat", [ocr.Seen("Message", (20.0, 510.0, 80.0, 22.0), 1.0)])
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        token = daemon_module._GIVEN.set({SHOP: "Shop"})
        try:
            mark = len(s.calls)
            got = await call(d, "type_text", {"target": {"ref": "o2"}, "text": "milk", "submit": True, "look": False})
        finally:
            daemon_module._GIVEN.reset(token)
        assert got[0] == "stale" and got[1].startswith("Another app is in front now") and "chat" not in got[1].lower()
        calls = [c for c in s.calls[mark:] if isinstance(c, str)]
        after = calls[calls.index("tap") + 1:]
        assert "front" in after and "type_text" not in after and "focused_field" not in after and s.typed == []
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("front", [Front(FRONT_OVER, SHOP), None])
def test_a_system_sheet_over_the_app_after_the_tap_types_nothing(front):
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        plain = s.tap

        async def tap(*a, **k):
            done = await plain(*a, **k)
            s.front_now = front  # (a password sheet over the app, or no answer)
            return done
        s.tap = tap
        got = await call(d, "type_text", {"target": {"ref": "o1"}, "text": "milk", "screenshot": False})
        assert got[0] == "stale" and "nothing was typed" in got[1] and s.typed == [] and s.focus_asks == []
        await finish(stop, task)
    run(go)


def test_personal_mode_the_given_app_in_front_after_the_tap_is_typed_into():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        token = daemon_module._GIVEN.set({SHOP: "Shop"})
        try:
            got = await call(d, "type_text", {"target": {"ref": "o1"}, "text": "milk", "look": False})
        finally:
            daemon_module._GIVEN.reset(token)
        assert got[0] == "ok" and s.typed == [("milk", False, False, None)]
        await finish(stop, task)
    run(go)


# ---- decision 3: the slow-app rules follow the app in front now ----

def other_app(s, slow=False):
    s.app = ("Notes", OTHER)
    s.front_now = Front(FRONT_APP, OTHER)
    if slow:
        s.speed.note(OTHER, False, 520.0)
    else:
        fast(s, OTHER)
    s.tree = [el("e9", "button", "Back", "back", rect=(8.0, 50.0, 60.0, 40.0)),
              el("e1", "input", "Title", "title", rect=(20.0, 110.0, 350.0, 36.0)),
              el("e2", "switch", "Pinned", "pinned", rect=(330.0, 235.0, 51.0, 31.0), checked=False)]
    s.runner_text = [LINES[0], ocr.Seen("Title", (24.0, 116.0, 60.0, 22.0), 1.0),
                     ocr.Seen("Pinned", (24.0, 240.0, 96.0, 20.0), 1.0)]


def opening(s, slow=False):
    plain = s.launch

    async def launch(bundle_id, arguments=None):
        done = await plain(bundle_id, arguments)
        other_app(s, slow)
        return done
    s.launch = launch


def test_after_opening_a_fast_app_with_look_false_its_actions_follow_the_trees_rules():
    """Run Z8: the shop's picture is owed, the agent opened a fast app: back reads its tree and taps its Back, typing
    without a target finds its input (no "X is in front now, not X")."""
    async def go():
        s = ActSession()
        opening(s)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        await d.run_tool("a", "open_app", {"app": OTHER, "look": False})
        view = d.control.client("a")
        outer = daemon_module._OUTER_TOOL.set("tap")
        try:
            assert view.picture_owed and d._pictured(view) is None
        finally:
            daemon_module._OUTER_TOOL.reset(outer)
        before = s.tree_reads()
        got = await call(d, "back", {"look": False})
        assert "this screen was answered from its picture" not in got[1] and "back_point" in s.calls
        got = await call(d, "type_text", {"text": "hello", "look": False})
        assert got[0] == "ok" and got[1].startswith('Typed into e') and s.tree_reads() > before
        await finish(stop, task)
    run(go)


def test_after_opening_another_slow_app_with_look_false_its_own_picture_rules_apply():
    async def go():
        s = ActSession()
        opening(s, slow=True)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        await d.run_tool("a", "open_app", {"app": OTHER, "look": False})
        view = d.control.client("a")
        outer = daemon_module._OUTER_TOOL.set("tap")
        try:
            assert d._pictured(view) == OTHER
        finally:
            daemon_module._OUTER_TOOL.reset(outer)
        s.runner_text = [*s.runner_text, *KEYS]
        before = s.tree_reads()
        got = await call(d, "type_text", {"text": "hello", "look": False})
        assert got == ("ok", "Typed 5 characters into the field with the keyboard's focus (read from the picture).")
        assert s.tree_reads() == before
        await finish(stop, task)
    run(go)


def test_after_opening_an_app_never_read_the_tree_decides():
    async def go():
        s = ActSession()
        opening(s)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        await d.run_tool("a", "open_app", {"app": OTHER, "look": False})
        s.speed = session_module.AppSpeed()
        s.speed.note(SHOP, False, 520.0)  # (the shop still slow; the other app never read)
        view = d.control.client("a")
        outer = daemon_module._OUTER_TOOL.set("tap")
        try:
            assert d._pictured(view) is None
        finally:
            daemon_module._OUTER_TOOL.reset(outer)
        await finish(stop, task)
    run(go)


# ---- decision 4: in the typed field's box, only the typed text is the agent's own ----

def test_a_banners_line_inside_the_typed_fields_box_is_cut():
    """Run Z5: typing into the search field, a banner's title and its second line (over the field) appear with the typed
    text: the banner's lines are cut. (PF3d, the lead's decision 2: the group rule has the last word) the typed text,
    within APPEARED_NEAR of the banner's line, is cut with them; with only the banner's title far above it, it is listed."""
    async def go():
        s = ActSession()
        keys_up(s)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        view = d.control.client("a")
        typed = ocr.Seen("milk", (24.0, 116.0, 200.0, 22.0), 1.0)
        title = ocr.Seen("Bank", (30.0, 62.0, 60.0, 18.0), 1.0)
        body = ocr.Seen("Your code is 481 207", (30.0, 106.0, 250.0, 18.0), 1.0)
        listed = [title, LINES[1], typed, body, LINES[2], *KEYS]
        found = d._veil(listed, picture(None), view.picture, [], typed=[(FIELD, "milk")])
        assert found.signal and found.covers(title.rect) and found.covers(body.rect) and found.covers(typed.rect)
        # (a text view's frame: its box alone spares nothing, and the appeared-text rule still finds the banner)
        found = d._veil(listed, picture(None), view.picture, [], typed=[((0.0, 50.0, 400.0, 500.0), "milk")])
        assert found.signal and found.covers(title.rect) and found.covers(body.rect) and found.covers(typed.rect)
        # (the banner's title alone, 56 pt above the typed line: the typed text is the agent's own)
        found = d._veil([title, LINES[1], typed, LINES[2], *KEYS], picture(None), view.picture, [],
                        typed=[(FIELD, "milk")])
        assert found.signal and found.covers(title.rect) and not found.covers(typed.rect)
        await finish(stop, task)
    run(go)


def test_a_text_views_frame_lets_no_banner_line_into_the_answer():
    """Run Z5b: the focused field is a text view filling most of the screen; a banner comes as the text is typed."""
    async def go():
        s = ActSession()
        keys_up(s)
        s.focus_rect = (0.0, 50.0, 400.0, 500.0)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        title = ocr.Seen("Bank", (30.0, 62.0, 60.0, 18.0), 1.0)
        body = ocr.Seen("Your code is 481 207", (30.0, 84.0, 250.0, 18.0), 1.0)
        plain = s.type_text

        async def type_text(text, *a, **k):
            done = await plain(text, *a, **k)
            s.runner_text = [*s.runner_text, title, body]
            return done
        s.type_text = type_text
        r = await d.run_tool("a", "type_text", {"text": "milk", "screenshot": False})
        assert "481" not in r["text"] and '"Bank"' not in r["text"]
        assert daemon_module.VEIL_APPEARED in r["text"]  # (PF2d, review PF2c L13: the appeared lines' note)
        # (PF3d, the lead's decision 2) the typed text right below the banner's line is cut with its group, and the first
        # line says it was hidden, not missing (never "type again")
        assert '"milk"' not in r["text"]
        assert r["text"].startswith("Typed 4 characters into the field with the keyboard's focus, but lines of a "
                                    "notification or another layer came beside it"), r["text"]
        got = await call(d, "tap", {"target": {"text": "Your code is 481 207"}, "dry_run": True})
        assert got[0] == "not_found"
        await finish(stop, task)
    run(go)


def test_the_typing_line_rule_secure_bullets_long_text_and_the_box():
    line = ocr.Seen("••••••", (24.0, 116.0, 80.0, 22.0), 1.0)
    assert daemon_module.Daemon._typing_line(line, [(FIELD, "secret")])
    wrapped = ocr.Seen("…mber two", (24.0, 116.0, 120.0, 22.0), 1.0)
    assert daemon_module.Daemon._typing_line(wrapped, [(FIELD, "milk and bread number two")])
    assert not daemon_module.Daemon._typing_line(wrapped, [(FIELD, "milk")])
    far = ocr.Seen("milk", (24.0, 300.0, 60.0, 22.0), 1.0)  # (the typed words outside the box: no)
    assert not daemon_module.Daemon._typing_line(far, [(FIELD, "milk")])
    near = ocr.Seen("milk", (24.0, 100.0, 60.0, 8.0), 1.0)  # (centre within TYPED_PAD above the box)
    assert daemon_module.Daemon._typing_line(near, [(FIELD, "milk")])


def test_typing_into_another_app_explains_nothing_and_an_answer_forgets_the_typing():
    """Typed fields are per app, and the next answer (a tree's or a picture's) forgets them; at most four are kept."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        await d.run_tool("a", "type_text", {"target": {"ref": "o1"}, "text": "milk", "replace": False, "look": False})
        view = d.control.client("a")
        assert d._typed_now(view, SHOP) == [(FIELD, "milk", True)] and d._typed_now(view, OTHER) == []
        await picture_view(s, d)  # (a picture answer: forgotten, review PF3b O07)
        assert view.typed_in == []
        await d.run_tool("a", "type_text", {"target": {"ref": "o1"}, "text": "eggs", "replace": False, "look": False})
        assert view.typed_in
        fast(s)
        await d.run_tool("a", "look", {"screenshot": False})  # (a tree answer)
        assert view.typed_in == []
        for n in range(6):
            d._typed_into(view, FIELD, f"word{n}", SHOP)
        assert [t for _, t, *_ in view.typed_in] == ["word2", "word3", "word4", "word5"]
        await finish(stop, task)
    run(go)


def test_the_typed_text_at_the_top_is_found_by_a_text_touch_after_look_false():
    """Mutation V07: _veil_now passes the typing (a {text} touch, wait_for). The typed text shows below the tapped line's
    box (the touch explains nothing there), inside the focused field's frame."""
    async def go():
        s = ActSession()
        s.focus_rect, s.typed_shows = (20.0, 100.0, 350.0, 60.0), False
        plain = s.type_text

        async def type_text(text, *a, **k):
            done = await plain(text, *a, **k)
            s.runner_text = [*s.runner_text, ocr.Seen(text, (24.0, 150.0, 200.0, 18.0), 1.0)]
            return done
        s.type_text = type_text
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        await d.run_tool("a", "type_text", {"target": {"ref": "o1"}, "text": "milkshake", "replace": False,
                                            "look": False})
        got = await call(d, "tap", {"target": {"text": "milkshake"}, "dry_run": True})
        assert got[0] == "ok" and got[1].startswith("Would tap")
        await finish(stop, task)
    run(go)


def test_the_typed_text_inside_a_plate_is_still_shown():
    """Mutation V03 (the plate's region spares the typing): a faint plate where a banner starts, and the typed text in
    the field under it."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        view = d.control.client("a")
        img = Image.new("RGB", (400, 800), WHITE)
        ImageDraw.Draw(img).rounded_rectangle((8, 52, 392, 150), radius=20, fill=(238, 238, 240))
        out = io.BytesIO()
        img.save(out, "JPEG", quality=92)
        typed = ocr.Seen("milk", (24.0, 116.0, 200.0, 22.0), 1.0)
        found = d._veil([LINES[1], typed, LINES[2]], out.getvalue(), view.picture, [], typed=[(FIELD, "milk")])
        assert found.signal and not found.covers(typed.rect)
        assert veillib.mark(typed).digest not in [m.digest for m in found.by]  # (V08: never carried as the layer's)
        await finish(stop, task)
    run(go)


# ---- decision 5: the keyboard's top measured in the picture ----

COMPOSER = (20.0, 537.0, 350.0, 36.0)  # centre (195, 555); the keys' first row reads at y 600


class Composer(ActSession):
    def __init__(self):
        super().__init__()
        self.field_at = self.focus_rect = COMPOSER
        self.runner_text = [*LINES, ocr.Seen("Message", (24.0, 544.0, 120.0, 22.0), 1.0)]

    async def type_text(self, text, replace=False, submit=False, target=None, at=None, no_tap=False):
        self.typed_shows = False
        done = await super().type_text(text, replace, submit, target, at, no_tap)
        self.runner_text = [x for x in self.runner_text if x.text != "Message"]
        self.runner_text = [*self.runner_text, ocr.Seen(text, (24.0, 544.0, 60.0, 22.0), 1.0)]
        return done


def test_a_field_right_above_a_keyboard_without_a_bar_is_typed_into_and_its_text_counts():
    """Run Z1: the composer's centre 45 pt above the keys' first row; no suggestion bar."""
    async def go():
        s = Composer()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        got = await call(d, "type_text", {"target": {"text": "Message"}, "text": "milk", "replace": False,
                                          "screenshot": False})
        assert got[0] == "ok" and got[1].startswith("Typed 4 characters into the field at (84, 555)")
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"x": 195, "y": 555}, "text": "eggs", "replace": False,
                                          "screenshot": False})
        assert got[0] == "ok" and s.typed[-1] == ("eggs", False, False, None)
        await finish(stop, task)
    run(go)


def test_the_keyboards_top_is_its_row_without_a_bar_and_the_bar_with_one():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        keys = [*LINES, *KEYS]
        assert d._keys_cover(keys) == 600.0 - daemon_module.KEYS_ROW_PAD
        bar = ocr.Seen("milk", (150.0, 560.0, 60.0, 22.0), 1.0)
        assert d._keys_cover([*keys, bar]) == 600.0 - daemon_module.KEYS_BAR
        assert d._keys_cover([*keys, bar], (100.0, 550.0, 200.0, 40.0)) == 600.0 - daemon_module.KEYS_ROW_PAD
        assert d._keys_cover(list(LINES)) == float("inf")
        # (the check's lines: the bar's word left out, the field's own line kept)
        lines = d._typing_lines([*keys, bar], (100.0, 550.0, 200.0, 40.0))
        assert bar in lines and not any(k in lines for k in KEYS)
        assert bar not in d._typing_lines([*keys, bar])
        await finish(stop, task)
    run(go)


def test_a_point_just_above_a_keyboard_without_a_bar_is_tapped_and_on_its_keys_is_not():
    async def go():
        s = ActSession()
        keys_up(s)
        s.field_at = s.focus_rect = (20.0, 560.0, 350.0, 20.0)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        taps = len(s.tap_points)
        got = await call(d, "type_text", {"target": {"x": 200, "y": 585}, "text": "milk", "screenshot": False})
        assert got[0] == "not_actionable" and got[1].startswith("covered:") and len(s.tap_points) == taps
        s.focus_rect = FIELD  # (another field has the focus: the point isn't in it)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"x": 200, "y": 570}, "text": "milk", "replace": False,
                                          "screenshot": False})
        assert not got[1].startswith("covered:") and len(s.tap_points) == taps + 1
        await finish(stop, task)
    run(go)


# ---- low 6: a tap where a key may be ----

@pytest.mark.parametrize("replace", [False, True])
def test_a_field_focused_and_no_keys_read_never_taps_where_keys_can_be(replace):
    """Run Z3b: the runner says a field has the focus, the picture read missed the keys, the point is on a key."""
    async def go():
        s = ActSession()
        keys_up(s)
        s.field_at, s.focus_proof = None, False
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        failing_first_read(d, misses_keys=True)
        taps = len(s.tap_points)
        got = await call(d, "type_text", {"target": {"x": 80, "y": 670}, "text": "milk", "replace": replace,
                                          "screenshot": False})
        assert got[0] == "not_actionable" and "may be one of its keys" in got[1] and "Nothing was touched" in got[1]
        assert len(s.tap_points) == taps and s.typed == []
        await finish(stop, task)
    run(go)


def o_ref_then_keys(s, d, focus_before):
    """The o ref's check reads the text before the keyboard came (a step before brought it up); the keys show after."""
    s.runner_text = [*LINES, ocr.Seen("Add a note", (20.0, 640.0, 120.0, 24.0), 1.0)]
    s.field_at, s.focus_proof, s.focus_before = None, False, focus_before
    plain = d._o_ref_still

    async def still(*a, **k):
        got = await plain(*a, **k)
        s.runner_text = [*s.runner_text, *KEYS]
        return got
    d._o_ref_still = still


def test_the_o_refs_lines_without_keys_are_read_again_when_a_field_has_the_focus():
    """Run Z3: the handed-over lines show no keys, the runner says a field has the focus: read again, refused, no tap."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        o_ref_then_keys(s, d, "auto")
        r = await d.run_tool("a", "look", {"screenshot": False})
        ref = next(line.split()[0] for line in r["text"].splitlines() if "Add a note" in line)
        taps = len(s.tap_points)
        got = await call(d, "type_text", {"target": {"ref": ref}, "text": "milk", "screenshot": False})
        assert got[0] == "not_actionable" and got[1].startswith("covered:") and len(s.tap_points) == taps
        await finish(stop, task)
    run(go)


def test_the_o_refs_lines_are_used_only_while_fresh(monkeypatch):
    """Mutation T29: lines older than O_REF_FRESH are read again (here the new read shows the keys over the point)."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        o_ref_then_keys(s, d, "")
        r = await d.run_tool("a", "look", {"screenshot": False})
        ref = next(line.split()[0] for line in r["text"].splitlines() if "Add a note" in line)
        monkeypatch.setattr(daemon_module, "O_REF_FRESH", 0.0)
        taps = len(s.tap_points)
        got = await call(d, "type_text", {"target": {"ref": ref}, "text": "milk", "screenshot": False})
        assert got[0] == "not_actionable" and got[1].startswith("covered:") and len(s.tap_points) == taps
        await finish(stop, task)
    run(go)


# ---- low 7, 8: an app that turned fast ----

def test_turned_fast_toggle_by_a_rows_label_takes_the_rows_switch():
    """Run Z9: the same call before and after the app turned fast."""
    async def go():
        s = ActSession()
        s.switch = False
        s.tree = [el("e1", "switch", "Groceries", "groceries", rect=PILL, checked=False)]
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "toggle", {"target": {"ref": "o2"}, "dry_run": True})
        assert got == ("ok", 'Would toggle e1 switch "Groceries" at 356,250.')
        await picture_view(s, d)
        fast(s)
        got = await call(d, "toggle", {"target": {"ref": "o2"}, "dry_run": True})
        assert got == ("ok", 'Would toggle e1 switch "Groceries" at 356,250.')
        await finish(stop, task)
    run(go)


def test_a_fast_apps_point_on_a_label_is_no_toggle():
    """Mutation G17: the row rule holds only after a slow app's one read or on an app that turned fast; on a fast app the
    agent read as a tree, a point on a label is no switch."""
    async def go():
        s = ActSession()
        fast(s)
        s.tree = [el("e1", "switch", "Groceries", "groceries", rect=PILL, checked=False),
                  el("e2", "text", "Groceries", None, rect=(24.0, 240.0, 96.0, 20.0))]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        got = await call(d, "toggle", {"target": {"x": 72, "y": 250}, "dry_run": True})
        assert got[0] == "not_actionable" and "takes a toggle" in got[1]
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("tree, why", [
    ([el("e1", "switch", "Groceries", "groceries", rect=PILL, checked=False),
      el("e2", "switch", "Fruit", "fruit", rect=(330.0, 255.0, 51.0, 31.0), checked=False)], "two on the row"),
    ([el("e1", "switch", "Groceries", "groceries", rect=(330.0, 400.0, 51.0, 31.0), checked=False)], "past ROW_REACH")])
def test_the_row_rule_after_the_read_needs_one_switch_on_the_row(tree, why):
    """Mutations G15, G16."""
    async def go():
        s = ActSession()
        s.switch = False
        s.tree = tree
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "toggle", {"target": {"ref": "o2"}, "screenshot": False})
        assert got[0] == "not_actionable" and "tap" not in s.calls, why
        await finish(stop, task)
    run(go)


def test_turned_fast_type_text_and_scroll_by_an_o_ref_read_the_tree():
    """Low 8: the other two tools on an app that turned fast (toggle: test_picture_first_210c); one first line each."""
    async def go():
        s = ActSession()
        s.tree = [el("e1", "input", "Search", "search", rect=FIELD),
                  el("e2", "scroll", "", "list", rect=(0.0, 200.0, 400.0, 400.0))]
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        fast(s)
        r = await d.run_tool("a", "type_text", {"target": {"ref": "o1"}, "text": "milk", "screenshot": False})
        assert r["text"].splitlines()[0].startswith('Typed into e1 input "Search" id=search')
        assert s.tree_reads() > before and s.focus_asks == []
        s.speed = session_module.AppSpeed()
        s.speed.note(SHOP, False, 520.0)  # (slow again: a picture answer, then fast)
        await picture_view(s, d)
        fast(s)
        r = await d.run_tool("a", "scroll", {"target": {"ref": "o2"}, "direction": "down", "screenshot": False})
        assert r["text"].splitlines()[0] == "Scrolled e2 scroll id=list down."
        await finish(stop, task)
    run(go)


# ---- low 9: off to on claimed only with no green before ----

def test_off_to_on_is_claimed_only_where_no_green_showed_before():
    seen = daemon_module.SwitchSeen(PILL, True, True, True, 'e1 switch "Groceries"', proven=True)
    assert "now true" not in seen.verdict(True) and "showed green" in seen.verdict(True)
    seen = daemon_module.SwitchSeen(PILL, None, True, True, 'e1 switch "Groceries"', proven=True)
    assert "now true" not in seen.verdict(True) and "Look to check it" in seen.verdict(True)
    seen = daemon_module.SwitchSeen(PILL, False, True, True, 'e1 switch "Groceries"', proven=True)
    assert seen.verdict(True) == 'Toggled e1 switch "Groceries": now true (read from the picture).'


def test_a_switch_green_before_the_tap_and_the_tree_saying_off_is_never_said_turned_on():
    async def go():
        s = ActSession()
        s.switch = True  # (green in the picture)
        s.switch_flips = False  # (the tap does nothing)
        s.tree = [el("e1", "switch", "Groceries", "groceries", rect=PILL, checked=False)]  # (the tree's value: old)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)

        async def unsure(view, a):
            return None  # (the picture can't tell a button from the switch: the one read decides)
        d._toggle_by_picture = unsure
        got = await call(d, "toggle", {"target": {"x": 355, "y": 250}, "screenshot": False})
        assert got[0] == "ok" and "now true" not in got[1].splitlines()[0]
        await finish(stop, task)
    run(go)


def test_the_first_reading_after_the_one_read_must_show_the_new_state():
    """Mutation G19: the switch turns only after SWITCH_SHOW_WAIT: no "now true", whatever the settled picture shows."""
    async def go():
        s = ActSession()
        s.switch = False
        s.switch_flips = False
        s.tree = [el("e1", "switch", "Groceries", "groceries", rect=PILL, checked=False)]
        plain, read = s.tap, s.read_text

        async def tap(target, hold_ms=60):
            done = await plain(target, hold_ms)

            async def late():
                await asyncio.sleep(0.2)
                s.switch = True
            asyncio.get_running_loop().create_task(late())
            return done

        async def read_text(level="accurate"):
            await asyncio.sleep(0.3)
            return await read(level)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        s.tap, s.read_text = tap, read_text
        got = await call(d, "toggle", {"target": {"ref": "o2"}, "screenshot": False})
        first = got[1].splitlines()[0]
        assert got[0] == "ok" and "now true" not in first and "Look to check it" in first and s.switch is True
        await finish(stop, task)
    run(go)


# ---- low 11: words ----

def test_the_no_target_refusal_names_the_app_typed_into():
    async def go():
        s = ActSession()
        keys_up(s)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        s.front_now = Front(FRONT_APP, OTHER)
        got = await call(d, "type_text", {"text": "milk", "screenshot": False})
        assert got[0] == "stale" and got[1].startswith(f"{OTHER} is in front now, not Shop ({SHOP})")
        await finish(stop, task)
    run(go)


def test_a_clear_with_the_focus_unread_says_so_and_the_tap_is_said():
    async def go():
        s = ActSession()
        s.focus_any = None  # (after the tap the phone can't say which field has the focus)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"ref": "o1"}, "text": "milk", "screenshot": False})
        assert got[0] == "not_actionable" and "can't say which field" in got[1]
        assert "The tap at (195, 128) was made" in got[1] and s.typed == []
        s.runner_text = list(LINES)
        await picture_view(s, d)
        s.focus_any, s.clears = True, False
        got = await call(d, "type_text", {"target": {"ref": "o1"}, "text": "milk", "screenshot": False})
        assert "didn't clear" in got[1] and "The tap at (195, 128) was made" in got[1]
        s.runner_text, s.field_at = list(LINES), None
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"ref": "o1"}, "text": "milk", "screenshot": False})
        assert "no keyboard showed" in got[1] and "The tap was made" in got[1]
        await finish(stop, task)
    run(go)


def test_the_tapped_lines_box_is_the_typing_box_when_no_frame_is_known():
    """Mutation T30: replace false, the phone can't say the focused field's frame: the tapped line's box is the typing's."""
    async def go():
        s = ActSession()
        s.focus_any = None
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        await d.run_tool("a", "type_text", {"target": {"ref": "o1"}, "text": "milkshake", "replace": False,
                                            "look": False})
        view = d.control.client("a")
        assert d._typed_now(view, SHOP) == [(FIELD, "milkshake", True)]
        await finish(stop, task)
    run(go)


# ---- low 12: the run's `if` in one turn ----

def test_a_runs_if_asks_the_front_around_its_text_read():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        view = d.control.client("a")
        plain = s.read_text

        async def read_text(level="accurate"):
            seen = await plain(level)
            s.front_now = Front(FRONT_APP, OTHER)  # (another app came forward as it was read)
            return seen
        s.read_text = read_text
        outer = daemon_module._OUTER_TOOL.set("run")
        try:
            reads = s.tree_reads()
            await d._skipped(view, None, {"if": {"text": "Groceries"}})
            assert s.tree_reads() > reads  # (that read's words were never used: the tree's rules)
        finally:
            daemon_module._OUTER_TOOL.reset(outer)
        await finish(stop, task)
    run(go)


def test_a_runs_if_and_optional_decide_by_the_picture():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        view = d.control.client("a")
        outer, caller = daemon_module._OUTER_TOOL.set("run"), daemon_module._CALLER.set("a")
        try:
            reads = s.tree_reads()
            assert await d._skipped(view, None, {"if": {"text": "Checkout"}}) == 'if: "Checkout" isn\'t on screen'
            assert await d._skipped(view, None, {"if": {"text": "Groceries"}}) is None
            assert await d._skipped(view, None, {"if": {"text": "Groceries", "gone": True}}) == \
                'if: "Groceries" is on screen'
            assert await d._skipped(view, None, {"optional": True, "target": {"text": "Cart"}}) == \
                'optional: "Cart" isn\'t on screen'
            assert s.tree_reads() == reads
        finally:
            daemon_module._CALLER.reset(caller)
            daemon_module._OUTER_TOOL.reset(outer)
        await finish(stop, task)
    run(go)


def test_a_scroll_to_an_o_ref_as_a_target_drags_nothing():
    """(the guard removed from _scroll_to_picture: an o ref with `to: "target"` never reaches it)"""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "scroll", {"target": {"ref": "o2"}, "to": "target", "screenshot": False})
        assert s.scrolls == [], got
        await finish(stop, task)
    run(go)


# ---- the rules the mutation pass found untested ----

def test_no_target_the_check_leaves_the_keyboards_suggestion_out_of_before():
    """Mutation T10: the typed word already a suggestion before the keys is no line of the field."""
    async def go():
        s = ActSession()
        keys_up(s)
        s.runner_text = [*s.runner_text, ocr.Seen("milk", (150.0, 560.0, 60.0, 22.0), 1.0)]
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        r = await d.run_tool("a", "type_text", {"text": "milk", "replace": False, "screenshot": False})
        assert r["text"].splitlines()[0] == \
            "Typed 4 characters into the field with the keyboard's focus (read from the picture)."
        await finish(stop, task)
    run(go)


def by_id(s):
    s.typed_shows = False
    s.tree = [el("e1", "input", "Search", "search", rect=FIELD)]


def test_typing_by_an_id_after_submit_has_no_verdict():
    """Mutation T32."""
    async def go():
        s = ActSession()
        by_id(s)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"id": "search"}, "text": "milk", "submit": True,
                                          "screenshot": False})
        assert got[0] == "ok" and not got[1].startswith("Sent")
        await finish(stop, task)
    run(go)


def test_typing_by_an_id_where_the_picture_shows_the_text_already_has_no_verdict():
    """Mutation T33: no count could tell the new text from the old."""
    async def go():
        s = ActSession()
        by_id(s)
        s.runner_text = [*LINES, ocr.Seen("milk", (24.0, 400.0, 60.0, 22.0), 1.0)]
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"id": "search"}, "text": "milk", "screenshot": False})
        assert got[0] == "ok" and not got[1].startswith("Sent")
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("xs, point, why", [([330], (395, 250), "beyond the switch at the row's end"),
                                            ([290, 347], (344, 250), "two switches hold the point")])
def test_the_picture_takes_no_switch_the_point_doesnt_aim_at(xs, point, why):
    """Mutations G03, G07: the one normal read decides; nothing is tapped by the picture."""
    async def go():
        s = ActSession()
        s.switch = None
        s.tree = []
        two_switches(s, xs)
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        got = await call(d, "toggle", {"target": {"x": point[0], "y": point[1]}, "screenshot": False})
        assert got[0] == "not_actionable" and "tap" not in s.calls and s.tree_reads() == before + 1, why
        await finish(stop, task)
    run(go)


def rtl_switch(s):
    async def screen_picture(width=None):
        s._record("screen_picture")
        img = Image.new("RGB", (400, 800), WHITE)
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle((40, 235, 91, 266), radius=15, fill=GREEN)
        draw.ellipse((42, 237, 69, 264), fill=WHITE)
        out = io.BytesIO()
        img.save(out, "JPEG", quality=92)
        return out.getvalue()
    s.screen_picture = screen_picture


@pytest.mark.parametrize("x, taken", [(200, True), (20, False)])
def test_a_right_to_left_rows_switch_is_taken_by_its_label_only(x, taken):
    """Mutations G05, G06: the switch at the row's left end; the label to its right aims at it, a point before it not."""
    async def go():
        s = ActSession()
        s.switch = None
        s.tree = []
        s.runner_text = [*LINES[:2], ocr.Seen("Groceries", (250.0, 240.0, 96.0, 20.0), 1.0)]  # (the label at the right)
        rtl_switch(s)
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        got = await call(d, "toggle", {"target": {"x": x, "y": 250}, "look": False})
        if taken:
            assert got[0] == "ok" and got[1].startswith("Tapped the switch at (66, 251)") and s.tree_reads() == before
        else:
            assert got[0] == "not_actionable" and "tap" not in s.calls and s.tree_reads() == before + 1
        await finish(stop, task)
    run(go)


def test_scroll_to_a_text_index_picks_among_the_matches():
    """Mutation C05."""
    async def go():
        s = ActSession()
        s.runner_text = [*LINES, ocr.Seen("Groceries", (24.0, 400.0, 96.0, 20.0), 1.0)]
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "scroll", {"target": {"text": "Groceries", "index": 1}, "to": "target", "screenshot": False})
        assert got[1].splitlines()[0] == '"Groceries" is already on screen at (72, 410) (read from the picture).'
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("between", ["unsure", "shown"])
def test_wait_for_gone_needs_two_misses_in_a_row(between):
    """Mutations F02, F03: a read that can't tell, or that shows the text, between two misses starts the count again."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        missing_on(s, set(range(1, 200, 2)))  # (odd reads miss the line; even ones show it)
        if between == "unsure":
            plain = s.read_text
            n = [0]

            async def read_text(level="accurate"):
                n[0] += 1
                if n[0] % 2 == 0:
                    raise DeviceError("WebDriverAgent: the text read failed")
                return await plain(level)
            s.read_text = read_text
        got = await call(d, "wait_for", {"text": "Groceries", "gone": True, "timeout": 1, "look": False})
        assert got[0] == "timeout"
        await finish(stop, task)
    run(go)


def test_wait_for_a_read_with_a_note_decides_nothing():
    """Mutation F07."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)

        async def noted(*a, **k):
            return [LINES[0], LINES[1]], "the text was read in part"
        d._screen_text = noted
        got = await call(d, "wait_for", {"text": "Groceries", "gone": True, "timeout": 1, "look": False})
        assert got[0] == "timeout" and "isn't known" in got[1]
        await finish(stop, task)
    run(go)


def test_wait_for_never_matches_a_layers_line():
    """Mutation F09: a notification's words are no answer to wait_for."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        s.runner_text = [*s.runner_text, ocr.Seen("Your order shipped", (30.0, 62.0, 200.0, 18.0), 1.0)]
        d._veil_now = lambda lines, seen: veillib.Veil(None, "witness")
        got = await call(d, "wait_for", {"text": "order shipped", "timeout": 1, "look": False})
        assert got[0] == "timeout" and "isn't known" in got[1]
        await finish(stop, task)
    run(go)


def test_an_actions_answer_with_elements_ends_the_owed_picture():
    """Mutation O05."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        await d.run_tool("a", "tap", {"target": {"ref": "o2"}, "look": False})
        view = d.control.client("a")
        assert view.picture_owed
        fast(s)
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 500}, "screenshot": False})
        assert not view.picture_owed and view.picture_app is None
        await finish(stop, task)
    run(go)


def test_a_picture_answer_pays_what_was_owed():
    """Mutation O06."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        await d.run_tool("a", "tap", {"target": {"ref": "o2"}, "look": False})
        view = d.control.client("a")
        assert view.picture_owed
        await d.run_tool("a", "look", {"screenshot": False})
        assert not view.picture_owed
        await finish(stop, task)
    run(go)


def test_the_slow_app_decided_by_act_holds_through_the_handler():
    """Mutation O09: act's one decision (_PICTURED) is the handler's, though the app turned fast in between."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        plain = d._settle_pending

        async def settle(*a, **k):
            fast(s)  # (a read between act's decision and the handler made the app fast)
            return await plain(*a, **k)
        d._settle_pending = settle
        got = await call(d, "type_text", {"target": {"x": 195, "y": 128}, "text": "milk", "look": False})
        assert got == ("ok", "Typed 4 characters into the field at (195, 128) (read from the picture).")
        await finish(stop, task)
    run(go)


def test_the_owed_picture_is_put_back_when_neither_answer_comes():
    """Mutation O10: the probe's tree read was cut, and the picture answer failed: what was owed stays owed."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        await d.run_tool("a", "type_text", {"target": {"ref": "o1"}, "text": "milkshake", "replace": False,
                                            "look": False})
        view = d.control.client("a")
        assert view.picture_owed and view.typed_in
        new(s)
        s.probe_tier = "root"

        async def picture_after(view, result, notes, tail, probed=False):
            if not probed:
                return "probe"
            raise RuntimeError("the text read failed")
        d._picture_after = picture_after
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 500}, "screenshot": False})
        assert "couldn't look afterwards" in r["text"]
        assert view.picture_owed and view.picture_app == SHOP and view.typed_in
        await finish(stop, task)
    run(go)


# ---- Session.focused_field: what proves nothing ----

def _runner(monkeypatch, rect_answer):
    monkeypatch.setattr(session_module.store, "load_state", lambda: {"runner_id": "runner"})
    phone = Recorder()
    original = phone.http

    async def http(method, path, payload=None, timeout=30.0):
        if path.endswith("/element/active"):
            return {"value": {"ELEMENT": "f0"}}
        if path.endswith("/rect"):
            if isinstance(rect_answer, Exception):
                raise rect_answer
            return {"value": rect_answer}
        if path.endswith("/clear"):
            return {"value": None}
        return await original(method, path, payload, timeout)
    phone.http = http
    return phone


@pytest.mark.parametrize("rect_answer, why", [
    (DeviceError("WebDriverAgent: unknown error"), "no frame (S05)"),
    (DeviceError("WebDriverAgent: stale element reference"), "the element went stale (S08)"),
    ({"x": 20, "y": 110, "width": 350}, "a frame missing a number (S09)")])
def test_session_focused_field_at_a_point_proves_nothing_without_a_frame(monkeypatch, rect_answer, why):
    s = Session(_runner(monkeypatch, rect_answer))
    asyncio.run(s.ensure())
    got = asyncio.run(s.focused_field((195.0, 128.0), clear=True))
    assert got.proven is None and not got.cleared, why


def test_a_point_in_the_focused_field_is_never_the_keyboards_even_beside_the_bars_words():
    """Decision 5: the focused field sits in the bar's band beside a suggestion: a point inside its frame is the field's."""
    async def go():
        s = ActSession()
        keys_up(s)
        s.runner_text = [*s.runner_text, ocr.Seen("milk", (300.0, 570.0, 60.0, 20.0), 1.0)]  # (the bar's word)
        s.field_at = s.focus_rect = (20.0, 548.0, 200.0, 30.0)
        s.typed_shows = False
        plain = s.type_text

        async def type_text(text, *a, **k):
            done = await plain(text, *a, **k)
            s.runner_text = [*s.runner_text, ocr.Seen(text, (30.0, 553.0, 60.0, 20.0), 1.0)]  # (in the field, in the band)
            return done
        s.type_text = type_text
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"x": 100, "y": 563}, "text": "eggs", "replace": False,
                                          "screenshot": False})
        assert got[0] == "ok" and s.typed[-1] == ("eggs", False, False, None)
        assert got[1].startswith("Typed 4 characters into the field at (100, 563)")  # (its own line counts)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"x": 330, "y": 580}, "text": "eggs", "screenshot": False})
        assert got[0] == "not_actionable" and got[1].startswith("covered:")  # (the bar's word itself)
        await finish(stop, task)
    run(go)


def test_an_actions_tree_answer_forgets_the_typing():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        await d.run_tool("a", "type_text", {"target": {"ref": "o1"}, "text": "milk", "replace": False, "look": False})
        view = d.control.client("a")
        assert view.typed_in
        fast(s)
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 500}, "screenshot": False})
        assert view.typed_in == []
        await finish(stop, task)
    run(go)


def test_personal_mode_types_only_into_a_given_app_after_the_tap():
    """Decision 2: the app in front after the tap must be a given one (the gate's word is the touch's; this is the keys')."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        view = d.control.client("a")
        token = daemon_module._GIVEN.set({OTHER: "Notes"})
        try:
            with pytest.raises(daemon_module.Refused) as e:
                await d._front_after_tap(SHOP, "Shop (com.example.shop)", "(195, 128)")
        finally:
            daemon_module._GIVEN.reset(token)
        assert e.value.code == "stale" and "nothing was typed" in str(e.value)
        await d._front_after_tap(SHOP, "Shop (com.example.shop)", "(195, 128)")  # (no personal mode: the shop in front)
        assert view is not None
        await finish(stop, task)
    run(go)


def test_a_whole_row_switch_is_judged_at_its_control():
    """Mutation G20: a switch element as wide as its row: its state is read on a switch's track at the control."""
    async def go():
        s = ActSession()
        s.switch = False
        s.tree = [el("e1", "switch", "Groceries", "groceries", rect=(16.0, 235.0, 368.0, 31.0), checked=False)]
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "toggle", {"target": {"ref": "o2"}, "screenshot": False})
        assert got[0] == "ok" and got[1].splitlines()[0].endswith("now true (read from the picture).") and s.switch is True
        await finish(stop, task)
    run(go)


# (2.1.0 round PF2d) each agent call 6 s after the one before, as far as the top's proof by sightings goes (conftest.paced)
pytestmark = pytest.mark.usefixtures("paced")
