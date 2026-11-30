"""Tapwright 2.1.0, CodeRabbit's review of PR #32: each finding found real, with a test that fails without its fix.
Every layer, banner and app word here is made up."""
import asyncio

import pytest

from fakes import button
from test_daemon import finish, make, started
from test_picture_first_210 import LINES, SHOP
from test_pf4_210 import ShotSession
from test_pf5b_210 import PILL, SECRET, TIMER_FRAME
from test_veil_210 import BELOW, picture
from test_veil_210b import NOSHOT
from test_veil_210f import grey, px
import test_slow_readable_203

from tapwright import daemon as daemon_module
from tapwright import ocr, ui, veil
from tapwright import session as session_module

state = test_slow_readable_203.state  # (the fixture)


def run(go):
    return asyncio.run(go())


def seen(text: str, y: float = 300.0) -> ocr.Seen:
    return ocr.Seen(text, (20.0, y, 200.0, 24.0), 1.0)


# ==== 4733607751: new dots prove typing only in a line of dots, never a period in another line ====

def test_a_period_new_in_a_status_line_is_no_typing_proof():
    before = [seen("Password", 300), seen("Saving", 500)]
    assert daemon_module.typed_shows("abc", before, [seen("Password", 300), seen("Saving.", 500)]) == ""
    assert daemon_module.typed_shows("abc", before, [seen("Password", 300), seen("Saved. Done.", 500)]) == ""


FIELD = (20.0, 336.0, 200.0, 32.0)  # the frame of the field the keys were sent to (its dots' line at y 340)


def test_a_new_line_of_dots_still_proves_a_secure_field_typed():
    before = [seen("Password", 300)]
    for dots in ("...", "•••", ". . ."):
        assert daemon_module.typed_shows("abc", before, [seen("Password", 300), seen(dots, 340)],
                                         field=FIELD) == "formatted"


def test_a_progress_line_of_dots_growing_is_no_typing_proof():
    """(CodeRabbit follow-ups) A field shows one dot per key, in the field: dots that grow by less than the keys sent
    (a progress indicator's ".." to "..."), a single key's one dot, dots outside the field the keys were sent to (a
    progress line's ".." to "....."), or dots with no field known prove nothing."""
    before = [seen("Password", 300), seen("..", 500)]
    assert daemon_module.typed_shows("abc", before, [seen("Password", 300), seen("...", 500)], field=FIELD) == ""
    assert daemon_module.typed_shows("a", [seen("Password", 300)], [seen("Password", 300), seen(".", 340)],
                                     field=FIELD) == ""
    assert daemon_module.typed_shows("abc", before, [seen("Password", 300), seen(".....", 500)], field=FIELD) == ""
    assert daemon_module.typed_shows("abc", before, [seen("...", 340), seen("..", 500)]) == ""  # (no field known)
    # the field's own dots, one per key, still prove it beside the progress line
    assert daemon_module.typed_shows("abc", before, [seen("...", 340), seen("..", 500)], field=FIELD) == "formatted"


def test_dots_in_the_tapped_lines_box_prove_nothing_without_the_runners_focused_field():
    """(CodeRabbit, third follow-up) With no frame from the runner, the typing's frame is the tapped line's box, which
    may be a progress line's own: dots growing there ("..", then ".....") answer "Sent…, but", never Typed; in the
    field the runner said has the focus they still prove it."""
    def typed(focused):
        done = daemon_module.PictureTyped("Typed 3 characters into the field at (120, 352) (read from the picture).")
        done.text, done.before, done.where = "abc", (seen("..", 340),), "the field at (120, 352)"
        done.field, done.focused = FIELD, focused
        return done.verdict([seen(".....", 340)])
    assert typed(None).startswith("Sent 3 characters")
    assert typed(FIELD).startswith("Typed 3 characters")


# ==== 4733607756: a tree look with `ocr: true` cuts down to the layer the last picture answer kept ====

def test_a_tree_look_with_ocr_keeps_cutting_a_timers_layer_below_the_band():
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said = (session_module.BANNER_OVER, TIMER_FRAME)
        s.runner_text = [LINES[0], *PILL, SECRET]  # (the layer over the app's top, its line at 330 inside it)
        r = await d.run_tool("a", "look", NOSHOT)
        assert "4417" not in r["text"], r["text"]
        view = d.control.client("a")
        assert view.picture.veil.held >= 430.0, view.picture.veil
        s.clock_said = None  # (no word from the clock now, the hit's witness long gone)
        s.banner_said = None
        d._own_skew += 30.0
        s.tree = [button("e1", "Groceries", "g", rect=(24, 240, 96, 20))]
        r = await d.run_tool("a", "look", {"elements": "all", "ocr": True, "screenshot": False})
        await finish(stop, task)
        assert "4417" not in r["text"], r["text"]
    run(go)


