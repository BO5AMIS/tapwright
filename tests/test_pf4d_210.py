"""2.1.0 round PF4d: the lead's decisions on Fable's last re-check (REVIEW-PF4b, Q1-Q4). Fable's probes for Q1-Q4 and
the guards of its part 2 (Q5), and the tests each decision adds. Every banner word is made up; no real app is named."""
import asyncio
import io

import pytest
from fakes import frames_between
from PIL import Image, ImageDraw
from test_daemon import finish, make, started
from test_picture_first_210 import LINES, SHOP
from test_pf4_210 import AGE, HEADER, PROMO, STEP, DrawnSession, ShotSession, later
from test_pf4b_210 import _screen
import test_slow_readable_203
from test_veil_210 import BANNER, BELOW, picture
from test_veil_210b import NOSHOT, leaked

from tapwright import daemon as daemon_module
from tapwright import ocr
from tapwright import veil as veillib
from tapwright.session import FRONT_OVER, Front

state = test_slow_readable_203.state  # (the fixture)


def run(go):
    return asyncio.run(go())


def inked(lines, inset=3.0) -> Image.Image:
    """(Fable's) the screen as its lines draw it, each line's stripes `inset` points inside its box (a line's box holds
    its ascenders' room: a line under it need not touch its pixels)."""
    img = Image.new("L", (400, 800), 255)
    draw = ImageDraw.Draw(img)
    for line in lines:
        x, y, w, h = line.rect
        code = sum(ord(c) * (i + 1) for i, c in enumerate(line.text))
        for k in range(int(w)):
            if (k * 7 + code) % 5 < 2:
                draw.line([x + k, y + inset, x + k, y + h - inset], fill=(code % 120) + 20)
    return img


class InkedSession(ShotSession):
    async def read_text_and_picture(self, level="accurate", width=None):
        self.runner_picture = inked([line for line in self.runner_text if line.rect[1] >= 50])
        return await super().read_text_and_picture(level, width)


SENDER = ocr.Seen("Someone Private", (64.0, 62.0, 180.0, 18.0), 1.0)
# a third line of the banner (its text wrapped), under the preview and stacked with it
WRAP = ocr.Seen("and wait at the station door", (64.0, 106.0, 230.0, 18.0), 1.0)
# the banner's "now" at its right edge: not stacked with the sender by the left edge
WHEN = ocr.Seen("now", (336.0, 62.0, 30.0, 14.0), 1.0)
BELOW2 = [ocr.Seen("Milk", (24.0, 250.0, 60.0, 20.0), 1.0), ocr.Seen("Eggs", (24.0, 320.0, 60.0, 20.0), 1.0),
          ocr.Seen("Rice", (24.0, 390.0, 60.0, 20.0), 1.0)]


# ---- Q1 (the lead's decision: a return needs a departure) ----

async def _pre_holds_banner(extra, step=STEP, total=40.0, frames=False):
    """(Fable's Q1) The agent's first look at this screen already shows the banner at rest, with no sign (no plate, no
    clock word, nothing to compare with). One read later a sign fires on the banner (the OCR now reads a line of it that
    the first read missed: text that appeared while the screen stayed). The banner stays (a call's card, a persistent
    banner). The picture never changes from the first look on."""
    s = DrawnSession()
    d = make(s)
    stop, task = await started(d)
    s.runner_text, s.unread = [LINES[0], *BANNER, *BELOW], [extra]
    r = await d.run_tool("a", "look", NOSHOT)
    assert not leaked(r["text"]), r["text"]
    later(d, STEP)
    s.runner_text, s.unread = [LINES[0], *BANNER, extra, *BELOW], []
    t, first, log = 0.0, None, []
    while t <= total:
        r = await d.run_tool("a", "look", NOSHOT)
        log.append((round(t, 1), leaked(r["text"]), daemon_module.VEIL_KEPT in r["text"],
                    daemon_module.VEIL_APPEARED in r["text"]))
        if first is None and leaked(r["text"]):
            first = t
        if frames:
            await frames_between(d.hub, lambda x: later(d, x), step, lambda x: _screen(s.runner_text))
        else:
            later(d, step)
        t += step
    await finish(stop, task)
    return first, log


