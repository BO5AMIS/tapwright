"""Tapwright 2.2.0: the owner's privacy switch, `tapwright serve --privacy on|off` (the owner's decision of 2026-12-15).

`on` (the default) is the behaviour before it: a system layer over the app and text at the top not proven the app's own
are cut from answers and painted black in pictures (veil.py). `off`: they are read and shown as they are (a banner, a
pill's tall layer, Notification Center, the lock screen), and each agent's first answer says so. Only the person
starting the service sets it: no tool argument, MCP flag or thin-call flag can. Every banner word here is made up."""
import asyncio
import re
import time

import pytest
from test_daemon import finish, make, started
from test_picture_first_210 import LINES, SHOP, PictureSession
from test_veil_210 import BANNER, BELOW, DATE, TITLE, over, picture, texts
from test_veil_210b import NOSHOT, leaked, shot
from test_veil_210c import APP, grey, px

from tapwright import daemon as daemon_module
from tapwright import mcp_server, ocr, params, service, veil
from tapwright import session as session_module
from tapwright.ceiling import Ceiling
from tapwright.control import Refused
from tapwright.session import FRONT_APP, Front

OFF = Ceiling(privacy="off")


def run(go):
    asyncio.run(go())


@pytest.fixture(autouse=True)
def quick_bonus(monkeypatch):
    monkeypatch.setattr(daemon_module, "BONUS_DELAY", 0.01)


async def _daemon(s, ceiling=None):
    d = make(s)
    if ceiling is not None:
        d.ceiling = ceiling
    stop, task = await started(d)
    return d, stop, task


def _banner_witnessed(s) -> None:
    s.runner_text = [LINES[0], *BANNER, *BELOW]
    s.front_now = Front(FRONT_APP, SHOP)
    s.banner_said = (session_module.BANNER_OVER, time.monotonic())


@pytest.mark.parametrize("privacy", ["on", "off"])
def test_a_banner_over_the_app(privacy):
    async def go():
        s = PictureSession()
        _banner_witnessed(s)
        d, stop, task = await _daemon(s, Ceiling(privacy=privacy))
        r = await d.run_tool("a", "look", NOSHOT)
        if privacy == "on":
            assert not leaked(r["text"]) and f"Note: {daemon_module.VEIL_TOP}" in r["text"]
            assert daemon_module.PRIVACY_OFF not in r["text"]
        else:
            assert '"Someone Private"' in r["text"] and '"Meet at the station at six"' in r["text"], r["text"]
            # (round 3, review 220b M1) listed as the system's, under System, never as an o ref the agent may touch
            assert daemon_module.SYSTEM_HEAD in r["text"] and f"Note: {daemon_module.SYSTEM_TOP}" in r["text"]
            assert not re.search(r'o\d+ "(Someone|Meet)', r["text"])
            assert daemon_module.VEIL_TOP not in r["text"] and "Someone" not in texts(d)
            assert r["text"].rstrip().endswith(daemon_module.PRIVACY_OFF)
        assert '"Groceries" @24,240' in r["text"]
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("privacy", ["on", "off"])
def test_notification_center_and_the_lock_screen(privacy):
    async def go():
        s = PictureSession()
        clock = ocr.Seen("9:41", (110.0, 120.0, 180.0, 90.0), 1.0)
        message = ocr.Seen("Someone Private: see you", (40.0, 420.0, 300.0, 18.0), 1.0)
        s.runner_text = [DATE, clock, message]  # (the lock screen's clock and date: a whole layer)
        d, stop, task = await _daemon(s, Ceiling(privacy=privacy))
        r = await d.run_tool("a", "look", NOSHOT)
        if privacy == "on":
            assert "Someone" not in r["text"] and daemon_module.VEIL_WHOLE in r["text"] and texts(d) == ""
        else:
            assert '"Someone Private: see you"' in r["text"] and '"9:41"' in r["text"] and "November" in r["text"]
            assert daemon_module.VEIL_WHOLE not in r["text"]
        s.clock_said = (session_module.BANNER_OVER, [0, 0, 400, 800])  # (the clock's word: Notification Center)
        r = await d.run_tool("a", "look", NOSHOT)
        assert ("Someone" in r["text"]) is (privacy == "off")
        assert (daemon_module.VEIL_WHOLE in r["text"]) is (privacy == "on")
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("privacy", ["on", "off"])
def test_a_timers_tall_layer_from_the_island(privacy):
    async def go():
        s = PictureSession()
        s.clock_said = (session_module.BANNER_OVER, [11, 11, 378, 120])  # (a Live Activity grown out of the pill)
        s.runner_text = [LINES[0], ocr.Seen("Timer 4:59", (64.0, 70.0, 140.0, 18.0), 1.0), *BELOW]
        d, stop, task = await _daemon(s, Ceiling(privacy=privacy))
        r = await d.run_tool("a", "look", NOSHOT)
        assert ('"Timer 4:59"' in r["text"]) is (privacy == "off"), r["text"]
        assert (daemon_module.VEIL_TOP in r["text"]) is (privacy == "on")
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("privacy", ["on", "off"])
def test_the_top_bands_text_and_its_picture(privacy):
    """The rule's cut (text at the top not yet proven the app's own) and the black paint: off, a first look lists the
    band's lines at once and the picture keeps its pixels."""
    async def go():
        s = PictureSession()
        s.runner_text, s.runner_picture = list(APP), shot(card=150, box=(140.0, 58.0, 120.0, 26.0), radius=2.0)
        d, stop, task = await _daemon(s, Ceiling(privacy=privacy))
        r = await d.run_tool("a", "look", {})
        img = grey(r)
        if privacy == "on":
            assert "Fresh Market" not in r["text"] and daemon_module.VEIL_UNPROVEN in r["text"]
            assert px(img, 200, 71) < 30 and px(img, 380, 150) < 30
        else:
            assert '"Fresh Market" @150,60' in r["text"] and daemon_module.VEIL_UNPROVEN not in r["text"]
            assert 120 < px(img, 200, 71) < 180 and px(img, 380, 150) > 225  # (nothing painted)
        await finish(stop, task)
    run(go)


