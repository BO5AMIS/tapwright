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
