"""Tapwright 2.1.0, round PF1: the picture-first look. An app not known to read fast (session.AppSpeed) is answered from
the screen's picture (the phone's Vision text, as o refs) with no tree read in the call; one short tree read may follow
when the runner is idle, and a whole one is kept for the next call while the screen still looks the same."""
import asyncio

import pytest

from fakes import DescribingSession, FrameFeeder, button
from test_daemon import finish, make, started

from tapwright import daemon as daemon_module
from tapwright import ocr
from tapwright import session as session_module
from tapwright import ui
from tapwright.control import Refused
from tapwright.session import AppSpeed, BonusRead, Front, FRONT_APP

SHOP = "com.example.shop"
LINES = [ocr.Seen("12:31", (42.0, 19.0, 75.0, 19.0), 1.0),  # the phone's clock: never listed
         ocr.Seen("Search products", (20.0, 110.0, 350.0, 36.0), 0.9),
         ocr.Seen("Groceries", (24.0, 240.0, 96.0, 20.0), 1.0)]
LATE_XML = ('<AppiumAUT><XCUIElementTypeApplication type="XCUIElementTypeApplication" name="Shop" label="Shop" '
            f'bundleId="{SHOP}" x="0" y="0" width="400" height="800"/></AppiumAUT>')


def run(go):
    asyncio.run(go())


class PictureSession(DescribingSession):
    """A runner with the phone's OCR (route version 9), the front route (Session.front_state), AppSpeed, the short read
    (bonus_tree) and the late tree (preread: the next read takes it instead of the tree). (PF1b) The app starts slow (its
    one kept read was cut), as the picture answer is for; `new(s)` forgets it, `fast(s)` makes it fast. A read under the
    probe's cap (session.READ_CAP) is recorded as "probe", comes back as `probe_tier` and teaches AppSpeed, as the real
    session's does."""

    def __init__(self) -> None:
        super().__init__()
        self.speed = AppSpeed()
        self.speed.note(SHOP, False, 520.0)  # (a slow app: its last read was cut)
        self.app = ("Shop", SHOP)
        self.scale = 3.0
        self.tree = [button("e1", "Groceries", "groceries")]
        self.late_tree = [button("e1", "Groceries", "groceries"), button("e2", "Cart", "cart")]
        self.runner_text = list(LINES)
        self.tw_version = 9
        self.front_now: Front | None = Front(FRONT_APP, SHOP)
        self.preread: str | None = None
        self.bonus = BonusRead(None, 520.0, "cut short (root)")
        self.bonus_delay = 0.0
        self.bonus_asks: list = []
        self.bonus_running = False
        self.probe_tier = "full"
        self.long_reads: list = []  # session.LONG_READS as each tree read went out

    async def front_state(self):
        self._record("front")
        return self.front_now

    def _take(self) -> bool:
        if self.preread is None:
            return False
        self.preread = None
        self._record("late")
        return True

    async def _tree_read(self, read):
        self.long_reads.append(session_module.LONG_READS.get())
        cap = session_module.READ_CAP.get()
        capped = cap is not None
        if capped:
            self._record("probe")
        saved_tree, saved_tier = self.tree, self.tier
        if self._take():
            self.tree = self.late_tree
        if capped:
            self.tier = self.probe_tier
        try:
            got = await read()
        finally:
            self.tree, self.tier = saved_tree, saved_tier
        if capped:
            # (CodeRabbit, PR #32) with its budget, as the real session records it: a probe cut at 0.7 s is no CUT (it
            # makes the app known); only a read that came back is recorded
            self.speed.note(SHOP, self.probe_tier == "full", 300.0, budget_ms=cap)
        return got

    async def look(self, screenshot=True):
        got = await self._tree_read(lambda: DescribingSession.look(self, screenshot))
        self.last_tree = ui.Tree(list(self.items), 0, self.last_alert, self.last_keyboard, app=self.app,
                                 tier=self.last_tier)  # (as the real session's look keeps it)
        return got

    async def snapshot(self, keyboard=False, timeout=None):
        return await self._tree_read(lambda: DescribingSession.snapshot(self, keyboard, timeout))

    async def refresh(self, timeout=None):
        return await self._tree_read(lambda: DescribingSession.refresh(self, timeout))

    async def bonus_tree(self, bundle, budget_ms, grace):
        self.bonus_asks.append((bundle, budget_ms))
        self._record("bonus_tree")
        self.bonus_running = True
        try:
            await asyncio.sleep(self.bonus_delay)
        finally:
            self.bonus_running = False
        return self.bonus

    def tree_reads(self) -> int:
        return sum(1 for c in self.calls if c in ("look", "snapshot", "refresh"))


