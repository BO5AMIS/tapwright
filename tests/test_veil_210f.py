"""2.1.0 round PF2f (review PF2e): each reading ages by itself (finding 1), the status bar mark never renews itself
(finding 2), the tree's words are of their screen (finding 3), a kept layer painted on a tree answer's picture (finding
4), and the lows (6 to 9); the reviewer's uncaught mutations E09, E13, E29. Every banner word is made up."""
import asyncio
import base64
import io
import time

import pytest
from PIL import Image, ImageDraw

from fakes import button
from test_daemon import finish, make, started
from test_picture_first_210 import LINES, SHOP, PictureSession
from test_picture_first_210c import KEYS, ActSession
from test_veil_210 import BANNER, BELOW, SENDER, H, W, picture
from test_veil_210b import NOSHOT, TITLE, leaked
from test_veil_210d import APP, OTHER, fast, later, proven
from test_veil_210e import CALL, read, shown

from tapwright import batch
from tapwright import daemon as daemon_module
from tapwright import ocr, ui
from tapwright import session as session_module
from tapwright.control import Refused

AGE = daemon_module.OWN_AGE


def run(go):
    asyncio.run(go())


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(daemon_module, "BONUS_DELAY", 0.01)
    monkeypatch.setattr(daemon_module, "KEYS_SHOW_POLL", 0.02)
    monkeypatch.setattr(daemon_module, "KEYS_SHOW_WAIT", 0.1)
    monkeypatch.setattr(session_module, "BANNER_WAIT", 0.04)
    monkeypatch.setattr(session_module, "BANNER_POLL", 0.01)


def preview(words):
    return ocr.Seen(words, (64.0, 84.0, 260.0, 18.0), 1.0)


def grey(r) -> Image.Image:
    return Image.open(io.BytesIO(base64.b64decode(r["image"]))).convert("L")


def px(img: Image.Image, x: float, y: float) -> int:
    return img.getpixel((min(img.width - 1, int(x * img.width / W)), min(img.height - 1, int(y * img.height / H))))


def png(img: Image.Image) -> bytes:
    out = io.BytesIO()
    img.convert("RGB").save(out, "PNG")
    return out.getvalue()


# ---- finding 1: each reading ages by itself ----

@pytest.mark.parametrize("first,second", [("3 new messages for you", "4 new messages for you"),
                                           ("Arriving in 5 minutes", "Arriving in 4 minutes"),
                                           ("3 new messages for you", "7 new messages from us")])
def test_S1_a_second_banner_one_letter_apart_is_cut_until_it_rested_the_whole_age(first, second):
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], SENDER, preview(first), *BELOW]  # banner 1: no plate, no clock word
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and first not in r["text"]
        later(d, AGE + 1.0)  # banner 1 left; banner 2 of the same sender shows; no read between
        s.runner_text = [LINES[0], SENDER, preview(second), *BELOW]
        for step in (0.0, 1.0, 3.0, AGE - 4.5):  # (every look within 8 s of banner 2's first)
            later(d, step)
            r = await d.run_tool("a", "look", NOSHOT)
            assert not leaked(r["text"]) and second not in r["text"], (step, r["text"])
        await finish(stop, task)
    run(go)


def test_S1b_a_waits_polls_a_quarter_second_apart_cut_the_second_banner():
    d = make(PictureSession())
    read(d, [LINES[0], SENDER, preview("3 new messages for you"), *BELOW])
    later(d, AGE + 1.0)
    two = [LINES[0], SENDER, preview("4 new messages for you"), *BELOW]
    for _ in range(3):
        got = read(d, two)
        assert got.covers(SENDER.rect) and got.covers(two[2].rect)
        later(d, 0.25)


def test_a_misread_reading_keeps_the_chain_but_proves_only_by_its_own_age():
    """R10's case: right at 0 s, misread at 3 s, right at AGE + 0.5 s: the right reading is that old, so it shows; the
    misread reading, seen again 1 s later, is only AGE - 1.5 s old: not shown."""
    async def go():
        s = PictureSession()
        s.runner_text = list(APP)
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        later(d, 3.0)
        misread = [LINES[0], ocr.Seen("Fresh Markel", tuple(TITLE.rect), 1.0), *BELOW]
        s.runner_text = misread
        r = await d.run_tool("a", "look", NOSHOT)
        assert "Markel" not in r["text"]
        later(d, AGE - 2.5)
        s.runner_text = list(APP)
        r = await d.run_tool("a", "look", NOSHOT)
        assert shown(r)  # (the right reading: AGE + 0.5 s old)
        later(d, 1.0)
        s.runner_text = misread
        r = await d.run_tool("a", "look", NOSHOT)
        assert "Markel" not in r["text"]  # (the misread reading: first seen AGE - 1.5 s ago)
        later(d, 1.5)
        r = await d.run_tool("a", "look", NOSHOT)
        assert '"Fresh Markel"' in r["text"]  # (its own age reached: the chain never broke)
        await finish(stop, task)
    run(go)


