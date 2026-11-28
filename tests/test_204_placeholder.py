"""(2.0.4, phone 2026-11-28, item 4) A tap by the text a field shows while it is empty (its placeholder) was not found:
the element side never searched placeholders, and the picture side left out a line an element's placeholder "already said"."""

import pytest
from fakes import button
from test_daemon import finish, make, started
from test_vision_200 import feed_session, run

from tapwright import daemon as daemon_module
from tapwright import ocr, ui
from tapwright.control import Refused


@pytest.fixture(autouse=True)
def no_pc_ocr(monkeypatch):
    monkeypatch.setattr(ocr, "reader", None)
    monkeypatch.setattr(ocr, "available", lambda: False)


def field(placeholder="Search products", label="", ident="search", rect=(16, 120, 300, 44)):
    return ui.Element("e1", "input", label, ident, "", rect, actions=("tap", "type"), type="TextField", placeholder=placeholder)



def test_a_tap_by_the_text_a_field_shows_while_empty_finds_the_field():
    f = field()
    assert ui.resolve([f, button("e2", "Cart", "cart")], ui.Target(text="Search products")) is f
    assert ui.resolve([f], ui.Target(text="search prod")) is f  # a part of it, as for a label
    with pytest.raises(Refused):
        ui.resolve([f], ui.Target(text="Checkout"))


def test_a_label_or_a_value_comes_before_a_placeholder():
    f, b = field(), button("e2", "Search products", "go")
    assert ui.resolve([f, b], ui.Target(text="Search products")) is b
    assert ui.resolve([f, b], ui.Target(text="Search products", index=0)) is b
    assert ui.resolve([f, button("e3", "Search products now", "now")], ui.Target(text="Search products")) is f  # exact first


def test_a_placeholder_shown_in_the_picture_is_found_there():
    """The element side and the picture side both left the placeholder to the other: the picture's line was dropped because
    an element "already says" it."""
    async def go():
        s = feed_session(tier="full", text=[ocr.Seen("Search products", (30.0, 130.0, 160.0, 20.0), 1.0)])
        s.tree = [field(), button("e2", "Cart", "cart", rect=(300, 60, 60, 40))]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"ocr": True, "screenshot": False})  # (2.1.0 round PF2c: the look proves the
        # picture's top text the app's own; a whole tree's look without ocr reads no text)
        view = d.control.client("a")
        token = daemon_module._CALLER.set("a")  # (the call's agent, as run_tool sets it)
        r = await d._by_picture_text("a", view, "tap", {"target": {"text": "Search products"}, "screenshot": False},
                                     ui.Target(text="Search products"), whole=True)
        daemon_module._CALLER.reset(token)
        assert r is not None and r["text"].startswith("Tapped (110, 140).")
        assert s.tap_points[-1] == (110.0, 140.0)
        await finish(stop, task)
    run(go)