def fast(s: PictureSession, bundle=SHOP) -> None:
    for _ in range(session_module.FAST_READS):
        s.speed.note(bundle, True, 300.0)


def new(s: PictureSession) -> None:
    """No record of the app: a service's first look of it (PF1b: the probe)."""
    s.speed = AppSpeed()


@pytest.fixture
def quick_bonus(monkeypatch):
    monkeypatch.setattr(daemon_module, "BONUS_DELAY", 0.01)


async def idle(d, s, until=lambda: True, rounds=200):
    for _ in range(rounds):
        await asyncio.sleep(0.01)
        if until() and (d._bonus_task is None or d._bonus_task.done()):
            return


# ---- AppSpeed ----

def test_an_app_is_fast_while_two_of_its_last_three_reads_were_whole_within_a_second():
    """(PF1b, the lead's rule for review PF1 H4; it replaces PF1's "all of the last three") Fast while two of the last
    three reads were whole within 1 s (one of one or two); slow after a cut read, or two slow ones in a row."""
    speed = AppSpeed()
    assert not speed.fast(SHOP) and not speed.known(SHOP)  # never read: unknown (the probe decides), not fast
    speed.note(SHOP, True, 300)
    assert speed.fast(SHOP) and speed.known(SHOP)  # one of one
    speed.note(SHOP, True, 1100)  # one read over 1 s, whole
    assert speed.fast(SHOP)  # (PF1 put the app on picture answers here)
    speed.note(SHOP, True, 300)
    assert speed.fast(SHOP) and speed.kinds(SHOP) == ["f", "s", "f"]
    speed.note(SHOP, True, 1100)
    assert not speed.fast(SHOP)  # [s, f, s]: one fast of the last three
    speed.note(SHOP, True, 1200)
    assert not speed.fast(SHOP)  # two slow in a row
    speed.note(SHOP, True, 200)
    speed.note(SHOP, True, 200)
    assert speed.fast(SHOP)  # [s, f, f]
    speed.note(SHOP, False, 100)  # cut short, however quickly
    assert not speed.fast(SHOP) and speed.row(SHOP) == [True, True, False]
    speed.note(SHOP, True, 200)
    assert speed.fast(SHOP)  # [f, c, f]: the last read whole and fast, two of three
    slow = AppSpeed()
    slow.note(SHOP, True, 1300)
    assert not slow.fast(SHOP)  # one read, slow: not fast
    slow.note(SHOP, True, 300)
    assert slow.fast(SHOP)  # [s, f]


def test_the_speed_record_is_kept_across_restarts_with_bundle_ids_and_kinds_only(tmp_path):
    """(PF1b, H4 option 4) A small JSON file under the tool's home, written at most every few seconds and when the
    service stops; a new service reads it, so Settings is not a new app after every start."""
    clock = [100.0]
    path = tmp_path / "home" / session_module.SPEED_FILE
    speed = AppSpeed(path=path, clock=lambda: clock[0])
    speed.note(SHOP, True, 300)  # (the first note writes)
    import json
    assert json.loads(path.read_text(encoding="utf-8")) == {"version": 1, "apps": {SHOP: "f"}}
    clock[0] += 1.0
    speed.note(SHOP, False, 300)
    speed.note("com.example.other", True, 1500)
    assert json.loads(path.read_text(encoding="utf-8"))["apps"] == {SHOP: "f"}  # (within SPEED_SAVE_GAP: not yet)
    clock[0] += session_module.SPEED_SAVE_GAP
    speed.note(SHOP, True, 300)
    assert json.loads(path.read_text(encoding="utf-8"))["apps"] == {SHOP: "fcf", "com.example.other": "s"}
    speed.note(SHOP, True, 300)
    speed.save()  # (the service stops: what is left is written)
    again = AppSpeed(path=path)
    assert again.kinds(SHOP) == ["c", "f", "f"] and again.fast(SHOP) and not again.fast("com.example.other")
    path.write_text("not json", encoding="utf-8")
    assert not AppSpeed(path=path).known(SHOP)  # (unreadable: every app unknown, nothing raised)
    real = session_module.Session(object())
    assert real.speed.path == session_module.store.HOME / session_module.SPEED_FILE