# ---- finding 2: the status bar mark ends when its time ends ----

def hidden_bar_session():
    s = PictureSession()
    s.runner_text = list(APP[1:])  # (its status bar hidden: no status bar time is read)
    plain = s.clock_layer
    n = [0]

    async def apps_point_once():
        n[0] += 1
        if n[0] == 1:
            s.clock_app_bundle = SHOP  # the app's own element at the clock once (a splash, a video)
        return await plain()
    s.clock_layer = apps_point_once
    return s


def test_S2_reads_that_ask_nothing_never_renew_the_mark():
    async def go():
        s = hidden_bar_session()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        assert SHOP in d._clock_hidden and s.clock_asks == 1
        d._clock_hidden[SHOP] = time.monotonic() + 2.0  # (298 s passed since the mark)
        for _ in range(3):
            await d.run_tool("a", "look", NOSHOT)
            assert d._clock_hidden[SHOP] - time.monotonic() <= 2.0  # (not renewed)
            assert s.clock_app_bundle is None
        assert s.clock_asks == 1  # (none while it stands)
        d._clock_hidden[SHOP] = time.monotonic() - 0.1  # (its 300 s over)
        await d.run_tool("a", "look", NOSHOT)
        # (CodeRabbit, PR #32: each on its own: a new question was asked, and the mark is gone or still expired)
        assert s.clock_asks == 2
        assert SHOP not in d._clock_hidden or d._clock_hidden[SHOP] < time.monotonic()
        await finish(stop, task)
    run(go)


def test_S2b_a_read_whose_question_was_skipped_marks_nothing_from_an_earlier_answer():
    async def go():
        s = PictureSession()
        s.runner_text = list(APP)
        d = make(s)
        stop, task = await started(d)
        holder = {"clock_asked": True}
        tok = daemon_module._ANSWER_VEIL.set(holder)
        try:
            s.clock_app_bundle = SHOP  # (an earlier question's answer)
            got = await d._clock_word(SHOP)
            marked = d._clock_hidden_mark(SHOP)
        finally:
            daemon_module._ANSWER_VEIL.reset(tok)
        assert got is None and not marked and SHOP not in d._clock_hidden and s.clock_asks == 0
        assert s.clock_app_bundle is None
        await finish(stop, task)
    run(go)


def test_a_read_that_shows_the_status_bars_time_ends_the_mark():
    """(Low 9) A splash marked the app; its ordinary screen shows the status bar's own time: the mark ends at once, and
    the next read asks the clock again."""
    async def go():
        s = hidden_bar_session()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        assert SHOP in d._clock_hidden
        await d.run_tool("a", "look", NOSHOT)  # (still hidden: no time read, the mark stands)
        assert SHOP in d._clock_hidden and s.clock_asks == 1
        s.runner_text = list(APP)  # (the status bar back: its time "12:31" read)
        await d.run_tool("a", "look", NOSHOT)
        assert SHOP not in d._clock_hidden and s.clock_asks == 1
        await d.run_tool("a", "look", NOSHOT)
        assert s.clock_asks == 2
        await finish(stop, task)
    run(go)


# ---- finding 3: the tree's words are of their screen ----

HEADER = ui.Element("e1", "text", "Someone Private", "", "", (16.0, 47.0, 368.0, 44.0))  # (a conversation's header)


def test_S3b_a_header_name_read_from_the_tree_never_proves_a_banners_sender_after_an_action():
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], *BELOW]
        d = make(s)
        stop, task = await started(d)
        view = d.control.client("a")
        d._tree_learn(view, SHOP, [HEADER])
        await d.run_tool("a", "look", NOSHOT)
        later(d, 60.0)
        s.runner_text = [LINES[0], *BANNER, *OTHER[1:]]  # (the tap opens another screen as that contact's banner comes)
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert not leaked(r["text"]), r["text"]
        await finish(stop, task)
    run(go)


