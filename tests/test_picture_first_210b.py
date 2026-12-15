"""Tapwright 2.1.0, round PF1b: the fixes of review PF1. A late tree is used only on the screen it was read on (checked
right before the read, after any settle, with no action since); a {text} touch reads the picture after the owed settle;
the tools that read for their own use (explore, journeys, drive, unlock, ...) get the tree as in 2.0.4; an app with no
record is probed with a short read first, the speed record has hysteresis and is kept across restarts, and an id on a
picture answer reads the tree once unless the app is proven slow. Also the medium and low findings, and one test per
rule the reviewer could remove with no test failing."""
import asyncio
import dataclasses
import io

import pytest
from PIL import Image

from fakes import FrameFeeder
from test_daemon import finish, make, started
from test_picture_first_210 import LATE_XML, LINES, SHOP, PictureSession, fast, idle, new

from tapwright import daemon as daemon_module
from tapwright import exploretool, ocr
from tapwright import session as session_module
from tapwright.control import Refused
from tapwright.device import Unanswered
from tapwright.session import BonusRead, Front, FRONT_APP

OTHER = "com.example.other"


def run(go):
    asyncio.run(go())


@pytest.fixture
def quick_bonus(monkeypatch):
    monkeypatch.setattr(daemon_module, "BONUS_DELAY", 0.01)


def jpeg(grey: int) -> bytes:
    """A real portrait picture of one grey, so frames have thumbs the picture guard can compare."""
    out = io.BytesIO()
    Image.new("RGB", (200, 400), (grey, grey, grey)).save(out, "JPEG")
    return out.getvalue()


async def with_late(d, s):
    """A picture look, then the short read comes back whole and is kept (the stream shows "A" throughout)."""
    s.bonus = BonusRead(LATE_XML, 300.0)
    # (2.1.3) a frame every 20 ms, as a stream's: 4 ms apart, frames fell on one instant of Windows Python 3.10's
    # monotonic clock (15.6 ms steps), their gap measured 0, the screen was never proven the same, and nothing was kept
    feeder = FrameFeeder(d.hub, every=0.02).start(then=b"A")
    await asyncio.sleep(0.05)
    await d.run_tool("a", "look", {"screenshot": False})
    await idle(d, s, lambda: d._late is not None)
    assert d._late is not None
    return feeder


# ---- H1: a late tree is never used for a screen that changed ----

def test_a_late_tree_is_not_used_after_a_look_false_action_whose_push_came_during_the_settle(quick_bonus):
    """Review PF1 scenario N: a late tree kept, `tap {x, y}` with look: false (a push that starts late), then `tap {id}`:
    the owed settle waits while the new page arrives. The late tree (the old page's) must not aim the touch."""
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        feeder = await with_late(d, s)
        await d.run_tool("a", "tap", {"target": {"x": 72, "y": 250}, "look": False})
        plain = d._settle_unsettled

        async def settle():
            feeder.then = b"B"  # the new page arrives while the owed settle waits
            await asyncio.sleep(0.15)
            return await plain()
        d._settle_unsettled = settle
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"id": "cart"}, "look": False})
        assert e.value.code == "not_found" and "late" not in s.calls  # (the old page's Cart was never touched)
        assert d._late_for(SHOP) is None
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_a_late_tree_is_checked_right_before_the_read_after_the_resolve_settle(quick_bonus):
    """The screen changes while the target's read waits for the screen to be still (no owed settle): the late tree is
    refused there, and an app proven slow gets not_found with no read; the touch never goes to the late tree's place."""
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        feeder = await with_late(d, s)
        s.speed.note(SHOP, False, 1000.0, normal=True)  # (proven slow: a read at the normal budget was cut, PF2b)
        plain = d._settle

        async def settle(*a, **k):
            feeder.then = b"B"
            await asyncio.sleep(0.1)
            return await plain(*a, **k)
        d._settle = settle
        d._proven_still = lambda: False
        before = s.tree_reads()
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"id": "cart"}, "look": False})
        assert e.value.code == "not_found" and "o ref" in str(e.value)
        assert "late" not in s.calls and s.tree_reads() == before
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_a_late_tree_ends_with_any_action(quick_bonus):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        feeder = await with_late(d, s)
        late = d._late
        assert d._late_for(SHOP) is late
        d.control.generation += 1  # (an action came: the agent's own included)
        assert d._late_for(SHOP) is None and d._late is None
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_an_actions_answer_never_takes_the_late_tree(quick_bonus):
    """Review PF1 M7: a late tree was read before the action; the answer after it is a read (or the picture) of now."""
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        feeder = await with_late(d, s)
        fast(s)  # (the answer reads the tree: the place where PF1 handed the late tree on)
        # (PF2c: Groceries is o1: the first look shows no text of the top band, none is proven the app's own yet)
        r = await d.run_tool("a", "tap", {"target": {"ref": "o1"}, "screenshot": False})
        assert "late" not in s.calls and 'e2 button "Cart"' not in r["text"]
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_another_apps_late_tree_is_never_used(quick_bonus):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        feeder = await with_late(d, s)
        late = d._late
        assert d._late_for(SHOP) is late  # (fresh, alike, no action since: it would be used for its own app)
        d._late = dataclasses.replace(late, bundle=OTHER)
        assert d._late_for(SHOP) is None and d._late is not None
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_a_late_tree_needs_a_fresh_frame_now(quick_bonus, monkeypatch):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        feeder = await with_late(d, s)
        await feeder.stop()  # the stream stalls: nothing proves the screen now
        await asyncio.sleep(daemon_module.LATE_FRESH + 0.1)
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert "late" not in s.calls and r["text"].splitlines()[2] == daemon_module.PICTURE_HEAD
        await finish(stop, task)
    run(go)


