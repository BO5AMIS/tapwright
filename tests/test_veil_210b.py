"""Tapwright 2.1.0, round PF2b (review PF2): a system layer over the app is judged on the very capture the text was read
from, in every picture answer and every picture-text path; with no such capture the top band is cut; a layer still there
is never released on time alone; the picture an answer sends has the layer blacked out; a timer's banner is bounded by
the hit test's frame; Notification and Control Center need two signals or SpringBoard's own word; the app's own top
(a count, a promo, the title after a banner, landscape) is cut far less often.

The reviewer's runs (A to Q, REVIEW-PF2.md) are here as tests of the fixed behaviour. The banner fakes cover the app's
title, as a real banner does. Every word of a banner here is made up."""
import asyncio
import base64
import io
import time

import pytest
from PIL import Image, ImageDraw

from fakes import NO_PICTURE, FrameFeeder
from test_daemon import finish, make, started
from test_picture_first_210 import LINES, SHOP, PictureSession
from test_veil_210 import BANNER, BELOW, SENDER, H, W, jpeg, picture, texts

from tapwright import daemon as daemon_module
from tapwright import ocr, veil
from tapwright import session as session_module
from tapwright.control import Refused
from tapwright.session import AppSpeed

TITLE = ocr.Seen("Fresh Market", (150.0, 60.0, 100.0, 22.0), 1.0)  # the app's title, where a banner covers it
NOSHOT = {"screenshot": False}
PLATE = (8.0, 56.0, 384.0, 73.0)


def run(go):
    asyncio.run(go())


@pytest.fixture(autouse=True)
def quick_bonus(monkeypatch):
    monkeypatch.setattr(daemon_module, "BONUS_DELAY", 0.01)


def leaked(text: str) -> bool:
    return "Someone" in text or "station" in text


def banner_screen(plate: bool = True):
    """The text a banner over the app's top shows: the app's title under it is not read (covered)."""
    return [LINES[0], *BANNER, *BELOW], (picture(plate=True) if plate else None)


async def opened(s, text=None):
    d = make(s)
    stop, task = await started(d)
    s.runner_text = text if text is not None else [LINES[0], TITLE, *BELOW]
    await d.run_tool("a", "look", NOSHOT)
    return d, stop, task


# ---- finding 1: a working signal in every answer ----

def test_A_a_first_look_judges_the_plate_on_the_texts_own_capture():
    async def go():
        s = PictureSession()
        s.runner_text, s.runner_picture = banner_screen()
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and not leaked(texts(d)) and daemon_module.VEIL_TOP in r["text"]
        assert s.picture_widths and s.picture_widths[-1] >= W  # (one pixel per point at least)
        await finish(stop, task)
    run(go)


def test_A2_no_capture_of_the_texts_moment_cuts_the_top_band():
    """Fail closed: a runner that sends no picture with its text gets the top band cut, said as such."""
    async def go():
        s = PictureSession()
        s.runner_text, _ = banner_screen()
        s.runner_picture = NO_PICTURE
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and daemon_module.VEIL_UNSEEN in r["text"]
        assert '"Groceries" @24,240' in r["text"]  # (below the band: the app's)
        low = ocr.Seen("Halfway", (24.0, 150.0, 80.0, 20.0), 1.0)
        s.runner_text = [LINES[0], low, *BELOW]  # (a line whose centre is above the band: cut, 220 pt reach)
        r = await d.run_tool("a", "look", NOSHOT)
        assert "Halfway" not in r["text"]
        await finish(stop, task)
    run(go)


def test_B_the_stream_frame_from_before_the_banner_is_never_what_is_judged():
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        feeder = FrameFeeder(d.hub).start(then=jpeg(picture()))  # (the stream: before the banner came)
        await asyncio.sleep(0.05)
        await feeder.stop()
        s.runner_text, s.runner_picture = banner_screen()
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and daemon_module.VEIL_TOP in r["text"]
        await finish(stop, task)
    run(go)


