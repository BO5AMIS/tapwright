"""(2.0.4, item 5) The runner's OCR reads English and Arabic unless the user says otherwise (TAPWRIGHT_OCR_LANGUAGES); a phone
whose Vision can't read a default language is read with no languages. (Part 3, the lead's rules: review M2, the fast level
reads the default with no languages and stays fast; L4, the fallback is for that read only, and only on the runner's
language error.)"""
import asyncio

import pytest
import test_vision_200
from test_vision_200 import V9Runner

from tapwright import session as session_module
from tapwright.device import DeviceError
from tapwright.session import Session

state = test_vision_200.state  # (the fixture)

LINES = {"screen": [430, 932], "lines": [{"text": "مرحبا Hello", "rect": [20, 61, 70, 20], "confidence": 1.0}]}


class PickyRunner(V9Runner):
    """A phone whose Vision answers `unknown error` to a read that names a language."""

    async def http(self, method, path, payload=None, timeout=30.0):
        if "/wda/tw/ocr" in path and "languages=" in path and self.picky:
            self.requests.append((method, path, payload))
            raise DeviceError("WebDriverAgent: unknown error: tapwright ocr: unsupported language")
        return await super().http(method, path, payload, timeout)

    picky = True


def test_the_default_is_english_and_arabic(state, monkeypatch):
    assert session_module.DEFAULT_OCR_LANGUAGES == "en-US,ar-SA"
    monkeypatch.setattr(session_module, "OCR_LANGUAGES", session_module.DEFAULT_OCR_LANGUAGES)  # (as when unset)
    monkeypatch.setattr(session_module, "OCR_LANGUAGES_SET", False)  # (CodeRabbit, PR #32: whatever the shell has)
    runner = V9Runner()
    runner.ocr_value = LINES
    s = Session(runner)
    asyncio.run(s.ensure())
    seen = asyncio.run(s.read_text("accurate"))
    assert seen[0].text == "مرحبا Hello"
    assert runner.paths("/wda/tw/ocr") == ["/wda/tw/ocr?level=accurate&languages=en-US,ar-SA"]
    asyncio.run(s.read_text("fast"))  # (part 3, M2) a poll stays fast: the default's fast read has no languages (Latin)
    assert runner.paths("/wda/tw/ocr")[-1] == "/wda/tw/ocr?level=fast"


def test_set_empty_means_vision_s_default(state, monkeypatch):
    monkeypatch.setattr(session_module, "OCR_LANGUAGES", "")
    runner = V9Runner()
    runner.ocr_value = LINES
    s = Session(runner)
    asyncio.run(s.ensure())
    asyncio.run(s.read_text("fast"))
    assert runner.paths("/wda/tw/ocr") == ["/wda/tw/ocr?level=fast"]


def test_a_phone_that_cant_read_a_default_language_is_read_without_languages(state, monkeypatch):
    monkeypatch.setattr(session_module, "OCR_LANGUAGES", session_module.DEFAULT_OCR_LANGUAGES)
    monkeypatch.setattr(session_module, "OCR_LANGUAGES_SET", False)  # (CodeRabbit, PR #32: whatever the shell has)
    runner = PickyRunner()
    runner.ocr_value = LINES
    s = Session(runner)
    asyncio.run(s.ensure())
    assert asyncio.run(s.read_text("accurate"))[0].text == "مرحبا Hello"
    assert runner.paths("/wda/tw/ocr") == ["/wda/tw/ocr?level=accurate&languages=en-US,ar-SA", "/wda/tw/ocr?level=accurate"]
    asyncio.run(s.read_text("fast"))
    assert runner.paths("/wda/tw/ocr")[-1] == "/wda/tw/ocr?level=fast"
    assert len(runner.paths("/wda/tw/ocr")) == 3
    runner.picky = False  # (part 3, L4) the next accurate read sends the default again: the fallback was that read's only
    asyncio.run(s.read_text("accurate"))
    assert runner.paths("/wda/tw/ocr")[-1] == "/wda/tw/ocr?level=accurate&languages=en-US,ar-SA"


