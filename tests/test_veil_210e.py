"""Tapwright 2.1.0, round PF2e (review PF2d): the age rule, made airtight. A top-band line is proven by age only when it
was seen at its place in every read of the app since its first sighting, OWN_AGE (8) s or more ago, with no layer signal,
and as a group (a line with an unproven neighbour within APPEARED_NEAR is not proven); a whole layer read between resets
every sighting; a line is forgotten when it leaves (proven or not); one letter misread doesn't restart it. The status bar
is marked hidden only by the front app's own element at the clock; a layer known from a hit frame or SpringBoard's
banner in a tree answer is kept with no clock word, also across `look {"elements": "all"}`; the tree proves a line only
by an element saying its words whole with a frame that holds its box; a step's `expect` on a slow app's picture waits
OWN_AGE + 1 s.

The reviewer's runs (R1, R1b, R2, R3, R3b, R6, R8, R8b, R9, R10, R11, R12, R13, R14, R15, R16, B1, C1, C2) are here as
tests of the fixed behaviour, or (R15, R16, C1, C2) as the costs they pin; then the reviewer's sixteen mutations no test
caught. Every banner word is made up. Not paced (conftest.paced): time between sightings is said with Daemon._own_skew."""
import asyncio
import io
import time

import pytest
from PIL import Image

from fakes import button, still_frame
from test_daemon import finish, make, started
from test_picture_first_210 import LATE_XML, LINES, SHOP, PictureSession
from test_veil_210 import BANNER, BELOW, PREVIEW, SENDER, H, W, jpeg, picture, texts
from test_veil_210b import NOSHOT, TITLE, leaked
from test_veil_210d import APP, CLEAR, OTHER, STATIC, fast, grey, later, own, proven, px

from tapwright import batch, ui, veil
from tapwright import daemon as daemon_module
from tapwright import ocr
from tapwright import session as session_module
from tapwright.control import Refused

AGE = daemon_module.OWN_AGE
SECOND = ocr.Seen("code 4471 for the station", (64.0, 84.0, 240.0, 18.0), 1.0)  # the same sender's next preview
CALL = [ocr.Seen("Someone Private", (64.0, 62.0, 180.0, 18.0), 1.0), ocr.Seen("station mobile", (64.0, 84.0, 100.0, 18.0), 1.0)]
BANNER_SOURCE = f'<x identifier="{session_module.BANNER_ID}"/>'


def run(go):
    asyncio.run(go())


@pytest.fixture(autouse=True)
def quick_bonus(monkeypatch):
    monkeypatch.setattr(daemon_module, "BONUS_DELAY", 0.01)


def read(d, lines, picture_now=True, clock=None, agent="a"):
    """One read of the app that is no answer (a poll's), by `agent`: its veil, and the sightings it leaves."""
    token = daemon_module._CALLER.set(agent)
    try:
        seen = daemon_module.TextRead.of(list(lines), jpeg(picture()) if picture_now else None, clock)
        return d._veil_now(d._picture_lines(list(lines)), seen, view=d.control.client(agent))
    finally:
        daemon_module._CALLER.reset(token)


def shown(r, words="Fresh Market") -> bool:
    return f'"{words}"' in r["text"]


# ---- decision 1: stayed in every read, proven as a group, a whole layer resets ----

