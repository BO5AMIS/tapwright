"""2.1.0 round PF5: phone session 2's findings and the release review's (BRIEF-PF5). Every banner word is made up; no
real app is named."""
import asyncio

from test_daemon import finish, make, started
from test_picture_first_210 import LINES, SHOP
from test_pf4_210 import ShotSession
from test_veil_210 import BANNER, BELOW, picture
from test_veil_210b import NOSHOT, leaked

from tapwright import daemon as daemon_module
from tapwright import ocr
from tapwright import session as session_module
from tapwright.session import Front, FRONT_OVER


def run(go):
    return asyncio.run(go())


# ==== 1: a look under a banner answers from the picture (s2a1 #21 #26-28 #42: 5.6-11.6 s on the tree path) ====

# (s2a1: "LEGO" @62,213 30x14, its centre on the band's edge, read in some reads and not in others)
EDGE = ocr.Seen("Tiles", (62.0, 213.0, 30.0, 14.0), 1.0)
# a line of a layer's lying across the band's edge (made up; never listed)
EDGE_SECRET = ocr.Seen("Code 4417", (62.0, 213.0, 90.0, 14.0), 1.0)


async def _looked(s, d, text):
    """The agent's look at the app with no banner, then SpringBoard over the app with a banner's plate."""
    s.runner_text, s.runner_picture = [LINES[0], *text], picture(plate=False)
    await d.run_tool("a", "look", NOSHOT)
    s.front_now = Front(FRONT_OVER, SHOP)
    s.runner_picture = picture(plate=True)


