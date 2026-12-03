"""Tapwright 2.1.1: findings from real use of 2.1.0 (2026-11-30 to 2026-12-03)."""
import asyncio

import pytest

from fakes import FrameFeeder
from test_daemon import finish, make, started
from test_picture_first_210 import LINES, PictureSession

from tapwright import daemon as daemon_module
from tapwright import ocr
from tapwright import stream as stream_module

# (below the top band: lines there show only once proven the app's own)
SEARCH = [LINES[0], ocr.Seen("Recent searches", (20.0, 300.0, 200.0, 24.0), 1.0),
          ocr.Seen("Fresh bread", (20.0, 350.0, 120.0, 20.0), 1.0)]


def run(go):
    asyncio.run(go())


@pytest.fixture
def quick_bonus(monkeypatch):
    monkeypatch.setattr(daemon_module, "BONUS_DELAY", 0.01)


# ---- 1: a picture answer, and a touch's "what changed", never from frames from before the touch ----

def test_a_touch_on_a_picture_view_reads_the_runners_picture_when_the_stream_shows_no_change(quick_bonus):
    """Phone 2026-12-03 (a shopping app, picture answers): a tap that opened its search screen answered "No visible
    change": the stream's frames after the touch were all alike the one before it (it had stalled), and the no-change
    shortcut kept the old picture answer's o refs. The answer must come from the runner's own picture after the touch."""
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        feeder = FrameFeeder(d.hub).start(then=b"A")  # the stream shows the old screen throughout
        await asyncio.sleep(0.05)
        await d.run_tool("a", "look", {"screenshot": False})
        await d.run_tool("a", "look", {"screenshot": False})
        tap = s.tap

        async def opens_search(*a, **kw):
            said = await tap(*a, **kw)
            s.runner_text = list(SEARCH)  # the phone's own picture shows the search screen
            return said
        s.tap = opens_search
        reads = s.calls.count("read_text")
        r = await d.run_tool("a", "tap", {"target": {"ref": "o1"}, "screenshot": False})
        assert "No visible change" not in r["text"], r["text"]
        assert "Recent searches" in r["text"] and s.calls.count("read_text") > reads
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_a_stall_after_a_touch_makes_the_settle_cant_tell_on_a_tree_view():
    """A fast app (elements): the frames after the touch came after a stream stall (a late burst of pictures queued
    during it): "No visible change" is not said from them; the answer reads the tree."""
    from fakes import DescribingSession, button

    async def go():
        s = DescribingSession()
        s.tree = [button("e1", "Search", "search")]
        d = make(s)
        stop, task = await started(d)
        feeder = FrameFeeder(d.hub).start(then=b"A")
        await asyncio.sleep(0.05)
        await d.run_tool("a", "look", {"screenshot": False})
        tap = s.tap

        async def stalls(*a, **kw):
            said = await tap(*a, **kw)
            d.hub.stalled()  # (the pump's "no frame for 5 s" right after the touch)
            s.tree = [button("e1", "Search", "search"), button("e2", "Cancel", "cancel")]
            return said
        s.tap = stalls
        r = await d.run_tool("a", "tap", {"target": {"id": "search"}, "screenshot": False})
        assert "No visible change" not in r["text"] and "Cancel" in r["text"], r["text"]
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_the_hub_marks_a_silence_inside_a_connection_as_a_stall_but_not_a_new_connections_first_frame():
    clock = [100.0]
    hub = stream_module.FrameHub(mono=lambda: clock[0])
    for _ in range(5):
        hub.publish(b"A")
        clock[0] += 0.04
    assert hub.stalled_at is None and not hub.stalled_since(0.0)
    clock[0] += 2.0
    hub.publish(b"A")  # (a frame after a 2 s silence: it may be a late one)
    assert hub.stalled_at == clock[0] and hub.stalled_since(clock[0] - 0.5)
    assert not hub.stalled_since(clock[0] + 0.01)
    clock[0] += 5.0
    hub.opened()
    hub.publish(b"A")  # (a new connection's first frame is fresh)
    assert hub.stalled_at == clock[0] - 5.0
    hub.stalled()  # (the pump's timeout)
    assert hub.stalled_since(clock[0])


