"""Tapwright 2.2.0, the Reach Update: `back` closes a sheet by its X.

A shopping app's product page shown as a sheet has a round X at its top left (36, 105), and `back`'s edge swipe didn't
close it (phone 2026-12-03). The order now: the app's back button, then the sheet's close control (an X, Close or
Dismiss in a top corner; Done only in a known sheet's top bar), then the edge swipe, then the sheet's grabber pulled
down. Never an X in the middle of the screen, a search field's clear button, an alert's or a system layer's."""
import dataclasses

import pytest
from fakes import FrameFeeder, button
from test_daemon import finish, looked, make, run, started

from tapwright import ocr, ui
from tapwright.ceiling import Ceiling
from tapwright.errors import Refused

UPRIGHT = (430.0, 932.0)
# (each call comes as an agent's would, seconds apart: the picture's top lines a look showed are proven by the next call)
pytestmark = pytest.mark.usefixtures("paced")


def _b(ref, label="", ident="", rect=(16, 85, 40, 40), **fields):
    return ui.Element(ref, "button", label, ident, "", rect, actions=("tap",), type="Button", **fields)


X = _b("e1", "", "closeButton")  # the product sheet's round X: centre (36, 105)
PRODUCT = [X, button("e2", "Add to cart", "add-to-cart", rect=(16, 800, 398, 50)),
           button("e3", "Fresh bread", "title", rect=(16, 300, 300, 30))]


@pytest.fixture(autouse=True)
def no_pc_ocr(monkeypatch):
    monkeypatch.setattr(ocr, "reader", None)
    monkeypatch.setattr(ocr, "available", lambda: False)


# ---- what counts as a sheet's close control ----

SHEET = (0.0, 400.0, 430.0, 532.0)  # a half sheet's frame


@pytest.mark.parametrize("label, ident", [("", "closeButton"), ("Close", ""), ("X", ""), ("✕", ""), ("", "ic_close"),
                                          ("", "btnDismiss"), ("Dismiss", ""), ("", "sheet_close"), ("", "modalDismiss"),
                                          ("", "dismissButton"), ("close", "productSheetClose"), ("إغلاق", ""),
                                          ("Schließen", ""), ("Fermer", "")])
def test_a_close_control_in_a_top_corner_is_found(label, ident):
    found = _b("e1", label, ident)
    assert ui.sheet_close([found], UPRIGHT) is found
    # (round 2, M2) with no sheet known, the top left corner only (the top right one is a promo's or a banner's)
    right = _b("e1", label, ident, rect=(374, 85, 40, 40))
    assert ui.sheet_close([right], UPRIGHT) is None
    in_sheet = _b("e1", label, ident, rect=(374, 412, 40, 40))  # a known sheet's own top right corner
    assert ui.sheet_close([in_sheet], UPRIGHT, SHEET) is in_sheet


@pytest.mark.parametrize("label, ident", [("", "tabClose"), ("Close account", ""), ("", "closeAccountButton"),
                                          ("Done", ""), ("Cancel", ""), ("Clear text", ""), ("", "max"), ("Back", ""),
                                          # (round 2, M2) an allow-list: an id's whole last word is close or dismiss
                                          ("", "icX"), ("", "x_button"), ("", "bannerClose"), ("", "promo_close"),
                                          ("", "chip-close"), ("", "filterChipClose"), ("", "tag_x"),
                                          ("", "videoPlayerClose"), ("", "trashX"), ("", "deleteX"), ("", "removeX"),
                                          ("", "clearButton"), ("", "tab_close"), ("", "banner_dismiss"),
                                          ("Close", "bannerClose"), ("", "closeIcon")])
def test_other_words_are_no_close_control(label, ident):
    assert ui.sheet_close([_b("e1", label, ident)], UPRIGHT) is None
    if label != "Done":  # (a Done in a known sheet's top bar is its way out)
        assert ui.sheet_close([_b("e1", label, ident, rect=(16, 412, 40, 40))], UPRIGHT, SHEET) is None


