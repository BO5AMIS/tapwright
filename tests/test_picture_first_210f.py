"""Tapwright 2.1.0, round PF3d: review PF3c's findings fixed by the lead's decisions. The focused field's frame is cut at
the keyboard's measured top (a point on the keys is `covered`, the suggestion bar's word is never the typed text); a line
in the typed field's box is the agent's own only when it is the typed text or ends with it (under 3 characters: only
equal), and the appeared group's rule has the last word; the front is never a guess, is asked after the picture read,
and around scroll's and toggle's reads; an empty read witnesses nothing; an app never read gets the probe's first read
on the action path too. `GateSession` runs picture-path touches through the real Session gate (Z4)."""
import asyncio

import pytest

from fakes import el
from test_daemon import finish, make, started
from test_picture_first_210 import LINES, SHOP, fast
from test_picture_first_210c import FIELD, KEYS, ActSession, picture_view
from test_picture_first_210d import call, keys_up

from tapwright import daemon as daemon_module
from tapwright import ocr
from tapwright import session as session_module
from tapwright import ui
from tapwright.session import FRONT_APP, FRONT_OVER, Front, Session

OTHER = "com.example.notes"
UNDER = (0.0, 50.0, 400.0, 750.0)  # (a text view laid out under the keyboard: its frame holds the keys' whole area)


def run(go):
    asyncio.run(go())


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(daemon_module, "BONUS_DELAY", 0.01)
    monkeypatch.setattr(daemon_module, "KEYS_SHOW_POLL", 0.02)
    monkeypatch.setattr(daemon_module, "KEYS_SHOW_WAIT", 0.1)
    monkeypatch.setattr(daemon_module, "SWITCH_SHOW_WAIT", 0.1)
    monkeypatch.setattr(daemon_module, "TOGGLE_POLL", 0.01)
    monkeypatch.setattr(session_module, "BANNER_WAIT", 0.04)
    monkeypatch.setattr(session_module, "BANNER_POLL", 0.01)


def strs(s, mark):
    return [c for c in s.calls[mark:] if isinstance(c, str)]


# ---- Z4: the real gate (Session._touching, _gate, _front_rules, front_state) under the round's fake ----

class GateSession(ActSession):
    """ActSession whose touches go through the real Session._touching and its gate, and whose front is the real
    Session.front_state over a fake front route (front_app) and process list (the reviewer's, review PF3c)."""

    def __init__(self):
        super().__init__()
        self.tw_version, self.turn = 11, 0
        self.hit = lambda x, y: {"t": "XCUIElementTypeOther", "r": [0, 0, 10, 10], "b": self.app[1], "identity": "verified"}
        self.input_point, self.top_touch, self.seen_app = None, False, None
        self.touch_rules, self._gate_at, self.banner_guard = None, None, False
        self.sent: list = []
        self.app_names = {SHOP: "Shop", OTHER: "Notes"}

        async def foreground_apps():
            now = self.front_now
            return [now.app] if now is not None and now.app else []
        self.device.foreground_apps = foreground_apps

    async def front_app(self):
        now = self.front_now
        if now is None:
            return None
        if now.kind == FRONT_APP:
            return (now.app, 7)
        return (session_module.SPRINGBOARD, None)

    async def _call(self, method, path, payload=None, timeout=None, again=True, once=False):
        if not path.startswith(session_module.HIT_PATH):
            raise AssertionError(f"unexpected runner request {method} {path}")
        x, y = (float(p.split("=")[1]) for p in path.split("?")[1].split("&"))
        return {"value": self.hit(x, y)}

    async def _goes(self, kind, ms, at):
        await self._touching(ms, at)
        await self._gate()
        self.sent.append((kind, at))

    async def tap(self, target, hold_ms=60):
        hit = ui.resolve(self.items, target)
        at = hit if isinstance(hit, tuple) else hit.center
        await self._goes("tap", hold_ms, at)
        return await super().tap(target, hold_ms)

    async def swipe(self, x0, y0, x1, y1, duration_ms=350, hold_ms=0):
        await self._goes("swipe", duration_ms + hold_ms, (x0, y0))
        return await super().swipe(x0, y0, x1, y1, duration_ms, hold_ms)

    async def scroll(self, x0, y0, x1, y1):
        await self._goes("scroll", 300, (x0, y0))
        return await super().scroll(x0, y0, x1, y1)


