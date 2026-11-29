"""Tapwright 2.1.0, round PF2: another app's notification text never reaches an answer. A system layer over the app in
its picture (a banner's plate, the hit test's recent "over", the lock screen's clock of Notification Center, or text
that appeared in the top band that nothing the agent did explains) has its lines cut before they become o refs, change
lines, {text} targets or anything a view keeps; the answer says plainly that the top is covered."""
import asyncio
import io
import time

import pytest
from PIL import Image, ImageDraw

from fakes import FrameFeeder
from test_daemon import finish, make, started
from test_picture_first_210 import LINES, SHOP, PictureSession

from tapwright import daemon as daemon_module
from tapwright import ocr, ui, veil
from tapwright import session as session_module
from tapwright.control import Refused
from tapwright.session import Front, FRONT_APP

W, H = 400.0, 800.0  # the fakes' screen, in points
# a banner as round G measured it (scaled to the fakes' 400 pt): a plate 8 pt in from each side, below the status bar,
# with its app's name, the sender and the message's first line. Its words are made up here; no real one is used
SENDER = ocr.Seen("Someone Private", (64.0, 62.0, 180.0, 18.0), 1.0)
PREVIEW = ocr.Seen("Meet at the station at six", (64.0, 84.0, 260.0, 18.0), 1.0)
BANNER = [SENDER, PREVIEW]
TITLE = ocr.Seen("Groceries", (150.0, 60.0, 100.0, 22.0), 1.0)  # the app's own title in the top band
BELOW = [LINES[2], ocr.Seen("Fruit", (24.0, 300.0, 60.0, 20.0), 1.0), ocr.Seen("Bread", (24.0, 360.0, 60.0, 20.0), 1.0)]


def run(go):
    asyncio.run(go())


@pytest.fixture
def quick_bonus(monkeypatch):
    monkeypatch.setattr(daemon_module, "BONUS_DELAY", 0.01)


def picture(plate: bool = False, inset: float | None = None, dark: bool = False, scale: float = 3.0,
            plate_box=(8.0, 56.0, 384.0, 73.0)) -> Image.Image:
    """An upright screen at `scale` px per point: the app's background, a plate of a banner's material (`plate`), or an
    app's own inset card `inset` points from each side reaching far below the band."""
    back, card = (0, 60) if dark else (255, 228)
    img = Image.new("L", (int(W * scale), int(H * scale)), back)
    draw = ImageDraw.Draw(img)
    if plate:
        x, y, w, h = plate_box
        draw.rounded_rectangle([x * scale, y * scale, (x + w) * scale, (y + h) * scale], radius=20 * scale, fill=card)
    if inset is not None:
        draw.rounded_rectangle([inset * scale, 70 * scale, (W - inset) * scale, 600 * scale], radius=10 * scale, fill=card)
    return img


def jpeg(img: Image.Image) -> bytes:
    out = io.BytesIO()
    img.convert("RGB").save(out, "JPEG", quality=85)
    return out.getvalue()


