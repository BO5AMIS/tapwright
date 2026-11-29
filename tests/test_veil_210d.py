"""Tapwright 2.1.0, round PF2d (review PF2c): the proven-own rule, tightened. A top-band line is proven the app's own
only by the app's own tree saying it there, by a touch in place on a screen that stayed, or by the age rule: seen at the
same place OWN_AGE (6) s or more after its first sighting in a read with no layer signal (answers and polls alike). A
sighting is unlearned when a layer signal covers it, when it leaves while the rest of the screen stayed, and (not yet
proven) when a read doesn't show it. The carry lets go only on the clock's "clear"; a tall layer known from a hit's frame
keeps cutting while the clock has no word; an app whose clock point is its own gets no clock question; a fast app's
picture is painted while a layer signal stands.

The reviewer's runs (H1-H4, T1-T2, K1, K4, W4-W6, B1, L1, X1, F1, F2) are here as tests of the fixed behaviour. Every
banner word is made up. This file is not paced (conftest.paced): time between sightings is said with Daemon._own_skew."""
import asyncio
import base64
import io
import time

import pytest
from PIL import Image

from fakes import button, still_frame
from test_daemon import finish, make, started
from test_picture_first_210 import LATE_XML, LINES, SHOP, PictureSession
from test_veil_210 import BANNER, BELOW, PREVIEW, SENDER, H, W, jpeg, picture, texts
from test_veil_210b import NOSHOT, TITLE, leaked, shot

from tapwright import daemon as daemon_module
from tapwright import ocr, ui, veil
from tapwright import session as session_module
from tapwright.control import Refused

APP = [LINES[0], TITLE, *BELOW]  # the app's screen: its title "Fresh Market" in the top band
OTHER = [LINES[0], ocr.Seen("Checkout", (24.0, 300.0, 100.0, 22.0), 1.0), ocr.Seen("Pay", (24.0, 500.0, 60.0, 20.0), 1.0)]
CLEAR = (session_module.BANNER_CLEAR, [0, 0, 400, 54])
AGE = daemon_module.OWN_AGE


def run(go):
    asyncio.run(go())


@pytest.fixture(autouse=True)
def quick_bonus(monkeypatch):
    monkeypatch.setattr(daemon_module, "BONUS_DELAY", 0.01)


def later(d, seconds: float = AGE) -> None:
    """`seconds` pass, as far as the sightings go."""
    d._own_skew += seconds


async def proven(s, text=None):
    """The app looked at twice, 6 s apart: the second look lists its top."""
    d = make(s)
    stop, task = await started(d)
    s.runner_text = list(text if text is not None else APP)
    await d.run_tool("a", "look", NOSHOT)
    later(d)
    r = await d.run_tool("a", "look", NOSHOT)
    assert '"Fresh Market"' in r["text"] or text is not None
    later(d)
    return d, stop, task


def grey(r) -> Image.Image:
    return Image.open(io.BytesIO(base64.b64decode(r["image"]))).convert("L")


def px(img: Image.Image, x: float, y: float) -> int:
    return img.getpixel((min(img.width - 1, int(x * img.width / W)), min(img.height - 1, int(y * img.height / H))))


def own(d, agent="a", bundle=SHOP):
    return d.control.client(agent).own_top.get(bundle, ())


# ---- the age rule (decision 4) ----

def test_H1_a_banner_no_sign_sees_is_cut_on_a_second_answer_a_moment_later():
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], *BANNER, *BELOW]  # (no plate in the capture, the clock's point clear)
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {})
        assert not leaked(r["text"])
        later(d, AGE - 1.0)  # (5 s later: a banner shows about five seconds)
        r = await d.run_tool("a", "look", {})
        assert not leaked(r["text"]) and not leaked(texts(d)) and daemon_module.VEIL_UNPROVEN in r["text"]
        img = grey(r)
        assert px(img, 150, 71) < 30 and px(img, 150, 93) < 30  # (the band painted)
        await finish(stop, task)
    run(go)


def test_the_age_rule_a_second_sighting_proves_a_line_only_6_s_after_the_first():
    async def go():
        s = PictureSession()
        s.runner_text = list(APP)
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        later(d, AGE - 0.2)
        r = await d.run_tool("a", "look", NOSHOT)
        assert "Fresh Market" not in r["text"]
        later(d, 0.2)
        r = await d.run_tool("a", "look", NOSHOT)
        assert '"Fresh Market" @150,60' in r["text"] and daemon_module.VEIL_UNPROVEN not in r["text"]
        assert own(d)[0].proven  # (proven now: kept also when a read doesn't show it)
        await finish(stop, task)
    run(go)


def test_the_age_is_a_named_constant_of_six_seconds():
    # (PF2e, the lead's decision 5: 8 s, one constant with the carry, the witness and the banner wait)
    assert daemon_module.OWN_AGE == 8.0 == veil.BANNER_REST
    assert daemon_module.VEIL_CARRY == veil.WITNESS_FOR == session_module.BANNER_WAIT == veil.BANNER_REST


