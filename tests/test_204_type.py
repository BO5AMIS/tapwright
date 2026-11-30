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
    monkeypatch.setattr(daemon_module, "LATE_CHANGE_LOOK", 0.0)  # (part 3, M3: one frame is waited for, none comes)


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
        # (part 3, review M1: the lead's rule) never "type again" here: the path can't clear, a second copy would be added
        assert first.startswith("Sent 4 characters, but the picture doesn't show the text") and "Look before typing" in first
        assert "type again" not in r["text"] and "second copy" in first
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
        # (CodeRabbit, PR #31 follow-up) the keyboard was known, so no picture before the keys: dots prove nothing (a
        # password line may have been there already); the answer says the keys went and the field may hide them
        assert r["text"].startswith("Sent 7 characters") and "format or hide" in r["text"]
        assert "type again" not in r["text"]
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
    assert daemon_module.typed_shows("Dogs", before, [seen("dogs", 100)]) == "as typed"


def test_typed_shows_a_formatted_or_hidden_value():
    """(Part 3, review M1) a field that regroups digits shows the text formatted. (CodeRabbit, PR #32) A password's dots
    are never that proof (a loading line of dots looks the same); they only word the unverified answer (dots_grew)."""
    assert daemon_module.typed_shows("4242424242424242", [], [seen("4242 4242 4242 4242", 300)]) == "formatted"
    assert daemon_module.typed_shows("5551234567", [], [seen("(555) 123-4567", 300)]) == "formatted"
    assert daemon_module.typed_shows("hunter2", [seen("Password", 300)], [seen(".......", 300)],
                                     field=(0.0, 290.0, 430.0, 44.0)) == ""
    assert daemon_module.dots_grew("hunter2", [seen("Password", 300)], [seen(".......", 300)], (0.0, 290.0, 430.0, 44.0))
    assert daemon_module.typed_shows("4242424242424242", [], [seen("Card number", 300)]) == ""


def test_a_formatted_value_answers_typed_with_a_note():
    async def go():
        s = feed_session()
        s.last_keyboard = True
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        real = s.type_text

        async def type_grouped(text, **kwargs):
            out = await real(text, **kwargs)
            s.runner_text = [*s.runner_text, ocr.Seen("4242 4242 4242 4242", (20.0, 400.0, 200.0, 20.0), 1.0)]
            return out
        s.type_text = type_grouped
        r = await d.run_tool("a", "type_text", {"text": "4242424242424242", "screenshot": False})
        assert r["text"].startswith("Typed 16 characters") and daemon_module.TYPED_FORMATTED in r["text"]
        assert "type again" not in r["text"]
        await finish(stop, task)
    run(go)


def test_a_picture_that_couldnt_be_read_is_said_so_not_no_keyboard():
    async def go():
        s = feed_session()
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        s.runner_text = None  # (no reader now: the picture can't be read)
        with pytest.raises(Refused) as e:
            await d.run_tool("a", "type_text", {"text": "dogs", "screenshot": False})
        assert e.value.code == "not_actionable" and "couldn't be read" in str(e.value)
        assert "shows no keyboard" not in str(e.value) and s.typed == []
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("keyboard_known", [True, False])
def test_at_most_two_picture_reads_and_none_before_when_the_keyboard_is_known(keyboard_known):
    """(Part 3, review M3) the read before the keys only when the keyboard isn't known; two reads in all."""
    async def go():
        s = feed_session()
        if keyboard_known:
            s.last_keyboard = True
        else:
            s.runner_text = [*s.runner_text, *KEYS]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        s.calls.clear()
        r = await d.run_tool("a", "type_text", {"text": "dogs", "screenshot": False})  # (it never shows: every read made)
        assert r["text"].startswith("Sent 4 characters")
        reads = s.calls.count("read_text")
        assert reads <= 2
        if keyboard_known:
            assert s.calls.index("type_text") < s.calls.index("read_text")  # (no read before the keys)
        await finish(stop, task)
    run(go)


def test_with_no_picture_before_a_full_stop_is_no_password_dot():
    """(CodeRabbit, PR #31) the keyboard was known, so the picture before the keys wasn't read: a price's full stop on the
    screen after them proves nothing; a line of the password's dots still does, and the text showing anywhere."""
    assert daemon_module.typed_shows("hunter2", None, [seen("Price 19.99", 300)]) == ""
    assert daemon_module.typed_shows("hunter2", None, [seen("...", 300)]) == ""  # (a menu's dots)
    # (CodeRabbit, PR #31 follow-up) with no picture before, dots are no proof: a password line may have been there already
    assert daemon_module.typed_shows("hunter2", None, [seen("Password", 300), seen("•••••••", 340)]) == ""
    assert daemon_module.typed_shows("hunter2", None, [seen(". . . . . . .", 340)]) == ""
    assert daemon_module.typed_shows("hunter2", [seen("Password", 300)],
                                     [seen("Password", 300), seen("•••••••", 340)],
                                     field=(0.0, 330.0, 430.0, 44.0)) == ""  # (CodeRabbit, PR #32: dots are never proof)
    assert daemon_module.typed_shows("dogs", None, [seen("Search dogs", 100)]) == "as typed"
    assert daemon_module.typed_shows("4242424242424242", None, [seen("4242 4242 4242 4242", 300)]) == "formatted"


def test_a_price_on_the_screen_after_typing_with_the_keyboard_known_is_not_formatted():
    async def go():
        s = feed_session()
        s.last_keyboard = True
        s.runner_text = [*s.runner_text, ocr.Seen("Price 19.99", (20.0, 300.0, 100.0, 20.0), 1.0)]
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        r = await d.run_tool("a", "type_text", {"text": "hunter2", "screenshot": False})
        assert r["text"].startswith("Sent 7 characters, but the picture doesn't show the text")
        assert daemon_module.TYPED_FORMATTED not in r["text"]
        await finish(stop, task)
    run(go)


def test_a_picture_that_couldnt_be_read_after_the_keys_is_said_not_typed():
    """(CodeRabbit, PR #31) the keys went, and nothing could be read after them: no "Typed", no "type again"."""
    async def go():
        s = feed_session()
        s.last_keyboard = True
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        real = s.type_text

        async def type_then_unreadable(text, **kwargs):
            out = await real(text, **kwargs)
            s.runner_text = None  # (no reader now: the picture can't be read)
            return out
        s.type_text = type_then_unreadable
        r = await d.run_tool("a", "type_text", {"text": "dogs", "screenshot": False})
        first = r["text"].splitlines()[0]
        assert first.startswith("Sent 4 characters") and "couldn't be read after the keys" in first
        assert "Look before typing" in first and "type again" not in r["text"] and not r["text"].startswith("Typed")
        assert s.typed  # (the keys went)
        await finish(stop, task)
    run(go)