def thumb(img: Image.Image) -> Image.Image:
    """As the stream's grey thumb is: 1/8 of the capture."""
    return img.resize((img.width // 8, img.height // 8))


def over(s) -> None:
    s.banner_said = (session_module.BANNER_OVER, time.monotonic())


def texts(d) -> str:
    """Everything a view keeps of the picture's text, as one string to search."""
    view = d.control.client("a")
    picture_lines = view.picture.lines.values() if view.picture is not None else []
    return " | ".join([*(line.text for line in picture_lines), *view.ocr_text.values()])


# ---- the detector ----

@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("scale", [3.0, 1.0])  # (PF2b: judged at one pixel per point, whatever the capture's size)
def test_a_banners_plate_is_found_in_the_top_band(dark, scale):
    found = veil.plate(picture(plate=True, dark=dark, scale=scale), (W, H))
    assert found is not None and found.strong  # (where a banner starts, clear contrast: it counts on its own)
    box = found.box
    x, y, w, h = box
    assert y <= 56 + 4 and y + h >= 56 + 73 - 4 and y + h <= veil.TOP_BAND
    assert veil.Veil(box, "plate").covers(SENDER.rect) and veil.Veil(box, "plate").covers(PREVIEW.rect)
    assert not veil.Veil(box, "plate").covers(LINES[2].rect)  # (the app's text below the banner stays)


@pytest.mark.parametrize("scale", [3.0, 3.0 / 8])
def test_no_plate_on_a_plain_screen_an_inset_card_or_a_panel_that_reaches_below_the_band(scale):
    assert veil.plate(picture(scale=scale), (W, H)) is None
    assert veil.plate(picture(inset=16.0, scale=scale), (W, H)) is None  # (an app's card: its sides sit 16 pt in)
    assert veil.plate(picture(inset=8.0, scale=scale), (W, H)) is None  # (8 pt in, but reaching far below the band)
    tall = picture(plate=True, scale=scale, plate_box=(8.0, 56.0, 384.0, 400.0))
    assert veil.plate(tall, (W, H)) is None
    assert veil.plate(picture(plate=True, scale=scale), (H, W)) is None  # (landscape: not looked for)
    assert veil.plate(None, (W, H)) is None
    # two unlike things at the two sides (a dark bar at the left, a light card at the right): no one plate
    two = picture(scale=scale)
    draw = ImageDraw.Draw(two)
    draw.rectangle([8 * scale, 60 * scale, 200 * scale, 130 * scale], fill=40)
    draw.rectangle([200 * scale, 60 * scale, 392 * scale, 130 * scale], fill=228)
    assert veil.plate(two, (W, H)) is None


DATE = ocr.Seen("Saturday, November 28", (110.0, 96.0, 180.0, 20.0), 1.0)


def test_the_lock_screens_clock_with_its_date_is_a_whole_overlay_and_an_apps_own_time_is_not():
    """(PF2b, review PF2 finding 7) the clock alone never decides (an app's own large time looks the same): its date line
    beside it does; the glass clock read without its colon is still the clock."""
    clock = ocr.Seen("9:41", (110.0, 120.0, 180.0, 90.0), 1.0)
    assert veil.overlay([DATE, clock, *BELOW], (W, H))
    assert not veil.overlay([clock, *BELOW], (W, H))  # (an app's timer screen: 4:59 alone)
    assert veil.clock([clock], (W, H)) is clock
    assert veil.clock([ocr.Seen("941", clock.rect, 0.9)], (W, H)) is not None  # (its colon not read)
    assert veil.overlay([DATE, ocr.Seen("941", clock.rect, 0.9)], (W, H))
    far = ocr.Seen("Saturday, November 28", (110.0, 400.0, 180.0, 20.0), 1.0)
    assert not veil.overlay([far, clock], (W, H))  # (a date far from the clock is the app's)
    small = ocr.Seen("9:41", (20.0, 120.0, 40.0, 18.0), 1.0)
    low = ocr.Seen("9:41", (110.0, 600.0, 180.0, 90.0), 1.0)
    assert not veil.overlay([DATE, small, low, *BELOW], (W, H))


def test_marks_keep_no_text_and_match_the_same_words_at_the_same_place():
    m = veil.mark(SENDER)
    assert SENDER.text.encode() not in m.digest and "Someone" not in repr(m)
    assert veil.matches(SENDER, [m])
    assert not veil.matches(ocr.Seen(SENDER.text, (64.0, 300.0, 180.0, 18.0), 1.0), [m])  # (elsewhere)
    assert not veil.matches(PREVIEW, [m])


def test_text_that_appeared_in_the_top_band_while_the_rest_stayed_is_unexplained():
    same = daemon_module.Daemon._same_line
    before = veil.marks([TITLE])
    assert veil.appeared(before, BELOW, [TITLE, *BANNER, *BELOW], same) == BANNER
    assert veil.appeared(before, BELOW, [TITLE, *BELOW], same) == []  # (nothing new)
    misread = ocr.Seen("Grocerles", TITLE.rect, 0.8)  # (the title read a letter otherwise: the same line)
    assert veil.appeared(before, BELOW, [misread, *BELOW], same, [TITLE]) == []
    # (PF2b, finding 6) new words alone in the place of a line before (a count, a turned promo) are the app's own...
    assert veil.appeared(before, BELOW, [misread, *BELOW], same) == []
    count = ocr.Seen("12", (240.0, 62.0, 22.0, 18.0), 1.0)
    assert veil.appeared(veil.marks([ocr.Seen("1", (240.0, 62.0, 14.0, 18.0), 1.0)]), BELOW, [count, *BELOW], same) == []
    # ...but not beside another new line: a banner's sender may fall where the title was, its message below it
    sender = ocr.Seen("Someone Private", (130.0, 61.0, 120.0, 18.0), 1.0)  # (where the title was, about its size)
    assert not veil.in_place(sender, before)  # (PF2c, review PF2b L9: far more text than the title had: another thing)
    assert veil.appeared(before, BELOW, [sender, PREVIEW, *BELOW], same) == [sender, PREVIEW]
    moved = [ocr.Seen(line.text, (line.rect[0], line.rect[1] + 200, *line.rect[2:]), 1.0) for line in BELOW]
    assert veil.appeared(before, BELOW, [*BANNER, *moved], same) == []  # (the screen moved: the agent's move explains it)


def test_the_hit_tests_verdict_is_kept_with_its_time():
    async def go():
        s = session_module.Session(object())

        async def said(*_a, **_k):
            return session_module.BANNER_OVER
        s._banner_at = said
        assert await s.banner_at((200.0, 80.0), SHOP) == session_module.BANNER_OVER
        assert s.banner_said[0] == session_module.BANNER_OVER and time.monotonic() - s.banner_said[1] < 1.0

        async def unsure(*_a, **_k):
            return session_module.BANNER_UNSURE
        s._banner_at = unsure
        await s.banner_at((200.0, 80.0), SHOP)
        assert s.banner_said[0] == session_module.BANNER_OVER  # (an unsure answer doesn't replace a verdict)
    run(go)


# ---- a look ----

def test_a_banner_with_the_hit_tests_witness_and_the_front_naming_the_app_is_never_listed(quick_bonus):
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        s.front_now = Front(FRONT_APP, SHOP)  # (iOS 26.5, round G: the route names the app while a banner shows)
        over(s)
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert "Someone" not in r["text"] and "station" not in r["text"], r["text"]
        assert f"Note: {daemon_module.VEIL_TOP}" in r["text"]
        assert 'o1 "Groceries" @24,240' in r["text"]  # (the app's text below the band stays)
        assert "Someone" not in texts(d) and "station" not in texts(d)
        await finish(stop, task)
    run(go)


def test_without_any_signal_the_apps_own_top_text_shows_from_the_second_look(quick_bonus):
    """(PF2c, the lead's rule) with no layer signal the first look proves the band's lines the app's own; they are
    listed from the next answer on (before PF2c they were listed at once)."""
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], TITLE, LINES[1], *BELOW]
        d = make(s)
        stop, task = await started(d)
        feeder = FrameFeeder(d.hub).start(then=jpeg(picture()))
        await asyncio.sleep(0.05)
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert '"Groceries" @150,60' not in r["text"] and '"Search products"' not in r["text"]
        assert daemon_module.VEIL_TOP not in r["text"] and daemon_module.VEIL_UNPROVEN in r["text"]
        r = await d.run_tool("a", "look", {"screenshot": False})  # (a second look of the same screen)
        assert '"Groceries" @150,60' in r["text"] and '"Search products"' in r["text"]
        assert daemon_module.VEIL_TOP not in r["text"] and daemon_module.VEIL_UNPROVEN not in r["text"]
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_a_banners_plate_in_the_texts_own_capture_cuts_its_lines_with_no_witness(quick_bonus):
    """(PF2b, review PF2 finding 1) the plate is judged on the capture the text was read from (one request), never on
    the stream's frame: here the stream's frame is older and shows no banner."""
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        s.runner_picture = picture(plate=True)
        d = make(s)
        stop, task = await started(d)
        feeder = FrameFeeder(d.hub).start(then=jpeg(picture()))  # (no banner in the stream's frame)
        await asyncio.sleep(0.05)
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert "Someone" not in r["text"] and "station" not in r["text"], r["text"]
        assert daemon_module.VEIL_TOP in r["text"] and '"Groceries" @24,240' in r["text"]
        assert "Someone" not in texts(d)
        assert d.control.client("a").picture.veil.why == "plate"
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_notification_center_over_the_app_shows_none_of_its_text(quick_bonus):
    async def go():
        s = PictureSession()
        clock = ocr.Seen("9:41", (110.0, 120.0, 180.0, 90.0), 1.0)
        message = ocr.Seen("Someone Private: see you", (40.0, 420.0, 300.0, 18.0), 1.0)
        s.runner_text = [DATE, clock, message]
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert "Someone" not in r["text"] and "9:41" not in r["text"] and "November" not in r["text"]
        assert daemon_module.VEIL_WHOLE in r["text"] and texts(d) == ""
        await finish(stop, task)
    run(go)


