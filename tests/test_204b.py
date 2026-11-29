"""Tapwright 2.0.4, part 2: the 2.0.3 last review's Lows (L1-L3) and a fitness app's drivers' findings on 2.0.3 (3a-3c),
one test (or more) per fix."""
import asyncio

import pytest

from fakes import button
from test_daemon import finish, make, started
from test_touch_other_app_203 import CHAT, SHOP, refused, run, unread

from tapwright import session as session_module
from tapwright import ui
from tapwright.device import ConnectionLost
from tapwright.session import Refused


# ---- L3: a successful open_url / open_app whose in-turn front read fails ----

def _opening(d, s):
    async def open_url(url):  # (the link opens Chat)
        s.app, s.front, s.in_front = CHAT, (CHAT[1], 9), [CHAT[1]]
        return f"opened {url}"
    s.open_url = open_url


@pytest.mark.parametrize("failure", ["busy", "lost"])
def test_l3_open_url_whose_front_read_fails_answers_its_success_with_a_note(failure):
    async def go():
        s = unread()
        s.app_names.update({SHOP[1]: SHOP[0], CHAT[1]: CHAT[0]})
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        _opening(d, s)
        lost: list[object] = []
        real_lost = d.lost
        d.lost = lambda reason: (lost.append(reason), real_lost(reason))[1]

        async def fails():
            if failure == "busy":
                raise Refused("busy", "a person used the phone before delivery; look again before acting")
            raise ConnectionLost("the line dropped")
        d._front_state_now = fails
        r = await d.run_tool("a", "open_url", {"url": "chat://thread/1", "look": False})
        why = "busy" if failure == "busy" else "the connection dropped"
        assert f"the link was opened, but what is in front couldn't be read right after it ({why})" in r["text"]
        assert "Don't open it again" in r["text"]
        view = d.control.client("a")
        assert view.seen_front == session_module.Front(session_module.FRONT_UNKNOWN)
        assert d._meant_app(view) is None  # (no comparison with the app the agent left)
        assert bool(lost) == (failure == "lost")  # (a dropped line still goes to the supervisor)
        await finish(stop, task)
    run(go)


def test_l3_a_touch_after_it_is_refused_until_a_look():
    async def go():
        s = unread()
        s.app_names.update({SHOP[1]: SHOP[0], CHAT[1]: CHAT[0]})
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        _opening(d, s)
        real = d._front_state_now

        async def fails():
            raise Refused("busy", "a person used the phone before delivery; look again before acting")
        d._front_state_now = fails
        await d.run_tool("a", "open_url", {"url": "chat://thread/1", "look": False})
        d._front_state_now = real
        e = await refused(d, "tap", {"target": {"x": 200, "y": 400}, "look": False})
        assert e.code == "not_actionable" and s.sent == []  # (unknown: nothing touched until the agent looks)
        await finish(stop, task)
    run(go)


# ---- L1: a whole-screen view of another process (an in-app browser, a sign-in sheet) ----

from test_banner_hit_203 import _looked  # noqa: E402
from test_round_h_203 import other  # noqa: E402
from test_touch_other_app_203 import banner_down, quick_banner  # noqa: E402,F401 (fixture)

BROWSER = "com.apple.SafariViewService"


_DONE_HIT = ui.Hit("Button", "", "Done", (20, 70, 60, 30), BROWSER)


def _browser_over(s):
    # (2.0.4 part 3, H1) the browser's Done is in the view it draws (the tree's hosted mark), as an in-app browser's is
    s.tree, s.tier = [button("e1", "Done", rect=(20, 70, 60, 30), placed="moved", raw_rect=(20, 70, 60, 30))], "full"
    s.hit = lambda x, y: other(BROWSER, (0, 0, 430, 932), "XCUIElementTypeOther")
    s.hit_answer = _DONE_HIT  # (the hosted element's own proof, Daemon._hosted_proof: the runner names it at its point)


def test_l1_the_refusal_names_the_process_and_an_element_of_the_look_after_it_goes():
    async def go():
        s = unread()
        _browser_over(s)
        d, stop, task = await _looked(s)
        e = await refused(d, "tap", {"target": {"ref": "e1"}, "look": False})
        assert e.code == "not_actionable" and BROWSER in str(e) and "look again" in str(e) and s.sent == []
        await d.run_tool("a", "look", {"screenshot": False})  # (made with the browser in front: it read its view)
        await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "look": False})
        assert s.sent == [("tap", (50, 85))]
        await finish(stop, task)
    run(go)