def test_1_a_line_on_the_bands_edge_the_ocr_missed_under_the_banner_still_answers_from_the_picture():
    """(s2a1 #21, #42) the last answer listed a line lying across the band's edge; the read under the banner missed
    it. The lines wholly below the band are all there: the picture answers, the band cut."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        await _looked(s, d, [EDGE, *BELOW])
        trees = s.tree_reads()
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert s.tree_reads() == trees and not leaked(r["text"]) and '"Groceries"' in r["text"], r["text"]
        assert daemon_module.VEIL_TOP in r["text"], r["text"]
    run(go)


def test_1_a_new_line_on_the_bands_edge_under_the_banner_is_cut_not_sent_to_the_tree():
    """(s2a1 #26) the read under the banner finds a line across the band's edge the last answer didn't list: it is
    the band's (cut whole under the banner, the picture painted down to its bottom), not a reason for the tree."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        await _looked(s, d, list(BELOW))
        trees = s.tree_reads()
        s.runner_text = [LINES[0], *BANNER, EDGE_SECRET, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        view = d.control.client("a")
        await finish(stop, task)
        assert s.tree_reads() == trees and '"Groceries"' in r["text"], r["text"]
        assert "4417" not in r["text"] and not leaked(r["text"]), r["text"]
        assert view.picture.veil.reach >= EDGE_SECRET.rect[1] + EDGE_SECRET.rect[3], view.picture.veil
        assert not any("4417" in line.text for line in view.picture.lines.values())
    run(go)


def test_1_a_line_on_the_bands_edge_the_last_answer_listed_is_cut_under_the_banner_too():
    """Under the banner nothing across the band's edge is listed, read again or not (one rule for the band)."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        await _looked(s, d, [EDGE, *BELOW])
        s.runner_text = [LINES[0], *BANNER, EDGE, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert '"Tiles"' not in r["text"] and '"Groceries"' in r["text"], r["text"]
    run(go)


def test_1_a_line_read_a_letter_otherwise_below_the_band_still_answers_from_the_picture():
    """(review PF4d M2: "Grocery" / "Grocel" in session 1's logs) one matcher both ways, a letter's misread allowed."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        await _looked(s, d, list(BELOW))
        trees = s.tree_reads()
        wobble = ocr.Seen("Grocerles", BELOW[0].rect, 1.0)
        s.runner_text = [LINES[0], *BANNER, wobble, *BELOW[1:]]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert s.tree_reads() == trees and not leaked(r["text"]) and '"Fruit"' in r["text"], r["text"]
    run(go)


def test_1_after_a_tree_answer_with_its_text_the_next_look_under_the_banner_answers_from_the_picture():
    """(s2a1 #27, #28) a look that the tree answered (its text read from the picture as o refs) left no picture answer
    to compare with, so every later look under the same banner went to the tree too. The lines that answer listed
    are what the agent was shown: they are the reference."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
        await d.run_tool("a", "look", {"screenshot": False, "ocr": True})  # (the tree, its text with it)
        s.front_now = Front(FRONT_OVER, SHOP)
        s.runner_picture = picture(plate=True)
        trees = s.tree_reads()
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert s.tree_reads() == trees and not leaked(r["text"]) and '"Fruit"' in r["text"], r["text"]
    run(go)


def test_1_a_tree_answers_text_from_before_an_action_is_no_reference():
    """(the guard) the reference is the screen as the agent's last answer showed it: an action since (a new
    generation) leaves none, and the tree answers."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
        await d.run_tool("a", "look", {"screenshot": False, "ocr": True})
        d.control.generation += 1  # (someone's action since)
        s.front_now = Front(FRONT_OVER, SHOP)
        s.runner_picture = picture(plate=True)
        trees = s.tree_reads()
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert s.tree_reads() > trees and not leaked(r["text"]), r["text"]
    run(go)


# ==== 2: a still header's age survives the phone's text reading dropping a line now and then (s2a4) ====

from test_pf4_210 import AGE, STEP, DrawnSession, later, shows  # noqa: E402

# (s2a4: "Platinum" @333,76 68x15 over "1167" @352,95 27x12, one block; "home V" @74,84 on the row beside them)
POINTS = ocr.Seen("Gold tier", (300.0, 60.0, 68.0, 15.0), 1.0)
COUNT = ocr.Seen("1167", (318.0, 79.0, 27.0, 12.0), 1.0)
PLACE = ocr.Seen("Home address", (60.0, 66.0, 120.0, 16.0), 1.0)


async def _header_looks(dropped, seconds=3 * AGE):
    """Looks every 1.5 s at a still header; at the looks `dropped(n)` says, the OCR leaves COUNT out (it is drawn all
    the same). Returns [(t, POINTS shown, COUNT shown, COUNT read)]."""
    s = DrawnSession()
    d = make(s)
    stop, task = await started(d)
    out = []
    t, n = 0.0, 0
    while t <= seconds:
        missing = dropped(n)
        s.runner_text = [LINES[0], PLACE, POINTS, *([] if missing else [COUNT]), *BELOW]
        s.unread = [COUNT] if missing else []
        r = await d.run_tool("a", "look", NOSHOT)
        out.append((t, shows(r, POINTS), shows(r, COUNT), not missing))
        later(d, STEP)
        t += STEP
        n += 1
    await finish(stop, task)
    return out


def test_2_a_header_line_the_ocr_drops_every_third_read_still_proves_its_block_from_8_s():
    """(s2a4: the band unproven in 58 of 60 looks over 70 s) one line of the header's block is missing from every
    third read: each time it came back as new, the block began again and never held 8 s."""
    log = run(lambda: _header_looks(lambda n: n % 3 == 2))
    shown = [t for t, points, _, _ in log if points]
    assert shown and shown[0] <= AGE + STEP, log
    # (CodeRabbit, PR #32) and hidden until it qualifies: neither line shown before AGE
    assert not any(points or count for t, points, count, _ in log if t < AGE), log
    assert all(points for t, points, _, _ in log if t >= shown[0]), log  # (and stays shown)
    assert all(count == read for t, _, count, read in log if t >= shown[0]), log


def test_2_two_reads_in_a_row_without_the_line_are_tolerated():
    log = run(lambda: _header_looks(lambda n: n in (3, 4, 9, 10)))
    shown = [t for t, points, _, _ in log if points]
    assert shown and shown[0] <= AGE + STEP, log


def test_2_three_reads_in_a_row_without_the_line_begin_the_block_anew():
    """(the bound) missing from STILL_MISSES + 1 reads in a row: the line is new again when read, judged as any line
    new to the band is (as before PF5: it appeared, its block is cut)."""
    log = run(lambda: _header_looks(lambda n: 7 <= n <= 9))
    back = 10 * STEP
    assert not any(points for t, points, _, _ in log if back <= t < back + AGE - STEP), log


def test_2_a_line_that_left_its_place_for_a_read_begins_anew():
    """(the guard) the line not drawn at all for one read (the pixels around its box changed: it left, or something
    covered it), then back with the same words: no age carried across."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        log = []
        t, n = 0.0, 0
        while t <= 3 * AGE:
            gone = n == 7
            s.runner_text = [LINES[0], PLACE, POINTS, *([] if gone else [COUNT]), *BELOW]
            s.unread = []
            r = await d.run_tool("a", "look", NOSHOT)
            log.append((t, shows(r, POINTS)))
            later(d, STEP)
            t += STEP
            n += 1
        await finish(stop, task)
        back = 8 * STEP
        assert not any(points for t, points in log if back <= t < back + AGE - STEP), log
    run(go)


def test_2_a_banners_line_never_gains_age_from_an_earlier_sighting_of_its_place():
    """A banner's line is new words: an app line dropped from a read at the same place lends it nothing; and it never
    shows (privacy)."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        t, n = 0.0, 0
        while t <= 3 * AGE:
            banner = 5 <= n <= 6
            s.runner_text = [LINES[0], PLACE, POINTS, *(BANNER if banner else [COUNT]), *BELOW]
            s.unread = [COUNT] if banner else []
            r = await d.run_tool("a", "look", NOSHOT)
            assert not leaked(r["text"]), (t, r["text"])
            later(d, STEP)
            t += STEP
            n += 1
        await finish(stop, task)
    run(go)


# ==== 3: a timer's banner (a pill at the top; its hit frame 490 pt tall) cut only the layer and the band (s2a3) ====

# (round G/K: SpringBoard's `Other` [11, 11, 408, 490] on a 430 x 932 screen, at the fakes' 400 x 800 scale)
TIMER_FRAME = [10.0, 10.0, 380.0, 420.0]
PILL = [ocr.Seen("Pasta timer", (60.0, 30.0, 120.0, 18.0), 1.0), ocr.Seen("Stop", (300.0, 30.0, 40.0, 18.0), 1.0)]
LOWER = [ocr.Seen("Order again", (24.0, 470.0, 120.0, 20.0), 1.0)]


def test_3_a_timers_tall_hit_frame_over_an_app_seen_below_the_band_cuts_only_above_it():
    """(s2a3 #13-#57) the clock's hit test said SpringBoard's frame [11, 11, 408, 490] is over the app (a timer
    ringing); what it draws is a pill at the top. The app's lines below the band, read again at their places, show
    the layer doesn't reach them: they are listed, and (PF5b, review PF5 M1) the cut ends at the top of the first of
    them (Groceries at 240): what lies between the band and it may be the layer's."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW, *LOWER], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said = (session_module.BANNER_OVER, TIMER_FRAME)
        s.runner_text = [LINES[0], *PILL, *BELOW, *LOWER]
        r = await d.run_tool("a", "look", NOSHOT)
        view = d.control.client("a")
        await finish(stop, task)
        assert '"Groceries"' in r["text"] and '"Fruit"' in r["text"] and '"Bread"' in r["text"], r["text"]
        assert "Pasta" not in r["text"] and '"Stop"' not in r["text"], r["text"]
        # (CodeRabbit, PR #32) both bounds: the cut reaches the first app line read again (240), never short of it, and
        # the picture is painted down to the frame's bottom (the app's listed lines kept: test_cr32_210)
        assert view.picture.veil.reach == 240, view.picture.veil
        assert view.picture.veil.paint_to >= TIMER_FRAME[1] + TIMER_FRAME[3], view.picture.veil
    run(go)


def test_3_the_layers_own_line_below_the_band_is_still_cut():
    """(the guard) a layer that does reach below the band (its line at 300 pt, the app's lines there hidden): it ends
    above the highest of the app's lines read again, and its own line above that is cut."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW, *LOWER], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said = (session_module.BANNER_OVER, TIMER_FRAME)
        stop_line = ocr.Seen("Repeat Pasta", (40.0, 300.0, 200.0, 20.0), 1.0)
        s.runner_text = [LINES[0], *PILL, stop_line, BELOW[2], *LOWER]  # (Groceries, Fruit under the layer)
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert "Pasta" not in r["text"] and '"Bread"' in r["text"], r["text"]
    run(go)


def test_3_with_no_earlier_answer_the_frame_bounds_the_cut_as_before():
    """(the guard) nothing shows the layer is shorter than its frame: cut to the frame's bottom."""
    async def go():
        s = ShotSession()
        s.clock_said = (session_module.BANNER_OVER, TIMER_FRAME)
        s.runner_text, s.runner_picture = [LINES[0], *PILL, *BELOW, *LOWER], picture(plate=False)
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert "Pasta" not in r["text"] and '"Groceries"' not in r["text"] and '"Order again"' in r["text"], r["text"]
    run(go)


def test_3_every_look_while_it_rings_and_one_with_no_clock_word_keep_the_band_cut_only():
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW, *LOWER], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.runner_text = [LINES[0], *PILL, *BELOW, *LOWER]
        for said in ((session_module.BANNER_OVER, TIMER_FRAME),) * 3 + (None,):
            s.clock_said = said
            r = await d.run_tool("a", "look", NOSHOT)
            assert '"Groceries"' in r["text"] and "Pasta" not in r["text"] and '"Stop"' not in r["text"], (said, r)
        await finish(stop, task)
    run(go)


# ==== 4: a look writes a trace line (TAPWRIGHT_TRACE=1): its answer, its cut, why a look under SpringBoard went to the tree ====

import json  # noqa: E402

from tapwright import trace  # noqa: E402


def _traced_looks(tmp_path, on=True):
    path = tmp_path / "trace.jsonl"

    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        if on:
            trace.enable(path)
        try:
            s.front_now = Front(FRONT_OVER, SHOP)  # (no answer of the app yet: the tree answers)
            s.runner_picture = picture(plate=True)
            s.runner_text = [LINES[0], *BANNER, *BELOW]
            await d.run_tool("a", "look", NOSHOT)
            s.front_now = Front(daemon_module.session_module.FRONT_APP, SHOP)
            s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
            await d.run_tool("a", "look", NOSHOT)
            s.front_now = Front(FRONT_OVER, SHOP)
            s.runner_text, s.runner_picture = [LINES[0], *BANNER, *BELOW], picture(plate=True)
            await d.run_tool("a", "look", NOSHOT)
        finally:
            trace.disable()
            await finish(stop, task)
    run(go)
    return path


def test_4_each_look_writes_its_answer_its_cut_and_the_failed_check(tmp_path):
    path = _traced_looks(tmp_path)
    looks = [line for line in trace.load(path) if line.get("tool") == "look"]
    assert [line["kind"] for line in looks] == ["look"] * 3, looks
    assert [line.get("answer") for line in looks] == ["tree", "picture", "picture"], looks
    assert looks[0].get("over") == "no answer", looks[0]
    assert "over" not in looks[1] and "over" not in looks[2], looks
    veil = looks[2]["veil"]
    assert set(veil) == {"why", "cut", "reach", "whole"} and veil["cut"] >= 2 and veil["reach"] >= 220, veil
    assert "returned" in looks[0]["phases"]
    raw = path.read_text(encoding="utf-8")
    assert not any(word in raw for word in ("Someone", "station", "Groceries", "Fruit", "Bread")), raw  # (no text)
    json.loads(raw.splitlines()[0])


def test_4_with_the_trace_off_nothing_is_written(tmp_path):
    path = _traced_looks(tmp_path, on=False)
    assert not path.exists()


# ==== 5: release review M2: a read cut at a budget under 1 s (the probe, the short read) is no CUT ====

from tapwright.session import AppSpeed  # noqa: E402


def test_5_a_mid_speed_app_is_learned_fast_by_a_whole_read_after_short_cut_ones():
    """(the review's R1, now the other way) an app that reads whole in 0.6 s, its 0.7 s probe cut right after a launch
    and every 0.5 s short read cut: those say nothing of the 1 s rule; one whole 0.6 s read makes it fast."""
    speed = AppSpeed()
    speed.note("app", False, 700.0, budget_ms=700)  # (the probe, cut)
    assert speed.known("app") and not speed.fast("app") and speed.kinds("app") == []  # (known: no probe again)
    speed.note("app", False, 520.0, budget_ms=500)  # (the short read, cut)
    assert speed.kinds("app") == [] and not speed.fast("app")
    speed.note("app", True, 600.0, normal=True, budget_ms=3000)  # (an {id} target's read: whole within 1 s)
    assert speed.fast("app") and speed.kinds("app") == ["f"]
    speed.note("app", False, 520.0, budget_ms=500)  # (the next short read, cut again: still fast)
    assert speed.fast("app") and speed.kinds("app") == ["f"]
    speed.note("app", True, 450.0, budget_ms=500)  # (a whole short read counts)
    assert speed.kinds("app") == ["f", "f"]


def test_5_a_cut_at_a_budget_of_1_s_or_more_still_counts():
    speed = AppSpeed()
    speed.note("app", False, 1500.0, budget_ms=1500)
    assert speed.kinds("app") == ["c"] and not speed.fast("app")
    speed.note("app", True, 300.0)
    speed.note("app", False, 3000.0, normal=True, budget_ms=3000)
    assert speed.kinds("app") == ["c", "f", "c"] and speed.proven_slow("app") and not speed.fast("app")
    speed.note("app", False, None)  # (no budget known: as before)
    assert speed.kinds("app") == ["f", "c", "c"]


def test_5_a_short_cut_is_not_saved_and_a_new_service_probes_again(tmp_path):
    path = tmp_path / "speed.json"
    speed = AppSpeed(path=path)
    speed.note("app", False, 700.0, budget_ms=700)
    speed.save()
    assert not AppSpeed(path=path).known("app")


# ==== 6: release review L1: a picture answer's o refs are of the screen as of before its read ====

def test_6_an_action_during_the_picture_read_makes_the_answers_refs_stale():
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        plain = s.read_text_and_picture
        was = []

        async def read(level="accurate", width=None):
            was.append(d.control.generation)
            got = await plain(level, width)
            d.control.generation += 1  # (a person's tap lands while the text is read)
            return got
        s.read_text_and_picture = read
        r = await d.run_tool("a", "look", NOSHOT)
        view = d.control.client("a")
        await finish(stop, task)
        assert '"Groceries"' in r["text"] and was, r["text"]
        assert view.ocr_gen == was[-1] < d.control.generation and view.picture.gen == was[-1]
    run(go)