def test_text_that_appears_in_the_top_band_between_two_looks_with_no_action_is_cut(quick_bonus):
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], TITLE, *BELOW]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        await d.run_tool("a", "look", {"screenshot": False})  # (PF2c: the title proven the app's own)
        s.runner_text = [LINES[0], *BANNER, *BELOW]  # a banner came over the title; the route still names the app
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert "Someone" not in r["text"] and "station" not in r["text"], r["text"]
        assert daemon_module.VEIL_APPEARED in r["text"] and '"Fruit"' in r["text"]  # (PF2d, L13: said as seen)
        r = await d.run_tool("a", "look", {"screenshot": False})  # (still there: still cut, carried)
        # (PF2f, review PF2e L7: a carried layer says so, its own note)
        assert "Someone" not in r["text"] and daemon_module.VEIL_KEPT in r["text"]
        s.runner_text = [LINES[0], TITLE, *BELOW]  # it went
        r = await d.run_tool("a", "look", {"screenshot": False})
        # (PF2d, the lead's decision 1: the layer covered the title's place, so it is unproven again: seen anew here)
        assert '"Groceries" @150,60' not in r["text"] and daemon_module.VEIL_TOP not in r["text"]
        assert daemon_module.VEIL_KEPT not in r["text"]
        r = await d.run_tool("a", "look", {"screenshot": False})  # (6 s later, at the same place: proven again)
        assert '"Groceries" @150,60' in r["text"] and daemon_module.VEIL_TOP not in r["text"]
        assert daemon_module.VEIL_KEPT not in r["text"]
        await finish(stop, task)
    run(go)


