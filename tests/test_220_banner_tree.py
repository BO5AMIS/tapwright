"""2.2.0 round 4 (review 220c M1, M2): a notification banner (or a call's banner) as the TREE side lists it, SpringBoard's
(InCallService's) elements over the app, with privacy on and off.

M1: a read whose tree is SpringBoard's banner over the app proves nothing about the app: `wait_for`, a step's `if` and
`expect` never take a match (nor a `gone`) from it; the poll can't tell, and the wait goes on.
M2: an ordinary touch (`{label}`, `{id}`, a ref, a `{text}` matched in the list) on an element of such a banner is refused
`covered` with the `system: true` hint, nothing touched; also once the banner has left (a `{text}` of its words never
lands on the app under the banner's old spot). Control Center tiles are as in 2.0.3.
Round 5 (review 220d): M1, the same refusal for a banner the action's own read found (the agent's list never showed it);
L1, over the home screen too (its own icons and widgets as in 2.0.3); L2, L3, the words of a wait a banner kept from
deciding.

The fake session doesn't model Session._source's banner wait (privacy on waits up to 8 s): each case is what the agent
gets once a read returns SpringBoard's banner tree (with privacy off at once, with privacy on after a banner outstayed
the wait)."""
import asyncio

import pytest
from fakes import button
from test_daemon import finish, make, started
from test_round_s2b_203 import system_over_the_shop
from test_touch_other_app_203 import HOME, SHOP, run

from tapwright import daemon as daemon_module
from tapwright import session as session_module
from tapwright import ui
from tapwright.ceiling import Ceiling
from tapwright.control import Refused

ROW = (8, 70, 414, 50)
WORDS = "Saved: your order"
MODES = {"on": Ceiling(privacy="on"), "off": Ceiling(privacy="off")}


@pytest.fixture(autouse=True)
def quick_banner(monkeypatch):
    """As test_touch_other_app_203's: a short banner wait, and no text read from pictures on this computer."""
    monkeypatch.setattr(session_module, "BANNER_WAIT", 0.04)
    monkeypatch.setattr(session_module, "BANNER_POLL", 0.01)
    from tapwright import ocr
    monkeypatch.setattr(ocr, "reader", None)
    monkeypatch.setattr(ocr, "available", lambda: False)


def banner_tree(rows=None, source=None):
    s = system_over_the_shop(rows or [button("e1", WORDS, session_module.BANNER_ID, rect=ROW)])
    s.last_source = source if source is not None else f'<x identifier="{session_module.BANNER_ID}"/>'
    return s


async def looked(s, mode):
    d = make(s)
    d.ceiling = MODES[mode]
    stop, task = await started(d)
    r = await d.run_tool("a", "look", {"screenshot": False})
    return d, stop, task, r


def app_back(s):
    """The banner has gone: the front route names the shop again and the hit test at the top answers the shop."""
    s.front, s.in_front, s.foreground = (SHOP[1], 7), [SHOP[1]], SHOP[1]
    s.hit = lambda x, y: {"t": "XCUIElementTypeOther", "r": [0, 0, 430, 932], "b": SHOP[1], "identity": "verified"}


async def refused(d, name, args) -> Refused:
    with pytest.raises(Refused) as e:
        await d.run_tool("a", name, args)
    return e.value


# ---- M1: polls over a banner tree ----

@pytest.mark.parametrize("mode", ["on", "off"])
@pytest.mark.parametrize("args", [{"text": "Saved"}, {"label": WORDS}, {"id": session_module.BANNER_ID}],
                         ids=["text", "label", "id"])
