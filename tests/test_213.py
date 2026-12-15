"""2.1.3: the 2.1.2 reviews' deferred Lows. Every unanswered question of a session's start marks the runner; ..."""
import asyncio

import pytest
from test_session import Recorder

from tapwright import session as session_module
from tapwright.device import AppNotAnswering, ConnectionLost
from tapwright.session import Session


@pytest.fixture
def phone(monkeypatch):
    monkeypatch.setattr(session_module.store, "load_state", lambda: {"runner_id": "runner"})
    return Recorder()


@pytest.mark.parametrize("suffix", ["/window/size", "/appium/settings"])
def test_an_unanswered_start_read_after_post_session_marks_the_runner(phone, suffix):
    """REVIEW-LAST-212 L1: only POST /session and /wda/locked set unanswered_at. window/size (the read most likely to hang
    behind a frozen app) and the settings POST left it unset, so the next session's POST queued behind the stuck one."""
    phone.locked, phone.in_front = False, ["com.example.lab"]
    phone.fail[suffix] = ConnectionLost(f"WebDriverAgent didn't answer GET /session/S{suffix} within 10 s")
    s = Session(phone)
    with pytest.raises((AppNotAnswering, ConnectionLost)):
        asyncio.run(s.ensure())
    assert s.sid is None and s.unanswered_at is not None
    phone.requests.clear()
    asyncio.run(s.ensure())
    paths = [path for _, path, _ in phone.requests]
    assert s.sid == "S" and paths.index("/wda/locked") < paths.index("/session")  # the heartbeat first


def test_a_dropped_line_at_window_size_doesnt_mark_the_runner(phone):
    """A dead line is not a question still held by the runner: no heartbeat wait on the next start."""
    phone.fail["/window/size"] = ConnectionLost("the line to the phone dropped")
    s = Session(phone)
    with pytest.raises(ConnectionLost):
        asyncio.run(s.ensure())
    assert s.unanswered_at is None