def test_a_layer_found_by_mistake_shows_the_apps_text_once_seen_with_no_signal_and_nothing_is_asked(quick_bonus,
                                                                                                   monkeypatch):
    """(PF2c, review PF2b finding 4) no hit question at the layer's place: a line found as a layer's is carried
    VEIL_CARRY s; after that an answer with no layer signal proves it the app's own, and the next lists it."""
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], *BELOW]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        s.runner_text = [LINES[0], TITLE, *BELOW]  # the app's own title drawn late
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert '"Groceries" @150,60' not in r["text"] and daemon_module.VEIL_APPEARED in r["text"]  # (fail closed)
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert '"Groceries" @150,60' not in r["text"] and daemon_module.VEIL_KEPT in r["text"]  # (carried: PF2f, L7)
        monkeypatch.setattr(daemon_module, "VEIL_CARRY", 0.0)
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert '"Groceries" @150,60' not in r["text"]  # (PF2d, decision 5: no clock word, the carry stands)
        s.clock_said = (session_module.BANNER_CLEAR, None)  # (the clock: SpringBoard's own status bar answers)
        for answer in ("unasked", "slow", "unsure", "clear"):
            s.banner_answer = answer
            r = await d.run_tool("a", "look", {"screenshot": False})
        assert '"Groceries" @150,60' in r["text"] and daemon_module.VEIL_TOP not in r["text"]
        assert daemon_module.VEIL_KEPT not in r["text"]
        assert s.banner_asks == []
        await finish(stop, task)
    run(go)