def test_m1_wait_for_never_meets_a_banner_trees_element(mode, args):
    async def go():
        s = banner_tree()
        d, stop, task, r = await looked(s, mode)
        assert WORDS in r["text"]  # (the answer lists it: the fake read it as it is)
        e = await refused(d, "wait_for", {**args, "timeout": 1, "look": False})
        assert e.code == "timeout" and "banner was over the app" in str(e), str(e)
        assert daemon_module.unread(e)  # (a run's step stops `timeout` on it, never expect_failed)
        assert s.sent == []
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("mode", ["on", "off"])
def test_m1_wait_for_gone_isnt_met_while_a_banner_tree_covers_the_app(mode):
    async def go():
        s = banner_tree()
        d, stop, task, _ = await looked(s, mode)
        # the app's own title isn't in SpringBoard's tree: that proves nothing about it
        e = await refused(d, "wait_for", {"text": "Fresh Market", "gone": True, "timeout": 1, "look": False})
        assert e.code == "timeout", str(e)
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("mode", ["on", "off"])
def test_m1_a_steps_expect_isnt_met_by_a_banner_tree(mode):
    async def go():
        s = banner_tree()
        d, stop, task, _ = await looked(s, mode)
        try:
            r = await d.run_tool("a", "run", {"steps": [{"tool": "wait", "seconds": 0.1,
                                                         "expect": {"text": "Saved", "timeout": 1}}]})
            text = r["text"]
        except Refused as e:
            text = f"{e.code}: {e}"
        assert "Ran 1 of 1" not in text, text
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("mode", ["on", "off"])
def test_m1_a_steps_if_isnt_decided_by_a_banner_tree(mode):
    async def go():
        s = banner_tree()
        d, stop, task, _ = await looked(s, mode)
        try:
            r = await d.run_tool("a", "run", {"steps": [{"tool": "wait", "seconds": 0.1, "if": {"text": "Saved"}}]})
            text = r["text"]
        except Refused as e:
            text = f"{e.code}: {e}"
        assert "Ran 1 of 1" not in text and "couldn't be checked" in text, text
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("mode", ["on", "off"])
def test_m1_the_apps_own_tree_still_meets_wait_for(mode):
    async def go():
        s = banner_tree()
        d, stop, task, _ = await looked(s, mode)
        app_back(s)
        s.app, s.tree = SHOP, [button("e1", "Groceries", "groceries", rect=(20, 300, 200, 44))]
        s.last_source = '<x identifier="groceries"/>'
        r = await d.run_tool("a", "wait_for", {"text": "Groceries", "timeout": 1, "look": False})
        assert r["text"].startswith("Done"), r["text"]
        await finish(stop, task)
    run(go)


# ---- M2: touches on a banner's element ----

@pytest.mark.parametrize("mode", ["on", "off"])
@pytest.mark.parametrize("target", [{"label": WORDS}, {"ref": "e1"}, {"id": session_module.BANNER_ID}, {"text": "Saved"}],
                         ids=["label", "ref", "id", "text"])
def test_m2_an_ordinary_touch_on_a_banner_row_is_refused_covered(mode, target):
    async def go():
        s = banner_tree()
        d, stop, task, _ = await looked(s, mode)
        e = await refused(d, "tap", {"target": target, "look": False})
        assert e.code == "not_actionable" and str(e).startswith("covered:"), str(e)
        assert "notification" in str(e) and "system: true" in str(e)
        assert s.sent == []
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("mode", ["on", "off"])
@pytest.mark.parametrize("target", [{"text": "Saved"}, {"label": WORDS}, {"ref": "e1"}], ids=["text", "label", "ref"])
def test_m2_a_banner_rows_words_never_land_on_the_app_once_it_left(mode, target):
    async def go():
        s = banner_tree()
        d, stop, task, _ = await looked(s, mode)
        app_back(s)
        e = await refused(d, "tap", {"target": target, "look": False})
        assert e.code == "not_actionable" and str(e).startswith("covered:"), str(e)
        assert s.sent == []
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("mode", ["on", "off"])
def test_m2_an_element_inside_the_banners_frame_is_the_banners(mode):
    async def go():
        rows = [button("e1", WORDS, session_module.BANNER_ID, rect=ROW),
                button("e2", "Reply", "reply", rect=(300, 80, 100, 30))]
        s = banner_tree(rows)
        d, stop, task, _ = await looked(s, mode)
        e = await refused(d, "long_press", {"target": {"label": "Reply"}, "look": False})
        assert e.code == "not_actionable" and str(e).startswith("covered:"), str(e)
        assert s.sent == []
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("mode", ["on", "off"])
def test_m2_a_calls_banner_element_is_refused_covered(mode):
    async def go():
        s = banner_tree([button("e1", "Decline", "decline", rect=(20, 70, 120, 50))], source="<x/>")
        s.app = ("Phone", session_module.IN_CALL)
        d, stop, task, _ = await looked(s, mode)
        e = await refused(d, "tap", {"target": {"ref": "e1"}, "look": False})
        assert e.code == "not_actionable" and str(e).startswith("covered:"), str(e)
        assert "call" in str(e) and "system: true" in str(e)
        assert s.sent == []
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("mode", ["on", "off"])
def test_m2_a_control_center_tile_by_ref_still_goes(mode):
    """2.0.3's rule kept (test_round_s2b_203::test_rq_h1_a_tap_on_a_control_center_toggle_by_ref_reopens_nothing)."""
    async def go():
        s = banner_tree([button("e1", "Screen Mirroring", "mirroring", rect=(20, 110, 180, 40))], source="<x/>")
        d, stop, task, _ = await looked(s, mode)
        r = await d.run_tool("a", "tap", {"target": {"ref": "e1"}, "look": False})
        assert r["text"].startswith("Tapped") and s.sent == [("tap", (110.0, 130.0))]
        await finish(stop, task)
    run(go)


