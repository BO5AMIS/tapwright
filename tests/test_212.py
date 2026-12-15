"""Tapwright 2.1.2: a stuck app's accessibility must not hang or drop Tapwright (findings of 2026-12-03, a shopping app
whose accessibility had stalled: every read timed out on the phone, typing dropped the link, the watchdog said the phone
had gone, `wait` didn't wait, and a touch near the top held the runner)."""
import asyncio

import pytest

from test_daemon import finish, make, started
from test_picture_first_210 import LINES
from test_picture_first_210c import KEYS, ActSession, picture_view
from test_session import Recorder

from tapwright import daemon as daemon_module
from tapwright import session as session_module
from tapwright.control import Refused
from tapwright.device import ConnectionLost
from tapwright.session import Session


def run(go):
    asyncio.run(go())


async def call(d, name, args):
    try:
        r = await d.run_tool("a", name, args)
        return "ok", r["text"]
    except Refused as e:
        return e.code, str(e)


@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(daemon_module, "BONUS_DELAY", 0.01)
    monkeypatch.setattr(daemon_module, "KEYS_SHOW_POLL", 0.02)
    monkeypatch.setattr(daemon_module, "KEYS_SHOW_WAIT", 0.1)


@pytest.fixture
def scaled(monkeypatch):
    """The hold's times at a tenth, as test_round_k_203's fixture of that name sets them."""
    for name, value in (("HIT_HELD", 1.2), ("HIT_FREE_EVERY", 0.07), ("HIT_FREE_WAIT", 0.1), ("HIT_FREE_MIN", 0.025),
                        ("HIT_NOTHING_SLOW", 0.025), ("HIT_NOTHING_MARGIN", 0.02), ("HIT_WITNESS_PROMPT", 0.015)):
        monkeypatch.setattr(session_module, name, value)


# ---- 1: typing on a stuck app never drops the link ----

def _stuck_runner(monkeypatch, silent: str):
    """A runner whose answer to `silent` (a path's end: /element/active, /rect or /clear) never comes in time; the
    focused element is f0 otherwise. Every request is recorded with its time limit."""
    monkeypatch.setattr(session_module.store, "load_state", lambda: {"runner_id": "runner"})
    phone = Recorder()
    original, limits = phone.http, []

    async def http(method, path, payload=None, timeout=30.0):
        limits.append((path, timeout))
        if path.endswith(silent):
            phone.requests.append((method, path, payload))
            raise ConnectionLost(f"WebDriverAgent didn't answer {method} {path} within {timeout:.0f} s")
        if path.endswith("/element/active"):
            return {"value": {"ELEMENT": "f0"}}
        if path.endswith("/rect"):
            return {"value": {"x": 20.0, "y": 110.0, "width": 350.0, "height": 36.0}}
        return await original(method, path, payload, timeout)
    phone.http = http
    return phone, limits


@pytest.mark.parametrize("silent", ["/element/active", "/rect", "/clear"])
def test_a_focus_question_with_no_answer_is_asked_once_bounded_and_keeps_the_line(monkeypatch, silent):
    """Phone 2026-12-03: element/active (WebDriverAgent's stock route, no time bound) took 30 s on the stuck app, was
    asked again, and that silence dropped the link (reconnecting, 35 s). Each focus question is asked once, bounded by
    FOCUS_ASK; its silence is no answer (FocusUnanswered), never a lost line."""
    phone, limits = _stuck_runner(monkeypatch, silent)
    s = Session(phone)
    asyncio.run(s.ensure())
    with pytest.raises(session_module.FocusUnanswered) as e:
        asyncio.run(s.focused_field(None, clear=True))
    asked = [t for p, t in limits if p.endswith(silent)]
    assert asked == [session_module.FOCUS_ASK]  # once, never READ_AGAIN after it
    assert s.sid == "S"  # the session stays: no reconnect
    assert e.value.clearing is (silent == "/clear")
    if silent == "/element/active":
        with pytest.raises(session_module.FocusUnanswered):
            asyncio.run(s.focus_now())  # (not "the phone can't say": the caller says the app is busy)