def test_the_trees_words_are_replaced_by_each_whole_tree_answer_and_dropped_after_an_action():
    d = make(PictureSession())
    view = d.control.client("a")
    d._tree_learn(view, SHOP, [HEADER])
    assert d._tree_proves(SENDER, d._tree_said(view, SHOP))
    d._tree_learn(view, SHOP, [ui.Element("e2", "text", "Groceries", "", "", (20.0, 230.0, 120.0, 40.0))])
    assert not d._tree_proves(SENDER, d._tree_said(view, SHOP))  # (replaced, not added to)
    d._tree_learn(view, SHOP, [HEADER])
    d.control.generation += 1  # (an action since: another screen may be in front)
    assert d._tree_said(view, SHOP) == () and SHOP not in view.tree_words


# ---- finding 4: a kept layer on a tree answer's picture ----

def banner_words_png() -> bytes:
    img = Image.new("L", (int(W), int(H)), 255)
    ImageDraw.Draw(img).rectangle([64, 30, 244, 48], fill=128)  # (a call banner's words, no plate found)
    return png(img)


def test_S4_a_tree_answers_picture_paints_the_layer_kept():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        call = [ocr.Seen("Someone Private", (64.0, 30.0, 180.0, 18.0), 1.0),
                ocr.Seen("station mobile", (64.0, 52.0, 100.0, 18.0), 1.0)]
        s.clock_said = (session_module.BANNER_OVER, [8, 8, 384, 96])  # (a call's banner: the clock sees it)
        s.runner_text = [LINES[0], *call, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"])
        view = d.control.client("a")
        assert view.picture.veil.held > 0
        s.banner_said = (session_module.BANNER_OVER, time.monotonic() - 10.0, [8, 8, 384, 96])  # (past the witness)
        s.clock_said = None
        s.tree = [button("e1", "Groceries", "g", rect=(24, 240, 96, 20))]
        shot = banner_words_png()

        async def screenshot_png():
            return shot
        s.screenshot_png = screenshot_png
        if hasattr(s, "screen_picture"):
            s.screen_picture = None
        r = await d.run_tool("a", "look", {"elements": "all"})
        assert view.layer_kept is not None and not leaked(r["text"])
        img = grey(r)
        assert px(img, 150, 39) < 30  # (the banner's words painted)
        assert px(img, 200, 600) > 200  # (below the band: as taken)
        await finish(stop, task)
    run(go)


# ---- the reviewer's uncaught mutations ----

def test_E09_an_actions_tree_answer_keeps_the_layer(monkeypatch):
    """R11 by a tap answered from the tree: the carry and the layer are kept for the next picture answer."""
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], *CALL, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)  # (appeared: cut, carried)
        assert not leaked(r["text"])
        s.tree = [button("e1", "Groceries", "g", rect=(24, 240, 96, 20))]
        plain = d._picture_after
        once = [True]

        async def tree_once(*a, **k):
            if once[0]:
                once[0] = False
                return None  # (no picture answer this time: the two front questions disagreed; the tree answers)
            return await plain(*a, **k)
        monkeypatch.setattr(d, "_picture_after", tree_once)
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        view = d.control.client("a")
        assert view.picture is None and view.layer_kept is not None
        monkeypatch.setattr(daemon_module, "VEIL_CARRY", 0.0)
        for _ in range(3):
            later(d, AGE + 0.5)
            r = await d.run_tool("a", "look", NOSHOT)
            assert not leaked(r["text"]), r["text"]
        await finish(stop, task)
    run(go)


def test_E13_a_kept_layer_cuts_the_whole_band_not_only_down_to_its_frame():
    async def go():
        s = PictureSession()
        low = ocr.Seen("Todays deals", (64.0, 170.0, 200.0, 18.0), 1.0)  # (the app's own, in the band, low)
        screen = [LINES[0], low, *BELOW]
        d, stop, task = await proven(s, screen)
        r = await d.run_tool("a", "look", NOSHOT)
        assert '"Todays deals"' in r["text"]  # (proven before the layer)
        s.clock_said = (session_module.BANNER_OVER, [8, 8, 384, 30])  # (a short hit frame at the top)
        s.runner_text = [LINES[0], *CALL[:1], low, *BELOW[0:]]
        await d.run_tool("a", "look", NOSHOT)
        view = d.control.client("a")
        held = view.picture.veil.held
        assert 0 < held < 120
        s.clock_said, s.banner_said = None, None  # (no word since: the layer is kept, the whole band with it)
        s.runner_text = list(screen)
        for _ in range(3):
            later(d, AGE + 0.5)
            r = await d.run_tool("a", "look", NOSHOT)
            assert '"Todays deals"' not in r["text"] and view.picture.veil.why == "kept", r["text"]
        await finish(stop, task)
    run(go)