# ---- round 5 (review 220d L1): a banner row over the home screen ----

def home_banner(rows=None):
    s = banner_tree(rows)
    s.app, s.front, s.in_front, s.foreground = HOME, (session_module.SPRINGBOARD, None), [], session_module.SPRINGBOARD
    return s


def home_clear(s):
    """The banner has gone: the home screen's own icon is where its row was, and the hit test answers SpringBoard."""
    s.tree = [ui.Element("e1", "button", "Calendar", "Calendar", rect=(20, 70, 80, 80), actions=("tap",), type="Icon")]
    s.last_source = '<x identifier="Calendar"/>'
    s.hit = lambda x, y: {"t": "XCUIElementTypeIcon", "r": [0, 0, 430, 932], "b": session_module.SPRINGBOARD,
                          "identity": "verified"}


@pytest.mark.parametrize("mode", ["on", "off"])
@pytest.mark.parametrize("leaves", [False, True], ids=["stays", "leaves"])
@pytest.mark.parametrize("target", [{"ref": "e1"}, {"label": WORDS}, {"text": "Saved"}], ids=["ref", "label", "text"])
def test_l1_a_banner_row_over_the_home_screen_is_refused_covered(mode, leaves, target):
    """Before: left to 2.0.3's gate, which let the touch go at the row's point once the banner had left (an icon or a
    widget of the home screen nobody aimed at)."""
    async def go():
        s = home_banner()
        d, stop, task, _ = await looked(s, mode)
        assert d.control.client("a").seen_front.kind == session_module.FRONT_HOME
        if leaves:
            asyncio.get_running_loop().call_later(0.02, home_clear, s)
        e = await refused(d, "tap", {"target": target, "look": False})
        assert e.code == "not_actionable" and str(e).startswith("covered:"), str(e)
        assert "over the home screen), not the home screen's" in str(e) and "system: true" in str(e), str(e)
        assert s.sent == []
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("mode", ["on", "off"])
def test_l1_the_home_screens_own_icons_and_widgets_are_as_in_2_0_3(mode):
    """An icon under the banner's frame, a widget partly under it: the home screen's, not the banner's (no refusal of
    this rule; 2.0.3's gate decides, and once the banner has gone they are tapped)."""
    async def go():
        icon = ui.Element("e2", "button", "Calendar", "Calendar", rect=(20, 75, 40, 40), actions=("tap",), type="Icon")
        widget = button("e3", "Weather", "weather", rect=(220, 90, 190, 190))
        s = home_banner([button("e1", WORDS, session_module.BANNER_ID, rect=ROW), icon, widget])
        d, stop, task, _ = await looked(s, mode)
        view = d.control.client("a")
        assert d._banner_element(view, ui.parse_target({"ref": "e1"})) is not None
        assert d._banner_element(view, ui.parse_target({"label": "Calendar"})) is None
        assert d._banner_element(view, ui.parse_target({"ref": "e3"})) is None
        assert d._banner_element(view, None) is None
        home_clear(s)
        s.tree = [s.tree[0], widget]
        r = await d.run_tool("a", "tap", {"target": {"ref": "e3"}, "look": False})
        assert r["text"].startswith("Tapped") and s.sent == [("tap", (315.0, 185.0))], (r["text"], s.sent)
        await finish(stop, task)
    run(go)


# ---- round 5 (review 220d M1): a banner the agent's list never showed, found by the action's own read ----