# ---- the look's order ----

def test_a_fast_app_is_looked_at_as_before(quick_bonus):
    async def go():
        s = PictureSession()
        fast(s)
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert r["text"].splitlines()[:2] == ["Screen 400x800 pt @3x · 1 elements", f"App: Shop ({SHOP})"]
        assert 'e1 button "Groceries"' in r["text"] and s.text_levels == [] and "look" in s.calls
        await idle(d, s)
        assert s.bonus_asks == []  # (no picture answer: nothing wanted)
        await finish(stop, task)
    run(go)


def test_a_slow_app_is_answered_from_its_picture_with_no_tree_read_in_the_call(quick_bonus):
    async def go():
        s = PictureSession()
        s.speed.note(SHOP, False, 1500)
        d = make(s)
        stop, task = await started(d)
        before = s.tree_reads()
        began = asyncio.get_running_loop().time()
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert asyncio.get_running_loop().time() - began < 1.0
        assert s.tree_reads() == before and "bonus_tree" not in s.calls  # nothing of the tree asked in the call
        lines = r["text"].splitlines()
        # (2.1.0 round PF2c, the lead's rule) the first look shows no text of the top band: none is proven the app's own
        assert lines[:4] == ["Screen 400x800 pt @3x · 1 texts in the picture", f"App: Shop ({SHOP})",
                             daemon_module.PICTURE_HEAD, 'o1 "Groceries" @24,240 96x20']
        assert daemon_module.VEIL_UNPROVEN in r["text"] and "Search products" not in r["text"]
        assert "Elements: none" not in r["text"] and "within the time given" not in r["text"]
        assert s.text_levels == ["accurate"] and s.calls.count("front") == 2  # front, text, front
        r = await d.run_tool("a", "look", {"screenshot": False})  # (the same line at the same place: the app's)
        lines = r["text"].splitlines()
        assert lines[:3] == ["Screen 400x800 pt @3x · 2 texts in the picture", f"App: Shop ({SHOP})",
                             daemon_module.PICTURE_HEAD]
        assert lines[3:5] == ['o1 "Search products" @20,110 350x36', 'o2 "Groceries" @24,240 96x20']  # (not the clock)
        assert daemon_module.VEIL_UNPROVEN not in r["text"] and s.tree_reads() == before
        view = d.control.client("a")
        assert view.ocr == {"o1": LINES[1].center, "o2": LINES[2].center}
        await finish(stop, task)
    run(go)


def test_a_slow_app_with_no_text_on_screen_says_so(quick_bonus):
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0]]  # only the phone's clock
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert daemon_module.PICTURE_EMPTY in r["text"].splitlines() and "Elements: none" not in r["text"]
        assert s.tree_reads() == 0
        await finish(stop, task)
    run(go)


def test_no_picture_answer_when_the_front_route_cant_name_the_app_or_it_changes(quick_bonus):
    async def go():
        s = PictureSession()
        s.front_now = Front(session_module.FRONT_OVER, SHOP)  # something of the system over the app
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert 'e1 button "Groceries"' in r["text"] and s.text_levels == []  # the tree, as before
        await finish(stop, task)
    run(go)


def test_look_elements_all_reads_the_tree_with_the_long_budget_allowed(quick_bonus):
    async def go():
        s = PictureSession()
        seen: list = []
        plain = s.look

        async def look(screenshot=True):
            seen.append(session_module.LONG_READS.get())
            return await plain(screenshot)
        s.look = look
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {"screenshot": False, "elements": "all"})
        assert 'e1 button "Groceries"' in r["text"] and s.text_levels == [] and seen == [True]
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "look", {"elements": "some"})
        assert e.value.code == "bad_params"
        fast(s)
        await d.run_tool("a", "look", {"screenshot": False})
        assert seen == [True, False]  # a plain look of a fast app: no 8 s long read
        await finish(stop, task)
    run(go)


