"""CodeRabbit, PR #36 (Tapwright 2.2.0), cycle 1: a system touch reads the layer last before it goes, and a point the app
has while the system is over another part of the screen is no system touch; a dropped line after the touch keeps the
answer; `back` never taps a close X read from the picture; a switch beside an X makes it the header's; a step's
`expect {id, text}` is never met by a banner's tree; `serve` says the privacy the running daemon has."""
import asyncio
import dataclasses
import io
import logging

import pytest
from test_220_banner_tree import WORDS, banner_tree, looked
from test_220_system_touch import AT, BANNER, SYSTEM_TAP, TAP, _confirm_ids, _phone
from test_daemon import finish

from tapwright import daemon as dm
from tapwright import session as session_module
from tapwright import ui
from tapwright.ceiling import Ceiling
from tapwright.control import Refused
from tapwright.device import ConnectionLost


def run(go):
    asyncio.run(go())


# ---- a system touch: the layer is read last, after the questions the touch needs ----

def test_a_layer_of_another_kind_that_came_during_the_front_question_is_asked_for_again():
    """The person allowed a tap on the timer's pill; while the app in front was asked (right before the touch), a
    notification came down over the same point. The touch is not sent under the pill's OK: the person is asked again."""
    async def go():
        s, d, stop, task = await _phone()
        with pytest.raises(Refused):
            await d.run_tool("a", "tap", SYSTEM_TAP)
        d._answer_confirm({"id": _confirm_ids(d)[0], "allow": True})  # allowed: "a system pill"

        async def front_then_banner():
            s.clock_said = ("over", BANNER)  # (the banner comes while the front route is asked)
            return "com.example.app"
        d._front_bundle = front_then_banner
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", SYSTEM_TAP)
        assert e.value.code == "not_allowed" and "a tap on a system banner" in str(e.value), str(e.value)
        assert not getattr(s, "system_taps", [])
        await finish(stop, task)
    run(go)


def test_the_layer_is_read_after_the_front_question_on_a_free_phone_too():
    async def go():
        s, d, stop, task = await _phone(ceiling=Ceiling(system_touches="free"))
        order = []

        async def front():
            order.append("front")
            return "com.example.app"
        clock = s.clock_layer

        async def layer():
            order.append("layer")
            return await clock()
        d._front_bundle, s.clock_layer = front, layer
        answer = await d.run_tool("a", "tap", {**SYSTEM_TAP, "look": False})
        assert answer["text"].startswith("Tapped a system pill") and s.system_taps == [(AT["x"], AT["y"], TAP)]
        assert order[:2] == ["front", "layer"], order  # (the layer's read is the last question before the touch)
        await finish(stop, task)
    run(go)


def _over(s):
    async def front_state():
        return session_module.Front(session_module.FRONT_OVER, "com.example.app")
    s.front_state = front_state


def test_with_the_system_over_the_top_a_point_the_app_has_is_no_system_touch():
    """A banner at the top only: the front route says the system is over the app, and the hit test at (200, 700) names
    the app. No person is asked and nothing is touched."""
    async def go():
        s, d, stop, task = await _phone(pill=False)
        _over(s)
        s.banner_answer = "clear"
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"x": 200, "y": 700}, "system": True})
        assert e.value.code == "not_actionable" and str(e.value).startswith("no_action: nothing of the system is at")
        assert s.banner_asks[-1] == ((200.0, 700.0), "com.example.app")
        assert not d.open_confirms() and not getattr(s, "system_taps", [])
        # the hit test names the system there: asked, in the words for the system over the app
        s.banner_answer = "over"
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"x": 200, "y": 60}, "system": True})
        assert e.value.code == "not_allowed" and "something of the system over the app" in str(e.value), str(e.value)
        # a point it can't judge: still asked, never taken as the app's
        s.banner_answer = "unsure"
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"x": 200, "y": 400}, "system": True})
        assert e.value.code == "not_allowed" and "something of the system over the app" in str(e.value)
        assert not getattr(s, "system_taps", [])
        await finish(stop, task)
    run(go)


def test_a_dropped_line_after_the_touch_keeps_the_answer_and_is_said():
    async def go():
        s, d, stop, task = await _phone(ceiling=Ceiling(system_touches="free"))
        calls = iter(["com.example.app", ConnectionLost("the line dropped")])

        async def front():
            got = next(calls)
            if isinstance(got, Exception):
                raise got
            return got
        d._front_bundle = front
        lost = []
        d.lost = lambda reason: lost.append(str(reason))
        answer = await d.run_tool("a", "tap", {**SYSTEM_TAP, "look": False})
        assert answer["text"].startswith("Tapped a system pill"), answer["text"]
        assert "Note: " + dm.SYSTEM_OPENED_LOST in answer["text"]
        assert s.system_taps == [(AT["x"], AT["y"], TAP)] and lost == ["the line dropped"]
        await finish(stop, task)
    run(go)