@pytest.mark.parametrize("role", ["tab", "cell", "link"])
def test_a_tab_a_cell_or_a_link_is_never_a_close_control(role):
    assert ui.sheet_close([ui.Element("e1", role, "X", "", "", (16, 85, 40, 40), actions=("tap",))], UPRIGHT) is None


def test_with_no_sheet_known_the_x_must_be_the_only_control_in_the_top_left_corner():
    """(round 2, M2) an ordinary screen: an X is taken only alone in its corner (a header's X beside a menu is the
    header's own)."""
    menu = _b("e2", "Menu", "menu", rect=(64, 85, 40, 40))
    assert ui.sheet_close([X, menu], UPRIGHT) is None
    title = ui.Element("e3", "text", "Fresh bread", "", "", (64, 90, 50, 20))  # text that takes no tap is no control
    assert ui.sheet_close([X, title], UPRIGHT) is X


def test_with_a_sheet_known_only_its_own_corners_count():
    """(round 2, M3) the screen behind's X in the screen's corner is never the sheet's, even when the read lists it as
    shown (its centre outside the sheet's frame)."""
    assert ui.sheet_close([X], UPRIGHT, SHEET) is None
    own = _b("e2", "", "closeButton", rect=(16, 412, 40, 40))
    assert ui.sheet_close([X, own], UPRIGHT, SHEET) is own


def test_a_field_with_typed_text_or_focus_in_the_sheet():
    """(round 2, L5) ui.typed_field: the input that holds typed text (not its placeholder) or the keyboard's focus."""
    empty = ui.Element("e2", "input", "Note", "note", "Add a note", (16, 500, 398, 40), actions=("tap", "type"),
                       placeholder="Add a note")
    assert ui.typed_field([X, empty]) is None
    typed = dataclasses.replace(empty, value="Leave at the door")
    assert ui.typed_field([X, typed]) is typed
    focused = dataclasses.replace(empty, focused=True)
    assert ui.typed_field([X, focused]) is focused
    assert ui.typed_field([X, typed], SHEET) is typed  # (inside the sheet's frame)
    outside = dataclasses.replace(typed, rect=(16, 200, 398, 40))
    assert ui.typed_field([outside], SHEET) is None


def test_an_x_in_the_middle_of_the_screen_is_never_taken():
    assert ui.sheet_close([_b("e1", "X", rect=(195, 400, 40, 40))], UPRIGHT) is None
    assert ui.sheet_close([_b("e1", "", "closeButton", rect=(195, 60, 40, 40))], UPRIGHT) is None  # the top middle
    assert ui.sheet_close([_b("e1", "Close", rect=(16, 200, 60, 40))], UPRIGHT) is None  # below the corner


def test_a_search_fields_clear_button_is_never_taken():
    field = ui.Element("e1", "input", "Search", "search", "milk", (16, 70, 340, 36), actions=("tap",), type="SearchField")
    clear = _b("e2", "Clear text", "", rect=(330, 76, 24, 24))
    x_inside = _b("e3", "", "closeButton", rect=(330, 76, 24, 24))  # an app's own X inside the field
    beside = _b("e4", "X", "", rect=(360, 76, 24, 24))  # on the field's row, right after it
    assert ui.sheet_close([field, clear], UPRIGHT) is None
    assert ui.sheet_close([field, x_inside], UPRIGHT) is None
    assert ui.sheet_close([field, beside], UPRIGHT) is None


def test_an_alerts_a_disabled_a_covered_a_hosted_or_a_big_one_is_never_taken():
    assert ui.sheet_close([_b("e1", "Close", in_alert=True)], UPRIGHT) is None
    assert ui.sheet_close([_b("e1", "Close", enabled=False)], UPRIGHT) is None
    assert ui.sheet_close([_b("e1", "Close", placed="moved")], UPRIGHT) is None
    assert ui.sheet_close([_b("e1", "Close", rect=(0, 50, 430, 60))], UPRIGHT) is None  # a whole bar named Close


