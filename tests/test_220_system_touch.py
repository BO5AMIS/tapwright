"""Tapwright 2.2.0, the Reach Update: a touch on a system layer (a timer's pill, a banner), with a person's OK.

Every touch under a system layer is refused (`covered`, `force` included). On 2026-11-30 the owner, away from home, asked
an agent to close a ringing timer's pill and the tool refused; `tap` / `long_press` with `system: true` now ask a person
(the host's dialog, else the live view) and the touch goes through the runner with no front gate."""
import asyncio

import pytest
from fakes import DescribingSession
from test_daemon import finish, make, started
from test_dialog import asked

from tapwright import daemon as dm
from tapwright import session as session_module
from tapwright.ceiling import Ceiling
from tapwright.control import Refused
from tapwright.daemon import Scope

PILL = [120.0, 11.0, 190.0, 37.0]  # a timer's pill in the Dynamic Island, as the hit test at the clock gives it
AT = {"x": 290, "y": 28}  # its right end
SYSTEM_TAP = {"target": AT, "system": True}
TAP = dm.TAP_MS


def run(go):
    asyncio.run(go())


async def _phone(pill=True, ceiling=None):
    s = DescribingSession()
    s.screen = (430.0, 932.0)
    d = make(s)
    if ceiling is not None:
        d.ceiling = ceiling
    stop, task = await started(d)
    if pill:
        s.clock_said = ("over", PILL)
    return s, d, stop, task


def _confirm_ids(d) -> list[str]:
    return [m["id"] for m in d.open_confirms()]


def test_every_refusal_a_layer_makes_says_how_to_ask():
    ask = session_module.SYSTEM_ASK
    assert "system: true" in ask and "person" in ask
    assert session_module.COVERED_BANNER.endswith(ask)
    assert session_module.COVERED_HOME.endswith(ask)
    assert dm.NO_ALERT_UNDER_PILL.endswith(ask)


def test_without_an_ok_it_is_refused_and_the_live_view_is_asked_then_the_retry_touches():
    async def go():
        s, d, stop, task = await _phone()
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", SYSTEM_TAP)
        said = str(e.value)
        assert e.value.code == "not_allowed" and said.startswith("needs_confirmation: a tap on a system pill")
        assert "nothing was touched" in said and "(290, 28)" in said
        assert not getattr(s, "system_taps", []) and "tap" not in s.calls
        asks = d.open_confirms()
        assert len(asks) == 1 and asks[0]["kind"] == "tap" and asks[0]["word"] == ""
        assert asks[0]["caption"].startswith("Allow the agent to tap a system pill at the top of the screen")
        d._answer_confirm({"id": asks[0]["id"], "allow": True})  # the person allows it in the live view
        answer = await d.run_tool("a", "tap", SYSTEM_TAP)
        assert answer["text"].startswith("Tapped a system pill at the top of the screen")
        assert "Note: allowed by a person (in the live view)." in answer["text"]
        assert s.system_taps == [(290, 28, TAP)] and "tap" not in s.calls  # (the runner's touch, never the gated one)
        # the allow was for one call: the next one asks again
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", SYSTEM_TAP)
        assert e.value.code == "not_allowed" and len(s.system_taps) == 1
        await finish(stop, task)
    run(go)


def test_with_a_host_dialog_it_waits_for_the_ok_and_then_touches():
    async def go():
        s, d, stop, task = await _phone()
        call = asyncio.create_task(d.run_tool("a", "long_press", {**SYSTEM_TAP, "seconds": 1.0}, dialog=True))
        ask, _ = await asked(d)
        assert ask["type"] == "ask" and ask["kind"] == "confirm" and ask["choices"] == dm.dialog.CHOICES[dm.dialog.CONFIRM]
        assert ask["message"].startswith("Allow the agent to long-press a system pill")
        await asyncio.sleep(0.05)
        assert not call.done() and not getattr(s, "system_taps", [])
        assert d.dialog_answer("a", ask["id"], "allow") is True
        answer = await asyncio.wait_for(call, 5)
        assert answer["text"].startswith("Long-pressed a system pill")
        assert answer["text"].rstrip().endswith("Note: allowed by a person (in chat).")
        assert s.system_taps == [(290, 28, 1000)]
        await finish(stop, task)
    run(go)