def test_C_a_tap_that_navigates_while_a_banner_arrives():
    async def go():
        s = PictureSession()
        d, stop, task = await opened(s)
        s.runner_text = [LINES[0], *BANNER, ocr.Seen("Checkout", (24.0, 300.0, 100.0, 22.0), 1.0),
                         ocr.Seen("Pay", (24.0, 500.0, 60.0, 20.0), 1.0)]
        s.runner_picture = picture(plate=True)
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert not leaked(r["text"]) and not leaked(texts(d)) and '"Checkout"' in r["text"]
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("plate", [True, False])
def test_D_a_tap_in_the_top_band_while_a_banner_arrives(plate):
    """A touch at y 215 (a tab under the header) explains new text at most TOUCH_REACH above it, never a banner over
    the header; with no plate in the capture the lines are still cut, by the box around them."""
    async def go():
        s = PictureSession()
        d, stop, task = await opened(s)
        s.runner_text, s.runner_picture = banner_screen(plate)
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 215}, **NOSHOT})
        assert not leaked(r["text"]) and not leaked(texts(d))
        assert (daemon_module.VEIL_TOP if plate else daemon_module.VEIL_APPEARED) in r["text"]  # (PF2d, L13)
        # (CodeRabbit, PR #32) the app's line below the band survives the cut: it is among the answer's lines at its place
        # (an unchanged line is no `+` line, so the answer's text may not say it)
        kept = d.control.client("a").picture.lines.values()
        assert any(line.text == "Groceries" and tuple(line.rect[:2]) == (24.0, 240.0) for line in kept), list(kept)
        await finish(stop, task)
    run(go)


def test_E_a_look_after_a_look_false_action_compares_with_the_last_picture_answer():
    async def go():
        s = PictureSession()
        d, stop, task = await opened(s)
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, "look": False})
        view = d.control.client("a")
        assert view.picture is None and view.picture_before is not None  # (M6 for ids; the marks kept, PF2b)
        s.runner_text = [LINES[0], *BANNER, *BELOW]  # (no plate in the capture: the "appeared" rule decides)
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and daemon_module.VEIL_APPEARED in r["text"]
        await finish(stop, task)
    run(go)


def test_M_a_runs_answer_after_look_false_steps_cuts_a_banner():
    async def go():
        s = PictureSession()
        d, stop, task = await opened(s)
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        r = await d.run_tool("a", "run", {"steps": [{"tool": "tap", "target": {"x": 200, "y": 600}},
                                                    {"tool": "tap", "target": {"x": 200, "y": 640}}]})
        assert not leaked(r["text"]) and not leaked(texts(d))
        await finish(stop, task)
    run(go)


# ---- finding 2: never released on time alone ----

def test_F_a_banner_that_stays_past_the_carry_stays_cut_while_a_detector_sees_it(monkeypatch):
    """(PF2c, review PF2b finding 4) no question at the layer's place: a persistent banner (a call's, a timer's) is
    seen by the clock's word on every answer, which renews its layer; nothing is asked of the app."""
    async def go():
        s = PictureSession()
        d, stop, task = await opened(s)
        s.runner_text = [LINES[0], *BANNER, *BELOW]  # (a persistent banner, a call's, a timer's)
        s.clock_said = (session_module.BANNER_OVER, [8, 8, 384, 130])
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and daemon_module.VEIL_TOP in r["text"]
        # (2.1.3) the layer found a second ago: on Windows Python 3.10's monotonic clock (15.6 ms steps) the two looks
        # could fall on one instant, and a renewal then looked like none
        d.control.client("a").picture.veil_at -= 1.0
        first = d.control.client("a").picture.veil_at
        monkeypatch.setattr(daemon_module, "VEIL_CARRY", 0.0)  # (long after, still there)
        s.banner_answer = "slow"  # (the app would hold the runner: it is never asked)
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and daemon_module.VEIL_TOP in r["text"] and s.banner_asks == []
        assert d.control.client("a").picture.veil_at > first  # (renewed: the clock's word saw it again)
        taps = len(s.tap_points)
        with pytest.raises(Refused):
            await d.run_tool("a", "tap", {"target": {"text": "Someone Private"}, **NOSHOT})
        assert len(s.tap_points) == taps
        assert not leaked(texts(d))
        await finish(stop, task)
    run(go)


def test_L_a_banner_read_mid_slide_is_carried_by_its_words_inside_the_layer():
    async def go():
        s = PictureSession()
        d, stop, task = await opened(s)
        up = [ocr.Seen(b.text, (b.rect[0], b.rect[1] - 20, *b.rect[2:]), 1.0) for b in BANNER]
        s.runner_text = [LINES[0], *up, *BELOW]
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert not leaked(r["text"]) and daemon_module.VEIL_APPEARED in r["text"]
        s.runner_text = [LINES[0], *BANNER, *BELOW]  # (it sits now; the next touch is in the top band)
        r = await d.run_tool("a", "tap", {"target": {"x": 380, "y": 215}, **NOSHOT})
        assert not leaked(r["text"]) and not leaked(texts(d))
        await finish(stop, task)
    run(go)


