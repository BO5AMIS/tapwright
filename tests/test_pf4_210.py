"""2.1.0 round PF4: the first phone session's findings. A banner's wait is bounded by the clock (finding 4: a swipe
that opened the App Switcher answered after 46.5 s); a look during a banner answers from the picture at once (finding
2); a top line that stays still proves alone beside a moving neighbour (finding 3); a carried layer lets go once the
pictures show it left (finding 1). Every banner word is made up; no real app is named."""
import asyncio
import time

import pytest

from test_slow_readable_203 import state  # noqa: F401 - the fixture
from test_vision_200 import V9Runner

from tapwright import daemon as daemon_module
from tapwright import session as session_module
from tapwright.session import Front, FRONT_APP, FRONT_OVER, Session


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
        state, left = await d._front_answer(False, True)
        return time.monotonic() - began, state, left

    took, state, left = run(lambda: go(_Over(0.05)))
    assert took < 0.3 + 0.15, took  # (old: 15 polls of 0.07 s: about 1.1 s)
    assert state.kind == FRONT_OVER and not left
    spent = _Over(0.05, waited=0.3)  # (the read waited the whole of it already)
    took, state, left = run(lambda: go(spent))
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
        banner_over(s)
        d = make(s)
        stop, task = await started(d)
        began = time.monotonic()
        r = await d.run_tool("a", "look", NOSHOT)
        took = time.monotonic() - began
        assert s.tree_reads() == 0 and s.text_levels, s.calls  # (the picture, no tree read)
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
        s.read_text_and_picture = read
        d = make(s)
        stop, task = await started(d)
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
