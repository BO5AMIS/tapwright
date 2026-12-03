"""Tapwright 2.1.1, round 2: findings from a practice run on a shopping app (2026-12-03, 2.1.0, picture answers)."""
import asyncio

import pytest

from test_daemon import finish, make, started
from test_long_block_screen_203 import PAGE, _on, _shop
import test_picture_first_210
import test_session
import test_slow_readable_203
from test_picture_first_210 import PictureSession
from test_slow_readable_203 import CUT, SHOP, WHOLE, ShopRunner, Stream, look

from tapwright import session as session_module
from tapwright import ui as ui_module
from tapwright.control import Refused
from tapwright.device import DeviceError
from tapwright.session import Session

# (the fixtures the tests below use, from the files whose harnesses they share)
quick_bonus, state, phone = test_picture_first_210.quick_bonus, test_slow_readable_203.state, test_session.phone


def run(go):
    return asyncio.run(go())


async def full_look(s, stream, **kw):
    """A read made for `look {"elements": "all"}`: (the tree, what the session said of its one long read)."""
    said: list = []
    token = session_module.FULL_READ.set(said)
    try:
        return await look(s, stream, **kw), said
    finally:
        session_module.FULL_READ.reset(token)


# ---- item 1: an explicit elements:all gets the long budget once, whatever the plan ----

def test_elements_all_gets_the_long_read_on_a_screen_blocked_after_a_cut_long_read(state):
    # (the phone: a look 10 s after a long read was cut on the same screen got 3 s and "Elements: none"; the same
    # screen read whole a few seconds later)
    async def go():
        stream = Stream()
        s, runner = _shop(stream, ShopRunner(stream, answers={}))
        _on(stream, PAGE)
        await look(s, stream)
        assert runner.budgets() == [3000, 8000] and s.budgets.block_state(SHOP) == "same"
        stream.now[0] += 10.0
        runner.answers = {3000: CUT, 8000: WHOLE}
        tree, said = await full_look(s, stream)
        assert runner.budgets()[2:] == [8000] and tree.tier == "full" and said == ["whole"]
        assert not s.budgets.blocked(SHOP)  # (a whole long read lifts the block, as any)
        assert s.budgets.slow(SHOP)  # (whole in 4.1 s, past the normal budget: slow but readable, as a long try's read)
    run(go)


def test_elements_all_gets_one_long_read_only_and_says_when_even_that_was_cut(state):
    async def go():
        stream = Stream()
        s, runner = _shop(stream, ShopRunner(stream, answers={}))
        _on(stream, PAGE)
        await look(s, stream)
        stream.now[0] += 10.0
        tree, said = await full_look(s, stream)
        assert runner.budgets()[2:] == [8000] and tree.tier == "root" and said == ["cut"]  # (no 3 s read after it)
    run(go)


def test_elements_all_gets_the_long_read_on_a_moving_screen_and_inside_the_short_budgets_memory(state):
    # (a cut read leaves the app on the short budget for a minute, and a read within 8 s of it is left unasked: an
    # explicit elements:all got "Elements: none" with no read at all)
    async def go():
        stream = Stream()
        s, runner = _shop(stream, ShopRunner(stream, answers={}))
        _on(stream, PAGE)
        stream.after = b"B"  # (the picture changes across each read: no long try)
        await look(s, stream, moving=True)
        assert runner.budgets() == [3000]
        stream.now[0] += 2.0
        runner.answers = {8000: WHOLE}
        tree, said = await full_look(s, stream, moving=True)
        assert runner.budgets()[1:] == [8000] and tree.tier == "full" and said == ["whole"]
    run(go)


def test_a_quick_app_whose_full_read_came_back_within_the_normal_budget_is_not_marked_slow(state, monkeypatch):
    # (elements:all's read goes out with the long budget for any app: a whole answer in 0.4 s proves no slowness, and
    # the app's later reads (audit, wait_for) must not be planned with 8 s for it)
    monkeypatch.setitem(test_slow_readable_203.TOOK, 8000, 0.4)
    async def go():
        stream = Stream()
        s, runner = _shop(stream, ShopRunner(stream, answers={8000: WHOLE}))
        _on(stream, PAGE)
        tree, said = await full_look(s, stream)
        assert runner.budgets() == [8000] and tree.tier == "full" and said == ["whole"]
        assert not s.budgets.slow(SHOP) and not s.budgets.blocked(SHOP)
    run(go)


