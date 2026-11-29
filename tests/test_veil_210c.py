"""Tapwright 2.1.0, round PF2c (review PF2b): the lead's rule, stated once. Text in the top band of a picture answer is
shown only when it is proven the app's own: the same line at the same place in an earlier answer of this app with no
layer signal, or a line inside the box of the field the agent typed into or of the target its touch aimed at.
Everything else in the band is cut and painted black in the picture sent; the detectors (the clock's word, the gate's
witness, a plate, the lock screen's clock, a layer's lines carried, lines that appeared) only ever add cuts, and keep an
answer from proving its lines. No hit question goes into the app at a layer's place; the clock is asked once a call and
never in a poll.

The reviewer's runs (S1 to S21, REVIEW-PF2b.md) are here as tests of the fixed behaviour. Every banner word here is
made up."""
import asyncio
import base64
import io
import time

import pytest
from PIL import Image, ImageDraw

from fakes import NO_PICTURE, FrameFeeder
from test_daemon import finish, make, started
from test_picture_first_210 import LINES, SHOP, PictureSession
from test_veil_210 import BANNER, BELOW, PREVIEW, SENDER, H, W, jpeg, picture, texts
from test_veil_210b import NOSHOT, TITLE, leaked, shot

from tapwright import daemon as daemon_module
from tapwright import ocr, ui, veil
from tapwright import session as session_module
from tapwright.control import Refused

WEAK = dict(card=246)  # a banner's plate 9 grey levels from a white app, at a banner's place (review S1)
THIRD = ocr.Seen("and bring the station key", (64.0, 106.0, 240.0, 18.0), 1.0)
APP = [LINES[0], TITLE, *BELOW]  # the app's screen: its title in the top band


def run(go):
    asyncio.run(go())


@pytest.fixture(autouse=True)
def quick_bonus(monkeypatch):
    monkeypatch.setattr(daemon_module, "BONUS_DELAY", 0.01)


async def proven(s, text=None):
    """The app opened and looked at twice: the first look proves the band's lines the app's own (no layer signal),
    the second lists them."""
    d = make(s)
    stop, task = await started(d)
    s.runner_text = list(text if text is not None else APP)
    await d.run_tool("a", "look", NOSHOT)
    r = await d.run_tool("a", "look", NOSHOT)
    assert '"Fresh Market"' in r["text"] or text is not None
    return d, stop, task


def grey(r) -> Image.Image:
    return Image.open(io.BytesIO(base64.b64decode(r["image"]))).convert("L")


def px(img: Image.Image, x: float, y: float) -> int:
    return img.getpixel((min(img.width - 1, int(x * img.width / W)), min(img.height - 1, int(y * img.height / H))))


def marked(img: Image.Image, x: float) -> Image.Image:
    """(CodeRabbit, PR #32) The picture with a black block below the top band at `x` points (480-520 pt down): the
    paired capture and the stream's frame carry theirs at different places, so the picture sent says which it is."""
    img = img.copy()
    scale = img.width / W
    ImageDraw.Draw(img).rectangle([x * scale, 480 * scale, (x + 50) * scale, 520 * scale], fill=0)
    return img


# ---- the rule ----

def test_a_first_look_shows_no_text_of_the_top_band_and_the_next_one_proves_it():
    async def go():
        s = PictureSession()
        s.runner_text, s.runner_picture = list(APP), shot(card=150, box=(140.0, 58.0, 120.0, 26.0), radius=2.0)
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {})
        assert "Fresh Market" not in r["text"] and '"Groceries" @24,240' in r["text"]
        assert daemon_module.VEIL_UNPROVEN in r["text"] and daemon_module.VEIL_TOP not in r["text"]
        img = grey(r)
        assert px(img, 200, 71) < 30 and px(img, 380, 150) < 30 and px(img, 200, 400) > 225  # (the band black)
        assert "Fresh Market" not in texts(d)
        r = await d.run_tool("a", "look", {})  # (the same line at the same place, no layer signal: the app's own)
        assert '"Fresh Market" @150,60' in r["text"] and daemon_module.VEIL_UNPROVEN not in r["text"]
        img = grey(r)
        assert 120 < px(img, 200, 71) < 180  # (the proven line's box keeps its pixels)
        assert px(img, 380, 150) < 30 and px(img, 30, 71) < 30  # (the rest of the band stays black)
        await finish(stop, task)
    run(go)