def test_a_plates_lines_are_carried_when_the_next_capture_shows_no_plate():
    async def go():
        s = PictureSession()
        s.runner_text, s.runner_picture = banner_screen()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        assert len(d.control.client("a").picture.veiled) == 2
        s.runner_picture = None  # (the plate not found this time: a busy top, the banner fading)
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and d.control.client("a").picture.veil.why == "carried"  # (PF2c: its name)
        await finish(stop, task)
    run(go)


# ---- finding 3: the picture an answer sends ----

def _pixels(r, *points):
    img = Image.open(io.BytesIO(base64.b64decode(r["image"]))).convert("L")
    sx, sy = img.width / W, img.height / H
    return [img.getpixel((int(x * sx), int(y * sy))) for x, y in points]


def test_J_the_answers_picture_is_the_judged_capture_with_the_layer_blacked_out():
    async def go():
        s = PictureSession()
        s.runner_text, s.runner_picture = banner_screen()
        d = make(s)
        stop, task = await started(d)
        feeder = FrameFeeder(d.hub).start(then=jpeg(picture()))  # (a stream frame with no banner: not what is sent)
        await asyncio.sleep(0.05)
        r = await d.run_tool("a", "look", {})
        assert daemon_module.VEIL_TOP in r["text"] and not leaked(r["text"]) and "image" in r
        inside, beside = _pixels(r, (200, 90), (200, 300))
        assert inside < 20 and beside > 235  # (the plate painted black; the app below as it is)
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_an_actions_picture_has_the_layer_blacked_out():
    async def go():
        s = PictureSession()
        d, stop, task = await opened(s)
        s.runner_text = [LINES[0], *BANNER, *BELOW]  # (no plate: the lines that appeared, their box)
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}})
        assert "image" in r and not leaked(r["text"])
        inside, beside = _pixels(r, (200, 80), (200, 400))
        assert inside < 20 and beside > 235
        await finish(stop, task)
    run(go)


def test_with_no_capture_the_pictures_top_band_is_blacked_out():
    async def go():
        s = PictureSession()
        s.runner_text, _ = banner_screen()
        s.runner_picture = NO_PICTURE
        d = make(s)
        stop, task = await started(d)
        feeder = FrameFeeder(d.hub).start(then=jpeg(picture(plate=True)))
        await asyncio.sleep(0.05)
        r = await d.run_tool("a", "look", {})
        top, low = _pixels(r, (200, 150), (200, 400))
        assert top < 20 and low > 235
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_mask_paints_the_region_and_keeps_the_size():
    img = picture(plate=True, scale=2.0)
    out = Image.open(io.BytesIO(veil.mask(jpeg(img), (W, H), veil.Veil((0.0, 44.0, W, 97.0), "plate"))))
    assert out.size == img.size
    assert max(out.convert("L").crop((0, 46 * 2, int(W * 2), 139 * 2)).getextrema()) < 20
    whole = Image.open(io.BytesIO(veil.mask(jpeg(img), (W, H), veil.Veil(None, "overlay", whole=True))))
    assert max(whole.convert("L").getextrema()) < 20


# ---- finding 4: the timer's banner ----

def test_H_a_tall_layer_is_bounded_by_the_hit_tests_frame():
    async def go():
        s = PictureSession()
        low = ocr.Seen("Someone Private again", (40.0, 300.0, 300.0, 18.0), 1.0)  # (inside [11, 11, 408, 490])
        s.runner_text = [LINES[0], *BANNER, low, ocr.Seen("Bread", (24.0, 600.0, 60.0, 20.0), 1.0)]
        s.clock_said = ("over", [11, 11, 378, 490])  # (the clock point: the timer's banner covers it)
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and '"Bread"' in r["text"] and s.clock_asks == 1
        assert d.control.client("a").picture.veil.reach >= 501  # (PF2c: the cut reaches the frame's bottom)
        assert s.banner_said[0] == "over" and s.banner_said[2] == [11, 11, 378, 490]  # (kept for the next answers)
        await finish(stop, task)
    run(go)


def test_a_gates_witness_keeps_its_hits_frame_as_the_box():
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        s.banner_said = (session_module.BANNER_OVER, time.monotonic(), [8, 56, 384, 73])
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", NOSHOT)
        layer = d.control.client("a").picture.veil
        # (PF2c: the frame's region is cut with the band; the band reaches lower than its 141 pt)
        assert not leaked(r["text"]) and layer.why == "witness" and layer.reach == veil.TOP_BAND
        await finish(stop, task)
    run(go)


def test_the_witness_counts_only_over_and_only_for_its_seconds():
    d = make(PictureSession())
    s = d.session
    s.banner_said = (session_module.BANNER_OVER, time.monotonic(), None)
    assert d._witness() == (True, None)
    s.banner_said = (session_module.BANNER_OVER, time.monotonic() - veil.WITNESS_FOR - 0.1, None)
    assert d._witness()[0] is False
    s.banner_said = (session_module.BANNER_CLEAR, time.monotonic(), None)
    assert d._witness()[0] is False


