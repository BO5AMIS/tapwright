"""(2.0.4, phone 2026-11-28, item 1) `back` took the screen's own back button from its own whole read only, and swiped from
the left edge when that read was cut, although the agent's last answer had the button. Now, in order: its own whole read;
the agent's last answer's elements while that answer is still the screen; a back control in the picture's text. A
right-to-left screen has it in the top right corner and goes back from its right edge. A swipe that left the picture as it
was says so."""
import pytest
from fakes import FrameFeeder, button
from test_daemon import finish, looked, make, run, started

from tapwright import ocr, ui
from tapwright import session as session_module
from tapwright.errors import Refused

UPRIGHT = (430.0, 932.0)
SEARCH = [button("e1", "icBrutalBack", "searchResultBackButton", rect=(16, 59, 40, 40)),
          button("e2", "Shoes", "result-1", rect=(16, 200, 398, 120))]


@pytest.fixture(autouse=True)
def no_pc_ocr(monkeypatch):
    monkeypatch.setattr(ocr, "reader", None)
    monkeypatch.setattr(ocr, "available", lambda: False)


async def cut_product_page(d, items=SEARCH):
    """The agent looked at `items`; the screen then reads cut short and `back`'s own read lists nothing."""
    d.session.screen = UPRIGHT
    await looked(d, items)
    d.session.tier = "shallow"
    d.session.tree = []
    d.session.front_items = []


def test_back_takes_the_button_from_the_agents_last_answer_when_its_own_read_is_cut():
    async def go():
        d = make()
        stop, task = await started(d)
        d.hub.publish(b"A")
        feeder = FrameFeeder(d.hub).start(then=b"B").change_on_touch(d.session, b"C")
        await cut_product_page(d)
        r = await d.run_tool("a", "back", {"look": False})
        assert r["text"].startswith('Tapped the screen\'s back button: e1 button "icBrutalBack"')
        assert d.session.tap_points == [(36.0, 79.0)] and "swipe" not in d.session.calls
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_back_doesnt_take_an_old_lists_button_when_someone_acted_since():
    async def go():
        d = make()
        stop, task = await started(d)
        d.hub.publish(b"A")
        feeder = FrameFeeder(d.hub).start(then=b"B").change_on_touch(d.session, b"C")
        await cut_product_page(d)
        d.control.client("a").moved = True  # an action that returned no list ran since: the list may be another screen
        r = await d.run_tool("a", "back", {"look": False})
        assert d.session.tap_points == [] and "swipe" in d.session.calls and r["text"].startswith("Swiped from the left edge.")
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_back_doesnt_take_the_agents_button_when_another_app_is_in_front():
    async def go():
        d = make()
        stop, task = await started(d)
        d.hub.publish(b"A")
        feeder = FrameFeeder(d.hub).start(then=b"B").change_on_touch(d.session, b"C")
        await cut_product_page(d)
        d.control.client("a").seen_front = session_module.Front(session_module.FRONT_APP, "com.example.shop")

        async def front_state():
            return session_module.Front(session_module.FRONT_APP, "com.example.other")
        d.session.front_state = front_state
        await d.run_tool("a", "back", {"look": False})
        assert d.session.tap_points == [] and "swipe" in d.session.calls
        await feeder.stop()
        await finish(stop, task)
    run(go)


def seen(text, rect):
    return ocr.Seen(text, rect, 1.0)


def picture_session_back(d, lines):
    d.session.runner_text = lines