def test_a_tree_look_with_ocr_paints_a_timers_kept_layer_on_its_picture():
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said = (session_module.BANNER_OVER, TIMER_FRAME)
        s.runner_text = [LINES[0], *PILL, SECRET]
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said = None
        s.banner_said = None
        d._own_skew += 30.0
        s.tree = [button("e1", "Groceries", "g", rect=(24, 240, 96, 20))]
        r = await d.run_tool("a", "look", {"elements": "all", "ocr": True})
        await finish(stop, task)
        assert "4417" not in r["text"], r["text"]
        img = grey(r)
        assert px(img, 120, 340) < 30  # (the layer's line, inside its kept bottom: painted)
        assert px(img, 200, 700) > 200  # (below the layer: as taken)
    run(go)


# ==== 4733607760: on a picture view, a scroll to an id or a label goes by the tree's element, never the picture ====

@pytest.mark.parametrize("target,by_picture", [(ui.Target(id="shipping-options"), False),
                                               (ui.Target(label="Shipping options"), False),
                                               (ui.Target(text="Shipping options"), True)])
def test_a_scroll_to_an_id_on_a_picture_view_goes_by_the_tree(target, by_picture):
    async def go():
        d = make(ShotSession())
        view = d.control.client("a")
        went = []

        async def to_tree(v, t, together=False):
            went.append("tree")
            return daemon_module.Scrolled("tree")

        async def to_picture(v, a):
            went.append("picture")
            return daemon_module.Scrolled("picture")
        d._scroll_to, d._scroll_to_picture = to_tree, to_picture
        token = daemon_module._PICTURED.set(SHOP)
        try:
            await d._scroll(view, {"target": target, "to": "target"})
        finally:
            daemon_module._PICTURED.reset(token)
        assert went == ["picture" if by_picture else "tree"]
    run(go)


# ==== 4733607763: after the wait for a moving target, role and frame alone never retarget a touch ====

def test_a_target_with_no_id_whose_place_now_holds_another_control_is_refused():
    from test_204b import _steady_daemon
    from test_204d import OTHER_RECT, STOP_RECT, _waits_then
    from tapwright.session import Refused

    async def go():
        d, s = _steady_daemon()
        s.tree = [button("e1", "Save", rect=STOP_RECT), button("e2", "Other", rect=OTHER_RECT)]
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        _waits_then(d, s, [button("e1", "Delete", rect=STOP_RECT), button("e2", "Other", rect=OTHER_RECT)])
        for target in ({"ref": "e1"}, {"label": "Save"}):
            with pytest.raises(Refused) as e:
                await d.run_tool("a", "tap", {"target": target, "look": False})
            assert e.value.code == "stale" and "changed while the touch waited" in str(e.value)
            s.tree = [button("e1", "Save", rect=STOP_RECT), button("e2", "Other", rect=OTHER_RECT)]
            await d.run_tool("a", "look", {"screenshot": False})
            _waits_then(d, s, [button("e1", "Delete", rect=STOP_RECT), button("e2", "Other", rect=OTHER_RECT)])
        assert s.tap_points == []
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("was,now,taps", [("1", "2", False), ("", "", False), ("1", "1", True), ("Stop 0:12", "Stop 0:13", True)])
def test_a_target_with_no_id_and_no_words_keeps_its_place_only_unchanged(was, now, taps):
    """(CodeRabbit follow-up) A label with no words (digits alone, or none) has no identity a digit change can keep:
    "1" become "2" at the same place is refused stale, and so is a control with no label at all (nothing names it); the very same label, or a label whose words stay, still taps."""
    from test_204b import _steady_daemon
    from test_204d import OTHER_RECT, STOP_RECT, _waits_then
    from tapwright.session import Refused

    async def go():
        d, s = _steady_daemon()
        s.tree = [button("e1", was, rect=STOP_RECT), button("e2", "Other", rect=OTHER_RECT)]
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        _waits_then(d, s, [button("e1", now, rect=STOP_RECT), button("e2", "Other", rect=OTHER_RECT)])
        if taps:
            await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "look": False})
            assert len(s.tap_points) == 1
        else:
            with pytest.raises(Refused) as e:
                await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "look": False})
            assert e.value.code == "stale" and s.tap_points == []
        await finish(stop, task)
    run(go)