def test_the_session_keeps_the_over_hits_frame_and_a_clear_replaces_it():
    async def go():
        s = session_module.Session(object())

        async def over_at(*_a, **_k):
            s.over_frame = [8, 56, 384, 73]
            return session_module.BANNER_OVER
        s._banner_at = over_at
        await s.banner_at((200.0, 80.0), SHOP)
        assert s.banner_said[0] == session_module.BANNER_OVER and s.banner_said[2] == [8, 56, 384, 73]

        async def clear_at(*_a, **_k):
            return session_module.BANNER_CLEAR
        s._banner_at = clear_at
        await s.banner_at((200.0, 80.0), SHOP)
        assert s.banner_said[0] == session_module.BANNER_CLEAR and s.banner_said[2] is None
    run(go)


def test_the_clock_question_reads_springboards_word():
    async def go():
        s = session_module.Session(object())
        s.tw_version, s.screen, s.turn = 16, (W, H), 0
        answers = []

        async def hit_once(xy, deadline, where, wait=None, sets_quiet=True):
            assert xy == session_module.HIT_WITNESS
            return answers.pop(0)
        s._hit_once = hit_once

        def answer(bundle, rect, kind="XCUIElementTypeOther"):
            return ("answer", {"value": {"identity": "verified", "b": bundle, "t": kind, "r": list(rect)}}, 0.03)
        answers.append(answer(session_module.SPRINGBOARD, (11, 11, 378, 490)))
        said = await s.clock_layer()
        assert said is not None and said[0] == session_module.BANNER_OVER
        assert s.banner_said is not None and s.banner_said[0] == session_module.BANNER_OVER
        s.banner_said = None
        answers.append(answer(session_module.SPRINGBOARD, (0, 0, W, H)))
        said = await s.clock_layer()
        assert said is not None and said[0] == session_module.BANNER_OVER and s.banner_said is None  # (whole: not kept)
        answers.append(answer(session_module.SPRINGBOARD, (0, 0, W, 54)))
        said = await s.clock_layer()
        assert said is not None and said[0] == session_module.BANNER_CLEAR
        s.turn = 90
        assert await s.clock_layer() is None  # (landscape: not asked)
    run(go)


# ---- finding 5: the plate's thresholds ----

def shot(back=255, card=228, box=PLATE, radius=20.0, gradient=None, scale=3.0):
    img = Image.new("L", (int(W * scale), int(H * scale)), back)
    draw = ImageDraw.Draw(img)
    if gradient is not None:
        lo, hi = gradient
        for row in range(int(260 * scale)):
            draw.line([(0, row), (img.width, row)], fill=int(lo + (hi - lo) * row / (260 * scale)))
    x, y, w, h = box
    draw.rounded_rectangle([x * scale, y * scale, (x + w) * scale, (y + h) * scale], radius=radius * scale, fill=card)
    return img


@pytest.mark.parametrize("kw,strong", [
    ({}, True), ({"card": 243}, True), ({"back": 0, "card": 28}, True), ({"back": 0, "card": 12}, True),
    ({"card": 246}, False), ({"card": 249}, False),  # (9 and 6 levels: found, but they need a second signal)
    ({"box": (11.0, 11.0, 378.0, 150.0), "radius": 36.0, "card": 241}, True),  # (a timer's, 11 pt in, 14 levels)
    ({"box": (11.0, 11.0, 378.0, 150.0), "radius": 36.0, "back": 0, "card": 28}, True),
    ({"gradient": (180, 255)}, True), ({"gradient": (255, 180)}, False),  # (the app's top crossing the plate's grey)
    ({"box": (8.0, 56.0, 384.0, 170.0)}, True),  # (five lines: past the band, its box too)
    ({"box": (8.0, 90.0, 384.0, 100.0), "radius": 12.0}, False),  # (an app's card 8 pt in, lower: never alone)
])
@pytest.mark.parametrize("scale", [3.0, 1.0])
def test_plates_found_at_one_scale_and_which_count_alone(kw, strong, scale):
    found = veil.plate(shot(scale=scale, **kw), (W, H))
    assert found is not None and found.strong is strong
    if kw.get("box", PLATE)[3] == 170.0:
        assert found.box[1] + found.box[3] >= 56 + 170  # (its fifth line is cut too)


