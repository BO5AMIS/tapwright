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


# ==== L1: the one-letter tolerance only says the app's line is read again; it never lists a line's new words ====

MINE = ocr.Seen("Order 1234 ready", (24.0, 420.0, 200.0, 20.0), 1.0)
THEIRS = ocr.Seen("Order 1294 ready", (24.0, 420.0, 200.0, 20.0), 1.0)


def test_R1_a_layer_line_80_percent_like_the_apps_at_its_place_below_the_band():
    """Under SpringBoard-over: a line below the band at the place of the app's, its words 80 % alike (new digits)."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW, MINE], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.front_now = Front(FRONT_OVER, SHOP)
        s.runner_picture = picture(plate=True)
        s.runner_text = [LINES[0], *BANNER, *BELOW, THEIRS]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert "1294" not in r["text"], r["text"]
    run(go)


def test_L1_a_line_alike_the_apps_inside_a_timers_frame_is_not_listed_by_its_new_words():
    """(the same on the timer's path: the app in front, the clock's "over" with a tall frame) a line inside the frame
    at the place of the app's, 80 % alike with new digits, is not the app's line read again: the frame is cut whole."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        mine = ocr.Seen("Order 1234 ready", (24.0, 330.0, 200.0, 20.0), 1.0)
        theirs = ocr.Seen("Order 1294 ready", (24.0, 330.0, 200.0, 20.0), 1.0)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW, mine], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said = (session_module.BANNER_OVER, TIMER_FRAME)
        s.runner_text = [LINES[0], *PILL, *BELOW, theirs]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert "1294" not in r["text"], r["text"]
    run(go)


def test_L1_a_letter_misread_of_the_apps_line_under_the_banner_is_listed_by_the_words_the_agent_was_shown():
    """(the guard, review PF4d M2) "Grocerles" read at the place of the app's "Groceries" under SpringBoard-over: the
    app's line read again, so the picture still answers, and the line is listed by the words the agent was shown."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.front_now = Front(FRONT_OVER, SHOP)
        s.runner_picture = picture(plate=True)
        trees = s.tree_reads()
        s.runner_text = [LINES[0], *BANNER, ocr.Seen("Grocerles", BELOW[0].rect, 1.0), *BELOW[1:]]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert s.tree_reads() == trees and not leaked(r["text"]), r["text"]
        assert '"Groceries"' in r["text"] and "Grocerles" not in r["text"] and '"Fruit"' in r["text"], r["text"]
    run(go)


def test_L1_a_letter_misread_inside_a_timers_frame_keeps_the_cut_above_the_app_and_lists_the_shown_words():
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said = (session_module.BANNER_OVER, TIMER_FRAME)
        s.runner_text = [LINES[0], *PILL, BELOW[0], ocr.Seen("Frult", BELOW[1].rect, 1.0), BELOW[2]]
        r = await d.run_tool("a", "look", NOSHOT)
        view = d.control.client("a")
        await finish(stop, task)
        assert '"Fruit"' in r["text"] and "Frult" not in r["text"] and '"Bread"' in r["text"], r["text"]
        assert view.picture.veil.reach == 240.0, view.picture.veil
    run(go)


# ==== L2: a dropout's bound: at most STILL_MISSES reads AND STILL_DROPOUT s since the line was last read ====

from test_pf4_210 import AGE, DrawnSession, later, shows  # noqa: E402
from test_pf5_210 import COUNT, PLACE, POINTS  # noqa: E402

from tapwright import daemon as daemon_module  # noqa: E402
from tapwright import veil  # noqa: E402


def _header_dropout(step: float, dropped, bridged: bool, monkeypatch) -> list:
    """Looks every `step` s at a still header (as test_pf5_210 test_2), COUNT unread at the looks `dropped(n)` says;
    `bridged`: the stream's frames witness every place still between reads (StillWatch.bridges), so a gap longer
    than STILL_GAP keeps the runs."""
    if bridged:
        monkeypatch.setattr(daemon_module.StillWatch, "bridges", lambda self, now: True)

    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        out = []
        t, n = 0.0, 0
        while t <= 3 * AGE:
            missing = dropped(n)
            s.runner_text = [LINES[0], PLACE, POINTS, *([] if missing else [COUNT]), *BELOW]
            s.unread = [COUNT] if missing else []
            r = await d.run_tool("a", "look", NOSHOT)
            out.append((t, shows(r, POINTS)))
            later(d, step)
            t += step
            n += 1
        await finish(stop, task)
        return out
    return run(go)


def test_L2_two_misses_bridged_by_the_stream_past_the_time_bound_begin_the_block_anew(monkeypatch):
    """Reads 4 s apart (the stream bridging the gaps): two reads in a row miss COUNT, the second 8 s after it was last
    read, past STILL_DROPOUT (6 s): its run isn't carried, so read again it is new and its block begins anew (before
    PF5b the missed reads moved `last` and the run went on for any span the stream bridged)."""
    log = _header_dropout(4.0, lambda n: n in (3, 4), True, monkeypatch)
    assert any(points for t, points in log if t < 12.0), log  # (the block held still and was shown before)
    assert not any(points for t, points in log if 20.0 <= t < 20.0 + AGE - 4.0), log


def test_L2_one_miss_at_s2a4s_pace_keeps_the_age(monkeypatch):
    """(the guard, s2a4: reads 1.8 s apart, "home V" missing from single reads) the age survives each single miss."""
    log = _header_dropout(1.8, lambda n: n % 4 == 3, False, monkeypatch)
    shown = [t for t, points in log if points]
    assert shown and shown[0] <= AGE + 1.8, log
    assert all(points for t, points in log if t >= shown[0]), log


def test_L2_the_bound_is_two_reads_and_two_gaps():
    assert veil.STILL_MISSES == 2 and veil.STILL_DROPOUT == veil.STILL_MISSES * veil.STILL_GAP


# ==== re-check L3: the timer path after an answer that read no text keeps a lookalike line's letters out ====

def test_L3_after_an_unread_answer_a_lookalike_line_under_a_timer_is_never_listed_by_its_own_words():
    """The last answer read no text (its lines empty; the answer before it is the base): the timer path's bound must
    not take a line the one-letter tolerance accepts against that base as the app's, since no words the agent was shown
    replaced its own. Made-up words."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        mine = ocr.Seen("Meet Sam at five", (24.0, 330.0, 200.0, 20.0), 1.0)
        theirs = ocr.Seen("Meet Sal at five", (24.0, 330.0, 200.0, 20.0), 1.0)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW, mine], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.runner_text = session_module.Unanswered("no answer")
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said = (session_module.BANNER_OVER, TIMER_FRAME)
        s.runner_text = [LINES[0], *PILL, *BELOW, theirs]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert "Sal" not in r["text"], r["text"]
    run(go)


def test_L3_guard_with_the_last_answer_read_the_shown_words_are_listed():
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        mine = ocr.Seen("Meet Sam at five", (24.0, 330.0, 200.0, 20.0), 1.0)
        theirs = ocr.Seen("Meet Sal at five", (24.0, 330.0, 200.0, 20.0), 1.0)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW, mine], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said = (session_module.BANNER_OVER, TIMER_FRAME)
        s.runner_text = [LINES[0], *PILL, *BELOW, theirs]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert "Sal" not in r["text"] and "Meet Sam at five" in r["text"], r["text"]
    run(go)