# ==== 4733607770: an action's lookup takes the late tree only with its app in front now ====

@pytest.mark.parametrize("front_app,used", [("com.example.other", False), (SHOP, True)])
def test_an_actions_lookup_takes_the_late_tree_only_with_its_app_in_front(front_app, used, monkeypatch):
    from test_picture_first_210 import PictureSession
    from test_picture_first_210b import with_late
    from tapwright.session import Front, FRONT_APP, Refused

    monkeypatch.setattr(daemon_module, "BONUS_DELAY", 0.01)

    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        feeder = await with_late(d, s)
        s.front_now = Front(FRONT_APP, front_app)  # (what is in front as the action's read begins)
        try:
            await d.run_tool("a", "tap", {"target": {"id": "cart"}, "look": False})
        except Refused:
            pass  # (another app in front: whatever the answer, its tree was never this one)
        assert ("late" in s.calls) == used, s.calls
        await feeder.stop()
        await finish(stop, task)
    run(go)


# ==== 4733607776: a layer a detector found can hide the text: its absence can't be told, even with no line cut ====

FOOTER = ocr.Seen("Terms and privacy", (20.0, 700.0, 200.0, 20.0), 1.0)
CARD = veil.Veil((8.0, 300.0, 384.0, 200.0), "witness", reach=veil.TOP_BAND)  # (a card with no text read on it)


def _layered(d, layer):
    from tapwright.session import Front, FRONT_APP

    async def screen_text(*a, **k):
        return [LINES[0], FOOTER], ""

    async def front():
        return Front(FRONT_APP, SHOP)

    async def read(f):
        return await f()
    d._screen_text, d._front_state_now, d._read = screen_text, front, read
    d._veil_now = lambda lines, seen, *a, **k: layer
    d._ocr_possible = lambda: True


@pytest.mark.parametrize("layer,told", [(CARD, None), (veil.Veil(None, veil.UNPROVEN, reach=veil.TOP_BAND), False),
                                        (veil.Veil(None, "overlay", whole=True), None)])
def test_text_under_a_layer_with_no_line_read_is_not_said_gone(layer, told):
    async def go():
        d = make(ShotSession())
        _layered(d, layer)
        cut_tree = await d._presence([], ui.Target(text="Checkout"), "text", "Checkout", True, 2.0)
        picture = await d._picture_presence(SHOP, "Checkout", 2.0)
        assert (cut_tree, picture) == (told, told)
    run(go)


# ==== 4733607781: a picture diff says a changed number; a letter misread keeps its ref unsaid ====

@pytest.mark.parametrize("was,now,said", [("Total: $19.99", "Total: $29.99", True),
                                          ("Order 1234 ready", "Order 1294 ready", True),
                                          ("Groceries today", "Grocerles today", False)])
def test_a_picture_diff_says_a_changed_number(was, now, said):
    d = make(ShotSession())
    view = d.control.client("a")
    view.picture = daemon_module.PictureSeen(SHOP, {"o1": seen(was, 400)}, 0)
    change, lines, kept, _ = d._picture_change(view, [], listed=[seen(now, 400)])
    if said:
        assert change == [f'- o1 "{was}"', f'+ o2 "{now}" @20,400 200x24'] and kept == 0, change
    else:
        assert change == [] and kept == 1 and list(lines) == ["o1"], change


# ==== 4733607783: the answer a recovery replaces never sends the capture taken for the other app ====

def test_a_touch_taken_away_answers_with_the_apps_own_picture_never_the_other_apps_capture():
    import io

    from PIL import Image
    from test_picture_first_210 import fast

    async def go():
        s = ShotSession()
        fast(s)  # (the answer reads the tree: the recovery's look)
        s.tree = [button("e1", "Groceries", "g", rect=(24, 240, 96, 20))]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        other = io.BytesIO()
        Image.new("RGB", (400, 800), (0, 0, 0)).save(other, "JPEG")  # (the other app's screen: all black here)
        plain = d._after

        async def after(*a, **k):
            answer = await plain(*a, **k)
            d._shown_veil(None, other.getvalue())  # (a picture answer of the app the touch opened kept its capture)
            return answer

        async def taken(*a, **k):
            return "Note: a banner took the touch; the app was opened again."
        d._after, d._taken_away = after, taken
        r = await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "screenshot": True})
        await finish(stop, task)
        assert "image" in r, r["text"]
        assert px(grey(r), 200, 700) > 200  # (the app's own screen, never the other app's black capture)
    run(go)


