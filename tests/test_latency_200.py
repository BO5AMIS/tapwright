"""2.0 latency, measured on the phone 2026-11-26: the phone's list of installed apps takes about a second to ask for, and
open_app, close_app, the first look at a built-in app and the call after a close_app each asked for it; close_app waited a
second for the runner's own terminate of an app iOS had already ended; and the call after the agent's own close_app looked
for a crash of the app it had closed."""
import asyncio

import pytest
from test_daemon import finish, make, run, started
from test_diagnostics import die, opened, tuned
from test_session import SETTINGS_TREE, Recorder, with_answers

from tapwright import daemon as daemon_module, session as session_module, ui as ui_module
from tapwright.session import Session


class Apps(Recorder):
    """A phone whose list of installed apps counts how often it is asked, and can take a while."""

    def __init__(self):
        super().__init__()
        self.reads, self.takes = 0, 0.0
        self.listed = [{"bundle_id": "app.example.one", "name": "One", "version": "1", "build": "1"}]

    async def user_apps(self):
        self.reads += 1
        if self.takes:
            await asyncio.sleep(self.takes)
        return list(self.listed)


@pytest.fixture(autouse=True)
def set_up(monkeypatch):
    monkeypatch.setattr(session_module.store, "load_state", lambda: {"runner_id": "runner"})


def a_session(front: str = "com.apple.springboard") -> tuple[Session, Apps, dict]:
    phone = Apps()
    answers = {ui_module.SOURCE_PATH: {"value": SETTINGS_TREE},
               "/wda/activeAppInfo": {"value": {"bundleId": front, "name": front}}}
    with_answers(phone, answers)
    return Session(phone), phone, answers


def test_the_installed_apps_are_asked_for_once_and_kept():
    async def go():
        s, phone, _ = a_session()
        first = await s.apps()
        assert await s.apps() == first and phone.reads == 1  # the second answer costs nothing
        phone.listed.append({"bundle_id": "app.example.two", "name": "Two", "version": "1", "build": "1"})
        assert len(await s.apps()) == 1  # (the kept list, until it is stale or a fresh one is asked for)
        assert len(await s.apps(fresh=True)) == 2 and phone.reads == 2 and s.app_names["app.example.two"] == "Two"
    asyncio.run(go())


def test_a_stale_list_is_given_at_once_and_read_again_behind_the_call(monkeypatch):
    async def go():
        s, phone, _ = a_session()
        await s.apps()
        monkeypatch.setattr(session_module, "APPS_STALE", -1.0)  # (stale at once: py3.10 on Windows may measure 0 s)
        phone.listed.append({"bundle_id": "app.example.two", "name": "Two", "version": "1", "build": "1"})
        phone.takes = 0.05
        # nothing was waited for: the call answers in its first step, without giving the loop a turn (a wait of any length,
        # for the read or anything else, would suspend it), while the read behind it is still going (not a time bound: on
        # a busy computer, or py3.10's 15.6 ms clock on Windows, the time measured says nothing certain; CodeRabbit, PR #35)
        call = s.apps()
        try:
            call.send(None)
        except StopIteration as answered:
            listed = answered.value
        else:
            call.close()
            pytest.fail("the call with a kept list waited for something before it answered")
        assert len(listed) == 1 and s._apps_task is not None and not s._apps_task.done()
        assert len(await s.apps()) == 1
        await s._apps_task
        assert phone.reads == 2  # one read behind, not one for each call
        assert len(await s.apps()) == 2 and "app.example.two" in s.app_names
    asyncio.run(go())


def test_a_failed_read_behind_a_call_fails_nothing(monkeypatch):
    async def go():
        s, phone, _ = a_session()
        kept = await s.apps()
        monkeypatch.setattr(session_module, "APPS_STALE", -1.0)  # (stale at once: py3.10 on Windows may measure 0 s)

        async def broken():
            raise RuntimeError("the phone's app list can't be had")
        phone.user_apps = broken
        assert await s.apps() == kept
        await asyncio.wait({s._apps_task})
        assert await s.apps() == kept  # the kept list stays
    asyncio.run(go())


def test_the_first_look_at_a_built_in_app_does_not_wait_for_the_list():
    """Calculator, Settings, the Clock: no list of installed apps holds them, and each first look paid a second to learn it."""
    async def go():
        s, phone, answers = a_session()
        await s.read_app_names()
        answers["/wda/activeAppInfo"] = {"value": {"bundleId": "com.apple.calculator", "name": "Calculator"}}
        phone.takes = 0.2
        began = asyncio.get_running_loop().time()
        assert (await s.snapshot()).app == ("Calculator", "com.apple.calculator")  # WebDriverAgent's own name
        assert asyncio.get_running_loop().time() - began < 0.15
        await s._apps_task
        assert phone.reads == 2  # read once more, behind the answer
        await s.snapshot()
        assert phone.reads == 2  # and not asked for again
    asyncio.run(go())