def test_a_banners_plate_is_never_painted_with_privacy_off():
    async def go():
        s = PictureSession()
        s.runner_text, s.runner_picture = [LINES[0], *BANNER, *BELOW], picture(plate=True)
        d, stop, task = await _daemon(s, OFF)
        r = await d.run_tool("a", "look", {})
        assert '"Someone Private"' in r["text"] and px(grey(r), 200, 90) > 200  # (the plate's own grey, not black)
        await finish(stop, task)
    run(go)


def test_a_read_lists_a_banner_instead_of_waiting_it_out_with_privacy_off():
    async def go():
        s = session_module.Session(object())
        source = (f'<AppiumAUT>{session_module.ui.SPRINGBOARD_ROOT}<XCUIElementTypeOther '
                  f'name="{session_module.BANNER_ID}"/></AppiumAUT>')

        class Device:
            async def foreground_apps(self):
                return [SHOP]
        s.device = Device()
        assert await s._banner_over_an_app(source)  # (on: waited out, as before)
        s.show_system = True
        assert not await s._banner_over_an_app(source)  # (off: read and listed as it is)
    run(go)


def test_the_first_answer_of_each_agent_says_privacy_is_off_once():
    async def go():
        s = PictureSession()
        s.runner_text = list(APP)
        d, stop, task = await _daemon(s, OFF)
        first = await d.run_tool("a", "look", NOSHOT)
        again = await d.run_tool("a", "look", NOSHOT)
        other = await d.run_tool("b", "look", NOSHOT)
        assert first["text"].count(daemon_module.PRIVACY_OFF) == 1 and daemon_module.PRIVACY_OFF not in again["text"]
        assert daemon_module.PRIVACY_OFF in other["text"]
        assert d.status()["privacy"] == "off"
        d.ceiling = Ceiling()
        assert "privacy" not in d.status()
        await finish(stop, task)
    run(go)


