"""2.1.0 round PF4: the first phone session's findings. A banner's wait is bounded by the clock (finding 4: a swipe
that opened the App Switcher answered after 46.5 s); a look during a banner answers from the picture at once (finding
2); a top line that stays still proves alone beside a moving neighbour (finding 3); a carried layer lets go once the
pictures show it left (finding 1). Every banner word is made up; no real app is named."""
import asyncio
import math
import time

import test_slow_readable_203
from test_vision_200 import V9Runner

from tapwright import daemon as daemon_module
from tapwright import session as session_module
from tapwright.session import Front, FRONT_OVER, Session

state = test_slow_readable_203.state  # (the fixture)


def run(go):
    return asyncio.run(go())


# ---- finding 4: the banner waits are bounded by the clock, not by their sleeps ----

def test_the_reads_banner_wait_ends_by_the_clock_when_each_poll_costs_time(state, monkeypatch):  # noqa: F811
    """(phone 2026-11-29, serve.log 14:08:52-14:09:18) "the read waited 8.0 s" took 26 s: each round was a tree read
    and a process-list question (about 1.4 s), and only the 0.5 s sleeps were counted."""
    monkeypatch.setattr(session_module, "BANNER_WAIT", 0.3)
    monkeypatch.setattr(session_module, "BANNER_POLL", 0.02)

    async def go():
        s = Session(V9Runner())
        reads = [0]

        async def read_tree(timeout, center=False):
            reads[0] += 1
            await asyncio.sleep(0.03)
            return "<XCUIElementTypeApplication/>"

        async def banner(source):
            await asyncio.sleep(0.05)  # (the process list's question)
            return True  # (the App Switcher's tree, taken for a banner: it never leaves)

        async def nothing(source):
            return None
        s._read_tree, s._banner_over_an_app, s._follow_orientation = read_tree, banner, nothing
        began = time.monotonic()
        await s._source(10.0)
        took = time.monotonic() - began
        # (old: 0.3 s of 0.02 s sleeps = 15 rounds of 0.1 s: 1.5 s and more)
        assert took < 0.3 + 0.25, took
        assert 0.3 <= s.banner_waited < 0.3 + 0.15
    run(go)


class _Over:
    """A session whose front route says SpringBoard is over the app, each question taking `cost` seconds."""

    def __init__(self, cost: float, waited: float = 0.0) -> None:
        self.cost, self.asks, self.banner_waited = cost, 0, waited

    async def front_state(self):
        self.asks += 1
        await asyncio.sleep(self.cost)
        return Front(FRONT_OVER, "com.example.shop")


def test_the_front_questions_banner_wait_ends_by_the_clock_and_counts_the_reads_own_wait(monkeypatch):
    """(serve.log 14:09:18-14:09:35) 8 s of 0.5 s polls took 16.7 s: each front question asked the process list too.
    And the read had already waited its 8 s: the two waits are one now."""
    monkeypatch.setattr(session_module, "BANNER_WAIT", 0.3)
    monkeypatch.setattr(session_module, "BANNER_POLL", 0.02)
    d = daemon_module.Daemon.__new__(daemon_module.Daemon)

    async def go(session):
        d.session = session
        began = time.monotonic()
        front, left = await d._front_answer(False, True)
        return time.monotonic() - began, front, left

    took, front, left = run(lambda: go(_Over(0.05)))
    assert took < 0.3 + 0.15, took  # (old: 15 polls of 0.07 s: about 1.1 s)
    assert front.kind == FRONT_OVER and not left
    spent = _Over(0.05, waited=0.3)  # (the read waited the whole of it already)
    took, front, left = run(lambda: go(spent))
    assert spent.asks == 1 and took < 0.1, took
    half = _Over(0.0, waited=0.15)
    took, _, _ = run(lambda: go(half))
    assert 0.1 <= took < 0.15 + 0.1, took


# ---- finding 2: a look during a banner answers from the picture at once ----

from test_daemon import finish, make, started  # noqa: E402
from test_picture_first_210 import LINES, SHOP, PictureSession  # noqa: E402
from test_veil_210 import BANNER, BELOW, jpeg, picture  # noqa: E402
from test_veil_210b import NOSHOT, leaked  # noqa: E402


class ShotSession(PictureSession):
    """The runner's own shot (route version 11, Session.screen_picture) is the screen as runner_picture has it."""

    async def screen_picture(self, width=None):
        self._record("shot")
        img = self.runner_picture if self.runner_picture is not None else picture()
        if width:
            img = img.resize((int(width), max(1, int(img.height * int(width) / img.width))))
        return jpeg(img)