def test_an_apple_app_installed_since_has_its_name_from_the_next_answer():
    async def go():
        s, phone, answers = a_session()
        await s.read_app_names()
        phone.listed.append({"bundle_id": "com.apple.Pages", "name": "Pages", "version": "1", "build": "1"})
        answers["/wda/activeAppInfo"] = {"value": {"bundleId": "com.apple.Pages", "name": "com.apple.Pages"}}
        await s.snapshot()
        await s._apps_task
        assert (await s.snapshot()).app == ("Pages", "com.apple.Pages")
    asyncio.run(go())


def test_open_app_by_a_built_in_bundle_id_asks_for_no_new_list():
    async def go():
        d = make()
        stop, task = await started(d)
        asked = []
        real = d.session.apps

        async def apps(fresh=False):
            asked.append(fresh)
            return await real(fresh)
        d.session.apps = apps
        await d.run_tool("a", "open_app", {"app": "com.apple.calculator", "look": False})
        assert d.session.launched[-1] == "com.apple.calculator" and True not in asked
        await finish(stop, task)
    run(go)


def test_a_name_the_kept_list_lacks_is_looked_for_in_a_fresh_one():
    """An app installed since the list was read is found by its name; one that isn't there is still refused."""
    async def go():
        d = make()
        stop, task = await started(d)
        real = d.session.apps
        asked = []

        async def apps(fresh=False):
            asked.append(fresh)
            if fresh:
                d.session.installed.append({"bundle_id": "app.example.fresh", "name": "Freshly", "version": "1", "build": "1"})
            return await real(fresh)
        d.session.apps = apps
        r = await d.run_tool("a", "open_app", {"app": "Freshly", "look": False})
        assert r["text"].startswith("Opened Freshly (app.example.fresh).") and asked == [False, True]
        await finish(stop, task)
    run(go)


def test_a_bundle_id_looked_for_once_and_not_found_is_not_looked_for_again():
    async def go():
        d = make()
        stop, task = await started(d)
        real = d.session.apps
        asked = []

        async def apps(fresh=False):
            asked.append(fresh)
            return await real(fresh)
        d.session.apps = apps
        await d.run_tool("a", "open_app", {"app": "org.example.elsewhere", "look": False})
        assert asked == [False, True]
        await d.run_tool("a", "close_app", {"app": "org.example.elsewhere"})
        assert asked == [False, True, False]
        await finish(stop, task)
    run(go)


def test_close_app_answers_without_waiting_for_the_runners_terminate(monkeypatch):
    async def go():
        d = make()
        stop, task = await started(d)
        d.session.terminate_hangs = True  # the runner's terminate never answers
        r = await asyncio.wait_for(d.run_tool("a", "close_app", {"app": "Example"}), 2)
        assert r["text"] == "Closed Example (com.example.app)." and d.session.device.killed == ["com.example.app"]
        assert d._closing  # still going, behind the answer
        monkeypatch.setattr(daemon_module, "CLOSE_TERMINATE_CAP", 0.05)
        await asyncio.wait_for(d.run_tool("a", "open_app", {"app": "Example", "look": False}), 2)
        assert d.session.launched[-1] == "com.example.app"  # the launch waited its cap for it, then went on
        await finish(stop, task)
    run(go)


def test_an_open_app_after_a_close_app_comes_after_the_runners_terminate():
    async def go():
        d = make()
        stop, task = await started(d)
        order = []
        real_terminate, real_launch = d.session.terminate, d.session.launch

        async def terminate(bundle_id):
            await asyncio.sleep(0.05)
            order.append("terminate")
            return await real_terminate(bundle_id)

        async def launch(bundle_id, arguments=None):
            order.append("launch")
            return await real_launch(bundle_id, arguments)
        d.session.terminate, d.session.launch = terminate, launch
        await d.run_tool("a", "close_app", {"app": "Example"})
        assert order == []
        await d.run_tool("a", "open_app", {"app": "Example", "look": False})
        assert order == ["terminate", "launch"]
        await finish(stop, task)
    run(go)