# ---- the short read after the answer, and the late tree ----

def test_a_whole_late_read_is_used_by_the_next_call_while_the_picture_matches(quick_bonus):
    async def go():
        s = PictureSession()
        s.bonus = BonusRead(LATE_XML, 300.0)
        d = make(s)
        stop, task = await started(d)
        # (2.1.3) a frame every 20 ms, as a stream's: 4 ms apart, frames fell on one instant of Windows Python 3.10's
        # monotonic clock (15.6 ms steps), their gap measured 0, and the screen was never proven the same
        feeder = FrameFeeder(d.hub, every=0.02).start(then=b"A")
        await asyncio.sleep(0.05)
        await d.run_tool("a", "look", {"screenshot": False})
        await idle(d, s, lambda: d._late is not None)
        assert s.bonus_asks == [(SHOP, daemon_module.BONUS_MS)] and d._late is not None
        assert s.speed.row(SHOP) == [False]  # (as it started: the fake's bonus_tree doesn't note; the real one does)
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert "late" in s.calls and 'e2 button "Cart"' in r["text"]  # the late tree, no read asked
        assert "Note: elements read" in r["text"] and s.text_levels == ["accurate"]
        # an id the picture answer couldn't know is found in the late tree while the screen still looks the same
        await d.run_tool("a", "look", {"screenshot": False})  # (the late tree again: still alike)
        assert s.calls.count("late") == 2
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_a_late_read_is_ignored_once_the_picture_changed(quick_bonus):
    async def go():
        s = PictureSession()
        s.bonus = BonusRead(LATE_XML, 300.0)
        d = make(s)
        stop, task = await started(d)
        # (2.1.3) a frame every 20 ms, as a stream's: 4 ms apart, frames fell on one instant of Windows Python 3.10's
        # monotonic clock (15.6 ms steps), their gap measured 0, and the screen was never proven the same
        feeder = FrameFeeder(d.hub, every=0.02).start(then=b"A")
        await asyncio.sleep(0.05)
        await d.run_tool("a", "look", {"screenshot": False})
        await idle(d, s, lambda: d._late is not None)
        assert d._late is not None
        feeder.then = b"B"  # another screen now
        await asyncio.sleep(0.05)
        r = await d.run_tool("a", "look", {"screenshot": False})
        assert "late" not in s.calls and r["text"].splitlines()[2] == daemon_module.PICTURE_HEAD
        assert d._late is None
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_a_cut_short_read_stops_short_reads_of_that_app_for_a_minute(quick_bonus):
    async def go():
        s = PictureSession()  # its bonus read comes back cut
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        await idle(d, s, lambda: SHOP in d._bonus_off)
        until, span = d._bonus_off[SHOP]
        assert span == daemon_module.BONUS_OFF and len(s.bonus_asks) == 1
        await d.run_tool("a", "look", {"screenshot": False})
        await idle(d, s)
        assert len(s.bonus_asks) == 1  # none within the minute
        d._bonus_off[SHOP] = (0.0, span)  # the minute has passed
        await d.run_tool("a", "look", {"screenshot": False})
        await idle(d, s, lambda: len(s.bonus_asks) == 2)
        assert len(s.bonus_asks) == 2 and d._bonus_off[SHOP][1] == 2 * daemon_module.BONUS_OFF  # (doubled)
        await finish(stop, task)
    run(go)


def test_a_call_that_comes_during_the_short_read_waits_half_a_second_at_most(quick_bonus):
    async def go():
        s = PictureSession()
        s.bonus_delay = 3.0  # the runner keeps the read past its budget
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        await idle(d, s, lambda: s.bonus_running, rounds=100)
        assert s.bonus_running
        loop = asyncio.get_running_loop()
        began = loop.time()
        await d.run_tool("a", "look", {"screenshot": False})
        waited = loop.time() - began
        assert waited < daemon_module.BONUS_MS / 1000 + 0.3  # the read's 500 ms at most, then the call goes on
        d._bonus_task.cancel()
        await asyncio.gather(d._bonus_task, return_exceptions=True)
        await finish(stop, task)
    run(go)