def test_a_decline_is_answered_as_today_and_not_asked_again_at_once():
    async def go():
        s, d, stop, task = await _phone()
        call = asyncio.create_task(d.run_tool("a", "tap", SYSTEM_TAP, dialog=True))
        ask, _ = await asked(d)
        assert d.dialog_answer("a", ask["id"], "decline") is True
        with pytest.raises(Refused) as e:
            await asyncio.wait_for(call, 5)
        assert e.value.code == "not_allowed" and str(e.value).endswith("They declined.")
        with pytest.raises(Refused) as e:  # the same touch right after: not asked again
            await d.run_tool("a", "tap", SYSTEM_TAP, dialog=True)
        assert "they declined it just now" in str(e.value) and not _confirm_ids(d)
        assert not getattr(s, "system_taps", [])
        await finish(stop, task)
    run(go)


def test_a_decline_in_the_live_view_ends_the_waiting_call():
    async def go():
        s, d, stop, task = await _phone()
        call = asyncio.create_task(d.run_tool("a", "tap", SYSTEM_TAP, dialog=True))
        await asked(d)
        d._answer_confirm({"id": _confirm_ids(d)[0], "allow": False})
        with pytest.raises(Refused) as e:
            await asyncio.wait_for(call, 5)
        assert e.value.code == "not_allowed" and "They declined." in str(e.value)
        assert not getattr(s, "system_taps", [])
        await finish(stop, task)
    run(go)


def test_a_dry_run_says_what_would_be_asked_and_asks_nobody():
    async def go():
        s, d, stop, task = await _phone()
        answer = await d.run_tool("a", "tap", {**SYSTEM_TAP, "dry_run": True})
        assert answer["text"].startswith("Would tap a system pill at the top of the screen")
        assert "once a person allows it; a dry run asks nobody." in answer["text"]
        assert not d.open_confirms() and not getattr(s, "system_taps", [])
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("where", ["explore", "repair", "replay"])
def test_explore_a_repair_and_a_replay_never_ask_and_never_touch(where, tmp_path):
    from tapwright import explorefloor
    from tapwright import policy as policylib

    async def go():
        s, d, stop, task = await _phone()
        if where == "explore":
            tokens = [(dm._EXPLORING, dm._EXPLORING.set(True))]
        elif where == "repair":
            tokens = [(dm._TOUCH_FLOOR, dm._TOUCH_FLOOR.set(explorefloor.Floor(policylib.NONE, "com.example.app")))]
        else:
            tokens = [(dm.SCRIPT, dm.SCRIPT.set({"path": tmp_path / "s.json", "update": False}))]
        try:
            with pytest.raises(Refused) as e:
                await d.run_tool("a", "tap", SYSTEM_TAP, dialog=True)
        finally:
            for var, token in tokens:
                var.reset(token)
        assert e.value.code == "not_allowed" and str(e.value).startswith("needs_confirmation:")
        assert "never asks anyone" in str(e.value) or "ask nobody" in str(e.value)  # (a repair's floor says it first)
        assert not d.open_confirms() and not getattr(s, "system_taps", [])
        assert not (await d.dialog_poll("a", 0, 0.05))["events"]
        await finish(stop, task)
    run(go)