def test_a_new_session_after_an_unanswered_question_waits_for_the_heartbeat(monkeypatch):
    """Phone 2026-12-03: after a dropped line, POST /session got no answer for 30 s (queued on the runner behind the stuck
    question) and was asked again. The new session first waits for the runner's heartbeat (/wda/locked, no session)."""
    monkeypatch.setattr(session_module, "LOCK_WAIT", 0.01)
    monkeypatch.setattr(session_module.store, "load_state", lambda: {"runner_id": "runner"})
    phone = Recorder()
    original, order, silent_beats = phone.http, [], [2]

    async def http(method, path, payload=None, timeout=30.0):
        order.append((method, path))
        if "/source" in path:
            raise ConnectionLost(f"WebDriverAgent didn't answer {method} {path} within {timeout:.0f} s")
        if path == "/wda/locked" and silent_beats[0]:
            silent_beats[0] -= 1
            raise ConnectionLost(f"WebDriverAgent didn't answer {method} {path} within {timeout:.0f} s")
        return await original(method, path, payload, timeout)
    phone.http = http
    s = Session(phone)
    asyncio.run(s.ensure())
    assert ("GET", "/wda/locked") not in order  # (a first start asks nothing more)
    with pytest.raises(ConnectionLost):
        asyncio.run(s.refresh())  # the tree read and its second ask get no answer: the line is dropped
    assert s.sid is None
    order.clear()
    asyncio.run(s.ensure())
    beats = [i for i, r in enumerate(order) if r == ("GET", "/wda/locked")]
    assert len(beats) == 3 and silent_beats == [0]  # two silent beats, then an answer
    assert order.index(("POST", "/session")) > beats[-1]  # the session is asked for only after the runner answered
    order.clear()
    s.sid = None
    asyncio.run(s.ensure())
    assert ("GET", "/wda/locked") not in order  # (answered since: no wait)


@pytest.mark.parametrize("where", ["no target", "after the tap", "before the tap"])
def test_typing_by_the_picture_on_a_stuck_app_answers_too_busy_not_a_dropped_line(quick, where):
    """The picture typing whose focus question gets no answer in time: not_actionable, said plainly (the app is too busy
    to say which field has the focus, nothing typed, try again in about 10 s), the line kept."""
    async def go():
        s = ActSession()
        if where == "no target":
            s.runner_text = [*LINES, *KEYS]

        async def busy(*a, **kw):
            raise session_module.FocusUnanswered("WebDriverAgent didn't answer GET element/active within 8 s")
        if where == "before the tap":
            s.runner_text = [*LINES]
            s.focus_now = busy
        else:
            s.focused_field = busy
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        args = {"text": "milk", "screenshot": False, **({} if where == "no target" else {"target": {"x": 195, "y": 128}})}
        code, said = await call(d, "type_text", args)
        assert code == "not_actionable", said
        assert "too busy to say which field has the keyboard's focus" in said and "try again in about 10 s" in said
        assert "Nothing was typed" in said and s.typed == []
        assert ("The tap at (195, 128) was made." in said) is (where == "after the tap")
        assert d.state == "live"
        await finish(stop, task)
    run(go)


def _counting(s):
    """The real Session's stuck marks on a stand-in session (review M2: the focus refusals counted per app process)."""
    import types
    for name in ("focus_unanswered", "app_stuck", "app_ended", "pid_of", "see_pid", "_busy_cut", "stuck_words_of"):
        setattr(s, name, types.MethodType(getattr(Session, name), s))