def test_Q1_a_banner_already_in_the_band_before_the_sign_is_never_let_go_by_a_return():
    """(failed at d4e8a70: listed at 19.5 s) The band "before the sign" already held the banner: it never left."""
    first, log = run(lambda: _pre_holds_banner(WRAP))
    assert log[0][3], log  # (the sign fired: the line appeared)
    assert first is None, (first, log)


def test_Q1b_the_same_at_a_5_s_pace_with_the_stream_between_reads():
    """(failed at d4e8a70: listed at 25 s) The stream's frames show the band as the reads do: no departure either."""
    first, log = run(lambda: _pre_holds_banner(WRAP, step=5.0, total=60.0, frames=True))
    assert first is None, (first, log)


def test_Q1_band_pre_is_kept_only_from_a_read_with_no_sign_and_no_young_line():
    """(the lead's decision, its second half) A read that may already show an unsigned banner (a line younger than
    OWN_AGE in the band) is no "before": the band before the sign stays the one of an older read, or none."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text = [LINES[0], *BELOW]  # (no line in the band: none young)
        await d.run_tool("a", "look", NOSHOT)
        view = d.control.client("a")
        bare = view.band_pre[SHOP]
        assert bare[1] is not None and not bare[0]
        later(d, STEP)
        # a banner comes while the screen below changed (no sign: nothing to tell it by)
        s.runner_text = [LINES[0], *BANNER, *BELOW2]
        r = await d.run_tool("a", "look", NOSHOT)
        kept = view.band_pre[SHOP]
        await finish(stop, task)
        assert daemon_module.VEIL_APPEARED not in r["text"], r["text"]
        # (the banner's lines are young: that read's band is not kept as the "before")
        assert kept[1] is bare[1], "a read with young lines in the band became the band before the sign"
    run(go)


def test_Q1_a_banner_the_ocr_missed_before_the_sign_never_left():
    """The band before the sign holds a banner whose words the OCR missed (no line young, no sign); the next read
    reads them (a sign: they appeared) and the banner stays. The band never departed from that "before": no return,
    no release (at d4e8a70 the run began at once and the carry let go 8 s later)."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.unread = [LINES[0], *BELOW], [*BANNER]
        await d.run_tool("a", "look", NOSHOT)
        later(d, STEP)
        s.runner_text, s.unread = [LINES[0], *BANNER, *BELOW], []
        t, first, log = 0.0, None, []
        while t <= 40.0:
            r = await d.run_tool("a", "look", NOSHOT)
            log.append((round(t, 1), leaked(r["text"]), daemon_module.VEIL_KEPT in r["text"]))
            if first is None and leaked(r["text"]):
                first = t
            later(d, STEP)
            t += STEP
        released = d.control.client("a").band_still[SHOP][1]
        await finish(stop, task)
        assert first is None and released is None, (first, log)
    run(go)


