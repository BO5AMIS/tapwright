"""(2.0.4, phone 2026-11-28, item 2) `type_text` without a target on a screen whose elements weren't read sent the keys and
answered "Typed" while no field had focus. Now it needs a keyboard in the picture (or the read's keyboard region) before it
sends a key, and after typing it checks that the text shows in the picture."""
import pytest
from test_daemon import finish, make, started
from test_vision_200 import feed_session, run

from tapwright import daemon as daemon_module
from tapwright import ocr
from tapwright.control import Refused

KEYS = [ocr.Seen(c, (20.0 + 36 * i, 700.0, 20.0, 24.0), 1.0) for i, c in enumerate("qwertyuiop")]
SCREEN = (430.0, 932.0)


@pytest.fixture(autouse=True)
def no_pc_ocr(monkeypatch):
    monkeypatch.setattr(ocr, "reader", None)
    monkeypatch.setattr(ocr, "available", lambda: False)
    monkeypatch.setattr(daemon_module, "TYPED_SHOWS_WAIT", 0.0)


def test_typing_without_a_keyboard_is_refused_before_a_key_is_sent():
    async def go():
        s = feed_session()  # a feed: no keyboard in its text, none in its read
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "type_text", {"text": "dogs", "screenshot": False})
        assert e.value.code == "not_actionable" and "Nothing was typed" in str(e.value) and "Tap the field first" in str(e.value)
        assert s.typed == [] and "type_text" not in s.calls
        await finish(stop, task)
    run(go)


def test_typing_with_the_keys_in_the_picture_goes_and_says_typed_when_the_text_shows():
    async def go():
        s = feed_session()
        s.runner_text = [*s.runner_text, *KEYS]
        s.show_typed = True
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        r = await d.run_tool("a", "type_text", {"text": "dogs", "screenshot": False})
        assert r["text"].startswith("Typed 4 characters into whatever has the keyboard's focus") and s.typed
        await finish(stop, task)
    run(go)


def test_typing_whose_text_doesnt_show_in_the_picture_says_so_instead_of_typed():
    async def go():
        s = feed_session()
        s.last_keyboard = True  # the read says a keyboard is up; but no field takes the keys, and the picture shows nothing
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        r = await d.run_tool("a", "type_text", {"text": "dogs", "screenshot": False})
        first = r["text"].splitlines()[0]
        assert first.startswith("Sent 4 characters, but the text doesn't show in the picture") and "Tap the field first" in first
        assert not r["text"].startswith("Typed")
        await finish(stop, task)
    run(go)


def test_a_secure_fields_bullets_are_the_proof_and_a_return_key_needs_none():
    async def go():
        s = feed_session()
        s.last_keyboard = True
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        real = s.type_text

        async def type_then_dots(text, **kwargs):
            out = await real(text, **kwargs)
            s.runner_text = [*s.runner_text, ocr.Seen("•••••••", (20.0, 400.0, 100.0, 20.0), 1.0)]
            return out
        s.type_text = type_then_dots
        r = await d.run_tool("a", "type_text", {"text": "hunter2", "screenshot": False})
        assert r["text"].startswith("Typed 7 characters")
        s.runner_text = [ocr.Seen("Results", (20.0, 100.0, 100.0, 20.0), 1.0)]  # a submitted search leaves its page
        r = await d.run_tool("a", "type_text", {"text": "cats", "submit": True, "screenshot": False})
        assert r["text"].startswith("Typed 4 characters and pressed return")
        await finish(stop, task)
    run(go)


def test_the_text_is_proven_in_arabic_as_people_write_it():
    async def go():
        s = feed_session()
        s.last_keyboard = True
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        real = s.type_text

        async def type_then_show(text, **kwargs):
            out = await real(text, **kwargs)
            s.runner_text = [*s.runner_text, ocr.Seen("أحمد ٣", (20.0, 400.0, 100.0, 20.0), 1.0)]  # alef with hamza, a digit
            return out
        s.type_text = type_then_show
        r = await d.run_tool("a", "type_text", {"text": "احمد 3", "screenshot": False})
        assert r["text"].startswith("Typed 6 characters")
        await finish(stop, task)
    run(go)


def seen(text, y):
    return ocr.Seen(text, (20.0, y, 30.0, 20.0), 1.0)


def test_keyboard_in_text():
    assert daemon_module.keyboard_in_text(KEYS, SCREEN)
    assert not daemon_module.keyboard_in_text([ocr.Seen(c, (20.0 + 36 * i, 100.0, 20.0, 24.0), 1.0)
                                               for i, c in enumerate("qwertyuiop")], SCREEN)  # (high on the screen)
    assert not daemon_module.keyboard_in_text([seen("Following", 700), seen("For You", 760)], SCREEN)
    assert daemon_module.keyboard_in_text([seen("q", 700), seen("w", 700), seen("e", 700), seen("space", 860)], SCREEN)
    assert not daemon_module.keyboard_in_text([seen("q", 700), seen("space", 860)], SCREEN)
    assert daemon_module.keyboard_in_text([seen("qwertyuiop", 700), seen("asdfghjkl", 760)], SCREEN)
    arabic = [seen(c, 700) for c in "ضصثقفغعهخحج"]
    assert daemon_module.keyboard_in_text(arabic, SCREEN)


def test_typed_shows():
    before = [seen("Search", 100)]
    assert daemon_module.typed_shows("dogs", before, [*before, seen("dogs", 100)])
    assert not daemon_module.typed_shows("dogs", before, before)
    assert daemon_module.typed_shows("a long search that wraps over", before, [*before, seen("that wraps over", 100)])  # its tail
    assert daemon_module.typed_shows("Dogs", before, [seen("dogs", 100)])
