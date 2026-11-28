"""Tapwright 2.1.0, round PF1b (review PF1, "tests that don't fail without the change"): the other daemon tests' fakes
can't reach the picture path, so here the same calls run twice on a picture-capable fake: once with picture first on
and the app known fast, once with picture first off (2.0.4). The answers must be the same bytes (but for the times in
them). (The tools that read for their own use on a slow app: test_picture_first_210b, the look inside another tool.)"""
import asyncio

import pytest

from fakes import button, el
from test_daemon import finish, make, started
from test_picture_first_210 import PictureSession, fast

from tapwright import daemon as daemon_module
from tapwright.control import Refused

SCREEN = [button("e1", "Groceries", "groceries"),
          el("e2", "switch", "Wi-Fi", "wifi", rect=(10, 200, 100, 40), value="1"),
          el("e3", "input", "Search", "search", rect=(10, 300, 300, 40))]

CALLS = {
    "look": [("look", {"screenshot": False})],
    "tap by ref, then by id": [("look", {"screenshot": False}),
                               ("tap", {"target": {"ref": "e1"}, "screenshot": False}),
                               ("tap", {"target": {"id": "groceries"}, "screenshot": False})],
    "tap by label, look false, then look": [("tap", {"target": {"label": "Groceries"}, "look": False}),
                                            ("look", {"screenshot": False})],
    "toggle": [("look", {"screenshot": False}), ("toggle", {"target": {"label": "Wi-Fi"}, "screenshot": False})],
    "type_text": [("look", {"screenshot": False}),
                  ("type_text", {"target": {"id": "search"}, "text": "milk", "screenshot": False})],
    "a point, brief": [("look", {"screenshot": False}),
                       ("tap", {"target": {"x": 300, "y": 600}, "screenshot": False, "brief": True})],
    "run": [("look", {"screenshot": False}),
            ("run", {"steps": [{"tool": "tap", "target": {"ref": "e1"}}, {"tool": "tap", "target": {"id": "groceries"}}],
                     "screenshot": False})],
    "not found": [("look", {"screenshot": False}), ("tap", {"target": {"id": "nothing"}, "screenshot": False})],
    # (round PF3) every action whose own reads a slow app's picture view replaces: a fast app's answers are the same bytes
    "toggle at a point": [("look", {"screenshot": False}),
                          ("toggle", {"target": {"x": 60, "y": 220}, "screenshot": False})],
    "type_text at a point, and with no target": [("look", {"screenshot": False}),
                                                 ("type_text", {"target": {"x": 100, "y": 320}, "text": "milk",
                                                                "screenshot": False}),
                                                 ("type_text", {"text": "eggs", "screenshot": False})],
    "type_text by text": [("look", {"screenshot": False}),
                          ("type_text", {"target": {"text": "Search"}, "text": "milk", "screenshot": False})],
    "scroll": [("look", {"screenshot": False}), ("scroll", {"screenshot": False}),
               ("scroll", {"to": "end", "screenshot": False}),
               ("scroll", {"target": {"text": "Groceries"}, "to": "target", "screenshot": False})],
    "back": [("look", {"screenshot": False}), ("back", {"screenshot": False}), ("back", {"look": False})],
    "wait_for": [("look", {"screenshot": False}), ("wait_for", {"text": "Groceries", "timeout": 1}),
                 ("wait_for", {"id": "groceries", "timeout": 1, "look": False})],
    "a run's if": [("look", {"screenshot": False}),
                   ("run", {"steps": [{"tool": "tap", "target": {"ref": "e1"}, "if": {"text": "Groceries"}, "look": False},
                                      {"tool": "tap", "target": {"ref": "e1"}, "if": {"text": "Nothing"}}],
                            "screenshot": False})],
}


def answers(calls, picture_first: bool, monkeypatch) -> list:
    monkeypatch.setattr(daemon_module, "PICTURE_FIRST", picture_first)
    monkeypatch.setattr(daemon_module, "BONUS_DELAY", 0.01)
    said: list = []

    async def go():
        s = PictureSession()
        s.tree = list(SCREEN)
        fast(s)
        d = make(s)
        stop, task = await started(d)
        for name, args in calls:
            try:
                r = await d.run_tool("a", name, args)
                said.append(("ok", r["text"], r.get("image") is not None))
            except Refused as e:
                said.append((e.code, str(e), None))
        await finish(stop, task)
    asyncio.run(go())
    return said


def _no_times(said: list) -> list:
    """The answers without the times in them (`Settled in 0.01 s.`, `within 0.0 s`), which differ from run to run."""
    import re
    return [(code, re.sub(r"\d+\.\d+ s", "N s", text), image) for code, text, image in said]


@pytest.mark.parametrize("calls", list(CALLS.values()), ids=list(CALLS))
def test_a_fast_app_answers_the_same_bytes_with_picture_first_on_and_off(calls, monkeypatch):
    on = _no_times(answers(calls, True, monkeypatch))
    off = _no_times(answers(calls, False, monkeypatch))
    assert on == off
