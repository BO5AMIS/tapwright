"""2.0.4 part 4: the last review's fixes (M1 the re-read after a moving target, M2 the point-tap doubt, L1-L4)."""
import pytest

from fakes import button
from test_204b import _steady_daemon
from test_daemon import finish, started
from test_touch_other_app_203 import run

from tapwright.session import Refused

STOP_RECT = (100, 600, 200, 44)
OTHER_RECT = (100, 100, 200, 44)


def _waits_then(d, s, tree, tier="full", steady=False):
    """The wait for the target saw its box change (False) or saw new frames (True); meanwhile the tree became `tree`."""
    async def wait(rect):
        s.tree = tree
        s.tier = tier
        return steady
    d._target_steady = wait


def _stop_screen(s, label="Stop 0:12", identifier=""):
    s.tree = [button("e1", label, rect=STOP_RECT, identifier=identifier), button("e2", "Other", rect=OTHER_RECT)]


# ---- M1: the re-read refuses only when the read shows the target somewhere else ----

def test_m1_a_ticking_label_by_ref_is_tapped_where_it_is_without_the_moving_note():
    async def go():
        d, s = _steady_daemon()
        _stop_screen(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        _waits_then(d, s, [button("e1", "Stop 0:13", rect=STOP_RECT), button("e2", "Other", rect=OTHER_RECT)])
        s.calls.clear()
        r = await d.run_tool("a", "tap", {"target": {"ref": "e1"}})
        assert s.tap_points == [(200.0, 622.0)]
        assert s.calls.count("refresh") == 1  # (one re-read: the cost is the wait plus one read)
        assert "still moving" not in r["text"]  # (its own label ticked in place: that isn't moving)
        await finish(stop, task)
    run(go)


def test_m1_a_label_target_whose_label_changed_in_place_never_goes_to_the_control_that_took_the_old_label():
    """(CodeRabbit, PR #31 follow-up) Aimed by label "Stop 0:12"; during the wait it ticked to "Stop 0:13" in place and
    another control took the old label. The touch goes to the element found at the target's frame, by its ref."""
    async def go():
        d, s = _steady_daemon()
        _stop_screen(s, identifier="rec-stop")  # (an identifier keeps its ref across reads: the case that kept the label)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        _waits_then(d, s, [button("e1", "Stop 0:13", rect=STOP_RECT, identifier="rec-stop"),
                           button("e2", "Stop 0:12", rect=OTHER_RECT)])
        await d.run_tool("a", "tap", {"target": {"label": "Stop 0:12"}, "look": False})
        assert s.tap_points == [(200.0, 622.0)]  # (the ticking button, never the other at 200,122)
        await finish(stop, task)
    run(go)


def test_m1_a_ticking_label_with_an_identifier_is_found_by_it():
    async def go():
        d, s = _steady_daemon()
        _stop_screen(s, identifier="rec-stop")
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        _waits_then(d, s, [button("e1", "Stop 0:13", rect=STOP_RECT, identifier="rec-stop"),
                           button("e2", "Other", rect=OTHER_RECT)])
        await d.run_tool("a", "tap", {"target": {"id": "rec-stop"}, "look": False})
        assert s.tap_points == [(200.0, 622.0)]
        await finish(stop, task)
    run(go)


def test_m1_an_identified_target_that_moved_is_refused_with_where_it_is():
    async def go():
        d, s = _steady_daemon()
        _stop_screen(s, identifier="rec-stop")
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        _waits_then(d, s, [button("e1", "Stop 0:13", rect=(100, 300, 200, 44), identifier="rec-stop")])
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "look": False})
        assert e.value.code == "stale" and "moved while the touch waited" in str(e.value) and "200,322" in str(e.value)
        assert s.tap_points == []
        await finish(stop, task)
    run(go)


def test_m1_a_cut_re_read_without_the_target_touches_as_aimed_and_claims_no_move():
    async def go():
        d, s = _steady_daemon()
        _stop_screen(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        _waits_then(d, s, [button("e2", "Other", rect=OTHER_RECT)], tier="shallow")
        r = await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "look": False})
        assert s.tap_points == [(200.0, 622.0)] and "moved" not in r["text"]
        await finish(stop, task)
    run(go)


def test_m1_a_whole_re_read_without_the_target_says_gone():
    async def go():
        d, s = _steady_daemon()
        _stop_screen(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        _waits_then(d, s, [button("e2", "Other", rect=OTHER_RECT)])
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "look": False})
        assert e.value.code == "stale" and "gone" in str(e.value) and s.tap_points == []
        await finish(stop, task)
    run(go)


# ---- L1, L2: back's picture path and its swipe edge ----