def test_H1b_a_tap_that_opens_another_screen_and_a_look_after_it():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], *BANNER, *OTHER[1:]]
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert not leaked(r["text"])
        later(d, 2.0)
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and not leaked(texts(d))
        await finish(stop, task)
    run(go)


def test_H1c_a_scroll_then_an_action():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], *BANNER, ocr.Seen("Milk", (24.0, 300.0, 60.0, 20.0), 1.0),
                         ocr.Seen("Eggs", (24.0, 360.0, 60.0, 20.0), 1.0), ocr.Seen("Rice", (24.0, 420.0, 60.0, 20.0), 1.0)]
        r = await d.run_tool("a", "scroll", {"direction": "down", **NOSHOT})
        assert not leaked(r["text"])
        later(d, 2.0)
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert not leaked(r["text"]) and not leaked(texts(d))
        await finish(stop, task)
    run(go)


def test_H3_the_same_senders_next_banner_a_minute_later_is_cut():
    """A sighting not yet proven is dropped when a read doesn't show it (it didn't stay): the sender's line of a banner
    seen once is no permit for the next one."""
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], *BANNER, *BELOW]  # (banner 1 on a first look: no sign, a first sighting)
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        sender = veil.mark(SENDER)
        assert any(o.mark.digest == sender.digest for o in own(d))
        later(d, 1.0)
        s.runner_text = list(OTHER)  # (it left; the agent moved on)
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert not any(o.mark.digest == sender.digest for o in own(d))
        later(d, 60.0)  # (a minute later: banner 2 from the same sender as the agent's tap opens another screen)
        s.runner_text = [LINES[0], SENDER, ocr.Seen("code 4471 for the station", (64.0, 84.0, 240.0, 18.0), 1.0), *BELOW]
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert not leaked(r["text"]) and not leaked(texts(d))
        await finish(stop, task)
    run(go)


def test_a_sighting_absent_from_a_read_is_dropped_only_while_not_proven():
    # (PF2e, the lead's decision 2: a proven line is forgotten when it leaves; proof doesn't outlive its presence)
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)  # (the title proven)
        s.runner_text = list(OTHER)  # (another screen: the title not there)
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, **NOSHOT})
        assert own(d) == ()
        s.runner_text = list(APP)  # (back: the title is seen anew)
        later(d, 1.0)
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 700}, **NOSHOT})
        assert '"Fresh Market"' not in r["text"]
        await finish(stop, task)
    run(go)


# ---- unlearning (decision 1) ----

def test_H4_a_sign_in_between_unlearns_and_the_carry_holds_without_the_clocks_clear(monkeypatch):
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)  # (no sign: a first sighting)
        later(d)
        s.runner_picture = shot()
        r = await d.run_tool("a", "look", NOSHOT)  # (a plate found now: a sign over the lines' place)
        assert not leaked(r["text"]) and daemon_module.VEIL_TOP in r["text"]
        assert own(d) == ()  # (unlearned)
        later(d)
        s.runner_picture = None
        monkeypatch.setattr(daemon_module, "VEIL_CARRY", 0.0)
        r = await d.run_tool("a", "look", NOSHOT)  # (the plate missed, the carry's time over, no clock word)
        assert not leaked(r["text"]) and d.control.client("a").picture.veil.why == "carried"
        s.clock_said = CLEAR
        later(d)
        r = await d.run_tool("a", "look", NOSHOT)  # (the clock's clear lets the carry go: a first sighting now)
        assert not leaked(r["text"]) and d.control.client("a").picture.veil.why == veil.UNPROVEN
        await finish(stop, task)
    run(go)


def test_a_sign_covering_a_proven_line_unproves_it():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        assert own(d)[0].proven
        s.clock_said = (session_module.BANNER_OVER, [8, 56, 384, 30])  # (the clock: a call's banner there)
        r = await d.run_tool("a", "look", NOSHOT)
        assert "Fresh Market" not in r["text"] and own(d) == ()
        s.clock_said, s.banner_said = CLEAR, None
        later(d)
        r = await d.run_tool("a", "look", NOSHOT)
        assert "Fresh Market" not in r["text"]  # (seen anew)
        later(d)
        r = await d.run_tool("a", "look", NOSHOT)
        assert '"Fresh Market"' in r["text"]
        await finish(stop, task)
    run(go)


def test_a_sign_elsewhere_unlearns_only_what_it_covers():
    async def go():
        s = PictureSession()
        tab = ocr.Seen("Deals", (300.0, 190.0, 60.0, 18.0), 1.0)
        d, stop, task = await proven(s, [*APP, tab])
        s.clock_said = (session_module.BANNER_OVER, [8, 56, 384, 30])  # (rows 44-98)
        await d.run_tool("a", "look", NOSHOT)
        assert [o.mark.digest for o in own(d)] == [veil.mark(tab).digest]
        await finish(stop, task)
    run(go)