def test_no_short_read_during_a_run_or_while_a_settle_is_owed(quick_bonus):
    async def go():
        s = PictureSession()
        s.bonus = BonusRead(LATE_XML, 300.0)  # (whole: no pause of the short reads after the first)
        d = make(s)
        stop, task = await started(d)
        asked_during: list = []
        plain = s.bonus_tree
        loop = asyncio.get_running_loop()

        async def bonus_tree(bundle, budget_ms, grace):
            asked_during.append((d._calls_now, loop.time()))
            return await plain(bundle, budget_ms, grace)
        s.bonus_tree = bonus_tree
        await d.run_tool("a", "look", {"screenshot": False})
        await idle(d, s, lambda: bool(asked_during))
        asked_during.clear()
        await d.run_tool("a", "run", {"steps": [{"tool": "tap", "target": {"x": 72, "y": 250}},
                                                {"tool": "wait", "seconds": 0.3},
                                                {"tool": "tap", "target": {"x": 72, "y": 250}}]})
        ended = loop.time()
        await idle(d, s)
        # the tap's answer wanted a short read; it would have gone out during the wait step if the run's steps were
        # separate calls. None went out while the run ran. (PF1b: the run's answer now settles its last step before its
        # picture is read, H2, so a short read may follow the run; only after it returned)
        assert d._bonus_want is None and all(n == 0 and at >= ended for n, at in asked_during)
        d.unsettled = True  # a `look: false` action's settle is owed
        d._bonus_want = (SHOP, 0.0)
        assert d._bonus_idle(SHOP) == "a settle is owed"
        d.unsettled = False
        await finish(stop, task)
    run(go)


# ---- targets on a picture answer ----

def test_an_id_on_a_picture_answer_of_an_app_proven_slow_is_not_found_with_words_for_o_refs(quick_bonus):
    """(PF1b, H4 option 3; PF2b, review PF2 P1) not_found from the picture only when the app is proven slow: its last tree
    read at the normal budget was cut. A cut 0.5 s short read proves nothing: one read is made, as in 2.0.4."""
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        await idle(d, s, lambda: SHOP in d._bonus_off)  # (the fake's short read comes back cut: stopped)
        assert not s.speed.proven_slow(SHOP)  # (a short read, cut: no proof)
        before = s.tree_reads()
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"id": "cart"}})
        assert e.value.code == "not_found" and daemon_module.NOT_FOUND_PICTURE not in str(e.value)
        assert s.tree_reads() > before  # (the tree was read for it, as in 2.0.4)
        await d.run_tool("a", "look", {"screenshot": False})
        s.speed.note(SHOP, False, 1000.0, normal=True)  # (a read at the normal budget, cut: proven slow)
        assert s.speed.proven_slow(SHOP)
        before = s.tree_reads()
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"id": "cart"}})
        assert e.value.code == "not_found" and daemon_module.NOT_FOUND_PICTURE in str(e.value)
        assert s.tree_reads() == before
        s.speed.note(SHOP, True, 1500.0)  # (a whole read since, of any budget: the proof ends)
        assert not s.speed.proven_slow(SHOP)
        await finish(stop, task)
    run(go)


def test_proven_slow_lasts_a_while_then_one_id_is_read_again():
    """(PF2b, review PF2 P1) the proof of a cut normal-budget read stands SLOW_PROVEN_FOR seconds."""
    now = [100.0]
    speed = AppSpeed(clock=lambda: now[0])
    speed.note(SHOP, False, 900.0)  # (the probe's or a short read: not the normal budget)
    assert not speed.proven_slow(SHOP)
    speed.note(SHOP, False, 900.0, normal=True)
    assert speed.proven_slow(SHOP)
    now[0] += session_module.SLOW_PROVEN_FOR - 1
    assert speed.proven_slow(SHOP)
    now[0] += 2
    assert not speed.proven_slow(SHOP)


def test_an_id_on_a_picture_answer_of_an_app_not_proven_slow_reads_the_tree_once_as_before(quick_bonus):
    """(PF1b, H4 option 3; review PF1 scenario A2) an id or a label on a picture answer of an app whose short reads aren't
    stopped makes one read in the call, as in 2.0.4: an id the picture couldn't know is found."""
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})  # (no idle gap: no short read went out, none stopped)
        before = s.tree_reads()
        r = await d.run_tool("a", "tap", {"target": {"id": "groceries"}, "screenshot": False})
        assert r["text"].startswith('Tapped e1 button "Groceries"') and s.tree_reads() > before
        assert s.calls.count("refresh") == 1  # (one read for the target)
        await d.run_tool("a", "look", {"screenshot": False})  # (the action's answer came from the picture again)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "type_text", {"target": {"label": "Nothing like it"}, "text": "x"})
        assert e.value.code == "not_found" and "o ref" not in str(e.value)  # (a read was made: the usual words)
        await finish(stop, task)
    run(go)