def test_a_late_tree_is_not_handed_to_a_look_whose_read_finds_another_app_in_front(quick_bonus):
    """The picture turn found the late tree's app (and the late tree), but another app is in front as the read begins."""
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        feeder = await with_late(d, s)
        states = [Front(FRONT_APP, SHOP), Front(FRONT_APP, OTHER)]

        async def front_state():
            s._record("front")
            return states.pop(0) if len(states) > 1 else states[0]
        s.front_state = front_state
        await d.run_tool("a", "look", {"screenshot": False})
        assert "late" not in s.calls
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_a_late_tree_is_handed_to_a_look_only_with_its_app_in_front(quick_bonus):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        feeder = await with_late(d, s)
        s.front_now = Front(FRONT_APP, OTHER)
        s.speed.note(OTHER, True, 300.0)  # (another app, fast: its tree is read)
        await d.run_tool("a", "look", {"screenshot": False})
        assert "late" not in s.calls
        await feeder.stop()
        await finish(stop, task)
    run(go)


# ---- M7: what the short read keeps ----

def test_no_late_tree_is_kept_against_a_stalled_stream(quick_bonus):
    """Review PF1 scenarios C and L: the runner sends no frames while it reads; a frame from before the read, or no
    frame after it, proves nothing of what the screen showed meanwhile."""
    async def go():
        s = PictureSession()
        s.bonus = BonusRead(LATE_XML, 300.0)
        d = make(s)
        stop, task = await started(d)
        feeder = FrameFeeder(d.hub).start(then=b"A")
        await asyncio.sleep(0.05)
        await feeder.stop()
        await asyncio.sleep(daemon_module.LATE_FRESH + 0.1)  # (the newest frame is old as the read begins)
        await d.run_tool("a", "look", {"screenshot": False})
        await idle(d, s, lambda: bool(s.bonus_asks))
        await idle(d, s)
        assert s.bonus_asks and d._late is None
        feeder = FrameFeeder(d.hub).start(then=b"A")
        await asyncio.sleep(0.05)
        plain = s.bonus_tree

        async def stalls(bundle, budget_ms, grace):
            await feeder.stop()  # fresh as it began, but no frame comes after the read
            return await plain(bundle, budget_ms, grace)
        s.bonus_tree = stalls
        d._bonus_off.clear()
        await d.run_tool("a", "look", {"screenshot": False})
        await idle(d, s, lambda: len(s.bonus_asks) == 2)
        await idle(d, s)
        await asyncio.sleep(daemon_module.LATE_CONFIRM + 0.1)
        assert len(s.bonus_asks) == 2 and d._late is None
        await finish(stop, task)
    run(go)