def test_R1_two_banners_of_one_sender_with_no_read_between_are_cut():
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], *BANNER, *BELOW]  # (banner 1: no plate, no clock word)
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"])
        later(d, AGE + 2.0)  # (banner 1 left, the same sender's banner 2 shows; no read between)
        s.runner_text = [LINES[0], SENDER, SECOND, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and not leaked(texts(d)) and daemon_module.VEIL_UNPROVEN in r["text"]
        # (CodeRabbit, PR #32: both sightings are there, the sender's and the preview's, seen anew together)
        assert len(own(d)) == 2 and all(o.first == own(d)[0].first for o in own(d)), own(d)
        later(d, AGE - 1.0)
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"])
        await finish(stop, task)
    run(go)


def test_R1b_the_same_across_a_tap_that_opens_another_screen():
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        later(d, AGE + 2.0)
        s.runner_text = [LINES[0], SENDER, SECOND, *OTHER[1:]]
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert not leaked(r["text"]) and not leaked(texts(d))
        await finish(stop, task)
    run(go)


def test_the_group_rule_an_aged_line_with_an_unproven_neighbour_is_cut_a_far_one_is_not():
    d = make(PictureSession())
    aged = veil.marks([SENDER, TITLE])
    sender_title = [LINES[0], SENDER, SECOND, *BELOW]
    found = d._veil(d._picture_lines(sender_title), jpeg(picture()), own=aged)
    assert found.covers(SENDER.rect) and found.covers(SECOND.rect)  # (SECOND 22 pt below: the group is cut)
    far = ocr.Seen("Deals", (300.0, 190.0, 60.0, 18.0), 1.0)  # (128 pt below the title: no neighbour)
    found = d._veil(d._picture_lines([LINES[0], TITLE, far, *BELOW]), jpeg(picture()), own=veil.marks([TITLE]))
    assert not found.covers(TITLE.rect) and found.covers(far.rect)
    # (a neighbour proven by the tree counts as proven: the aged line stays)
    tree = ((veil.digest(ui.norm_text(SECOND.text)), (60.0, 80.0, 300.0, 26.0)),)
    found = d._veil(d._picture_lines(sender_title), jpeg(picture()), own=aged, tree=tree)
    assert not found.covers(SENDER.rect) and not found.covers(SECOND.rect)


def test_R12_notification_center_between_resets_every_sighting_of_every_app():
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)  # (banner 1, no sign: a first sighting)
        view = d.control.client("a")
        view.own_top["com.example.other"] = (daemon_module.OwnLine(veil.own_mark(TITLE), 0.0, True),)
        later(d, 3.0)
        s.clock_said = (session_module.BANNER_OVER, [0, 0, 400, 800])  # (Notification Center, other words)
        s.runner_text = [LINES[0], ocr.Seen("Earlier today", (40.0, 300.0, 200.0, 18.0), 1.0)]
        await d.run_tool("a", "look", NOSHOT)
        assert view.own_top == {}
        s.clock_said, s.banner_said = None, None
        later(d, AGE)
        s.runner_text = [LINES[0], SENDER, SECOND, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"])
        await finish(stop, task)
    run(go)


def test_a_poll_that_doesnt_show_the_line_ends_its_sighting():
    """(decisions 1 and 5) a wait's polls are reads of the chain: one poll without the line (the banner left a moment)
    and the next sighting is a first one, however old the first was."""
    d = make(PictureSession())
    with_banner = [LINES[0], *BANNER, *BELOW]
    read(d, with_banner)
    later(d, 3.0)
    read(d, [LINES[0], *BELOW])  # (a poll: gone)
    later(d, AGE)
    found = read(d, with_banner)
    assert found.covers(SENDER.rect) and found.covers(PREVIEW.rect)
    assert len(own(d)) == 2 and all(d._own_now() - o.first < 1.0 for o in own(d)), own(d)  # (both, seen anew)
    later(d, AGE)
    assert not read(d, with_banner).covers(SENDER.rect)  # (the documented hole: a banner that stays AGE s at one place)


def test_a_read_with_no_capture_ends_a_sighting_it_doesnt_show_and_learns_nothing():
    d = make(PictureSession())
    read(d, list(APP))
    later(d, AGE)
    read(d, list(OTHER), picture_now=False)  # (no capture: nothing judged, but the title wasn't there)
    assert own(d) == ()
    read(d, list(APP), picture_now=False)
    assert own(d) == ()  # (a read with no capture learns nothing)


def test_a_sign_near_a_line_ends_its_sighting():
    d = make(PictureSession())
    tab = ocr.Seen("Deals", (300.0, 120.0, 60.0, 18.0), 1.0)
    read(d, [*APP, tab])
    later(d, AGE)
    read(d, [*APP, tab], clock=(session_module.BANNER_OVER, [8, 56, 384, 30]))  # (the frame's rows 44-98, padded)
    assert own(d) == ()  # (the title under it, the tab 30 pt below it: both gone)


# ---- decision 2: proof doesn't outlive the line ----

def test_R2_a_line_once_proven_is_no_standing_permit():
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        later(d, AGE + 0.5)
        r = await d.run_tool("a", "look", NOSHOT)
        assert leaked(r["text"])  # (the documented hole: a banner no sign sees that rests AGE s at one place)
        s.runner_text = list(OTHER)  # (the agent moves on; the banner left)
        later(d, 3.0)
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert own(d) == ()  # (forgotten when it left)
        later(d, 600.0)
        s.runner_text = [LINES[0], SENDER, SECOND, *BELOW]
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert not leaked(r["text"]) and not leaked(texts(d))
        await finish(stop, task)
    run(go)


def test_a_line_at_another_place_is_another_sighting():
    """(review PF2d mutations: a sighting is the same one only at its place, its words alone don't keep it)"""
    d = make(PictureSession())
    read(d, list(APP))
    later(d, AGE)
    lower = ocr.Seen("Fresh Market", (150.0, 90.0, 100.0, 22.0), 1.0)  # (30 pt lower)
    found = read(d, [LINES[0], lower, *BELOW])
    assert found.covers(lower.rect) and len(own(d)) == 1 and d._own_now() - own(d)[0].first < 1.0


# ---- decision 3: the clock's mark ----

def test_R8_another_process_at_the_clock_marks_no_app():
    async def go():
        s = PictureSession()
        s.runner_text = list(APP)
        d = make(s)
        stop, task = await started(d)
        plain = s.clock_layer
        bundles = iter(("com.apple.Spotlight", "com.apple.siri", "com.example.another"))

        async def others_point():
            s.clock_app_bundle = next(bundles)  # (a verified element of another process at the clock)
            return await plain()
        s.clock_layer = others_point
        for _ in range(3):
            await d.run_tool("a", "look", NOSHOT)
        assert d._clock_hidden == {} and s.clock_asks == 3
        await finish(stop, task)
    run(go)


def test_R8b_the_mark_goes_to_the_front_app_of_the_picture_read():
    async def go():
        s = PictureSession()
        s.runner_text = list(APP)
        d = make(s)
        stop, task = await started(d)
        plain = s.clock_layer

        async def apps_point():
            s.clock_app_bundle = SHOP
            return await plain()
        s.clock_layer = apps_point
        s.app = ("Other", "com.example.before")  # (the app the session read last; the picture read is of SHOP)
        await d.run_tool("a", "look", NOSHOT)
        assert sorted(d._clock_hidden) == [SHOP]
        left = d._clock_hidden[SHOP] - time.monotonic()
        assert daemon_module.CLOCK_HIDDEN_FOR - 5.0 < left <= daemon_module.CLOCK_HIDDEN_FOR  # (an end: 300 s)
        await finish(stop, task)
    run(go)


def test_a_slow_nothing_or_a_stale_answer_marks_no_app():
    async def go():
        s = PictureSession()
        s.runner_text = list(APP)
        d = make(s)
        stop, task = await started(d)
        s.clock_app_bundle = SHOP  # (an earlier question's answer: reset before this one is asked)
        await d.run_tool("a", "look", NOSHOT)  # (the clock says nothing: a slow "nothing" says no word)
        await d.run_tool("a", "look", NOSHOT)
        assert d._clock_hidden == {} and s.clock_asks == 2
        await finish(stop, task)
    run(go)


def test_an_unverified_answer_at_the_clock_marks_nothing():
    async def go():
        s = session_module.Session(object())
        s.tw_version, s.screen, s.turn = 16, (W, H), 0

        async def hit_once(xy, deadline, where, wait=None, sets_quiet=True):
            return "answer", {"value": {"identity": "guessed", "b": SHOP, "t": "XCUIElementTypeOther",
                                        "r": [0, 0, W, H]}}, 0.03
        s._hit_once = hit_once
        s.clock_app_bundle = None
        await s.clock_layer()
        assert s.clock_app_bundle is None
    run(go)


def test_R9_a_calls_banner_after_a_slow_nothing_is_still_asked_and_kept():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        plain = s.clock_layer

        async def slow_nothing():
            s.clock_asks += 1
            return None  # (Session.clock_layer's answer to a slow "nothing": no word, no mark)
        s.clock_layer = slow_nothing
        await d.run_tool("a", "look", NOSHOT)
        s.clock_layer = plain
        s.clock_said = (session_module.BANNER_OVER, [8, 8, 384, 96])  # (it rings as a tap opens a screen)
        s.runner_text = [LINES[0], *CALL, *OTHER[1:]]
        asks = s.clock_asks
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert s.clock_asks == asks + 1 and not leaked(r["text"])
        s.clock_said, s.banner_said = None, None  # (no word: the runner held)
        for _ in range(3):
            later(d, AGE + 0.5)
            r = await d.run_tool("a", "look", NOSHOT)
            assert not leaked(r["text"]) and not leaked(texts(d)) and d.control.client("a").picture.veil.why == "kept"
        await finish(stop, task)
    run(go)


# ---- decision 4: a layer kept with no clock word, across a tree answer ----

def test_a_banners_hit_frame_is_kept_with_no_clock_word_until_the_clocks_clear(monkeypatch):
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.clock_said = (session_module.BANNER_OVER, [8, 56, 384, 73])  # (an ordinary banner's frame, not a tall one)
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and d.control.client("a").picture.veil.held == 56 + 73 + veil.PLATE_PAD
        monkeypatch.setattr(veil, "WITNESS_FOR", 0.0)
        monkeypatch.setattr(daemon_module, "VEIL_CARRY", 0.0)
        s.clock_said, s.banner_said = None, None
        s.runner_text = list(APP)  # (the banner left, or so the text says; no word from the clock)
        for _ in range(2):
            later(d, AGE + 0.5)
            r = await d.run_tool("a", "look", NOSHOT)
            assert not shown(r) and d.control.client("a").picture.veil.why == "kept"
        s.clock_said = CLEAR
        later(d, AGE)
        r = await d.run_tool("a", "look", NOSHOT)
        assert d.control.client("a").picture.veil.held == 0.0
        got = []
        for _ in range(3):
            later(d, AGE)
            got.append(shown(await d.run_tool("a", "look", NOSHOT)))
        assert got[-1]
        await finish(stop, task)
    run(go)


def test_R11_look_elements_all_keeps_the_carry(monkeypatch):
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], *CALL, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)  # (appeared: cut, carried)
        assert not leaked(r["text"])
        s.tree = [button("e1", "Groceries", "g", rect=(24, 240, 96, 20))]
        await d.run_tool("a", "look", {"elements": "all", **NOSHOT})
        view = d.control.client("a")
        assert view.picture is None and view.layer_kept is not None
        assert "Someone" not in repr(view.layer_kept) and "station" not in repr(view.layer_kept)
        monkeypatch.setattr(daemon_module, "VEIL_CARRY", 0.0)
        for _ in range(3):
            later(d, AGE + 0.5)
            r = await d.run_tool("a", "look", NOSHOT)
            assert not leaked(r["text"]) and not leaked(texts(d))
        await finish(stop, task)
    run(go)