def test_a_line_seen_at_another_place_or_by_another_agent_proves_nothing(monkeypatch):
    async def go():
        s = PictureSession()
        s.runner_text = list(APP)
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        moved = ocr.Seen("Fresh Market", (150.0, 120.0, 100.0, 22.0), 1.0)  # (60 pt lower: another place)
        s.runner_text = [LINES[0], moved, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        assert "Fresh Market" not in r["text"]
        s.runner_text = list(APP)
        r = await d.run_tool("b", "look", NOSHOT)  # (agent b's first look: a's proof is a's)
        assert "Fresh Market" not in r["text"]
        r = await d.run_tool("a", "look", NOSHOT)  # (back at its place: the moved line's words, carried)
        assert "Fresh Market" not in r["text"]
        monkeypatch.setattr(daemon_module, "VEIL_CARRY", 0.0)
        s.clock_said = (session_module.BANNER_CLEAR, None)  # (PF2d, decision 5: the carry lets go on the clock's clear)
        await d.run_tool("a", "look", NOSHOT)
        r = await d.run_tool("a", "look", NOSHOT)  # (a's first look proves it)
        assert '"Fresh Market"' in r["text"]
        await finish(stop, task)
    run(go)


def test_an_answer_with_a_layer_signal_proves_none_of_its_lines(monkeypatch):
    async def go():
        s = PictureSession()
        s.runner_text, s.runner_picture = list(APP), shot()  # (a strong plate: a layer signal)
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        s.runner_picture = None
        r = await d.run_tool("a", "look", NOSHOT)
        assert "Fresh Market" not in r["text"]  # (seen only under a signal, and carried: not proven)
        monkeypatch.setattr(daemon_module, "VEIL_CARRY", 0.0)
        s.clock_said = (session_module.BANNER_CLEAR, None)  # (PF2d, decision 5: the carry lets go on the clock's clear)
        r = await d.run_tool("a", "look", NOSHOT)
        assert "Fresh Market" not in r["text"]  # (the answer before had a signal: it proves nothing)
        r = await d.run_tool("a", "look", NOSHOT)
        assert '"Fresh Market"' in r["text"]
        await finish(stop, task)
    run(go)


def test_a_detector_cuts_a_proven_line_inside_its_region():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_picture = shot()  # (a plate over the title's place: the detector adds the cut)
        r = await d.run_tool("a", "look", NOSHOT)
        assert "Fresh Market" not in r["text"] and daemon_module.VEIL_TOP in r["text"]
        await finish(stop, task)
    run(go)


def test_with_no_capture_nothing_is_proven():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_picture = NO_PICTURE
        r = await d.run_tool("a", "look", NOSHOT)
        assert "Fresh Market" not in r["text"] and daemon_module.VEIL_UNSEEN in r["text"]
        await finish(stop, task)
    run(go)


def test_own_marks_keep_no_text_and_are_bounded(monkeypatch):
    """(PF2d) per app (review PF2c L12), sightings with no text, the newest OWN_KEEP."""
    monkeypatch.setattr(daemon_module, "OWN_KEEP", 3)
    d = make(PictureSession())

    class View:
        own_top = None
    view = View()
    lines = [ocr.Seen(f"line {n}", (20.0, 60.0 + 20 * n, 100.0, 18.0), 1.0) for n in range(5)]
    d._own_after(view, SHOP, lines, veil.Veil(None, veil.UNPROVEN), None)
    kept = view.own_top[SHOP]
    assert len(kept) == 3 and all(isinstance(own, daemon_module.OwnLine) and isinstance(own.mark, veil.Mark)
                                  for own in kept)
    assert "line" not in repr(view.own_top)
    assert d._own_marks(view, SHOP) == ()  # (seen once just now: none proven yet)
    d._own_skew += daemon_module.OWN_AGE
    assert len(d._own_marks(view, SHOP)) == 3 and d._own_marks(view, "com.other") == ()


# ---- finding 1: a touch explains only its target's box ----

@pytest.mark.parametrize("y", [75, 100, 120])
def test_S4_a_tap_on_the_header_while_a_banner_arrives_explains_none_of_it(y):
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], *BANNER, THIRD, *BELOW]
        r = await d.run_tool("a", "tap", {"target": {"x": 360, "y": y}})
        assert not leaked(r["text"]) and not leaked(texts(d))
        img = grey(r)
        assert all(px(img, 200, row) < 30 for row in (71, 93, 115))
        await finish(stop, task)
    run(go)


def test_S4b_the_same_with_a_faint_plate():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text, s.runner_picture = [LINES[0], *BANNER, *BELOW], shot(**WEAK)
        r = await d.run_tool("a", "tap", {"target": {"x": 360, "y": 75}, **NOSHOT})
        assert not leaked(r["text"]) and daemon_module.VEIL_TOP in r["text"]
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("y", [110, 120, 130])
def test_S18_a_three_line_banner_and_a_tap_under_the_header(y):
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], *BANNER, THIRD, *BELOW]
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": y}})
        assert not leaked(r["text"]) and not leaked(texts(d))
        assert px(grey(r), 200, 115) < 30
        await finish(stop, task)
    run(go)


def test_a_tap_on_the_title_explains_a_line_in_its_box_only_when_nothing_new_is_beside_it():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        changed = ocr.Seen("Market Deals", (152.0, 61.0, 96.0, 22.0), 1.0)  # (the tapped title's new words)
        s.runner_text = [LINES[0], changed, *BELOW]
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 71}, **NOSHOT})  # (on the title)
        assert '"Market Deals"' in r["text"]  # (inside the target's box: the touch explains it)
        s.runner_text = [LINES[0], SENDER, PREVIEW, *BELOW]  # (a banner whose sender falls in the title's box)
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 71}, **NOSHOT})
        assert not leaked(r["text"])  # (its other line is beside it, unexplained: the group is a layer's)
        await finish(stop, task)
    run(go)


def test_a_point_that_hit_nothing_known_a_dry_run_and_another_agents_touch_explain_nothing():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        await d.run_tool("a", "tap", {"target": {"x": 380, "y": 150}, "look": False})  # (nothing there)
        assert d.control.client("a").acted == []
        await d.run_tool("a", "tap", {"target": {"text": "Fresh Market"}, "look": False})  # (a real touch first)
        await d.run_tool("a", "look", NOSHOT)
        assert d.control.client("a").acted == []
        await d.run_tool("a", "tap", {"target": {"text": "Fresh Market"}, "dry_run": True, **NOSHOT})
        assert d.control.client("a").acted == []  # (the earlier touch's point is never taken for the dry run's)
        await d.run_tool("b", "look", NOSHOT)
        await d.run_tool("b", "look", NOSHOT)
        await d.run_tool("b", "tap", {"target": {"text": "Fresh Market"}, "look": False})
        assert d.control.client("b").acted and d.control.client("a").acted == []
        await finish(stop, task)
    run(go)


def test_touches_before_the_last_picture_answer_explain_nothing():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        await d.run_tool("a", "tap", {"target": {"text": "Fresh Market"}, "look": False})
        assert d.control.client("a").acted
        await d.run_tool("a", "look", NOSHOT)
        assert d.control.client("a").acted == []
        await finish(stop, task)
    run(go)