def test_no_late_tree_is_kept_when_the_screen_moved_during_the_read(quick_bonus):
    async def go():
        s = PictureSession()
        s.bonus = BonusRead(LATE_XML, 300.0)
        d = make(s)
        stop, task = await started(d)
        feeder = FrameFeeder(d.hub).start(then=b"A")
        await asyncio.sleep(0.05)
        plain = s.bonus_tree

        async def moves(bundle, budget_ms, grace):
            feeder.then = b"B"
            await asyncio.sleep(0.05)
            return await plain(bundle, budget_ms, grace)
        s.bonus_tree = moves
        await d.run_tool("a", "look", {"screenshot": False})
        await idle(d, s, lambda: bool(s.bonus_asks))
        await idle(d, s)
        await asyncio.sleep(0.05)
        assert s.bonus_asks and d._late is None
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_no_late_tree_is_kept_when_an_action_comes_while_a_frame_after_the_read_is_awaited(quick_bonus):
    async def go():
        s = PictureSession()
        s.bonus = BonusRead(LATE_XML, 300.0)
        d = make(s)
        stop, task = await started(d)
        feeder = [FrameFeeder(d.hub).start(then=b"A")]
        await asyncio.sleep(0.05)
        plain = s.bonus_tree

        async def later():
            await asyncio.sleep(0.05)
            d.control.generation += 1  # (an action, while no frame has come after the read yet)
            feeder[0] = FrameFeeder(d.hub).start(then=b"A")  # (then the same picture again)

        async def bonus_tree(bundle, budget_ms, grace):
            await feeder[0].stop()
            got = await plain(bundle, budget_ms, grace)
            asyncio.get_running_loop().create_task(later())
            return got
        s.bonus_tree = bonus_tree
        await d.run_tool("a", "look", {"screenshot": False})
        await idle(d, s, lambda: bool(s.bonus_asks))
        await idle(d, s)
        await asyncio.sleep(0.1)
        assert s.bonus_asks and d._late is None
        await feeder[0].stop()
        await finish(stop, task)
    run(go)


# ---- H2: a {text} touch reads the picture after the owed settle ----

def test_a_text_touch_on_a_picture_answer_reads_the_text_after_the_owed_settle(quick_bonus):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        d.unsettled = True  # (a settle is owed, as after a `look: false` action)
        seen: list = []
        plain = s.read_text

        async def read_text(level="accurate"):
            seen.append(d.unsettled)
            return await plain(level)
        s.read_text = read_text
        r = await d.run_tool("a", "tap", {"target": {"text": "Groceries"}, "look": False})
        assert r["text"].startswith("Tapped (72, 250).") and seen and not any(seen)
        await finish(stop, task)
    run(go)


def test_a_runs_two_text_steps_each_read_after_the_settle(quick_bonus):
    """Review PF1 scenario B: a `run`'s steps are `look: false`; the second step's text is read only once the first
    step's screen stands."""
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        seen: list = []
        for name in ("read_text", "refresh", "snapshot"):
            plain = getattr(s, name)

            def spy(plain=plain, name=name):
                async def call(*a, **k):
                    seen.append((name, d.unsettled))
                    return await plain(*a, **k)
                return call
            setattr(s, name, spy())
        r = await d.run_tool("a", "run", {"steps": [{"tool": "tap", "target": {"text": "Groceries"}},
                                                    {"tool": "tap", "target": {"text": "Groceries"}}]})
        assert r["text"].startswith("Ran 2 of 2 steps") and seen and not any(unsettled for _, unsettled in seen)
        await finish(stop, task)
    run(go)


# ---- H3: the tools that read for their own use get the tree, as in 2.0.4 ----

def test_explores_read_gets_the_tree_on_an_app_not_known_to_read_fast(quick_bonus):
    """Review PF1 scenario I: explore failed `internal` on every app not known to read fast."""
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        phone = exploretool.DaemonPhone(d, "a", None, SHOP)
        tree = await phone.read()
        assert [e.text for e in tree.items] == ["Groceries"] and s.text_levels == []
        assert s.long_reads == [True]  # (its long read, as in 2.0.4)
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("outer", ["explore", "journey", "drive", "replay", "unlock", "alert"])
def test_a_look_inside_another_tool_reads_the_tree_with_its_long_read(quick_bonus, outer):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        token = daemon_module._OUTER_TOOL.set(outer)
        try:
            r = await d.run_tool("a", "look", {"screenshot": False})
            assert 'e1 button "Groceries"' in r["text"] and s.text_levels == [] and s.long_reads == [True]
            if outer != "alert":
                r = await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "screenshot": False})
                assert r["text"].startswith('Tapped e1 button "Groceries"') and s.text_levels == []
                assert all(s.long_reads)  # (the action's reads too: 2.0.4's)
        finally:
            daemon_module._OUTER_TOOL.reset(token)
        await finish(stop, task)
    run(go)