def test_springboards_banner_in_a_tree_answer_keeps_the_band_cut_until_the_clocks_word(monkeypatch):
    monkeypatch.setattr(daemon_module, "VEIL_CARRY", 0.0)  # (the carry's own time over: only the clock's word lets go)

    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.last_source = BANNER_SOURCE  # (the tree answer held SpringBoard's banner)
        await d.run_tool("a", "look", {"elements": "all", **NOSHOT})
        s.last_source = None
        s.runner_text = [LINES[0], *CALL, *BELOW]  # (its lines in the picture now; no plate, no clock word)
        for _ in range(2):
            later(d, AGE + 0.5)
            r = await d.run_tool("a", "look", NOSHOT)
            assert not leaked(r["text"]) and d.control.client("a").picture.veil.why == "kept"
        s.clock_said = CLEAR
        s.runner_text = list(APP)
        later(d, AGE)
        await d.run_tool("a", "look", NOSHOT)
        assert d.control.client("a").picture.veil.why != "kept"  # (the clock's clear ends it)
        got = []
        for _ in range(3):  # (the title appeared after the layer: carried until a clear, then seen anew, then aged)
            later(d, AGE)
            got.append(shown(await d.run_tool("a", "look", NOSHOT)))
        assert got[-1] and not got[0]
        await finish(stop, task)
    run(go)