@pytest.mark.parametrize("word", ["Back", "< Back", "‹ Back", "رجوع", "<"])
def test_back_finds_a_back_control_in_the_pictures_text_when_no_list_has_one(word):
    async def go():
        d = make()
        stop, task = await started(d)
        d.hub.publish(b"A")
        feeder = FrameFeeder(d.hub).start(then=b"B").change_on_touch(d.session, b"C")
        d.session.screen = UPRIGHT
        d.session.tier, d.session.tree = "shallow", []
        picture_session_back(d, [seen(word, (16, 60, 60, 24)), seen("Shoes", (16, 200, 80, 20))])
        await d.run_tool("a", "look", {"screenshot": False})  # (2.1.0 round PF2c: the look proves the top's text the app's own)
        r = await d.run_tool("a", "back", {"look": False})
        assert r["text"].startswith("Tapped the screen's back control, read from its picture:")
        assert d.session.tap_points == [(46.0, 72.0)] and "swipe" not in d.session.calls
        await feeder.stop()
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("lines", [
    [ocr.Seen("Back", (16, 20, 60, 24), 1.0)],  # in the status bar: the phone's own link to the app before
    [ocr.Seen("Back", (16, 60, 60, 24), 1.0), ocr.Seen("<", (20, 100, 10, 14), 1.0)],  # two: nothing is guessed
    [ocr.Seen("Back", (16, 400, 60, 24), 1.0)],  # not in the top corner
    [ocr.Seen("Back", (300, 60, 60, 24), 1.0)],  # the top right corner of a left-to-right screen
    [ocr.Seen("Back to top", (16, 60, 90, 24), 1.0)],  # says something else too
])
def test_back_swipes_when_the_picture_shows_no_one_back_control(lines):
    async def go():
        d = make()
        stop, task = await started(d)
        d.hub.publish(b"A")
        feeder = FrameFeeder(d.hub).start(then=b"B").change_on_touch(d.session, b"C")
        d.session.screen = UPRIGHT
        d.session.tier, d.session.tree = "shallow", []
        picture_session_back(d, lines)
        r = await d.run_tool("a", "back", {"look": False})
        assert d.session.tap_points == [] and "swipe" in d.session.calls and r["text"].startswith("Swiped from the left edge.")
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_back_in_a_right_to_left_screen_taps_the_top_right_control_and_swipes_from_the_right_edge():
    """(Part 3, review H2: the lead's rule) the right edge only on layout evidence: back controls in the top right corner.
    Arabic words alone are no evidence: the swipe starts at the left edge, as 2.0.3."""
    async def go():
        d = make()
        stop, task = await started(d)
        d.hub.publish(b"A")
        feeder = FrameFeeder(d.hub).start(then=b"B").change_on_touch(d.session, b"C")
        d.session.screen = UPRIGHT
        # the control by its picture: top right
        d.session.tier, d.session.tree = "shallow", []
        picture_session_back(d, [seen("رجوع", (360, 60, 54, 24)), seen("حذاء رياضي", (300, 200, 100, 20))])
        await d.run_tool("a", "look", {"screenshot": False})  # (2.1.0 round PF2c: the look proves the top's text the app's own)
        r = await d.run_tool("a", "back", {"look": False})
        assert d.session.tap_points == [(387.0, 72.0)] and r["text"].startswith("Tapped the screen's back control")
        # two back controls in the top right (none taken: not one), so the layout is right to left: the right edge
        d.session.tap_points.clear()
        d.session.calls.clear()
        picture_session_back(d, [seen("رجوع", (360, 60, 54, 24)), seen(">", (400, 100, 12, 20)),
                                 seen("حذاء رياضي", (300, 200, 100, 20))])
        await feeder.stop()  # (CodeRabbit, PR #32: the first producer stops before the next starts, as below)
        feeder.start(then=b"D").change_on_touch(d.session, b"E")
        r = await d.run_tool("a", "back", {"look": False})
        assert d.session.tap_points == [] and "swipe" in d.session.calls and d.session.last_point[0] > UPRIGHT[0] - 10
        assert r["text"].startswith("Swiped from the right edge.")
        # nothing in either corner, the words Arabic: no evidence, the left edge
        await feeder.stop()
        d.session.calls.clear()
        picture_session_back(d, [seen("حذاء رياضي", (300, 200, 100, 20)), seen("وصف المنتج", (16, 300, 200, 20))])
        feeder.start(then=b"F").change_on_touch(d.session, b"G")
        r = await d.run_tool("a", "back", {"look": False})
        assert "swipe" in d.session.calls and d.session.last_point[0] < UPRIGHT[0] / 2
        assert r["text"].startswith("Swiped from the left edge.")
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_own_back_is_found_by_its_corner_not_by_the_screens_words():
    """(Part 3, review H2: the lead's rule; the 2.0.4 test said a left "Back" next to Arabic words was no back control)"""
    right = button("e1", "رجوع", "back_button", rect=(374, 59, 40, 40))
    left = button("e2", "Back", "nav-back", rect=(16, 59, 40, 40))
    words = ui.Element("e3", "text", "نتائج البحث", "", "", (100, 60, 200, 30))
    more = ui.Element("e4", "text", "حذاء رياضي أسود مقاس ٤٢", "", "", (16, 200, 398, 30))
    assert ui.own_back([right, words], UPRIGHT) is right  # a right-to-left layout's, top right
    assert ui.own_back([left, words, more], UPRIGHT) is left  # an English layout with Arabic content: top left
    assert ui.own_back([right, left], UPRIGHT) is None  # one in each corner: nothing is guessed
    assert ui.own_back([right, left], UPRIGHT, rtl=False) is left
    assert ui.own_back([right, left], UPRIGHT, rtl=True) is right
    assert ui.back_side([left, words, more], UPRIGHT) is False and ui.back_side([right, words], UPRIGHT) is True
    assert ui.back_side([right, left], UPRIGHT) is None and ui.back_side([words, more], UPRIGHT) is None