def test_touched_box_is_the_smallest_known_target_no_taller_than_a_control():
    d = make(PictureSession())

    class View:
        picture = daemon_module.PictureSeen(SHOP, {"o1": TITLE, "o2": BELOW[0]}, 0)
        picture_before = None
        items = [ui.Element(ref="e1", role="other", rect=(0.0, 0.0, 400.0, 800.0), actions=("tap",)),
                 ui.Element(ref="e2", role="button", rect=(140.0, 50.0, 140.0, 44.0), actions=("tap",))]
    assert d._touched_box(View(), (200.0, 71.0)) == tuple(TITLE.rect)
    assert d._touched_box(View(), (270.0, 60.0)) == (140.0, 50.0, 140.0, 44.0)
    assert d._touched_box(View(), (380.0, 700.0)) is None  # (only the whole screen holds it: no target)


# ---- finding 2: nothing to compare, a faint plate where a banner starts ----

@pytest.mark.parametrize("img", ["weak", "none"])
def test_S1_a_first_look_with_a_banner(img):
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        s.runner_picture = shot(**WEAK) if img == "weak" else None
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {})
        assert not leaked(r["text"]) and not leaked(texts(d))
        assert px(grey(r), 200, 90) < 30
        if img == "weak":
            assert daemon_module.VEIL_TOP in r["text"]  # (a plate where a banner starts counts, faint too)
            r = await d.run_tool("a", "look", NOSHOT)
            assert not leaked(r["text"])  # (seen only under a signal: never proven)
        await finish(stop, task)
    run(go)


def test_a_faint_plate_lower_down_counts_only_with_new_text_in_it():
    card = veil.plate(shot(box=(8.0, 90.0, 384.0, 100.0), radius=12.0), (W, H))
    assert card is not None and not card.at_banner
    assert veil.plate(shot(**WEAK), (W, H)).at_banner


def test_S2_a_tap_that_navigates_while_a_faint_banner_arrives():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], *BANNER, ocr.Seen("Checkout", (24.0, 300.0, 100.0, 22.0), 1.0),
                         ocr.Seen("Pay", (24.0, 500.0, 60.0, 20.0), 1.0)]
        s.runner_picture = shot(**WEAK)
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert not leaked(r["text"]) and '"Checkout"' in r["text"]
        await finish(stop, task)
    run(go)


def test_S5_a_fast_apps_cut_short_look_lists_no_unproven_top():
    d = make(PictureSession())

    class View:
        items: list = []
        ocr: dict = {}
        ocr_text: dict = {}
        app = ("Shop", SHOP)
        own_top = None
    for img in (shot(**WEAK), picture()):
        seen = daemon_module.TextRead.of([LINES[0], *BANNER, *BELOW], jpeg(img), (session_module.BANNER_CLEAR, [0, 0, 400, 54]))
        answer = d._ocr_lines(View(), {"text": "Screen 400x800 pt\nElements: none."}, "root", seen, "", 0)
        assert not leaked(answer["text"]) and '"Groceries"' in answer["text"]


def test_a_fast_apps_cut_short_look_proves_its_top_by_its_own_earlier_answer():
    d = make(PictureSession())

    class View:
        items: list = []
        ocr: dict = {}
        ocr_text: dict = {}
        app = ("Shop", SHOP)
        own_top = None
    view = View()
    seen = daemon_module.TextRead.of(list(APP), jpeg(picture()))
    first = d._ocr_lines(view, {"text": "Elements: none."}, "root", seen, "", 0)
    assert "Fresh Market" not in first["text"] and daemon_module.VEIL_UNPROVEN in first["text"]
    d._own_skew += daemon_module.OWN_AGE  # (PF2d: 6 s later)
    again = d._ocr_lines(view, {"text": "Elements: none."}, "root", seen, "", 0)
    assert '"Fresh Market"' in again["text"]


# ---- finding 3: the cut-short look's picture ----

def test_S12_a_cut_short_look_with_a_fresh_stream_frame_sends_the_texts_own_capture_painted(monkeypatch):
    from test_latency_paths_200 import _shooting_feed
    monkeypatch.setattr(ocr, "available", lambda: False)

    async def go():
        box = {}
        s = _shooting_feed(box)
        s.screen = (W, H)
        capture = jpeg(marked(picture(plate=True), 100))  # (the capture's block at x 100, the stream's at 260)

        async def read_text_and_picture(level="accurate", width=None):
            s.pictures.append(("ocr+image", width))
            return [LINES[0], *BANNER, *BELOW], capture
        s.read_text_and_picture = read_text_and_picture
        d = box["d"] = make(s)
        stop, task = await started(d)
        feeder = FrameFeeder(d.hub).start(then=jpeg(marked(picture(plate=True), 260)))  # (the stream shows it too)
        await asyncio.sleep(0.05)
        r = await d.run_tool("a", "look", {})
        assert not leaked(r["text"]) and daemon_module.VEIL_TOP in r["text"]
        img = grey(r)
        assert px(img, 200, 90) < 30 and px(img, 200, 400) > 225
        assert px(img, 125, 500) < 30 and px(img, 285, 500) > 225  # (the capture, never the stream's frame)
        assert s.pictures == [("ocr+image", 600)]  # (one request: the capture judged is the picture sent)
        r = await d.run_tool("a", "look", {"ocr": True})  # (the same with ocr: true)
        img = grey(r)
        assert not leaked(r["text"]) and px(img, 200, 90) < 30
        assert px(img, 125, 500) < 30 and px(img, 285, 500) > 225
        await feeder.stop()
        await finish(stop, task)
    run(go)


# ---- finding 4: no question at a layer's place ----