@pytest.mark.parametrize("kw", [
    {"box": (16.0, 90.0, 368.0, 100.0), "radius": 12.0},  # (an app's card 16 pt in)
    {"box": (10.0, 100.0, 380.0, 46.0), "radius": 23.0, "card": 235},  # (a search field 10 pt in)
    {"box": (11.0, 11.0, 378.0, 490.0), "radius": 36.0},  # (taller than a plate: the hit test's frame bounds it)
    {"box": (8.0, 56.0, 384.0, 30.0)},  # (shorter than one with two lines)
])
def test_no_plate_for_an_apps_inset_things_or_a_panel_out_of_size(kw):
    assert veil.plate(shot(**kw), (W, H)) is None


def test_a_plate_needs_both_sides():
    img = shot(box=(8.0, 56.0, 600.0, 73.0))  # (reaching past the right edge: one side only)
    assert veil.plate(img, (W, H)) is None


def test_a_weak_plate_counts_with_new_text_inside_it_and_not_alone():
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], TITLE, *BELOW]
        s.runner_picture = shot(box=(8.0, 90.0, 384.0, 100.0), radius=12.0)  # (the app's own card)
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", NOSHOT)
        assert daemon_module.VEIL_TOP not in r["text"]  # (alone: not a layer)
        r = await d.run_tool("a", "look", NOSHOT)  # (PF2c: the first look proved the title the app's own)
        assert '"Fresh Market"' in r["text"] and daemon_module.VEIL_TOP not in r["text"]
        s.runner_text = [LINES[0], TITLE, ocr.Seen("Someone Private", (64.0, 120.0, 180.0, 18.0), 1.0), *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and d.control.client("a").picture.veil.why == "plate"
        await finish(stop, task)
    run(go)


# ---- finding 6: the app's own top ----

def test_G_a_live_counter_in_the_header_is_the_apps_own():
    async def go():
        s = PictureSession()
        badge = ocr.Seen("1", (350.0, 62.0, 14.0, 18.0), 1.0)
        d, stop, task = await opened(s, [LINES[0], TITLE, badge, *BELOW])
        s.runner_text = [LINES[0], TITLE, ocr.Seen("2", badge.rect, 1.0), *BELOW]
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert daemon_module.VEIL_TOP not in r["text"]
        r = await d.run_tool("a", "tap", {"target": {"text": "Fresh Market"}, **NOSHOT})
        assert "Tapped" in r["text"]
        await finish(stop, task)
    run(go)


def test_G2_a_rotating_promo_never_reads_as_a_layer():
    """(PF2c, the lead's rule) a promo that turns is no layer signal (in the place of the one before), so the title
    stays shown; each promo's words show once seen at their place in an answer before (a promo that turns at every
    answer is not shown: the rule's cost)."""
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        promos = [("Free delivery this week", 300.0), ("New: fresh bakery", 210.0), ("Half price fruit", 190.0),
                  ("Order again in one tap", 280.0)]
        for n, (words, width) in enumerate(promos):
            s.runner_text = [LINES[0], TITLE, ocr.Seen(words, (30.0, 150.0, width, 22.0), 1.0), *BELOW]
            r = await d.run_tool("a", "look", NOSHOT)
            assert daemon_module.VEIL_TOP not in r["text"] and words not in r["text"]
            assert n == 0 or '"Fresh Market"' in r["text"]
        r = await d.run_tool("a", "look", NOSHOT)  # (the last one again, at its place)
        assert "Order again in one tap" in r["text"] and '"Fresh Market"' in r["text"]
        await finish(stop, task)
    run(go)


def test_N_after_a_banner_left_the_apps_own_title_is_seen_anew():
    """(PF2d, the lead's decision 1: the layer covered the title's place, so the title is unproven again; before PF2d it
    showed at once.) Seen anew when the banner left, proven by the next answer 6 s later."""
    async def go():
        s = PictureSession()
        d, stop, task = await opened(s)
        s.runner_text = [LINES[0], *BANNER, *BELOW]  # (it covers the title)
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and daemon_module.VEIL_APPEARED in r["text"]
        s.runner_text = [LINES[0], TITLE, *BELOW]  # (it left)
        r = await d.run_tool("a", "look", NOSHOT)
        assert '"Fresh Market"' not in r["text"] and daemon_module.VEIL_TOP not in r["text"]
        r = await d.run_tool("a", "look", NOSHOT)
        assert '"Fresh Market"' in r["text"] and daemon_module.VEIL_TOP not in r["text"]
        await finish(stop, task)
    run(go)


def test_a_layer_found_by_lines_cuts_their_box_not_the_whole_band():
    async def go():
        s = PictureSession()
        search = ocr.Seen("Search products", (20.0, 180.0, 300.0, 24.0), 1.0)
        d, stop, task = await opened(s, [LINES[0], TITLE, search, *BELOW])
        s.runner_text = [LINES[0], *BANNER, search, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and '"Search products"' in r["text"]  # (below the banner's box: the app's)
        await finish(stop, task)
    run(go)


def test_P_a_gates_old_over_with_only_the_apps_lines_in_its_frame_is_stale():
    async def go():
        s = PictureSession()
        d, stop, task = await opened(s)
        s.banner_said = (session_module.BANNER_OVER, time.monotonic() - 6.0, [8, 56, 384, 73])  # (it left since)
        r = await d.run_tool("a", "look", NOSHOT)
        assert '"Fresh Market"' in r["text"] and daemon_module.VEIL_TOP not in r["text"]
        s.runner_text = [LINES[0], *BANNER, *BELOW]  # (with a banner there it stands)
        s.banner_said = (session_module.BANNER_OVER, time.monotonic() - 6.0, [8, 56, 384, 73])
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"])
        await finish(stop, task)
    run(go)


def test_Q_landscape_a_new_line_cuts_its_own_box_in_a_band_of_fixed_points():
    async def go():
        s = PictureSession()
        s.screen = (800.0, 400.0)
        play, menu = ocr.Seen("Play", (300.0, 150.0, 60.0, 20.0), 1.0), ocr.Seen("Menu", (30.0, 350.0, 60.0, 20.0), 1.0)
        d, stop, task = await opened(s, [play, ocr.Seen("Score 10", (30.0, 100.0, 80.0, 20.0), 1.0), menu])
        s.runner_text = [play, ocr.Seen("Total 250", (30.0, 30.0, 80.0, 20.0), 1.0), menu]
        r = await d.run_tool("a", "look", NOSHOT)
        assert '"Play"' in r["text"] and "Total" not in r["text"] and daemon_module.VEIL_APPEARED in r["text"]
        assert veil.band(s.screen) == veil.TOP_BAND_LANDSCAPE
        await finish(stop, task)
    run(go)


# ---- finding 7: Notification Center and Control Center ----

def test_I_an_apps_own_large_time_never_hides_its_screen():
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], ocr.Seen("4:59", (110.0, 200.0, 180.0, 90.0), 1.0),
                         ocr.Seen("Pause", (60.0, 500.0, 80.0, 24.0), 1.0)]
        s.clock_said = (session_module.BANNER_CLEAR, [0, 0, 400, 54])
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", NOSHOT)
        # (CodeRabbit, PR #32) the time's box begins in the top band (200 < 220): it is the band's, shown once proven the
        # app's own (here by its age), as any line of the band; never a whole layer
        assert daemon_module.VEIL_WHOLE not in r["text"] and '"Pause"' in r["text"] and '"4:59"' not in r["text"]
        d._own_skew += daemon_module.OWN_AGE
        r = await d.run_tool("a", "look", NOSHOT)
        assert daemon_module.VEIL_WHOLE not in r["text"] and '"Pause"' in r["text"] and '"4:59"' in r["text"]
        await finish(stop, task)
    run(go)


