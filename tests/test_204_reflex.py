"""(2.0.4, phone 2026-11-28, item 3) A tap was refused `stale: closing the keyboard opened another screen` on the screen it
was made on: the read after the keyboard closed was cut short (a busy app), so most of what was listed before "was gone".
"Another screen" is now judged by the picture above the keyboard when either read was cut."""
import pytest
from fakes import button, el
from test_daemon import finish, grey_jpeg, keyboard_up, run

from tapwright.control import Refused


async def reflex_with(after_tier, after_frame):
    """The keyboard is up over a screen of six elements; the reflex's drag closes it and the next read is `after_tier` (a few
    elements), with `after_frame` the picture then."""
    d, stop, task = await keyboard_up(blank_tap_closes=False)
    d.session.tree = [*d.session.tree, el("e8", "scroll", "", "form", rect=(0, 60, 400, 440))]
    await d.run_tool("a", "look", {"screenshot": False})
    d.hub.publish(grey_jpeg())  # the picture as it was before the touch
    real = d.session.swipe

    async def swipe(*a, **kw):
        out = await real(*a, **kw)
        d.session.tree, d.session.last_keyboard, d.session.tier = [button("p0", "Save", "save", rect=(10, 300, 100, 40))], False, after_tier
        d.hub.publish(after_frame)  # the keyboard is gone
        return out
    d.session.swipe = swipe
    return d, stop, task


def test_a_cut_read_after_the_keyboard_closed_on_the_same_picture_is_not_another_screen():
    async def go():
        d, stop, task = await reflex_with("shallow", grey_jpeg())
        r = await d.run_tool("a", "tap", {"target": {"x": 375, "y": 81}, "look": False})
        assert (375.0, 81.0) in d.session.tap_points and "Tapped" in r["text"]
        await finish(stop, task)
    run(go)


def test_a_cut_read_after_the_keyboard_closed_on_another_picture_is_another_screen():
    async def go():
        d, stop, task = await reflex_with("shallow", grey_jpeg(grey=20))
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"x": 375, "y": 81}, "look": False})
        assert e.value.code == "stale" and "opened another screen" in str(e.value)
        assert (375.0, 81.0) not in d.session.tap_points
        await finish(stop, task)
    run(go)


def test_only_the_picture_above_the_keyboard_counts():
    """The keyboard's own region (below its top edge) is a different picture when it is closed: 62 % of this one."""
    import io
    from PIL import Image

    def frame(lower: int) -> bytes:
        im = Image.new("L", (160, 320), 255)
        im.paste(lower, (0, 120, 160, 320))  # the keyboard's rows: below 300 / 800 of the height
        buf = io.BytesIO()
        im.convert("RGB").save(buf, "JPEG", quality=85)
        return buf.getvalue()

    async def go():
        d, stop, task = await started_daemon()
        d.hub.publish(frame(255))
        before = d.hub.latest
        d.hub.publish(frame(0))
        assert d._picture_above_changed(before, 300.0) is False  # above the keys nothing changed
        assert d._picture_above_changed(before, 700.0) is True  # (with the keys lower, the dark part is above them)
        assert d._picture_above_changed(d.hub.latest, 300.0) is None  # no newer frame: nothing is known
        await finish(stop, task)
    run(go)


async def started_daemon():
    from test_daemon import make, started
    d = make()
    stop, task = await started(d)
    return d, stop, task


def test_a_cut_read_with_no_picture_to_compare_claims_nothing():
    async def go():
        d, stop, task = await reflex_with("root", b"not a picture")
        r = await d.run_tool("a", "tap", {"target": {"x": 375, "y": 81}, "look": False})
        assert (375.0, 81.0) in d.session.tap_points and "Tapped" in r["text"]
        await finish(stop, task)
    run(go)


def test_whole_reads_are_still_judged_by_their_lists():
    async def go():
        d, stop, task = await reflex_with("full", grey_jpeg())  # the same picture, but a whole list of another screen
        picker = [button(f"p{i}", f"Photo {i}", f"photo{i}", rect=(0, 100 + 50 * i, 400, 50)) for i in range(6)]
        real = d.session.swipe

        async def swipe(*a, **kw):
            out = await real(*a, **kw)
            d.session.tree = picker
            return out
        d.session.swipe = swipe
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "tap", {"target": {"x": 375, "y": 81}, "look": False})
        assert e.value.code == "stale" and "opened another screen" in str(e.value)
        await finish(stop, task)
    run(go)