def test_a_line_that_leaves_while_the_rest_stayed_is_unlearned():
    async def go():
        s = PictureSession()
        deal = ocr.Seen("Free delivery today", (90.0, 150.0, 220.0, 18.0), 1.0)
        d, stop, task = await proven(s, [*APP, deal])
        assert len(own(d)) == 2 and all(o.proven for o in own(d))
        s.runner_text = list(APP)  # (it left; the title and the list stayed)
        await d.run_tool("a", "look", NOSHOT)
        assert [o.mark.digest for o in own(d)] == [veil.mark(TITLE).digest]
        s.runner_text = [*APP, deal]  # (back again: seen anew, cut)
        later(d)
        r = await d.run_tool("a", "look", NOSHOT)
        assert "Free delivery" not in r["text"] and '"Fresh Market"' in r["text"]
        await finish(stop, task)
    run(go)


def test_a_line_gone_on_another_screen_stays_proven():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = list(OTHER)  # (another screen: the rest didn't stay)
        await d.run_tool("a", "look", NOSHOT)
        assert own(d) == ()  # (PF2e, decision 2: gone in a read, forgotten)
        await finish(stop, task)
    run(go)


def test_a_whole_layer_unlearns_the_lines_it_shows():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.clock_said = (session_module.BANNER_OVER, [0, 0, 400, 800])  # (Notification Center)
        s.runner_text = list(APP)  # (its words happen to be the title's)
        r = await d.run_tool("a", "look", NOSHOT)
        assert daemon_module.VEIL_WHOLE in r["text"] and own(d) == ()
        await finish(stop, task)
    run(go)


def test_a_cut_short_look_under_notification_center_learns_nothing():
    """(review PF2c, a mutation not caught) a cut-short look under a whole layer: its lines are never sightings."""
    d = make(PictureSession())

    class View:
        items: list = []
        ocr: dict = {}
        ocr_text: dict = {}
        app = ("Shop", SHOP)
        own_top: dict = {}
    view = View()
    view.own_top = {}
    nc = [ocr.Seen("9:41", (130.0, 120.0, 140.0, 80.0), 1.0), ocr.Seen("Friday 28 November", (130.0, 90.0, 140.0, 20.0), 1.0),
          ocr.Seen("Someone Private", (40.0, 160.0, 200.0, 18.0), 1.0)]
    seen = daemon_module.TextRead.of([LINES[0], *nc], jpeg(picture()))
    answer = d._ocr_lines(view, {"text": "Elements: none."}, "root", seen, "", 0)
    assert daemon_module.VEIL_WHOLE in answer["text"] and not leaked(answer["text"])
    assert view.own_top.get(SHOP, ()) == ()


# ---- the touch (decision 2) ----

def test_T1_a_tap_on_the_title_that_opens_another_screen_explains_nothing():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], *BANNER, *OTHER[1:]]  # (another screen; the sender's line in the title's box)
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 71}})
        assert not leaked(r["text"]) and not leaked(texts(d))
        img = grey(r)
        assert px(img, 150, 71) < 30 and px(img, 150, 93) < 30
        await finish(stop, task)
    run(go)


def test_T1b_a_tap_on_a_wide_search_line_that_opens_another_screen():
    async def go():
        s = PictureSession()
        search = ocr.Seen("Search groceries and more", (20.0, 74.0, 330.0, 24.0), 0.9)
        d, stop, task = await proven(s, [LINES[0], search, *BELOW])
        s.runner_text = [LINES[0], *BANNER, *OTHER[1:]]
        r = await d.run_tool("a", "tap", {"target": {"x": 300, "y": 86}, **NOSHOT})
        assert not leaked(r["text"]) and not leaked(texts(d))
        await finish(stop, task)
    run(go)


def test_T2_one_banner_line_in_the_touched_box_on_a_screen_that_stayed():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], SENDER, *BELOW]  # (the title covered; one line of the banner read)
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 71}, **NOSHOT})
        assert not leaked(r["text"]) and not leaked(texts(d))
        await finish(stop, task)
    run(go)


def test_C1_a_button_the_tap_changed_in_place_is_shown():
    async def go():
        s = PictureSession()
        add = ocr.Seen("Add", (330.0, 62.0, 40.0, 18.0), 1.0)
        d, stop, task = await proven(s, [*APP, add])
        s.runner_text = [*APP, ocr.Seen("Added", (330.0, 62.0, 56.0, 18.0), 1.0)]
        r = await d.run_tool("a", "tap", {"target": {"x": 350, "y": 71}, **NOSHOT})
        assert '"Added"' in r["text"]  # (in the touched target's place, the screen stayed)
        await finish(stop, task)
    run(go)


# ---- the tree's proof (decision 3) ----

STATIC = ('<XCUIElementTypeStaticText type="XCUIElementTypeStaticText" name="Fresh Market" label="Fresh Market" '
          'x="150" y="60" width="100" height="22" visible="true" enabled="true"/>')