def shop_state(s):
    """The app alone in front: its title near the top, where a banner comes down."""
    app_back(s)
    s.app, s.tree = SHOP, [button("e1", "Fresh Market", "title", rect=(20, 80, 300, 30)),
                           button("e2", "Saved", "saved-tab", rect=(20, 850, 80, 40))]
    s.tree_app = SHOP  # (the root a read names, as the phone's tree does)
    s.last_source = '<x identifier="title"/>'


def banner_comes(s):
    """A notification banner comes down over the app: the front route names SpringBoard, the read is its banner tree
    (its root names SpringBoard)."""
    s.app, s.tree = HOME, [button("e1", WORDS, session_module.BANNER_ID, rect=ROW)]
    s.tree_app = HOME
    s.front, s.in_front, s.foreground = (session_module.SPRINGBOARD, None), [SHOP[1]], session_module.SPRINGBOARD
    s.hit = lambda x, y: {"t": "XCUIElementTypeButton", "r": [0, 0, 430, 300], "b": session_module.SPRINGBOARD,
                          "identity": "verified"}
    s.last_source = f'<x identifier="{session_module.BANNER_ID}"/>'


async def looked_at_the_app(mode):
    s = banner_tree()
    shop_state(s)
    d, stop, task, r = await looked(s, mode)
    assert WORDS not in r["text"] and "Fresh Market" in r["text"]
    return s, d, stop, task


@pytest.mark.parametrize("mode", ["on", "off"])
@pytest.mark.parametrize("leaves", [False, True], ids=["stays", "leaves"])
@pytest.mark.parametrize("target", [{"text": "your order"}, {"label": WORDS}, {"id": session_module.BANNER_ID}],
                         ids=["text", "label", "id"])
def test_m1_a_banner_the_actions_own_read_found_is_refused_covered(mode, leaves, target):
    """The agent's list showed the app alone; its aim is words, a label or an id only the banner holds (read with the
    notifications tool, or a replayed step). Before: once the banner left during the gate's wait, `Tapped (215, 95)` on
    the app's title under the banner's old row."""
    async def go():
        s, d, stop, task = await looked_at_the_app(mode)
        banner_comes(s)
        if leaves:
            asyncio.get_running_loop().call_later(0.02, shop_state, s)  # (it leaves while a gate would wait it out)
        e = await refused(d, "tap", {"target": target, "look": False})
        assert e.code == "not_actionable" and str(e).startswith("covered:"), str(e)
        assert "notification banner's (the system's, over the app), not the app's" in str(e), str(e)
        assert session_module.SYSTEM_ASK in str(e)
        assert s.sent == []
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("mode", ["on", "off"])
@pytest.mark.parametrize("target", [{"text": "your order"}, {"label": WORDS}, {"id": session_module.BANNER_ID}],
                         ids=["text", "label", "id"])