def test_a_point_the_app_has_is_no_system_touch():
    async def go():
        s, d, stop, task = await _phone(pill=False)
        s.banner_answer = "clear"  # the hit test at the point names the app
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", SYSTEM_TAP)
        assert e.value.code == "not_actionable" and str(e.value).startswith("no_action: nothing of the system is at")
        assert not d.open_confirms()
        # outside the pill's frame, the point's own hit test decides: a banner there is one
        s.clock_said = ("over", PILL)
        s.banner_answer = "over"
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"x": 200, "y": 150}, "system": True})
        assert e.value.code == "not_allowed" and "a system banner over the top of the screen" in str(e.value)
        await finish(stop, task)
    run(go)


def test_notification_or_control_center_is_named_so():
    async def go():
        s, d, stop, task = await _phone(pill=False)
        s.clock_said = ("over", [0.0, 0.0, 430.0, 932.0])
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"x": 200, "y": 400}, "system": True})
        assert "on Notification Center or Control Center at (200, 400)" in str(e.value)
        await finish(stop, task)
    run(go)


def test_the_layer_gone_after_the_ok_touches_nothing():
    async def go():
        s, d, stop, task = await _phone()
        call = asyncio.create_task(d.run_tool("a", "tap", SYSTEM_TAP, dialog=True))
        ask, _ = await asked(d)
        s.clock_said, s.banner_answer = None, "clear"  # the timer was stopped on the phone meanwhile
        d.dialog_answer("a", ask["id"], "allow")
        with pytest.raises(Refused) as e:
            await asyncio.wait_for(call, 5)
        assert e.value.code == "stale" and "left (290, 28)" in str(e.value)
        assert not getattr(s, "system_taps", [])
        await finish(stop, task)
    run(go)


def _clock(s):
    s.installed.append({"bundle_id": "com.apple.mobiletimer", "name": "Clock", "version": "1", "build": "1",
                        "executable": "MobileTimer"})
    s.app_names = {a["bundle_id"]: a["name"] for a in s.installed}
    s.foreground, s.system_opens = "com.example.app", "com.apple.mobiletimer"


def test_another_app_the_touch_opened_is_said_and_shown_whatever_the_app_list():
    """(round 2, H1; the owner's decision of 2026-12-15: whole-phone control) `--apps` is a hint only: the other app's
    screen is never withheld, whatever list the call came with."""
    async def go():
        s, d, stop, task = await _phone()
        _clock(s)
        call = asyncio.create_task(d.run_tool("a", "tap", SYSTEM_TAP, scope=Scope(("com.example.app",)), dialog=True))
        ask, _ = await asked(d)
        d.dialog_answer("a", ask["id"], "allow")
        answer = await asyncio.wait_for(call, 5)
        text = answer["text"]
        assert text.startswith("Tapped a system pill")
        assert "brought Clock (com.apple.mobiletimer) to the front; go back to your app with open_app." in text
        assert "outside_apps" not in text and "withheld" not in text
        assert text.rstrip().endswith("Note: allowed by a person (in chat).")
        await finish(stop, task)
    run(go)


def test_with_no_app_list_the_other_app_is_said_and_shown():
    async def go():
        s, d, stop, task = await _phone()
        s.foreground, s.system_opens = "com.example.app", "com.apple.mobiletimer"
        call = asyncio.create_task(d.run_tool("a", "tap", SYSTEM_TAP, dialog=True))
        ask, _ = await asked(d)
        d.dialog_answer("a", ask["id"], "allow")
        answer = await asyncio.wait_for(call, 5)
        assert "to the front; go back to your app with open_app." in answer["text"]
        assert "outside_apps" not in answer["text"]
        await finish(stop, task)
    run(go)


def test_the_opened_app_is_said_from_the_answers_own_read_when_the_front_lags():
    """(round 2, L6) right after the touch the front route may still name the app before (the opened one animates in);
    the answer's own read names the app it shows."""
    async def go():
        s, d, stop, task = await _phone(ceiling=Ceiling(system_touches="free"))
        _clock(s)

        async def lagging():
            return "com.example.app"  # (the front route, a moment behind)
        d._front_bundle = lagging
        answer = await d.run_tool("a", "tap", SYSTEM_TAP)
        assert "brought Clock (com.apple.mobiletimer) to the front" in answer["text"]
        await finish(stop, task)
    run(go)