def test_two_close_controls_are_no_guess_and_one_listed_twice_is_one():
    assert ui.sheet_close([_b("e1", "Close"), _b("e2", "", "closeButton", rect=(64, 85, 40, 40))], UPRIGHT) is None
    assert ui.sheet_close([_b("e1", "Close", rect=(16, 412, 40, 40)), _b("e2", "", "closeButton", rect=(374, 412, 40, 40))],
                          UPRIGHT, SHEET) is None
    wrapper = ui.Element("e1", "other", "", "closeButton", "", (16, 85, 40, 40), actions=("tap",))
    assert ui.sheet_close([wrapper, X], UPRIGHT) is X


def test_in_a_known_sheet_its_corner_and_its_top_bars_done_count():
    sheet = (0.0, 400.0, 430.0, 532.0)
    corner = _b("e1", "", "closeButton", rect=(374, 412, 40, 40))
    assert ui.sheet_close([corner], UPRIGHT) is None  # (no sheet known: the screen's corners only)
    assert ui.sheet_close([corner], UPRIGHT, sheet) is corner
    done = _b("e2", "Done", "", rect=(340, 410, 70, 40))
    assert ui.sheet_close([done], UPRIGHT, sheet) is done
    assert ui.sheet_close([_b("e2", "Done", "", rect=(340, 500, 70, 40))], UPRIGHT, sheet) is None  # not its top bar
    assert ui.sheet_close([done], UPRIGHT) is None  # Done with no sheet known: never


def test_the_pictures_close_glyph():
    for text in ("X", "x", "×", "✕", " ✕ "):
        assert ui.picture_close(text)
    for text in ("Xbox", "Close", "<", "XL"):
        assert not ui.picture_close(text)


# ---- the order: back button > close control > edge swipe > grabber ----

def test_back_taps_the_sheets_x_when_there_is_no_back_button():
    async def go():
        d = make()
        stop, task = await started(d)
        d.session.screen = UPRIGHT
        await looked(d, PRODUCT)
        r = await d.run_tool("a", "back", {})
        assert r["text"].startswith('Tapped the sheet\'s close control: e1 button id=closeButton.')
        assert d.session.tap_points == [(36.0, 105.0)] and "swipe" not in d.session.calls
        await finish(stop, task)
    run(go)


def test_the_apps_back_button_goes_before_the_close_control():
    async def go():
        d = make()
        stop, task = await started(d)
        d.session.screen = UPRIGHT
        await looked(d, [*PRODUCT, _b("e9", "", "backButton", rect=(374, 59, 40, 40))])
        r = await d.run_tool("a", "back", {})  # (the screen's own back control, in a top corner too)
        assert r["text"].startswith("Tapped the screen's back button") and d.session.tap_points == [(394.0, 79.0)]
        d.session.back_at = (30.0, 70.0)  # a navigation bar's back button
        await looked(d, PRODUCT)
        r = await d.run_tool("a", "back", {})
        assert r["text"].startswith("Tapped the back button.") and d.session.tap_points[-1] == (30.0, 70.0)
        await finish(stop, task)
    run(go)


def test_a_bar_with_no_back_button_takes_the_close_control_instead_of_no_action():
    async def go():
        d = make()
        stop, task = await started(d)
        d.session.screen = UPRIGHT
        d.session.has_nav_bar = True
        await looked(d, PRODUCT)
        r = await d.run_tool("a", "back", {})
        assert r["text"].startswith("Tapped the sheet's close control") and d.session.tap_points == [(36.0, 105.0)]
        await looked(d, PRODUCT[1:])  # (no close control: as before)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "back", {})
        assert str(e.value) == "no_action: the navigation bar has no back button"
        await finish(stop, task)
    run(go)