for _name in ("_touching", "_clear_of_banner", "_gate", "front_state", "_front_rules", "_words", "see_front", "_wait_banner",
              "_banner_guard", "banner_at", "_banner_at", "_portrait_point", "_banner_of", "_hit_once", "_witness_of",
              "_held", "_hold", "channel_free", "_free_step", "_held_wait", "_covered_at_bound"):
    if getattr(Session, _name, None) is not None:
        setattr(GateSession, _name, getattr(Session, _name))


def other_app(s, slow=False):
    s.app = ("Notes", OTHER)
    s.front_now = Front(FRONT_APP, OTHER)
    if slow:
        s.speed.note(OTHER, False, 520.0)
    else:
        fast(s, OTHER)
    s.tree = [el("e1", "input", "Title", "title", rect=(20.0, 110.0, 350.0, 36.0)),
              el("e2", "switch", "Pinned", "pinned", rect=(330.0, 235.0, 51.0, 31.0), checked=False),
              el("e9", "button", "Back", "back", rect=(8.0, 50.0, 60.0, 40.0))]
    s.runner_text = [LINES[0], ocr.Seen("Title", (24.0, 116.0, 60.0, 22.0), 1.0),
                     ocr.Seen("Pinned", (24.0, 240.0, 96.0, 20.0), 1.0),
                     ocr.Seen("Delete all notes", (24.0, 400.0, 160.0, 20.0), 1.0)]


Z4_TOUCHES = (("toggle", {"target": {"x": 355, "y": 250}, "look": False}),
              ("toggle", {"target": {"x": 60, "y": 250}, "look": False}),
              ("scroll", {"target": {"x": 200, "y": 400}, "direction": "down", "look": False}),
              ("scroll", {"direction": "down", "look": False}),
              ("scroll", {"to": "end", "look": False}),
              ("type_text", {"target": {"x": 195, "y": 128}, "text": "hello", "look": False}),
              ("type_text", {"text": "hello", "look": False}),
              ("tap", {"target": {"text": "Delete all notes"}, "look": False}),
              # (finding 7: two answers that touch nothing, now asked about the front)
              ("scroll", {"target": {"text": "Delete all notes"}, "to": "target", "look": False}),
              ("toggle", {"target": {"x": 355, "y": 250}, "value": False, "look": False}))


@pytest.mark.parametrize("owed", [False, True])
@pytest.mark.parametrize("green", [False, True])
@pytest.mark.parametrize("name,args", Z4_TOUCHES)
def test_z4_another_app_came_forward_without_the_agents_call_nothing_is_sent(owed, green, name, args):
    """Review PF3c Z4, as a repo test: the agent's last answer is the slow shop's picture; another app comes forward with
    no call of the agent's. Every picture-path touch is refused `stale` (the gate, or the handler's own front question),
    and nothing reaches the phone; no answer says the other app's words."""
    async def go():
        s = GateSession()
        s.switch = True if green else None
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        if owed:
            got = await call(d, "tap", {"target": {"ref": "o2"}, "look": False})
            assert got[0] == "ok", got
        other_app(s)
        if name == "type_text" and "target" not in args:
            s.runner_text = [*s.runner_text, *KEYS]  # (the other app's keyboard up: the front question decides)
        sent = len(s.sent)
        got = await call(d, name, dict(args))
        assert got[0] == "stale", got
        assert s.sent[sent:] == [] and s.typed == []
        assert "Delete all notes" not in got[1] and "Pinned" not in got[1]
        await finish(stop, task)
    run(go)


def test_z4_the_gate_is_what_refuses_a_picture_path_tap():
    """Without the gate's front rule the toggle's tap would be sent: the refusal is the real gate's words."""
    async def go():
        s = GateSession()
        s.switch = True
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        other_app(s)
        got = await call(d, "toggle", {"target": {"x": 355, "y": 250}, "look": False})
        assert got[0] == "stale" and "where your last look was. Nothing was touched" in got[1] and s.sent == []
        await finish(stop, task)
    run(go)


def test_z4_the_same_app_in_front_is_touched_through_the_gate():
    async def go():
        s = GateSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"ref": "o1"}, "text": "milk", "look": False})
        assert got[0] == "ok" and s.sent == [("tap", (195.0, 128.0))] and s.typed == [("milk", False, False, None)]
        await finish(stop, task)
    run(go)


