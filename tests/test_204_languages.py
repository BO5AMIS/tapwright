"""(2.0.4, item 5) The runner's OCR reads English and Arabic unless the user says otherwise (TAPWRIGHT_OCR_LANGUAGES); a phone
whose Vision can't read a default language is read with no languages from then on."""
import asyncio

import pytest
from test_vision_200 import V9Runner, state  # noqa: F401

from tapwright import session as session_module
from tapwright.device import DeviceError
from tapwright.session import Session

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
    runner = V9Runner()
    runner.ocr_value = LINES
    s = Session(runner)
    asyncio.run(s.ensure())
    seen = asyncio.run(s.read_text("accurate"))
    assert seen[0].text == "مرحبا Hello"
    assert runner.paths("/wda/tw/ocr") == ["/wda/tw/ocr?level=accurate&languages=en-US,ar-SA"]
    asyncio.run(s.read_text("fast"))  # the fast level reads Latin only: an Arabic screen is read at the accurate level
    assert runner.paths("/wda/tw/ocr")[-1] == "/wda/tw/ocr?level=accurate&languages=en-US,ar-SA"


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
    runner = PickyRunner()
    runner.ocr_value = LINES
    s = Session(runner)
    asyncio.run(s.ensure())
    assert asyncio.run(s.read_text("accurate"))[0].text == "مرحبا Hello"
    assert runner.paths("/wda/tw/ocr") == ["/wda/tw/ocr?level=accurate&languages=en-US,ar-SA", "/wda/tw/ocr?level=accurate"]
    asyncio.run(s.read_text("fast"))  # the default isn't sent again by this session: the fast level is back
    assert runner.paths("/wda/tw/ocr")[-1] == "/wda/tw/ocr?level=fast"
    assert len(runner.paths("/wda/tw/ocr")) == 3


def test_a_language_the_user_chose_is_never_dropped(state, monkeypatch):
    monkeypatch.setattr(session_module, "OCR_LANGUAGES", "ar-SA,fr-FR")
    runner = PickyRunner()
    s = Session(runner)
    asyncio.run(s.ensure())
    with pytest.raises(DeviceError):
        asyncio.run(s.read_text("accurate"))
    assert runner.paths("/wda/tw/ocr") == ["/wda/tw/ocr?level=accurate&languages=ar-SA,fr-FR"]