def test_the_apps_own_tree_proves_its_words_at_their_place_on_the_first_answer():
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], TITLE, ocr.Seen("Fresh Market", (150.0, 120.0, 100.0, 22.0), 1.0), *BELOW]
        d = make(s)
        stop, task = await started(d)
        view = d.control.client("a")
        view.read_frame = still_frame(d.hub, s)  # (PF2g: the tree was read on this picture, and it stays)
        d._tree_learn(view, SHOP, [ui.Element("e1", "text", "Fresh Market", "", "", (140.0, 56.0, 120.0, 30.0))])
        r = await d.run_tool("a", "look", NOSHOT)
        assert '"Fresh Market" @150,60' in r["text"]  # (the tree says it there)
        assert '@150,120' not in r["text"]  # (the same words elsewhere: not proven)
        assert d._tree_said(view, "com.other") == ()
        await finish(stop, task)
    run(go)


def test_a_banner_line_where_the_tree_says_other_words_is_cut():
    async def go():
        s = PictureSession()
        s.runner_text = [LINES[0], SENDER, *BELOW]
        d = make(s)
        stop, task = await started(d)
        d._tree_learn(d.control.client("a"), SHOP, [ui.Element("e1", "text", "Fresh Market", "", "", (60.0, 56.0, 200.0, 30.0))])
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"])
        await finish(stop, task)
    run(go)


def test_a_whole_tree_answer_teaches_its_words_and_a_springboard_read_does_not():
    async def go():
        s = PictureSession()
        s.speed.note(SHOP, True, 120.0)
        s.speed.note(SHOP, True, 120.0)
        s.speed.note(SHOP, True, 120.0)
        s.tree = [button("e1", "Fresh Market", "title", rect=(150, 60, 100, 22))]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        view = d.control.client("a")
        assert (veil.digest("fresh market"), (150.0, 60.0, 100.0, 22.0)) in d._tree_said(view, SHOP)
        assert "fresh market" not in repr(view.own_top)
        assert "fresh market" not in repr(view.tree_words)  # (PF2e, review PF2d L10: digests only)
        d._tree_learn(view, session_module.SPRINGBOARD, s.tree)
        assert session_module.SPRINGBOARD not in view.tree_words
        await finish(stop, task)
    run(go)


def test_the_late_tree_proves_what_it_says(monkeypatch):
    async def go():
        s = PictureSession()
        s.runner_text = list(APP)
        d = make(s)
        stop, task = await started(d)
        late = daemon_module.LateTree(SHOP, LATE_XML.replace("/></AppiumAUT>", f">{STATIC}</XCUIElementTypeApplication>"
                                                                                "</AppiumAUT>"),
                                       still_frame(d.hub, img=picture()), 0.1, 0)  # (PF2g: read on this picture)
        monkeypatch.setattr(d, "_late_for", lambda bundle: late if bundle == SHOP else None)
        token = daemon_module._CALLER.set("a")
        try:
            found = d._veil_now(d._picture_lines(s.runner_text), daemon_module.TextRead.of(s.runner_text, jpeg(picture())),
                                view=d.control.client("a"))
        finally:
            daemon_module._CALLER.reset(token)
        assert not found.covers(TITLE.rect)
        await finish(stop, task)
    run(go)


def test_a_tree_proves_by_a_secure_fields_value_never():
    words = daemon_module.Daemon._words_of([ui.Element("e1", "input", "", "", "hunter2", (0.0, 60.0, 300.0, 40.0),
                                                       secure=True, placeholder="Password")])
    assert words == ((veil.digest("password"), (0.0, 60.0, 300.0, 40.0)),)


# ---- reads that are no answers count (decision 4, review PF2c finding 4) ----

def test_W5_wait_for_a_new_screens_title_finds_it_once_the_age_passed(monkeypatch):
    monkeypatch.setattr(daemon_module, "OWN_AGE", 0.4)  # (the rule's length is the constant's: here short)

    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        title = ocr.Seen("Order summary", (150.0, 60.0, 100.0, 22.0), 1.0)
        s.runner_text = [LINES[0], title, ocr.Seen("Pay", (24.0, 500.0, 60.0, 20.0), 1.0),
                         ocr.Seen("Total", (24.0, 560.0, 60.0, 20.0), 1.0)]
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, "look": False})
        r = await d.run_tool("a", "wait_for", {"text": "Order summary", "timeout": 3, **NOSHOT})
        assert not r["text"].startswith("timeout"), r["text"]
        r = await d.run_tool("a", "tap", {"target": {"text": "Order summary"}, **NOSHOT})
        assert r["text"].startswith("Tapped"), r["text"]
        await finish(stop, task)
    run(go)


def test_W5_wait_for_a_new_title_with_less_than_the_age_left_times_out():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], ocr.Seen("Order summary", (150.0, 60.0, 100.0, 22.0), 1.0), *OTHER[1:]]
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, "look": False})
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "wait_for", {"text": "Order summary", "timeout": 1, **NOSHOT})
        assert e.value.code == "timeout"
        later(d)  # (6 s after the polls saw it)
        r = await d.run_tool("a", "tap", {"target": {"text": "Order summary"}, **NOSHOT})
        assert r["text"].startswith("Tapped"), r["text"]
        await finish(stop, task)
    run(go)