# ---- decision 1: the field's frame cut at the keyboard's measured top ----

@pytest.mark.parametrize("replace", [False, True])
def test_a_point_on_a_key_inside_a_text_views_frame_is_covered(replace):
    """Run A: the keyboard up, the focused text view's frame (0, 50, 400x750) holds the keys; a point on the key row
    "a s d f …" is the keyboard's: refused `covered`, nothing tapped or typed."""
    async def go():
        s = ActSession()
        keys_up(s)
        s.focus_rect = UNDER
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        taps = len(s.tap_points)
        got = await call(d, "type_text", {"target": {"x": 200, "y": 660}, "text": "milk", "replace": replace,
                                          "screenshot": False})
        assert got[0] == "not_actionable" and got[1].startswith("covered: (200, 660) is on the keyboard"), got
        assert s.tap_points[taps:] == [] and s.typed == []
        # (its suggestion bar too: 40 pt above the keys, inside the frame)
        got = await call(d, "type_text", {"target": {"x": 200, "y": 570}, "text": "milk", "replace": replace,
                                          "screenshot": False})
        assert got[0] == "not_actionable" and got[1].startswith("covered:"), got
        assert s.tap_points[taps:] == [] and s.typed == []
        await finish(stop, task)
    run(go)


def test_a_point_in_the_text_views_part_above_the_keys_is_typed_into():
    async def go():
        s = ActSession()
        keys_up(s)
        s.focus_rect = UNDER
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"x": 200, "y": 400}, "text": "milk", "replace": False,
                                          "screenshot": False})
        assert got[0] == "ok" and s.tap_points[-1] == (200.0, 400.0) and s.typed == [("milk", False, False, None)]
        await finish(stop, task)
    run(go)


@pytest.mark.parametrize("rect,first", [(FIELD, "Sent 4 characters"), (UNDER, "Sent 4 characters")])
def test_the_typed_word_only_in_the_suggestion_bar_is_never_the_typed_text(rect, first):
    """Run A2: the field doesn't show the text, the bar does; with a text view's frame under the keys too."""
    async def go():
        s = ActSession()
        keys_up(s)
        s.focus_rect = rect
        s.typed_shows = False
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        plain = s.type_text

        async def type_text(text, *a, **k):
            done = await plain(text, *a, **k)
            s.runner_text = [*s.runner_text, ocr.Seen(f'"{text}"', (20.0, 560.0, 60.0, 22.0), 1.0)]
            return done
        s.type_text = type_text
        got = await call(d, "type_text", {"text": "milk", "screenshot": False})
        assert got[0] == "ok" and got[1].startswith(first), got
        await finish(stop, task)
    run(go)


def test_the_field_over_the_keys_cut():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        keys = [*LINES, *KEYS]  # (the keys' first row at y 600)
        row, bar = 600.0 - daemon_module.KEYS_ROW_PAD, 600.0 - daemon_module.KEYS_BAR
        assert d._field_over_keys(None, keys) is None
        assert d._field_over_keys(UNDER, list(LINES)) == UNDER  # (no keys: whole)
        assert d._field_over_keys(FIELD, keys) == FIELD  # (far above)
        assert d._field_over_keys((20.0, 537.0, 350.0, 36.0), keys) == (20.0, 537.0, 350.0, 36.0)  # (Z1's composer)
        assert d._field_over_keys((100.0, 550.0, 200.0, 40.0), keys) == (100.0, 550.0, 200.0, row - 550.0)
        assert d._field_over_keys(UNDER, keys) == (0.0, 50.0, 400.0, bar - 50.0)  # (into the keys: above the bar)
        assert d._field_over_keys((0.0, 560.0, 400.0, 200.0), keys) is None
        # (the bar's word inside a text view's frame is the bar's: the keyboard's top is KEYS_BAR above the row)
        word = ocr.Seen("milk", (150.0, 560.0, 60.0, 22.0), 1.0)
        assert d._keys_cover([*keys, word], UNDER) == bar
        assert word not in d._typing_lines([*keys, word], UNDER)
        await finish(stop, task)
    run(go)


# ---- decision 2: the typing's line is the field's content; the group rule has the last word ----