@pytest.mark.parametrize("where", ["no target", "after the tap", "before the tap"])
def test_a_second_unanswered_focus_question_says_the_app_is_stuck_and_how_out(quick, where):
    """Review M2: on the phone every retry 10 s later took 12.5-25 s, so each was refused again, and "try again in about
    10 s" kept an agent looping. From the second refusal of one app process the app is taken as stuck and the refusal
    says the way out (close_app, then open_app), not a retry; close_app ends the count."""
    from test_picture_first_210 import SHOP

    async def go():
        s = ActSession()
        _counting(s)
        if where == "no target":
            s.runner_text = [*LINES, *KEYS]

        async def busy(*a, **kw):
            raise session_module.FocusUnanswered("WebDriverAgent didn't answer GET element/active within 8 s")
        if where == "before the tap":
            s.runner_text = [*LINES]
            s.focus_now = busy
        else:
            s.focused_field = busy
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        args = {"text": "milk", "screenshot": False, **({} if where == "no target" else {"target": {"x": 195, "y": 128}})}
        code, said = await call(d, "type_text", args)
        assert code == "not_actionable" and "try again in about 10 s" in said, said
        assert s.app_stuck(SHOP) is None
        for n in (2, 3):
            code, said = await call(d, "type_text", args)
            assert code == "not_actionable", said
            assert "this app's accessibility isn't answering" in said and "close_app it, then open_app it" in said
            assert f"{n} of its focus questions got no answer" in said
            assert "try again" not in said and "Nothing was typed" in said and s.typed == []
            assert s.app_stuck(SHOP) is not None
        assert d.state == "live"
        code, said = await call(d, "close_app", {"app": SHOP})
        assert code == "ok", said
        assert s.app_stuck(SHOP) is None and s.stuck_marks.get(SHOP) is None
        await finish(stop, task)
    run(go)


def test_an_unanswered_focus_question_on_an_app_already_stuck_says_so_at_once(quick):
    from test_picture_first_210 import SHOP

    async def go():
        s = ActSession()
        _counting(s)

        async def busy(*a, **kw):
            raise session_module.FocusUnanswered("WebDriverAgent didn't answer GET element/active within 8 s")
        s.focused_field = busy
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        s._busy_cut(SHOP, 2353)
        s._busy_cut(SHOP, 2353)
        code, said = await call(d, "type_text", {"text": "milk", "screenshot": False, "target": {"x": 195, "y": 128}})
        assert code == "not_actionable" and "close_app it, then open_app it" in said, said
        assert "2 of its reads in a row timed out too" in said and "try again" not in said
        await finish(stop, task)
    run(go)


def test_focus_refusals_are_counted_per_app_process():
    """A new process of the app (a relaunch the front route saw) starts its count afresh; the words of a focus-stuck app
    say what wasn't answered."""
    s = object.__new__(Session)
    s.device = Recorder()
    _counting(s)
    s.see_pid("com.example.shop", 10)
    assert s.focus_unanswered("com.example.shop") is None
    assert s.focus_unanswered("com.example.shop") is not None
    assert "2 questions about the keyboard's focus got no answer" in s.stuck_words_of("com.example.shop")
    s.see_pid("com.example.shop", 11)
    assert s.app_stuck("com.example.shop") is None
    assert s.focus_unanswered("com.example.shop") is None
    assert s.focus_unanswered("com.example.other") is None  # (another app's count is its own)


# ---- 2: the watchdog never says "gone" while the phone answers ----

def test_the_watchdog_says_the_app_isnt_answering_while_the_phone_answers_over_usb():
    """Phone 2026-12-03: "the phone has gone ... (unplugged?)" after 63 s of reconnecting, while its process list answered
    over USB every 3.4 s. With the device channel answering, the state is said as the app in front not answering."""
    from tapwright import watchdog
    said, now = [], [0.0]
    w = watchdog.Watchdog(lambda kind, text: said.append((kind, text)), clock=lambda: now[0], grace=60)
    w.state("live", "USB")
    for t in (1, 30, 61, 120):
        now[0] = t
        w.state("reconnecting", answering=True)
    assert said == [("not_answering", watchdog.NOT_ANSWERING)]
    assert "close_app" in watchdog.NOT_ANSWERING and "open_app" in watchdog.NOT_ANSWERING
    now[0] = 130
    w.state("live", "USB")
    w.state("reconnecting")  # (the channel quiet too: the phone may really have gone)
    now[0] = 191
    w.state("reconnecting")
    assert said[-1] == ("gone", watchdog.GONE_USB)