def test_an_id_on_a_picture_answer_with_a_late_read_is_found_in_it(quick_bonus):
    async def go():
        s = PictureSession()
        s.bonus = BonusRead(LATE_XML, 300.0)
        d = make(s)
        stop, task = await started(d)
        # (2.1.3) a frame every 20 ms, as a stream's: 4 ms apart, frames fell on one instant of Windows Python 3.10's
        # monotonic clock (15.6 ms steps), their gap measured 0, and the screen was never proven the same
        feeder = FrameFeeder(d.hub, every=0.02).start(then=b"A")
        await asyncio.sleep(0.05)
        await d.run_tool("a", "look", {"screenshot": False})
        await idle(d, s, lambda: d._late is not None)
        r = await d.run_tool("a", "tap", {"target": {"id": "cart"}, "look": False})
        assert r["text"].startswith('Tapped e2 button "Cart"') and "late" in s.calls
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_a_text_on_a_picture_answer_is_found_in_the_picture_with_no_tree_read(quick_bonus):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        before = s.tree_reads()
        r = await d.run_tool("a", "tap", {"target": {"text": "Groceries"}, "look": False})
        assert r["text"].startswith("Tapped (72, 250).") and s.tree_reads() == before
        await finish(stop, task)
    run(go)


# ---- an action's answer on a slow app ----

def test_an_action_on_a_slow_app_answers_what_changed_in_the_picture(quick_bonus):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        await d.run_tool("a", "look", {"screenshot": False})  # (PF2c: the second look lists the top, proven the app's)
        s.runner_text = [LINES[1], ocr.Seen("Groceries", (26.0, 243.0, 96.0, 20.0), 1.0),  # moved 3 pt: the same
                         ocr.Seen("Added to cart", (20.0, 600.0, 200.0, 20.0), 1.0)]
        before = s.tree_reads()
        r = await d.run_tool("a", "tap", {"target": {"ref": "o2"}, "screenshot": False})
        lines = r["text"].splitlines()
        # (the o ref's check before the touch reads the picture again: the line 3 pt lower is where it is touched)
        assert lines[0].startswith("Tapped (74, 253).") and s.tree_reads() == before
        assert '+ o3 "Added to cart" @20,600 200x20' in lines and not any(line.startswith("-") for line in lines)
        assert "Elements: none" not in r["text"] and any(line.startswith("Settled in") for line in lines)
        view = d.control.client("a")
        assert set(view.ocr) == {"o1", "o2", "o3"}  # the refs carry on, the new line has the next one
        s.runner_text = [LINES[1]]
        r = await d.run_tool("a", "tap", {"target": {"ref": "o1"}, "screenshot": False})
        assert '- o2 "Groceries"' in r["text"] and '- o3 "Added to cart"' in r["text"]
        await finish(stop, task)
    run(go)


def test_an_action_on_a_fast_app_reads_its_tree_as_before(quick_bonus):
    async def go():
        s = PictureSession()
        fast(s)
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        r = await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "screenshot": False})
        assert r["text"].startswith('Tapped e1 button "Groceries"') and s.text_levels == []
        await finish(stop, task)
    run(go)


# ---- the session's short read ----

