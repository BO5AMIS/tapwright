"""2.1.0 round PF2g (the lead's decision on review PF2e finding 3): a tree word proves a line only while the picture
around the line's element (its frame, BACK_PATCH_PAD around it) is alike between the frame the tree was read on and the
picture judged now. Unlike, or nothing to compare: the word proves nothing and the age rule applies. Every banner word
is made up."""
import asyncio

import pytest
from PIL import Image, ImageDraw

from fakes import still_frame
from test_daemon import finish, make, started
from test_picture_first_210 import LATE_XML, LINES, SHOP, PictureSession
from test_veil_210 import BANNER, BELOW, H, W, jpeg, picture
from test_veil_210b import NOSHOT, TITLE, leaked
from test_veil_210d import APP, STATIC
from test_veil_210e import shown

from tapwright import daemon as daemon_module
from tapwright import ocr, ui

HEADER = ui.Element("e1", "text", "Someone Private", "", "", (16.0, 47.0, 368.0, 44.0))  # (a conversation's header)
TITLE_EL = ui.Element("e1", "text", "Fresh Market", "", "", (140.0, 56.0, 120.0, 30.0))


def run(go):
    asyncio.run(go())


def screen(scale: float = 1.0, words=(), plate: bool = False) -> Image.Image:
    """An upright white screen `scale` px per point with dark blocks where words are (points), and a banner's plate."""
    img = Image.new("L", (int(W * scale), int(H * scale)), 255)
    draw = ImageDraw.Draw(img)
    if plate:
        draw.rounded_rectangle([8 * scale, 56 * scale, 392 * scale, 129 * scale], radius=20 * scale, fill=228)
    for x, y, w, h in words:
        draw.rectangle([x * scale, y * scale, (x + w) * scale, (y + h) * scale], fill=40)
    return img


HEADER_WORDS = (130.0, 60.0, 140.0, 18.0)  # (the header's name, where the app draws it)


@pytest.mark.parametrize("plate", [False, True])
def test_S3b_the_tree_read_then_a_banner_on_the_same_screen_with_no_action_is_cut(plate):
    """The reviewer's second S3b way: the header's name read from the tree on a still screen; then, with no action, that
    contact's banner comes over the header, there on the first picture answer. The picture around the header is no
    longer the tree's: its word proves nothing, and the sender's line waits for the age rule."""
    async def go():
        s = PictureSession()
        before = screen(3.0, (HEADER_WORDS, *(tuple(line.rect) for line in BELOW)))
        d = make(s)
        stop, task = await started(d)
        view = d.control.client("a")
        view.read_frame = still_frame(d.hub, img=before)  # (the tree is read on this picture)
        d._tree_learn(view, SHOP, [HEADER])
        gen = d.control.generation
        s.runner_picture = screen(3.0, (*(tuple(line.rect) for line in BANNER), *(tuple(line.rect) for line in BELOW)),
                                  plate=plate)
        s.runner_text = [LINES[0], *BANNER, *BELOW]  # (the banner came over the header: no action)
        r = await d.run_tool("a", "look", NOSHOT)
        assert d.control.generation == gen and d._tree_said(view, SHOP) != ()  # (the words are kept: the frame decides)
        assert not leaked(r["text"]), r["text"]
        assert "Fruit" in r["text"]  # (the rest of the screen is answered)
        await finish(stop, task)
    run(go)


def test_a_title_the_tree_says_on_a_still_screen_is_shown_at_once():
    async def go():
        s = PictureSession()
        still = screen(3.0, (tuple(TITLE.rect), *(tuple(line.rect) for line in BELOW)))
        s.runner_picture, s.runner_text = still, list(APP)
        d = make(s)
        stop, task = await started(d)
        view = d.control.client("a")
        # (the stream's frame is smaller than the read's capture, as on the phone: compared at the frame's thumb size)
        view.read_frame = still_frame(d.hub, img=still.resize((int(W), int(H))))
        d._tree_learn(view, SHOP, [TITLE_EL])
        r = await d.run_tool("a", "look", NOSHOT)
        assert '"Fresh Market" @150,60' in r["text"], r["text"]  # (the first answer: no age needed)
        await finish(stop, task)
    run(go)