def test_languages_the_user_set_to_the_defaults_own_value_are_never_dropped(state, monkeypatch):
    """(CodeRabbit, PR #31 follow-up) TAPWRIGHT_OCR_LANGUAGES set by the user, even to "en-US,ar-SA": no read without
    them, a fast read keeps them (and so is read at the level that can), a failed read is not tried again without them."""
    monkeypatch.setattr(session_module, "OCR_LANGUAGES", session_module.DEFAULT_OCR_LANGUAGES)
    monkeypatch.setattr(session_module, "OCR_LANGUAGES_SET", True)
    runner = PickyRunner()
    runner.ocr_value = LINES
    s = Session(runner)
    asyncio.run(s.ensure())
    with pytest.raises(DeviceError):
        asyncio.run(s.read_text("accurate"))
    assert runner.paths("/wda/tw/ocr") == ["/wda/tw/ocr?level=accurate&languages=en-US,ar-SA"]
    runner.picky = False
    asyncio.run(s.read_text("fast"))
    assert "languages=en-US,ar-SA" in runner.paths("/wda/tw/ocr")[-1]


class ShotFailRunner(V9Runner):
    """A runner whose OCR read fails for another reason (the shot failed)."""

    async def http(self, method, path, payload=None, timeout=30.0):
        if "/wda/tw/ocr" in path:
            self.requests.append((method, path, payload))
            raise DeviceError("WebDriverAgent: the screenshot failed")
        return await super().http(method, path, payload, timeout)


def test_another_runner_error_is_no_word_on_the_languages(state, monkeypatch):
    monkeypatch.setattr(session_module, "OCR_LANGUAGES", session_module.DEFAULT_OCR_LANGUAGES)
    runner = ShotFailRunner()
    s = Session(runner)
    asyncio.run(s.ensure())
    with pytest.raises(DeviceError):
        asyncio.run(s.read_text("accurate"))
    assert runner.paths("/wda/tw/ocr") == ["/wda/tw/ocr?level=accurate&languages=en-US,ar-SA"]  # (not read twice)


def test_a_language_the_user_chose_is_never_dropped(state, monkeypatch):
    monkeypatch.setattr(session_module, "OCR_LANGUAGES", "ar-SA,fr-FR")
    runner = PickyRunner()
    s = Session(runner)
    asyncio.run(s.ensure())
    with pytest.raises(DeviceError):
        asyncio.run(s.read_text("accurate"))
    assert runner.paths("/wda/tw/ocr") == ["/wda/tw/ocr?level=accurate&languages=ar-SA,fr-FR"]


class XCTestErrorRunner(V9Runner):
    """(CodeRabbit, PR #31) A runner whose OCR read fails with an `unknown error` that isn't Vision's (XCTest's own)."""

    async def http(self, method, path, payload=None, timeout=30.0):
        if "/wda/tw/ocr" in path:
            self.requests.append((method, path, payload))
            raise DeviceError("WebDriverAgent: unknown error: kAXErrorCannotComplete")
        return await super().http(method, path, payload, timeout)


def test_an_unknown_error_that_isnt_vision_s_is_no_word_on_the_languages(state, monkeypatch):
    monkeypatch.setattr(session_module, "OCR_LANGUAGES", session_module.DEFAULT_OCR_LANGUAGES)
    runner = XCTestErrorRunner()
    s = Session(runner)
    asyncio.run(s.ensure())
    with pytest.raises(DeviceError):
        asyncio.run(s.read_text("accurate"))
    assert runner.paths("/wda/tw/ocr") == ["/wda/tw/ocr?level=accurate&languages=en-US,ar-SA"]  # (not read twice)
    assert not getattr(s, "default_languages_noted", False)