def test_the_typing_line_is_the_text_or_ends_with_it():
    line = daemon_module.Daemon._typing_line
    at = (24.0, 116.0, 200.0, 22.0)

    def seen(text):
        return ocr.Seen(text, at, 1.0)
    assert line(seen("milk"), [(FIELD, "milk")])
    assert line(seen("Milk"), [(FIELD, "milk")])
    assert line(seen("eggs milk"), [(FIELD, "milk", True)])  # (added to what the field held: replace false)
    # (PF2f, review PF2e L6) with replace the field was cleared: a line that only ends with the text is not the typing's
    assert not line(seen("eggs milk"), [(FIELD, "milk")]) and not line(seen("eggs milk"), [(FIELD, "milk", False)])
    assert not line(seen("milk delivered"), [(FIELD, "milk")])
    assert line(seen("481"), [(FIELD, "481")]) and not line(seen("Your code is 481 207"), [(FIELD, "481")])
    assert not line(seen("Your code is 481"), [(FIELD, "481")])  # (PF2f, L6: replace: only the text itself)
    assert line(seen("Your code is 481"), [(FIELD, "481", True)])  # (appended: ends with it, as before)
    assert line(seen("2"), [(FIELD, "2")])
    for short in ("2", "a", "07"):
        assert not line(seen(f"Your code is 481 2{short}"), [(FIELD, short)])  # (under 3: only equal)
    assert line(seen("…ead number two"), [(FIELD, "milk and bread number two")])  # (a long one's last 8)


@pytest.mark.parametrize("text", ["2", "a", "481"])
@pytest.mark.parametrize("target", [None, {"ref": "o1"}])
def test_a_short_typed_text_spares_no_banner_line(text, target):
    """Run B3: a three-line banner arrives as the keys go, its last line over the search field; a short text typed."""
    async def go():
        s = ActSession()
        if target is None:
            keys_up(s)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        banner = [ocr.Seen("Bank", (30.0, 62.0, 60.0, 18.0), 1.0),
                  ocr.Seen("A sign-in was asked for", (30.0, 84.0, 250.0, 18.0), 1.0),
                  ocr.Seen("Your code is 481 207", (30.0, 106.0, 250.0, 18.0), 1.0)]
        plain = s.type_text

        async def type_text(t, *a, **k):
            done = await plain(t, *a, **k)
            s.runner_text = [*s.runner_text, *banner]
            return done
        s.type_text = type_text
        args = {"text": text, "screenshot": False}
        if target is not None:
            args["target"] = target
        r = await d.run_tool("a", "type_text", args)
        assert "Your code" not in r["text"] and '"Bank"' not in r["text"] and "sign-in" not in r["text"], r["text"]
        assert daemon_module.VEIL_APPEARED in r["text"]
        await finish(stop, task)
    run(go)


def test_a_short_typed_text_with_look_false_lets_no_banner_line_be_found():
    """Run B2: typed "2", the banner's line over the field; wait_for its words and a {text} touch on it are refused."""
    async def go():
        s = ActSession()
        keys_up(s)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        body = ocr.Seen("Your code is 481 207", (30.0, 106.0, 250.0, 18.0), 1.0)
        plain = s.type_text

        async def type_text(t, *a, **k):
            done = await plain(t, *a, **k)
            s.runner_text = [*s.runner_text, ocr.Seen("Bank", (30.0, 62.0, 60.0, 18.0), 1.0), body]
            return done
        s.type_text = type_text
        got = await call(d, "type_text", {"text": "2", "look": False})
        assert got[0] == "ok"
        got = await call(d, "wait_for", {"text": "Your code is", "timeout": 1, "look": False})
        assert not got[1].startswith("Done"), got
        got = await call(d, "tap", {"target": {"text": "Your code is 481 207"}, "dry_run": True})
        assert got[0] != "ok", got
        await finish(stop, task)
    run(go)


# ---- low 3: a guessed front ----