def test_an_answers_picture_is_never_a_frame_from_before_the_touch():
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        feeder = FrameFeeder(d.hub).start(then=b"A")
        await asyncio.sleep(0.05)
        latest = d.hub.latest
        assert d._after_touch(latest)
        d._touch_mono = d.hub.mono() + 0.001
        assert not d._after_touch(latest)  # (it came before the touch)
        await asyncio.sleep(0.03)
        assert d._after_touch(d.hub.latest)
        d.hub.stalled()
        assert not d._after_touch(d.hub.latest)  # (frames after a stall since the touch: the phone's own picture)
        assert await d._newest_frame() is None
        d._touch_mono = d.hub.mono() - 3.0
        d.hub.stalled(at=d.hub.mono() - 2.0)  # (a stall since the touch, its late frames long past)
        await asyncio.sleep(0.03)
        assert d._after_touch(d.hub.latest)  # (the stream's own pace after it is live again)
        await feeder.stop()
        await finish(stop, task)
    run(go)


# ---- 2: a tab-bar item is touched at its icon ----

def _el(ref, role, rect, label="Content", type_="Button"):
    from tapwright import ui
    return ui.Element(ref, role, label, rect=rect, actions=("tap",), type=type_)


def test_an_element_touch_on_a_tab_bar_item_aims_at_its_icon_not_its_centre():
    """Phone 2026-11-30: a video app's bottom tab (frame y 843-918 on a 932 pt screen) ignored taps at its centre (y 880)
    and at its label (y 887); a tap at the icon (y 852-862) worked. A second app's Profile tab the same."""
    from tapwright import session as session_module
    from tapwright import ui
    s = session_module.Session(object())
    s.screen = (430.0, 932.0)
    tab = _el("e1", "tab", (90.0, 843.0, 78.0, 75.0))
    bottom = _el("e2", "button", (300.0, 843.0, 78.0, 75.0))  # (no TabBar in the tree: it reaches the strip)
    middle = _el("e3", "button", (20.0, 400.0, 200.0, 44.0))
    tall = _el("e4", "scroll", (0.0, 100.0, 430.0, 832.0), "List", "ScrollView")
    s.items = [tab, bottom, middle, tall]
    x, y, _ = s._target(ui.Target(ref="e1"))
    assert (x, y) == (129.0, 843.0 + 75.0 * 0.25) and 852 <= y <= 862
    assert s._target(ui.Target(ref="e2"))[:2] == (339.0, 861.75)
    assert s._target(ui.Target(ref="e3"))[:2] == middle.center
    assert s._target(ui.Target(ref="e4"))[:2] == tall.center
    short = _el("e5", "tab", (0.0, 834.0, 86.0, 49.0))  # (a classic 49 pt item above the strip: still its icon)
    assert ui.touch_point(short, s.screen) == (43.0, 834.0 + 49.0 * 0.25)
    big = _el("e6", "tab", (0.0, 800.0, 86.0, 132.0))
    assert ui.touch_point(big, s.screen)[1] == 800.0 + ui.TAB_AIM_MAX


# ---- 3: a dead touch link after a reconnect, hidden by a moving screen ----