def test_the_close_control_goes_before_a_sheets_tap_beside_and_pull():
    async def go():
        d = make()
        stop, task = await started(d)
        d.session.screen = UPRIGHT
        sheet = ui.Element("e5", "other", "", "sheet", "", (0, 400, 430, 532))
        shut = _b("e6", "Close", "", rect=(360, 410, 60, 40))
        await looked(d, [sheet, shut])
        d.session.behind = [(button("", "Hidden", "hidden", rect=(16, 600, 100, 40)), sheet)]
        d.session.front_items = [sheet, shut]
        r = await d.run_tool("a", "back", {})
        assert r["text"].startswith("Tapped the sheet's close control") and d.session.tap_points == [(390.0, 430.0)]
        assert "swipe" not in d.session.calls
        await finish(stop, task)
    run(go)


def test_with_no_close_control_back_swipes_from_the_edge_as_before():
    async def go():
        d = make()
        stop, task = await started(d)
        d.session.screen = UPRIGHT
        await looked(d, [*PRODUCT[1:], _b("e7", "X", "", rect=(195, 400, 40, 40))])  # an X in the middle: never
        r = await d.run_tool("a", "back", {})
        assert r["text"].startswith("Swiped from the left edge.") and d.session.tap_points == []
        await finish(stop, task)
    run(go)


def test_an_edge_swipe_that_moved_nothing_pulls_the_sheet_down_by_its_grabber(monkeypatch):
    async def go():
        d = make()
        stop, task = await started(d)
        d.session.screen = UPRIGHT
        grabber = _b("e8", "Sheet Grabber", "", rect=(195, 410, 40, 6))
        await looked(d, [*PRODUCT[1:], grabber])
        swipes = []
        plain = d.session.swipe

        async def swipe(x0, y0, x1, y1, duration_ms=350, hold_ms=0):
            swipes.append((x0, y0, x1, y1))
            return await plain(x0, y0, x1, y1, duration_ms, hold_ms)
        d.session.swipe = swipe

        async def unmoved(mark):
            return True  # (the stream showed nothing move after the edge swipe)
        monkeypatch.setattr(d, "_sheet_unmoved", unmoved)
        r = await d.run_tool("a", "back", {})
        assert r["text"].startswith("Swiped from the left edge; nothing moved, so pulled the sheet down by its grabber")
        assert len(swipes) == 2 and swipes[0][0] == 2 and swipes[1][:3] == (215.0, 413.0, 215.0)
        assert swipes[1][3] > 413.0 + 200  # (a pull down)
        await finish(stop, task)
    run(go)


def test_an_edge_swipe_that_moved_something_pulls_nothing(monkeypatch):
    async def go():
        d = make()
        stop, task = await started(d)
        d.session.screen = UPRIGHT
        await looked(d, [*PRODUCT[1:], _b("e8", "Sheet Grabber", "", rect=(195, 410, 40, 6))])

        async def moved(mark):
            return False
        monkeypatch.setattr(d, "_sheet_unmoved", moved)
        r = await d.run_tool("a", "back", {})
        assert r["text"].startswith("Swiped from the left edge.") and d.session.calls.count("swipe") == 1
        await finish(stop, task)
    run(go)


def test_a_dry_run_says_it_would_tap_the_close_control():
    async def go():
        d = make()
        stop, task = await started(d)
        d.session.screen = UPRIGHT
        await looked(d, PRODUCT)
        r = await d.run_tool("a", "back", {"dry_run": True})
        assert "Would tap the sheet's close control: e1 button id=closeButton." in r["text"]
        assert d.session.tap_points == []
        await finish(stop, task)
    run(go)


