"""Tapwright 2.1.1 round 3: the review's M1 and L1-L3."""
import asyncio

import pytest

from test_daemon import finish, make, started
from test_picture_first_210 import PictureSession
from test_211 import _frame_jpeg

from tapwright import daemon as daemon_module
from tapwright import ocr


def run(go):
    asyncio.run(go())


# ---- M1: a working tap whose effect is beside the touched element ----

def test_a_tap_whose_effect_is_beside_the_button_counts_as_landed():
    """Review M1: a "+" with no press feedback (the count beside it changes) or a field whose keyboard comes up: the
    screen stood still before the touch, changed once and stood still after it; the touched box stayed alike. Landed, as
    2.0.4 to 2.1.0 counted it, so no "changed nothing" note and no doubt toward the runner's touches."""
    from test_hands_doubt_200 import Judge
    from fakes import button

    async def go():
        s = PictureSession()
        s.screen = (430.0, 932.0)
        d = make(s)
        stop, task = await started(d)
        s.screen = (430.0, 932.0)
        judge = d.session.hands = Judge()
        d.session.hands_at = 11.0
        rect = (100.0, 800.0, 100.0, 100.0)
        s.items = [button("e1", "Add one", "plus", rect=rect)]
        for _ in range(3):
            d.hub.publish(_frame_jpeg(80, 200))  # still before the touch
        before = d.hub.latest
        d._touch_mono = d.hub.mono()
        for _ in range(4):
            d.hub.publish(_frame_jpeg(80, 150))  # the count beside it changed once, then the screen stood still
        settled = daemon_module.Settled(0.4, True, False, True)  # changed, then still
        assert d._own_box_changed(before, rect) is False
        await d._judge_hands("tap", 10.0, settled, daemon_module.ui.Target(id="plus"), (d.session.hands_at, None),
                             since=before)
        await finish(stop, task)
        assert judge.heard == [(True, ("tap", "id", "plus", 0))], judge.heard
    run(go)


def test_a_tap_on_a_screen_that_was_already_changing_is_judged_by_its_own_box():
    """The 2 Dec case with a timer that ticks once a second: before the touch the screen ticked elsewhere; after it,
    one tick and then still. The touched box stayed alike: a miss, though the screen changed and stood still."""
    from test_hands_doubt_200 import Judge
    from fakes import button

    async def go():
        s = PictureSession()
        s.screen = (430.0, 932.0)
        d = make(s)
        stop, task = await started(d)
        s.screen = (430.0, 932.0)
        judge = d.session.hands = Judge()
        d.session.hands_at = 11.0
        rect = (100.0, 800.0, 100.0, 100.0)
        s.items = [button("e1", "Tab", "tab", rect=rect)]
        for grey in (250, 250, 200, 200):  # the timer ticked before the touch
            d.hub.publish(_frame_jpeg(80, grey))
        before = d.hub.latest
        d._touch_mono = d.hub.mono()
        for _ in range(4):
            d.hub.publish(_frame_jpeg(80, 150))  # one tick after it, then still
        settled = daemon_module.Settled(0.4, True, False, True)
        await d._judge_hands("tap", 10.0, settled, daemon_module.ui.Target(id="tab"), (d.session.hands_at, None),
                             since=before)
        assert judge.heard == [(False, ("tap", "id", "tab", 0))], judge.heard
        await finish(stop, task)
    run(go)


def test_a_tap_whose_screen_never_stood_still_after_it_is_judged_by_its_own_box():
    """Still before the touch; after it the screen changed and the settle never saw it stand still: a miss."""
    from test_hands_doubt_200 import Judge
    from fakes import button

    async def go():
        s = PictureSession()
        s.screen = (430.0, 932.0)
        d = make(s)
        stop, task = await started(d)
        s.screen = (430.0, 932.0)
        judge = d.session.hands = Judge()
        d.session.hands_at = 11.0
        rect = (100.0, 800.0, 100.0, 100.0)
        s.items = [button("e1", "Tab", "tab", rect=rect)]
        for _ in range(3):
            d.hub.publish(_frame_jpeg(80, 200))
        before = d.hub.latest
        d._touch_mono = d.hub.mono()
        for _ in range(3):
            d.hub.publish(_frame_jpeg(80, 150))
        capped = daemon_module.Settled(1.5, True, True, False)  # the cap ended the wait, frames still changing
        await d._judge_hands("tap", 10.0, capped, daemon_module.ui.Target(id="tab"), (d.session.hands_at, None),
                             since=before)
        assert judge.heard == [(False, ("tap", "id", "tab", 0))], judge.heard
        await finish(stop, task)
    run(go)