def test_after_a_reconnect_the_touch_connection_is_opened_anew_and_its_first_miss_opens_it_again():
    """Phone 2026-12-02: after the cable was reseated every tap was acknowledged and did nothing. A reconnect closes the
    touch connection; the new one proves itself: its first touch aimed at something that changes nothing opens it again."""
    from test_hands import H, W, make as make_hands

    async def go():
        hands, wire, phone = make_hands()
        await hands.tap(W / 2, H / 2)
        assert await hands.judged(True, "row") is None and wire.opened == 1  # it landed before the line dropped
        await hands.reconnected()
        assert wire.closed == 1 and hands.suspect
        await hands.tap(W / 2, H / 2)  # (a new connection)
        assert wire.opened == 2
        assert await hands.judged(False, "a point", point=True) is None  # (a point the agent chose proves nothing)
        assert await hands.judged(False, "tab") == "reopened" and wire.closed == 2 and not hands.suspect
        assert any("after a reconnect" in line for line in phone.lines)
        await hands.tap(W / 2, H / 2)
        for n in range(hands_module.DOUBT_AFTER - 1):  # (the connection opened for it is judged the usual way)
            assert await hands.judged(False, f"k{n}") is None
        await hands.reconnected()
        await hands.tap(W / 2, H / 2)
        assert await hands.judged(True, "row") is None and not hands.suspect  # it lands: proven, no doubt left
        assert await hands.judged(False, "other") is None
    from tapwright import hands as hands_module
    asyncio.run(go())


def test_the_daemon_tells_the_hands_of_every_connect():
    from fakes import DescribingSession

    class Hands:
        def __init__(self):
            self.told = 0

        async def reconnected(self):
            self.told += 1

    async def go():
        s = DescribingSession()
        s.hands = Hands()
        d = make(s)
        await d._connect()
        await d._connect()
        assert s.hands.told == 2
    run(go)


def _frame_jpeg(box_grey: int, rest_grey: int) -> bytes:
    """A 430x932 picture (1 px per pt): grey `rest_grey`, with the box (100, 800)-(200, 900) in `box_grey`."""
    import io
    from PIL import Image
    img = Image.new("RGB", (430, 932), (rest_grey,) * 3)
    img.paste((box_grey,) * 3, (100, 800, 200, 900))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=90)
    return out.getvalue()


def test_an_element_tap_is_judged_by_its_own_box_not_by_a_screen_that_changes_elsewhere():
    """Phone 2026-12-02: on a map with a ticking timer every frame changed, so a tap that did nothing was taken as one
    that landed, and a dead touch connection was never doubted. The verdict looks at the target's own box."""
    from test_hands_doubt_200 import Judge

    async def go():
        s = PictureSession()
        s.screen = (430.0, 932.0)
        d = make(s)
        stop, task = await started(d)
        s.screen = (430.0, 932.0)  # (as the connect left it: the frames' size in points)
        judge = d.session.hands = Judge()
        d.session.hands_at = 11.0
        rect = (100.0, 800.0, 100.0, 100.0)
        from fakes import button
        s.items = [button("e1", "Tab", "tab", rect=rect)]  # (the list the touch was aimed with)
        before = d.hub.publish(_frame_jpeg(80, 200))
        d._touch_mono = d.hub.mono()
        for grey in (150, 100, 50):  # the rest of the screen ticks; the touched box stays
            d.hub.publish(_frame_jpeg(80, grey))
        row = daemon_module.ui.Target(id="tab")
        moving = daemon_module.Settled(0.4, True, False, True)  # (the screen changed, then stood a moment)
        played = (d.session.hands_at, None)
        assert d._own_box_changed(before, rect) is False
        await d._judge_hands("tap", 10.0, moving, row, played, since=before)
        assert judge.heard == [(False, ("tap", "id", "tab", 0))]  # a miss, though the screen changed
        judge.heard.clear()
        d.hub.publish(_frame_jpeg(230, 50))  # the box itself changed (a highlight, the next screen)
        assert d._own_box_changed(before, rect) is True
        await d._judge_hands("tap", 10.0, moving, row, played, since=before)
        assert judge.heard == [(True, ("tap", "id", "tab", 0))]
        judge.heard.clear()
        d.hub.stalled()  # (frames after a stall since the touch tell nothing: as before 2.1.1)
        assert d._own_box_changed(before, rect) is None
        await finish(stop, task)
    run(go)