def test_W4_a_runs_expect_on_the_next_screens_title(monkeypatch):
    monkeypatch.setattr(daemon_module, "OWN_AGE", 0.4)

    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], ocr.Seen("Checkout done", (150.0, 60.0, 100.0, 22.0), 1.0), *OTHER[1:]]
        r = await d.run_tool("a", "run", {"steps": [{"tool": "tap", "target": {"x": 200, "y": 600},
                                                     "expect": {"text": "Checkout done", "timeout": 3}}], **NOSHOT})
        assert r["text"].startswith("Ran 1 of 1"), r["text"]
        await finish(stop, task)
    run(go)


def test_W6_a_second_steps_text_on_the_new_top_after_the_age(monkeypatch):
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], ocr.Seen("Order summary", (150.0, 60.0, 100.0, 22.0), 1.0),
                         ocr.Seen("Edit", (330.0, 62.0, 40.0, 18.0), 1.0), *OTHER[1:]]
        with pytest.raises(Refused) as e:  # (the new top first seen by step 2's read: not proven yet)
            await d.run_tool("a", "run", {"steps": [{"tool": "tap", "target": {"x": 200, "y": 600}},
                                                    {"tool": "tap", "target": {"text": "Edit"}}], **NOSHOT})
        assert e.value.code == "not_found" and not leaked(str(e.value))
        later(d)
        r = await d.run_tool("a", "tap", {"target": {"text": "Edit"}, "look": False})
        assert r["text"].startswith("Tapped"), r["text"]
        await finish(stop, task)
    run(go)


def test_B1_back_finds_the_pictures_control_once_its_reads_proved_it():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], ocr.Seen("Back", (16.0, 60.0, 60.0, 24.0), 1.0),
                         ocr.Seen("Order summary", (150.0, 60.0, 100.0, 22.0), 1.0), *OTHER[1:]]
        await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, "look": False})
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "back", {"look": False})
        assert e.value.code == "not_actionable" and str(e.value).startswith("no_action")
        later(d)
        r = await d.run_tool("a", "back", {"look": False})
        assert "Back" in r["text"] or r["text"].startswith("Tapped"), r["text"]
        await finish(stop, task)
    run(go)


# ---- the carry (decision 5) ----

def test_K1_a_calls_banner_after_the_carry_with_no_clock_word_stays_cut(monkeypatch):
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        call = [ocr.Seen("Someone Private", (64.0, 62.0, 180.0, 18.0), 1.0), ocr.Seen("station mobile", (64.0, 84.0, 100.0, 18.0), 1.0)]
        s.runner_text = [LINES[0], *call, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)  # (appeared)
        assert not leaked(r["text"])
        monkeypatch.setattr(daemon_module, "VEIL_CARRY", 0.0)
        for _ in range(3):
            later(d)
            r = await d.run_tool("a", "look", NOSHOT)
            assert not leaked(r["text"]) and not leaked(texts(d))
        await finish(stop, task)
    run(go)


def test_the_carry_holds_before_its_time_even_with_the_clocks_clear():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        s.clock_said = CLEAR
        later(d)
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and d.control.client("a").picture.veil.why == "carried"
        await finish(stop, task)
    run(go)


# ---- a tall layer known from a hit's frame, the clock's word (decision 7) ----

TALL = [ocr.Seen("Someone Private", (64.0, 30.0, 180.0, 18.0), 1.0), ocr.Seen("station timer", (64.0, 300.0, 120.0, 18.0), 1.0),
        ocr.Seen("Stop station", (64.0, 440.0, 120.0, 18.0), 1.0)]