def test_the_call_after_the_agents_own_close_app_looks_for_no_crash():
    async def go():
        d = tuned(make())
        d.crash_polls = 1
        stop, task = await started(d)
        await opened(d)
        await d.run_tool("a", "look", {"screenshot": False})
        await d.run_tool("a", "close_app", {"app": "Example"})
        die(d)  # the next call finds what closing it leaves: the home screen in front, no process of the app
        asks = d.session.device.crash_asks
        r = await d.run_tool("a", "tap", {"target": {"ref": "e1"}})
        assert "crashed" not in r["text"] and not d._crash_pending
        assert d.session.device.crash_asks == asks  # no report was looked for
        assert d._closed_on_purpose is None  # it held for that one call
        await finish(stop, task)
    run(go)


def test_an_app_opened_again_after_a_close_app_is_watched_for_crashes_again():
    async def go():
        d = tuned(make())
        d.crash_polls = 1
        stop, task = await started(d)
        await opened(d)
        await d.run_tool("a", "close_app", {"app": "Example"})
        await d.run_tool("a", "open_app", {"app": "Example", "look": False})
        assert d._closed_on_purpose is None
        await d.run_tool("a", "look", {"screenshot": False})
        die(d)  # it goes away by itself
        before = d.session.device.crash_asks
        await d.run_tool("a", "tap", {"target": {"ref": "e1"}})
        assert d.session.device.crash_asks > before and d._crash_pending  # looked for, and looked for again later
        await finish(stop, task)
    run(go)


# ---- a read 0.5 s after a launch: the app isn't up yet ----

def test_a_read_the_runner_gave_up_at_once_is_asked_again_within_its_budget(monkeypatch):
    """Seen on the phone: TikTok read 0.5 s after its launch answered `root` in 8 ms (kAXErrorServerNotFound: no app to
    ask yet). It was taken for a screen that doesn't answer: the short budget, and its next reads left unasked."""
    from test_vision_200 import BUTTON, TIKTOK, V9Runner, _app

    monkeypatch.setattr(session_module, "RETRY_GAP", 0.01)
    runner = V9Runner()
    quick = {"token": "r1", "tree": _app(), "tier": "root", "truncated": True,
             "why": "full: Error getting main window kAXErrorServerNotFound (after 8 ms); shallow: Error getting main "
                    "window kAXErrorServerNotFound (after 3 ms)"}
    whole = {"token": "f1", "tree": _app(children=[BUTTON]), "tier": "full", "truncated": False}
    runner.trees = [quick, quick, whole]
    s = Session(runner)
    s.read_app = ("TikTok", TIKTOK)
    tree = asyncio.run(s.refresh())
    assert tree.tier == "full" and len(tree.items) == 1
    asked = [int(p.split("budget=")[1].split("&")[0]) for p in runner.paths("/wda/tw/tree")]
    assert len(asked) == 3 and asked[0] == 3000 and 2000 < asked[2] < asked[1] < 3000  # what is left of the budget
    assert not s.budgets.short(TIKTOK)  # the app is not one that doesn't answer


def test_a_read_that_used_its_budget_is_not_asked_again(monkeypatch):
    from test_vision_200 import TIKTOK, V9Runner, _app

    runner = V9Runner()
    runner.trees = [{"token": "r1", "tree": _app(), "tier": "root", "truncated": True,
                     "why": "full: Error kAXErrorIPCTimeout getting snapshot (after 1807 ms); shallow: Error getting "
                            "main window kAXErrorIPCTimeout (after 901 ms)"}]
    s = Session(runner)
    s.read_app = ("TikTok", TIKTOK)
    assert asyncio.run(s.refresh()).tier == "root" and len(runner.paths("/wda/tw/tree")) == 1
    assert s.budgets.short(TIKTOK)


def test_quick_give_ups_that_use_the_whole_budget_end_as_a_cut_read(monkeypatch):
    """An app that never has anything to answer with costs one budget, not a wait without end; then the short one."""
    from test_vision_200 import TIKTOK, V9Runner, _app

    import time as real_time
    monkeypatch.setattr(session_module, "RETRY_GAP", 0.0)
    monkeypatch.setattr(session_module, "RETRY_MIN_MS", 2998)  # (each read takes 1 ms: two more asks, then too little is left)
    runner = V9Runner()
    runner.trees = [{"token": "r1", "tree": _app(), "tier": "root", "truncated": True,
                     "why": "full: Error getting main window kAXErrorServerNotFound (after 8 ms)"}]
    # (CodeRabbit, PR #26) the session's clock moves only as the runner answers, 1 ms a read: the count of asks doesn't
    # hang on how fast this computer is
    now = [1000.0]

    class Clock:
        def __getattr__(self, name):
            return getattr(real_time, name)

        def monotonic(self):
            return now[0]
    monkeypatch.setattr(session_module, "time", Clock())
    answer = runner.http

    async def http(method, path, payload=None, timeout=30.0):
        if "/wda/tw/tree" in path:
            now[0] += 0.001
        return await answer(method, path, payload, timeout)
    runner.http = http
    s = Session(runner)
    s.read_app = ("TikTok", TIKTOK)
    assert asyncio.run(s.refresh()).tier == "root"
    assert len(runner.paths("/wda/tw/tree")) == 3 and s.budgets.short(TIKTOK)  # kept under the budget first asked