def test_never_a_system_layers_close_control():
    async def go():
        d = make()
        stop, task = await started(d)
        d.session.screen = UPRIGHT
        await looked(d, PRODUCT)
        d.session.tree_app = ("SpringBoard", "com.apple.springboard")  # (back's read names SpringBoard in front)

        async def read_app_springboard():
            d.session.read_app = d.session.tree_app
            return ui.Back(False, None)
        d.session.back_point = read_app_springboard
        d.session.front_items = PRODUCT
        r = await d.run_tool("a", "back", {})
        assert d.session.tap_points == [] and r["text"].startswith("Swiped from the left edge.")
        await finish(stop, task)
    run(go)


# ---- a cut read: the agent's last answer, then the picture ----

def test_on_a_cut_read_the_agents_last_answers_close_control_is_taken():
    async def go():
        d = make()
        stop, task = await started(d)
        d.hub.publish(b"A")
        feeder = FrameFeeder(d.hub).start(then=b"B").change_on_touch(d.session, b"C")
        d.session.screen = UPRIGHT
        await looked(d, PRODUCT)
        d.session.tier, d.session.tree, d.session.front_items = "shallow", [], []
        r = await d.run_tool("a", "back", {"look": False})
        assert r["text"].startswith("Tapped the sheet's close control: e1 button id=closeButton.")
        assert d.session.tap_points == [(36.0, 105.0)] and "swipe" not in d.session.calls
        await feeder.stop()
        await finish(stop, task)
    run(go)


def test_on_a_cut_read_a_small_x_in_the_pictures_top_corner_is_found_and_said_never_tapped():
    """(PR #36, CodeRabbit) a picture can't tell whether a field holds typed text: back says where the X is."""
    async def go():
        d = make()
        stop, task = await started(d)
        d.hub.publish(b"A")
        feeder = FrameFeeder(d.hub).start(then=b"B").change_on_touch(d.session, b"C")
        d.session.screen = UPRIGHT
        d.session.tier, d.session.tree = "shallow", []
        d.session.runner_text = [ocr.Seen("X", (26, 95, 20, 20), 1.0), ocr.Seen("Fresh bread", (16, 300, 120, 20), 1.0)]
        await d.run_tool("a", "look", {"screenshot": False})
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "back", {"look": False})
        assert e.value.code == "not_actionable"
        assert str(e.value).startswith('no_action: the sheet\'s close control, "X" in the picture at 36,105, was read from')
        assert d.session.tap_points == [] and "swipe" not in d.session.calls
        await feeder.stop()
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("lines", [
    [ocr.Seen("X", (200, 400, 20, 20), 1.0)],  # in the middle
    [ocr.Seen("X", (26, 95, 20, 20), 1.0), ocr.Seen("✕", (384, 95, 20, 20), 1.0)],  # two: nothing is guessed
    [ocr.Seen("X", (16, 85, 90, 90), 1.0)],  # a big X: a letter or a logo
    [ocr.Seen("< Back", (16, 60, 60, 24), 1.0), ocr.Seen("X", (374, 95, 20, 20), 1.0)],  # a back control goes first
])
def test_on_a_cut_read_the_picture_x_only_alone_small_and_in_a_corner(lines):
    async def go():
        d = make()
        stop, task = await started(d)
        d.hub.publish(b"A")
        feeder = FrameFeeder(d.hub).start(then=b"B").change_on_touch(d.session, b"C")
        d.session.screen = UPRIGHT
        d.session.tier, d.session.tree = "shallow", []
        d.session.runner_text = [*lines, ocr.Seen("Fresh bread", (16, 300, 120, 20), 1.0)]
        await d.run_tool("a", "look", {"screenshot": False})
        r = await d.run_tool("a", "back", {"look": False})
        assert "close control" not in r["text"]
        await feeder.stop()
        await finish(stop, task)
    run(go)


# ---- a slow app's picture view (no tree read) ----

