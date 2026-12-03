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
