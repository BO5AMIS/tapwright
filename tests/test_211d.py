"""Tapwright 2.1.1: CodeRabbit's review of PR #33."""
import asyncio

from test_daemon import finish, make, started
import test_slow_readable_203

from tapwright.control import Refused

state = test_slow_readable_203.state  # (the fixture the read tests share)


def run(go):
    asyncio.run(go())


# ---- the touch's moment is when the touch goes out ----

def test_a_dry_run_never_moves_the_touch_moment():
    """CodeRabbit, PR #33: a dry run set the daemon's touch moment, so the next answer's picture refused good frames."""
    async def go():
        d = make()
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        r = await d.run_tool("a", "tap", {"target": {"id": "ok-button"}, "dry_run": True})
        assert "Would tap" in r["text"] or "would" in r["text"].lower(), r["text"]
        assert d._touch_mono is None
        await finish(stop, task)
    run(go)


def test_the_touch_moment_is_when_the_touch_goes_out_not_when_the_action_began():
    """CodeRabbit, PR #33: a banner wait (or a check) between the action's start and its touch: frames from that wait
    came before the touch, and are never taken as showing the screen after it."""
    async def go():
        d = make()
        d.session.calls_touch_hook = True
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        touching, sent = d.session._touching, []

        async def after_a_banner_wait(ms):
            await asyncio.sleep(0.2)  # a banner waited out before the touch
            sent.append(d.hub.mono())
            await touching(ms)
        d.session._touching = after_a_banner_wait
        await d.run_tool("a", "tap", {"target": {"id": "ok-button"}, "screenshot": False})
        assert sent and d._touch_mono is not None and d._touch_mono >= sent[0], (sent, d._touch_mono)
        await finish(stop, task)
    run(go)


def test_a_call_refused_before_any_touch_never_moves_the_touch_moment():
    async def go():
        d = make()
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})

        async def refused(*a, **kw):
            raise Refused("not_actionable", "covered: nothing was touched")
        d.session.tap = refused
        try:
            await d.run_tool("a", "tap", {"target": {"id": "ok-button"}, "screenshot": False})
        except Refused:
            pass
        assert d._touch_mono is None
        await finish(stop, task)
    run(go)


def test_an_action_with_no_touch_of_its_own_still_sets_the_touch_moment():
    """open_app sends no touch through the hook: its moment is its start, as before (frames from before it are stale)."""
    async def go():
        d = make()
        stop, task = await started(d)
        before = d.hub.mono()
        await d.run_tool("a", "open_app", {"app": "com.example.app"})
        assert d._touch_mono is not None and d._touch_mono >= before
        await finish(stop, task)
    run(go)


# ---- a late frame never moves the stream's stall back ----

def test_a_backdated_frame_never_moves_a_newer_stall_back():
    """CodeRabbit, PR #33: a picture published with an earlier arrival after the pump's stall moved `stalled_at` back,
    so a stall after a touch was no longer seen once newer frames came."""
    from tapwright import stream as stream_module

    clock = [100.0]
    hub = stream_module.FrameHub(mono=lambda: clock[0])
    for _ in range(5):
        hub.publish(b"A")
        clock[0] += 0.04
    last = clock[0] - 0.04
    clock[0] += 5.0
    hub.stalled()  # the pump's timeout
    stall = clock[0]
    clock[0] += 1.0
    hub.publish_frame(object(), arrived=last + 1.5)  # (decoded during the silence, published now: a gap before it)
    assert hub.stalled_at == stall, (hub.stalled_at, stall)


# ---- an off-screen switch reads its state as an on-screen one does ----

