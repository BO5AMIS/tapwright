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