# ---- 4: `alert` under a timer's pill ----

def test_alert_under_a_system_pill_answers_at_once_and_never_asks_the_alert_route():
    """Phone 2026-11-30: `alert {"action": "text"}` while a ringing timer's pill was up took 35 s and dropped the
    connection. The hit test at the status bar's clock gives the pill's frame: no alert route is asked."""
    from fakes import DescribingSession
    from tapwright.control import Refused

    async def go():
        s = DescribingSession()
        s.screen = (430.0, 932.0)
        d = make(s)
        stop, task = await started(d)
        s.clock_said = ("over", [120.0, 11.0, 190.0, 37.0])  # (a timer's pill at the top)
        for action in ("text", "accept", "dismiss"):
            with pytest.raises(Refused) as e:
                await d.run_tool("a", "alert", {"action": action})
            assert e.value.code == "not_found" and "pill" in str(e.value) and "at (120, 11), 190 x 37 pt" in str(e.value)
        assert "alert" not in s.calls
        s.clock_said = ("over", [0.0, 0.0, 430.0, 932.0])  # (a whole screen: an alert's dimming may be it)
        await d.run_tool("a", "alert", {"action": "text"})
        s.clock_said = None
        await d.run_tool("a", "alert", {"action": "text"})
        assert s.calls.count("alert") == 2
        await finish(stop, task)
    run(go)


def test_the_alert_route_is_bounded_and_asked_once():
    from tapwright import session as session_module
    from tapwright.device import Unanswered

    async def go():
        s = session_module.Session(object())
        asked = []

        async def call(method, path, payload=None, timeout=30, again=None, once=False):
            asked.append((method, path.split("/")[-1], timeout, again, once))
            raise Unanswered("the phone didn't answer")
        s._call = call

        async def touching(*a, **k):
            return None
        s._touching = touching
        for action in ("text", "accept"):
            with pytest.raises(Unanswered) as e:
                await s.alert(action)
            assert "within 5 s" in str(e.value)
        assert asked == [("GET", "text", session_module.ALERT_WAIT, None, True),
                         ("POST", "accept", session_module.ALERT_WAIT, False, False)]
        assert session_module.ALERT_WAIT <= 5.0
    asyncio.run(go())


# ---- 5: `toggle` reads the row's own state ----

def test_a_switch_whose_value_says_its_state_in_words_reads_so():
    from tapwright import ui
    xml = ('<AppiumAUT><XCUIElementTypeApplication type="XCUIElementTypeApplication" name="A" label="A" '
           'bundleId="com.example.a" x="0" y="0" width="400" height="800" visible="true">'
           '<XCUIElementTypeSwitch type="XCUIElementTypeSwitch" name="ai" label="Label" value="{v}" enabled="true" '
           'visible="true" x="300" y="100" width="60" height="30"/></XCUIElementTypeApplication></AppiumAUT>')
    for value, state in (("1", True), ("0", False), ("Checked", True), ("On", True), ("Off", False), ("", False)):
        tree = ui.read(xml.format(v=value), (400.0, 800.0))
        switch = next(e for e in tree.items if e.role == "switch")
        assert switch.checked is state, value
    assert ui.state_words("Made with AI, Checked") is True and ui.state_words("Not checked") is False
    assert ui.state_words("Checkout") is None and ui.state_words("Online") is None