@pytest.mark.parametrize("witness", ["recent", "asked", "none"])
def test_the_daemons_watchdog_asks_the_device_channel_before_saying_gone(witness):
    import time

    from tapwright import watchdog

    async def go():
        logged: list = []
        d = make(log=logged.append)
        now = [0.0]
        d.watchdog = watchdog.Watchdog(d._watchdog_say, clock=lambda: now[0], grace=60)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        device = d.session.device
        if witness == "recent":
            device.channel_at = time.monotonic()
        elif witness == "asked":
            async def foreground_apps():
                return ["com.example.shop"]
            device.foreground_apps = foreground_apps
        # (2.1.3) the supervisor's reconnect waits until the check is done: it could make the state live while the check
        # asked the device channel (seen on Windows Python 3.10), and the watchdog then had nothing to say
        reconnect = asyncio.Event()

        async def connect():
            await reconnect.wait()
        d._connect = connect
        d._set_state("reconnecting", "the connection dropped")
        now[0] = 61.0  # (the grace has passed, the daemon still reconnecting)
        await d.watch_once()
        said = [line for line in logged if line.startswith("Watchdog:")]
        assert said == ([watchdog.GONE_USB] if witness == "none" else [watchdog.NOT_ANSWERING])
        stop.set()
        reconnect.set()
        await asyncio.wait_for(task, 2)
    run(go)


# ---- 4: `wait` waits, then looks once ----

@pytest.mark.parametrize("frees", [False, True])
def test_wait_on_a_held_runner_sleeps_first_then_checks_once(scaled, frees):
    """Phone 2026-12-03: `wait` answered not_answering in 0.3 s while the runner was held (given up): the state was
    checked before `wait` ran, so it never slept and the agent needed a shell sleep. It sleeps, then asks once."""
    from test_round_n_203 import HeldSession, _held

    async def go():
        s = HeldSession(hold_for=9.0)
        d, stop, task = await _held(s)
        if frees:
            s.held_until = 0.0  # (the app answers its request during the wait)
        clock, asked = d.control.clock, []
        held_answers = s.held_answers

        async def noted(*a, **kw):
            asked.append(clock())
            return await held_answers(*a, **kw)
        s.held_answers = noted
        began = clock()
        code, said = await call(d, "wait", {"seconds": 4.0, "screenshot": False})
        assert clock() - began >= 4.0, (clock() - began, code, said)  # (the test's clock: a sleep moves it)
        assert asked and all(at >= began + 4.0 for at in asked), asked  # the clock asked only after the wait
        assert said.startswith("Waited 4.0 s"), said
        if frees:
            assert code == "ok" and d.stuck is None and d.state == "live"
        else:
            assert code == "not_answering" and "still isn't answering" in said and "close_app" in said
            assert isinstance(d.stuck, session_module.RunnerHeld)
        await finish(stop, task)
    run(go)


def test_wait_on_a_frozen_app_sleeps_first_and_answers_after_the_wait():
    """The same for the app in front not answering at a reconnect (AppNotAnswering): the wait first, then the state
    said; the app answering again by then makes it an ordinary wait."""
    from fakes import FakeSession
    from test_daemon import until_stuck

    from tapwright.device import AppNotAnswering

    async def go():
        s = FakeSession()
        s.stuck = AppNotAnswering("com.example.lab", "Lab")
        d = make(s, ready_wait=2.0)
        stop, task = await started(d, until=())
        await until_stuck(d)
        clock = d.control.clock
        began = clock()
        code, said = await call(d, "wait", {"seconds": 3.0, "screenshot": False})
        assert clock() - began >= 3.0 and code == "not_answering", said
        assert said.startswith("Waited 3.0 s; the app in front still isn't answering: Lab (com.example.lab)"), said
        await finish(stop, task)
    run(go)