# ==== 4733607787: a read that opted out of long reads sends none after a cross-app retry either ====

def test_a_short_read_that_names_another_app_sends_no_long_read_when_long_reads_are_off(state):
    from test_slow_readable_203 import CUT, ITEM, OTHER, SHOP as SHOP_203, WHOLE, ShopRunner, Stream, look, shop
    from test_vision_200 import _app

    async def go():
        stream = Stream()
        s, runner = shop(stream, ShopRunner(stream, answers={}))
        await look(s, stream)  # Shop: cut, its long try cut: Shop blocked
        assert runner.budgets() == [3000, 8000] and s.budgets.blocked(SHOP_203)
        runner.answers = {1500: {**CUT, "tree": _app(OTHER, "Other")}, 3000: {**CUT, "tree": _app(OTHER, "Other")},
                          8000: {**WHOLE, "tree": _app(OTHER, "Other", [ITEM])}}
        s.screen_still = lambda: False  # (Shop's plan: the short budget)

        async def mark(check):
            return b"still", False

        async def across(mark):
            return True
        s.still_mark, s.still_across = mark, across
        stream.now[0] += 20.0
        token = session_module.LONG_READS.set(False)  # (2.1.0: a look's or an action's read)
        try:
            tree = await look(s, stream)
        finally:
            session_module.LONG_READS.reset(token)
        assert runner.budgets()[2:] == [1500, 3000]  # (Other's normal-budget retry, and no 8 s read)
        assert tree.tier != "full"
    run(go)


# ==== 4733607789 (and minor ui.py:1825-1826): a selector's words as written first; words that fold to nothing ====

def test_a_label_as_written_tells_two_words_that_fold_to_one_apart():
    items = [button("e1", "سال", rect=(20, 100, 100, 40)), button("e2", "سأل", rect=(20, 200, 100, 40))]
    assert ui.resolve(items, ui.Target(label="سأل")).ref == "e2"
    assert ui.resolve(items, ui.Target(text="سأل")).ref == "e2"
    assert ui.resolve(items, ui.Target(label="سال")).ref == "e1"
    assert ui.resolve(items, ui.Target(label="سأل", index=0)).ref == "e2"
    # (the fold stays a fallback: a hamza the agent left out still finds the one control that has it)
    assert ui.resolve([items[1]], ui.Target(label="سال")).ref == "e2"


@pytest.mark.parametrize("kind", ["label", "text"])
def test_words_that_fold_to_nothing_never_match_an_element_with_none(kind):
    from tapwright.session import Refused
    items = [button("e1", "", rect=(20, 100, 100, 40)), button("e2", "Next", rect=(20, 200, 100, 40))]
    with pytest.raises(Refused) as e:
        ui.resolve(items, ui.Target(**{kind: "ـــ"}))
    assert e.value.code == "not_found"
    assert ui.resolve([*items, button("e3", "ـــ", rect=(20, 300, 100, 40))], ui.Target(**{kind: "ـــ"})).ref == "e3"


# ==== minor ui.py:1761: typed text that folds to nothing is checked, never "as typed" by default ====

def test_typed_text_that_folds_to_nothing_is_not_said_shown():
    assert daemon_module.typed_shows("ـــ", [], [seen("Search", 100)]) == ""
    assert daemon_module.typed_shows("​", [], [seen("Search", 100)]) == ""
    assert daemon_module.typed_shows("", [], []) == "as typed"
    assert daemon_module.typed_shows("   ", [], []) == "as typed"


# ==== 4733607791: a line that begins inside the top band is judged as the band's, whatever its centre ====

EDGE = ocr.Seen("Meet me at noon", (64.0, 212.0, 200.0, 24.0), 1.0)  # (top 212 in the 220 pt band, centre 224)


def test_a_line_across_the_bands_edge_is_cut_unproven_and_painted_whole():
    async def go():
        s = ShotSession()
        s.runner_text, s.runner_picture = [LINES[0], EDGE, *BELOW[1:]], picture(plate=False)
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {})
        await finish(stop, task)
        assert "noon" not in r["text"], r["text"]
        img = grey(r)
        assert px(img, 150, 215) < 30 and px(img, 150, 232) < 30  # (painted above and below the band's edge)
        assert px(img, 150, 380) > 200  # (below it: as taken)
    run(go)