def test_a_toggle_whose_row_says_checked_while_its_value_says_off_says_so_instead_of_off():
    """Phone 2026-12-02 (a photo app's AI-label switch): toggle answered checked=false while the row's label said
    "Checked" and the screenshot showed it on. The answer must not report off then."""
    from test_daemon import looked
    from tapwright import ui

    async def go():
        d = make()
        stop, task = await started(d)
        off = ui.Element("e1", "switch", "AI label", value="0", rect=(300, 100, 60, 30), checked=False,
                         actions=("toggle",), type="Switch")
        row = ui.Element("e2", "cell", "AI label, Checked", rect=(0, 90, 400, 50), actions=("tap",), type="Cell")
        await looked(d, [row, off])
        d.session.tree = [row, off]  # (its value never moved; the row's words say on)
        r = await d.run_tool("a", "toggle", {"target": {"ref": "e1"}})
        first = r["text"].splitlines()[0]
        assert "still checked=false" not in first and "its row says on" in first and "Look to check it." in first
        r = await d.run_tool("a", "toggle", {"target": {"ref": "e1"}, "value": True})  # (not refused: the row says on)
        assert "its row says on" in r["text"].splitlines()[0]
        badge = ui.Element("e3", "other", "1", value="1", rect=(250, 105, 20, 20), type="StaticText")  # (a count)
        assert daemon_module.Daemon._switch_doubt([badge, off], off) is None
        await finish(stop, task)
    run(go)


def test_a_toggle_whose_switch_shows_green_while_its_value_says_off_says_so():
    import io
    from PIL import Image
    from test_daemon import looked
    from tapwright import ui

    def picture(green: bool) -> bytes:
        img = Image.new("RGB", (400, 800), (255, 255, 255))
        if green:
            img.paste((52, 199, 89), (300, 100, 360, 130))  # the switch's track, green
        out = io.BytesIO()
        img.save(out, "JPEG", quality=95)
        return out.getvalue()

    async def go():
        d = make()
        stop, task = await started(d)
        off = ui.Element("e1", "switch", "AI label", value="0", rect=(300, 100, 60, 30), checked=False,
                         actions=("toggle",), type="Switch")
        await looked(d, [off])
        feeder = FrameFeeder(d.hub).change_on_touch(d.session, picture(True))
        feeder.start(then=picture(False))
        await asyncio.sleep(0.05)
        r = await d.run_tool("a", "toggle", {"target": {"ref": "e1"}})
        first = r["text"].splitlines()[0]
        assert "the picture shows it on (green)" in first and "still checked=false" not in first, first
        await feeder.stop()
        await finish(stop, task)
    run(go)


# ---- 6: a target's key at the top level ----

def test_a_targets_key_at_the_top_level_is_refused_with_where_it_goes(monkeypatch):
    """Phone 2026-11-30 (another app's test run): `tap {"text": ...}` was refused only as a missing target."""
    from tapwright import client, mcp_server, params
    from tapwright.control import Refused
    monkeypatch.setattr(client, "call", lambda *a, **k: pytest.fail("the daemon must not be called"))
    out = asyncio.run(mcp_server.server.call_tool("tap", {"text": "secret-cart"}))
    text = out.content[0].text
    assert out.is_error and text.startswith("Error bad_params: tap takes text inside target, not beside it")
    assert '{"target": {"text": …}}' in text and "secret-cart" not in text
    out = asyncio.run(mcp_server.server.call_tool("long_press", {"target": {"ref": "e1"}, "label": "Row"}))
    assert "long_press takes label inside target" in out.content[0].text
    out = asyncio.run(mcp_server.server.call_tool("toggle", {"x": 10, "y": 20}))
    assert "toggle takes x and y inside target" in out.content[0].text and '{"x": …, "y": …}' in out.content[0].text
    for tool, args in (("tap", {"id": "cart"}), ("scroll", {"ref": "e2", "direction": "down"})):
        with pytest.raises(Refused) as e:
            params.check(tool, args)  # (the daemon's own check: a call that didn't come through the MCP server)
        assert e.value.code == "bad_params" and "inside target" in str(e.value)
    assert params.misplaced("type_text", {"text": "hello", "target": {"ref": "e1"}}) is None  # (its own text)
    assert "label inside target" in params.misplaced("type_text", {"text": "hi", "label": "Name"})
    assert params.misplaced("swipe", {"x": 1}) is None and params.misplaced("wait_for", {"text": "Done"}) is None


# ---- 7: a swipe right after the keyboard went down ----