def test_an_answer_with_no_capture_keeps_the_held_layer():
    """(review PF2d mutation: a read with no capture forgets the held layer)"""
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.clock_said = (session_module.BANNER_OVER, [8, 56, 384, 73])
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said, s.banner_said = None, None
        from fakes import NO_PICTURE
        s.runner_picture = NO_PICTURE
        await d.run_tool("a", "look", NOSHOT)
        assert d.control.client("a").picture.veil.held == 56 + 73 + veil.PLATE_PAD
        s.runner_picture = None
        later(d, AGE + 0.5)
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and d.control.client("a").picture.veil.why == "kept"
        await finish(stop, task)
    run(go)


# ---- decision 6: the tree's proof, whole words in a frame that holds the line ----

def _tree_said(line: "ocr.Seen", label: str, frame: "tuple[float, float, float, float]") -> str:
    """A look whose top line `line` an element of the app's whole tree (`label`, `frame`) may prove: the tree read on the
    stream's frame of the very picture the look's text is read from (CodeRabbit, PR #32: with no frame kept, a tree's
    words prove nothing, and these tests passed whatever the label rules did). The look's answer."""
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], line, SECOND, *BELOW]
        d = make(s)
        stop, task = await started(d)
        view = d.control.client("a")
        view.read_frame = still_frame(d.hub, s)  # (the tree read on the picture the text comes from)
        d._tree_learn(view, SHOP, [ui.Element("e1", "other", label, "", "", frame)])
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        return r["text"]
    return asyncio.run(go())