def test_a_carried_layer_is_not_asked_about_before_its_time(quick_bonus):
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], TITLE, *BELOW]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        s.runner_text = [LINES[0], *BANNER, *BELOW]  # (over the title, as a real banner)
        await d.run_tool("a", "look", {"screenshot": False})
        s.banner_answer = "clear"
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert s.banner_asks == [] and "Someone" not in r["text"] and daemon_module.VEIL_KEPT in r["text"]  # (PF2f, L7)
        await finish(stop, task)
    run(go)


# ---- an action's answer ----

def test_a_banner_that_appears_during_an_action_is_cut_from_its_answer(quick_bonus):
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], TITLE, *BELOW]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        # (CodeRabbit, PR #32) a second look the age rule's time later lists the title, so its ref is one the agent has
        d._own_skew += daemon_module.OWN_AGE
        r = await d.run_tool("a", "look", {"screenshot": False})
        title = next(line.split()[0] for line in r["text"].splitlines() if f'"{TITLE.text}" @' in line)
        s.runner_text = [LINES[0], *BANNER, *BELOW]  # (over the title, as a real banner)
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, "screenshot": False})
        assert "Someone" not in r["text"] and "station" not in r["text"], r["text"]
        assert not any(line.startswith("+ ") for line in r["text"].splitlines())
        assert daemon_module.VEIL_APPEARED in r["text"]  # (PF2d, review PF2c L13: said as what was seen)
        assert f"- {title} " not in r["text"], r["text"]  # (the title is under the banner, not gone)
        assert "Someone" not in texts(d)
        await finish(stop, task)
    run(go)


def test_new_top_text_inside_the_touched_target_is_the_apps(quick_bonus):
    """(PF2c, review PF2b finding 1) a touch explains the text inside the box of what it aimed at (here the search
    field's line of the last answer), never a line above or beside it."""
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], TITLE, LINES[1], *BELOW]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        await d.run_tool("a", "look", {"screenshot": False})  # (the search field's line proven the app's own)
        field = ocr.Seen("Search groceries", (20.0, 110.0, 300.0, 30.0), 1.0)  # the touch opened the app's search
        s.runner_text = [LINES[0], TITLE, field, *BELOW]
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 128}, "screenshot": False})
        assert '"Search groceries"' in r["text"] and daemon_module.VEIL_TOP not in r["text"], r["text"]
        await finish(stop, task)
    run(go)


def test_a_new_screen_after_an_action_lists_its_own_top_from_the_next_answer(quick_bonus):
    """(PF2c, the lead's rule) a new screen's top is not proven on its first answer; no detector found anything, so
    the note says so plainly, and the next answer lists it."""
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], TITLE, *BELOW]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        s.runner_text = [LINES[0], ocr.Seen("Checkout", (150.0, 60.0, 100.0, 22.0), 1.0),
                         ocr.Seen("Pay", (24.0, 500.0, 60.0, 20.0), 1.0)]
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, "screenshot": False})
        assert '"Checkout"' not in r["text"] and daemon_module.VEIL_TOP not in r["text"], r["text"]
        assert daemon_module.VEIL_UNPROVEN in r["text"] and '"Pay"' in r["text"]
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert '"Checkout"' in r["text"] and daemon_module.VEIL_UNPROVEN not in r["text"]
        await finish(stop, task)
    run(go)


# ---- touches ----

