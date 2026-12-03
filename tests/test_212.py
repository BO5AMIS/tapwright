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
        d._set_state("reconnecting", "the connection dropped")
        now[0] = 61.0  # (the grace has passed, the daemon still reconnecting)
        await d.watch_once()
        said = [line for line in logged if line.startswith("Watchdog:")]
        assert said == ([watchdog.GONE_USB] if witness == "none" else [watchdog.NOT_ANSWERING])
        stop.set()
        await asyncio.wait_for(task, 2)
    run(go)
