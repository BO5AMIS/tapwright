"""Tapwright 2.1.0, round PF5b (review PF5): scenes where PF5's relaxed veil let another app's text or picture through.
The reviewer's leak tests (R3a, R3b, R1) with the fixes' guards. Every layer word here is made up."""
import asyncio

from test_daemon import finish, make, started
from test_picture_first_210 import LINES, SHOP
from test_pf4_210 import ShotSession
from test_veil_210 import BANNER, BELOW, picture
from test_veil_210b import NOSHOT, leaked

from tapwright import ocr
from tapwright import session as session_module
from tapwright.session import Front, FRONT_OVER


def run(go):
    return asyncio.run(go())


# ==== M1: a hit frame's layer ends above the first line of the app read again, and fails closed below it ====

TIMER_FRAME = [10.0, 10.0, 380.0, 420.0]  # (bottom 430; padded 442)
PILL = [ocr.Seen("Pasta timer", (60.0, 30.0, 120.0, 18.0), 1.0)]
SECRET = ocr.Seen("Code 4417 for Sam", (24.0, 330.0, 200.0, 20.0), 1.0)
# an app line just under a layer whose frame ends at 430: its centre (437) inside the padded frame (442)
UNDER = ocr.Seen("Order again", (24.0, 430.0, 120.0, 14.0), 1.0)


def test_R3a_a_layer_whose_upper_line_reads_like_the_apps_lists_its_lower_lines():
    """A layer over the app inside a tall hit frame (10-430): its own line at the place of the app's "Groceries"
    (a reminder of that name) and, lower inside the frame, its private line. The app's other lines are hidden by it."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said = (session_module.BANNER_OVER, TIMER_FRAME)
        s.runner_text = [LINES[0], *PILL, BELOW[0], SECRET]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert "4417" not in r["text"] and "Pasta" not in r["text"], r["text"]
    run(go)


def _photo_layer(front_over: bool):
    """A layer with no text below the band (a picture) over 10-430, the app's only lines below the band under it."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], UNDER], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        if front_over:
            s.front_now = Front(FRONT_OVER, SHOP)
        s.clock_said = (session_module.BANNER_OVER, TIMER_FRAME)
        s.runner_text = [LINES[0], *BANNER, UNDER]
        s.runner_picture = picture(plate=True)
        r = await d.run_tool("a", "look", NOSHOT)
        view = d.control.client("a")
        await finish(stop, task)
        assert not leaked(r["text"]), r["text"]
        assert view.picture is not None, r["text"]
        assert view.picture.veil.reach >= 430, (view.picture.veil, r["text"])
    run(go)


def test_R3b_a_textless_layer_down_to_430_is_painted_to_its_bottom_app_in_front():
    _photo_layer(False)


def test_R3b_a_textless_layer_down_to_430_is_painted_to_its_bottom_springboard_over():
    _photo_layer(True)


def test_M1_the_app_read_again_below_the_layer_is_still_listed_and_the_cut_ends_at_its_first_line():
    """(the guard) the app's lines read again under the timer's frame, none unknown below the first: listed, and the
    cut ends at the top of the first of them (Groceries at 240), not at the frame's bottom."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said = (session_module.BANNER_OVER, TIMER_FRAME)
        s.runner_text = [LINES[0], *PILL, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        view = d.control.client("a")
        await finish(stop, task)
        assert '"Groceries"' in r["text"] and '"Fruit"' in r["text"] and '"Bread"' in r["text"], r["text"]
        assert view.picture.veil.reach == 240.0, view.picture.veil
    run(go)


def test_M1_an_app_line_that_changed_inside_the_frame_cuts_the_whole_frame_for_that_look():
    """(the cost, as the review states it) a line inside the frame below the app's first line read again that isn't
    one of the last answer's (here the app's own changed count): the whole frame is cut for that look."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said = (session_module.BANNER_OVER, TIMER_FRAME)
        s.runner_text = [LINES[0], *PILL, BELOW[0], BELOW[1], ocr.Seen("Milk", (24.0, 360.0, 60.0, 20.0), 1.0)]
        r = await d.run_tool("a", "look", NOSHOT)
        view = d.control.client("a")
        await finish(stop, task)
        assert '"Groceries"' not in r["text"] and '"Milk"' not in r["text"], r["text"]
        assert view.picture.veil.reach >= 442.0, view.picture.veil
    run(go)
