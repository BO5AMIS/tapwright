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


def test_a_wait_longer_than_the_recheck_window_on_a_frozen_app_keeps_its_banner_check():
    """REVIEW-LAST-212 L2: a `wait` on a stuck app sleeps first and makes the top touch's check after; its age was
    measured from the touch to after the sleep, so `wait 10` dropped it and the agent never heard a banner took its
    touch. The age is measured to the call's start now."""
    from fakes import FakeSession
    from test_daemon import finish, make, started, until_stuck

    from tapwright import daemon as daemon_module

    async def go():
        s = FakeSession()
        s.stuck = AppNotAnswering("com.example.lab", "Lab")
        d = make(s, ready_wait=2.0)
        stop, task = await started(d, until=())
        await until_stuck(d)
        d._recheck["a"] = (("Lab", "com.example.lab"), d.control.clock(), d.control.person_generation)
        taken: list[tuple] = []

        async def taken_away(view, before, read=None, top=None):
            taken.append(before)
            return "Mail came to the front after your touch; Lab was opened again."
        d._taken_away = taken_away
        fake_sleep = d.control.sleep

        async def sleep(seconds):
            await fake_sleep(seconds)
            if seconds == 10.0:  # the app answers again during the wait
                s.stuck = None
                for _ in range(300):
                    if d.state == "live":
                        break
                    await asyncio.sleep(0.01)
        d.control.sleep = sleep
        assert 10.0 > daemon_module.RECHECK_WITHIN
        r = await d.run_tool("a", "wait", {"seconds": 10.0, "screenshot": False})
        assert taken == [("Lab", "com.example.lab")]
        assert "Mail came to the front after your touch" in r["text"], r["text"]
        await finish(stop, task)
    asyncio.run(go())


def test_a_frame_list_kept_without_its_video_says_how_to_stop_the_note(tmp_path, capsys):
    """REVIEW-LAST-212 L3: a frame list kept without its video is never removed, so every later run to that --out repeats
    the note: it says how to stop it."""
    from test_record_video_cr34_212 import _frames_only

    from tapwright import recordvideo

    frames_part = _frames_only(tmp_path, frames=True)
    assert recordvideo.run(str(tmp_path / "take.mp4"), recover=True) == 1
    err = capsys.readouterr().err
    assert frames_part.exists() and "left as it is; move or delete it to stop this note" in err, err