def test_on_a_slow_apps_picture_view_back_says_the_sheets_x_with_no_tree_read_and_never_taps_it():
    """(PR #36, CodeRabbit) as on a cut read: the X read from the picture is said, with where it is, never tapped."""
    from test_picture_first_210 import LINES
    from test_picture_first_210c import ActSession, picture_view

    async def go():
        s = ActSession()
        s.runner_text = [*LINES, ocr.Seen("✕", (26.0, 95.0, 20.0, 20.0), 1.0)]
        d = make(s)
        stop, task = await started(d)
        before = await picture_view(s, d)
        taps = list(s.tap_points)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "back", {"screenshot": False})
        assert e.value.code == "not_actionable"
        assert str(e.value).startswith('no_action: the sheet\'s close control, "✕" in the picture at 36,105, was read')
        assert "tap it yourself at (36, 105)" in str(e.value)
        assert s.tap_points == taps and s.tree_reads() == before
        await finish(stop, task)
    run(go)


def test_on_a_slow_apps_picture_view_a_back_control_goes_before_the_x():
    from test_picture_first_210 import LINES
    from test_picture_first_210c import ActSession, picture_view

    async def go():
        s = ActSession()
        s.runner_text = [*LINES, ocr.Seen("< Back", (8.0, 60.0, 60.0, 22.0), 1.0),
                         ocr.Seen("X", (384.0, 95.0, 20.0, 20.0), 1.0)]
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        r = await d.run_tool("a", "back", {"screenshot": False})
        assert r["text"].startswith("Tapped the screen's back control, read from its picture:")
        assert s.tap_points[-1] == (38.0, 71.0)
        await finish(stop, task)
    run(go)


def test_the_close_control_of_the_screen_a_sheet_hides_is_never_taken():
    async def go():
        d = make()
        stop, task = await started(d)
        d.session.screen = UPRIGHT
        sheet = ui.Element("e5", "other", "", "sheet", "", (0, 400, 430, 532))
        under = _b("e1", "", "closeButton")  # the page behind the sheet has its own X in the top corner
        await looked(d, [under, sheet])
        d.session.behind = [(under, sheet)]
        d.session.front_items = [under, sheet]
        swiped = []

        async def no_close(view):
            swiped.append(True)
            return "Closed the sheet."
        d._close_sheet = no_close
        r = await d.run_tool("a", "back", {})
        assert r["text"].startswith("Closed the sheet.") and swiped and d.session.tap_points == []
        await finish(stop, task)
    run(go)


# ---- (round 2) ordinary screens: back as before 2.2.0 unless the X is the screen's only top-left control ----

async def _back_on(d, items):
    d.session.screen = UPRIGHT
    await looked(d, items)
    return await d.run_tool("a", "back", {})


@pytest.mark.parametrize("extra", [
    # a) a pushed screen with no back button and a dismissable promo card's X at the top right
    [_b("e5", "", "bannerClose", rect=(370, 90, 20, 20))],
    # b) a search tab's first filter chip, its remove X in the top left box
    [ui.Element("e5", "input", "Search", "search", "", (16, 60, 398, 36), actions=("tap", "type"), type="SearchField"),
     _b("e6", "Organic", "chip", rect=(16, 110, 70, 28)), _b("e7", "", "chip-close", rect=(90, 114, 20, 20))],
    # c) a top-corner X that deletes
    [_b("e5", "", "deleteX", rect=(16, 85, 40, 40))],
])
def test_back_on_an_ordinary_screen_swipes_as_before(extra):
    async def go():
        d = make()
        stop, task = await started(d)
        r = await _back_on(d, [*PRODUCT[1:], *extra])
        assert r["text"].startswith("Swiped from the left edge.") and d.session.tap_points == []
        await finish(stop, task)
    run(go)