def test_Q1_a_departure_seen_only_in_the_stream_counts():
    """(the stream's half of the rule) The band before the sign held the banner (the OCR missed its words); after the
    sign the stream shows the band without it (it slid up), and the next read shows it again, as before the sign: a
    departure and a return, so the band's run begins there."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        shown, bare = [LINES[0], *BANNER, *BELOW], [LINES[0], *BELOW]
        d.hub.publish(_screen(shown))  # (the stream runs: its frame at the first read shows the banner too)
        s.runner_text, s.unread = [LINES[0], *BELOW], [*BANNER]
        await d.run_tool("a", "look", NOSHOT)
        view = d.control.client("a")
        assert view.band_pre_frame.get(SHOP) is not None
        await frames_between(d.hub, lambda x: later(d, x), STEP, lambda x: _screen(shown))
        s.runner_text, s.unread = shown, []
        await d.run_tool("a", "look", NOSHOT)
        assert view.band_still[SHOP][1] is None and not view.band_left.get(SHOP)
        await frames_between(d.hub, lambda x: later(d, x), STEP, lambda x: _screen(bare if x < STEP else shown))
        assert view.band_left.get(SHOP)
        await d.run_tool("a", "look", NOSHOT)
        begun = view.band_still[SHOP][1]
        await finish(stop, task)
        assert begun is not None
    run(go)


# ---- Q1c (the lead's choice, privacy first: young lines of about one size near a sign go with its layer) ----

def test_Q1c_the_same_when_the_sign_is_on_a_line_not_stacked_with_the_sender():
    """(Fable's Q1c: failed at d4e8a70, listed at 7.5 s) The OCR reads the banner's "now" late, at its right edge."""
    first, log = run(lambda: _pre_holds_banner(WHEN))
    assert first is None, (first, log)


# a banner's action row the OCR reads late: one size with the sender and the preview, 14 pt under the preview (no block
# with it: the gap is STACK_GAP or more), within SIGN_NEAR of it
ROW = ocr.Seen("Reply  Mark as read", (64.0, 116.0, 170.0, 18.0), 1.0)


def test_Q1c_young_lines_of_one_size_within_40_pt_of_a_sign_are_taken_into_its_layer():
    """The sign's line is in no block with the banner's sender and preview (14 pt below the preview), so the block rule
    can't reach them: without the decision their 1.5 s old runs are not the layer's and are listed 8 s later."""
    assert not veillib.stacked(BANNER[1].rect, ROW.rect)
    first, log = run(lambda: _pre_holds_banner(ROW))
    assert log[0][3], log
    assert first is None, (first, log)
    first, log = run(lambda: _pre_holds_banner(ROW, step=5.0, total=60.0, frames=True))
    assert first is None, (first, log)


def test_Q1c_a_proven_line_beside_a_sign_is_untouched():
    """The header proven before the sign (held still OWN_AGE s) stays shown beside a new line of its size that appears
    under it (no block with it: 14 pt below), and is not carried."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text = [LINES[0], HEADER, *BELOW]
        t = 0.0
        while t < AGE + 2 * STEP:
            r = await d.run_tool("a", "look", NOSHOT)
            later(d, STEP)
            t += STEP
        assert "Home address" in r["text"], r["text"]
        near = ocr.Seen("Unseen words here", (60.0, 96.0, 150.0, 16.0), 1.0)
        assert not veillib.stacked(HEADER.rect, near.rect)
        s.runner_text = [LINES[0], HEADER, near, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert "Home address" in r["text"] and "Unseen" not in r["text"], r["text"]
    run(go)


def test_Q1c_a_young_line_of_another_size_beside_a_sign_keeps_its_own_run():
    """A line of another size (factor over 1.3) beside the sign is not taken: the header beside a taller promo."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text = [LINES[0], HEADER, *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        later(d, STEP)
        tall = ocr.Seen("Big new deals", (20.0, 100.0, 200.0, 28.0), 1.0)
        s.runner_text = [LINES[0], HEADER, tall, *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        runs = d.control.client("a").still_top[SHOP]
        await finish(stop, task)
        header = [e for e in runs if abs(e.mark.rect[1] - HEADER.rect[1]) < 2]
        assert header and not header[0].signed, [(e.mark.rect, e.signed) for e in runs]
    run(go)


# ---- Q2 (the lead's decision: lines of about one size on neighbouring rows are one block) ----

async def _second_preview(first, second, session=InkedSession):
    s = session()
    d = make(s)
    stop, task = await started(d)
    t, seen = 0.0, []
    while t <= 6.0 + AGE - STEP:
        s.runner_text = [LINES[0], SENDER, first if t < 6.0 else second, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        seen.append((t, leaked(r["text"]), "Bring" in r["text"]))
        later(d, STEP)
        t += STEP
    await finish(stop, task)
    return seen


def test_Q2_a_second_preview_right_aligned_under_an_unchanged_sender():
    """(Fable's Q2: failed at d4e8a70, sender listed at 9 s) A right-to-left message under a left-to-right sender
    name: their left edges are far apart. The second message renews the banner at 6 s."""
    first = ocr.Seen("Meet at the station at six", (124.0, 84.0, 260.0, 18.0), 1.0)
    second = ocr.Seen("Bring the blue bag along", (144.0, 84.0, 240.0, 18.0), 1.0)
    seen = run(lambda: _second_preview(first, second))
    assert not any(a or b for _, a, b in seen), seen


def test_Q2b_a_second_preview_whose_box_starts_5_pt_right_of_the_senders():
    """(Fable's Q2b) The preview's box starts after a leading emoji or bullet the OCR left out."""
    first = ocr.Seen("Meet at the station at six", (69.0, 84.0, 255.0, 18.0), 1.0)
    second = ocr.Seen("Bring the blue bag along", (69.0, 84.0, 235.0, 18.0), 1.0)
    seen = run(lambda: _second_preview(first, second))
    assert not any(a or b for _, a, b in seen), seen


def test_Q2c_a_short_right_aligned_preview_clear_of_the_sender_sideways():
    """(Fable's Q2c)"""
    first = ocr.Seen("Meet at the station", (270.0, 84.0, 110.0, 18.0), 1.0)
    second = ocr.Seen("Bring the bag", (290.0, 84.0, 90.0, 18.0), 1.0)
    seen = run(lambda: _second_preview(first, second))
    assert not any(a or b for _, a, b in seen), seen


def test_Q2_the_block_rule_by_size():
    """Neighbouring rows (gap under STACK_GAP), heights within STACK_SIZE: one block whatever their left edges; the
    4 pt left-edge rule as before; a taller line (a promo under a header) is none by size."""
    sender = (64.0, 62.0, 180.0, 18.0)
    assert veillib.stacked(sender, (144.0, 84.0, 240.0, 18.0))  # (right-aligned)
    assert veillib.stacked(sender, (69.0, 84.0, 235.0, 18.0))  # (5 pt right)
    assert veillib.stacked(sender, (66.0, 84.0, 235.0, 28.0))  # (left edges within 4 pt: any size)
    assert not veillib.stacked(sender, (20.0, 84.0, 200.0, 28.0))  # (28 / 18 > 1.3, other left edge)
    assert not veillib.stacked(sender, (144.0, 92.0, 240.0, 18.0))  # (a gap of 12: no neighbouring row)
    assert veillib.stacked((60.0, 66.0, 120.0, 16.0), (100.0, 86.0, 200.0, 20.0))  # (20 / 16 = 1.25)
    assert not veillib.stacked(HEADER.rect, PROMO.rect)  # (the fakes' promo is far below the header)


# ---- Q3 (the lead's decision: under "over", the lines below the band must still be there) ----

def test_Q3_a_layer_with_no_text_below_the_band_that_hides_the_apps_lines_goes_to_the_tree():
    """(Fable's Q3) SpringBoard over the app, a banner's plate at the top; below the band none of the app's lines is
    read any more (a blurred backdrop) and the layer shows no text of its own there."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.front_now = Front(FRONT_OVER, SHOP)
        s.runner_picture = picture(plate=True)
        trees = s.tree_reads()
        s.runner_text = [LINES[0], *BANNER]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert s.tree_reads() > trees, r["text"]
    run(go)


def test_Q3_a_last_answer_with_no_line_below_the_band_goes_to_the_tree():
    """"At least one": a last answer that showed nothing below the band can't say the app is still there."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0]], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.front_now = Front(FRONT_OVER, SHOP)
        s.runner_picture = picture(plate=True)
        trees = s.tree_reads()
        s.runner_text = [LINES[0], *BANNER]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert s.tree_reads() > trees, r["text"]
    run(go)


def test_Q3_every_line_below_the_band_must_be_there_not_most():
    """A text-free layer that hides one of the app's three lines below the band (a photo in an expanded notification
    over its upper part): "still there" is every line, not most of them (veil.stayed's half)."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.front_now = Front(FRONT_OVER, SHOP)
        s.runner_picture = picture(plate=True)
        trees = s.tree_reads()
        s.runner_text = [LINES[0], *BANNER, *BELOW[1:]]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert s.tree_reads() > trees, r["text"]
    run(go)


# ---- Q4 (the lead's decision: the witness compares each frame with the frame at the read) ----

def _two_banners(gap: bool):
    """(Fable's Q4) A banner at rest in the first read, the stream's frame of it there at that read (CodeRabbit, PR #32:
    else nothing witnesses from the first read, whatever the witness does); with `gap` it leaves 0.1 s later, the stream
    shows the bare app for 4.5 s, and a second banner with the same words comes 0.25 s before the next read; without,
    the banner stays in every frame. Reads every 5 s, no sign at any. Returns (now - the sender's run's start, its
    runs, the leaks)."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        with_banner, bare = [LINES[0], *BANNER, *BELOW], [LINES[0], *BELOW]
        s.runner_text = with_banner
        d.hub.publish(_screen(with_banner))
        out = []
        r = await d.run_tool("a", "look", NOSHOT)
        out.append(leaked(r["text"]))
        await frames_between(d.hub, lambda x: later(d, x), 5.0,
                             lambda x: _screen(with_banner if x > 4.75 or not gap else bare), 0.25)
        for _ in range(2):
            r = await d.run_tool("a", "look", NOSHOT)
            out.append(leaked(r["text"]))
            await frames_between(d.hub, lambda x: later(d, x), 5.0, lambda x: _screen(with_banner), 0.25)
        runs = d.control.client("a").still_top[SHOP]
        now = d._own_now()
        await finish(stop, task)
        sender = [e for e in runs if abs(e.mark.rect[1] - BANNER[0].rect[1]) < 2]
        return (now - sender[0].since if sender else None), [(e.since, e.signed) for e in sender], out
    return run(go)


def test_Q4_frames_of_the_bare_app_between_two_banners_with_the_same_words_witness_no_stillness():
    """The sender's line did not hold still: it wasn't there for 4.7 s. Its run can't be older than the second banner."""
    age, runs, out = _two_banners(gap=True)
    assert age is not None and age <= 10.5, (age, runs, out)
    # (Fable's probe also asserted that nothing is listed: that is Q4n, the age rule, below)


def test_Q4_the_same_banner_in_every_frame_keeps_its_run_from_the_first_read():
    """(the control, CodeRabbit PR #32) the witness bridges the 5 s gaps: the run goes on from the first read."""
    age, runs, out = _two_banners(gap=False)
    assert age is not None and age >= 15.0, (age, runs, out)


@pytest.mark.xfail(strict=True, reason="review PF4b Q4n, not in the lead's PF4d decisions: the PF2d age rule (a line "
                   "seen at the same place OWN_AGE s apart in reads with no sign) lists a banner's line seen at 0, 5 and "
                   "10 s, at every commit since 10033bf; it rests on the plate firing at a banner's first sighting "
                   "(phone session 2, item 1)")
def test_Q4n_the_same_two_banners_with_no_stream_at_all():
    """(Fable's Q4n, for comparison across commits) reads at 0, 5 and 10 s, no frames: what the age rule alone does."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        out = []
        for _ in range(3):
            r = await d.run_tool("a", "look", NOSHOT)
            out.append(leaked(r["text"]))
            later(d, 5.0)
        await finish(stop, task)
        assert not any(out), out
    run(go)


def test_Q4_the_frame_at_the_read_is_the_reference():
    """A frame published just before the read shows the bare app; the read shows the banner (it came in between).
    Every frame after the read shows the banner as the read did, but the reference is the frame at the read: unlike,
    so no witness bridges the gap (before PF4d the first frame after the read was the reference and the run went on)."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        with_banner, bare = [LINES[0], *BANNER, *BELOW], [LINES[0], *BELOW]
        d.hub.publish(_screen(bare))
        s.runner_text = with_banner
        await d.run_tool("a", "look", NOSHOT)
        runs = d.control.client("a").still_top[SHOP]
        sender = [e for e in runs if abs(e.mark.rect[1] - BANNER[0].rect[1]) < 2]
        await frames_between(d.hub, lambda x: later(d, x), 5.0, lambda x: _screen(with_banner))
        await finish(stop, task)
        assert sender and sender[0].watch is not None and not sender[0].watch.bridges(d._own_now())
    run(go)


def test_Q4_a_frame_of_another_size_breaks_the_run():
    """The frame at the read and a later one of another size (a resize of the stream, a turn): no witness."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        lines = [LINES[0], *BANNER, *BELOW]
        d.hub.publish(_screen(lines))
        s.runner_text = lines
        await d.run_tool("a", "look", NOSHOT)
        runs = d.control.client("a").still_top[SHOP]

        def other(x):
            img = Image.open(io.BytesIO(_screen(lines))).convert("L")
            if x > 2.0:
                img = img.resize((384, 768))  # (another size: what is compared isn't the same picture)
            out = io.BytesIO()
            img.convert("RGB").save(out, "JPEG", quality=85)
            return out.getvalue()
        await frames_between(d.hub, lambda x: later(d, x), 5.0, other)
        await finish(stop, task)
        assert runs and all(e.watch is not None and not e.watch.bridges(d._own_now()) for e in runs)
    run(go)


def test_Q4_a_read_with_no_frame_before_it_bridges_nothing():
    """No frame at or before the read: nothing to compare the stream with, no witness (the gap rule alone)."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        lines = [LINES[0], *BANNER, *BELOW]
        s.runner_text = lines
        await d.run_tool("a", "look", NOSHOT)
        runs = d.control.client("a").still_top[SHOP]
        await frames_between(d.hub, lambda x: later(d, x), 5.0, lambda x: _screen(lines))
        await finish(stop, task)
        assert runs and all(e.watch is not None and not e.watch.bridges(d._own_now()) for e in runs)
    run(go)


# ---- Q5 (Fable's guards for PF4c's return rule: they passed at d4e8a70 and must still) ----

OTHER = [ocr.Seen("Another Person", (64.0, 62.0, 170.0, 18.0), 1.0),
         ocr.Seen("The door code is 7731", (64.0, 84.0, 220.0, 18.0), 1.0)]


def bad(text):
    return leaked(text) or "Another" in text or "7731" in text


async def _second(step, banner2, below2, back_at, frames=True, total=40.0):
    """The promo carried with a banner (test_pf4b_210._banner_leaves); the banner leaves, the band returned; `back_at`
    s later a second banner comes (no plate, no clock word) and stays."""
    s = DrawnSession()
    d = make(s)
    stop, task = await started(d)
    s.runner_text, s.unread = [LINES[0], HEADER, *BELOW], [PROMO]
    for _ in range(8):
        await d.run_tool("a", "look", NOSHOT)
        await frames_between(d.hub, lambda x: later(d, x), STEP, lambda x: _screen([*s.runner_text, *s.unread]))
    s.runner_text, s.unread = [LINES[0], *BANNER, PROMO, *BELOW], []
    r = await d.run_tool("a", "look", NOSHOT)
    assert not bad(r["text"]), r["text"]
    after = [LINES[0], HEADER, PROMO, *BELOW]
    again = [LINES[0], *banner2, PROMO, *below2]
    await frames_between(d.hub, lambda x: later(d, x), step, lambda x: _screen(after))
    t, first, log = 0.0, None, []
    while t <= total:
        now = again if t >= back_at else after
        s.runner_text = now
        r = await d.run_tool("a", "look", NOSHOT)
        log.append((round(t, 1), bad(r["text"]), daemon_module.VEIL_KEPT in r["text"]))
        if first is None and bad(r["text"]):
            first = t
        base = t
        if frames:
            await frames_between(d.hub, lambda x: later(d, x), step,
                                 lambda x: _screen(again if base + x >= back_at else after))
        else:
            later(d, step)
        t += step
    await finish(stop, task)
    return first, log


def test_Q5a_the_same_banner_comes_back_during_the_8_s_and_stays():
    for step in (1.5, 3.5, 5.0):
        for frames in (True, False):
            first, log = asyncio.run(_second(step, BANNER, BELOW, 4.0, frames))
            assert first is None, (step, frames, first, log)


def test_Q5b_another_banner_comes_during_the_8_s_while_the_screen_below_changed():
    for step in (1.5, 3.5, 5.0):
        for frames in (True, False):
            first, log = asyncio.run(_second(step, OTHER, BELOW2, 4.0, frames))
            assert first is None, (step, frames, first, log)


def test_Q5c_another_banner_comes_during_the_8_s_on_a_screen_that_stayed():
    for step in (1.5, 3.5, 5.0):
        first, log = asyncio.run(_second(step, OTHER, BELOW, 4.0))
        assert first is None, (step, first, log)


def test_Q5d_a_banner_one_step_before_the_release_would_fall():
    for back in (6.0, 7.0, 7.5, 8.0):
        for step in (1.5, 3.5):
            first, log = asyncio.run(_second(step, OTHER, BELOW2, back))
            assert first is None, (back, step, first, log)