def test_a_covered_rule_is_one_for_lines_and_points_by_the_top():
    unproven = veil.Veil(None, veil.UNPROVEN, reach=220.0, edge=220.0)
    assert unproven.covers(EDGE.rect) and unproven.covers_point((100.0, 219.0))
    assert not unproven.covers((64.0, 220.0, 200.0, 24.0)) and not unproven.covers_point((100.0, 221.0))
    assert not veil.Veil(None, veil.UNPROVEN, reach=220.0, edge=220.0, spare=(EDGE.rect,)).covers(EDGE.rect)  # (kept)
    assert not veil.Veil(None, veil.UNPROVEN, reach=220.0).covers(EDGE.rect)  # (no edge: by its centre, as before)


# ==== 4733607796: a proven line's box restores no pixel of a withheld line that overlaps it ====

def test_a_proven_box_restores_no_pixel_of_a_withheld_line_beside_it():
    import io

    from PIL import Image, ImageDraw

    title = ocr.Seen("Fresh Market", (150.0, 60.0, 100.0, 22.0), 1.0)  # (the app's, its own tree says it there)
    other = ocr.Seen("Someone wrote", (64.0, 70.0, 120.0, 18.0), 1.0)  # (a layer's: rows shared, 150-184 overlap)
    img = Image.new("RGB", (1200, 2400), (255, 255, 255))
    ImageDraw.Draw(img).rectangle([64 * 3, 70 * 3, 184 * 3, 88 * 3], fill=(128, 128, 128))
    shot = io.BytesIO()
    img.save(shot, "JPEG", quality=95)
    d = make(ShotSession())
    found = d._veil([title, other], shot.getvalue(), tree=((veil.digest("fresh market"), title.rect),))
    shown, hidden = veil.cut([title, other], found)
    assert shown == [title] and hidden == [other]
    masked = Image.open(io.BytesIO(veil.mask(shot.getvalue(), (400.0, 800.0), found))).convert("L")
    assert masked.getpixel((170 * 3, 79 * 3)) < 30  # (inside both boxes: the withheld line's, painted)
    assert masked.getpixel((220 * 3, 63 * 3)) > 200  # (the proven line's own box, outside the other's: as taken)


# ==== 4733607798: the picture of an answer whose text a timer's frame cut at the app's first line is painted down to
# the frame's bottom, the boxes of the lines it lists kept ====

def test_a_timers_frame_cut_at_the_apps_first_line_paints_its_picture_to_the_frames_bottom():
    from PIL import ImageDraw

    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said = (session_module.BANNER_OVER, TIMER_FRAME)
        s.runner_text = [LINES[0], *PILL, *BELOW]
        img = picture(plate=False)
        ImageDraw.Draw(img).rectangle([300 * 3, 300 * 3, 380 * 3, 400 * 3], fill=128)  # (the layer's photo, no text)
        s.runner_picture = img
        r = await d.run_tool("a", "look", {})
        view = d.control.client("a")
        await finish(stop, task)
        assert '"Groceries"' in r["text"] and '"Fruit"' in r["text"] and '"Bread"' in r["text"], r["text"]
        assert view.picture.veil.reach == 240.0, view.picture.veil  # (the text cut as PF5b left it)
        shot = grey(r)
        assert px(shot, 340, 350) < 30  # (inside the frame, below the text cut: painted)
        assert px(shot, 40, 310) > 200 and px(shot, 40, 370) > 200  # (the listed lines' own boxes: as taken)
        assert px(shot, 200, 600) > 200  # (below the frame: as taken)
    run(go)


# ==== minor switchlook.py:57-60: the row rule takes a switch only on the aimed row's own lines ====

