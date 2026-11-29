"""Opus review PF4d probes (scratch copy only)."""
import asyncio

from fakes import frames_between
from test_daemon import finish, make, started
from test_pf4_210 import AGE, DrawnSession, HEADER, SLIDES, later
from test_pf4b_210 import _screen
from test_picture_first_210 import LINES
from test_veil_210 import BELOW
from test_veil_210b import NOSHOT
from tapwright import ocr

# each slide has its big title (28 pt, as the fakes) and a small tagline of the header's size (16 pt), as the phone's
# promo has ("Last Chance" @34,210 84x15; "Order Now" 73x14) under its poster text
TAGS = [ocr.Seen("Last chance", (20.0, 132.0, 90.0, 16.0), 1.0),
        ocr.Seen("Ends tonight", (20.0, 132.0, 100.0, 16.0), 1.0),
        ocr.Seen("Free delivery", (20.0, 132.0, 110.0, 16.0), 1.0)]


async def _scene(step, tagged, frames=True, total=40.0):
    s = DrawnSession()
    d = make(s)
    stop, task = await started(d)
    t, first, shown = 0.0, None, 0

    def lines(at):
        k = int(at // 3) % 3
        return [LINES[0], HEADER, SLIDES[k], *([TAGS[k]] if tagged else []), *BELOW]
    if frames:
        d.hub.publish(_screen(lines(0.0)))
    while t <= total:
        s.runner_text = lines(t)
        r = await d.run_tool("a", "look", NOSHOT)
        if "Home address" in str(r):
            shown += 1
            first = t if first is None else first
        base = t
        if frames:
            await frames_between(d.hub, lambda x: later(d, x), step, lambda x: _screen(lines(base + x)), 0.5)
        else:
            later(d, step)
        t += step
    await finish(stop, task)
    return first, shown


def test_P1_header_beside_promo_with_a_small_tagline():
    out = {}
    for step in (1.5, 3.5, 5.0):
        for tagged in (False, True):
            out[(step, tagged)] = asyncio.run(_scene(step, tagged))
    print(out)
    for step in (1.5, 3.5, 5.0):
        first, _ = out[(step, True)]
        assert first is not None and first <= AGE + step, (step, out)


# a live element on the header's row, of the header's size, far to its right (a delivery ETA, a points count, a
# timer): it changes every 2 s
TICK = [ocr.Seen(f"{n} min", (300.0, 66.0, 50.0, 16.0), 1.0) for n in (12, 11, 10, 9)]


async def _ticking(step, frames=True, total=30.0):
    s = DrawnSession()
    d = make(s)
    stop, task = await started(d)
    t, first, shown = 0.0, None, 0

    def lines(at):
        return [LINES[0], HEADER, TICK[int(at // 2) % 4], *BELOW]
    if frames:
        d.hub.publish(_screen(lines(0.0)))
    while t <= total:
        s.runner_text = lines(t)
        r = await d.run_tool("a", "look", NOSHOT)
        if "Home address" in str(r):
            shown += 1
            first = t if first is None else first
        base = t
        if frames:
            await frames_between(d.hub, lambda x: later(d, x), step, lambda x: _screen(lines(base + x)), 0.5)
        else:
            later(d, step)
        t += step
    await finish(stop, task)
    return first, shown


def test_P2_header_with_a_ticking_element_on_its_row():
    out = {step: asyncio.run(_ticking(step)) for step in (1.5, 3.5)}
    print(out)
    for step, (first, _) in out.items():
        assert first is not None and first <= AGE + step, out


def test_P2_which_rule(monkeypatch):
    from tapwright import veil
    res = {}
    for name, patch in (("no Q1c", ("SIGN_NEAR", -1e9)), ("no Q2 size", None)):
        with monkeypatch.context() as m:
            if patch:
                m.setattr(veil, *patch)
            else:
                m.setattr(veil, "stacked", lambda a, b: (max(a[1], b[1]) - min(a[1] + a[3], b[1] + b[3])) < veil.STACK_GAP
                          and abs(a[0] - b[0]) <= veil.STACK_EDGE)
            res[name] = asyncio.run(_ticking(1.5))
    print(res)