def test_with_the_app_before_unknown_the_note_names_no_app_read_before_the_touch():
    """(round 3, review 220b L6) the front route couldn't say what was in front before the touch, and the answer made no
    read of its own: the app the session read before the touch is never named as the one the touch brought forward."""
    async def go():
        s, d, stop, task = await _phone(ceiling=Ceiling(system_touches="free"))
        s.foreground = "com.example.app"
        await d.run_tool("a", "look", {})  # (a read before the touch names com.example.app)
        assert isinstance(s.read_app, tuple) and s.read_app[1] == "com.example.app"

        async def unknown():
            return None  # (the front route can't say, before the touch or after it)
        d._front_bundle = unknown
        answer = await d.run_tool("a", "tap", {**SYSTEM_TAP, "look": False})
        assert "com.example.app" not in answer["text"], answer["text"]
        assert "Note: " + dm.SYSTEM_OPENED_UNSEEN in answer["text"]

        calls = iter([None, "com.apple.mobiletimer"])  # (before the touch: can't say; after it: the app in front now)

        async def later():
            return next(calls)
        d._front_bundle = later
        _clock(s)
        answer = await d.run_tool("a", "tap", {**SYSTEM_TAP, "look": False})
        assert "Note: " + dm.SYSTEM_OPENED_UNKNOWN.format(app="Clock (com.apple.mobiletimer)") in answer["text"]
        assert "brought" not in answer["text"]
        await finish(stop, task)
    run(go)


def test_with_the_app_before_unknown_no_note_when_the_agents_own_app_is_in_front_after():
    """(round 4, review 220c L3) the front route couldn't say what was in front before the touch, and after it the app is
    the one the agent's last answer showed (a pill closed, nothing opened): no "couldn't be told" note."""
    async def go():
        s, d, stop, task = await _phone(ceiling=Ceiling(system_touches="free"))
        s.foreground = "com.example.app"
        await d.run_tool("a", "look", {})
        calls = iter([None, "com.example.app"])  # (before the touch: can't say; after it: the agent's own app)

        async def later():
            return next(calls)
        d._front_bundle = later
        _clock(s)
        answer = await d.run_tool("a", "tap", {**SYSTEM_TAP, "look": False})
        assert answer["text"].startswith("Tapped"), answer["text"]
        assert "couldn't be told" not in answer["text"] and "open_app" not in answer["text"], answer["text"]
        await finish(stop, task)
    run(go)


def test_a_run_step_failing_after_the_touch_still_says_the_app_it_opened():
    """(round 2, L3) a `run` whose later step fails after an approved system touch that opened another app keeps the note."""
    async def go():
        s, d, stop, task = await _phone(ceiling=Ceiling(system_touches="free"))
        _clock(s)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "run", {"steps": [{"tool": "tap", **SYSTEM_TAP},
                                                    {"tool": "tap", "target": {"id": "no-such-thing"}}]})
        assert s.system_taps == [(290, 28, TAP)]
        assert "brought Clock (com.apple.mobiletimer) to the front; go back to your app with open_app." in str(e.value)
        await finish(stop, task)
    run(go)


def test_a_dedicated_phone_still_asks_unless_its_owner_set_free():
    async def go():
        s, d, stop, task = await _phone(ceiling=Ceiling(dedicated=True))
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", SYSTEM_TAP)
        assert e.value.code == "not_allowed"
        d.ceiling = Ceiling(dedicated=True, system_touches="free")
        answer = await d.run_tool("a", "tap", SYSTEM_TAP)
        assert answer["text"].startswith("Tapped a system pill") and s.system_taps == [(290, 28, TAP)]
        assert "Note: " + dm.SYSTEM_FREE in answer["text"] and "allowed by a person" not in answer["text"]
        await finish(stop, task)
    run(go)