def test_the_row_rule_never_takes_a_switch_whose_track_misses_the_aimed_rows_middle(monkeypatch):
    import io

    from PIL import Image, ImageDraw
    from test_picture_first_210c import GREEN, WHITE, ActSession, picture_view
    from test_picture_first_210d import call

    def one_switch(s, top):
        async def screen_picture(width=None):
            s._record("screen_picture")
            img = Image.new("RGB", (400, 800), WHITE)
            draw = ImageDraw.Draw(img)
            draw.rounded_rectangle((330, top, 381, top + 31), radius=15, fill=GREEN)
            draw.ellipse((352, top + 2, 379, top + 29), fill=WHITE)
            out = io.BytesIO()
            img.save(out, "JPEG", quality=92)
            return out.getvalue()
        s.screen_picture = screen_picture

    for name, value in (("BONUS_DELAY", 0.01), ("KEYS_SHOW_POLL", 0.02), ("KEYS_SHOW_WAIT", 0.1),
                        ("SWITCH_SHOW_WAIT", 0.1), ("TOGGLE_POLL", 0.01)):
        monkeypatch.setattr(daemon_module, name, value)

    async def go():
        s = ActSession()
        s.switch = True
        one_switch(s, 212)  # (the row above's switch, 212-243: its middle 22.5 pt from the aimed row's 250)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        before = s.tree_reads()

        async def row() -> str:  # (the row's o ref, "Groceries" at 24,240 96x20: its middle at 250)
            text = (await d.run_tool("a", "look", {"screenshot": False}))["text"]
            return next(line.split()[0] for line in text.splitlines() if '"Groceries" @24,240' in line)
        got = await call(d, "toggle", {"target": {"ref": await row()}, "screenshot": False})
        assert got[0] == "not_actionable" and "tap" not in s.calls and s.tree_reads() == before + 1, got
        one_switch(s, 235)  # (the row's own, 235-266, holding its middle: still taken)
        ref = await row()
        before = s.tree_reads()
        got = await call(d, "toggle", {"target": {"ref": ref}, "screenshot": False})
        assert got[0] == "ok" and "tap" in s.calls and s.tree_reads() == before, got
        await finish(stop, task)
    run(go)


# ==== minor switchlook.py:83: two switches in one column, 44 pt apart, are two tracks ====

def test_two_switches_one_above_the_other_are_found_apart():
    from PIL import Image, ImageDraw
    from test_picture_first_210c import GREEN, WHITE
    from tapwright import switchlook

    img = Image.new("RGB", (400, 800), WHITE)
    draw = ImageDraw.Draw(img)
    for top in (206, 250):
        draw.rounded_rectangle((330, top, 381, top + 31), radius=15, fill=GREEN)
        draw.ellipse((352, top + 2, 379, top + 29), fill=WHITE)
    lower = switchlook.pills(img, 265.5)
    upper = switchlook.pills(img, 221.5)
    assert len(lower) == 1 and abs(lower[0][1] - 250) <= 1, lower
    assert len(upper) == 1 and abs(upper[0][1] - 206) <= 1, upper
    alone = Image.new("RGB", (400, 800), WHITE)
    ImageDraw.Draw(alone).rounded_rectangle((330, 250, 381, 281), radius=15, fill=GREEN)
    ImageDraw.Draw(alone).ellipse((352, 252, 379, 279), fill=WHITE)
    assert len(switchlook.pills(alone, 265.5)) == 1  # (one switch alone: as before)


# ==== minor daemon.py:786: a run never goes on across a gap its watch saw changed, however short ====