def test_S13_S7_no_hit_question_goes_into_the_app_and_a_late_title_becomes_the_apps(monkeypatch):
    async def go():
        s = PictureSession()
        s.banner_answer = "slow"
        d, stop, task = await proven(s, [LINES[0], *BELOW])  # (the title not drawn yet)
        s.runner_text = [LINES[0], TITLE, ocr.Seen("Deliver to Home", (140.0, 84.0, 120.0, 16.0), 1.0), *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)  # (appeared while the rest stayed: a layer signal)
        assert "Fresh Market" not in r["text"] and daemon_module.VEIL_APPEARED in r["text"]  # (PF2d, L13)
        r = await d.run_tool("a", "look", NOSHOT)  # (carried, VEIL_CARRY s from its finding)
        assert "Fresh Market" not in r["text"]
        monkeypatch.setattr(daemon_module, "VEIL_CARRY", 0.0)  # (8 s later, no detector seeing it again)
        r = await d.run_tool("a", "look", NOSHOT)
        assert "Fresh Market" not in r["text"]  # (PF2d, decision 5: no clock word, the carry stands)
        s.clock_said = (session_module.BANNER_CLEAR, None)  # (the clock: SpringBoard's own status bar)
        r = await d.run_tool("a", "look", NOSHOT)  # (no signal now: this answer proves it)
        r = await d.run_tool("a", "look", NOSHOT)
        assert '"Fresh Market"' in r["text"] and '"Deliver to Home"' in r["text"]
        assert s.banner_asks == []  # (never a hit question at the app's point from a look)
        await finish(stop, task)
    run(go)


def test_a_banner_seen_by_a_detector_once_stays_cut_while_carried():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text, s.runner_picture = [LINES[0], *BANNER, *BELOW], shot()
        await d.run_tool("a", "look", NOSHOT)
        s.runner_picture = None  # (the next capture shows no plate)
        for _ in range(3):
            r = await d.run_tool("a", "look", NOSHOT)
            assert not leaked(r["text"]) and not leaked(texts(d))
        await finish(stop, task)
    run(go)


def test_a_persistent_call_banner_is_never_proven():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.clock_said = (session_module.BANNER_OVER, [8, 8, 384, 80])  # (a call's banner over the clock, each time)
        s.runner_text = [LINES[0], ocr.Seen("Someone Private", (64.0, 30.0, 180.0, 18.0), 1.0),
                         ocr.Seen("00:42", (64.0, 52.0, 60.0, 18.0), 1.0), *BELOW]
        for _ in range(4):
            r = await d.run_tool("a", "look", NOSHOT)
            assert not leaked(r["text"]) and "00:42" not in r["text"] and daemon_module.VEIL_TOP in r["text"]
        assert s.banner_asks == []
        await finish(stop, task)
    run(go)


# ---- finding 5: an answer that read nothing keeps the comparison ----

def test_S19_a_layer_isnt_released_by_an_answer_whose_text_wasnt_read():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text, s.runner_picture = [LINES[0], *BANNER, *BELOW], shot()
        await d.run_tool("a", "look", NOSHOT)
        keep = s.runner_text
        s.runner_text = session_module.Unanswered("no answer")
        await d.run_tool("a", "look", NOSHOT)
        s.runner_text, s.runner_picture = keep, None
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"])
        base = d.control.client("a").picture
        assert base.veiled  # (the layer's lines still known)
        await finish(stop, task)
    run(go)


def test_S19b_a_whole_layers_answer_keeps_the_comparison():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.clock_said = (session_module.BANNER_OVER, [0, 0, 400, 800])
        r = await d.run_tool("a", "look", NOSHOT)
        assert daemon_module.VEIL_WHOLE in r["text"]
        assert d.control.client("a").picture.base  # (the lines of the answer before it)
        s.clock_said = None
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and daemon_module.VEIL_APPEARED in r["text"]  # (appeared, against the kept lines)
        await finish(stop, task)
    run(go)


# ---- finding 6: a longer second message; the app's card and a banner ----

def test_S3_a_longer_second_message_from_the_same_sender():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], SENDER, ocr.Seen("Hi", (64.0, 84.0, 30.0, 18.0), 1.0), *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        more = [ocr.Seen("Meet at the station at six, bring", (64.0, 84.0, 300.0, 18.0), 1.0),
                ocr.Seen("the keys to the station locker", (64.0, 106.0, 280.0, 18.0), 1.0),
                ocr.Seen("code 4471 station", (64.0, 128.0, 200.0, 18.0), 1.0)]
        s.runner_text = [LINES[0], SENDER, *more, *BELOW]
        r = await d.run_tool("a", "look", {})
        assert not leaked(r["text"]) and "4471" not in r["text"] and px(grey(r), 200, 137) < 30
        await finish(stop, task)
    run(go)


def test_S14_the_apps_card_and_a_banner_above_it():
    async def go():
        s = PictureSession()
        s.runner_picture = shot(box=(8.0, 90.0, 384.0, 100.0), radius=12.0)
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"])
        await finish(stop, task)
    run(go)


# ---- finding 7: the clock question ----

def test_S6_a_slow_nothing_at_the_clock_holds_the_runner_and_a_silence_sets_no_quiet():
    async def go():
        s = session_module.Session(object())
        s.tw_version, s.screen, s.turn = 15, (W, H), 0
        asked = []

        async def hit_once(xy, deadline, where, wait=None, sets_quiet=True, answer=("nothing", None, 0.31)):
            asked.append((xy, wait, sets_quiet))
            return answer
        s._hit_once = hit_once
        assert await s.clock_layer() is None and s._held()  # (round M: a slow "nothing" sets the hold)
        assert asked == [(session_module.HIT_WITNESS, session_module.CLOCK_LAYER_WAIT, False)]
        assert await s.clock_layer() is None and len(asked) == 1  # (held: not asked)
        s._held_until = 0.0

        async def fast_nothing(xy, deadline, where, wait=None, sets_quiet=True):
            return "nothing", None, 0.02
        s._hit_once = fast_nothing
        assert await s.clock_layer() == (session_module.BANNER_OVER, None) and not s._held()

        async def silent(xy, deadline, where, wait=None, sets_quiet=True):
            assert sets_quiet is False
            return "silent", None, 0.5
        s._hit_once = silent
        assert await s.clock_layer() is None and getattr(s, "_hit_quiet_until", 0.0) <= time.monotonic()
    run(go)