def test_no_call_argument_turns_it_off():
    """Only serve's flag sets it: no tool takes `privacy`, a call that sends it is refused, the MCP tools have no such
    argument, and the thin call has no such flag."""
    assert not any("privacy" in allowed for allowed in params.ALLOWED.values())

    async def go():
        s = PictureSession()
        _banner_witnessed(s)
        d, stop, task = await _daemon(s)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "look", {**NOSHOT, "privacy": "off"})
        assert e.value.code == "bad_params"
        r = await d.run_tool("a", "look", NOSHOT, via="mcp")  # (nothing a client says reaches it)
        assert not leaked(r["text"]) and daemon_module.PRIVACY_OFF not in r["text"]
        await finish(stop, task)
    run(go)
    tools = asyncio.run(mcp_server.server.list_tools())
    assert not any("privacy" in str(t.input_schema) for t in tools)


def test_serve_service_and_status_carry_the_switch(monkeypatch, tmp_path):
    from tapwright import cli, device, server, store
    served: dict = {}
    monkeypatch.setattr(server, "serve", lambda **kw: served.update(kw) or 0)
    monkeypatch.setattr(device, "run", lambda fn, *a: fn(*a))
    monkeypatch.setattr("sys.argv", ["tapwright", "serve", "--privacy", "off"])
    assert cli.main() == 0
    assert served["ceiling"].privacy == "off" and served["ceiling"].is_set
    monkeypatch.setattr("sys.argv", ["tapwright", "serve"])
    cli.main()
    assert served["ceiling"].privacy == "on" and not served["ceiling"].is_set
    # the service saves it with serve's other flags, and refuses a value serve wouldn't take
    assert service.serve_args({"privacy": "off"})[-2:] == ["--privacy", "off"]
    assert service.flags_from({"privacy": "off", "system_touches": "free"}) == {"system_touches": "free",
                                                                              "privacy": "off"}
    with pytest.raises(service.ServiceError):
        service.serve_args({"privacy": "maybe"})
    # `service status` says it, from the running daemon's info, else from the saved flags
    assert service.privacy_off({"privacy": "off"}, None) and not service.privacy_off({"privacy": "on"}, None)
    assert service.privacy_off(None, ["serve", "--keep-alive", "--privacy", "off"])
    assert not service.privacy_off(None, ["serve", "--keep-alive"]) and not service.privacy_off(None, None)
    monkeypatch.setattr(store, "HOME", tmp_path)
    svc = service.Service(runner=lambda args: (1, ""), platform="win32", running=lambda: {"privacy": "off"})
    text, _ = svc.status()
    assert service.PRIVACY_OFF_LINE in text
    svc = service.Service(runner=lambda args: (1, ""), platform="win32", running=lambda: {"privacy": "on"})
    assert service.PRIVACY_OFF_LINE not in svc.status()[0]


def test_doctor_says_privacy_off(monkeypatch, capsys):
    from tapwright import cli, client, store
    monkeypatch.setattr(store, "read_serve_info", lambda: {"port": 1, "token": "t"})
    monkeypatch.setattr(client, "healthy", lambda info, timeout=2.0: {"protocol": 1, "privacy": "off"})
    cli.report_privacy()
    assert service.PRIVACY_OFF_LINE in capsys.readouterr().out
    monkeypatch.setattr(client, "healthy", lambda info, timeout=2.0: {"protocol": 1})
    cli.report_privacy()
    assert service.PRIVACY_OFF_LINE not in capsys.readouterr().out


def test_the_veil_of_an_answer_with_privacy_off_cuts_and_signals_nothing():
    found = veil.none_cut()
    assert not found.signal and not found.whole
    assert veil.cut([*BANNER, *BELOW], found) == ([*BANNER, *BELOW], [])


# ---- round 3 (review 220b M1): with privacy off a layer's lines are listed as the system's, never touched or matched ----