def test_a_guessed_front_after_the_tap_types_nothing():
    """Run C: after the focusing tap only the process list names the app (a sheet over it would read the same)."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        plain = s.tap

        async def tap(*a, **k):
            done = await plain(*a, **k)
            s.front_now = Front(FRONT_APP, SHOP, guessed=True)
            return done
        s.tap = tap
        got = await call(d, "type_text", {"target": {"ref": "o1"}, "text": "milk", "submit": True, "look": False})
        assert got[0] == "stale" and got[1].startswith("The phone couldn't say which app is in front now"), got
        assert s.typed == [] and s.focus_asks == []
        await finish(stop, task)
    run(go)


def test_no_target_a_guessed_front_types_nothing():
    """Run C2."""
    async def go():
        s = ActSession()
        keys_up(s)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        s.front_now = Front(FRONT_APP, SHOP, guessed=True)
        got = await call(d, "type_text", {"text": "milk", "submit": True, "look": False})
        assert got[0] == "stale" and s.typed == [] and s.focus_asks == []
        await finish(stop, task)
    run(go)


# ---- low 4: an empty read witnesses nothing ----

@pytest.mark.parametrize("replace", [False, True])
def test_a_read_with_no_line_is_no_witness_of_the_keyboard_down(replace):
    """Run E: the keyboard is up for another field, the read before the tap has no line at all, the runner (wrongly) says
    no field has the focus: not known down; nothing touched, nothing cleared or typed."""
    async def go():
        s = ActSession()
        keys_up(s)
        s.field_at = None
        s.focus_before = ""
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        plain = d._picture_text_or_none
        n = [0]

        async def empty_first():
            n[0] += 1
            return [] if n[0] == 1 else await plain()
        d._picture_text_or_none = empty_first
        taps = len(s.tap_points)
        got = await call(d, "type_text", {"target": {"x": 195, "y": 128}, "text": "milk", "replace": replace,
                                          "screenshot": False})
        assert got[0] == "not_actionable" and s.typed == [] and s.focus_asks == [] and s.tap_points[taps:] == [], got
        await finish(stop, task)
    run(go)


# ---- low 5: the runner can't say, no keys read ----

@pytest.mark.parametrize("focus", [None, "f1"])
def test_a_point_where_keys_can_be_is_not_tapped_when_the_runner_cant_say(focus):
    """Run I: the picture misses the keys; the runner says a field has the focus (f1) or can't say (None)."""
    async def go():
        s = ActSession()
        keys_up(s)
        s.field_at, s.focus_proof = None, False
        s.focus_before = focus
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        plain = d._picture_text_or_none

        async def misses():
            return [x for x in await plain() if x not in KEYS]
        d._picture_text_or_none = misses
        taps = len(s.tap_points)
        got = await call(d, "type_text", {"target": {"x": 80, "y": 670}, "text": "milk", "screenshot": False})
        assert got[0] == "not_actionable" and "may be one of its keys" in got[1], got
        assert s.tap_points[taps:] == [] and s.typed == []
        await finish(stop, task)
    run(go)


# ---- low 6: without a target the front is asked after the read ----

def test_without_a_target_the_front_is_asked_after_the_picture_read():
    """Run D."""
    async def go():
        s = ActSession()
        keys_up(s)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        mark = len(s.calls)
        got = await call(d, "type_text", {"text": "milk", "look": False})
        assert got[0] == "ok"
        calls = [c for c in strs(s, mark) if c in ("front", "read_text", "focused_field", "type_text")]
        assert calls == ["read_text", "front", "focused_field", "type_text"], calls
        await finish(stop, task)
    run(go)


# ---- low 7 and the reviewer's misses: the front around reads that answer with no touch ----

def test_scroll_to_a_text_asks_the_front_around_each_read():
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        mark = len(s.calls)
        got = await call(d, "scroll", {"target": {"text": "Groceries"}, "to": "target", "look": False})
        assert got[0] == "ok" and "already on screen" in got[1]
        calls = [c for c in strs(s, mark) if c in ("front", "read_text")]
        assert calls[:3] == ["front", "read_text", "front"], calls
        plain = s.read_text

        async def read_text(level="accurate"):
            seen = await plain(level)
            s.front_now = Front(FRONT_APP, OTHER)  # (another app came forward as it was read)
            return seen
        s.read_text = read_text
        got = await call(d, "scroll", {"target": {"text": "Groceries"}, "to": "target", "look": False})
        assert got[0] == "stale" and "Nothing was touched" in got[1] and s.scrolls == []
        await finish(stop, task)
    run(go)