def test_the_clock_is_asked_once_a_call_and_never_in_a_poll():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        asks = s.clock_asks
        await d.run_tool("a", "look", NOSHOT)
        assert s.clock_asks == asks + 1
        asks = s.clock_asks
        with pytest.raises(Refused):
            await d.run_tool("a", "wait_for", {"text": "Nowhere", "timeout": 1})
        assert s.clock_asks == asks  # (wait_for's polls: no clock question)
        asks = s.clock_asks
        await d.run_tool("a", "tap", {"target": {"text": "Groceries"}, **NOSHOT})
        assert s.clock_asks - asks <= 1  # (the {text} read and the answer's turn: once in the call)
        await finish(stop, task)
    run(go)


def test_a_text_touch_and_back_take_the_clocks_word():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.clock_said = (session_module.BANNER_OVER, [0, 0, 400, 800])  # (Notification Center over the app)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"text": "Groceries"}, **NOSHOT})
        assert e.value.code == "not_found" and daemon_module.VEIL_WHOLE in str(e.value)
        await finish(stop, task)
    run(go)


# ---- finding 8: Notification Center in any language ----

@pytest.mark.parametrize("words", ["Saturday, November 28", "السبت، ٢٨ نوفمبر", "土曜日 11月28日", "Samstag, 28. November"])
def test_S16_notification_centers_date_line_in_any_language(words):
    clock = ocr.Seen("9:41", (110.0, 120.0, 180.0, 90.0), 1.0)
    date = ocr.Seen(words, (110.0, 96.0, 180.0, 20.0), 1.0)
    assert veil.overlay([date, clock], (W, H))
    off = ocr.Seen(words, (10.0, 96.0, 120.0, 20.0), 1.0)  # (not centred on the clock)
    assert not veil.overlay([off, clock], (W, H))
    wide = ocr.Seen(words, (0.0, 96.0, 400.0, 20.0), 1.0)  # (a whole-width line: no date line)
    assert not veil.overlay([wide, clock], (W, H))
    aside = ocr.Seen("9:41", (10.0, 120.0, 180.0, 90.0), 1.0)  # (a large time not centred on the screen)
    assert veil.clock([aside], (W, H)) is None
    assert not veil.overlay([clock], (W, H))  # (the clock alone: an app's own timer)


def test_notification_center_in_arabic_over_the_app_hides_everything():
    async def go():
        s = PictureSession()
        s.runner_text = [ocr.Seen("السبت، ٢٨ نوفمبر", (110.0, 96.0, 180.0, 20.0), 1.0),
                         ocr.Seen("9:41", (110.0, 120.0, 180.0, 90.0), 1.0),
                         ocr.Seen("Someone Private: see you", (40.0, 420.0, 300.0, 18.0), 1.0)]
        s.clock_said = (session_module.BANNER_CLEAR, [0, 0, 400, 54])
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {})
        assert not leaked(r["text"]) and daemon_module.VEIL_WHOLE in r["text"]
        img = grey(r)
        assert px(img, 200, 420) < 30 and px(img, 200, 700) < 30
        await finish(stop, task)
    run(go)


# ---- the lows ----

def test_S11_one_new_line_in_the_titles_place_is_not_shown():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], ocr.Seen("Someone Private", (146.0, 61.0, 108.0, 20.0), 1.0), *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"])
        await finish(stop, task)
    run(go)


def test_in_place_needs_about_as_much_text_as_before():
    old = veil.marks([TITLE])
    assert veil.in_place(ocr.Seen("Fresh Mart", (150.0, 60.0, 96.0, 22.0), 1.0), old)  # (a line changed a little)
    assert not veil.in_place(ocr.Seen("Someone Private Person", (150.0, 60.0, 104.0, 22.0), 1.0), old)
    assert not veil.in_place(ocr.Seen("Fresh Market", (150.0, 60.0, 100.0, 40.0), 1.0), old)  # (the height)


def test_S20_wait_for_gone_cant_be_told_under_a_cut():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], *BANNER, TITLE, *BELOW]
        s.banner_said = (session_module.BANNER_OVER, time.monotonic(), None)
        target = ui.Target(text="Fresh Market")
        token = daemon_module._CALLER.set("a")  # (the call's agent, as run_tool sets it)
        assert await d._presence([], target, "text", "Fresh Market", True, 2.0) is None
        s.banner_said = None
        s.runner_text = list(APP)
        # (PF2d, the lead's decision 1: the witness covered the title's place, so it is seen anew: cut, can't be told)
        assert await d._presence([], target, "text", "Fresh Market", True, 2.0) is None
        d._own_skew += daemon_module.OWN_AGE  # (6 s later, the second poll proves it: decision 4)
        assert await d._presence([], target, "text", "Fresh Market", True, 2.0) is True
        s.runner_text = [LINES[0], *BELOW]
        assert await d._presence([], target, "text", "Fresh Market", True, 2.0) is False
        daemon_module._CALLER.reset(token)
        await finish(stop, task)
    run(go)