def banner_over(s, plate=True) -> None:
    s.front_now = Front(FRONT_OVER, SHOP)
    s.runner_picture = picture(plate=plate)
    s.runner_text = [LINES[0], *BANNER, *BELOW]


def test_F2_a_look_while_a_banner_is_over_the_app_answers_from_the_picture_with_no_tree_read():
    """(phone 2026-11-29, t5 #18 #19 #22 #33: 8-12 s) the front route said SpringBoard over the app: the look made a 3.8 s
    tree read SpringBoard answered and waited for the banner to pass. The banner's plate is in the picture: the answer
    comes from it, the band cut, nothing of the banner's words anywhere."""
    async def go():
        s = ShotSession()
        s.runner_text = [LINES[0], *BELOW]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)  # (PF4b, review PF4 H3: the app's screen as the agent saw it before)
        texts = len(s.text_levels)
        banner_over(s)
        began = time.monotonic()
        r = await d.run_tool("a", "look", NOSHOT)
        took = time.monotonic() - began
        assert s.tree_reads() == 0 and len(s.text_levels) > texts, s.calls  # (the picture, no tree read)
        assert not leaked(r["text"]) and '"Groceries"' in r["text"]  # (the app's text below the band is listed)
        assert daemon_module.VEIL_TOP in r["text"] and took < 1.0
        view = d.control.client("a")
        assert view.seen_front.kind == FRONT_OVER  # (a touch near the top waits for it)
        assert not any("Someone" in line.text or "station" in line.text for line in view.picture.lines.values())
        await finish(stop, task)
    run(go)


def test_F2_a_banner_that_comes_while_the_text_is_read_answers_from_the_picture_too():
    async def go():
        s = ShotSession()
        s.runner_picture = picture(plate=True)
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        plain = s.read_text_and_picture

        async def read(level="accurate", width=None):
            got = await plain(level, width)
            s.front_now = Front(FRONT_OVER, SHOP)  # (it came as the text was read)
            return got
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)  # (PF4b, review PF4 H3: the app's screen as the agent saw it before)
        s.runner_text, s.runner_picture = [LINES[0], *BANNER, *BELOW], picture(plate=True)
        s.read_text_and_picture = read
        r = await d.run_tool("a", "look", NOSHOT)
        assert s.tree_reads() == 0 and not leaked(r["text"]) and '"Groceries"' in r["text"]
        await finish(stop, task)
    run(go)


def test_F2_notification_centers_whole_frame_answers_at_once_with_nothing_listed():
    async def go():
        s = ShotSession()
        banner_over(s, plate=False)
        s.clock_said = (session_module.BANNER_OVER, [0, 0, 400, 800])
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", NOSHOT)
        assert s.tree_reads() == 0 and not leaked(r["text"]) and "Groceries" not in r["text"]
        assert daemon_module.VEIL_WHOLE in r["text"]
        await finish(stop, task)
    run(go)


def test_F2_with_nothing_that_shows_a_banner_the_tree_is_read_as_before():
    """(an alert, a sheet: its `Alert:` line comes from the tree) no plate, no frame from the clock or a touch's hit."""
    async def go():
        s = ShotSession()
        banner_over(s, plate=False)
        s.clock_said = (session_module.BANNER_CLEAR, [0, 0, 400, 54])
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", NOSHOT)
        assert s.tree_reads() >= 1 and 'e1 button "Groceries"' in r["text"] and not leaked(r["text"])
        assert s.text_levels == []  # (nothing of the screen's text read for it)
        await finish(stop, task)
    run(go)


# ---- findings 3 and 1: lines judged by their own pixels ----

from PIL import Image, ImageDraw  # noqa: E402

from tapwright import ocr  # noqa: E402

AGE = daemon_module.OWN_AGE
STEP = 1.5  # (seconds between the session's looks on the phone)
HEADER = ocr.Seen("Home address", (60.0, 66.0, 120.0, 16.0), 1.0)  # the app's header in the band
# a promo under it that turns every 3 s: its line's centre 40 pt below the header's (the group's reach), 18 pt clear of
# the header's box (outside the pixels around it)
SLIDES = [ocr.Seen("Deals you love", (20.0, 100.0, 220.0, 28.0), 1.0),
          ocr.Seen("New flavors here", (20.0, 100.0, 180.0, 28.0), 1.0),
          ocr.Seen("Order today", (20.0, 100.0, 140.0, 28.0), 1.0)]