ANN = ocr.Seen("Ann", (64.0, 62.0, 40.0, 18.0), 1.0)
STATION = ocr.Seen("Station", (64.0, 62.0, 80.0, 18.0), 1.0)


def test_R3_part_of_a_word_in_a_label_proves_nothing():
    assert '"Ann"' not in _tree_said(ANN, "Announcements and offers", (0.0, 50.0, 400.0, 60.0))
    # (the control: the same set-up with the label exactly its words, in a frame that holds it: proven)
    assert '"Ann"' in _tree_said(ANN, "Ann", (60.0, 56.0, 60.0, 30.0))


def test_R3b_a_whole_word_of_a_long_label_in_a_screen_tall_element_proves_nothing():
    text = _tree_said(STATION, "Nearest station, opening hours, map", (0.0, 0.0, 400.0, 800.0))
    assert '"Station"' not in text and not leaked(text), text  # (CodeRabbit, PR #32: the very line, by its case)
    # (the control: a label of its words alone in a frame of its size proves it; the preview beside it stays cut)
    text = _tree_said(STATION, "Station", (60.0, 56.0, 100.0, 30.0))
    assert '"Station"' in text and "4471" not in text, text


def test_the_tree_proves_its_whole_words_and_a_labels_own_lines_in_a_frame_that_holds_the_line():
    d = make(PictureSession())
    said = d._words_of([ui.Element("e1", "text", "Fresh Market", "", "", (140.0, 56.0, 120.0, 30.0)),
                        ui.Element("e2", "text", "Today\nFresh deals", "", "", (20.0, 150.0, 200.0, 50.0)),
                        ui.Element("e3", "text", "Fresh Market", "", "", (190.0, 62.0, 20.0, 18.0))])
    assert d._tree_proves(TITLE, said)
    assert d._tree_proves(ocr.Seen("Fresh deals", (24.0, 178.0, 100.0, 18.0), 1.0), said)  # (one of its lines)
    assert not d._tree_proves(ocr.Seen("Fresh", (24.0, 178.0, 40.0, 18.0), 1.0), said)
    narrow = d._words_of([ui.Element("e3", "text", "Fresh Market", "", "", (190.0, 62.0, 20.0, 18.0))])
    assert not d._tree_proves(TITLE, narrow)  # (a frame at the line's centre that doesn't hold its box)


def test_a_plain_fields_value_proves_its_line_a_secure_ones_never():
    d = make(PictureSession())
    said = d._words_of([ui.Element("e1", "input", "Search", "", "Fresh Market", (140.0, 56.0, 120.0, 30.0))])
    assert d._tree_proves(TITLE, said)
    said = d._words_of([ui.Element("e1", "input", "Search", "", "Fresh Market", (140.0, 56.0, 120.0, 30.0), secure=True)])
    assert not d._tree_proves(TITLE, said)


def test_R14_the_trees_words_are_kept_as_digests_only():
    d = make(PictureSession())
    view = d.control.client("a")
    d._tree_learn(view, SHOP, [ui.Element("e1", "input", "Card number", "", "4000 1234 5678 9010", (20.0, 300.0, 300.0, 40.0))])
    kept = repr(view.tree_words)
    assert "card number" not in kept and "4000" not in kept and len(view.tree_words[SHOP]) == 2


def test_the_trees_words_are_bounded():
    d = make(PictureSession())
    view = d.control.client("a")
    d._tree_learn(view, SHOP, [ui.Element(f"e{n}", "text", f"Row {n}", "", "", (0.0, n, 100.0, 10.0))
                               for n in range(daemon_module.TREE_KEEP + 50)])
    assert len(view.tree_words[SHOP]) == daemon_module.TREE_KEEP


def test_a_tree_proof_inside_a_signs_region_is_cut_first():
    async def go():
        s = PictureSession()
        s.runner_text = list(APP)
        d = make(s)
        stop, task = await started(d)
        d.control.client("a").read_frame = still_frame(d.hub, s)  # (PF2g: the tree was read on this picture)
        d._tree_learn(d.control.client("a"), SHOP, [ui.Element("e1", "text", "Fresh Market", "", "", (140.0, 56.0, 120.0, 30.0))])
        r = await d.run_tool("a", "look", NOSHOT)
        assert shown(r)
        s.clock_said = (session_module.BANNER_OVER, [8, 56, 384, 73])
        r = await d.run_tool("a", "look", NOSHOT)
        assert not shown(r)
        await finish(stop, task)
    run(go)


# ---- the guards on what the tree teaches (review PF2d L11 and its mutations) ----