def test_S9_the_picture_when_the_text_wasnt_read_is_painted_by_the_last_layer_too():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.clock_said = (session_module.BANNER_OVER, [11, 11, 378, 400])  # (a tall timer's banner)
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said, s.banner_said = None, None  # (no witness now: the last answer's layer alone paints)
        feeder = FrameFeeder(d.hub).start(then=jpeg(picture(plate=True, plate_box=(8.0, 56.0, 384.0, 400.0))))
        await asyncio.sleep(0.05)
        s.runner_text = session_module.Unanswered("no answer")
        r = await d.run_tool("a", "look", {})
        img = grey(r)
        assert all(px(img, 200, y) < 30 for y in (100, 215, 300, 400)) and px(img, 200, 600) > 225
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_S9b_the_answer_that_reads_the_app_under_a_timer_cuts_only_to_it_the_held_layer_keeps_the_frame():
    """(2.1.0 PF5, PF5b H1) S9's first look reads the app's lines again at their places inside the timer's tall frame:
    that answer lists them and cuts only above them (daemon._layer_bounded); the layer it keeps for later answers is
    the whole padded frame (PF2d decision 7), so a look whose text isn't read and gets no clock word paints it all."""
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.clock_said = (session_module.BANNER_OVER, [11, 11, 378, 400])
        r = await d.run_tool("a", "look", NOSHOT)
        view = d.control.client("a")
        assert '"Groceries"' in r["text"] and '"Fruit"' in r["text"] and '"Bread"' in r["text"], r["text"]
        assert view.picture.veil.reach <= 240, view.picture.veil  # (Groceries' top: the cut ends above the app)
        assert view.picture.veil.held >= 411 + veil.PLATE_PAD, view.picture.veil  # (the frame's bottom, padded)
        s.clock_said, s.banner_said = None, None
        feeder = FrameFeeder(d.hub).start(then=jpeg(picture(plate=True, plate_box=(8.0, 56.0, 384.0, 400.0))))
        await asyncio.sleep(0.05)
        s.runner_text = session_module.Unanswered("no answer")
        r = await d.run_tool("a", "look", {})
        img = grey(r)
        assert all(px(img, 200, y) < 30 for y in (100, 240, 300, 400, 420)) and px(img, 200, 600) > 225
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_S17_a_portrait_capture_of_a_landscape_screen_is_painted_whole():
    img = Image.new("L", (400, 800), 255)
    out = Image.open(io.BytesIO(veil.mask(jpeg(img), (800.0, 400.0), veil.Veil(None, "unseen", reach=120.0)))).convert("L")
    assert all(out.getpixel((200, y)) < 20 for y in (10, 400, 790))
    up = Image.new("L", (800, 400), 255)
    out = Image.open(io.BytesIO(veil.mask(jpeg(up), (800.0, 400.0), veil.Veil(None, "unseen", reach=120.0)))).convert("L")
    assert out.getpixel((400, 60)) < 20 and out.getpixel((400, 300)) > 230


def test_mask_keeps_the_spare_boxes_and_never_in_a_whole_layer():
    img = Image.new("L", (400, 800), 200)
    spare = ((100.0, 50.0, 100.0, 20.0),)
    out = Image.open(io.BytesIO(veil.mask(jpeg(img), (W, H), veil.Veil(None, "unproven", spare=spare)))).convert("L")
    assert 190 < out.getpixel((150, 60)) and out.getpixel((300, 60)) < 20 and out.getpixel((150, 100)) < 20
    out = Image.open(io.BytesIO(veil.mask(jpeg(img), (W, H), veil.Veil(None, "overlay", whole=True,
                                                                       spare=spare)))).convert("L")
    assert out.getpixel((150, 60)) < 20


def test_S10_the_typed_verdict_never_reads_a_layers_lines():
    async def go():
        from test_picture_first_210c import ActSession, picture_view
        s = ActSession()
        s.typed_shows = False  # (the keys went nowhere)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        s.runner_picture = None

        async def with_banner(level="accurate", width=None):
            if "type_text" not in s.calls:  # (the banner comes after the keys went out)
                return await s.read_text(level), jpeg(picture())
            seen = [*(await s.read_text(level)), *BANNER]
            return seen, jpeg(picture(plate=True))
        s.read_text_and_picture = with_banner
        r = await d.run_tool("a", "type_text", {"target": {"ref": "o1"}, "text": "station", "screenshot": False})
        first, rest = r["text"].split("\n", 1)
        assert first.startswith("Sent 7 characters") and "doesn't show in the picture" in first, first
        assert not leaked(rest)
        await finish(stop, task)
    run(go)


def test_the_text_comes_once_when_the_runners_answer_has_no_picture():
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text = list(APP)

        async def no_picture(level="accurate", width=None):
            seen = await s.read_text(level)
            raise session_module.NoPicture("the runner's OCR read came without a picture", seen)
        s.read_text_and_picture = no_picture
        r = await d.run_tool("a", "look", NOSHOT)
        assert s.calls.count("read_text") == 1 and daemon_module.VEIL_UNSEEN in r["text"]
        assert '"Groceries"' in r["text"] and "Fresh Market" not in r["text"]
        await finish(stop, task)
    run(go)


# ---- the rules the reviewer's removals left untested ----

def test_picture_hits_cut_the_layers_lines_for_a_scroll_to_a_text():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        seen = daemon_module.TextRead.of([LINES[0], *BANNER, *BELOW], jpeg(picture(plate=True)))
        assert d._picture_hits(seen, "station") == [] and d._picture_hits(seen, "Groceries")
        await finish(stop, task)
    run(go)


def test_a_text_touch_on_a_read_with_no_capture_matches_no_line_of_the_band():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_picture = NO_PICTURE
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"text": "Fresh Market"}, **NOSHOT})
        assert e.value.code == "not_found" and daemon_module.VEIL_UNSEEN in str(e.value)
        await finish(stop, task)
    run(go)