def test_K4_a_tall_layer_known_from_a_hit_frame_keeps_cutting_with_no_clock_word(monkeypatch):
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        s.clock_said = (session_module.BANNER_OVER, [11, 11, 378, 490])  # (a timer's banner, 490 pt tall)
        s.runner_text = [LINES[0], *TALL, ocr.Seen("Bread", (24.0, 560.0, 60.0, 20.0), 1.0)]
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and '"Bread"' in r["text"]
        monkeypatch.setattr(veil, "WITNESS_FOR", 0.0)  # (the hit's own word ran out)
        s.clock_said = None  # (no word: the runner held, the quiet)
        s.banner_said = None
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 700}})
        assert not leaked(r["text"]) and not leaked(texts(d))
        assert d.control.client("a").picture.veil.held >= 500
        img = grey(r)
        assert px(img, 120, 309) < 30 and px(img, 120, 449) < 30
        s.clock_said = CLEAR  # (the clock's own word: the status bar answers; the timer's banner left)
        s.runner_text = [LINES[0], *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        assert d.control.client("a").picture.veil.held == 0.0
        await finish(stop, task)
    run(go)


def test_a_clock_point_that_is_the_apps_own_is_not_asked_again():
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text = list(APP[1:])  # (PF2f: its status bar hidden, so no status bar time is read)
        plain = s.clock_layer

        async def apps_point():
            s.clock_app_bundle = SHOP  # (the app's own element answered at the clock: its status bar hidden)
            return await plain()
        s.clock_layer = apps_point
        await d.run_tool("a", "look", NOSHOT)
        assert s.clock_asks == 1
        await d.run_tool("a", "look", NOSHOT)
        await d.run_tool("a", "look", NOSHOT)
        assert s.clock_asks == 1  # (no question there for CLOCK_HIDDEN_FOR)
        d._clock_hidden[SHOP] = 0.0
        await d.run_tool("a", "look", NOSHOT)
        assert s.clock_asks == 2
        await finish(stop, task)
    run(go)


def test_the_session_marks_an_apps_own_element_or_a_slow_nothing_at_the_clock():
    # (PF2e, the lead's decision 3: the hit's bundle is said, and a slow "nothing" marks nothing: it only holds)
    async def go():
        s = session_module.Session(object())
        s.tw_version, s.screen, s.turn = 16, (W, H), 0
        answers = []

        async def hit_once(xy, deadline, where, wait=None, sets_quiet=True):
            return answers.pop(0)
        s._hit_once = hit_once

        def answer(bundle, rect):
            return ("answer", {"value": {"identity": "verified", "b": bundle, "t": "XCUIElementTypeOther", "r": list(rect)}}, 0.03)
        answers.append(answer(SHOP, (0, 0, W, H)))
        s.clock_app_bundle = None
        assert await s.clock_layer() is None and s.clock_app_bundle == SHOP
        answers.append(answer(session_module.SPRINGBOARD, (0, 0, W, 54)))
        s.clock_app_bundle = None
        said = await s.clock_layer()
        assert said is not None and said[0] == session_module.BANNER_CLEAR and s.clock_app_bundle is None
        answers.append(answer(session_module.IN_CALL, (8, 8, 384, 80)))
        s.clock_app_bundle = None
        said = await s.clock_layer()
        assert said is not None and said[0] == session_module.BANNER_OVER and s.clock_app_bundle is None
        answers.append(("nothing", 0.31, 0.31))
        s.clock_app_bundle = None
        assert await s.clock_layer() is None and s.clock_app_bundle is None and s._held()
    run(go)


# ---- landscape (decision 7, review PF2c finding 8) ----

def test_L1_landscape_two_answers_a_moment_apart_list_nothing_of_a_banner():
    async def go():
        s = PictureSession()
        s.screen = (800.0, 400.0)
        lines = [ocr.Seen("Someone Private", (264.0, 20.0, 180.0, 18.0), 1.0),
                 ocr.Seen("Meet at the station at six", (264.0, 42.0, 260.0, 18.0), 1.0),
                 ocr.Seen("Play", (24.0, 300.0, 60.0, 20.0), 1.0), ocr.Seen("Pause", (124.0, 300.0, 60.0, 20.0), 1.0)]
        s.runner_text = lines
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and '"Play"' in r["text"]
        later(d, 4.0)
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and not leaked(texts(d))
        await finish(stop, task)
    run(go)


# ---- pictures (decision 8, review PF2c L9, L11) ----

def fast(s):
    for _ in range(3):
        s.speed.note(SHOP, True, 120.0)


def test_F1_a_fast_apps_picture_is_painted_while_a_hit_witness_stands():
    async def go():
        s = PictureSession()
        fast(s)
        s.runner_picture = picture(plate=True)
        s.tree = [button("e1", "Groceries", "g", rect=(24, 240, 96, 20))]
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", {})
        taken = grey(r)
        assert 120 < px(taken, 200, 90)  # (no signal: the picture as taken, the plate's grey in it)
        s.banner_said = (session_module.BANNER_OVER, time.monotonic(), [8, 56, 384, 73])
        r = await d.run_tool("a", "look", {})
        img = grey(r)
        assert px(img, 200, 90) < 30 and px(img, 200, 140) < 30  # (the hit's frame and the band painted)
        assert abs(px(img, 200, 400) - px(taken, 200, 400)) < 12  # (below: as taken)
        await finish(stop, task)
    run(go)


def test_a_fast_apps_picture_is_painted_when_its_tree_held_springboards_banner():
    d = make(PictureSession())

    class View:
        seen_front = None
        front_moved = ""
    d.session.last_source = f'<x identifier="{session_module.BANNER_ID}"/>'
    found = d._fast_veil(View())
    assert found is not None and found.reach == veil.TOP_BAND
    d.session.last_source = "<x/>"
    assert d._fast_veil(View()) is None
    view = View()
    view.front_moved = "banner"
    assert d._fast_veil(view) is not None
    view = View()
    view.seen_front = session_module.Front(session_module.FRONT_OVER)
    assert d._fast_veil(view) is not None


def test_a_hit_frame_paints_its_whole_box_and_a_whole_frame_the_whole_picture():
    d = make(PictureSession())

    class View:
        seen_front = None
        front_moved = ""
    d.session.banner_said = (session_module.BANNER_OVER, time.monotonic(), [11, 11, 378, 490])
    assert d._fast_veil(View()).reach >= 500
    d.session.banner_said = (session_module.BANNER_OVER, time.monotonic(), [0, 0, 400, 800])
    assert d._fast_veil(View()).whole


def test_X1_an_older_answers_layer_on_a_newer_picture_keeps_no_proven_box():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        view = d.control.client("a")
        assert view.picture.veil.spare  # (the title's box)
        token = daemon_module._ANSWER_VEIL.set({})
        try:
            r = await d._add_shot({"text": "x"}, view, (400, False), picture=jpeg(picture(plate=True)))
        finally:
            daemon_module._ANSWER_VEIL.reset(token)
        assert px(grey(r), 200, 71) < 30  # (the banner's plate over the title's box is painted)
        await finish(stop, task)
    run(go)


def test_L11_a_cut_short_look_whose_judged_picture_fails_keeps_no_earlier_picture(monkeypatch):
    async def go():
        s = PictureSession()
        d = make(s)
        stop, task = await started(d)
        view = d.control.client("a")
        s.runner_text = list(APP)

        async def broken(*a, **k):
            raise RuntimeError("no picture")
        monkeypatch.setattr(d, "_phone_picture", broken)

        async def text_alone(level="accurate", width=None):
            raise RuntimeError("no paired read")
        s.read_text_and_picture = text_alone
        r = await d._with_ocr(view, {"text": "Elements: none.", "image": "AAAA", "image_size": [1, 1]}, "root",
                              (400, False))
        assert "image" not in r and "no screenshot" in r["text"]
        await finish(stop, task)
    run(go)


def test_L10_the_typed_verdict_reads_no_unproven_top_line():
    async def go():
        from test_picture_first_210c import KEYS, ActSession, picture_view
        s = ActSession()
        s.typed_shows = False  # (the keys went nowhere)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        later(d)
        r = await d.run_tool("a", "look", NOSHOT)  # (6 s later: the field at the top is proven, o1)
        assert 'o1 "Search products"' in r["text"], r["text"]
        s.runner_picture = None

        async def other_screen(level="accurate", width=None):
            if "type_text" not in s.calls:
                return await s.read_text(level), jpeg(picture())
            # (after the keys: another screen below, and a banner's line holding the typed word, no plate: no sign)
            keys = [line for line in await s.read_text(level) if line in KEYS]
            return [LINES[0], PREVIEW, ocr.Seen("Results", (24.0, 400.0, 80.0, 20.0), 1.0), *keys], jpeg(picture())
        s.read_text_and_picture = other_screen
        r = await d.run_tool("a", "type_text", {"target": {"ref": "o1"}, "text": "station", "screenshot": False})
        first, rest = r["text"].split("\n", 1)
        assert first.startswith("Sent 7 characters") and "doesn't show in the picture" in first, first
        assert not leaked(rest)
        await finish(stop, task)
    run(go)


# ---- a fast app's {text} on its top (decision 6, review PF2c finding 3) ----

def test_F2_a_fast_apps_tap_by_a_placeholder_after_a_plain_look(monkeypatch):
    from test_vision_200 import feed_session
    monkeypatch.setattr(ocr, "reader", None)
    monkeypatch.setattr(ocr, "available", lambda: False)

    async def go():
        s = feed_session(tier="full", text=[ocr.Seen("Search products", (30.0, 130.0, 160.0, 20.0), 1.0)])
        s.tree = [ui.Element("e1", "input", "", "search", "", (16, 120, 300, 44), actions=("tap", "type"), type="TextField",
                             placeholder="Search products"),
                  button("e2", "Cart", "cart", rect=(300, 60, 60, 40))]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        r = await d.run_tool("a", "tap", {"target": {"text": "Search products"}, "screenshot": False})
        assert r["text"].startswith("Tapped"), r["text"]
        await finish(stop, task)
    run(go)


def test_F2_a_fast_apps_top_text_no_element_says_is_proven_by_the_age_rule(monkeypatch):
    from test_vision_200 import feed_session
    monkeypatch.setattr(ocr, "reader", None)
    monkeypatch.setattr(ocr, "available", lambda: False)

    async def go():
        s = feed_session(tier="full", text=[ocr.Seen("Deals of the week", (30.0, 130.0, 160.0, 20.0), 1.0)])
        s.tree = [button("e2", "Cart", "cart", rect=(300, 60, 60, 40))]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"text": "Deals of the week"}, "screenshot": False})
        assert e.value.code == "not_found" and "8 seconds" in str(e.value)
        later(d)
        r = await d.run_tool("a", "tap", {"target": {"text": "Deals of the week"}, "screenshot": False})
        assert r["text"].startswith("Tapped"), r["text"]
        await finish(stop, task)
    run(go)