def drawn(lines, plate=None) -> Image.Image:
    """The screen as its lines draw it: each line's box filled with stripes its words decide (other words, other
    pixels), and a banner's plate when `plate` (x, y, w, h)."""
    img = Image.new("L", (400, 800), 255)
    draw = ImageDraw.Draw(img)
    if plate is not None:
        x, y, w, h = plate
        draw.rounded_rectangle([x, y, x + w, y + h], radius=20, fill=228)
    for line in lines:
        x, y, w, h = line.rect
        code = sum(ord(c) * (i + 1) for i, c in enumerate(line.text))
        for k in range(int(w)):
            if (k * 7 + code) % 5 < 2:
                draw.line([x + k, y, x + k, y + h], fill=(code % 120) + 20)
    return img


class DrawnSession(ShotSession):
    """The runner's picture is drawn from the lines it reads now (`plate`: a banner's plate in it too)."""

    def __init__(self) -> None:
        super().__init__()
        self.plate = None
        self.unread: list = []  # (PF4c) lines drawn that the read doesn't give: the app's own line the OCR missed

    async def read_text_and_picture(self, level="accurate", width=None):
        self.runner_picture = drawn([line for line in [*self.runner_text, *self.unread] if line.rect[1] >= 50],
                                    self.plate)
        return await super().read_text_and_picture(level, width)


def later(d, seconds: float) -> None:
    d._own_skew += seconds


def shows(r, line) -> bool:
    return f'"{line.text}"' in r["text"]


def test_F3_a_header_beside_a_turning_promo_is_proven_once_it_held_still_8_s():
    """(phone 2026-11-29: the header beside the promo proved in 1 look of 10) the promo within 40 pt turns every 3 s;
    the header's own pixels never change: it shows from 8 s on, in every look, the promo's words never."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        t = 0.0
        seen_at = []
        while t <= 3 * AGE:
            s.runner_text = [LINES[0], HEADER, SLIDES[int(t // 3) % 3], *BELOW]
            r = await d.run_tool("a", "look", NOSHOT)
            assert not any(shows(r, slide) for slide in SLIDES), (t, r["text"])
            if shows(r, HEADER):
                seen_at.append(t)
            later(d, STEP)
            t += STEP
        assert seen_at and seen_at[0] >= AGE, seen_at  # (never before it held still 8 s)
        # (CodeRabbit, PR #32) from the first look at or after AGE (9 s at a 1.5 s pace), never a later one, then in every
        first = math.ceil(AGE / STEP)
        assert seen_at == [x * STEP for x in range(first, int(3 * AGE / STEP) + 1)], seen_at
        await finish(stop, task)
    run(go)


SENDER = ocr.Seen("Someone Private", (64.0, 62.0, 180.0, 18.0), 1.0)


def test_F3_a_second_preview_under_an_unchanged_sender_changes_its_pixels_so_the_sender_waits_again():
    """The group rule's case, judged by pixels: the preview 4 pt under the sender lies in the picture around the
    sender's box, so a new preview ends the sender's run (looks every 1.5 s, no sign, no plate)."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        first = ocr.Seen("Meet at the station at six", (64.0, 84.0, 260.0, 18.0), 1.0)
        second = ocr.Seen("Bring the blue bag along", (64.0, 84.0, 240.0, 18.0), 1.0)
        t = 0.0
        while t <= 6.0 + AGE - STEP:
            s.runner_text = [LINES[0], SENDER, first if t < 6.0 else second, *BELOW]
            r = await d.run_tool("a", "look", NOSHOT)
            assert not leaked(r["text"]) and "Bring" not in r["text"], (t, r["text"])
            later(d, STEP)
            t += STEP
        await finish(stop, task)
    run(go)


def test_F3_a_line_that_came_with_a_layers_sign_keeps_the_group_rule():
    """(a banner's own lines: new to the band with a sign) still pixels alone never prove them: a banner's plate seen
    as they came, then no sign; its lines rest unchanged while a line within 40 pt keeps changing."""
    d = make(DrawnSession())
    preview = ocr.Seen("Meet at the station", (64.0, 84.0, 200.0, 18.0), 1.0)
    ticker = [ocr.Seen(f"{n} new deals today", (64.0, 120.0, 200.0, 16.0), 1.0) for n in range(3, 20)]

    def read_now(lines, with_plate):
        token = daemon_module._CALLER.set("a")
        try:
            img = drawn([line for line in lines if line.rect[1] >= 50], BANNER_PLATE if with_plate else None)
            seen = daemon_module.TextRead.of(list(lines), jpeg(img))
            return d._veil_now(d._picture_lines(list(lines)), seen, view=d.control.client("a"))
        finally:
            daemon_module._CALLER.reset(token)
    read_now([LINES[0], *BELOW], False)
    later(d, STEP)
    read_now([LINES[0], SENDER, preview, ticker[0], *BELOW], True)  # (it comes, with its plate)
    for n in range(1, 12):
        later(d, STEP)
        got = read_now([LINES[0], SENDER, preview, ticker[n], *BELOW], False)
        assert got.covers(SENDER.rect) and got.covers(preview.rect), n