# ---- H4: which apps count as fast ----

def test_a_new_app_whose_probe_reads_whole_is_answered_as_before(quick_bonus):
    async def go():
        s = PictureSession()
        new(s)
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert r["text"].splitlines()[:3] == ["Screen 400x800 pt @3x · 1 elements", f"App: Shop ({SHOP})",
                                              'e1 button "Groceries" id=groceries @10,100 100x40']
        assert "probe" in s.calls and s.text_levels == [] and s.speed.fast(SHOP)
        s.calls.clear()
        await d.run_tool("a", "look", {"screenshot": False})
        assert "probe" not in s.calls  # (known fast now: the look reads as before)
        await finish(stop, task)
    run(go)


def test_a_new_app_whose_probe_is_cut_is_answered_from_its_picture(quick_bonus):
    async def go():
        s = PictureSession()
        new(s)
        s.probe_tier = "root"
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert r["text"].splitlines()[2] == daemon_module.PICTURE_HEAD and "probe" in s.calls
        # (CodeRabbit, PR #32: as the real session records a 0.7 s probe that was cut: known, no kind kept)
        assert s.speed.known(SHOP) and s.speed.kinds(SHOP) == [] and 'e1 button' not in r["text"]
        view = d.control.client("a")
        # (PF2c: the top band's line isn't proven the app's own on a first look; the next look lists it)
        assert view.ocr == {"o1": LINES[2].center} and view.items == []
        await d.run_tool("a", "look", {"screenshot": False})
        assert view.ocr == {"o1": LINES[1].center, "o2": LINES[2].center} and view.items == []
        await finish(stop, task)
    run(go)


def test_an_actions_answer_on_a_new_app_probes_too(quick_bonus):
    async def go():
        s = PictureSession()
        fast(s)
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        new(s)
        s.probe_tier = "root"
        d.session.app = ("Shop", SHOP)
        r = await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "screenshot": False})
        assert "probe" in s.calls and daemon_module.PICTURE_HEAD in r["text"]
        new(s)
        s.probe_tier = "full"
        # (PF2c: Groceries is o1: the picture answer before showed no text of the top band, none proven the app's own)
        r = await d.run_tool("a", "tap", {"target": {"ref": "o1"}, "screenshot": False})
        assert daemon_module.PICTURE_HEAD not in r["text"] and 'e1 button "Groceries"' in r["text"]
        await finish(stop, task)
    run(go)


def test_the_probe_reads_with_its_short_budget_and_no_long_try(state):
    from test_long_block_screen_203 import _on, _shop
    from test_slow_readable_203 import SHOP as SHOP_S, ShopRunner, Stream, look

    async def go():
        stream = Stream()
        s, runner = _shop(stream, ShopRunner(stream, answers={}))
        _on(stream, b"search")
        token = session_module.READ_CAP.set(daemon_module.PROBE_MS)
        try:
            await look(s, stream)
        finally:
            session_module.READ_CAP.reset(token)
        assert runner.budgets() == [daemon_module.PROBE_MS]  # (no long try, no second read)
        # (PF5, release review M2: the probe's cut at 0.7 s is no CUT; the app is known, so it isn't probed again)
        assert s.speed.kinds(SHOP_S) == [] and s.speed.known(SHOP_S) and not s.speed.fast(SHOP_S)
        assert SHOP_S not in s.budgets._long_misses
        assert SHOP_S not in s.budgets._cut  # (a cut at the probe's budget leaves the app's budget memory alone)
        await look(s, stream)
        assert SHOP_S in s.budgets._cut  # (the same cut read, not a probe, is remembered)
    asyncio.run(go())


def test_a_look_or_an_actions_read_asks_no_long_budget(state):
    from test_long_block_screen_203 import _on, _shop
    from test_slow_readable_203 import ShopRunner, Stream, look

    async def go():
        stream = Stream()
        s, runner = _shop(stream, ShopRunner(stream, answers={}))
        _on(stream, b"search")
        token = session_module.LONG_READS.set(False)
        try:
            await look(s, stream)
        finally:
            session_module.LONG_READS.reset(token)
        assert 8000 not in runner.budgets()
        await look(s, stream)
        assert 8000 in runner.budgets()  # (the same read with LONG_READS left as it is: the long try goes)
    asyncio.run(go())