def test_a_plain_look_after_an_elements_all_look_reads_as_before(state):
    async def go():
        stream = Stream()
        s, runner = _shop(stream, ShopRunner(stream, answers={}))
        _on(stream, PAGE)
        await look(s, stream)
        stream.now[0] += 10.0
        await full_look(s, stream)
        stream.now[0] += 10.0
        await look(s, stream)  # the same page, its block renewed by the cut full read: no 8 s read
        assert 8000 not in runner.budgets()[3:]
    run(go)


def test_elements_all_with_too_little_time_for_a_long_read_reads_as_before(state):
    async def go():
        stream = Stream()
        s, runner = _shop(stream, ShopRunner(stream, answers={}))
        _on(stream, PAGE)
        _, said = await full_look(s, stream, timeout=5.0)
        assert 8000 not in runner.budgets() and said == []
    run(go)


def test_the_look_says_plainly_when_even_the_full_read_was_cut(quick_bonus):
    async def go():
        s = PictureSession()
        s.tier = "root"
        plain = s.look

        async def cut_look(screenshot=True):
            said = session_module.FULL_READ.get()
            if said is not None:
                said.append("cut")
            return await plain(screenshot)
        s.look = cut_look
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {"screenshot": False, "elements": "all"})
        assert "Elements: none" in r["text"]
        assert ("Note: this screen didn't answer even the longest read (8 s) look gives: the app was busy. Look again in "
                "a few seconds") in r["text"]
        await finish(stop, task)
    run(go)


def test_a_plain_look_has_no_full_read_and_no_such_note(quick_bonus):
    async def go():
        s = PictureSession()
        s.tier = "root"
        seen: list = []
        plain = s.look

        async def watched(screenshot=True):
            seen.append(session_module.FULL_READ.get())
            return await plain(screenshot)
        s.look = watched
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {"screenshot": False, "ocr": False})
        assert all(x is None for x in seen) and "longest read" not in r["text"]
        await finish(stop, task)
    run(go)


# ---- item 3: a focusing tap on a busy app is not refused on one slow answer ----

def _slow_focus(phone, answers, slow):
    """element/active: each answer in turn ("" for none: WebDriverAgent's error), each taking `slow` seconds."""
    from test_session import NO_FOCUS, FIELD_RECT
    asked = []
    original = phone.http

    async def http(method, path, payload=None, timeout=30.0):
        if path.endswith("/element/active"):
            asked.append(1)
            await asyncio.sleep(slow)
            if not answers[min(len(asked), len(answers)) - 1]:
                raise DeviceError(NO_FOCUS)
            return {"value": {"ELEMENT": "f0"}}
        if path.endswith("/element/f0/rect"):
            x, y, w, h = FIELD_RECT
            return {"value": {"x": x, "y": y, "width": w, "height": h}}
        return await original(method, path, payload, timeout)
    phone.http = http
    return asked


def test_a_focus_question_that_answers_late_is_asked_again_before_typing_is_refused(phone, monkeypatch):
    # (the phone, a shopping app's search field: the focusing tap went out, WebDriverAgent's "who has the focus" took
    # 3.4 s and said nobody, and type_text answered "didn't take focus" after that one question; 10 s later the field
    # had the focus)
    from test_session import FIELD, _keyboard_after
    monkeypatch.setattr(session_module, "FOCUS_POLL", 0.01)
    monkeypatch.setattr(session_module, "FOCUS_WAIT", 0.1)
    _keyboard_after(phone, 10 ** 9)
    asked = _slow_focus(phone, ["", "f0"], slow=0.3)  # (one question takes longer than the whole wait)
    s = Session(phone)
    s.items = list(FIELD)
    assert asyncio.run(s.type_text("hi", target=ui_module.Target(ref="e1"))) == "typed 2 characters"
    assert len(asked) == 2 and phone.requests[-1][1].endswith("/wda/keys")


def test_focus_that_never_comes_on_a_slow_phone_is_refused_after_one_more_question(phone, monkeypatch):
    from test_session import FIELD
    monkeypatch.setattr(session_module, "FOCUS_POLL", 0.01)
    monkeypatch.setattr(session_module, "FOCUS_WAIT", 0.1)
    asked = _slow_focus(phone, [""], slow=0.3)
    s = Session(phone)
    s.items = list(FIELD)
    with pytest.raises(Refused) as e:
        asyncio.run(s.type_text("hi", target=ui_module.Target(ref="e1")))
    assert str(e.value) == "no_action: e1 input \"Email\" @10,10 200x40 didn't take focus."
    assert len(asked) == 2 and not any(r[1].endswith("/wda/keys") for r in phone.requests)