def test_toggle_with_a_value_on_another_apps_read_says_nothing_of_its_switch():
    """Run Z4c: no green in the picture; the one tree read is the other app's: stale, never "already false"."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        other_app(s)
        s.last_tree_app = OTHER
        got = await call(d, "toggle", {"target": {"x": 355, "y": 250}, "value": False, "look": False})
        assert got[0] == "stale" and "already" not in got[1] and "Pinned" not in got[1], got
        await finish(stop, task)
    run(go)


def test_the_keyboard_up_branch_asks_the_front_after_the_tap():
    """Mutation N37: the keyboard is up; the tap opens another app whose focused field's frame holds the point."""
    async def go():
        s = ActSession()
        keys_up(s)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        plain = s.tap

        async def tap(*a, **k):
            done = await plain(*a, **k)
            s.app, s.front_now = ("Chat", "com.example.chat"), Front(FRONT_APP, "com.example.chat")
            return done
        s.tap = tap
        got = await call(d, "type_text", {"target": {"x": 195, "y": 128}, "text": "milk", "look": False})
        assert got[0] == "stale" and "The tap was made; nothing was typed" in got[1], got
        assert s.typed == [] and s.focus_asks == []
        await finish(stop, task)
    run(go)


def test_an_optional_steps_text_with_another_app_in_front_goes_to_the_tree():
    """Mutation N25b."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        view = d.control.client("a")
        s.front_now = Front(FRONT_APP, OTHER)
        outer, caller = daemon_module._OUTER_TOOL.set("run"), daemon_module._CALLER.set("a")
        try:
            reads = s.tree_reads()
            await d._skipped(view, None, {"optional": True, "target": {"text": "Cart"}})
            assert s.tree_reads() > reads
        finally:
            daemon_module._CALLER.reset(caller)
            daemon_module._OUTER_TOOL.reset(outer)
        await finish(stop, task)
    run(go)


# ---- decision 5 on the id and no-target paths (mutations N30, N30b, N31, N33, N34) ----

COMPOSER = (20.0, 537.0, 350.0, 36.0)  # centre (195, 555); the keys' first row reads at y 600


def composer(s, keys=False):
    """The composer right above a keyboard with no bar; the typed text replaces its placeholder there."""
    s.field_at = s.focus_rect = COMPOSER
    s.runner_text = [*LINES, ocr.Seen("Message", (24.0, 544.0, 120.0, 22.0), 1.0), *(KEYS if keys else ())]
    s.typed_shows = False
    plain = s.type_text

    async def type_text(text, *a, **k):
        done = await plain(text, *a, **k)
        s.runner_text = [x for x in s.runner_text if x.text != "Message"]
        s.runner_text = [*s.runner_text, ocr.Seen(text, (24.0, 544.0, 60.0, 22.0), 1.0)]
        return done
    s.type_text = type_text


def test_by_an_id_the_fields_own_line_above_a_keyboard_without_a_bar_counts():
    async def go():
        s = ActSession()
        composer(s, keys=True)
        s.tree = [el("e1", "input", "Message", "message", rect=COMPOSER)]
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"id": "message"}, "text": "milk", "replace": False,
                                          "screenshot": False})
        assert got[0] == "ok" and not got[1].startswith("Sent"), got
        await finish(stop, task)
    run(go)


def test_without_a_target_the_fields_own_line_above_a_keyboard_without_a_bar_counts():
    async def go():
        s = ActSession()
        composer(s, keys=True)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"text": "milk", "replace": False, "screenshot": False})
        assert got[0] == "ok" and got[1].startswith("Typed 4 characters into the field with the keyboard's focus"), got
        await finish(stop, task)
    run(go)


def test_the_old_text_of_the_field_counts_on_both_sides():
    """Mutation N34: the field held "milk" already (above a keyboard with no bar), and nothing new showed: "Sent"."""
    async def go():
        s = ActSession()
        keys_up(s)
        s.field_at = s.focus_rect = COMPOSER
        s.runner_text = [*LINES, ocr.Seen("milk", (24.0, 544.0, 60.0, 22.0), 1.0), *KEYS]
        s.typed_shows = False
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"x": 195, "y": 555}, "text": "milk", "replace": False,
                                          "screenshot": False})
        assert got[0] == "ok" and got[1].startswith("Sent 4 characters"), got
        await finish(stop, task)
    run(go)


# ---- decision 8: an app never read gets the probe's first read on the action path ----

class Probed(ActSession):
    """A probe read teaches the app in front (the fake's PictureSession teaches the shop only)."""

    async def _tree_read(self, read):
        if session_module.READ_CAP.get() is None:
            return await super()._tree_read(read)
        self._record("probe")
        saved = self.tier
        self.tier = self.probe_tier
        try:
            return await read()
        finally:
            self.tier = saved
            self.speed.note(self.app[1], self.probe_tier == "full", 300.0)


@pytest.mark.parametrize("tier,pictured", [("full", None), ("shallow", OTHER)])
def test_after_opening_an_app_never_read_the_action_probes_it_first(tier, pictured):
    async def go():
        s = Probed()
        s.probe_tier = tier
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        plain = s.launch

        async def launch(bundle_id, arguments=None):
            done = await plain(bundle_id, arguments)
            other_app(s)
            s.speed = session_module.AppSpeed()
            s.speed.note(SHOP, False, 520.0)  # (the shop still slow; the other app never read)
            return done
        s.launch = launch
        await d.run_tool("a", "open_app", {"app": OTHER, "look": False})
        view = d.control.client("a")
        mark = len(s.calls)
        await call(d, "back", {"look": False})
        assert strs(s, mark).count("probe") == 1, strs(s, mark)
        assert s.speed.known(OTHER)
        outer = daemon_module._OUTER_TOOL.set("tap")
        try:
            assert d._pictured(view) == pictured
        finally:
            daemon_module._OUTER_TOOL.reset(outer)
        mark = len(s.calls)
        await call(d, "back", {"look": False})
        assert "probe" not in strs(s, mark)  # (known now: no second probe)
        await finish(stop, task)
    run(go)


# ---- low 9: an empty text with replace clears ----

def test_an_empty_text_with_replace_clears_the_field():
    """Run U."""
    async def go():
        s = ActSession()
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"ref": "o1"}, "text": "", "screenshot": False})
        assert got[0] == "ok" and got[1].startswith("Cleared the field at (195, 128)"), got
        assert s.focus_asks == [(None, True)] and s.typed == []
        got = await call(d, "type_text", {"target": {"ref": "o1"}, "text": "", "replace": False, "screenshot": False})
        assert got[0] == "bad_params" and "nothing to type" in got[1]
        await finish(stop, task)
    run(go)