@pytest.fixture
def state(monkeypatch):
    monkeypatch.setattr(session_module.store, "load_state", lambda: {"runner_id": "runner"})
    monkeypatch.setattr(session_module, "FAST_READ", "1")


def test_a_fast_app_stays_on_tree_answers_after_one_slow_read(quick_bonus):
    """Review PF1 scenario A2."""
    async def go():
        s = PictureSession()
        fast(s)
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        s.speed.note(SHOP, True, 1100.0)
        r = await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "screenshot": False})
        assert daemon_module.PICTURE_HEAD not in r["text"] and s.text_levels == []
        r = await d.run_tool("a", "tap", {"target": {"id": "groceries"}, "screenshot": False})
        assert r["text"].startswith('Tapped e1 button "Groceries"')
        await finish(stop, task)
    run(go)


def test_an_app_known_fast_from_the_saved_record_reads_as_before_from_the_first_look(quick_bonus, tmp_path):
    async def go():
        path = tmp_path / session_module.SPEED_FILE
        before = session_module.AppSpeed(path=path)
        for _ in range(3):
            before.note(SHOP, True, 250.0)
        before.save()
        s = PictureSession()
        s.speed = session_module.AppSpeed(path=path)  # (a new service)
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert 'e1 button "Groceries"' in r["text"] and "probe" not in s.calls and s.text_levels == []
        await finish(stop, task)
    run(go)


def test_the_daemon_writes_the_speed_record_when_it_stops(quick_bonus, tmp_path):
    async def go():
        s = PictureSession()
        s.speed = session_module.AppSpeed(path=tmp_path / "speed.json")
        s.speed.note(SHOP, True, 250.0)
        s.speed.note(SHOP, False, 250.0)  # (within the gap: not written yet)
        d = make(s)
        stop, task = await started(d)
        await finish(stop, task)
        await d.close()
        assert session_module.AppSpeed(path=tmp_path / "speed.json").kinds(SHOP) == ["f", "c"]
    run(go)


# ---- M6, M9, M10, M11, M12 ----

def test_a_look_false_action_ends_the_picture_view(quick_bonus):
    """Review PF1 scenario J: after a picture look, a run's step moved to another screen without an answer; an id on
    that screen is read for as before, not refused with the picture's words."""
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        d._bonus_off[SHOP] = (10 ** 9, daemon_module.BONUS_OFF)
        # (CodeRabbit, PR #32) proven slow (a read at the normal budget was cut): on its picture view an id is not_found
        # without a read, as the control shows; the stopped short reads alone prove nothing of it
        s.speed.note(SHOP, False, 3000.0, normal=True)
        assert s.speed.proven_slow(SHOP)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"id": "groceries"}, "look": False})
        assert e.value.code == "not_found"
        r = await d.run_tool("a", "run", {"steps": [{"tool": "tap", "target": {"x": 72, "y": 250}},
                                                    {"tool": "tap", "target": {"id": "groceries"}}]})
        assert r["text"].startswith("Ran 2 of 2 steps")
        await finish(stop, task)
    run(go)


def test_a_touch_by_o_ref_on_a_moving_picture_screen_is_not_refused_stale(quick_bonus):
    """Review PF1 M9: a picture answer is treated as a cut-short list by the picture guard (_moved_under)."""
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        feeder = FrameFeeder(d.hub).start(then=jpeg(90))
        await asyncio.sleep(0.05)
        await d.run_tool("a", "look", {"screenshot": False})
        view = d.control.client("a")
        feeder.then = jpeg(230)  # (every pixel changes: a playing video)
        await asyncio.sleep(0.05)
        assert d._moved_under(view, 72, 250) is False
        r = await d.run_tool("a", "tap", {"target": {"ref": "o1"}, "look": False})  # (PF2c: Groceries, o1 now)
        assert r["text"].startswith("Tapped (72, 250).")
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_an_action_on_a_picture_view_sends_its_picture_by_default(quick_bonus):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        await d.run_tool("a", "look", {"screenshot": False})  # (PF2c: the second look lists the top, proven the app's)
        s.runner_text = [LINES[1]]
        r = await d.run_tool("a", "tap", {"target": {"ref": "o1"}})
        assert r.get("image") is not None
        r = await d.run_tool("a", "tap", {"target": {"ref": "o1"}, "screenshot": False})
        assert r.get("image") is None
        await finish(stop, task)
    run(go)