def test_the_sessions_short_read_keeps_nothing_a_calls_read_keeps():
    from test_vision_200 import V9Runner, _app
    runner = V9Runner()
    runner.trees = [{"token": "t9", "tree": _app(SHOP, "Shop", [{"t": "Button", "n": "cart", "l": "Cart",
                                                                  "r": [0, 0, 10, 10]}]),
                     "tier": "full", "truncated": False}]
    s = session_module.Session(runner)
    s.sid, s.tw_version = "S", 11
    fronts = [(SHOP, 1)]

    async def front_app():
        return fronts[0]
    s.front_app = front_app
    s.last_tier, s.last_compact = "root", ("old", "<old/>")
    got = asyncio.run(s.bonus_tree(SHOP, 500, 1.0))
    assert got.source is not None and "cart" in got.source and got.took_ms >= 0
    assert (s.last_tier, s.last_compact) == ("root", ("old", "<old/>"))  # nothing of a call's read changed
    assert s.speed.row(SHOP) == [True]
    assert runner.paths("/wda/tw/tree") == ["/wda/tw/tree?budget=500&path=direct&attrs=lean"]
    runner.trees = [{"token": "t9", "tree": _app(SHOP, "Shop"), "tier": "root", "truncated": True}]
    got = asyncio.run(s.bonus_tree(SHOP, 500, 1.0))
    # (PF5, release review M2: a cut at the 0.5 s budget is no CUT: it says nothing of the 1 s rule)
    assert got.source is None and "cut short" in got.why and s.speed.row(SHOP) == [True]
    # (PF1b, review PF1 M8) the front first: another app in front (or none named) is never read
    fronts[0] = ("com.example.other", 2)
    got = asyncio.run(s.bonus_tree(SHOP, 500, 1.0))
    assert got.source is None and "another app in front" in got.why and len(runner.paths("/wda/tw/tree")) == 2
    fronts[0] = None
    assert asyncio.run(s.bonus_tree(SHOP, 500, 1.0)).why.startswith("another app in front")
    assert len(runner.paths("/wda/tw/tree")) == 2 and s.speed.row(SHOP) == [True]
    # a root that names no app is not taken for the one asked about
    fronts[0] = (SHOP, 1)
    runner.trees = [{"token": "t9", "tree": _app("", "Shop"), "tier": "full", "truncated": False}]
    got = asyncio.run(s.bonus_tree(SHOP, 500, 1.0))
    assert got.source is None and "no app named" in got.why
    # another app's tree (a banner's) is dropped and teaches nothing
    runner.trees = [{"token": "t9", "tree": _app("com.example.other", "Other"), "tier": "full", "truncated": False}]
    got = asyncio.run(s.bonus_tree(SHOP, 500, 1.0))
    assert got.source is None and "another app's tree" in got.why and s.speed.row(SHOP) == [True]
    assert s.speed.row("com.example.other") == []
    s.sid = None
    assert asyncio.run(s.bonus_tree(SHOP, 500, 1.0)).why == "no session"  # (never starts one)


def test_a_preread_is_taken_once_instead_of_the_tree():
    from test_vision_200 import V9Runner
    runner = V9Runner()
    s = session_module.Session(runner)
    s.preread = LATE_XML
    assert asyncio.run(s._source()) == LATE_XML and s.preread is None and s.last_tier == "full"
    assert runner.paths("/wda/tw/tree") == []


def test_a_budgeted_read_teaches_app_speed(monkeypatch):
    from test_vision_200 import V9Runner, _app
    monkeypatch.setattr(session_module.store, "load_state", lambda: {"runner_id": "runner"})
    monkeypatch.setattr(session_module, "FAST_READ", "1")
    runner = V9Runner()
    runner.trees = [{"token": "t1", "tree": _app(SHOP, "Shop"), "tier": "full", "truncated": False}]
    s = session_module.Session(runner)
    for _ in range(3):
        asyncio.run(s.refresh())
        s.last_compact = None  # (a whole read each time, not "unchanged")
    assert s.speed.fast(SHOP)


def test_ocr_false_reads_the_tree_and_personal_mode_wants_no_read_of_an_app_it_wasnt_given(quick_bonus):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {"screenshot": False, "ocr": False})
        assert 'e1 button "Groceries"' in r["text"] and s.text_levels == []  # never the picture's text
        token = daemon_module._GIVEN.set({"com.example.other": "Other"})
        try:
            d._want_bonus(SHOP)
            assert d._bonus_want is None
            d._want_bonus("com.example.other")
            assert d._bonus_want is not None and d._bonus_want[0] == "com.example.other"
        finally:
            daemon_module._GIVEN.reset(token)
        await finish(stop, task)
    run(go)


# (2.1.0 round PF2d) each agent call 6 s after the one before, as far as the top's proof by sightings goes (conftest.paced)
pytestmark = pytest.mark.usefixtures("paced")