def test_l1_a_look_made_before_any_refusal_or_another_sheet_is_still_covered():
    async def go():
        s = unread()
        _browser_over(s)
        d, stop, task = await _looked(s)
        await d.run_tool("a", "look", {"screenshot": False})  # (no refusal named the sheet: the list may be the app's)
        e = await refused(d, "tap", {"target": {"ref": "e1"}, "look": False})
        assert e.code == "not_actionable" and BROWSER in str(e) and s.sent == []
        await d.run_tool("a", "look", {"screenshot": False})
        s.hit = lambda x, y: other("com.example.other", (0, 0, 430, 932), "XCUIElementTypeOther")
        e = await refused(d, "tap", {"target": {"ref": "e1"}, "look": False})  # (another process's sheet now)
        assert e.code == "not_actionable" and "com.example.other" in str(e) and s.sent == []
        await finish(stop, task)
    run(go)


def test_l1_a_point_on_the_sheet_is_still_refused_after_a_look():
    async def go():
        s = unread()
        _browser_over(s)
        d, stop, task = await _looked(s)
        await refused(d, "tap", {"target": {"ref": "e1"}, "look": False})
        await d.run_tool("a", "look", {"screenshot": False})
        e = await refused(d, "tap", {"target": {"x": 50, "y": 85}, "look": False})
        assert e.code == "not_actionable" and BROWSER in str(e) and s.sent == []
        await finish(stop, task)
    run(go)


def test_l1_the_sheet_read_is_forgotten_once_an_answer_shows_another_app():
    async def go():
        s = unread()
        _browser_over(s)
        d, stop, task = await _looked(s)
        await refused(d, "tap", {"target": {"ref": "e1"}, "look": False})
        await d.run_tool("a", "look", {"screenshot": False})
        view = d.control.client("a")
        assert view.sheet_read == (BROWSER, SHOP[1])
        s.app, s.front, s.in_front = CHAT, (CHAT[1], 9), [CHAT[1]]
        await d.run_tool("a", "look", {"screenshot": False})
        assert view.sheet_read is None
        await finish(stop, task)
    run(go)


# ---- 2.0.4 part 3, H1: only the sheet's own element goes through it ----

def _browser_over_shop(s):
    """An in-app browser over a shopping app: the look lists the browser's Done (hosted) and the app's cart icon its bar
    hides (XCTest lists both), at the top right where the browser has its own control."""
    s.tree, s.tier = [button("e1", "Done", rect=(20, 70, 60, 30), placed="moved", raw_rect=(20, 70, 60, 30)),
                      button("e2", "Cart", rect=(370, 70, 44, 44))], "full"
    s.hit = lambda x, y: other(BROWSER, (0, 0, 430, 932), "XCUIElementTypeOther")
    s.hit_answer = _DONE_HIT


def test_h1_the_hidden_app_element_is_refused_and_the_browsers_own_goes():
    async def go():
        s = unread()
        _browser_over_shop(s)
        d, stop, task = await _looked(s)
        e = await refused(d, "tap", {"target": {"ref": "e2"}, "look": False})
        assert e.code == "not_actionable" and BROWSER in str(e) and s.sent == []
        await d.run_tool("a", "look", {"screenshot": False})  # (made with the browser in front)
        e = await refused(d, "tap", {"target": {"ref": "e2"}, "look": False})  # (the cart icon under the browser's bar)
        assert e.code == "not_actionable" and BROWSER in str(e) and s.sent == []
        await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "look": False})  # (the browser's own control)
        assert s.sent == [("tap", (50, 85))]
        await finish(stop, task)
    run(go)


def test_h1_the_sheets_own_is_placed_or_has_the_hit_tests_frame():
    s = session_module.Session.__new__(session_module.Session)
    s.sheet_frame = (0.0, 0.0, 430.0, 932.0)
    rules = session_module.TouchRules
    assert s._sheets_own(rules(None, True, placed=True, aimed=(370, 70, 44, 44)))
    assert s._sheets_own(rules(None, True, aimed=(0, 0, 430, 932)))  # (its frame is the hit test's answer)
    assert not s._sheets_own(rules(None, True, aimed=(370, 70, 44, 44)))  # (an app element the sheet hides)
    assert not s._sheets_own(rules(None, True))  # (no frame known: not proven)
    s.sheet_frame = None
    assert not s._sheets_own(rules(None, True, aimed=(0, 0, 430, 932)))