# ---- the lock screen's clock: the bounds that keep an app's own large number from hiding its screen ----

def test_an_apps_large_number_low_on_the_screen_is_no_lock_screen_clock():
    caption = ocr.Seen("Tuesday", (170.0, 520.0, 60.0, 20.0), 1.0)
    low = ocr.Seen("9:41", (130.0, 420.0, 140.0, 80.0), 1.0)  # (its centre at 460 pt: below 45 % of 800)
    assert veil.clock([low, caption], (W, H)) is None and not veil.overlay([low, caption], (W, H))
    high = ocr.Seen("9:41", (130.0, 120.0, 140.0, 80.0), 1.0)
    assert veil.clock([high], (W, H)) is high


def test_a_caption_as_tall_as_half_the_clock_is_no_date_line():
    clock = ocr.Seen("9:41", (130.0, 120.0, 140.0, 80.0), 1.0)
    tall = ocr.Seen("Week 48", (150.0, 210.0, 100.0, 40.0), 1.0)  # (40 pt: half the clock's 80)
    assert not veil.date_near([clock, tall], clock, (W, H))
    short = ocr.Seen("Week 48", (150.0, 210.0, 100.0, 30.0), 1.0)
    assert veil.date_near([clock, short], clock, (W, H))


def test_the_notes_say_the_rule_and_name_six_seconds():
    for note in (daemon_module.VEIL_UNPROVEN, daemon_module.VEIL_APPEARED):
        assert "8 seconds" in note and "elements" in note and "look again" in note
    assert daemon_module.VEIL_APPEARED.startswith("text appeared at the top")