def _header_at_1_5_s(banner_frame: bool) -> list:
    """The header beside a promo that turns every 3 s (only its own stillness can prove it: the age rule's group never
    holds), looked at every 1.5 s, inside STILL_GAP; the stream's frames every 0.5 s between."""
    from fakes import frames_between
    from test_pf4_210 import BANNER_PLATE, HEADER, SLIDES, DrawnSession, drawn, later, shows
    from test_veil_210 import BANNER, jpeg

    def screen(lines, plate=None) -> bytes:
        return jpeg(drawn([line for line in lines if line.rect[1] >= 50], plate))

    def lines(at):
        return [LINES[0], HEADER, SLIDES[int(at // 3) % 3], *BELOW]

    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        over = [LINES[0], *BANNER, *BELOW]
        d.hub.publish(screen(lines(0.0)))
        t, seen = 0.0, []
        while t <= 24.0:
            s.runner_text = lines(t)
            r = await d.run_tool("a", "look", NOSHOT)
            seen.append(shows(r, HEADER))
            base = t
            await frames_between(d.hub, lambda x: later(d, x), 1.5,
                                 lambda x: (screen(over, BANNER_PLATE) if banner_frame and x == 1.0
                                            else screen(lines(base + x))), 0.5)
            t += 1.5
        await finish(stop, task)
        return seen
    return run(go)


def test_a_run_ends_at_a_read_whose_watch_saw_its_place_changed_within_the_short_gap():
    assert not any(_header_at_1_5_s(True))  # (a banner over the header for a moment in every gap: no run goes on)


def test_a_run_whose_watch_saw_nothing_change_goes_on_at_the_agents_pace():
    assert any(_header_at_1_5_s(False))  # (the control: the header shows from about 8 s)


# ==== minor veil.py:326 and 357-358: the lock screen's clock by the displayed height, and a date beside any clock ====

def test_a_landscape_clock_below_the_top_share_of_its_height_is_no_lock_screen_clock():
    landscape = (932.0, 430.0)
    low = ocr.Seen("4:59", (406.0, 270.0, 120.0, 60.0), 1.0)  # (its centre at 300: below 45 % of 430)
    caption = ocr.Seen("Round 2", (436.0, 335.0, 60.0, 20.0), 1.0)
    assert veil.clock([low, caption], landscape) is None and not veil.overlay([low, caption], landscape)
    high = ocr.Seen("4:59", (406.0, 60.0, 120.0, 60.0), 1.0)
    assert veil.clock([high], landscape) is high


def test_a_date_beside_the_second_large_time_finds_the_lock_screen():
    first = ocr.Seen("9:41", (130.0, 10.0, 140.0, 60.0), 1.0)  # (centred, large, no date beside it)
    second = ocr.Seen("9:41", (130.0, 230.0, 140.0, 60.0), 1.0)
    date = ocr.Seen("Tuesday", (170.0, 300.0, 60.0, 20.0), 1.0)
    assert veil.overlay([first, second, date], (400.0, 800.0))
    assert not veil.overlay([first, second], (400.0, 800.0))


# ==== minor daemon.py:9862-9863: a submit-only typing on a picture view says it pressed return, never "Cleared" ====

def _quick(monkeypatch):
    for name, value in (("BONUS_DELAY", 0.01), ("KEYS_SHOW_POLL", 0.02), ("KEYS_SHOW_WAIT", 0.1),
                        ("SWITCH_SHOW_WAIT", 0.1), ("TOGGLE_POLL", 0.01)):
        monkeypatch.setattr(daemon_module, name, value)
    monkeypatch.setattr(session_module, "BANNER_WAIT", 0.04)
    monkeypatch.setattr(session_module, "BANNER_POLL", 0.01)


@pytest.mark.usefixtures("paced")
def test_a_submit_only_typing_by_the_picture_says_it_pressed_return(monkeypatch):
    from test_picture_first_210c import ActSession, picture_view
    from test_picture_first_210d import call
    _quick(monkeypatch)

    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"ref": "o1"}, "text": "", "replace": False, "submit": True,
                                          "screenshot": False})
        await finish(stop, task)
        assert got[0] == "ok" and got[1].startswith("Pressed return in the field at (195, 128)"), got
        assert "Cleared" not in got[1] and s.focus_asks == [(None, False)], (got, s.focus_asks)
    run(go)


# ==== minor daemon.py:10272-10273: a dry run of a scroll to a text already on screen is a dry run's answer ====

@pytest.mark.usefixtures("paced")
def test_a_dry_scroll_to_a_text_already_on_screen_says_would(monkeypatch):
    from test_picture_first_210c import ActSession, picture_view
    _quick(monkeypatch)

    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        view = d.control.client("a")
        refs = dict(view.ocr)
        r = await d.run_tool("a", "scroll", {"target": {"text": "Groceries"}, "to": "target", "dry_run": True})
        await finish(stop, task)
        assert r["text"].startswith('Would not scroll: "Groceries" is already on screen'), r["text"]
        assert "scroll" not in s.calls and view.ocr == refs  # (nothing dragged; the agent's o refs stand)
    run(go)


# ==== minor session.py:1613-1618: the banner wait's last verdict is the one logged, no question after the wait ====

def test_the_banner_wait_asks_the_process_list_once_a_read_and_never_after_it(state, monkeypatch):
    import time

    from test_pf4_210 import V9Runner
    from tapwright.session import Session
    monkeypatch.setattr(session_module, "BANNER_WAIT", 0.3)
    monkeypatch.setattr(session_module, "BANNER_POLL", 0.02)

    async def go():
        s = Session(V9Runner())
        reads, asks = [0], [0]

        async def read_tree(timeout, center=False):
            reads[0] += 1
            await asyncio.sleep(0.03)
            return "<XCUIElementTypeApplication/>"

        async def banner(source):
            asks[0] += 1
            await asyncio.sleep(0.05)  # (the process list's question)
            return True

        async def nothing(source):
            return None
        s._read_tree, s._banner_over_an_app, s._follow_orientation = read_tree, banner, nothing
        began = time.monotonic()
        await s._source(10.0)
        assert asks[0] == reads[0], (asks, reads)  # (each read judged once; the log says the last verdict)
        assert time.monotonic() - began < 0.3 + 0.25
    run(go)


# ==== minor session.py:2095: the short read's front question plans no later read ====