def test_h1_once_the_app_answers_a_hit_a_later_sheet_of_the_same_process_is_refused_again():
    async def go():
        s = unread()
        _browser_over(s)
        d, stop, task = await _looked(s)
        await refused(d, "tap", {"target": {"ref": "e1"}, "look": False})
        await d.run_tool("a", "look", {"screenshot": False})
        view = d.control.client("a")
        assert view.sheet_read == (BROWSER, SHOP[1])
        s.hit = lambda x, y: {"t": "XCUIElementTypeOther", "r": [0, 0, 10, 10], "b": SHOP[1], "identity": "verified"}
        await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "look": False})  # (the sheet went: the app answers)
        assert len(s.sent) == 1
        s.hit = lambda x, y: other(BROWSER, (0, 0, 430, 932), "XCUIElementTypeOther")  # (a later sheet, same process)
        e = await refused(d, "tap", {"target": {"ref": "e1"}, "look": False})
        assert e.code == "not_actionable" and BROWSER in str(e) and len(s.sent) == 1
        assert view.sheet_read is None
        await finish(stop, task)
    run(go)


# ---- L2: an app element below the top zone after a banner the look saw over the app ----

def test_l2_an_element_of_the_apps_own_list_goes_once_the_banner_has_gone():
    async def go():
        s = unread()
        s.tree, s.tier = [button("e1", "Save", rect=(100, 600, 200, 44))], "full"
        banner_down(s)  # (a banner that stays: the look is recorded with the system over Shop, its list Shop's own)
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        assert d.control.client("a").seen_front == session_module.Front(session_module.FRONT_OVER, SHOP[1])
        s.front, s.in_front = (SHOP[1], 7), [SHOP[1]]  # (the banner went; Shop alone)
        await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "look": False})
        assert s.sent == [("tap", (200, 622))]
        await finish(stop, task)
    run(go)


def test_l2_an_element_of_a_springboard_read_is_still_stale():
    from tapwright.daemon import SPRINGBOARD

    async def go():
        s = unread()
        s.tree, s.tier = [button("e1", "Focus", rect=(100, 600, 200, 44))], "full"
        banner_down(s)
        s.app = ("SpringBoard", SPRINGBOARD)  # (Control Center: the read's root is SpringBoard's)
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        s.app, s.front, s.in_front = SHOP, (SHOP[1], 7), [SHOP[1]]
        e = await refused(d, "tap", {"target": {"ref": "e1"}, "look": False, "force": True})
        assert e.code == "stale" and s.sent == []
        await finish(stop, task)
    run(go)


# ---- 3c: WebDriverAgent's raw stale element reference during type_text ----

STALE = ('WebDriverAgent: stale element reference: The previously found element ""What always bugged me" TextView" is '
         "not present in the current view anymore. Make sure the application UI has the expected state.")


@pytest.mark.parametrize("where", ["/clear", "/wda/keys"])
def test_3c_a_stale_element_while_typing_is_stale_in_words(monkeypatch, where):
    from test_hotfix_178 import _post_field, _thread_phone
    from test_session import Recorder

    from tapwright import ui
    from tapwright.device import DeviceError
    from tapwright.session import Session
    monkeypatch.setattr(session_module.store, "load_state", lambda: {"runner_id": "runner"})
    monkeypatch.setattr(session_module, "FOCUS_POLL", 0.01)
    phone = Recorder()
    _thread_phone(phone, [(56, 485)])
    phone.fail[where] = DeviceError(STALE)
    s = Session(phone)
    s.items = [_post_field()]
    with pytest.raises(Refused) as e:
        asyncio.run(s.type_text("Second post", replace=True, target=ui.Target(ref="e26")))
    said = str(e.value)
    assert e.value.code == "stale" and "WebDriverAgent" not in said and "redrawn by the app" in said
    if where == "/clear":
        assert said.endswith("Nothing was typed.")
        assert not any(p.endswith("/wda/keys") for _, p, _ in phone.requests)
    else:
        assert "may have gone out" in said and "Nothing was typed" not in said


