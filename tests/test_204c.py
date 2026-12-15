"""Tapwright 2.0.4, part 3: the review of 2.0.4's Lows (L5, L6, L8) and the lead's doubt item, one test (or more) per fix."""
import pytest
from fakes import el
from test_204_back import no_pc_ocr  # noqa: F401 (autouse: no OCR on this computer, the phone's runner text only)

from tapwright import ui


# ---- L8: a filled field doesn't match by its placeholder ----

def test_a_filled_field_is_not_found_by_its_placeholder():
    empty = el("e1", "field", "", "search", placeholder="Search", value="Search")  # (WebDriverAgent: the placeholder as value)
    filled = el("e1", "field", "", "search", placeholder="Search", value="red shoes")
    assert ui.resolve([empty], ui.Target(text="Search")).ref == "e1"
    assert ui.resolve([el("e1", "field", "", "search", placeholder="Search")], ui.Target(text="Sea")).ref == "e1"
    with pytest.raises(ui.Refused) as e:
        ui.resolve([filled], ui.Target(text="Search"))
    assert e.value.code == "not_found"
    with pytest.raises(ui.Refused):
        ui.resolve([filled], ui.Target(text="Sea"))


# ---- L5: a looping animation beside the target ----

def test_l5_a_spinner_beside_a_still_target_is_no_wait_and_no_note():
    import asyncio

    from test_204b import DONE_RECT, _picture, _steady_daemon

    async def go():
        d, _ = _steady_daemon()
        stop = asyncio.Event()

        async def spinning():  # (a strip 6 pt below the target's box, never still)
            shade = 0
            while not stop.is_set():
                shade = 255 - shade
                d.hub.publish(_picture(200, (650, 660, shade)))
                await asyncio.sleep(0.04)
        spin = asyncio.create_task(spinning())
        await asyncio.sleep(0.25)
        loop = asyncio.get_running_loop()
        began = loop.time()
        assert await d._target_steady(DONE_RECT) is True
        assert loop.time() - began < 0.1  # (no wait to the bound)
        stop.set()
        await spin
    asyncio.run(go())


def test_l5_the_note_says_the_target_moved_not_that_the_screen_had_just_changed():
    from tapwright import daemon as daemon_module
    assert "had just changed" not in daemon_module.NOTE_MOVING and "the target was still moving" in daemon_module.NOTE_MOVING


# ---- L6: back takes "exactly one" only from an answer read whole ----

def test_l6_back_doesnt_take_the_button_from_a_cut_answer():
    from fakes import FrameFeeder
    from test_204_back import SEARCH, UPRIGHT
    from test_daemon import finish, make, run, started

    async def go():
        d = make()
        stop, task = await started(d)
        d.hub.publish(b"A")
        # (2.1.3) the screen changes with the touch (the edge swipe), never on the feeder's timer: on Windows Python 3.10
        # the change could come before back's mark, and back then found nothing changed
        feeder = FrameFeeder(d.hub).start(then=b"B").change_on_touch(d.session, b"C")
        d.session.screen = UPRIGHT
        d.session.tier = "shallow"  # (the agent's own look was cut short: its list can't prove one back control)
        d.session.tree = SEARCH
        await d.run_tool("a", "look", {"screenshot": False})
        assert d.control.client("a").read_whole is False
        d.session.tree, d.session.front_items = [], []
        r = await d.run_tool("a", "back", {"look": False})
        assert d.session.tap_points == [] and "swipe" in d.session.calls and r["text"].startswith("Swiped from the left edge.")
        await feeder.stop()
        await finish(stop, task)
    run(go)


# ---- the lead (phone 2026-11-29 07:02): a point tap on a still screen counts toward the touch connection's doubt ----

def _doubt_daemon():
    from test_daemon import make
    from test_hands import make as make_hands
    d = make()
    hands, wire, _ = make_hands()
    d.session.hands = hands
    return d, hands, wire


def test_point_taps_on_a_still_screen_that_change_nothing_reopen_the_connection_and_a_drag_proves_nothing():
    import asyncio
    import time

    from test_hands import H, W

    from tapwright import daemon as daemon_module
    from tapwright.daemon import Settled
    from tapwright.hands import DOUBT_AFTER
    unchanged, landed = Settled(0.8, False, False, True), Settled(0.4, True, False, True)

    async def go():
        d, hands, wire = _doubt_daemon()
        notes = []
        # (2.0.4 last review M2: the lead's rule) the 07:02 run: element taps, then a point tap, all changing nothing;
        # a point miss counts in a run that already holds an element miss
        aims = [ui.Target(ref=f"e{n}") for n in range(DOUBT_AFTER - 1)] + [ui.Target(x=140.0, y=300.0)]
        for n, aim in enumerate(aims):
            await hands.tap(W / 2, H / 2)
            played = (time.monotonic(), hands.connection)
            notes.append(await d._judge_hands("tap", played[0] - 1, unchanged, aim, played,
                                              still_before=aim.point is not None))
            if n == 0:  # (a drag that moves the screen between them: no proof of the taps' connection)
                await hands.tap(W / 2, H / 2)
                played = (time.monotonic(), hands.connection)
                assert await d._judge_hands("drag", played[0] - 1, landed, None, played) is None
        assert notes == [None] * (DOUBT_AFTER - 1) + [daemon_module.NOTE_HANDS_REOPENED_TOUCHES]
        assert "aimed at an element" not in notes[-1]
        assert wire.closed == 1
    asyncio.run(go())