def test_an_answer_that_judged_nothing_is_painted_by_the_last_answers_layer():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        view = d.control.client("a")
        assert view.picture is not None and view.picture.veil is not None
        token = daemon_module._ANSWER_VEIL.set({})
        try:
            r = await d._add_shot({"text": "x"}, view, (400, False), picture=jpeg(picture()))
        finally:
            daemon_module._ANSWER_VEIL.reset(token)
        img = grey(r)
        assert px(img, 380, 150) < 30 and px(img, 200, 400) > 225
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("when", ["now", "gate"])
def test_the_stale_witness_rules(when):
    d = make(PictureSession())
    s = d.session
    before = daemon_module.PictureSeen(SHOP, {"o1": TITLE}, 0, band=veil.marks([TITLE]))
    frame = [8, 50, 384, 40]
    clock = (session_module.BANNER_OVER, frame) if when == "now" else None
    s.banner_said = (session_module.BANNER_OVER, time.monotonic(), frame)
    found = d._veil([TITLE], jpeg(picture()), before, clock=clock, own=veil.marks([TITLE]))
    if when == "now":
        assert found.signal and found.covers(TITLE.rect)  # (the clock's word now is never stale)
    else:
        assert not found.signal and not found.covers(TITLE.rect)  # (only the app's own line in its frame: it left)
    # (a new line in the frame: it stands)
    found = d._veil([TITLE, SENDER], jpeg(picture()), before, own=veil.marks([TITLE]))
    assert found.signal
    # (no line inside it: it stands)
    s.banner_said = (session_module.BANNER_OVER, time.monotonic(), [8, 300, 384, 40])
    assert d._veil([TITLE], jpeg(picture()), before, own=veil.marks([TITLE])).signal


def test_the_apps_lines_under_a_layer_are_never_carried_as_the_layers():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text, s.runner_picture = [LINES[0], TITLE, *BANNER, *BELOW], shot()
        await d.run_tool("a", "look", NOSHOT)
        kept = d.control.client("a").picture
        title = veil.mark(TITLE)
        assert not any(m.digest == title.digest for m in kept.veiled)
        assert any(m.digest == veil.mark(SENDER).digest for m in kept.veiled)
        await finish(stop, task)
    run(go)


def test_a_carried_layer_keeps_its_earlier_lines():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text, s.runner_picture = [LINES[0], *BANNER, *BELOW], shot()
        await d.run_tool("a", "look", NOSHOT)
        s.runner_text, s.runner_picture = [LINES[0], SENDER, *BELOW], None  # (the OCR missed its second line)
        await d.run_tool("a", "look", NOSHOT)
        s.runner_text = [LINES[0], PREVIEW, *BELOW]  # (and now reads only that one)
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and d.control.client("a").picture.veil.signal
        await finish(stop, task)
    run(go)


def test_covers_by_the_lines_centre_and_whole_frame_only_from_the_top_left():
    layer = veil.Veil(None, "unproven", reach=220.0)
    assert layer.covers((10.0, 210.0, 50.0, 18.0)) and not layer.covers((10.0, 215.0, 50.0, 18.0))
    assert veil.whole_frame([0, 0, 400, 800], (W, H)) and not veil.whole_frame([0, 40, 400, 800], (W, H))
    assert not veil.whole_frame([40, 0, 400, 800], (W, H))


def test_box_of_pads_the_lines():
    box = veil.box_of([SENDER, PREVIEW], (W, H))
    assert box == (0.0, SENDER.rect[1] - veil.APPEARED_PAD, W,
                   PREVIEW.rect[1] + PREVIEW.rect[3] + veil.APPEARED_PAD - (SENDER.rect[1] - veil.APPEARED_PAD))


def test_appeared_takes_a_line_read_a_letter_otherwise_as_the_same():
    misread = ocr.Seen("Fresh Markot", TITLE.rect, 0.9)
    assert veil.appeared((), [BELOW[0]], [misread, BELOW[0]], daemon_module.Daemon._same_line, [TITLE]) == []
    assert veil.appeared((), [BELOW[0]], [SENDER, BELOW[0]], daemon_module.Daemon._same_line, [TITLE]) == [SENDER]


def test_the_session_frames_of_the_hit():
    async def go():
        s = session_module.Session(object())
        s.tw_version, s.screen, s.turn = 15, (W, H), 0
        s.over_frame = [1, 2, 3, 4]  # (an older hit's)

        async def clear(at, app=None, aimed=None, hands=False):
            return session_module.BANNER_CLEAR
        s._banner_at = clear
        await s.banner_at((200.0, 300.0), SHOP)
        assert s.over_frame is None and s.banner_said[2] is None
        where = {"at": [66, 22]}
        said, frame = s._witness_of({"value": {"identity": "verified", "b": session_module.IN_CALL,
                                               "t": "XCUIElementTypeOther", "r": [8, 8, 384, 80]}}, where)
        assert said == session_module.BANNER_OVER and s.over_frame == [8, 8, 384, 80]
    run(go)


@pytest.fixture
def state(monkeypatch):
    monkeypatch.setattr(session_module.store, "load_state", lambda: {"runner_id": "runner"})
    monkeypatch.setattr(session_module, "FAST_READ", "1")


def test_p1_a_normal_budgets_cut_read_proves_slow_and_a_probes_doesnt(state):
    from test_vision_200 import V9Runner, _app
    runner = V9Runner()
    runner.trees = [{"token": "t1", "tree": _app(SHOP, "Shop"), "tier": "root", "truncated": True},
                    {"token": "t2", "tree": _app(SHOP, "Shop"), "tier": "root", "truncated": True},
                    {"token": "t3", "tree": _app(SHOP, "Shop"), "tier": "full", "truncated": False}]
    s = session_module.Session(runner)
    cap = session_module.READ_CAP.set(daemon_module.PROBE_MS)
    try:
        asyncio.run(s.refresh())
    finally:
        session_module.READ_CAP.reset(cap)
    assert not s.speed.proven_slow(SHOP)  # (the probe's cut read proves nothing)
    asyncio.run(s.refresh())
    assert s.speed.proven_slow(SHOP)  # (the normal budget's)
    asyncio.run(s.refresh())
    assert not s.speed.proven_slow(SHOP)  # (a whole read ends it)