def test_a_tree_with_no_frame_to_compare_proves_nothing():
    async def go():
        s = PictureSession()
        s.runner_text = list(APP)
        d = make(s)
        stop, task = await started(d)
        view = d.control.client("a")
        view.read_frame = None  # (no fresh stream frame when the tree was read)
        d._tree_learn(view, SHOP, [TITLE_EL])
        assert d._tree_said(view, SHOP) != ()
        r = await d.run_tool("a", "look", NOSHOT)
        assert not shown(r), r["text"]  # (unproven: the age rule)
        assert daemon_module.VEIL_UNPROVEN in r["text"]
        await finish(stop, task)
    run(go)


def test_a_frame_that_cant_be_compared_proves_nothing():
    d = make(PictureSession())
    now = screen(1.0)
    rect = (140.0, 56.0, 120.0, 30.0)
    assert d._still_there(still_frame(d.hub, img=screen(1.0)), now, rect)  # (the same picture: alike)
    assert not d._still_there(None, now, rect)
    assert not d._still_there(d.hub.publish(b"A"), now, rect)  # (a frame that is no picture)
    assert not d._still_there(still_frame(d.hub, img=screen(1.0).rotate(90, expand=True)), now, rect)  # (landscape)
    assert not d._still_there(still_frame(d.hub, img=Image.new("L", (400, 600), 255)), now, rect)  # (another shape)
    d.session.turn = 1  # (the phone turned: the stream's frames come as captured)
    assert not d._still_there(still_frame(d.hub, img=screen(1.0)), now, rect)
    d.session.turn = 0
    view = d.control.client("a")
    view.read_frame = None
    d._tree_learn(view, SHOP, [TITLE_EL])
    assert d._tree_shown(view, SHOP, jpeg(screen(3.0))) == ()  # (no frame kept)
    view.read_frame = still_frame(d.hub, img=screen(1.0))
    d._tree_learn(view, SHOP, [TITLE_EL])
    assert d._tree_shown(view, SHOP, jpeg(screen(3.0))) != ()  # (alike)
    assert d._tree_shown(view, SHOP, None) == ()  # (no picture judged)
    assert d._tree_shown(view, SHOP, b"not a picture") == ()


def test_only_the_word_whose_place_changed_loses_its_proof():
    d = make(PictureSession())
    view = d.control.client("a")
    lower = ui.Element("e2", "text", "Groceries", "", "", (20.0, 230.0, 120.0, 40.0))
    view.read_frame = still_frame(d.hub, img=screen(1.0, (tuple(TITLE.rect), (24.0, 240.0, 96.0, 20.0))))
    d._tree_learn(view, SHOP, [TITLE_EL, lower])
    now = jpeg(screen(3.0, (tuple(TITLE.rect), (24.0, 240.0, 96.0, 20.0)), plate=True))  # (a banner over the title)
    said = d._tree_shown(view, SHOP, now)
    assert not d._tree_proves(TITLE, said)
    assert d._tree_proves(ocr.Seen("Groceries", (24.0, 240.0, 96.0, 20.0), 1.0), said)


def test_the_late_trees_words_are_judged_against_the_late_reads_own_frame(monkeypatch):
    async def go():
        s = PictureSession()
        s.runner_text = list(APP)
        d = make(s)
        stop, task = await started(d)
        source = LATE_XML.replace("/></AppiumAUT>", f">{STATIC}</XCUIElementTypeApplication></AppiumAUT>")
        late = daemon_module.LateTree(SHOP, source, still_frame(d.hub, img=picture()), 0.1, 0)
        monkeypatch.setattr(d, "_late_for", lambda bundle: late if bundle == SHOP else None)
        token = daemon_module._CALLER.set("a")
        try:
            now = screen(3.0, ((100.0, 50.0, 200.0, 40.0),))  # (something came over the title since the late read)
            found = d._veil_now(d._picture_lines(s.runner_text), daemon_module.TextRead.of(s.runner_text, jpeg(now)),
                                view=d.control.client("a"))
            assert found is not None and found.covers(TITLE.rect)
            found = d._veil_now(d._picture_lines(s.runner_text),
                                daemon_module.TextRead.of(s.runner_text, jpeg(picture())), view=d.control.client("a"))
            assert found is None or not found.covers(TITLE.rect)  # (the same picture: the late tree proves it)
        finally:
            daemon_module._CALLER.reset(token)
        await finish(stop, task)
    run(go)