def test_with_a_sheet_known_the_x_of_the_screen_behind_is_never_taken():
    """(round 2, M3) a half sheet with no X of its own over a screen whose X (top left) the read lists as shown."""
    async def go():
        d = make()
        stop, task = await started(d)
        d.session.screen = UPRIGHT
        sheet = ui.Element("e5", "other", "", "sheet", "", SHEET)
        hidden = button("", "Hidden", "hidden", rect=(16, 600, 100, 40))
        await looked(d, [X, sheet])
        d.session.behind = [(hidden, sheet)]
        d.session.front_items = [X, sheet]
        closed = []

        async def close_sheet(view):
            closed.append(True)
            return "Closed the sheet."
        d._close_sheet = close_sheet
        r = await d.run_tool("a", "back", {})
        assert r["text"].startswith("Closed the sheet.") and closed and d.session.tap_points == []
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("picture", [False, True])
def test_on_a_cut_read_the_x_of_the_screen_behind_a_known_sheet_is_never_taken(picture):
    """(round 3, review 220b L4) round 2's M3 scenario on a cut read: the agent's last answer listed a half sheet (it
    hides elements) with no X of its own; the screen behind's X at the top left (in that answer's list, or as a glyph in
    the picture) is never the sheet's."""
    async def go():
        d = make()
        stop, task = await started(d)
        d.hub.publish(b"A")
        feeder = FrameFeeder(d.hub).start(then=b"B").change_on_touch(d.session, b"C")
        d.session.screen = UPRIGHT
        sheet = ui.Element("e5", "other", "", "sheet", "", SHEET)
        hidden = button("", "Hidden", "hidden", rect=(16, 600, 100, 40))
        await looked(d, [*([] if picture else [X]), sheet, button("e6", "Size M", "size", rect=(16, 500, 200, 40))])
        view = d.control.client("a")
        view.tree = ui.Tree(list(view.items), 0, None, None)  # (the answer's read, as Session.last_tree holds it:
        view.tree.behind = [(hidden, sheet)]  # a sheet hides the page)
        d.session.tier, d.session.tree, d.session.front_items = "shallow", [], []
        if picture:
            d.session.runner_text = [ocr.Seen("X", (26, 95, 20, 20), 1.0), ocr.Seen("Size M", (16, 500, 120, 20), 1.0)]
            # (privacy off lists the top at once; with it on the X counts once proven the app's own, 8 s later)
            d.ceiling = Ceiling(privacy="off")
        r = await d.run_tool("a", "back", {"look": False})
        assert "close control" not in r["text"] and (36.0, 105.0) not in d.session.tap_points, r["text"]
        await feeder.stop()
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("field", [
    {"value": "Leave at the door"},
    {"focused": True},
])
def test_back_never_closes_a_sheet_by_its_x_over_typed_text(field):
    """(round 2, L5) an X may throw a draft away without asking: back answers no_action and says why."""
    async def go():
        d = make()
        stop, task = await started(d)
        note = dataclasses.replace(ui.Element("e9", "input", "Note", "note", "", (16, 500, 398, 40),
                                              actions=("tap", "type"), type="TextField"), **field)
        with pytest.raises(Refused) as e:
            await _back_on(d, [*PRODUCT, note])
        said = str(e.value)
        assert e.value.code == "not_actionable" and said.startswith("no_action: ")
        assert "close control" in said and "e9" in said and "Nothing was touched" in said
        assert d.session.tap_points == [] and "swipe" not in d.session.calls
        await finish(stop, task)
    run(go)


def test_on_a_slow_apps_picture_view_two_back_controls_never_let_the_x_go():
    """(round 2, L4) two back controls in the picture: back doesn't guess, and doesn't take the X either."""
    from test_picture_first_210 import LINES
    from test_picture_first_210c import ActSession, picture_view

    async def go():
        s = ActSession()  # (a 400 pt wide screen)
        s.runner_text = [*LINES, ocr.Seen("Back", (8.0, 60.0, 50.0, 22.0), 1.0),
                         ocr.Seen("رجوع", (340.0, 60.0, 50.0, 22.0), 1.0), ocr.Seen("✕", (26.0, 95.0, 20.0, 20.0), 1.0)]
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        taps = len(s.tap_points)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "back", {"screenshot": False})
        assert e.value.code == "not_actionable" and len(s.tap_points) == taps
        await finish(stop, task)
    run(go)