def test_picture_first_off_brings_the_long_reads_back(quick_bonus, monkeypatch):
    """Review PF1 M11 (scenario E): TAPWRIGHT_PICTURE_FIRST=0 is 2.0.4."""
    monkeypatch.setattr(daemon_module, "PICTURE_FIRST", False)

    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert 'e1 button "Groceries"' in r["text"] and s.text_levels == []
        await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "screenshot": False})
        assert s.long_reads and all(s.long_reads)
        await finish(stop, task)
    run(go)


def test_a_picture_answer_whose_text_runs_out_of_time_answers_with_the_picture_alone(quick_bonus):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        limits: list = []

        async def read_text(level="accurate"):
            limits.append(session_module.OCR_LIMIT.get())
            raise Unanswered("the runner didn't answer in time")
        s.read_text = read_text
        r = await d.run_tool("a", "look", {"screenshot": False})
        lines = r["text"].splitlines()
        assert lines[2] == daemon_module.PICTURE_SLOW.format(seconds=daemon_module.PICTURE_LIMIT)
        assert limits == [daemon_module.PICTURE_LIMIT] and s.tree_reads() == 0 and s.calls.count("front") == 1
        assert session_module.OCR_LIMIT.get() is None
        await finish(stop, task)
    run(go)


# ---- M8: the short read and the one lane ----

def test_the_short_read_waits_for_every_reason_the_runner_isnt_free(quick_bonus):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        assert d._bonus_idle(SHOP) == ""
        d._calls_now = 1
        assert d._bonus_idle(SHOP) == "a call is running"
        d._calls_now = 0
        d.unsettled = True
        assert d._bonus_idle(SHOP) == "a settle is owed"
        d.unsettled = False
        state = d.state
        d.state = "connecting"
        assert d._bonus_idle(SHOP) == "the phone is connecting"
        d.state = state
        d.stuck = "stuck"
        assert d._bonus_idle(SHOP).startswith("the phone is")
        d.stuck = None
        s._held = lambda: True
        assert d._bonus_idle(SHOP) == "the runner is held"
        s._held = lambda: False
        d.control.paused = True
        assert d._bonus_idle(SHOP) == "paused"
        d.control.paused = False
        d.control._person_at = d.control.clock()
        assert d._bonus_idle(SHOP) == "a person is using the phone"
        d.control._person_at = None
        d._confirms["c1"] = daemon_module.Confirm("c1", "tap", ("x",), d.control.clock() + 30)
        assert d._bonus_idle(SHOP) == "a person is asked to confirm"
        d._confirms.clear()
        d._bonus_off[SHOP] = (10 ** 9, 60.0)
        assert d._bonus_idle(SHOP).startswith("stopped for")
        d._bonus_off.clear()
        s.tw_version = 8
        assert d._bonus_idle(SHOP) == "no budgeted read on this runner"
        s.tw_version = 9
        await finish(stop, task)
    run(go)


def test_a_call_that_comes_during_the_short_read_waits_for_it_within_the_half_second(quick_bonus):
    """The other side of PF1's bound: the call does wait for a read that ends within BONUS_MS (the runner answers one
    request at a time: a request sent sooner would only queue there)."""
    async def go():
        s = PictureSession()
        s.bonus_delay = 0.3
        order: list = []
        plain = s.bonus_tree

        async def bonus_tree(bundle, budget_ms, grace):
            got = await plain(bundle, budget_ms, grace)
            order.append("bonus done")
            return got
        s.bonus_tree = bonus_tree
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        for _ in range(100):  # (until the short read is out; `idle` would wait for its end)
            if s.bonus_running:
                break
            await asyncio.sleep(0.01)
        assert s.bonus_running
        plain_front = s.front_state

        async def front_state():
            order.append("front")
            return await plain_front()
        s.front_state = front_state
        await d.run_tool("a", "look", {"screenshot": False})
        assert order[0] == "bonus done"
        await finish(stop, task)
    run(go)