def test_K_notification_center_with_its_clock_read_otherwise_by_springboards_word():
    async def go():
        s = PictureSession()
        s.runner_text = [ocr.Seen("941", (110.0, 120.0, 180.0, 90.0), 1.0),
                         ocr.Seen("Someone Private: see you", (40.0, 420.0, 300.0, 18.0), 1.0)]
        s.clock_said = (session_module.BANNER_OVER, [0, 0, 400, 800])
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", NOSHOT)
        assert "Someone" not in r["text"] and daemon_module.VEIL_WHOLE in r["text"] and texts(d) == ""
        await finish(stop, task)
    run(go)


def test_control_center_over_the_app_by_springboards_whole_screen_at_the_clock():
    async def go():
        s = PictureSession()
        s.runner_text = [ocr.Seen("Focus", (40.0, 300.0, 80.0, 20.0), 1.0), *BELOW]
        s.clock_said = (session_module.BANNER_OVER, [0, 0, 400, 800])
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", NOSHOT)
        assert daemon_module.VEIL_WHOLE in r["text"] and "Focus" not in r["text"]
        await finish(stop, task)
    run(go)


def test_notification_center_by_its_clock_and_the_clocks_over():
    async def go():
        s = PictureSession()
        s.runner_text = [ocr.Seen("9:41", (110.0, 120.0, 180.0, 90.0), 1.0),
                         ocr.Seen("Someone Private: see you", (40.0, 420.0, 300.0, 18.0), 1.0)]
        s.clock_said = (session_module.BANNER_OVER, None)  # (the status bar redrawn: no frame)
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", NOSHOT)
        assert "Someone" not in r["text"] and daemon_module.VEIL_WHOLE in r["text"]
        await finish(stop, task)
    run(go)