# ---- 3: a stuck app's reads: a cheap probe first, the way out said, a relaunch starts afresh ----

def _stuck_shop():
    """A shopping app whose every read is cut with kAXErrorIPCTimeout (the phone's words): a look reads 3 s, then the
    long try 8 s, both cut (one busy cut: a cut 3 s read is 2.0.3's slow screen and doesn't count); then
    `look {"elements": "all"}` sends its 8 s read, cut too: two busy cuts of one process, the app taken as stuck."""
    from test_211b import full_look
    from test_long_block_screen_203 import PAGE, _on, _shop
    from test_slow_readable_203 import SHOP, ShopRunner, Stream, look

    async def made():
        stream = Stream()
        s, runner = _shop(stream, ShopRunner(stream, answers={}))
        _on(stream, PAGE)
        await look(s, stream)
        assert runner.budgets() == [3000, 8000] and s.app_stuck(SHOP) is None
        stream.now[0] += 10.0
        _, said = await full_look(s, stream)
        assert runner.budgets() == [3000, 8000, 8000] and said == ["cut"]
        assert s.app_stuck(SHOP) is not None and s.app_stuck(SHOP).cuts == 2 and s.app_stuck(SHOP).pid == 7
        return stream, s, runner
    return made


@pytest.mark.parametrize("probe", ["cut", "whole", "elements"])
def test_a_stuck_apps_elements_all_asks_a_short_read_first(slow_state, probe):
    """Phone 2026-12-03: every `look {"elements": "all"}` sent one 8 s read to an app whose accessibility had stalled,
    each refused with kAXErrorIPCTimeout (10.2 s of runner held, 9 looks, about 95 s): 2.1.1's elements:all passes
    every block. After 2 busy cuts of one process's long reads, the long read goes out only when a short read (STUCK_PROBE_MS) answers with elements."""
    from test_211b import full_look
    from test_slow_readable_203 import CUT, SHOP, WHOLE, _app

    shallow = {"token": "s", "tier": "shallow", "truncated": True, "why": "full: budget (after 1400 ms)",
               "tree": _app(SHOP, "Shop", [{"t": "Button", "n": f"b{n}", "l": f"Item {n}", "r": [16, 100 + 40 * n, 300, 30]}
                                           for n in range(8)])}

    async def go():
        stream, s, runner = await _stuck_shop()()
        stream.now[0] += 10.0
        runner.answers = {1500: {"cut": CUT, "whole": WHOLE, "elements": shallow}[probe], 8000: WHOLE}
        tree, said = await full_look(s, stream)
        if probe == "cut":
            assert runner.budgets()[3:] == [1500] and tree.tier == "root" and said == ["stuck"]
            assert s.app_stuck(SHOP).cuts == 3
        elif probe == "whole":
            assert runner.budgets()[3:] == [1500] and tree.tier == "full" and said == ["whole"]
            assert s.app_stuck(SHOP) is None  # (its process answers again)
        else:
            assert runner.budgets()[3:] == [1500, 8000] and tree.tier == "full" and said == ["whole"]
    run(go)


def test_a_new_process_of_the_app_ends_its_stuck_mark(slow_state):
    """Only a relaunch brought the reads back on the phone: the app's new pid (the front route, a read's root) ends the
    mark, and its long reads are sent again."""
    from test_slow_readable_203 import SHOP

    async def go():
        _stream, s, _runner = await _stuck_shop()()
        s.see_pid(SHOP, 7)
        assert s.app_stuck(SHOP) is not None  # (the same process)
        s.see_pid("com.example.other", 8)
        assert s.app_stuck(SHOP) is not None  # (another app's)
        s.see_pid(SHOP, 2821)
        assert s.app_stuck(SHOP) is None
    run(go)