@pytest.mark.parametrize("glyph", ["›", ">", "→", "»"])
def test_l1_a_lone_forward_arrow_top_right_on_a_left_to_right_screen_is_never_back(glyph):
    from fakes import FrameFeeder
    from test_204_back import UPRIGHT, picture_session_back, seen
    from test_daemon import make

    from tapwright import ocr

    async def go():
        ocr_reader, ocr_available = ocr.reader, ocr.available
        ocr.reader, ocr.available = None, (lambda: False)
        try:
            d = make()
            stop, task = await started(d)
            d.hub.publish(b"A")
            feeder = FrameFeeder(d.hub).start(frames=[b"B"], then=b"C")
            d.session.screen = UPRIGHT
            d.session.tier, d.session.tree = "shallow", []
            picture_session_back(d, [seen(glyph, (400, 60, 12, 20)), seen("Welcome", (16, 200, 120, 20))])
            r = await d.run_tool("a", "back", {"look": False})
            assert d.session.tap_points == [] and "swipe" in d.session.calls
            assert r["text"].startswith("Swiped from the left edge.")
            await feeder.stop()
            await finish(stop, task)
        finally:
            ocr.reader, ocr.available = ocr_reader, ocr_available
    run(go)


@pytest.mark.parametrize("language, edge", [("ar-SA", "right"), ("en-US", "left"), (None, "left")])
def test_l2_with_no_back_control_the_apps_language_breaks_the_tie(language, edge):
    from fakes import FrameFeeder
    from test_204_back import UPRIGHT
    from test_daemon import make

    from tapwright import ocr

    async def go():
        ocr_reader, ocr_available = ocr.reader, ocr.available
        ocr.reader, ocr.available = None, (lambda: False)
        try:
            d = make()
            stop, task = await started(d)
            d.hub.publish(b"A")
            feeder = FrameFeeder(d.hub).start(frames=[b"B"], then=b"C")
            d.session.screen = UPRIGHT
            d.session.tree = [button("e2", "Item", rect=(16, 300, 398, 60))]
            d.session.opened_app = "com.example.shop"
            if language is not None:
                d._language["com.example.shop"] = language  # (open_app started it in this language)
            r = await d.run_tool("a", "back", {"look": False})
            assert "swipe" in d.session.calls and r["text"].startswith(f"Swiped from the {edge} edge.")
            assert (d.session.last_point[0] > UPRIGHT[0] / 2) == (edge == "right")
            await feeder.stop()
            await finish(stop, task)
        finally:
            ocr.reader, ocr.available = ocr_reader, ocr_available
    run(go)


# ---- L3: with the keyboard known (no picture before the keys), text that already showed is no proof ----

def test_l3_typed_shows_with_held_text_counts_only_more_than_showed():
    from tapwright import daemon as daemon_module
    from tapwright import ocr

    def seen(text, y=300):
        return ocr.Seen(text, (20.0, float(y), 200.0, 20.0), 1.0)
    assert daemon_module.typed_shows("John", None, [seen("John")], held=["John"]) == ""
    assert daemon_module.typed_shows("John", None, [seen("John"), seen("John", 400)], held=["John"]) == "as typed"
    assert daemon_module.typed_shows("5551234567", None, [seen("(555) 123-4567")], held=["(555) 123-4567"]) == ""
    assert daemon_module.typed_shows("John", None, [seen("John")], held=[]) == "as typed"


def test_l3_a_name_already_on_screen_is_said_sent_not_typed():
    from test_204_type import KEYS
    from test_daemon import make
    from test_vision_200 import feed_session

    from tapwright import daemon as daemon_module
    from tapwright import ocr

    async def go():
        ocr_reader, ocr_available, late = ocr.reader, ocr.available, daemon_module.LATE_CHANGE_LOOK
        ocr.reader, ocr.available, daemon_module.LATE_CHANGE_LOOK = None, (lambda: False), 0.0
        try:
            s = feed_session()
            s.last_keyboard = True
            s.runner_text = [*s.runner_text, ocr.Seen("John", (20.0, 300.0, 100.0, 20.0), 1.0), *KEYS]
            d = make(s)
            stop, task = await started(d)
            await d.run_tool("a", "look", {"screenshot": False})  # (its picture lines hold "John" already)
            r = await d.run_tool("a", "type_text", {"text": "John", "screenshot": False})
            assert r["text"].startswith("Sent 4 characters, but the picture doesn't show the text")
            assert s.typed
            await finish(stop, task)
        finally:
            ocr.reader, ocr.available, daemon_module.LATE_CHANGE_LOOK = ocr_reader, ocr_available, late
    run(go)