# ---- the lows ----

def test_the_clock_is_asked_inside_the_picture_turn_on_every_picture_answer():
    async def go():
        s = PictureSession()
        d, stop, task = await opened(s)
        asks = s.clock_asks
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert s.clock_asks == asks + 1
        await finish(stop, task)
    run(go)


def test_another_agents_touch_never_explains_this_agents_new_top_text():
    async def go():
        s = PictureSession()
        d, stop, task = await opened(s)
        s.runner_text = [LINES[0], TITLE, *BELOW]
        await d.run_tool("b", "look", NOSHOT)
        await d.run_tool("b", "tap", {"target": {"x": 72, "y": 250}, "look": False})  # (b touches a line it saw)
        assert d.control.client("b").acted and not d.control.client("a").acted
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"])
        await finish(stop, task)
    run(go)


def test_this_agents_own_touch_explains_a_line_inside_its_targets_box():
    """(PF2c, review PF2b finding 1) inside the box of what the touch aimed at, as the last answer had it; a touch
    explains nothing above or beside its target."""
    async def go():
        s = PictureSession()
        d, stop, task = await opened(s, [LINES[0], TITLE, LINES[1], *BELOW])
        await d.run_tool("a", "look", NOSHOT)  # (the search field's line proven: a target with a box)
        field = ocr.Seen("Search groceries", (20.0, 110.0, 300.0, 30.0), 1.0)
        s.runner_text = [LINES[0], TITLE, field, *BELOW]
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 128}, "look": False})
        r = await d.run_tool("a", "look", NOSHOT)
        assert '"Search groceries"' in r["text"] and daemon_module.VEIL_TOP not in r["text"]
        await finish(stop, task)
    run(go)


def test_back_alone_explains_no_new_top_text():
    """(PF2c) what a touch explains is the box of its target: a bare point (back's edge swipe) explains nothing, and
    a box explains only a line whose centre is inside it."""
    d = make(PictureSession())
    line = SENDER
    assert not d._explained(line, [])
    assert not d._explained(line, [(8.0, 400.0)])  # (a point, not a target's box)
    assert d._explained(line, [(60.0, 58.0, 190.0, 26.0)])
    assert not d._explained(line, [(0.0, 200.0, 400.0, 30.0)])  # (a tab under the header: the banner is above)


def test_another_apps_last_answer_is_nothing_to_compare_with():
    async def go():
        s = PictureSession()
        d, stop, task = await opened(s)
        view = d.control.client("a")
        assert d._veil_before(view, SHOP) is view.picture
        assert d._veil_before(view, "com.example.other") is None
        await finish(stop, task)
    run(go)


def test_an_o_ref_whose_point_lies_in_the_stored_layer_is_refused():
    async def go():
        s = PictureSession()
        d, stop, task = await opened(s, [LINES[0], TITLE, *BELOW])
        await d.run_tool("a", "look", NOSHOT)  # (PF2c: o1 is the title, proven by the first look)
        view = d.control.client("a")
        view.picture = daemon_module.dataclasses.replace(view.picture, veil=veil.Veil((0.0, 44.0, W, 97.0), "plate"))
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"ref": "o1"}, **NOSHOT})
        assert str(e.value).startswith("covered: a notification")
        await finish(stop, task)
    run(go)


def test_a_whole_answer_resets_the_covered_refs():
    async def go():
        s = PictureSession()
        d, stop, task = await opened(s)
        d._own_skew += daemon_module.OWN_AGE
        r = await d.run_tool("a", "look", NOSHOT)  # (the title, proven by the first look's age: listed)
        title = next(line.split()[0] for line in r["text"].splitlines() if f'"{TITLE.text}" @' in line)
        # (CodeRabbit, PR #32) a banner over the title as an action on the same screen answers: its ref is covered first
        s.runner_text, s.runner_picture = [LINES[0], *BANNER, *BELOW], picture(plate=True)
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert title in d.control.client("a").picture.covered, d.control.client("a").picture
        s.runner_text = [LINES[0], *BANNER, ocr.Seen("Checkout", (24.0, 300.0, 100.0, 22.0), 1.0)]
        s.runner_picture = picture(plate=True)
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})  # (another screen: a whole list)
        assert d.control.client("a").picture.covered == frozenset()
        await finish(stop, task)
    run(go)