def test_free_is_the_owners_serve_flag_alone_whatever_the_call_names():
    """(round 2, H1 and L1) `serve --system-touches free` lets a system touch go without asking on its own (no
    --dedicated or --phone needed), and an app list the call names changes nothing."""
    async def go():
        s, d, stop, task = await _phone(ceiling=Ceiling(system_touches="free"))
        answer = await d.run_tool("a", "tap", SYSTEM_TAP)
        assert answer["text"].startswith("Tapped a system pill") and len(s.system_taps) == 1
        answer = await d.run_tool("a", "tap", SYSTEM_TAP, scope=Scope(("com.example.app",)))
        assert answer["text"].startswith("Tapped a system pill") and len(s.system_taps) == 2
        assert not d.open_confirms()
        await finish(stop, task)
    run(go)


def test_serve_takes_system_touches_free_without_dedicated(monkeypatch):
    from tapwright import cli, device, server
    served: dict = {}
    monkeypatch.setattr(server, "serve", lambda **kw: served.update(kw) or 0)
    monkeypatch.setattr(device, "run", lambda fn, *a: fn(*a))
    monkeypatch.setattr("sys.argv", ["tapwright", "serve", "--system-touches", "free"])
    assert cli.main() == 0
    assert served["ceiling"].system_touches == "free" and served["ceiling"].is_set


# ---- (round 2, M1) a person's OK is for the layer kind it named, the point and the agent that asked ----

BANNER = [0.0, 0.0, 430.0, 140.0]  # a banner over the status bar, taller than a pill: "a system banner"


def test_an_allow_for_a_pill_is_not_used_on_a_banner_at_the_same_point():
    async def go():
        s, d, stop, task = await _phone()
        with pytest.raises(Refused):
            await d.run_tool("a", "tap", SYSTEM_TAP)
        d._answer_confirm({"id": _confirm_ids(d)[0], "allow": True})  # allowed: "a system pill"
        s.clock_said = ("over", BANNER)  # the timer stopped; a notification came down over the same point
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", SYSTEM_TAP)
        assert e.value.code == "not_allowed" and "a tap on a system banner" in str(e.value)
        assert not getattr(s, "system_taps", [])
        asks = d.open_confirms()
        assert len(asks) == 1 and "system banner" in asks[0]["caption"]  # asked again, for the banner
        await finish(stop, task)
    run(go)


def test_an_allow_is_the_asking_agents_only():
    async def go():
        s, d, stop, task = await _phone()
        with pytest.raises(Refused):
            await d.run_tool("a", "tap", SYSTEM_TAP)
        d._answer_confirm({"id": _confirm_ids(d)[0], "allow": True})  # agent a's request
        with pytest.raises(Refused) as e:
            await d.run_tool("b", "tap", SYSTEM_TAP)  # agent b, the same touch within the allow's time
        assert e.value.code == "not_allowed" and not getattr(s, "system_taps", [])
        answer = await d.run_tool("a", "tap", SYSTEM_TAP)  # a's allow is still a's
        assert answer["text"].startswith("Tapped a system pill") and len(s.system_taps) == 1
        await finish(stop, task)
    run(go)


def test_a_layer_of_another_kind_after_the_ok_is_asked_again():
    async def go():
        s, d, stop, task = await _phone()
        call = asyncio.create_task(d.run_tool("a", "tap", SYSTEM_TAP, dialog=True))
        ask, seq = await asked(d)
        assert "system pill" in ask["message"]
        s.clock_said = ("over", BANNER)  # another kind came while the person was asked
        d.dialog_answer("a", ask["id"], "allow")
        again = None
        for _ in range(5):
            event, seq = await asked(d, seq)
            if event["type"] == "ask":
                again = event
                break
        assert again is not None and "system banner" in again["message"] and again["id"] != ask["id"]
        assert not getattr(s, "system_taps", [])
        d.dialog_answer("a", again["id"], "decline")
        with pytest.raises(Refused) as e:
            await asyncio.wait_for(call, 5)
        assert e.value.code == "not_allowed" and "They declined." in str(e.value)
        assert not getattr(s, "system_taps", [])
        await finish(stop, task)
    run(go)