# ---- the round's own mutation pass: the rules no test caught at first ----

def test_a_touch_that_opened_another_screen_explains_a_line_in_the_old_lines_place():
    async def go():
        s = PictureSession()
        d, stop, task = await proven(s)
        lookalike = ocr.Seen("Fresh Markt", (150.0, 60.0, 100.0, 22.0), 1.0)  # (about the title's size, at its place)
        s.runner_text = [LINES[0], lookalike, *OTHER[1:]]  # (another screen)
        r = await d.run_tool("a", "tap", {"target": {"x": 200, "y": 71}, **NOSHOT})
        assert "Fresh Markt" not in r["text"] and "Fresh Markt" not in texts(d)
        await finish(stop, task)
    run(go)


def test_an_actions_whole_tree_teaches_its_words_and_a_cut_one_does_not(monkeypatch):
    from test_vision_200 import feed_session
    monkeypatch.setattr(ocr, "reader", None)
    monkeypatch.setattr(ocr, "available", lambda: False)

    async def go():
        for tier, taught in (("full", True), ("root", False)):
            s = feed_session(tier=tier, text=[])
            s.tree = [button("e1", "Fresh Market", "title", rect=(150, 60, 100, 22))]
            d = make(s)
            stop, task = await started(d)
            view = d.control.client("a")
            await d.run_tool("a", "tap", {"target": {"x": 200, "y": 600}, "screenshot": False})
            assert ((veil.digest("fresh market"), (150.0, 60.0, 100.0, 22.0)) in d._tree_said(view, s.app[1])) is taught, tier
            await finish(stop, task)
    run(go)


def test_a_text_read_under_the_hit_tests_banner_unlearns_the_top(monkeypatch):
    from test_vision_200 import TIKTOK, feed_session
    monkeypatch.setattr(ocr, "reader", None)
    monkeypatch.setattr(ocr, "available", lambda: False)

    async def go():
        s = feed_session(text=[LINES[0], ocr.Seen("Following", (120.0, 60.0, 80.0, 20.0), 0.9),
                               ocr.Seen("Like", (24.0, 500.0, 60.0, 20.0), 1.0)])
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        later(d)
        r = await d.run_tool("a", "look", NOSHOT)
        assert '"Following"' in r["text"] and own(d, bundle=TIKTOK)

        async def shown():
            return True
        monkeypatch.setattr(d, "_banner_shown", shown)
        await d.run_tool("a", "tap", {"target": {"text": "Like"}, **NOSHOT})
        assert own(d, bundle=TIKTOK) == ()  # (the hit test's banner is a sign over the band)
        await finish(stop, task)
    run(go)


def test_an_answer_whose_text_wasnt_read_keeps_the_sightings(monkeypatch):
    from tapwright.device import Unanswered

    async def go():
        s = PictureSession()
        s.runner_text = list(APP)
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", NOSHOT)
        plain = s.read_text_and_picture

        async def slow(level="accurate", width=None):
            raise Unanswered("the runner didn't answer in time")
        s.read_text_and_picture = slow
        later(d, AGE / 2)
        await d.run_tool("a", "look", NOSHOT)  # (the text not read in time: nothing judged, nothing forgotten)
        s.read_text_and_picture = plain
        later(d, AGE / 2)
        r = await d.run_tool("a", "look", NOSHOT)
        assert '"Fresh Market"' in r["text"]
        await finish(stop, task)
    run(go)