def test_the_short_read_starts_only_after_its_delay_and_a_new_call_cancels_it(quick_bonus, monkeypatch):
    monkeypatch.setattr(daemon_module, "BONUS_DELAY", 0.25)

    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        await asyncio.sleep(0.05)
        assert s.bonus_asks == []  # (none within the delay)
        fast(s)
        await d.run_tool("a", "look", {"screenshot": False})  # (a call within the delay: its answer wants none)
        await asyncio.sleep(0.4)
        await idle(d, s)
        assert s.bonus_asks == []
        new_s = PictureSession()
        d2 = make(new_s)
        stop2, task2 = await started(d2)
        await d2.run_tool("a", "look", {"screenshot": False})
        await asyncio.sleep(0.4)
        await idle(d2, new_s)
        assert len(new_s.bonus_asks) == 1  # (after the delay, with no call: it goes)
        await finish(stop2, task2)
        await finish(stop, task)
    run(go)


def test_a_whole_but_slow_short_read_stops_them_and_the_stop_is_ten_minutes_at_most(quick_bonus):
    async def go():
        s = PictureSession()
        s.bonus = BonusRead(LATE_XML, 1200.0)
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        await idle(d, s, lambda: SHOP in d._bonus_off)
        assert d._bonus_off[SHOP][1] == daemon_module.BONUS_OFF
        d._bonus_off[SHOP] = (0.0, daemon_module.BONUS_OFF_MAX)
        await d.run_tool("a", "look", {"screenshot": False})
        await idle(d, s, lambda: len(s.bonus_asks) == 2)
        await idle(d, s)
        assert d._bonus_off[SHOP][1] == daemon_module.BONUS_OFF_MAX
        await finish(stop, task)
    run(go)


def test_a_short_read_that_found_another_app_in_front_says_nothing_of_this_ones_speed(quick_bonus):
    async def go():
        s = PictureSession()
        s.bonus = BonusRead(None, 0.0, "another app in front (com.example.other)")
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        await idle(d, s, lambda: bool(s.bonus_asks))
        await idle(d, s)
        assert SHOP not in d._bonus_off
        await finish(stop, task)
    run(go)


# ---- the picture answer's own rules (the reviewer's mutation list) ----

def test_no_picture_answer_when_the_app_in_front_changes_during_the_read(quick_bonus):
    async def go():
        s = PictureSession()
        states = [Front(FRONT_APP, SHOP), Front(FRONT_APP, OTHER)]

        async def front_state():
            s._record("front")
            return states.pop(0) if len(states) > 1 else states[0]
        s.front_state = front_state
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert daemon_module.PICTURE_HEAD not in r["text"] and s.text_levels == ["accurate"] and s.tree_reads() == 1
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("front", [Front(FRONT_APP, SHOP, guessed=True), Front(FRONT_APP, daemon_module.SPRINGBOARD)])
def test_no_picture_answer_of_a_guessed_front_or_of_springboard(quick_bonus, front):
    async def go():
        s = PictureSession()
        s.speed.note(daemon_module.SPRINGBOARD, False, 500.0)
        s.front_now = front
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert daemon_module.PICTURE_HEAD not in r["text"] and s.text_levels == []
        await finish(stop, task)
    run(go)


def test_an_unlock_during_the_picture_read_is_busy(quick_bonus):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        d.unlocked_since = lambda mono: True
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "look", {"screenshot": False})
        assert e.value.code == "busy" and str(e.value) == daemon_module.UNLOCK_BUSY
        await finish(stop, task)
    run(go)


def test_an_actions_reads_have_no_long_budget_where_the_picture_can_answer(quick_bonus):
    async def go():
        s = PictureSession()
        fast(s)
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "screenshot": False})
        assert s.long_reads and not any(s.long_reads)
        await finish(stop, task)
    run(go)


def test_ocr_true_keeps_the_tree_look(quick_bonus):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {"screenshot": False, "ocr": True})
        assert 'e1 button "Groceries"' in r["text"] and daemon_module.PICTURE_HEAD not in r["text"]
        await finish(stop, task)
    run(go)


def test_personal_mode_asks_its_question_first_on_a_picture_view(quick_bonus):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        assert not d._scope_by_read("a", "tap", {"target": {"id": "groceries"}})
        d.control.client("a").picture = None
        d.control.client("a").opened = True
        assert d._scope_by_read("a", "tap", {"target": {"id": "groceries"}})
        await finish(stop, task)
    run(go)