def test_the_look_of_a_stuck_app_says_to_close_and_reopen_it(quick):
    from test_picture_first_210 import SHOP, PictureSession

    real = Session(Recorder())
    real._busy_cut(SHOP, 2353)
    real._busy_cut(SHOP, 2353)

    async def go():
        s = PictureSession()
        s.stuck_words_of = real.stuck_words_of
        s.budget_app = SHOP
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {"screenshot": False})  # (a picture answer: its elements can't be read)
        assert "Note: this app's accessibility isn't answering (2 reads in a row timed out since" in r["text"]
        assert "close_app it, then open_app it." in r["text"] and "waits for its elements" not in r["text"]
        s.tier = "root"
        plain = s.look

        async def stuck_look(screenshot=True):
            said = session_module.FULL_READ.get()
            if said is not None:
                said.append("stuck")
            return await plain(screenshot)
        s.look = stuck_look
        r = await d.run_tool("a", "look", {"screenshot": False, "elements": "all"})
        assert "close_app it, then open_app it." in r["text"] and "Look again in a few seconds" not in r["text"]
        await finish(stop, task)
    run(go)


def test_a_relaunched_apps_short_reads_start_afresh(quick):
    """Phone 2026-12-03: the relaunched app's first short read (a fresh process, the one state in which reads worked all
    day) got "none for 600 s" at once, the top of the old process's backoff. A new pid drops the stop."""
    from test_picture_first_210 import SHOP, PictureSession, idle

    async def go():
        s = PictureSession()
        s.bonus = session_module.BonusRead(None, 400.0, "cut short (root)")
        pid = [2353]
        s.pid_of = lambda bundle: pid[0] if bundle == SHOP else None
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        await idle(d, s, lambda: SHOP in d._bonus_off)
        d._bonus_off[SHOP] = (10 ** 9, daemon_module.BONUS_OFF_MAX)  # (the old process's top of the backoff)
        asks = len(s.bonus_asks)
        await d.run_tool("a", "look", {"screenshot": False})
        await idle(d, s)
        assert len(s.bonus_asks) == asks  # (the same process: stopped)
        pid[0] = 2821  # close_app, open_app: a new process
        await d.run_tool("a", "look", {"screenshot": False})
        await idle(d, s, lambda: len(s.bonus_asks) > asks)
        await idle(d, s)
        assert len(s.bonus_asks) == asks + 1 and d._bonus_off[SHOP][1] == daemon_module.BONUS_OFF
        await finish(stop, task)
    run(go)


@pytest.fixture
def slow_state(monkeypatch):
    """test_slow_readable_203's `state`: the fake runner's long reads and the stream's stillness checks."""
    from test_slow_readable_203 import daemon_module as d_module
    monkeypatch.setattr(session_module.store, "load_state", lambda: {"runner_id": "runner"})
    monkeypatch.setattr(session_module, "FAST_READ", "1")
    monkeypatch.setattr(d_module, "STILL_AFTER_READ", 0.05, raising=False)
    monkeypatch.setattr(d_module, "STREAM_WAIT", 0.05, raising=False)
    monkeypatch.setattr(session_module, "LONG_PATH", "xctest", raising=False)
    monkeypatch.setattr(session_module, "TREE_PATH_FORCED", "")
    monkeypatch.setattr(session_module, "TREE_ATTRS", "lean")
    monkeypatch.setattr(d_module, "STILL_BOX", 0.6, raising=False)


# ---- 5: a stuck app's banner check asks no hit question at the app's own point ----
# (round 3, the lead on review M1: option a) a touch in the top zone of a stuck app is refused, with the way out; no touch
# there goes by the clock and a picture alone