def test_carrying_never_renews_the_layers_time_and_a_sign_does():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text, s.runner_picture = [LINES[0], *BANNER, *BELOW], shot()
        await d.run_tool("a", "look", NOSHOT)
        found = d.control.client("a").picture.veil_at
        s.runner_picture = None
        await d.run_tool("a", "look", NOSHOT)
        kept = d.control.client("a").picture
        assert kept.veil.why == "carried" and kept.veil_at == found  # (carried alone: its time runs on)
        s.runner_picture = shot()
        await d.run_tool("a", "look", NOSHOT)
        assert d.control.client("a").picture.veil_at > found  # (the plate seen again renews it)
        await finish(stop, task)
    run(go)


def test_ocr_true_on_a_whole_tree_sends_the_capture_its_text_was_judged_on():
    from test_picture_first_210 import fast

    async def go():
        s = PictureSession()
        fast(s)
        s.runner_text, s.runner_picture = [LINES[0], *BANNER, *BELOW], marked(picture(plate=True), 100)
        d = make(s)
        stop, task = await started(d)
        feeder = FrameFeeder(d.hub).start(then=jpeg(marked(picture(plate=True), 260)))  # (the stream shows the banner)
        await asyncio.sleep(0.05)
        r = await d.run_tool("a", "look", {"ocr": True})
        assert 'e1 button "Groceries"' in r["text"] and not leaked(r["text"])
        assert px(grey(r), 200, 90) < 30 and px(grey(r), 200, 400) > 225
        # (CodeRabbit, PR #32) the capture the text was judged on (its block at 100), never the stream's frame (260)
        assert px(grey(r), 125, 500) < 30 and px(grey(r), 285, 500) > 225
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_own_proof_needs_the_same_place():
    d = make(PictureSession())
    moved = ocr.Seen("Fresh Market", (150.0, 120.0, 100.0, 22.0), 1.0)
    found = d._veil([moved, *BELOW], jpeg(picture()), None, own=veil.marks([TITLE]))
    assert found.covers(moved.rect) and not d._veil([TITLE, *BELOW], jpeg(picture()), None,
                                                    own=veil.marks([TITLE])).covers(TITLE.rect)


def test_a_touched_line_with_a_new_unexplained_line_near_it_proves_nothing():
    d = make(PictureSession())
    before = daemon_module.PictureSeen(SHOP, {"o1": TITLE, **{f"o{n}": b for n, b in enumerate(BELOW, 2)}}, 0,
                                       band=veil.marks([TITLE]))
    near = ocr.Seen("Meet at the station", (64.0, 100.0, 200.0, 18.0), 1.0)  # (38 pt below the sender's centre)
    found = d._veil([SENDER, near, *BELOW], jpeg(picture()), before, [tuple(TITLE.rect)])
    assert found.covers(SENDER.rect) and found.covers(near.rect)
    alone = d._veil([SENDER, *BELOW], jpeg(picture()), before, [tuple(TITLE.rect)])
    # (PF2d, the lead's decision 2, review PF2c T2: alone in the touched title's box but far wider than the title was:
    # not in its place, so the touch explains nothing)
    assert alone.covers(SENDER.rect)
    changed = ocr.Seen("Fresh Markets", (150.0, 60.0, 106.0, 22.0), 1.0)  # (the title's own words changed in place)
    assert not d._veil([changed, *BELOW], jpeg(picture()), before, [tuple(TITLE.rect)]).covers(changed.rect)


def test_a_witness_whose_region_holds_the_layers_own_line_stands():
    d = make(PictureSession())
    d.session.banner_said = (session_module.BANNER_OVER, time.monotonic(), [8, 50, 384, 40])
    before = daemon_module.PictureSeen(SHOP, {}, 0, band=veil.marks([SENDER]), veiled=veil.marks([SENDER]))
    assert d._veil([SENDER, *BELOW], jpeg(picture()), before).why == "witness"


def test_an_answer_with_no_capture_proves_nothing_for_the_next():
    async def go():
        s = PictureSession()
        s.runner_text, s.runner_picture = list(APP), NO_PICTURE
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        s.runner_picture = None
        r = await d.run_tool("a", "look", NOSHOT)
        assert "Fresh Market" not in r["text"]  # (the look before judged nothing: it proved nothing)
        r = await d.run_tool("a", "look", NOSHOT)
        assert '"Fresh Market"' in r["text"]
        await finish(stop, task)
    run(go)


def test_an_unread_answer_after_notification_center_is_painted_whole():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.clock_said = (session_module.BANNER_OVER, [0, 0, 400, 800])
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said = None
        feeder = FrameFeeder(d.hub).start(then=jpeg(picture()))
        await asyncio.sleep(0.05)
        s.runner_text = session_module.Unanswered("no answer")
        r = await d.run_tool("a", "look", {})
        img = grey(r)
        assert px(img, 200, 100) < 30 and px(img, 200, 600) < 30
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_a_cut_short_look_takes_the_clocks_word():
    d = make(PictureSession())

    class View:
        items: list = []
        ocr: dict = {}
        ocr_text: dict = {}
        app = ("Shop", SHOP)
        own_top = None
    seen = daemon_module.TextRead.of(list(APP), jpeg(picture()), (session_module.BANNER_OVER, [0, 0, 400, 800]))
    answer = d._ocr_lines(View(), {"text": "Elements: none."}, "root", seen, "", 0)
    assert daemon_module.VEIL_WHOLE in answer["text"] and "Groceries" not in answer["text"]


def test_a_title_read_a_letter_otherwise_is_no_new_line():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        taller = ocr.Seen("Fresh Markot", (150.0, 56.0, 100.0, 30.0), 0.9)  # (a letter misread, its box taller)
        s.runner_text = [LINES[0], taller, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        assert daemon_module.VEIL_TOP not in r["text"] and daemon_module.VEIL_UNPROVEN in r["text"]
        await finish(stop, task)
    run(go)


# (2.1.0 round PF2d) each agent call 6 s after the one before, as far as the top's proof by sightings goes (conftest.paced)
pytestmark = pytest.mark.usefixtures("paced")