def test_m2_point_taps_alone_on_a_still_canvas_never_reopen_the_connection():
    """(2.0.4 last review M2) On a map or a board, taps at empty spots that change nothing are often right: point
    misses alone never add up to the doubt, nor send touches to the runner."""
    import asyncio
    import time

    from test_hands import H, W

    from tapwright.daemon import Settled
    from tapwright.hands import DOUBT_AFTER
    unchanged = Settled(0.8, False, False, True)

    async def go():
        d, hands, wire = _doubt_daemon()
        for n in range(DOUBT_AFTER * 3):
            await hands.tap(W / 2, H / 2)
            played = (time.monotonic(), hands.connection)
            point = ui.Target(x=100.0 + 20 * n, y=300.0)
            assert await d._judge_hands("tap", played[0] - 1, unchanged, point, played, still_before=True) is None
        assert hands._unchanged == 0 and wire.closed == 0
    asyncio.run(go())


def test_m2_element_taps_then_a_point_that_changed_late_count_no_point_miss():
    """(M2) a point tap gets the late look an element tap gets: a change that shows after the settle (a map's place
    card) is no miss."""
    import asyncio
    import time

    from test_204b import _picture
    from test_hands import H, W

    from tapwright.daemon import Settled
    from tapwright.hands import DOUBT_AFTER
    unchanged = Settled(0.8, False, False, True)

    async def go():
        d, hands, wire = _doubt_daemon()
        d.settle_expect = 0.4
        for n in range(DOUBT_AFTER - 1):
            await hands.tap(W / 2, H / 2)
            played = (time.monotonic(), hands.connection)
            assert await d._judge_hands("tap", played[0] - 1, unchanged, ui.Target(ref=f"e{n}"), played) is None
        before = _picture(200)
        d.hub.publish(before)
        since = d.hub.latest

        async def card():
            await asyncio.sleep(0.2)
            d.hub.publish(_picture(200, band=(560, 700, 30)))
        later = asyncio.create_task(card())
        await hands.tap(W / 2, H / 2)
        played = (time.monotonic(), hands.connection)
        assert await d._judge_hands("tap", played[0] - 0.1, unchanged, ui.Target(x=140.0, y=300.0), played,
                                    still_before=True, since=since) is None
        await later
        assert hands._unchanged == DOUBT_AFTER - 1 and wire.closed == 0
    asyncio.run(go())


def test_a_point_tap_on_a_moving_screen_or_one_that_changed_says_nothing():
    import asyncio
    import time

    from test_hands import H, W

    from tapwright.daemon import Settled
    from tapwright.hands import DOUBT_AFTER
    unchanged, landed, stalled = Settled(0.8, False, False, True), Settled(0.4, True, False, True), Settled(1.0, True, False)

    async def go():
        d, hands, wire = _doubt_daemon()
        for n in range(DOUBT_AFTER + 1):
            await hands.tap(W / 2, H / 2)
            played = (time.monotonic(), hands.connection)
            point = ui.Target(x=100.0 + 40 * n, y=300.0)
            assert await d._judge_hands("tap", played[0] - 1, unchanged, point, played) is None  # (moving before it)
            for done in (landed, stalled):  # (still before; after it a change, or no certain word)
                assert await d._judge_hands("tap", played[0] - 1, done, point, played, still_before=True) is None
        assert hands._unchanged == 0 and wire.closed == 0
    asyncio.run(go())


def test_a_point_tap_through_the_tool_is_judged_when_the_screen_stood_still_before_it():
    import asyncio
    import time

    from test_204b import _picture
    from test_daemon import finish, make, started

    class Judge:
        def __init__(self):
            self.heard = []

        async def judged(self, changed, key=None, connection=None, point=False):
            self.heard.append((changed, key))
            return None

    async def go():
        d = make(settle_first_frame=0.3)  # (a frame comes every 30 ms: the first after the tap is waited for)
        stop, task = await started(d)
        judge = d.session.hands = Judge()
        picture = _picture(200)
        feeding = asyncio.Event()

        async def feed():  # (the same picture: a still screen before and after the tap)
            while not feeding.is_set():
                d.hub.publish(picture)
                await asyncio.sleep(0.03)
        feeder = asyncio.create_task(feed())
        await d.run_tool("a", "look", {"screenshot": False})
        await asyncio.sleep(0.5)
        tap = d.session.tap

        async def by_hands(*args, **kwargs):  # (the hands played it: the session says when)
            out = await tap(*args, **kwargs)
            d.session.hands_at, d.session.hands_connection = time.monotonic(), None
            return out
        d.session.tap = by_hands
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 400}, "screenshot": False})
        assert judge.heard == [(False, ("tap", "point", 200, 400))]
        feeding.set()
        await feeder
        await finish(stop, task)
    asyncio.run(go())


def test_l6_a_cut_silent_read_after_a_whole_answer_is_no_longer_whole():
    """(CodeRabbit, PR #31) a target lookup's own read replaces the agent's list: when it was cut, the list can't prove
    "exactly one" back control any more."""
    from test_204_back import SEARCH, UPRIGHT
    from test_daemon import finish, make, run, started

    async def go():
        d = make()
        stop, task = await started(d)
        d.hub.publish(b"A")
        d.session.screen = UPRIGHT
        d.session.tree = SEARCH
        await d.run_tool("a", "look", {"screenshot": False})
        view = d.control.client("a")
        assert view.read_whole is True
        d.session.tier = "shallow"
        await d._silent_read(view)
        assert view.read_whole is False
        await finish(stop, task)
    run(go)