def test_a_text_touch_after_a_wait_reads_the_text_again():
    async def go():
        s = PictureSession()
        d, stop, task = await opened(s)
        seen = []
        real = d._run_tool_core

        async def core(client_id, name, args):
            seen.append(daemon_module._O_REF_CHECK.get())
            return await real(client_id, name, args)
        d._run_tool_core = core
        await d.run_tool("a", "tap", {"target": {"text": "Fruit"}, **NOSHOT})
        assert seen[0] is None  # (the agent's call)
        assert seen[-1] is not None and seen[-1][1] == "Fruit" and seen[-1][3] == (54.0, 310.0)  # (the touch's: checked)
        await finish(stop, task)
    run(go)


def test_veil_kept_is_a_dataclass_and_marks_keep_no_text():
    async def go():
        s = PictureSession()
        s.runner_text, s.runner_picture = banner_screen()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        pic = d.control.client("a").picture
        assert "Someone" not in repr(pic.band) + repr(pic.veiled) + repr(pic.veil)
        await finish(stop, task)
    run(go)


def test_the_app_speed_file_is_read_and_closed(tmp_path):
    path = tmp_path / "speed.json"
    speed = AppSpeed(path=path)
    speed.note(SHOP, True, 300)
    speed.save()
    again = AppSpeed(path=path)
    assert again.kinds(SHOP) == ["f"]


# ---- rules the first mutation pass of this round missed ----

def test_the_clocks_over_with_no_frame_cuts_the_top_band():
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        s.clock_said = (session_module.BANNER_OVER, None)  # (the status bar redrawn: a layer coming or going)
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and d.control.client("a").picture.veil.why == "witness"
        await finish(stop, task)
    run(go)


def test_an_old_witness_stands_when_new_lines_are_in_its_frame():
    """After a tap that opened another screen (the "appeared" rule is off), a gate's over of 6 s ago with the banner's
    new lines in its frame still cuts them."""
    async def go():
        s = PictureSession()
        d, stop, task = await opened(s)
        s.runner_text = [LINES[0], *BANNER, ocr.Seen("Checkout", (24.0, 300.0, 100.0, 22.0), 1.0),
                         ocr.Seen("Pay", (24.0, 500.0, 60.0, 20.0), 1.0)]
        s.banner_said = (session_module.BANNER_OVER, time.monotonic() - 6.0, [8, 56, 384, 73])
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert not leaked(r["text"]) and '"Checkout"' in r["text"]
        await finish(stop, task)
    run(go)


def test_no_plate_for_a_card_whose_edge_falls_inside_the_inner_strip():
    assert veil.plate(shot(box=(14.0, 56.0, 372.0, 73.0)), (W, H)) is None


def test_no_plate_taller_than_a_banner_inside_the_band():
    assert veil.plate(shot(box=(8.0, 8.0, 384.0, 207.0), radius=4.0), (W, H)) is None  # (about 200 pt of sides)


def test_no_plate_is_looked_for_in_landscape():
    img = Image.new("L", (int(H * 3), int(W * 3)), 255)
    ImageDraw.Draw(img).rounded_rectangle([8 * 3, 20 * 3, (H - 8) * 3, 93 * 3], radius=60, fill=228)
    assert veil.plate(img, (H, W)) is None


def test_a_screen_that_had_no_lines_below_and_has_some_now_explains_its_top():
    same = daemon_module.Daemon._same_line
    assert veil.appeared((), [], [*BANNER, *BELOW], same) == []
    assert veil.appeared((), [], list(BANNER), same) == list(BANNER)


def test_a_carried_layers_words_elsewhere_on_the_screen_dont_carry_it():
    async def go():
        s = PictureSession()
        d, stop, task = await opened(s)
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        assert daemon_module.VEIL_APPEARED in r["text"]
        quoted = ocr.Seen(SENDER.text, (24.0, 500.0, 180.0, 18.0), 1.0)  # (the same words in the app, far below)
        s.runner_text = [LINES[0], TITLE, *BELOW, quoted]
        r = await d.run_tool("a", "look", NOSHOT)
        # (PF2d, the lead's decision 1: the title's place was under the layer, so it is seen anew: no layer, not yet shown)
        assert daemon_module.VEIL_TOP not in r["text"] and '"Fresh Market"' not in r["text"]
        r = await d.run_tool("a", "look", NOSHOT)
        assert daemon_module.VEIL_TOP not in r["text"] and '"Fresh Market"' in r["text"]
        await finish(stop, task)
    run(go)


# (2.1.0 round PF2d) each agent call 6 s after the one before, as far as the top's proof by sightings goes (conftest.paced)
pytestmark = pytest.mark.usefixtures("paced")