def test_an_empty_text_with_replace_that_cant_be_cleared_is_refused():
    async def go():
        s = ActSession()
        s.clears = False
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        got = await call(d, "type_text", {"target": {"ref": "o1"}, "text": "", "screenshot": False})
        assert got[0] == "not_actionable" and "didn't clear" in got[1] and s.typed == []
        await finish(stop, task)
    run(go)


# ---- low 10: no frame from the runner: the tapped line's box ----

def test_no_frame_the_tapped_lines_box_counts_the_typed_text():
    """Run Z1 again, no frame: the composer's own line counts, typed both ways."""
    async def go():
        s = ActSession()
        composer(s)
        s.focus_rect = None
        d = make(s)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        got = await call(d, "type_text", {"target": {"text": "Message"}, "text": "milk", "replace": False,
                                          "screenshot": False})
        assert got[0] == "ok" and got[1].startswith("Typed 4 characters into the field at (84, 555)"), got
        await finish(stop, task)
    run(go)


# ---- low 11: words ----

def test_the_no_target_refusal_says_the_app_as_after_a_tap():
    async def go():
        s = ActSession()
        keys_up(s)
        d = make(s)
        stop, task = await started(d)
        await picture_view(s, d)
        s.app_names[OTHER] = "Notes"
        s.front_now = Front(FRONT_APP, OTHER)
        got = await call(d, "type_text", {"text": "milk", "screenshot": False})
        assert got[0] == "stale" and got[1].startswith(f"Notes ({OTHER}) is in front now, not Shop ({SHOP})"), got
        token = daemon_module._GIVEN.set({SHOP: "Shop"})
        try:
            got = await call(d, "type_text", {"text": "milk", "screenshot": False})
        finally:
            daemon_module._GIVEN.reset(token)
        assert got[0] == "stale" and got[1].startswith("Another app is in front now") and OTHER not in got[1]
        s.front_now = Front(FRONT_OVER, SHOP)
        got = await call(d, "type_text", {"text": "milk", "screenshot": False})
        assert got[0] == "stale" and got[1].startswith("The system is over the app now")
        await finish(stop, task)
    run(go)


# (2.1.0 round PF2d) each agent call 6 s after the one before, as far as the top's proof by sightings goes (conftest.paced)
pytestmark = pytest.mark.usefixtures("paced")