BANNER_PLATE = (8.0, 56.0, 384.0, 73.0)
PROMO = ocr.Seen("Fresh deals daily", (20.0, 160.0, 200.0, 20.0), 1.0)  # (lower in the band: clear of the banner)


def test_F1_the_carry_lets_go_once_the_pictures_show_the_banner_left_with_no_clock_word():
    """(phone 2026-11-29 13:56-13:59: the band cut for minutes after the last banner; the clock's SpringBoard word never
    came) a promo line new to the band as a banner came was carried as the banner's; once it has held still 8 s it is
    no layer's, the carry ends and the header shows again. (PF4c, the lead's decision) only when the band RETURNED to
    what it was before the sign: here the promo was in the picture all along, unread until the banner came. A promo
    that turned with the banner (the band never returns) stays carried: test_pf4b_210's PF4c tests."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        t = 0.0
        s.runner_text, s.unread = [LINES[0], HEADER, *BELOW], [PROMO]
        while t < AGE + 2 * STEP:  # (the header proven)
            r = await d.run_tool("a", "look", NOSHOT)
            later(d, STEP)
            t += STEP
        assert shows(r, HEADER)
        s.plate = BANNER_PLATE  # (a banner over the header; the promo is read from the same moment)
        s.runner_text, s.unread = [LINES[0], *BANNER, PROMO, *BELOW], []
        for _ in range(3):
            r = await d.run_tool("a", "look", NOSHOT)
            assert not leaked(r["text"]) and not shows(r, PROMO)
            later(d, STEP)
        s.plate = None  # (the banner left; no clock word ever comes)
        s.runner_text = [LINES[0], HEADER, PROMO, *BELOW]
        left, kept = 0.0, []
        while left <= 2 * AGE:
            r = await d.run_tool("a", "look", NOSHOT)
            assert not leaked(r["text"])
            kept.append(daemon_module.VEIL_KEPT in r["text"])
            later(d, STEP)
            left += STEP
        assert not any(kept[-4:]), kept  # (the carry ended)
        assert shows(r, HEADER), r["text"]
        # (the promo line came with the banner's sign: it waits its own 8 s from the end of the signs, as a group)
        for _ in range(int(AGE / STEP) + 1):
            r = await d.run_tool("a", "look", NOSHOT)
            later(d, STEP)
        assert shows(r, HEADER) and shows(r, PROMO) and not leaked(r["text"]), r["text"]
        await finish(stop, task)
    run(go)


def test_F1_a_carried_line_whose_pixels_keep_changing_stays_carried():
    """The carry lets go only of what held still: a banner's line that stays (its plate gone from the picture, its
    preview's pixels changing as a timer counts) is still the layer's."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text = [LINES[0], *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        later(d, STEP)
        s.plate = BANNER_PLATE
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        s.plate = None
        for n in range(12):
            later(d, STEP)
            count = ocr.Seen(f"0:{59 - n:02d} left", (64.0, 106.0, 80.0, 18.0), 1.0)
            s.runner_text = [LINES[0], *BANNER, count, *BELOW]
            r = await d.run_tool("a", "look", NOSHOT)
            assert not leaked(r["text"]), (n, r["text"])
        await finish(stop, task)
    run(go)


def test_F1_a_text_tap_on_a_proven_top_line_beside_the_turning_promo_goes():
    """(phone 2026-11-29: `tap {text: "Search for stores or products"}` at y 149 was refused while the band stayed cut)
    the search line held still 8 s beside the turning promo: a tap by its words goes, the promo turning meanwhile."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        search = ocr.Seen("Search for stores", (20.0, 150.0, 300.0, 24.0), 1.0)
        t = 0.0
        while t <= AGE + 2 * STEP:
            s.runner_text = [LINES[0], HEADER, SLIDES[int(t // 3) % 3], search, *BELOW]
            r = await d.run_tool("a", "look", NOSHOT)
            later(d, STEP)
            t += STEP
        assert shows(r, search), r["text"]
        s.runner_text = [LINES[0], HEADER, SLIDES[int(t // 3 + 1) % 3], search, *BELOW]  # (the promo turned again)
        r = await d.run_tool("a", "tap", {"target": {"text": "Search for stores"}, **NOSHOT})
        assert r["text"].startswith("Tapped"), r["text"]
        await finish(stop, task)
    run(go)
