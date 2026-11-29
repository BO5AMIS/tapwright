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