def test_an_off_screen_switch_whose_value_says_its_state_in_words_reads_so():
    """CodeRabbit, PR #33: the off-screen list still took only "1" as on, so a switch whose value said "Checked" read
    checked=true on screen and checked=false once scrolled away."""
    from tapwright import ui
    xml = ('<AppiumAUT><XCUIElementTypeApplication type="XCUIElementTypeApplication" name="A" label="A" '
           'bundleId="com.example.a" x="0" y="0" width="400" height="800" visible="true">'
           '<XCUIElementTypeSwitch type="XCUIElementTypeSwitch" name="ai" label="Label" value="{v}" enabled="true" '
           'visible="false" x="300" y="1500" width="60" height="30"/></XCUIElementTypeApplication></AppiumAUT>')
    for value, state in (("1", True), ("0", False), ("Checked", True), ("On", True), ("Off", False), ("", False)):
        tree = ui.read(xml.format(v=value), (400.0, 800.0))
        switch = next(e for e in tree.offscreen if e.role == "switch")
        assert switch.checked is state, value


# ---- elements:all's silent long read with no known app: the cut answer, no read queued behind it ----

def test_a_silent_full_read_of_an_unknown_app_answers_cut_and_sends_no_read_behind_it(state):
    """CodeRabbit, PR #33: with no app known (no read yet), elements:all's long read that got no answer fell through
    to a normal read, sent behind the one the runner may still be making (it would get no answer either)."""
    from test_211b import full_look
    from test_slow_readable_203 import ShopRunner, Stream, shop
    from tapwright.device import ConnectionLost

    async def go():
        stream = Stream()
        s, runner = shop(stream, ShopRunner(stream, answers={}), app=None)
        runner.raise_for[8000] = ConnectionLost("WebDriverAgent didn't answer GET /wda/tw/tree within 13 s")
        tree, said = await full_look(s, stream)
        assert runner.budgets() == [8000] and said == ["silent"], (runner.budgets(), said)
        assert tree.tier == "root" and "long budget got no answer" in s.last_why, s.last_why
        assert "None" not in s.last_why
    run(go)


# ---- a toggle to off is never doubted by a frame of the knob still sliding ----

def test_a_toggle_to_off_is_not_said_on_from_a_frame_of_the_knob_still_sliding():
    """CodeRabbit, PR #33: the tree says the new value at once and the toggle answers then, while the knob still slides:
    a frame early in the slide still shows the track green, and the answer said "the picture shows it on"."""
    import io
    from PIL import Image
    from fakes import FrameFeeder
    from test_daemon import looked
    from tapwright import ui

    def picture(green: bool) -> bytes:
        img = Image.new("RGB", (400, 800), (255, 255, 255))
        if green:
            img.paste((52, 199, 89), (300, 100, 360, 130))
        out = io.BytesIO()
        img.save(out, "JPEG", quality=95)
        return out.getvalue()

    def switch(on: bool) -> ui.Element:
        return ui.Element("e1", "switch", "AI label", value="1" if on else "0", rect=(300, 100, 60, 30), checked=on,
                          actions=("toggle",), type="Switch")

    async def go():
        d = make()
        stop, task = await started(d)
        await looked(d, [switch(True)])
        feeder = FrameFeeder(d.hub)
        real, slides = d.session.tap, []

        async def tap(target, hold_ms=60):
            d.session.tree = [switch(False)]  # the value says off at once

            async def slide():
                await asyncio.sleep(0.25)  # the knob's slide: the track green for its first part
                feeder.then = picture(False)
            slides.append(asyncio.create_task(slide()))
            said = await real(target, hold_ms)
            await asyncio.sleep(0.06)  # (the touch's hold, as on the phone: frames come during it)
            return said
        d.session.tap = tap
        feeder.start(then=picture(True))
        await asyncio.sleep(0.05)
        r = await d.run_tool("a", "toggle", {"target": {"ref": "e1"}})
        first = r["text"].splitlines()[0]
        assert "checked=false" in first and "picture shows it on" not in first, first
        await asyncio.gather(*slides)
        await feeder.stop()
        await finish(stop, task)
    run(go)


# ---- (CodeRabbit, PR #33, follow-up) the moment is taken after the real gate, on the runner path ----

