"""Tapwright 2.0.4, part 3: the review of 2.0.4's Lows (L5, L6, L8) and the lead's doubt item, one test (or more) per fix."""
import pytest
from fakes import el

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
    from fakes import FrameFeeder, button
    from test_204_back import SEARCH, UPRIGHT, no_pc_ocr  # noqa: F401 (fixture)
    from test_daemon import finish, make, run, started

    async def go():
        d = make()
        stop, task = await started(d)
        d.hub.publish(b"A")
        feeder = FrameFeeder(d.hub).start(frames=[b"B"], then=b"C")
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