def test_a_touch_by_an_o_ref_a_layer_now_covers_is_refused_covered(quick_bonus):
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], TITLE, *BELOW]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        await d.run_tool("a", "look", {"screenshot": False})  # o1: the title (PF2c: proven by the first look)
        over(s)
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, "screenshot": False})
        assert "Someone" not in r["text"]
        taps = list(s.tap_points)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"ref": "o1"}, "screenshot": False})
        assert e.value.code == "not_actionable" and str(e.value).startswith("covered: a notification")
        assert s.tap_points == taps  # (nothing touched)
        await finish(stop, task)
    run(go)


def test_a_text_touch_under_a_layer_is_refused_with_the_same_words_as_a_text_nowhere(quick_bonus):
    """(PF2b, review PF2 L8) the refusal says the top is covered, and never whether the hidden text holds the words."""
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        over(s)
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        taps = list(s.tap_points)
        said = []
        for words in ("Someone Private", "Nowhere at all"):
            over(s)
            with pytest.raises(Refused) as e:
                await d.run_tool("a", "tap", {"target": {"text": words}, "screenshot": False})
            assert e.value.code == "not_found" and daemon_module.VEIL_TOP in str(e.value)
            said.append(str(e.value).replace(words, "<words>"))
        assert said[0] == said[1]
        assert s.tap_points == taps
        await finish(stop, task)
    run(go)


# ---- a fast app's cut-short look and wait_for: the picture fallback ----

def test_a_cut_short_trees_picture_lines_leave_a_layer_out():
    d = make(PictureSession())
    over(d.session)

    class View:
        items: list = []
        ocr: dict = {}
        ocr_text: dict = {}
    answer = d._ocr_lines(View(), {"text": "Screen 400x800 pt\nElements: none."}, "root", [LINES[0], *BANNER, *BELOW],
                          "", 0)
    assert "Someone" not in answer["text"] and "station" not in answer["text"]
    assert daemon_module.VEIL_TOP in answer["text"] and '"Fruit"' in answer["text"]


def test_wait_for_never_finds_a_text_only_a_layer_shows():
    """(PF2c) never found, and (review PF2b L10) never proven absent either: lines were cut there."""
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        d = make(s)
        stop, task = await started(d)
        token = daemon_module._CALLER.set("a")  # (the call's agent, as run_tool sets it)
        target = ui.Target(text="Someone Private")
        assert await d._presence([], target, "text", "Someone Private", True, 2.0) is None  # (not proven the app's)
        over(s)
        assert await d._presence([], target, "text", "Someone Private", True, 2.0) is None
        assert await d._presence([], ui.Target(text="Fruit"), "text", "Fruit", True, 2.0) is True
        daemon_module._CALLER.reset(token)
        await finish(stop, task)
    run(go)


def test_back_by_picture_never_takes_a_layers_word_for_the_apps_back_button():
    async def go():
        s = PictureSession()
        back = ocr.Seen("Back", (12.0, 62.0, 40.0, 20.0), 1.0)
        s.runner_text = [LINES[0], back, *BELOW]
        d = make(s)
        stop, task = await started(d)
        token = daemon_module._CALLER.set("a")  # (the call's agent, as run_tool sets it)
        found, _, _ = await d._own_back_in_picture()
        assert found is None  # (PF2c: not proven the app's own yet)
        await d.run_tool("a", "look", {"screenshot": False})  # (seen with no layer signal: the app's)
        d._own_skew += daemon_module.OWN_AGE  # (PF2d: 6 s later, seen again at the same place: proven)
        found, _, _ = await d._own_back_in_picture()
        assert found is not None  # (no layer: the app's own back control)
        over(s)
        found, _, _ = await d._own_back_in_picture()
        assert found is None
        daemon_module._CALLER.reset(token)
        await finish(stop, task)
    run(go)


# (2.1.0 round PF2d) each agent call 6 s after the one before, as far as the top's proof by sightings goes (conftest.paced)
pytestmark = pytest.mark.usefixtures("paced")