def test_a_swipe_right_after_an_action_took_the_keyboard_down_waits_for_it_to_go():
    """Phone 2026-11-30 (another app's test run): a swipe right after "Hide keyboard" landed on a row while the list
    moved down, and opened it."""
    import time
    from fakes import button
    from test_daemon import looked

    async def go():
        d = make()
        stop, task = await started(d)
        s = d.session
        s.last_keyboard = True
        await looked(d, [button("e1", "Hide keyboard", "hide")])
        assert d.control.client("a").read_keyboard
        tap = s.tap

        async def hides(*a, **k):
            said = await tap(*a, **k)
            s.last_keyboard = False  # (the keyboard goes down with this tap)
            return said
        s.tap = hides
        await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "screenshot": False})
        assert d._keys_gone_at is not None
        feeder = FrameFeeder(d.hub).start(churn=True)  # (the list still moves as the keyboard goes)
        sent = []
        swipe = s.swipe

        async def swiped(*a, **k):
            sent.append(time.monotonic())
            return await swipe(*a, **k)
        s.swipe = swiped
        gone = d._keys_gone_at
        await d.run_tool("a", "swipe", {"x0": 300, "y0": 400, "x1": 60, "y1": 400, "screenshot": False})
        assert sent and sent[0] - gone >= daemon_module.KEYS_GONE_WAIT - 0.05 and d._keys_gone_at is None
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_the_wait_for_the_keyboard_to_go_is_bounded_and_ends_once_the_screen_stands():
    import time

    async def go():
        d = make()
        stop, task = await started(d)
        began = time.monotonic()
        await d._keys_gone_wait()
        assert time.monotonic() - began < 0.05  # (nothing went down: no wait)
        feeder = FrameFeeder(d.hub).start(churn=True)
        d._keys_gone_at = time.monotonic()
        began = time.monotonic()
        await d._keys_gone_wait()
        took = time.monotonic() - began
        assert daemon_module.KEYS_GONE_WAIT - 0.05 <= took <= daemon_module.KEYS_GONE_WAIT + 0.3, took  # (bounded)
        await feeder.stop()
        feeder = FrameFeeder(d.hub).start(then=b"A")
        await asyncio.sleep(0.02)
        d._keys_gone_at = time.monotonic()
        began = time.monotonic()
        await d._keys_gone_wait()
        assert time.monotonic() - began < daemon_module.KEYS_GONE_WAIT - 0.2  # (the screen stood: sooner)
        d._keys_gone_at = time.monotonic() - 1.0
        began = time.monotonic()
        await d._keys_gone_wait()
        assert time.monotonic() - began < 0.05  # (long gone)
        await feeder.stop()
        await finish(stop, task)
    run(go)


# ---- 8: the 2.1.0 last review's L3 ----

def test_a_passwords_dots_read_on_one_line_with_its_label_count():
    """(last review L3) Vision can read an inline-labelled secure field as one line ("Password ••••••"): its dots count
    for the unverified answer's words; a status line's full stops never do."""
    field = (20.0, 300.0, 340.0, 44.0)
    before = [ocr.Seen("Password", (24.0, 310.0, 90.0, 20.0), 1.0)]
    after = [ocr.Seen("Password ••••••", (24.0, 310.0, 200.0, 20.0), 1.0)]
    assert daemon_module._secure_dots(after, field) == 6
    assert daemon_module.dots_grew("secret", before, after, field)
    saving = [ocr.Seen("Saving...", (24.0, 310.0, 90.0, 20.0), 1.0)]
    assert daemon_module._secure_dots(saving, field) == 0
    assert daemon_module._secure_dots([ocr.Seen("....", (24.0, 310.0, 40.0, 20.0), 1.0)], field) == 4  # (as before)
    assert daemon_module._secure_dots([ocr.Seen("a•b", (24.0, 310.0, 40.0, 20.0), 1.0)], field) == 0