def test_off_a_text_touch_on_a_banner_is_refused_and_nothing_touched():
    async def go():
        s = PictureSession()
        _banner_witnessed(s)
        d, stop, task = await _daemon(s, OFF)
        r = await d.run_tool("a", "look", NOSHOT)
        assert '"Someone Private" @64,62' in r["text"] and daemon_module.SYSTEM_HEAD in r["text"], r["text"]
        refs = re.findall(r"^o(\d+) ", r["text"], re.M)
        taps = list(s.tap_points)
        _banner_witnessed(s)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"text": "Someone Private"}, **NOSHOT})
        assert e.value.code == "not_actionable" and str(e.value).startswith("covered: ")
        assert session_module.SYSTEM_ASK in str(e.value)
        _banner_witnessed(s)
        with pytest.raises(Refused) as e:  # (the banner's lines got no refs: the next ref is none)
            await d.run_tool("a", "tap", {"target": {"ref": f"o{len(refs) + 1}"}, **NOSHOT})
        assert e.value.code == "not_found"
        assert s.tap_points == taps  # (nothing touched)
        await finish(stop, task)
    run(go)


@pytest.mark.usefixtures("paced")
def test_off_an_o_ref_a_layer_now_covers_is_refused_covered():
    """The PF2 touch scenario (test_veil_210) with privacy off: a banner comes over the app's title after a tap."""
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], TITLE, *BELOW]
        d, stop, task = await _daemon(s, OFF)
        await d.run_tool("a", "look", NOSHOT)
        first = await d.run_tool("a", "look", NOSHOT)
        assert 'o1 "Groceries"' in first["text"], first["text"]
        over(s)
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert '"Someone Private"' in r["text"] and daemon_module.SYSTEM_HEAD in r["text"], r["text"]
        assert "Someone" not in texts(d)
        taps = list(s.tap_points)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"ref": "o1"}, **NOSHOT})
        assert e.value.code == "not_actionable" and str(e.value).startswith("covered: a notification")
        assert str(e.value).endswith(session_module.SYSTEM_ASK)
        over(s)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"text": "Someone Private"}, **NOSHOT})
        assert e.value.code == "not_actionable"
        assert s.tap_points == taps  # (nothing touched)
        await finish(stop, task)
    run(go)


def test_off_wait_for_never_finds_a_text_only_a_layer_shows():
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        d, stop, task = await _daemon(s, OFF)
        token = daemon_module._CALLER.set("a")
        over(s)
        assert await d._presence([], ui_target("Someone Private"), "text", "Someone Private", True, 2.0) is None
        assert await d._presence([], ui_target("Fruit"), "text", "Fruit", True, 2.0) is True
        daemon_module._CALLER.reset(token)
        await d.run_tool("a", "look", NOSHOT)
        over(s)
        with pytest.raises(Refused) as e:  # (a slow app's picture view: its polls never take the banner's words)
            await d.run_tool("a", "wait_for", {"text": "Meet at the station", "timeout": 1, **NOSHOT})
        assert e.value.code == "timeout"
        await finish(stop, task)
    run(go)


def test_off_a_steps_expect_is_never_met_by_a_layers_words():
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], *BELOW]
        d, stop, task = await _daemon(s, OFF)
        await d.run_tool("a", "look", NOSHOT)
        _banner_witnessed(s)
        s.runner_text = [LINES[0], ocr.Seen("Saved", (64.0, 62.0, 80.0, 18.0), 1.0), PREVIEW_LINE, *BELOW]
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "run", {"steps": [{"tool": "tap", "target": {"x": 200, "y": 600},
                                                     "expect": {"text": "Saved", "timeout": 1}}], **NOSHOT})
        # (as with privacy on: the layer's lines may hold it, so whether it appeared can't be told; never met)
        assert e.value.code == "timeout" and str(e.value).startswith("Ran 0 of 1"), str(e.value)
        await finish(stop, task)
    run(go)


def test_off_back_never_takes_a_layers_word_for_the_apps_back_button():
    async def go():
        s = PictureSession()
        back = ocr.Seen("Back", (12.0, 62.0, 40.0, 20.0), 1.0)
        s.runner_text = [LINES[0], back, *BELOW]
        d, stop, task = await _daemon(s, OFF)
        token = daemon_module._CALLER.set("a")
        found, _, _ = await d._own_back_in_picture()
        assert found is not None  # (privacy off: the top's rule is off, the app's own back control at once)
        over(s)
        found, why, _ = await d._own_back_in_picture()
        assert found is None and why == "covered"  # (a sign: the layer's word is no control of the app's)
        daemon_module._CALLER.reset(token)
        await finish(stop, task)
    run(go)