def test_3c_another_runner_error_while_typing_is_left_as_it_is(monkeypatch):
    from test_hotfix_178 import _post_field, _thread_phone
    from test_session import Recorder

    from tapwright import ui
    from tapwright.device import DeviceError
    from tapwright.session import Session
    monkeypatch.setattr(session_module.store, "load_state", lambda: {"runner_id": "runner"})
    monkeypatch.setattr(session_module, "FOCUS_POLL", 0.01)
    phone = Recorder()
    _thread_phone(phone, [(56, 485)])
    phone.fail["/wda/keys"] = DeviceError("WebDriverAgent: unknown error: the keyboard is not visible")
    s = Session(phone)
    s.items = [_post_field()]
    with pytest.raises(DeviceError):
        asyncio.run(s.type_text("Second post", replace=True, target=ui.Target(ref="e26")))


# ---- 3a: an element touch right after the screen changed waits for the picture around its target ----

def _picture(shade, band=None):
    """A grey picture the fake phone's size (400 by 800); `band`: (top, bottom, shade) of a strip drawn across it (a
    button moving in)."""
    import io

    from PIL import Image, ImageDraw
    im = Image.new("L", (400, 800), shade)
    if band is not None:
        ImageDraw.Draw(im).rectangle((0, band[0], 399, band[1]), fill=band[2])
    out = io.BytesIO()
    im.save(out, "JPEG")
    return out.getvalue()


DONE_RECT = (100, 600, 200, 44)


def _steady_daemon():
    from fakes import DescribingSession
    s = DescribingSession()
    s.tree = [button("e1", "Done", rect=DONE_RECT)]
    d = make(s)
    d.settle_expect = 0.5  # (the test daemon's is 0: an element touch's 1.5 s, as on the phone, shorter)
    return d, s


def test_3a_a_target_that_stood_still_is_steady_at_once():
    async def go():
        d, _ = _steady_daemon()
        for _ in range(4):
            d.hub.publish(_picture(200))
            await asyncio.sleep(0.06)
        began = asyncio.get_running_loop().time()
        assert await d._target_steady(DONE_RECT) is True
        assert asyncio.get_running_loop().time() - began < 0.05
    asyncio.run(go())


def test_3a_a_target_that_moves_in_is_waited_for_until_it_stands():
    async def go():
        d, _ = _steady_daemon()
        d.hub.publish(_picture(200))
        await asyncio.sleep(0.2)

        async def moving_in():  # (the button slides up into place, then stands)
            for top in (650, 630, 615, 605, 600):
                d.hub.publish(_picture(200, (top, top + 44, 40)))
                await asyncio.sleep(0.05)
            for _ in range(10):
                d.hub.publish(_picture(200, (600, 644, 40)))
                await asyncio.sleep(0.04)
        mover = asyncio.create_task(moving_in())
        await asyncio.sleep(0.06)
        loop = asyncio.get_running_loop()
        began = loop.time()
        assert await d._target_steady(DONE_RECT) is True
        waited = loop.time() - began
        assert 0.15 <= waited <= 0.5  # (it waited for the slide to end and the span after it)
        await mover
    asyncio.run(go())


def test_3a_a_target_still_moving_at_the_bound_is_said_and_frames_that_cant_tell_claim_nothing():
    async def go():
        d, _ = _steady_daemon()
        stop = asyncio.Event()

        async def blinking():
            shade = 0
            while not stop.is_set():
                shade = 255 - shade
                d.hub.publish(_picture(200, (600, 644, shade)))
                await asyncio.sleep(0.04)
        blink = asyncio.create_task(blinking())
        await asyncio.sleep(0.25)
        loop = asyncio.get_running_loop()
        began = loop.time()
        assert await d._target_steady(DONE_RECT) is False
        assert 0.45 <= loop.time() - began <= 0.8
        stop.set()
        await blink
        d.hub.publish(b"\xff\xd8not a picture")
        assert await d._target_steady(DONE_RECT) is None
    asyncio.run(go())


def test_3a_an_element_tap_waits_for_its_target_before_the_touch_and_a_moving_one_that_changed_nothing_says_so():
    from tapwright import daemon as daemon_module

    async def go():
        d, s = _steady_daemon()
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        order: list[str] = []

        async def steady(rect):
            order.append(f"steady {rect}")
            return False  # (still moving at the bound)
        d._target_steady = steady
        real_tap = s.tap

        async def tap(target, hold_ms=60):
            order.append("tap")
            return await real_tap(target, hold_ms)
        s.tap = tap

        async def settle(*a, **k):
            return daemon_module.Settled(0.2, False, False, True)  # (nothing changed)
        d._settle = settle
        r = await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "screenshot": False})
        assert order == [f"steady {DONE_RECT}", "tap"]
        assert daemon_module.NOTE_MOVING.format(touch="tap") in r["text"]
        await finish(stop, task)
    run(go)


