"""Tapwright 2.1.0, CodeRabbit's review of PR #32: each finding found real, with a test that fails without its fix.
Every layer, banner and app word here is made up."""
import asyncio

from fakes import button
from test_daemon import finish, make, started
from test_picture_first_210 import LINES
from test_pf4_210 import ShotSession
from test_pf5b_210 import PILL, SECRET, TIMER_FRAME
from test_veil_210 import BELOW, picture
from test_veil_210b import NOSHOT
from test_veil_210f import grey, px

from tapwright import daemon as daemon_module
from tapwright import ocr
from tapwright import session as session_module


def run(go):
    return asyncio.run(go())


def seen(text: str, y: float = 300.0) -> ocr.Seen:
    return ocr.Seen(text, (20.0, y, 200.0, 24.0), 1.0)


# ==== 4733607751: new dots prove typing only in a line of dots, never a period in another line ====

def test_a_period_new_in_a_status_line_is_no_typing_proof():
    before = [seen("Password", 300), seen("Saving", 500)]
    assert daemon_module.typed_shows("abc", before, [seen("Password", 300), seen("Saving.", 500)]) == ""
    assert daemon_module.typed_shows("abc", before, [seen("Password", 300), seen("Saved. Done.", 500)]) == ""


def test_a_new_line_of_dots_still_proves_a_secure_field_typed():
    before = [seen("Password", 300)]
    assert daemon_module.typed_shows("abc", before, [seen("Password", 300), seen("...", 340)]) == "formatted"
    assert daemon_module.typed_shows("abc", before, [seen("•••", 300)]) == "formatted"
    assert daemon_module.typed_shows("abc", before, [seen(". . .", 300)]) == "formatted"


# ==== 4733607756: a tree look with `ocr: true` cuts down to the layer the last picture answer kept ====

def test_a_tree_look_with_ocr_keeps_cutting_a_timers_layer_below_the_band():
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said = (session_module.BANNER_OVER, TIMER_FRAME)
        s.runner_text = [LINES[0], *PILL, SECRET]  # (the layer over the app's top, its line at 330 inside it)
        r = await d.run_tool("a", "look", NOSHOT)
        assert "4417" not in r["text"], r["text"]
        view = d.control.client("a")
        assert view.picture.veil.held >= 430.0, view.picture.veil
        s.clock_said = None  # (no word from the clock now, the hit's witness long gone)
        s.banner_said = None
        d._own_skew += 30.0
        s.tree = [button("e1", "Groceries", "g", rect=(24, 240, 96, 20))]
        r = await d.run_tool("a", "look", {"elements": "all", "ocr": True, "screenshot": False})
        await finish(stop, task)
        assert "4417" not in r["text"], r["text"]
    run(go)


def test_a_tree_look_with_ocr_paints_a_timers_kept_layer_on_its_picture():
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said = (session_module.BANNER_OVER, TIMER_FRAME)
        s.runner_text = [LINES[0], *PILL, SECRET]
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said = None
        s.banner_said = None
        d._own_skew += 30.0
        s.tree = [button("e1", "Groceries", "g", rect=(24, 240, 96, 20))]
        r = await d.run_tool("a", "look", {"elements": "all", "ocr": True})
        await finish(stop, task)
        assert "4417" not in r["text"], r["text"]
        img = grey(r)
        assert px(img, 120, 340) < 30  # (the layer's line, inside its kept bottom: painted)
        assert px(img, 200, 700) > 200  # (below the layer: as taken)
    run(go)