def test_off_notification_center_is_listed_as_the_systems_and_never_touched():
    async def go():
        s = PictureSession()
        clock = ocr.Seen("9:41", (110.0, 120.0, 180.0, 90.0), 1.0)
        message = ocr.Seen("Someone Private: see you", (40.0, 420.0, 300.0, 18.0), 1.0)
        s.runner_text = [DATE, clock, message]
        d, stop, task = await _daemon(s, OFF)
        r = await d.run_tool("a", "look", NOSHOT)
        assert '"Someone Private: see you"' in r["text"] and f"Note: {daemon_module.SYSTEM_WHOLE}" in r["text"]
        assert not re.search(r"^o\d+ ", r["text"], re.M) and texts(d) == ""
        taps = list(s.tap_points)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"text": "see you"}, **NOSHOT})
        assert e.value.code == "not_actionable" and s.tap_points == taps
        await finish(stop, task)
    run(go)


def test_off_the_apps_unproven_top_beside_no_layer_is_the_apps():
    """The top band's rule is privacy's alone: with privacy off and a layer found lower in the band only, a line of the
    band outside every detector's region is the app's (listed with a ref, touched by its words)."""
    found = veil.Veil(None, "witness", reach=220.0, signs=((50.0, 110.0),))
    title = ocr.Seen("Fresh Market", (150.0, 150.0, 100.0, 22.0), 1.0)
    d = make(PictureSession())
    d.ceiling = OFF
    d._veil_found = lambda *a, **k: found
    got = d._veil([*BANNER, title, *BELOW], None)
    assert got.listed and got.covers(BANNER[0].rect) and not got.covers(title.rect)
    assert veil.cut([*BANNER, title], got) == ([title], list(BANNER))
    d._veil_found = lambda *a, **k: veil.Veil(None, veil.UNPROVEN, reach=220.0)  # (the rule's cut alone)
    assert d._veil([*BANNER, title], None) == veil.none_cut()


def test_a_refused_first_answer_says_privacy_is_off_too():
    """(round 3, review 220b L2) any first answer to a client, a refusal included."""
    async def go():
        s = PictureSession()
        s.runner_text = list(APP)
        d, stop, task = await _daemon(s, OFF)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "look", {**NOSHOT, "nonsense": 1})
        assert e.value.code == "bad_params" and str(e.value).endswith(daemon_module.PRIVACY_OFF)
        again = await d.run_tool("a", "look", NOSHOT)
        assert daemon_module.PRIVACY_OFF not in again["text"]
        d.ceiling = Ceiling()
        with pytest.raises(Refused) as e:
            await d.run_tool("b", "look", {**NOSHOT, "nonsense": 1})
        assert daemon_module.PRIVACY_OFF not in str(e.value)
        await finish(stop, task)
    run(go)


def test_service_status_says_when_the_running_daemons_switches_differ_from_the_saved_ones(monkeypatch, tmp_path):
    """(round 3, review 220b L3)"""
    from tapwright import store
    monkeypatch.setattr(store, "HOME", tmp_path)
    service._save({"privacy": "off", "system_touches": "free"})
    run_on = {"port": 1, "keep_alive": True, "accounts": None, "privacy": "on", "system_touches": "ask"}
    svc = service.Service(runner=lambda args: (0, ""), platform="win32", running=lambda: run_on)
    text, _ = svc.status()
    assert ("wasn't started with the service's flags (--privacy off saved, on running, --system-touches free saved, "
            "ask running)") in text, text
    same = {**run_on, "privacy": "off", "system_touches": "free"}
    svc = service.Service(runner=lambda args: (0, ""), platform="win32", running=lambda: same)
    assert "wasn't started" not in svc.status()[0]
    service._save({})
    old = {"port": 1, "keep_alive": True, "accounts": None}  # (an older daemon's info names no switch: the defaults)
    svc = service.Service(runner=lambda args: (0, ""), platform="win32", running=lambda: old)
    assert "wasn't started" not in svc.status()[0]


PREVIEW_LINE = ocr.Seen("Your changes were kept", (64.0, 84.0, 260.0, 18.0), 1.0)


def ui_target(text: str):
    from tapwright import ui
    return ui.Target(text=text)