def test_a_source_read_after_a_refused_retry_is_whole_not_the_given_up_roots_tier(monkeypatch):
    """(CodeRabbit, PR #26) the quick give-up left `root` as the tier; its retry was refused, so the tree came by
    /source, which is whole: it must not be told as cut short (every check on it would be undecided)."""
    from tapwright.device import DeviceError
    from test_vision_200 import TIKTOK, V9Runner, _app

    monkeypatch.setattr(session_module, "RETRY_GAP", 0.0)
    runner = V9Runner()
    runner.trees = [{"token": "r1", "tree": _app(), "tier": "root", "truncated": True,
                     "why": "full: Error getting main window kAXErrorServerNotFound (after 8 ms)"}]
    real = runner.http
    asked = []

    async def http(method, path, payload=None, timeout=30.0):
        if "/wda/tw/tree" in path:
            asked.append(path)
            if len(asked) == 2:
                raise DeviceError("WebDriverAgent: unknown error: the retry was refused")
        if "/source" in path:
            runner.requests.append((method, path, payload))
            return {"value": SETTINGS_TREE}
        return await real(method, path, payload, timeout)
    runner.http = http
    s = Session(runner)
    s.read_app = ("TikTok", TIKTOK)
    tree = asyncio.run(s.refresh())
    assert len(asked) == 2 and any("/source" in p for _, p, _ in runner.requests)
    assert s.last_tier == "full" and s.last_why == "" and tree.tier == "full"


# ---- a still screen that doesn't answer ----

def test_a_still_screen_that_doesnt_answer_gets_the_normal_budget_once_not_every_time():
    """Seen on the phone: TikTok on a photo post stands still and doesn't answer. "A still screen gets the normal
    budget" then gave every read of it 3 s, and none was left unasked: looks took 3 s each."""
    from tapwright.session import ReadBudget

    now = [100.0]
    b = ReadBudget(normal_ms=3000, short_ms=1500, memory=20.0, clock=lambda: now[0], unasked_for=8.0)

    def still():
        return True
    b.answered("a", True, 3000)  # its feed didn't answer
    assert b.budget("a", still) == 3000  # a still screen of it may be one that reads: asked with the normal budget
    b.tried("a")
    b.answered("a", True, 3000, took_ms=2700)  # it didn't answer either
    assert b.budget("a", still) == 1500 and b.plan("a", still) == (1500, True)  # short, and unasked for a while
    now[0] += 9
    assert b.plan("a", still) == (1500, False)  # a real read every 8 s, on the short budget
    now[0] += 12
    assert b.budget("a", still) == 3000  # the memory ran out: asked whole once more
    b.answered("a", True, 3000, took_ms=2700)
    assert b.budget("a", still) == 1500  # (one read with the normal budget, not one for each of the two reasons)
    assert b.budget("a", lambda: False) == 1500 and b.budget("b", still) == 3000


def test_a_whole_slow_read_gives_stillness_its_exception_back():
    from tapwright.session import ReadBudget

    now = [100.0]
    b = ReadBudget(normal_ms=3000, short_ms=1500, memory=20.0, clock=lambda: now[0])
    b.answered("a", True, 3000)
    assert b.budget("a", lambda: True) == 3000
    b.answered("a", True, 3000, took_ms=2700)
    assert b.budget("a", lambda: True) == 1500
    b.answered("a", False, 1500, took_ms=300)  # a quick whole read: nothing learned of the screens that didn't answer
    assert b.budget("a", lambda: True) == 1500
    b.answered("a", False, 3000, took_ms=2000)  # whole after more than the short budget: all of it is forgotten
    assert b.budget("a", lambda: True) == 3000 and b.budget("a") == 3000


# ---- the first touch after a connect ----