def test_a_change_the_last_action_made_and_that_stood_still_is_not_a_screen_changing_on_its_own():
    """A `run` of "+" taps on three products: the last tap's own change (its count) came within MOVED_BEFORE of this touch,
    but that action's settle saw the screen stand still after it. Only a change after that counts as the screen changing
    on its own; this tap, whose count changed beside it, landed."""
    from test_hands_doubt_200 import Judge
    from fakes import button

    async def go():
        s = PictureSession()
        s.screen = (430.0, 932.0)
        d = make(s)
        stop, task = await started(d)
        s.screen = (430.0, 932.0)
        judge = d.session.hands = Judge()
        d.session.hands_at = 11.0
        rect = (100.0, 800.0, 100.0, 100.0)
        s.items = [button("e1", "Add one", "plus", rect=rect)]
        # (2.1.3) the frames' arrivals on a clock the test moves, 20 ms a frame: on Windows Python 3.10's monotonic
        # clock moves in 15.6 ms steps, and the settle's end fell on the same instant as the frames before it
        now = [500.0]
        d.hub._mono = lambda: now[0]

        def put(jpeg: bytes) -> None:
            now[0] += 0.02
            d.hub.publish(jpeg)
        put(_frame_jpeg(80, 250))  # (the last tap's count changing)
        for _ in range(3):
            put(_frame_jpeg(80, 200))  # ... and standing: that action's settle ended still
        d._still_mono = d.hub.mono()
        now[0] += 0.01
        for _ in range(2):
            put(_frame_jpeg(80, 200))
        before = d.hub.latest
        d._touch_mono = d.hub.mono()
        for _ in range(4):
            put(_frame_jpeg(80, 150))
        settled = daemon_module.Settled(0.4, True, False, True)
        await d._judge_hands("tap", 10.0, settled, daemon_module.ui.Target(id="plus"), (d.session.hands_at, None),
                             since=before)
        assert judge.heard == [(True, ("tap", "id", "plus", 0))], judge.heard
        await finish(stop, task)
    run(go)

# ---- L1: the dry run (and the hosted proof) name the point the touch goes to ----

@pytest.mark.parametrize("force", [False, True])
def test_a_dry_run_on_a_tab_bar_item_names_its_icon_point(force):
    """Review L1: the real touch on a tab-bar item goes to its icon (ui.touch_point); the dry run said its centre."""
    from fakes import DescribingSession, button

    async def go():
        s = DescribingSession()
        s.screen = (430.0, 932.0)
        d = make(s)
        stop, task = await started(d)
        s.screen = (430.0, 932.0)
        s.tree = [button("e1", "Library", "library", rect=(90.0, 843.0, 78.0, 75.0))]
        await d.run_tool("a", "look", {"screenshot": False})
        args = {"target": {"id": "library"}, "dry_run": True}
        if force:
            args["force"] = True
        r = await d.run_tool("a", "tap", args)
        x, y = daemon_module.ui.touch_point(s.items[0], s.screen)
        assert f"at {round(x)},{round(y)}" in r["text"] and 852 <= y <= 862, r["text"]
        await finish(stop, task)
    run(go)


def test_the_hosted_proof_asks_at_the_point_the_touch_goes_to():
    from fakes import DescribingSession, button

    async def go():
        s = DescribingSession()
        s.screen = (430.0, 932.0)
        d = make(s)
        stop, task = await started(d)
        s.screen = (430.0, 932.0)
        s.tree = [button("e1", "Library", "library", rect=(90.0, 843.0, 78.0, 75.0))]
        await d.run_tool("a", "look", {"screenshot": False})
        proved = []

        async def proof(element, at):
            proved.append(at)
        d._hosted_proof = proof
        await d.run_tool("a", "tap", {"target": {"id": "library"}, "dry_run": True})
        assert proved == [daemon_module.ui.touch_point(s.items[0], s.screen)], proved
        await finish(stop, task)
    run(go)


# ---- L2: `alert`'s dry run under a system pill says what the real call would ----

