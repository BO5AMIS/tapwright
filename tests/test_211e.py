"""Tapwright 2.1.1, the last review's probes kept as tests: the touch's moment against the gate's banner wait (the agent
path: touch_rules set), and a silent full read with no app known asking the runner nothing behind it."""
from test_daemon import finish
from test_touch_other_app_203 import run, unread
from test_banner_hit_203 import _looked, banner_up
import test_slow_readable_203

state = test_slow_readable_203.state  # (the fixture the read tests share)


def test_touch_moment_is_after_the_gates_banner_wait():
    async def go():
        s = unread()
        d, stop, task = await _looked(s)
        banner_up(s, leaves_after=2)
        sent_at = []
        goes = s._goes

        async def goes_timed(kind, ms, at):
            await goes(kind, ms, at)
            sent_at.append(d.hub.mono())
        s._goes = goes_timed
        began = d.hub.mono()
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 85}, "look": False})
        assert s.sent == [("tap", (200, 85))]
        waited = sent_at[0] - began
        # the touch went out after the banner wait (about 1 s of polls); the moment must not be before that wait
        assert waited > 0.5, waited
        assert d._touch_mono >= sent_at[0] - 0.1, (d._touch_mono - began, waited)
        await finish(stop, task)
    run(go)


def test_a_touch_refused_covered_by_the_gate_never_moves_the_moment():
    from test_touch_other_app_203 import refused

    async def go():
        s = unread()
        d, stop, task = await _looked(s)
        banner_up(s)
        before = d._touch_mono
        e = await refused(d, "tap", {"target": {"x": 200, "y": 85}, "look": False})
        assert e.code == "not_actionable" and s.sent == []
        assert d._touch_mono == before, (before, d._touch_mono)
        await finish(stop, task)
    run(go)


def test_a_silent_full_read_with_no_app_known_asks_the_runner_nothing_behind_it(state):
    from test_211b import full_look
    from test_slow_readable_203 import ShopRunner, Stream, shop
    from tapwright.device import ConnectionLost

    async def go():
        stream = Stream()
        s, runner = shop(stream, ShopRunner(stream, answers={}, version=15), app=None)
        runner.raise_for[8000] = ConnectionLost("WebDriverAgent didn't answer GET /wda/tw/tree within 13 s")
        n = len(runner.requests)
        tree, said = await full_look(s, stream)
        after = [p for _, p, _ in runner.requests[n:]]
        long_at = max(i for i, p in enumerate(after) if "/wda/tw/tree" in p)
        assert said == ["silent"]
        assert after[long_at + 1:] == [], after
    run(go)


def test_a_silent_full_snapshot_with_no_app_known_asks_the_runner_nothing_behind_it(state):
    from tapwright import session as session_module
    from test_slow_readable_203 import ShopRunner, Stream, shop
    from tapwright.device import ConnectionLost

    async def go():
        stream = Stream()
        s, runner = shop(stream, ShopRunner(stream, answers={}, version=15), app=None)
        runner.raise_for[8000] = ConnectionLost("WebDriverAgent didn't answer GET /wda/tw/tree within 13 s")
        said = []
        token = session_module.FULL_READ.set(said)
        stream.pending = None
        stream.idle(0.5)
        try:
            snap = await s.snapshot()
        finally:
            session_module.FULL_READ.reset(token)
        paths = [p for _, p, _ in runner.requests]
        print('REQ2', paths, said, snap.app)
        long_at = max(i for i, p in enumerate(paths) if "/wda/tw/tree" in p)
        assert said == ["silent"]
        assert paths[long_at + 1:] == [], paths[long_at + 1:]
    run(go)