@pytest.mark.parametrize("hands", [True, False])
def test_a_stuck_apps_top_touch_is_slow_with_only_the_clock_asked(hands):
    """Phone 2026-12-03: a tap at (180, 73) on the stuck app: the banner gate asked the clock (27 ms), then the app's own
    point; that question went into the stalled app and held the runner 44.6 s (given up at 12 s, not_answering). On an
    app taken as stuck, only the clock is asked, and the touch is slow (refused), by the hands too: the clock's prompt
    answer can't see an ordinary banner below the status bar."""
    import time

    from test_round_k_203 import status_bar
    from test_round_m_203 import NOTHING, _session

    shop = "com.example.shop"

    async def go():
        s = _session(lambda n, path, dev: (0.02, status_bar()) if "x=66.00" in path else (0.31, NOTHING))
        s.tw_version = 16
        s._busy_cut(shop, 2353)
        s._busy_cut(shop, 2353)
        assert await s.banner_at((180.0, 73.0), shop, hands=hands) == session_module.BANNER_SLOW
        assert len(s.device.asked) == 1  # the clock alone: nothing asked at the app's own point
        assert s.banner_stuck == shop
        assert getattr(s, "_held_until", 0.0) <= time.monotonic()  # (the runner isn't held by it)
    run(go)


def test_a_stuck_apps_touch_in_the_status_bar_asks_nothing():
    from test_round_m_203 import _session

    def script(n, path, dev):
        raise AssertionError(f"asked {path}")

    async def go():
        s = _session(script)
        s.tw_version = 16
        s._busy_cut("com.example.shop", 2353)
        s._busy_cut("com.example.shop", 2353)
        assert await s.banner_at((300.0, 20.0), "com.example.shop", hands=True) == session_module.BANNER_SLOW
        assert s.device.asked == []
    run(go)


def test_a_stuck_apps_banner_over_the_status_bar_is_still_over():
    """A timer's or a call's banner the clock sees is waited out, as on any app (privacy: a layer is never just slow)."""
    from test_round_i_203 import hit_of
    from test_round_m_203 import _session

    banner = hit_of(session_module.SPRINGBOARD, [8, 8, 414, 90])

    async def go():
        s = _session(lambda n, path, dev: (0.02, banner))
        s.tw_version = 16
        s._busy_cut("com.example.shop", 2353)
        s._busy_cut("com.example.shop", 2353)
        assert await s.banner_at((180.0, 73.0), "com.example.shop", hands=True) == session_module.BANNER_OVER
        assert len(s.device.asked) == 1
    run(go)


@pytest.mark.parametrize("hands", [True, False])
def test_a_stuck_apps_top_touch_is_refused_with_the_way_out(hands):
    """The gate: refused not_actionable with COVERED_STUCK (close_app, then open_app), nothing touched, the clock alone
    asked; a touch lower down on the same app goes as before."""
    from test_round_k_203 import WITNESS
    from test_touch_other_app_203 import SHOP, unread

    async def go():
        s = unread()
        s.by_hands = hands
        s.touch_rules = session_module.TouchRules(session_module.Front(session_module.FRONT_APP, SHOP[1]))
        s.app_stuck = lambda bundle: object() if bundle == SHOP[1] else None
        with pytest.raises(Refused) as e:
            await s._goes("tap", 60, (215.0, 120.0))
        assert e.value.code == "not_actionable" and str(e.value) == session_module.COVERED_STUCK
        assert "close_app it, then open_app it" in str(e.value)
        assert s.sent == [] and s.hit_questions == [WITNESS]
        s.hit_questions.clear()
        await s._goes("tap", 60, (215.0, 600.0))
        assert s.sent == [("tap", (215.0, 600.0))] and s.hit_questions == []
    run(go)


def test_a_well_apps_banner_check_still_asks_its_point():
    from test_round_k_203 import status_bar
    from test_round_m_203 import NOTHING, _session

    async def go():
        s = _session(lambda n, path, dev: (0.02, status_bar()) if "x=66.00" in path else (0.31, NOTHING))
        s.tw_version = 16
        s._busy_cut("com.example.shop", 2353)  # (one busy cut: not stuck)
        await s.banner_at((180.0, 73.0), "com.example.shop", hands=True)
        assert len(s.device.asked) >= 2
    run(go)
