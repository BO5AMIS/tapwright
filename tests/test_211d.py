"""Tapwright 2.1.1: CodeRabbit's review of PR #33."""
import asyncio

from test_daemon import finish, make, started

from tapwright.control import Refused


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