def test_m1_a_read_naming_no_app_still_refuses_the_banners_own_element(mode, target):
    """The action's read has a root that names no app: SpringBoard's banner element itself is still refused (it leaves
    while a gate would wait it out); nothing touched."""
    async def go():
        s, d, stop, task = await looked_at_the_app(mode)
        banner_comes(s)
        s.tree_app = None
        asyncio.get_running_loop().call_later(0.02, shop_state, s)
        e = await refused(d, "tap", {"target": target, "look": False})
        assert e.code == "not_actionable" and "notification banner's (the system's, over the app)" in str(e), str(e)
        assert s.sent == []
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("mode", ["on", "off"])
def test_m1_guard_the_apps_own_toast_found_by_the_actions_read_goes(mode):
    """An in-app toast carrying the system banner's id, found by the action's own read of the app (its root names the
    app): the app's, tapped."""
    async def go():
        s, d, stop, task = await looked_at_the_app(mode)
        s.tree = [button("e3", "Added to cart", session_module.BANNER_ID, rect=ROW), *s.tree]
        r = await d.run_tool("a", "tap", {"target": {"text": "Added"}, "look": False})
        assert r["text"].startswith("Tapped") and s.sent == [("tap", (215.0, 95.0))], (r["text"], s.sent)
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("mode", ["on", "off"])
def test_m1_a_calls_banner_the_actions_own_read_found_is_refused_covered(mode):
    async def go():
        s, d, stop, task = await looked_at_the_app(mode)
        s.app, s.tree = ("Phone", session_module.IN_CALL), [button("e1", "Decline", "decline", rect=(20, 70, 120, 50))]
        s.tree_app = s.app
        s.front, s.in_front, s.foreground = (session_module.SPRINGBOARD, None), [SHOP[1]], session_module.SPRINGBOARD
        s.last_source = "<x/>"
        e = await refused(d, "tap", {"target": {"label": "Decline"}, "look": False})
        assert e.code == "not_actionable" and str(e).startswith("covered:") and "call's banner" in str(e), str(e)
        assert s.sent == []
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("mode", ["on", "off"])
def test_m1_the_second_check_takes_the_reads_own_app_and_alert(mode):
    """The check on the action's own read judges that read's root app and alert (Daemon._read_root), not the agent's
    last answer's: SpringBoard's banner read is the banner's; the app's own read, an alert's read or no read of its own
    are not this rule's."""
    async def go():
        s, d, stop, task = await looked_at_the_app(mode)
        banner_comes(s)
        view = d.control.client("a")
        d._read_root = (HOME, False)
        d.session.items = list(s.tree)
        assert d._banner_after_read(view, ui.parse_target({"text": "your order"})) is not None
        d._read_root = (SHOP, False)
        assert d._banner_after_read(view, ui.parse_target({"text": "your order"})) is None  # (the app's own read)
        d._read_root = (HOME, True)
        assert d._banner_after_read(view, ui.parse_target({"text": "your order"})) is None  # (an alert: its rules)
        d._read_root = None
        assert d._banner_after_read(view, ui.parse_target({"text": "your order"})) is None  # (no read of its own)
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("mode", ["on", "off"])
@pytest.mark.parametrize("target", [{"label": "Fresh Market"}, {"text": "Fresh Market"}, {"ref": "e1"}],
                         ids=["label", "text", "ref"])
def test_m1_guard_the_apps_own_title_under_a_banner_is_the_general_covered(mode, target):
    """The app's own title, in the agent's list, while a banner has come over it: the general `covered` (the gate), never
    the banner-row refusal; nothing touched."""
    async def go():
        s, d, stop, task = await looked_at_the_app(mode)
        banner_comes(s)
        e = await refused(d, "tap", {"target": target, "look": False})
        assert e.code == "not_actionable" and str(e).startswith("covered:"), str(e)
        assert "banner's (the system's" not in str(e), str(e)
        assert s.sent == []
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("mode", ["on", "off"])
@pytest.mark.parametrize("target", [{"label": "Fresh Market"}, {"text": "Fresh Market"}, {"ref": "e1"}],
                         ids=["label", "text", "ref"])
def test_m1_guard_the_apps_own_title_goes_once_the_banner_left(mode, target):
    async def go():
        s, d, stop, task = await looked_at_the_app(mode)
        banner_comes(s)
        asyncio.get_running_loop().call_later(0.02, shop_state, s)
        r = await d.run_tool("a", "tap", {"target": target, "look": False})
        assert r["text"].startswith("Tapped") and s.sent == [("tap", (170.0, 95.0))], (r["text"], s.sent)
        await finish(stop, task)
    run(go)


# ---- round 5 (review 220d L2, L3): the words of a wait a banner kept from deciding ----

@pytest.mark.parametrize("mode", ["on", "off"])
def test_l3_wait_for_over_the_home_screen_says_the_home_screen(mode):
    async def go():
        s = home_banner()
        d, stop, task, _ = await looked(s, mode)
        e = await refused(d, "wait_for", {"text": "Saved", "timeout": 1, "look": False})
        assert e.code == "timeout" and "banner was over the home screen" in str(e), str(e)
        assert daemon_module.unread(e)
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("mode", ["on", "off"])
def test_l2_an_open_url_steps_expect_names_the_banner(mode):
    async def go():
        s = banner_tree()
        d, stop, task, _ = await looked(s, mode)
        view = d.control.client("a")
        notes: list[str] = []
        with pytest.raises(Refused) as e:
            await d._expect_after_link(view, None, {"text": "Saved", "timeout": 0.5}, notes)
        assert e.value.code == "timeout", str(e.value)
        assert str(e.value).startswith("its expect couldn't be checked: Waited 0.5 s"), str(e.value)
        assert "banner was over the app" in str(e.value), str(e.value)
        assert daemon_module.unread(e.value)
        await finish(stop, task)
    run(go)