def test_back_on_an_english_list_with_arabic_content_taps_the_left_control_never_a_right_swipe():
    """(Part 3, review H2) an English-layout shopping app's results with Arabic product names: the top-left back button
    is tapped (2.0.4 swiped from the right edge: on a list, a row's trailing swipe, which may delete it)."""
    async def go():
        d = make()
        stop, task = await started(d)
        d.hub.publish(b"A")
        feeder = FrameFeeder(d.hub).start(then=b"B").change_on_touch(d.session, b"C")
        items = [button("e1", "icBrutalBack", "searchResultBackButton", rect=(16, 59, 40, 40)),
                 button("e2", "حذاء رياضي أسود", "result-1", rect=(16, 200, 398, 120)),
                 button("e3", "حقيبة ظهر جلدية كبيرة", "result-2", rect=(16, 330, 398, 120))]
        d.session.screen = UPRIGHT
        await looked(d, items)
        r = await d.run_tool("a", "back", {"look": False})
        assert r["text"].startswith("Tapped the screen's back button: e1 button \"icBrutalBack\"")
        assert d.session.tap_points == [(36.0, 79.0)] and "swipe" not in d.session.calls
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_picture_back_takes_a_chevron_pointing_to_its_corners_edge_only():
    """(Part 3, review L2) a lone ">" in the top left (a next or expand control) or "<" in the top right isn't back."""
    for text in ("<", "‹", "« Back", "← Back", "Back"):
        assert ui.picture_back(text) and not (text != "Back" and ui.picture_back(text, right=True))
    for text in (">", "›", "»", "→", "Back >", "رجوع >"):
        assert not ui.picture_back(text) and ui.picture_back(text, right=True)
    assert ui.picture_back("رجوع") and ui.picture_back("رجوع", right=True)


@pytest.mark.parametrize("look", [False, True])
def test_a_swipe_that_left_the_picture_as_it_was_says_the_screen_didnt_change(look):
    """The edge swipe made the picture move and come back; on a cut read the tree can't say, the picture does."""
    async def go():
        d = make(settle_first_frame=0.2)
        stop, task = await started(d)
        d.hub.publish(b"A")
        feeder = FrameFeeder(d.hub)
        swipe = d.session.swipe

        async def swipe_and_move(*args, **kwargs):
            out = await swipe(*args, **kwargs)
            feeder.start(frames=[b"B", b"C"], then=b"A")  # moves, then back to the original picture
            return out
        d.session.swipe = swipe_and_move
        d.session.tier, d.session.tree = "shallow", []
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "back", {"look": look})
        assert e.value.code == "not_actionable" and str(e.value).startswith("no_action: the screen didn't change after back")
        await feeder.stop()
        await finish(stop, task)
    run(go)


# (2.1.0 round PF2d) each agent call 6 s after the one before, as far as the top's proof by sightings goes (conftest.paced)
pytestmark = pytest.mark.usefixtures("paced")


@pytest.mark.parametrize("band, taps", [((40, 100, 0), False), ((600, 700, 0), True)])
def test_back_doesnt_take_the_agents_button_when_the_picture_changed_there_since_the_read(band, taps):
    """(CodeRabbit, PR #31) within LIVE_AGE of the agent's read, a fresh frame that changed around the corner control (the
    app put another one there) keeps the saved control from being tapped, as a touch by point is; a change elsewhere
    doesn't."""
    from test_204b import _picture

    async def go():
        d = make()
        stop, task = await started(d)
        d.hub.publish(_picture(200))
        await cut_product_page(d)
        d.hub.publish(_picture(200, band))  # (fresh: no wait)
        r = await d.run_tool("a", "back", {"look": False})
        if taps:
            assert d.session.tap_points == [(36.0, 79.0)] and r["text"].startswith("Tapped the screen's back button")
        else:
            assert d.session.tap_points == [] and "swipe" in d.session.calls
        await finish(stop, task)
    run(go)