def _gated_session(gate_refuses: bool, connect: float = 0.0, guard_refuses_at_send: bool = False):
    from test_round_m_203 import _session
    from tapwright import device as device_module
    from tapwright import session as session_module
    order: list = []
    s = _session(lambda n, path, dev: (0.0, {}))
    s.device.asked, s.device.t0, s.device.held_until, s.device.front_into_held = [], 0.0, 0.0, False
    s._gate_at = (100.0, 200.0)
    real_http = s.device.http

    async def http(method, path, payload=None, timeout=30.0):
        # as Device.http: the connection first (it may take a while), then the last check as the bytes go out
        await asyncio.sleep(connect)
        if method == "POST":
            order.append("connected")
            await device_module.check_before_send()
        return await real_http(method, path, payload, timeout)
    s.device.http = http
    sends = {"n": 0}

    async def guard() -> None:
        sends["n"] += 1
        if guard_refuses_at_send and sends["n"] > 1:  # (the first is _timed's own; the second the device's last)
            raise Refused("busy", "a person used the phone before delivery")
    s.execution_guard = guard

    async def gate(wait: bool = True) -> None:
        order.append("gate")
        await asyncio.sleep(0.05)  # (a banner wait inside the gate)
        if gate_refuses:
            raise Refused("covered", "a notification is over the point")
    s._gate = gate
    s.sent_hook = lambda: order.append("sent")
    return s, order, session_module


def test_the_touch_moment_is_taken_after_the_gate_passed_on_the_runner_path():
    async def go():
        s, order, session_module = _gated_session(False)
        await s._timed("POST", session_module.FAST_TAP_PATH, "/session/s1/wda/tw/tap", {"x": 1, "y": 2}, 1)
        assert order == ["gate", "connected", "sent"]
    run(go)


def test_a_touch_the_gate_refuses_never_takes_the_touch_moment():
    async def go():
        s, order, session_module = _gated_session(True)
        try:
            await s._timed("POST", session_module.FAST_TAP_PATH, "/session/s1/wda/tw/tap", {"x": 1, "y": 2}, 1)
        except Refused:
            pass
        assert order == ["gate"]
    run(go)


def test_a_read_never_takes_the_touch_moment():
    async def go():
        s, order, session_module = _gated_session(False)
        await s._timed("GET", "/session/{sid}/source", "/session/s1/source", None, 1)
        assert order == []
    run(go)

def test_the_touch_moment_waits_for_a_slow_connection_and_the_last_check():
    async def go():
        s, order, session_module = _gated_session(False, connect=0.2)
        loop = asyncio.get_running_loop()
        at: dict = {}
        s.sent_hook = lambda: (order.append("sent"), at.setdefault("t", loop.time()))
        began = loop.time()
        await s._timed("POST", session_module.FAST_TAP_PATH, "/session/s1/wda/tw/tap", {"x": 1, "y": 2}, 1)
        assert order == ["gate", "connected", "sent"] and at["t"] - began >= 0.2
    run(go)


def test_a_touch_the_last_guard_refuses_at_send_never_takes_the_touch_moment():
    async def go():
        s, order, session_module = _gated_session(False, guard_refuses_at_send=True)
        try:
            await s._timed("POST", session_module.FAST_TAP_PATH, "/session/s1/wda/tw/tap", {"x": 1, "y": 2}, 1)
        except Refused:
            pass
        assert order == ["gate", "connected"]
    run(go)


def test_the_sent_hook_ends_with_the_agents_turn():
    """A person's live-view touch after an agent's action never fires that action's hook."""
    async def go():
        d = make()
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        await d.run_tool("a", "tap", {"target": {"id": "ok-button"}, "look": False})
        assert getattr(d.session, "sent_hook", None) is None
        await finish(stop, task)
    run(go)


def test_the_sent_hook_is_set_aside_while_the_turn_is_aside():
    async def go():
        d = make()
        stop, task = await started(d)
        seen: dict = {}
        hook = object()
        d.session.sent_hook = hook
        d.session.banner_guard, d.session.before_input, d.session.execution_guard = False, None, None
        d.session.touch_rules = None

        async def wait() -> None:
            seen["during"] = getattr(d.session, "sent_hook", None)

        async def action() -> None:
            await d._aside(wait)
        await d.control.agent(action)
        assert seen["during"] is None and d.session.sent_hook is hook
        await finish(stop, task)
    run(go)