def test_a_looks_whole_tree_with_springboards_banner_teaches_nothing():
    async def go():
        s = PictureSession()
        s.runner_text = list(APP)
        s.tree = [button("e1", "Fresh Market", "title", rect=(150, 60, 100, 22))]
        s.last_source = BANNER_SOURCE
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"elements": "all", **NOSHOT})
        assert d._tree_said(d.control.client("a"), SHOP) == ()
        s.last_source = None
        await d.run_tool("a", "look", {"elements": "all", **NOSHOT})
        assert d._tree_said(d.control.client("a"), SHOP) != ()
        await finish(stop, task)
    run(go)


def test_a_looks_tree_teaches_only_when_the_front_route_names_the_app():
    async def go():
        s = PictureSession()
        s.tree = [button("e1", "Fresh Market", "title", rect=(150, 60, 100, 22))]
        s.front_now = session_module.Front(session_module.FRONT_APP, "com.example.other")
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"elements": "all", **NOSHOT})
        assert d._tree_said(d.control.client("a"), SHOP) == ()
        await finish(stop, task)
    run(go)


def test_a_looks_cut_tree_teaches_nothing(monkeypatch):
    from test_vision_200 import feed_session
    monkeypatch.setattr(ocr, "reader", None)
    monkeypatch.setattr(ocr, "available", lambda: False)

    async def go():
        s = feed_session(tier="root", text=[])
        s.tree = [button("e1", "Fresh Market", "title", rect=(150, 60, 100, 22))]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        assert d._tree_said(d.control.client("a"), s.app[1]) == ()
        await finish(stop, task)
    run(go)


def test_an_actions_whole_tree_with_springboards_banner_teaches_nothing(monkeypatch):
    from test_vision_200 import feed_session
    monkeypatch.setattr(ocr, "reader", None)
    monkeypatch.setattr(ocr, "available", lambda: False)

    async def go():
        s = feed_session(tier="full", text=[])
        s.tree = [button("e1", "Fresh Market", "title", rect=(150, 60, 100, 22))]
        s.last_source = BANNER_SOURCE
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, "screenshot": False})
        assert d._tree_said(d.control.client("a"), s.app[1]) == ()
        await finish(stop, task)
    run(go)


def late_tree(extra: str = "", source_extra: str = "") -> "daemon_module.LateTree":
    xml = LATE_XML.replace("/></AppiumAUT>", f">{extra}</XCUIElementTypeApplication>{source_extra}</AppiumAUT>")
    return daemon_module.LateTree(SHOP, xml, None, 0.1, 0)


def test_a_late_tree_with_springboards_banner_proves_nothing(monkeypatch):
    d = make(PictureSession())
    late = late_tree(STATIC, f'<XCUIElementTypeOther identifier="{session_module.BANNER_ID}"/>')
    monkeypatch.setattr(d, "_late_for", lambda bundle: late if bundle == SHOP else None)
    assert d._tree_said(d.control.client("a"), SHOP) == ()


def test_a_new_late_tree_is_read_anew_not_the_last_ones_words(monkeypatch):
    d = make(PictureSession())
    first = late_tree(STATIC)
    monkeypatch.setattr(d, "_late_for", lambda bundle: first)
    assert d._tree_said(d.control.client("a"), SHOP) != ()
    other = late_tree()  # (another screen's late tree: no title)
    monkeypatch.setattr(d, "_late_for", lambda bundle: other)
    assert d._tree_said(d.control.client("a"), SHOP) == ()


# ---- decision 7: expect's wait, one misread letter ----

def test_R6_a_runs_expect_on_the_next_title_at_its_default_waits_for_the_age(monkeypatch):
    monkeypatch.setattr(daemon_module, "OWN_AGE", 0.4)  # (the rule's length, short here; the wait's polls are real)
    monkeypatch.setattr(daemon_module, "EXPECT_TOP_WAIT", 1.5)
    monkeypatch.setattr(batch, "EXPECT_DEFAULT", 0.5)

    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], ocr.Seen("Checkout done", (150.0, 60.0, 100.0, 22.0), 1.0), *OTHER[1:]]
        r = await d.run_tool("a", "run", {"steps": [{"tool": "tap", "target": {"x": 200, "y": 600},
                                                     "expect": {"text": "Checkout done"}}], **NOSHOT})
        assert r["text"].startswith("Ran 1 of 1"), r["text"]
        assert "the expect waited up to 1.5 s, not 0.5" in r["text"]
        await finish(stop, task)
    run(go)