def test_the_hands_are_opened_as_the_phone_connects_and_a_failure_fails_nothing():
    from tapwright import hands as hands_module

    class Opens:
        def __init__(self, error=None):
            self.opened, self.error, self._lock = 0, error, asyncio.Lock()

        async def _open_now(self):
            self.opened += 1
            if self.error is not None:
                raise self.error
    for error in (None, hands_module.HandsUnavailable("no tunnel to the phone"), ConnectionError("dropped")):
        fake = Opens(error)
        assert asyncio.run(hands_module.Hands.warm(fake)) is (error is None) and fake.opened == 1

    async def go():
        s, _, _ = a_session()
        assert s.warm_hands() is None  # no hands: nothing to open
        s.hands = Opens()
        await s.warm_hands()
        assert s.hands.opened == 1
    # (Session.warm_hands calls hands.warm: the fake gets the real one)
    Opens.warm = hands_module.Hands.warm
    asyncio.run(go())


# ---- press_button lock ----

def test_press_button_lock_takes_the_daemon_to_locked_at_once():
    """Seen on the phone: 2 s after `press_button lock` a look listed the lock screen and a tap went to it; the
    heartbeat learned of the lock only later."""
    from tapwright.control import Refused

    async def go():
        d = make()
        stop, task = await started(d)
        real = d.session.press_button

        async def press_button(name):
            out = await real(name)
            if name == "lock":
                d.session.is_locked = True
            return out
        d.session.press_button = press_button
        r = await d.run_tool("a", "press_button", {"name": "lock"})
        lines = r["text"].splitlines()
        assert lines[0] == daemon_module.LOCKED_BY_PRESS and d.state == "locked"
        assert len(lines) == 2 and "unlock" in lines[1]  # (the locked phone's own note says how to go on)
        try:  # a touch is refused at once (a look at a locked phone is allowed, as before: it shows the lock screen)
            await d.run_tool("a", "tap", {"target": {"x": 10, "y": 10}})
        except Refused as e:
            assert e.code == "locked"
        else:
            raise AssertionError("a tap went to a locked phone")
        assert "tap" not in d.session.calls
        await finish(stop, task)
    run(go)


def test_a_lock_press_the_phone_doesnt_confirm_answers_as_before(monkeypatch):
    async def go():
        monkeypatch.setattr(daemon_module, "LOCK_PRESS_WAIT", 0.05)
        monkeypatch.setattr(daemon_module, "LOCK_PRESS_POLL", 0.01)
        d = make()
        stop, task = await started(d)
        r = await d.run_tool("a", "press_button", {"name": "lock", "look": False})
        assert r["text"].startswith("pressed lock") and d.state == "live"
        await finish(stop, task)
    run(go)


# ---- an answer that never comes ----

def test_a_budgeted_read_is_waited_for_its_budget_and_a_grace_not_ten_seconds():
    """A normal or short read is never waited for past READ_CUT (10 s). (2.0.3, changed on purpose by the lead's brief
    O2) A long read is waited for its budget and BUDGET_GRACE (5 s), past READ_CUT: the XCTest way ran up to 2.4 s past
    its budget, and a long read that got no answer is never asked again."""
    assert session_module.read_wait(None) == session_module.READ_CUT
    assert session_module.read_wait(3000) == 8.0 and session_module.read_wait(1500) == 6.5
    assert session_module.read_wait(20000) == session_module.READ_CUT  # (never longer than a read without one)
    assert session_module.read_wait(8000, long=True) == 8.0 + session_module.BUDGET_GRACE == 13.0


# ---- a banner over the element a touch is aimed at ----

def test_a_touch_aimed_at_an_element_waits_a_banner_out_and_a_point_does_not():
    """Seen on the phone: `back` tapped its button as a banner of another app slid over it, and that app opened. (2.0.3,
    changed on purpose) A point waits a banner out too: two point taps on a screen whose elements weren't read went to
    a banner and then to the chat it opened (tests/test_touch_other_app_203.py)."""
    from fakes import button

    async def go():
        d = make()
        d.session.tree = [button("e1", "OK", "ok-button")]
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        seen = []
        real = d.session.tap

        async def tap(target, hold_ms=60):
            seen.append(d.session.banner_guard)
            return await real(target, hold_ms)
        d.session.tap = tap
        d.session.tw_version = 11
        await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "look": False})
        await d.run_tool("a", "tap", {"target": {"label": "OK"}, "look": False})
        await d.run_tool("a", "tap", {"target": {"x": 20, "y": 20}, "look": False})  # (2.0.3) a point: held too
        d.session.tw_version = 10  # an older runner: asking for the app in front costs a read, so no wait (as since 1.7.5)
        await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "look": False})
        assert seen == [True, True, True, False]
        assert d._guards_banners("back", None) is False
        d.session.tw_version = 11
        assert d._guards_banners("back", None) is True and d._guards_banners("swipe", None) is True
        await finish(stop, task)
    run(go)