def test_a_touch_that_changed_nothing_keeps_the_picture_answers_o_refs(quick_bonus):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        feeder = FrameFeeder(d.hub).start(then=b"A")
        await asyncio.sleep(0.05)
        await d.run_tool("a", "look", {"screenshot": False})
        await d.run_tool("a", "look", {"screenshot": False})  # (PF2c: the second look lists the top, proven the app's)
        r = await d.run_tool("a", "tap", {"target": {"ref": "o2"}, "screenshot": False})
        view = d.control.client("a")
        assert set(view.ocr) == {"o1", "o2"}, r["text"]
        r = await d.run_tool("a", "tap", {"target": {"ref": "o1"}, "screenshot": False})
        assert r["text"].startswith("Tapped (195, 128).")
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_an_unchanged_answer_teaches_app_speed(state):
    from test_vision_200 import V9Runner, _app
    runner = V9Runner()
    runner.trees = [{"token": "t1", "tree": _app(SHOP, "Shop"), "tier": "full", "truncated": False},
                    {"token": "t1", "unchanged": True}]
    s = session_module.Session(runner)
    asyncio.run(s.refresh())
    asyncio.run(s.refresh())
    assert s.speed.kinds(SHOP) == ["f", "f"]


def test_picture_lines_leave_out_the_status_bar():
    d = make(PictureSession())
    assert d._picture_lines(LINES) == LINES[1:]


# ---- L13, L15, L16 ----

def test_a_fast_apps_look_asks_what_is_in_front_no_more_than_before(quick_bonus):
    async def go():
        s = PictureSession()
        fast(s)
        d = make(s)
        stop, task = await started(d)
        s.calls.clear()
        await d.run_tool("a", "look", {"screenshot": False})
        assert s.calls == ["front", "look", "front"]  # (PF1: front, front, look, front)
        await finish(stop, task)
    run(go)


def test_a_touch_that_changed_nothing_on_a_picture_view_says_its_elements_werent_read(quick_bonus):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        await d.run_tool("a", "look", {"screenshot": False})  # (PF2c: the second look lists the top, proven the app's)
        r = await d.run_tool("a", "tap", {"target": {"x": 300, "y": 600}, "screenshot": False})
        assert daemon_module.HINT_BARE_POINT not in r["text"]
        assert daemon_module.HINT_PICTURE_POINT in r["text"] or "No visible change" in r["text"]
        await finish(stop, task)
    run(go)


def test_brief_cuts_a_picture_answer_of_an_action(quick_bonus):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        many = [ocr.Seen(f"Line {n}", (20.0, 60.0 + 20 * n, 200.0, 16.0), 1.0) for n in range(30)]
        s.runner_text = many
        r = await d.run_tool("a", "tap", {"target": {"x": 300, "y": 700}, "screenshot": False, "brief": True})
        refs = [line for line in r["text"].splitlines() if line.startswith("o")]
        assert len(refs) == 12 and any(line.startswith("…") and "more" in line for line in r["text"].splitlines())
        await finish(stop, task)
    run(go)


def test_a_misread_letter_keeps_the_lines_ref_and_a_new_screen_with_fewer_lines_is_listed_whole(quick_bonus):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        s.runner_text = [ocr.Seen("Search producls", LINES[1].rect, 0.8), LINES[2]]  # one letter read otherwise
        r = await d.run_tool("a", "tap", {"target": {"x": 300, "y": 700}, "screenshot": False})
        assert not any(line.startswith(("+", "-")) for line in r["text"].splitlines()), r["text"]
        s.runner_text = [ocr.Seen("Checkout", (20.0, 300.0, 120.0, 20.0), 1.0)]  # another screen, one line
        r = await d.run_tool("a", "tap", {"target": {"x": 300, "y": 700}, "screenshot": False})
        assert daemon_module.PICTURE_HEAD in r["text"] and 'o1 "Checkout"' in r["text"]
        s.runner_text = []  # every line gone: the screen now shows no text, said as such (not "- o1 …")
        r = await d.run_tool("a", "tap", {"target": {"x": 300, "y": 700}, "screenshot": False})
        assert daemon_module.PICTURE_EMPTY in r["text"].splitlines() and "- o1" not in r["text"]
        await finish(stop, task)
    run(go)


# (2.1.0 round PF2d) each agent call 6 s after the one before, as far as the top's proof by sightings goes (conftest.paced)
pytestmark = pytest.mark.usefixtures("paced")