def test_an_expect_with_its_own_timeout_or_on_a_fast_app_waits_as_given():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)  # (agent a's view: the slow app's picture)
        daemon_module._OUTER_TOOL.set("run")  # (as inside a run's step, where an expect is checked)
        assert d._expect_longer(d.control.client("b"), {"text": "Done"}) is None  # (no picture view)
        view = d.control.client("a")
        assert d._expect_longer(view, {"text": "Done"}) == {"text": "Done", "timeout": daemon_module.EXPECT_TOP_WAIT}
        assert d._expect_longer(view, {"text": "Done", "timeout": 1}) is None
        assert d._expect_longer(view, {"id": "done"}) is None
        fast(s)
        assert d._expect_longer(view, {"text": "Done"}) is None  # (a fast app: its tree says the title at once)
        assert daemon_module.EXPECT_TOP_WAIT == daemon_module.OWN_AGE + 1.0
        await finish(stop, task)
    run(go)


def test_R10_one_misread_letter_doesnt_restart_the_age_a_short_lines_does():
    async def go():
        s = PictureSession()
        deal = ocr.Seen("Deals", (300.0, 190.0, 60.0, 18.0), 1.0)
        s.runner_text = [*APP, deal]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        later(d, 3.0)
        s.runner_text = [LINES[0], ocr.Seen("Fresh Markel", tuple(TITLE.rect), 1.0), *BELOW,
                         ocr.Seen("Deats", (300.0, 190.0, 60.0, 18.0), 1.0)]
        r = await d.run_tool("a", "look", NOSHOT)
        assert "Markel" not in r["text"]  # (the misread itself isn't proven on its first reading)
        later(d, AGE - 2.5)
        s.runner_text = [*APP, deal]
        r = await d.run_tool("a", "look", NOSHOT)
        assert shown(r)  # (AGE + 0.5 s after the first sighting, one letter otherwise between)
        assert '"Deals"' not in r["text"]  # (5 characters: a misread restarts it)
        await finish(stop, task)
    run(go)


def test_the_misread_measure_is_one_edit_on_lines_of_six_or_more():
    def m(text):
        return veil.own_mark(ocr.Seen(text, (0.0, 0.0, 10.0, 10.0), 1.0))
    assert veil.alike(m("Fresh Market"), m("Fresh Markel"))  # (one changed)
    assert veil.alike(m("Fresh Market"), m("Fresh Markt"))  # (one left out)
    assert veil.alike(m("Fresh Market"), m("Fresh Markets"))  # (one added)
    assert not veil.alike(m("Fresh Market"), m("Fresh Mrkat"))  # (two)
    assert not veil.alike(m("Fresh Market"), m("resh Marketx"))  # (two, the same length)
    assert not veil.alike(m("Deals"), m("Deats"))  # (under MISREAD_MIN)
    assert "fresh" not in repr(m("Fresh Market"))


# ---- lows: back's words (L9), a fast app's picture (L12) ----

def test_B1_backs_words_while_its_control_is_unproven():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], ocr.Seen("Back", (16.0, 60.0, 60.0, 24.0), 1.0),
                         ocr.Seen("Order summary", (150.0, 60.0, 100.0, 22.0), 1.0), *OTHER[1:]]
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, "look": False})
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "back", {"look": False})
        said = str(e.value)
        assert e.value.code == "not_actionable" and said.startswith("no_action")
        assert "isn't shown yet" in said and "unproven" in said and "shows no back control" not in said
        assert "Order summary" not in said
        await finish(stop, task)
    run(go)


def test_a_fast_apps_picture_with_a_banners_plate_is_painted_with_no_sign():
    async def go():
        s = PictureSession()
        fast(s)
        s.tree = [button("e1", "Groceries", "g", rect=(24, 240, 96, 20))]
        plated = io.BytesIO()
        picture(plate=True).convert("RGB").save(plated, "PNG")

        async def screenshot_png():
            return plated.getvalue()
        s.screenshot_png = screenshot_png
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {})
        img = grey(r)
        assert px(img, 200, 90) < 30  # (the plate's box painted)
        assert px(img, 200, 400) > 120  # (below it: as taken)
        await finish(stop, task)
    run(go)


# ---- the costs, at an agent's real rhythm (unpaced twins, review PF2d's conftest.paced note) ----

def test_R15_an_agent_on_a_new_screen_every_call_4_s_apart_sees_no_title():
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        titles = ["Orders", "Payment", "Delivery", "Receipt", "Profile", "Settings"]
        got = 0
        for n, word in enumerate(titles):
            s.runner_text = [LINES[0], ocr.Seen(word, (150.0, 60.0, 100.0, 22.0), 1.0),
                             ocr.Seen(f"Row {n}a", (24.0, 300.0, 80.0, 20.0), 1.0)]
            r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
            got += shown(r, word)
            later(d, 4.0)
        assert got == 0  # (the cost: a title needs a read OWN_AGE s after its first, on a screen that stayed)
        await finish(stop, task)
    run(go)