def test_3a_a_point_tap_doesnt_wait():
    async def go():
        d, s = _steady_daemon()
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        asked: list[object] = []

        async def steady(rect):
            asked.append(rect)
            return True
        d._target_steady = steady
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 300}, "look": False})
        assert asked == []
        await finish(stop, task)
    run(go)


# ---- 3b: a change that shows after the 1.5 s is reported, not "No visible change" ----

def test_3b_a_change_after_the_wait_is_compared_once_more_and_reported():
    from tapwright import changes
    from tapwright import daemon as daemon_module

    async def go():
        d, s = _steady_daemon()
        d.hub.publish(_picture(200))
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})

        async def settle(*a, **k):  # (the 1.5 s passed with the picture as it was)
            async def checkmark():
                await asyncio.sleep(0.1)
                s.tree = [button("e1", "Done", rect=DONE_RECT, selected=True)]
                d.hub.publish(_picture(200, (600, 644, 40)))
            asyncio.create_task(checkmark())
            return daemon_module.Settled(1.5, False, False, True)
        d._settle = settle
        r = await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "screenshot": False})
        assert changes.NO_CHANGE not in r["text"] and "selected" in r["text"]
        await finish(stop, task)
    run(go)


def test_3b_a_screen_still_as_it_was_is_no_visible_change():
    from tapwright import changes
    from tapwright import daemon as daemon_module

    async def go():
        d, s = _steady_daemon()
        d.hub.publish(_picture(200))
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})

        async def settle(*a, **k):
            d.hub.publish(_picture(200))
            return daemon_module.Settled(1.5, False, False, True)
        d._settle = settle
        r = await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "screenshot": False})
        assert changes.NO_CHANGE in r["text"]
        await finish(stop, task)
    run(go)


# ---- CodeRabbit, PR #31: after the wait for a moving target, the touch goes where a read after it has the target ----

def _moving_then(d, s, moved_to=None):
    """The wait saw the target move (still moving at the bound); meanwhile the button went to `moved_to` (None: it stayed)."""
    async def steady(rect):
        if moved_to is not None:
            s.tree = [button("e1", "Done", rect=moved_to)]
        return False
    d._target_steady = steady


@pytest.mark.parametrize("moved_to", [None, (100, 300, 200, 44)])
def test_a_target_that_moved_during_the_wait_is_read_again_and_never_touched_where_it_was(moved_to):
    async def go():
        d, s = _steady_daemon()
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        _moving_then(d, s, moved_to)
        s.calls.clear()
        if moved_to is None:
            await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "look": False})
            assert s.tap_points == [(200.0, 622.0)]  # (the read after the wait has it where it was aimed)
        else:
            with pytest.raises(Refused) as e:
                await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "look": False})
            assert e.value.code == "stale" and "moved while the touch waited" in str(e.value)
            assert s.tap_points == []  # (never at the old centre, 200,622)
        assert "refresh" in s.calls  # (read again after the wait)
        await finish(stop, task)
    run(go)


def test_a_target_that_moved_after_the_list_was_read_and_settled_before_the_wait_is_read_again():
    """(CodeRabbit, PR #31 follow-up) The button moved after the look's read and stood still again before the touch's
    wait began: the wait says still at once, but the picture there is unlike the one the list was read on. Read again;
    the touch never goes to the old centre."""
    async def go():
        d, s = _steady_daemon()
        d.hub.publish(_picture(200))
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        d.hub.publish(_picture(200, band=(560, 700, 30)))  # (the button's place drawn over: it moved)
        s.tree = [button("e1", "Done", rect=(100, 300, 200, 44))]

        async def steady(rect):
            return True  # (still at once: it had settled before the wait)
        d._target_steady = steady
        s.calls.clear()
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "look": False})
        assert e.value.code == "stale" and s.tap_points == [] and "refresh" in s.calls
        await finish(stop, task)
    run(go)


def test_a_target_steady_at_once_is_not_read_again():
    async def go():
        d, s = _steady_daemon()
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})

        async def steady(rect):
            return True  # (no new frame came: it stood at once)
        d._target_steady = steady
        s.calls.clear()
        await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "look": False})
        assert s.tap_points == [(200.0, 622.0)] and "refresh" not in s.calls
        await finish(stop, task)
    run(go)