# ---- ui.sheet_close: a switch or a slider in the corner is a control ----

@pytest.mark.parametrize("role, actions", [("switch", ("toggle",)), ("slider", ())])
def test_a_switch_or_a_slider_beside_the_x_makes_it_the_headers(role, actions):
    from test_220_back_close import UPRIGHT, X
    other = ui.Element("e2", role, "Notify", "notify", "", (64, 85, 50, 30), actions=actions)
    assert ui.sheet_close([X, other], UPRIGHT) is None
    assert ui.sheet_close([X, dataclasses.replace(other, enabled=False)], UPRIGHT) is X


# ---- a step's expect {id, text} on a banner's tree ----

@pytest.mark.parametrize("mode", ["on", "off"])
def test_a_steps_expect_with_id_and_text_isnt_met_by_a_banners_element(mode):
    async def go():
        s = banner_tree()
        d, stop, task, r = await looked(s, mode)
        assert WORDS in r["text"]
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "run", {"steps": [{"tool": "wait", "seconds": 0.1, "expect": {
                "id": session_module.BANNER_ID, "text": "Saved", "timeout": 1}}]})
        assert e.value.code == "timeout" and "banner was over the app" in str(e.value), str(e.value)
        assert "Ran 1 of 1" not in str(e.value)
        await finish(stop, task)
    run(go)


# ---- serve: the privacy the daemon that runs has ----

def _running(monkeypatch, tmp_path, info):
    from tapwright import client, store
    monkeypatch.setattr(store, "HOME", tmp_path)
    monkeypatch.setattr(store, "read_serve_info", lambda: info)
    monkeypatch.setattr(client, "healthy", lambda info, timeout=2.0: {"protocol": 1} if info else None)


def test_serve_with_a_daemon_running_says_its_switches_not_the_ones_asked(monkeypatch, tmp_path, capsys):
    from tapwright import server, service
    _running(monkeypatch, tmp_path, {"port": 1, "token": "t", "privacy": "on", "system_touches": "ask"})
    assert asyncio.run(server.serve(ceiling=Ceiling(privacy="off"))) == 0
    out, err = capsys.readouterr()
    assert "keeps --privacy on (not off)" in out and service.PRIVACY_OFF_LINE not in out + err
    # a plain serve (the defaults) while one runs with privacy off and free system touches: told so, and privacy is off
    _running(monkeypatch, tmp_path, {"port": 1, "token": "t", "privacy": "off", "system_touches": "free"})
    assert asyncio.run(server.serve(ceiling=Ceiling())) == 0
    out, err = capsys.readouterr()
    assert "keeps --privacy off (not on) and --system-touches free (not ask)" in out, out
    assert service.PRIVACY_OFF_LINE in err
    # the same switches: the ordinary already-running answer
    assert asyncio.run(server.serve(ceiling=Ceiling(privacy="off", system_touches="free"))) == 0
    out, err = capsys.readouterr()
    assert "already running" in out and "keeps --" not in out and service.PRIVACY_OFF_LINE in err


def test_serve_says_privacy_off_when_it_starts_the_daemon_and_the_cli_no_longer_does(monkeypatch, tmp_path, capsys):
    from tapwright import cli, device, server, service
    _running(monkeypatch, tmp_path, {})
    monkeypatch.setattr(server, "_lock_instance", lambda: io.BytesIO())
    monkeypatch.setattr(server, "_bind", lambda port: None)  # (no port: it stops right after, code 1)
    monkeypatch.setattr(server, "configure_logging", lambda path: logging.getLogger("tapwright-test-cr36"))
    assert asyncio.run(server.serve(ceiling=Ceiling(privacy="off"))) == 1
    assert service.PRIVACY_OFF_LINE in capsys.readouterr().err
    monkeypatch.setattr(server, "serve", lambda **kw: 0)
    monkeypatch.setattr(device, "run", lambda fn, *a: fn(*a))
    monkeypatch.setattr("sys.argv", ["tapwright", "serve", "--privacy", "off"])
    assert cli.main() == 0
    assert service.PRIVACY_OFF_LINE not in capsys.readouterr().err  # (serve says it, as the daemon that runs has it)