def test_system_takes_a_point_only_and_never_with_force():
    async def go():
        s, d, stop, task = await _phone()
        for args, word in (({"target": {"text": "Stop"}, "system": True}, "takes a point"),
                           ({**SYSTEM_TAP, "force": True}, "don't go together"),
                           ({**SYSTEM_TAP, "system": "yes"}, "true or false")):
            with pytest.raises(Refused) as e:
                await d.run_tool("a", "tap", args)
            assert e.value.code == "bad_params" and word in str(e.value)
        assert not d.open_confirms()
        await finish(stop, task)
    run(go)


def test_the_session_touch_goes_by_the_runner_with_no_gate_and_is_traced(monkeypatch):
    """Session.system_tap: the fast tap route without `apps`, no front gate, never the hands; the hooks every touch has."""
    async def go():
        s = session_module.Session(object())
        s.screen, s.turn, s.fast_tap = (430.0, 932.0), 0, True
        calls, hooks = [], []

        async def call(method, path, payload=None, timeout=30, **k):
            calls.append((method, path, payload))
            return {}

        async def ensure():
            return None

        async def routes():
            return None

        async def hook(ms):
            hooks.append(ms)

        async def gate(*a, **k):
            raise AssertionError("no front gate on a system touch")
        s._call, s.ensure, s._fast_routes, s.touch_hook, s._gate = call, ensure, routes, hook, gate
        s.touch_rules = session_module.TouchRules(None)  # (an agent's action's rules: never asked here)
        s.hands = object()  # (never the hands)
        notes = []
        monkeypatch.setattr(session_module.trace, "note", lambda what, data=None: notes.append((what, data)))
        await s.system_tap(290.0, 28.0, 60)
        assert calls == [("POST", session_module.FAST_TAP_PATH, {"x": 290.0, "y": 28.0, "duration": 0.06, "wait": True})]
        assert hooks == [60] and s.last_point == (290.0, 28.0) and s._gate_at is None
        assert ("system_touch", {"at": [290, 28], "ms": 60}) in notes
        # no fast route: the W3C actions
        calls.clear()
        s.fast_tap = False
        await s.system_tap(290.0, 28.0, 60)
        assert [c[1] for c in calls] == ["/session/{sid}/actions"]
    run(go)


@pytest.mark.parametrize("lazy", [True, False])
def test_1_8_5_listings_never_tell_of_an_argument_they_dont_list(monkeypatch, lazy):
    """(round 2, L2) --lazy-tools and --no-hints list tap without `system`: their refusals and answers leave out how to
    ask for it; the full listing keeps it."""
    from tapwright import client, mcp_server
    covered = "covered: a notification is over the top of the screen, so nothing was touched. " + session_module.SYSTEM_ASK

    def refused(tool, args, client_id, timeout=120.0, **k):
        raise client.DaemonError("not_actionable", covered)
    monkeypatch.setattr(client, "call", refused)
    monkeypatch.setattr(mcp_server, "LAZY_TOOLS", lazy)

    async def go():
        return await mcp_server.tap(target=mcp_server.Target(x=290, y=28))
    result = asyncio.run(go())
    text = result.content[0].text
    assert text.startswith("Error not_actionable: covered: a notification")
    assert (session_module.SYSTEM_ASK in text) is (not lazy) and ("system: true" in text) is (not lazy)

    def answered(tool, args, client_id, timeout=120.0, **k):
        return {"text": "Tapped e1.\nNote: no alert: " + session_module.SYSTEM_ASK, "image": None}
    monkeypatch.setattr(client, "call", answered)
    text = asyncio.run(go()).content[0].text
    assert ("system: true" in text) is (not lazy) and text.startswith("Tapped e1.")