def test_E29_a_fast_apps_card_lower_than_a_banner_starts_is_not_painted():
    async def go():
        s = PictureSession()
        fast(s)
        s.tree = [button("e1", "Groceries", "g", rect=(24, 240, 96, 20))]
        shot = png(picture(plate=True, plate_box=(8.0, 120.0, 384.0, 73.0)))

        async def screenshot_png():
            return shot
        s.screenshot_png = screenshot_png
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {})
        img = grey(r)
        assert px(img, 200, 150) > 200  # (the app's own card, as taken)
        await finish(stop, task)
    run(go)


# ---- low 6: with replace, only the text itself is the typing's ----

def test_S5_a_banner_line_ending_with_the_typed_text_on_a_screen_that_didnt_stay_is_cut():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        later(d, AGE + 1)
        r = await d.run_tool("a", "look", NOSHOT)
        ref = next(line.split()[0] for line in r["text"].splitlines() if "Search products" in line)
        banner = [ocr.Seen("Bank", (30.0, 62.0, 60.0, 18.0), 1.0),
                  ocr.Seen("A sign-in was asked for", (30.0, 84.0, 250.0, 18.0), 1.0),
                  ocr.Seen("Your code is 481", (30.0, 106.0, 250.0, 18.0), 1.0)]
        plain = s.type_text
        typed = []

        async def type_text(t, *a, **k):
            done = await plain(t, *a, **k)
            typed.append(t)
            base = [x for x in s.runner_text if x.rect[1] < 200 or x in KEYS] + [
                ocr.Seen("Recent searches", (24.0, 260.0, 160.0, 20.0), 1.0),
                ocr.Seen("bread", (24.0, 300.0, 60.0, 20.0), 1.0)]  # (the search screen opened)
            s.runner_text = [*base, *banner]
            return done
        s.type_text = type_text
        r = await d.run_tool("a", "type_text", {"target": {"ref": ref}, "text": "481", "screenshot": False})
        # (CodeRabbit, PR #32) the keys went (the banner came with them), so the answer after them is what is judged
        assert typed == ["481"], typed
        assert "Your code" not in r["text"] and "Bank" not in r["text"] and "sign-in" not in r["text"], r["text"]
        await finish(stop, task)
    run(go)


# ---- low 7: a kept layer's own note ----

def test_S8_a_kept_layer_says_waiting_may_not_end_it():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.clock_said = (session_module.BANNER_OVER, [8, 56, 384, 73])
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said, s.banner_said = None, None
        s.runner_text = list(APP)  # (the banner left; no clock word since)
        for _ in range(2):
            later(d, 60.0)
            r = await d.run_tool("a", "look", NOSHOT)
            assert not shown(r) and daemon_module.VEIL_KEPT in r["text"]
            assert "wait a few seconds" not in r["text"]
        await finish(stop, task)
    run(go)


# ---- low 8: expect's longer wait only when a poll cut lines ----

def test_an_expect_waits_longer_only_while_a_poll_cut_lines(monkeypatch):
    monkeypatch.setattr(daemon_module, "EXPECT_TOP_WAIT", 2.0)
    monkeypatch.setattr(batch, "EXPECT_DEFAULT", 0.5)

    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)  # (the title proven: nothing at the top is cut)
        began = d.control.clock()
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "run", {"steps": [{"tool": "tap", "target": {"x": 200, "y": 600},
                                                     "expect": {"text": "Nowhere at all"}}], **NOSHOT})
        took = d.control.clock() - began
        said = str(e.value)
        assert e.value.code == "expect_failed" and "didn't appear within 0.5 s" in said, said
        assert took < 1.6, took  # (the default, not EXPECT_TOP_WAIT: no poll had lines cut)
        assert "the expect waited up to" not in said
        await finish(stop, task)
    run(go)