def test_the_short_reads_front_question_records_no_app_for_read_planning():
    from test_vision_200 import V9Runner

    async def go():
        s = session_module.Session(V9Runner())
        s.sid, s.tw_version = "S", 11

        async def call(method, path, timeout=None, once=False, **kwargs):
            assert path == session_module.FRONT_PATH, path
            return {"value": {"b": "com.example.other", "pid": 2}}
        s._call = call
        got = await s.bonus_tree(SHOP, 500, 1.0)
        assert got.source is None and "another app in front" in got.why
        assert s.front_seen is None  # (the planning of the next read is untouched)
        assert await s.front_app() == ("com.example.other", 2) and s.front_seen[0] == "com.example.other"
    run(go)


# ==== minor session.py:2350: the no-language retry gets what is left of the text read's limit ====

@pytest.mark.parametrize("first_takes,retried", [(0.15, True), (0.25, False)])
def test_the_ocr_retry_without_languages_has_only_the_time_left(state, monkeypatch, first_takes, retried):
    from test_204_languages import LINES as OCR_LINES, PickyRunner
    from tapwright.device import DeviceError

    class SlowPicky(PickyRunner):
        timeouts: list = []

        async def http(self, method, path, payload=None, timeout=30.0):
            if "/wda/tw/ocr" in path:
                self.timeouts.append(timeout)
                if "languages=" in path:
                    await asyncio.sleep(first_takes)
            return await super().http(method, path, payload, timeout)
    monkeypatch.setattr(session_module, "OCR_LANGUAGES", session_module.DEFAULT_OCR_LANGUAGES)
    monkeypatch.setattr(session_module, "OCR_LANGUAGES_SET", False)
    runner = SlowPicky()
    runner.timeouts = []
    runner.ocr_value = OCR_LINES

    async def go():
        s = session_module.Session(runner)
        await s.ensure()
        token = session_module.OCR_LIMIT.set(0.2)  # (a picture answer's text limit)
        try:
            if retried:
                assert (await s.read_text("accurate"))[0].text == "مرحبا Hello"
            else:
                with pytest.raises(DeviceError):
                    await s.read_text("accurate")
        finally:
            session_module.OCR_LIMIT.reset(token)
    run(go)
    assert len(runner.timeouts) == (2 if retried else 1), runner.timeouts
    if retried:
        assert runner.timeouts[1] <= 0.2 - 0.15 + 0.02, runner.timeouts  # (what was left, never the whole limit again)


# ==== minor fakes.py:444-445: the runner's text with no picture comes as production sends it (NoPicture, its text) ====

def test_a_read_whose_picture_is_missing_reads_its_text_once():
    from fakes import NO_PICTURE
    from test_picture_first_210 import PictureSession

    async def go():
        s = PictureSession()
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], NO_PICTURE
        d = make(s)
        stop, task = await started(d)
        s.calls.clear()
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert '"Groceries"' in r["text"] and daemon_module.VEIL_UNSEEN in r["text"], r["text"]
        assert s.calls.count("read_text") == 1, s.calls  # (the text the request read, never a second read)
    run(go)


def test_a_runner_that_cant_send_a_picture_is_read_for_its_text_alone():
    from fakes import OLD_RUNNER
    from test_picture_first_210 import PictureSession

    async def go():
        s = PictureSession()
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], OLD_RUNNER
        d = make(s)
        stop, task = await started(d)
        s.calls.clear()
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert '"Groceries"' in r["text"] and daemon_module.VEIL_UNSEEN in r["text"], r["text"]
        assert s.calls.count("read_text") == 1, s.calls  # (the request was refused before any reading)
    run(go)


# ==== last review M1: step by step, the words as written before folded at each, so a folded exact match beats a partial one ====

def test_a_folded_exact_text_match_beats_a_partial_match_as_written():
    """The agent leaves out the hamza (سال for a button سأل); a message's words hold سال as a part (رسالة جديدة)."""
    def el(ref, label, y, actions=("tap",), role="Button"):
        return ui.Element(ref=ref, role=role, label=label, rect=(20.0, y, 200.0, 40.0), actions=actions)
    items = [el("e1", "سأل", 100), el("e2", "رسالة جديدة", 200, actions=(), role="StaticText")]
    assert getattr(ui.resolve(items, ui.Target(text="سال")), "ref", None) == "e1"
    # the words as written still come first within a step: an exact سال beside an exact سأل is the one meant
    both = [el("e1", "سأل", 100), el("e3", "سال", 300)]
    assert getattr(ui.resolve(both, ui.Target(text="سال")), "ref", None) == "e3"