def test_R16_going_back_to_a_screen_starts_its_title_again():
    async def go():
        s = PictureSession()
        s.runner_text = list(APP)
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        later(d, 2.0)
        s.runner_text = list(OTHER)
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        later(d, AGE)
        s.runner_text = list(APP)
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert not shown(r) and daemon_module.VEIL_UNPROVEN in r["text"]
        await finish(stop, task)
    run(go)


def test_C1_landscape_a_line_that_appeared_stays_cut(monkeypatch):
    monkeypatch.setattr(daemon_module, "VEIL_CARRY", 0.0)

    async def go():
        s = PictureSession()
        s.screen = (800.0, 400.0)
        play, menu = ocr.Seen("Play", (24.0, 300.0, 60.0, 20.0), 1.0), ocr.Seen("Menu", (124.0, 300.0, 60.0, 20.0), 1.0)
        s.runner_text = [play, menu]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        s.runner_text = [ocr.Seen("Level 2", (30.0, 30.0, 80.0, 20.0), 1.0), play, menu]  # (the game's own new line)
        for _ in range(4):
            later(d, AGE + 0.5)
            r = await d.run_tool("a", "look", NOSHOT)
            assert not shown(r, "Level 2")  # (the cost: no clock in landscape, the carry holds with no word)
        await finish(stop, task)
    run(go)


def test_C2_an_app_whose_status_bar_is_hidden_a_late_title_stays_cut(monkeypatch):
    monkeypatch.setattr(daemon_module, "VEIL_CARRY", 0.0)

    async def go():
        s = PictureSession()
        d, stop, task = await proven(s, [LINES[0], *BELOW])
        d._clock_hidden[SHOP] = time.monotonic() + 300.0
        s.runner_text = list(APP)  # (the app's own late title)
        for _ in range(4):
            later(d, AGE + 0.5)
            r = await d.run_tool("a", "look", NOSHOT)
            assert not shown(r)  # (the cost: no clock question there, so no clear word ends the carry)
        await finish(stop, task)
    run(go)


# ---- the round's own mutation pass: the rules no test caught at first ----

def test_a_looks_whole_tree_answer_is_a_read_of_the_chain():
    """(decision 1) an answer read from the tree between: a sighting lasts across it only where its elements say it."""
    async def go():
        for says, kept in ((False, False), (True, True)):
            s = PictureSession()
            s.runner_text = list(APP)
            d = make(s)
            stop, task = await started(d)
            await d.run_tool("a", "look", NOSHOT)  # (the title's first sighting)
            s.tree = [button("e1", "Groceries", "g", rect=(24, 240, 96, 20)),
                      *([button("e2", "Fresh Market", "t", rect=(150, 60, 100, 22))] if says else [])]
            await d.run_tool("a", "look", {"elements": "all", **NOSHOT})
            assert bool(own(d)) is kept, says
            await finish(stop, task)
    run(go)


def test_an_actions_tree_answer_is_a_read_of_the_chain_and_its_banner_keeps_the_band():
    async def go():
        s = PictureSession()
        s.runner_text = list(APP)
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)  # (the title's first sighting)
        assert own(d)
        fast(s)  # (the app reads fast now: the tap's answer is read from its tree)
        s.tree = [button("e1", "Groceries", "g", rect=(24, 240, 96, 20))]
        s.last_source = BANNER_SOURCE  # (and SpringBoard's banner is in it)
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert "Read from the picture" not in r["text"]
        view = d.control.client("a")
        assert own(d) == ()  # (the tree doesn't say the title: its sighting starts again)
        assert view.layer_kept is not None and view.layer_kept.veil.why == "tree"
        assert view.layer_kept.veil.held >= veil.TOP_BAND
        await finish(stop, task)
    run(go)


def test_a_picture_answer_ends_the_kept_layer():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.last_source = BANNER_SOURCE
        await d.run_tool("a", "look", {"elements": "all", **NOSHOT})
        view = d.control.client("a")
        assert view.layer_kept is not None
        s.last_source = None
        await d.run_tool("a", "look", NOSHOT)  # (a picture answer: the layer is its own now)
        assert view.layer_kept is None and view.picture.veil.why == "kept"
        await finish(stop, task)
    run(go)
