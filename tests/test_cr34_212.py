"""CodeRabbit, PR #34 (2.1.2): a stuck mark ends with the app's process, every way it can end; a session asked again on
the same runner waits for its heartbeat; `wait` sleeps first even with a touch check pending; a killed recording keeps
its take on a still screen, and its recovery never loses or overstates a frame list."""
import asyncio

from test_session import Recorder

from tapwright import session as session_module
from tapwright.session import Session

SHOP = "com.example.shop"


def run(go):
    asyncio.run(go())


def _bare() -> Session:
    s = object.__new__(Session)
    s.device = Recorder()
    return s


def test_a_mark_made_before_any_pid_was_seen_is_bound_to_the_first_pid_then_ends_with_it():
    """CodeRabbit 4788813355: a mark made while no pid of the app was known (pid None) was never dropped by see_pid, so a
    relaunch (a new pid) left the app taken as stuck and its top-zone touches refused."""
    s = _bare()
    s._busy_cut(SHOP)
    s._busy_cut(SHOP)
    assert s.app_stuck(SHOP) is not None and s.app_stuck(SHOP).pid is None
    s.see_pid(SHOP, 7)  # the first pid seen of it: the mark is that process's
    assert s.app_stuck(SHOP) is not None and s.app_stuck(SHOP).pid == 7
    s.see_pid(SHOP, 7)
    assert s.app_stuck(SHOP) is not None  # (the same process)
    s.see_pid(SHOP, 2821)  # a relaunch
    assert s.app_stuck(SHOP) is None


def test_a_cut_read_that_names_its_process_records_the_pid():
    """CodeRabbit 4788813355: a read cut for size (not a busy cut, not whole) named the app's process at its root but the
    pid was not kept, so a mark made later had no pid to end with."""
    from test_slow_readable_203 import ITEM, _app
    from test_vision_200 import V9Runner

    runner = V9Runner()
    runner.trees = [{"token": "t", "tree": _app(SHOP, "Shop", [ITEM] * 8), "tier": "shallow", "truncated": True,
                     "why": "full: budget (after 2900 ms)"}]  # cut for size: neither whole nor a busy cut
    s = Session(runner)
    s.sid, s.tw_version = "S", 11
    source = asyncio.run(s._compact_tree(5.0, since=False, budget_ms=3000, budget_for=SHOP))
    assert source is not None and s.last_tier == "shallow" and s.app_stuck(SHOP) is None
    assert s.pid_of(SHOP) == 7  # the root's process, kept


def test_a_whole_short_read_after_a_picture_answer_ends_the_stuck_mark():
    """CodeRabbit 4788813375: bonus_tree's whole read of the app proves its process answers, yet only a call's read
    cleared the mark: the app's top-zone touches stayed refused. A cut one leaves the mark."""
    from test_slow_readable_203 import ITEM, _app
    from test_vision_200 import V9Runner

    runner = V9Runner()
    s = Session(runner)
    s.sid, s.tw_version = "S", 11

    async def front_app():
        return (SHOP, 7)
    s.front_app = front_app
    s._busy_cut(SHOP, 7)
    s._busy_cut(SHOP, 7)
    runner.trees = [{"token": "t", "tree": _app(SHOP, "Shop"), "tier": "root", "truncated": True}]
    assert asyncio.run(s.bonus_tree(SHOP, 500, 1.0)).source is None
    assert s.app_stuck(SHOP) is not None  # (cut: says nothing new)
    runner.trees = [{"token": "t", "tree": _app(SHOP, "Shop", [ITEM]), "tier": "full", "truncated": False}]
    assert asyncio.run(s.bonus_tree(SHOP, 500, 1.0)).source is not None
    assert s.app_stuck(SHOP) is None and s.stuck_marks.get(SHOP) is None


def test_close_app_on_a_frozen_app_ends_its_stuck_mark():
    """CodeRabbit 4788813295: the close of an app the reconnect found frozen (_close_stuck) killed it but left its stuck
    mark (and its launch conditions); a mark with no pid then outlived the relaunch its words advise."""
    from fakes import FakeSession
    from test_daemon import finish, make, started, until_stuck

    from tapwright.device import AppNotAnswering

    async def go():
        s = FakeSession()
        s.stuck = AppNotAnswering("com.example.lab", "Lab")
        ended: list[str] = []
        s.app_ended = ended.append
        d = make(s, ready_wait=2.0)
        d._launched_with["com.example.lab"] = {"arguments": ["-x"]}
        stop, task = await started(d, until=())
        await until_stuck(d)
        r = await d.run_tool("a", "close_app", {"app": "lab"})
        assert r["text"] == "Closed Lab (com.example.lab), which wasn't answering."
        assert ended == ["com.example.lab"] and "com.example.lab" not in d._launched_with
        await finish(stop, task)
    run(go)


def test_a_session_asked_again_after_an_unanswered_start_waits_for_the_heartbeat(monkeypatch):
    """CodeRabbit 4788813364: POST /session that got no answer didn't set unanswered_at (only _call did), so the daemon's
    second ask on the same runner (_session_again_on_runner) went straight out and queued behind the first."""
    from tapwright.device import ConnectionLost
    import pytest

    monkeypatch.setattr(session_module, "LOCK_WAIT", 0.01)
    monkeypatch.setattr(session_module.store, "load_state", lambda: {"runner_id": "runner"})
    phone = Recorder()
    original, order, silent = phone.http, [], [1]

    async def http(method, path, payload=None, timeout=30.0):
        order.append((method, path))
        if path == "/session" and silent[0]:
            silent[0] -= 1
            raise ConnectionLost(f"WebDriverAgent didn't answer {method} {path} within {timeout:.0f} s")
        return await original(method, path, payload, timeout)
    phone.http = http
    s = Session(phone)
    with pytest.raises(ConnectionLost):
        asyncio.run(s.ensure())
    assert s.sid is None and s.unanswered_at is not None
    order.clear()
    asyncio.run(s.ensure())
    assert s.sid == "S"
    beat = order.index(("GET", "/wda/locked"))
    assert beat < order.index(("POST", "/session"))  # the heartbeat first


def test_wait_on_a_frozen_app_sleeps_first_with_a_touch_check_pending():
    """CodeRabbit 4788813283: the check a top touch leaves for the next call (_recheck) ran before `wait`'s sleep-first
    path, and its wait_connected refused at once on the frozen app: `wait` answered not_answering without waiting."""
    import time

    from fakes import FakeSession
    from test_daemon import finish, make, started, until_stuck

    from tapwright.control import Refused
    from tapwright.device import AppNotAnswering

    async def go():
        s = FakeSession()
        s.stuck = AppNotAnswering("com.example.lab", "Lab")
        d = make(s, ready_wait=2.0)
        stop, task = await started(d, until=())
        await until_stuck(d)
        d._recheck["a"] = (("Lab", "com.example.lab"), time.monotonic(), d.control.person_generation)
        clock = d.control.clock
        began = clock()
        try:
            await d.run_tool("a", "wait", {"seconds": 3.0, "screenshot": False})
            code, said = "ok", ""
        except Refused as e:
            code, said = e.code, str(e)
        assert clock() - began >= 3.0 and code == "not_answering", (clock() - began, said)
        assert said.startswith("Waited 3.0 s; the app in front still isn't answering"), said
        await finish(stop, task)
    run(go)