def test_an_alert_dry_run_under_a_system_pill_says_there_is_no_alert():
    from fakes import DescribingSession
    from tapwright.control import Refused

    async def go():
        s = DescribingSession()
        s.screen = (430.0, 932.0)
        d = make(s)
        stop, task = await started(d)
        s.clock_said = ("over", [120.0, 11.0, 190.0, 37.0])
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "alert", {"action": "accept", "dry_run": True})
        assert e.value.code == "not_found" and "pill" in str(e.value)
        assert "alert" not in s.calls
        s.clock_said = None
        r = await d.run_tool("a", "alert", {"action": "accept", "dry_run": True})
        assert "Would accept alert" in r["text"] and "alert" not in s.calls
        await finish(stop, task)
    run(go)


# ---- L3: this computer's OCR never reads a stream frame from before the touch ----

def test_the_local_text_reading_never_reads_a_frame_from_before_the_touch(monkeypatch):
    """Review L3: with the runner's reading off or failed, the fallback read the newest stream frame if it was fresh,
    even one from before the last touch (a stalled stream): the phone's own picture is read instead."""
    from test_vision_200 import feed_session
    read = []
    monkeypatch.setattr(ocr, "available", lambda: True)
    monkeypatch.setattr(ocr, "read", lambda picture, screen: read.append(picture) or [])

    async def go():
        s = feed_session(text=None)  # the runner can't read text
        d = make(s)
        stop, task = await started(d)
        s.screen = (430.0, 932.0)
        stream = _frame_jpeg(80, 200)

        async def phone(queued=True):
            return b"PHONE"
        d._phone_picture = phone
        # (2.1.3) the frames' arrivals on a clock the test moves: on Windows Python 3.10's monotonic clock moves in
        # 15.6 ms steps, and a frame published 10 ms after the touch could arrive "at" it
        now = [500.0]
        d.hub._mono = lambda: now[0]
        d.hub.publish(stream)
        await d._screen_text("accurate", implicit=True)
        assert read[-1] == stream  # (no touch yet: the fresh frame is read)
        d._touch_mono = d.hub.mono() + 0.001  # a touch after the newest frame
        await d._screen_text("accurate", implicit=True)
        assert read[-1] == b"PHONE"
        now[0] += 0.01
        d.hub.publish(stream)  # a frame after the touch
        await d._screen_text("accurate", implicit=True)
        assert read[-1] == stream
        await finish(stop, task)
    run(go)


# ---- L4: a phone picture swapped in for the frame the answer's layer was judged on ----

def test_a_phone_picture_sent_instead_of_the_judged_one_paints_the_layers_band_whole(monkeypatch):
    """Review L4: the answer's layer (its spared boxes: lines proven the app's own on the picture it was judged on) on
    the phone's own picture, taken later because the read's frame came before the touch: an older layer on a newer
    picture, painted whole, as PF2d does for an older answer's layer."""
    from types import SimpleNamespace
    from tapwright import veil as veillib
    masked = []

    def mask(source, screen, veil):
        masked.append(veil)
        return source
    monkeypatch.setattr(veillib, "mask", mask)

    async def go():
        s = PictureSession()
        s.screen = (430.0, 932.0)
        d = make(s)
        stop, task = await started(d)
        s.screen = (430.0, 932.0)
        phone = _frame_jpeg(80, 150)

        async def picture(width=None, queued=True):
            return phone
        d._phone_picture = picture
        judged = veillib.Veil((0.0, 0.0, 430.0, 60.0), "test", spare=((20.0, 10.0, 100.0, 30.0),))
        frame = d.hub.publish(_frame_jpeg(80, 200))
        view = SimpleNamespace(picture=None, read_frame=frame, items=[], layer_kept=None)
        tok = daemon_module._ANSWER_VEIL.set({"veil": judged})
        try:
            await d._add_shot({"text": ""}, view, (300, False))
            assert masked[-1] is judged  # (the frame it was judged with is sent)
            d._touch_mono = d.hub.mono() + 0.001  # that frame now came before the last touch
            answer = await d._add_shot({"text": ""}, view, (300, False))
        finally:
            daemon_module._ANSWER_VEIL.reset(tok)
        assert "image" in answer, answer["text"]
        assert masked[-1].spare == () and masked[-1].box == judged.box
        await finish(stop, task)
    run(go)
