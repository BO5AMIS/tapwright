"""2.1.0 round PF4b: Fable's review of PF4 (H1-H4, M2). Fable's probes first (R1-R4, as written), then the tests of
the lead's decisions. Every banner word is made up; no real app is named."""
import asyncio

from PIL import Image, ImageDraw

from test_daemon import finish, make, started
from test_picture_first_210 import LINES, SHOP
from test_pf4_210 import (AGE, BANNER_PLATE, DrawnSession, HEADER, STEP, ShotSession, drawn, later,  # noqa: F401
                          shows)
import test_slow_readable_203
from test_veil_210 import BANNER, BELOW, jpeg, picture
from test_veil_210b import NOSHOT, leaked

from tapwright import daemon as daemon_module
from tapwright import ocr
from tapwright import session as session_module
from tapwright.session import Front, FRONT_OVER

state = test_slow_readable_203.state  # (the fixture)


def run(go):
    return asyncio.run(go())


async def looks(d, s, seconds, step=STEP, out=None, tag=""):
    """Looks every `step` s for `seconds`; returns the time of the first leak (None: none)."""
    t = 0.0
    first = None
    while t <= seconds:
        r = await d.run_tool("a", "look", NOSHOT)
        if out is not None:
            out.append((tag, round(t, 1), leaked(r["text"]), daemon_module.VEIL_KEPT in r["text"]))
        if first is None and leaked(r["text"]):
            first = t
        later(d, step)
        t += step
    return first


# ---- R1: a carried line forgets that it came with a sign once two reads lie more than STILL_GAP apart ----

def test_R1_a_banner_that_stays_is_never_listed_after_the_agent_paused_5_s():
    """A banner comes between two looks (its lines appear: a sign; no plate in the picture: a weak one), the agent
    thinks for 5 s, then looks every 1.5 s. The banner stays (persistent style, or renewed). No clock word, as on the
    phone's slow app. Before PF4 its lines were carried for as long as they were read."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text = [LINES[0], *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        later(d, STEP)
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]) and daemon_module.VEIL_APPEARED in r["text"], r["text"]
        later(d, 5.0)  # (the agent thinks)
        log = []
        first = await looks(d, s, 3 * AGE, out=log)
        await finish(stop, task)
        assert first is None, (first, log)
    run(go)


def test_R1b_the_same_banner_with_looks_every_1_5_s_and_no_pause():
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text = [LINES[0], *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        later(d, STEP)
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        log = []
        first = await looks(d, s, 4 * AGE, out=log)
        await finish(stop, task)
        assert first is None, (first, log)
    run(go)


def test_R1c_a_banner_whose_plate_shows_in_every_picture_is_never_listed_pauses_or_not():
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text = [LINES[0], *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        later(d, STEP)
        s.plate = BANNER_PLATE
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        for pause in (0.0, 5.0, 0.0, 9.0, 0.0):
            later(d, pause)
            assert await looks(d, s, 2 * AGE) is None, pause
        await finish(stop, task)
    run(go)


# ---- R2: the group rule's own case with glyphs as a font draws them (ink a few points inside the line's box) ----

def inked(lines, inset=3.0) -> Image.Image:
    """As test_pf4_210.drawn, the ink `inset` points inside each box's top and bottom: a line's box as the phone's
    OCR gives it holds the ascenders' and descenders' room, not ink to its edge."""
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


def test_R2_a_second_preview_under_an_unchanged_sender_with_ink_inside_the_boxes():
    """test_pf4_210's guard, unchanged but for the ink: the preview's box is 4 pt under the sender's, its ink 3 pt
    inside its box (7 pt under the sender's box: outside STILL_PAD). The second message renews the banner at 6 s."""
    async def go():
        s = InkedSession()
        d = make(s)
        stop, task = await started(d)
        first = ocr.Seen("Meet at the station at six", (64.0, 84.0, 260.0, 18.0), 1.0)
        second = ocr.Seen("Bring the blue bag along", (64.0, 84.0, 240.0, 18.0), 1.0)
        t = 0.0
        seen = []
        while t <= 6.0 + AGE - STEP:
            s.runner_text = [LINES[0], SENDER, first if t < 6.0 else second, *BELOW]
            r = await d.run_tool("a", "look", NOSHOT)
            seen.append((t, leaked(r["text"]), "Bring" in r["text"]))
            later(d, STEP)
            t += STEP
        await finish(stop, task)
        assert not any(a or b for _, a, b in seen), seen
    run(go)


def test_R2b_the_same_with_the_previews_box_7_pt_under_the_senders_and_ink_to_the_edge():
    """A banner whose lines stand 7 pt apart (a subtitle's pitch): nothing of the preview lies in the sender's pad."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        first = ocr.Seen("Meet at the station at six", (64.0, 87.0, 260.0, 18.0), 1.0)
        second = ocr.Seen("Bring the blue bag along", (64.0, 87.0, 240.0, 18.0), 1.0)
        t = 0.0
        seen = []
        while t <= 6.0 + AGE - STEP:
            s.runner_text = [LINES[0], SENDER, first if t < 6.0 else second, *BELOW]
            r = await d.run_tool("a", "look", NOSHOT)
            seen.append((t, leaked(r["text"]), "Bring" in r["text"]))
            later(d, STEP)
            t += STEP
        await finish(stop, task)
        assert not any(a or b for _, a, b in seen), seen
    run(go)


# ---- R3: finding 2's fast path lists what is below the band of a picture taken with SpringBoard over the app ----

PRIVATE = ocr.Seen("Your code is 481 902", (40.0, 300.0, 300.0, 20.0), 1.0)
REPLY = ocr.Seen("Reply to Someone", (40.0, 420.0, 200.0, 20.0), 1.0)


def test_R3_a_system_layer_larger_than_a_banner_is_not_listed_by_the_fast_path():
    """SpringBoard over the app (the front route), a banner's plate at the top of the picture, no clock word (the slow
    app's case on the phone). What is over the app reaches below the band (an expanded notification: the owner pulled
    the banner down; Notification Center's list scrolled up under a card at the top). Before PF4 no picture was read
    in this state at all."""
    async def go():
        s = ShotSession()
        s.front_now = Front(FRONT_OVER, SHOP)
        s.runner_picture = picture(plate=True)
        s.runner_text = [LINES[0], *BANNER, PRIVATE, REPLY]
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert "481" not in r["text"] and "Reply to" not in r["text"], r["text"]
    run(go)


def test_R3b_the_same_when_the_layer_came_while_the_text_was_read():
    async def go():
        s = ShotSession()
        s.runner_picture = picture(plate=True)
        s.runner_text = [LINES[0], *BANNER, PRIVATE, REPLY]
        plain = s.read_text_and_picture

        async def read(level="accurate", width=None):
            got = await plain(level, width)
            s.front_now = Front(FRONT_OVER, SHOP)
            return got
        s.read_text_and_picture = read
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert "481" not in r["text"] and "Reply to" not in r["text"], r["text"]
    run(go)


def test_R3c_a_stale_hit_frame_is_evidence_for_whatever_is_over_the_app_now():
    """A touch's gate saw a banner 7 s ago (its frame kept as banner_said). Now SpringBoard is over the app with
    something else (no plate in the picture, no clock word): the fast path answers from the picture all the same."""
    async def go():
        import time
        s = ShotSession()
        s.front_now = Front(FRONT_OVER, SHOP)
        s.runner_picture = picture(plate=False)
        s.runner_text = [LINES[0], PRIVATE, REPLY]
        s.banner_said = (session_module.BANNER_OVER, time.monotonic() - 7.0, [8, 56, 384, 73])
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert "481" not in r["text"] and "Reply to" not in r["text"], r["text"]
    run(go)


# ---- R4: what the still tracker keeps between answers ----

def test_R4_nothing_kept_between_answers_holds_a_banners_text():
    """veil.py's promise: "Nothing here keeps a line's text: what is remembered between answers is a keyed digest of
    it, its length and its place"."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text = [LINES[0], *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        later(d, STEP)
        s.plate = BANNER_PLATE
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        view = d.control.client("a")
        kept = view.picture.veil
        texts = [line.text for group in ("owned", "new", "proven") for line in getattr(kept.judged, group, ())]
        await finish(stop, task)
        assert not any(leaked(t) for t in texts), texts
    run(go)


# ==== the lead's decisions (PF4b) ====

# ---- H3: under SpringBoard-over, a picture answer only from lines the agent's last answer listed there ----

def _over_after_a_look(s, d):
    """The agent looked at the app (no banner); the next look finds SpringBoard over it with a banner's plate."""
    async def go():
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
        await d.run_tool("a", "look", NOSHOT)
        s.front_now = Front(FRONT_OVER, SHOP)
        s.runner_picture = picture(plate=True)
    return go()


def test_H3_a_line_below_the_band_the_last_answer_did_not_list_sends_the_look_to_the_tree():
    """An earlier picture answer of the app exists, the banner's plate shows, but a line below the band is new (an
    expanded notification's message): the tree answers, nothing of that line is listed."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        await _over_after_a_look(s, d)
        trees = s.tree_reads()
        s.runner_text = [LINES[0], *BANNER, *BELOW, PRIVATE]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert "481" not in r["text"] and not leaked(r["text"]), r["text"]
        assert s.tree_reads() > trees, s.calls
    run(go)


def test_H3_a_line_below_the_band_that_moved_more_than_4_pt_sends_the_look_to_the_tree():
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        await _over_after_a_look(s, d)
        trees = s.tree_reads()
        moved = [ocr.Seen(line.text, (line.rect[0], line.rect[1] + 6.0, line.rect[2], line.rect[3]), 1.0)
                 for line in BELOW]
        s.runner_text = [LINES[0], *BANNER, *moved]
        await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert s.tree_reads() > trees, s.calls
    run(go)


def test_H3_the_same_lines_below_the_band_answer_from_the_picture():
    """(the guard: finding 2's fast path stays for a banner over the screen the agent saw)"""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        await _over_after_a_look(s, d)
        trees = s.tree_reads()
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert s.tree_reads() == trees and not leaked(r["text"]) and '"Groceries"' in r["text"], r["text"]
    run(go)


def test_H3_a_hit_frame_3_s_old_is_no_evidence_of_a_banner_now():
    """A touch's gate saw a banner 3 s ago (within the 8 s a cut stands, past the 2 s the fast path takes it for).
    SpringBoard is over the app, no plate, no clock word: the tree answers."""
    async def go():
        import time
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        await _over_after_a_look(s, d)
        s.runner_picture = picture(plate=False)
        s.runner_text = [LINES[0], *BELOW]
        s.banner_said = (session_module.BANNER_OVER, time.monotonic() - 3.0, [8, 56, 384, 73])
        trees = s.tree_reads()
        await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert s.tree_reads() > trees, s.calls
    run(go)


# ---- H1: a banner that stays; the carry's release rule ----

def test_H1_a_band_unchanged_since_the_sign_keeps_the_carry_for_as_long_as_it_stays():
    """The lead's release rule: a band that never changed since the last layer sign (a banner that stays, no plate, no
    clock word) never begins the run the release waits on. 30 s of looks every 1.5 s: the "seen earlier" note in each."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text = [LINES[0], *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        later(d, STEP)
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        notes = []
        for _ in range(20):
            later(d, STEP)
            r = await d.run_tool("a", "look", NOSHOT)
            notes.append((daemon_module.VEIL_KEPT in r["text"], leaked(r["text"])))
        await finish(stop, task)
        assert all(kept and not leak for kept, leak in notes), notes
    run(go)


def test_H1_a_run_on_a_carried_line_begins_signed_after_a_pause():
    """R1's mark: the carry holds the banner's lines; after 5 s with no read their runs begin again, signed."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text = [LINES[0], *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        later(d, STEP)
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        later(d, 5.0)
        await d.run_tool("a", "look", NOSHOT)
        runs = d.control.client("a").still_top[SHOP]
        await finish(stop, task)
        banner_runs = [e for e in runs if e.mark.rect[1] < 140 and e.mark.rect[1] > 50]
        assert banner_runs and all(e.signed for e in banner_runs), runs
    run(go)


def test_H1_a_carried_line_the_apps_own_tree_says_at_its_place_is_let_go():
    """The other release: a whole tree read of the app (its words at their place, the picture there unchanged since:
    _tree_shown) proves a carried line the app's own; the carry lets go of it."""
    d = make(DrawnSession())
    from tapwright import ui, veil as veillib
    from tapwright.daemon import PictureSeen
    promo = ocr.Seen("Fresh deals daily", (20.0, 160.0, 200.0, 20.0), 1.0)
    lines = [promo, *BELOW]
    pic = jpeg(drawn([line for line in lines if line.rect[1] >= 50]))
    layer = veillib.Veil(None, "appeared", reach=veillib.TOP_BAND)
    before = PictureSeen(SHOP, {f"o{n}": line for n, line in enumerate(BELOW, 1)}, 0,
                         veillib.marks([promo, *BELOW]), layer, (veillib.mark(promo),), frozenset(), 0.0)
    held = d._veil(lines, pic, before)
    assert held.why == "carried" and held.covers(promo.rect)
    said = ((veillib.digest(ui.norm_text(promo.text)), (18.0, 158.0, 204.0, 24.0)),)
    got = d._veil(lines, pic, before, tree=said)
    assert got.why != "carried" and not got.covers(promo.rect), got
    assert veillib.mark(promo).digest in {m.digest for m in got.judged.released}


# ---- H2: lines stacked as one block hold still as one ----

def test_H2_stacked_lines_are_one_block_by_their_left_edge_and_gap():
    from tapwright import veil as veillib
    sender, preview = (64.0, 62.0, 180.0, 18.0), (66.0, 91.0, 240.0, 18.0)  # (left edges 2 pt apart, gap 11 pt)
    assert veillib.stacked(sender, preview)
    # (PF4d, review PF4b Q2, the lead's decision: this replaces "5 pt apart is no block") left edges 5 pt apart, one
    # size on neighbouring rows: one block
    assert veillib.stacked(sender, (69.0, 84.0, 240.0, 18.0))
    assert not veillib.stacked(sender, (69.0, 84.0, 240.0, 28.0))  # (5 pt apart and another size: none)
    assert not veillib.stacked(sender, (64.0, 92.0, 240.0, 18.0))  # (a gap of 12 pt)
    assert veillib.blocks([sender, preview, (64.0, 112.0, 100.0, 16.0), (18.0, 90.0, 200.0, 28.0)])[:3] == [
        veillib.blocks([sender, preview, (64.0, 112.0, 100.0, 16.0), (18.0, 90.0, 200.0, 28.0)])[0]] * 3
    got = veillib.blocks([sender, (18.0, 90.0, 200.0, 28.0)])
    assert got[0] != got[1]


def test_H2_a_changed_line_restarts_the_runs_of_its_whole_block():
    """A second preview under an unchanged sender whose own pixels it doesn't touch (ink inside the boxes): the sender's
    run begins again at the change."""
    async def go():
        s = InkedSession()
        d = make(s)
        stop, task = await started(d)
        first = ocr.Seen("Meet at the station at six", (64.0, 84.0, 260.0, 18.0), 1.0)
        second = ocr.Seen("Bring the blue bag along", (64.0, 84.0, 240.0, 18.0), 1.0)
        for n in range(4):
            s.runner_text = [LINES[0], SENDER, first if n < 3 else second, *BELOW]
            await d.run_tool("a", "look", NOSHOT)
            if n < 3:
                later(d, STEP)
        runs = d.control.client("a").still_top[SHOP]
        now = d._own_now()
        await finish(stop, task)
        sender = [e for e in runs if abs(e.mark.rect[1] - SENDER.rect[1]) < 2]
        assert sender and sender[0].since == now, (sender, now)
    run(go)


def test_H2_a_header_with_another_left_edge_beside_a_turning_promo_still_proves_alone():
    """(finding 3 survives) the phone's header at x 76, the promo's lines at x 18: no block; the promo 8 pt under it."""
    async def go():
        s = InkedSession()
        d = make(s)
        stop, task = await started(d)
        header = ocr.Seen("Home address", (76.0, 66.0, 120.0, 16.0), 1.0)
        slides = [ocr.Seen(text, (18.0, 90.0, 200.0, 28.0), 1.0) for text in ("Deals you love", "New flavors here")]
        t, seen_at = 0.0, []
        while t <= 2 * AGE:
            s.runner_text = [LINES[0], header, slides[int(t // 3) % 2], *BELOW]
            r = await d.run_tool("a", "look", NOSHOT)
            assert not any(f'"{x.text}"' in r["text"] for x in slides), r["text"]
            if f'"{header.text}"' in r["text"]:
                seen_at.append(t)
            later(d, STEP)
            t += STEP
        await finish(stop, task)
        assert seen_at and seen_at[0] <= AGE + STEP, seen_at
    run(go)


# ---- M2: what the still tracker is handed keeps no text, and nothing of it outlives the read ----

def test_M2_the_judged_sets_name_lines_by_a_keyed_digest_never_their_text():
    d = make(DrawnSession())
    lines = [LINES[0], *BANNER, *BELOW]
    pic = jpeg(drawn([line for line in lines if line.rect[1] >= 50], BANNER_PLATE))
    got = d._veil(d._picture_lines(lines), pic)
    judged = got.judged
    groups = [judged.owned, judged.fresh, judged.proven, judged.marked]
    assert judged.owned and judged.marked
    for group in groups:
        for key in group:
            assert isinstance(key, tuple) and isinstance(key[0], bytes) and len(key) == 2, key
    words = {line.text for line in BANNER}
    assert not any(w in repr(groups) for w in words)


def test_M2_the_answers_kept_layer_holds_nothing_of_the_judging():
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text = [LINES[0], *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        later(d, STEP)
        s.plate = BANNER_PLATE
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        view = d.control.client("a")
        await finish(stop, task)
        assert view.picture.veil is not None and view.picture.veil.judged is None
        runs = view.still_top[SHOP]
        assert all(e.patch is None for e in runs if e.signed and 50 < e.mark.rect[1] < 130), runs
    run(go)


# ---- H4: stillness witnessed from the live stream between reads, at the agent's pace ----

from fakes import frames_between  # noqa: E402
from test_pf4_210 import PROMO, SLIDES  # noqa: E402


def _screen(lines, plate=None) -> bytes:
    return jpeg(drawn([line for line in lines if line.rect[1] >= 50], plate))


async def _header_beside_promo(step, frames=True, total=40.0, every=0.5):
    """Fable's F3 scene at another pace: the header's first look shown, how many shown, a promo slide ever listed."""
    s = DrawnSession()
    d = make(s)
    stop, task = await started(d)
    t, first, shown, slide = 0.0, None, 0, False

    def lines(at):
        return [LINES[0], HEADER, SLIDES[int(at // 3) % 3], *BELOW]
    if frames:
        # (PF4d, review PF4b Q4, the lead's decision) the witness compares every frame with the stream's frame at the
        # read: the stream runs at the first look too (a read with no frame at it is witnessed by nothing)
        d.hub.publish(_screen(lines(0.0)))
    while t <= total:
        s.runner_text = lines(t)
        r = await d.run_tool("a", "look", NOSHOT)
        slide = slide or any(shows(r, x) for x in SLIDES)
        if shows(r, HEADER):
            shown += 1
            first = t if first is None else first
        base = t
        if frames:
            await frames_between(d.hub, lambda x: later(d, x), step, lambda x: _screen(lines(base + x)), every)
        else:
            later(d, step)
        t += step
    await finish(stop, task)
    return first, shown, slide


def test_H4_the_header_beside_a_turning_promo_shows_from_about_8_s_at_3_5_and_5_s_paces():
    """(review PF4 H4: 0 of 18 and 0 of 13 looks) the stream's frames between reads witness the header's place still."""
    for step in (3.5, 5.0):
        first, shown, slide = asyncio.run(_header_beside_promo(step))
        assert first is not None and AGE <= first <= AGE + step, (step, first)
        assert shown >= int((40.0 - first) / step), (step, shown)
        assert not slide


def test_H4_a_gap_with_too_few_frames_carries_no_run():
    """(a frame every 2 s of a 5 s gap: less than one per 1.5 s) nothing is witnessed: the header waits as before."""
    first, _, _ = asyncio.run(_header_beside_promo(5.0, every=2.0))
    assert first is None, first


def test_H4_one_unlike_frame_in_the_gap_ends_the_run():
    """The header beside the turning promo at a 5 s pace (it shows from about 8 s with the stream between reads), but
    one frame in each gap shows a banner over the header for a moment: no run goes on across a gap, the header waits."""
    async def go():
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        t, seen = 0.0, []

        def lines(at):
            return [LINES[0], HEADER, SLIDES[int(at // 3) % 3], *BELOW]
        over = [LINES[0], *BANNER, *BELOW]
        while t <= 40.0:
            s.runner_text = lines(t)
            r = await d.run_tool("a", "look", NOSHOT)
            seen.append(shows(r, HEADER))
            base = t
            await frames_between(d.hub, lambda x: later(d, x), 5.0,
                                 lambda x: _screen(over, BANNER_PLATE) if x == 2.5 else _screen(lines(base + x)))
            t += 5.0
        await finish(stop, task)
        assert not any(seen), seen
    run(go)


def test_H4_the_carry_lets_go_after_a_banner_at_3_5_and_5_s_paces():
    """(review PF4 H4: the "seen earlier" note in every look for 90 s, the header never shown) the banner left; the
    stream's frames witness the band still between reads; the carry ends and the header shows from about 8 s. (PF4c:
    the band returned to what it was before the sign: the promo was in the picture all along, unread until then)"""
    async def go(step):
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.unread = [LINES[0], HEADER, *BELOW], [PROMO]
        for _ in range(8):
            await d.run_tool("a", "look", NOSHOT)
            await frames_between(d.hub, lambda x: later(d, x), STEP, lambda x: _screen([*s.runner_text, *s.unread]))
        s.plate = BANNER_PLATE
        s.runner_text, s.unread = [LINES[0], *BANNER, PROMO, *BELOW], []
        await d.run_tool("a", "look", NOSHOT)
        after = [LINES[0], HEADER, PROMO, *BELOW]
        await frames_between(d.hub, lambda x: later(d, x), step, lambda x: _screen(after))
        s.plate, s.runner_text = None, after
        t, notes, first = 0.0, [], None
        while t <= 30.0:
            r = await d.run_tool("a", "look", NOSHOT)
            assert not leaked(r["text"]), r["text"]
            notes.append(daemon_module.VEIL_KEPT in r["text"])
            if shows(r, HEADER) and first is None:
                first = t
            await frames_between(d.hub, lambda x: later(d, x), step, lambda x: _screen(after))
            t += step
        await finish(stop, task)
        return notes, first
    for step in (3.5, 5.0):
        notes, first = asyncio.run(go(step))
        assert first is not None and first <= AGE + step, (step, first, notes)
        assert not any(notes[-3:]), (step, notes)


def test_H4_a_banner_that_stays_is_never_listed_with_the_stream_between_slow_reads():
    """R1 and R1b at an agent's pace, the stream's frames showing the banner at rest all the while (its lines' runs go
    on across the gaps, signed; the band unchanged since its sign): never listed, never let go."""
    async def go(step, plate):
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text = [LINES[0], *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        later(d, STEP)
        s.plate = plate
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        out = []
        for _ in range(12):
            r = await d.run_tool("a", "look", NOSHOT)
            out.append((leaked(r["text"]), daemon_module.VEIL_KEPT in r["text"] or daemon_module.VEIL_TOP in r["text"]))
            await frames_between(d.hub, lambda x: later(d, x), step, lambda x: _screen(s.runner_text, plate))
        await finish(stop, task)
        return out
    for step in (1.5, 3.5, 5.0, 10.0):
        for plate in (None, BANNER_PLATE):
            out = asyncio.run(go(step, plate))
            assert not any(leak for leak, _ in out) and all(cut for _, cut in out[1:]), (step, plate, out)


# ---- PF4c (PF4b's open point 1, the lead's decision): the carry lets go by stillness only after the band RETURNED ----

def _slid(lines, dy):
    return [ocr.Seen(line.text, (line.rect[0], line.rect[1] + dy, line.rect[2], line.rect[3]), line.score)
            for line in lines]


async def _slide_in_then_rest(step, frames=True, total=36.0):
    """A banner slides in during the sign read (its lines 10 pt higher, mid-slide; no plate, no clock word), then rests
    and stays. Looks every `step` s, the stream's frames between them; the first leak's time after the sign (None)."""
    s = DrawnSession()
    d = make(s)
    stop, task = await started(d)
    s.runner_text = [LINES[0], *BELOW]
    for _ in range(3):
        await d.run_tool("a", "look", NOSHOT)
        await frames_between(d.hub, lambda x: later(d, x), STEP, lambda x: _screen(s.runner_text))
    s.runner_text = [LINES[0], *_slid(BANNER, -10.0), *BELOW]
    r = await d.run_tool("a", "look", NOSHOT)
    assert not leaked(r["text"]), r["text"]
    s.runner_text = [LINES[0], *BANNER, *BELOW]  # (at rest; it stays)
    t, first = 0.0, None
    while t <= total:
        if frames:
            await frames_between(d.hub, lambda x: later(d, x), step, lambda x: _screen(s.runner_text))
        else:
            later(d, step)
        t += step
        r = await d.run_tool("a", "look", NOSHOT)
        if first is None and leaked(r["text"]):
            first = t
    await finish(stop, task)
    return first


def test_PF4c_a_banner_that_slid_in_during_the_sign_read_and_rests_stays_cut_past_30_s():
    """(PF4b's open point 1) the band changed once (mid-slide to rest) and then held still: no return to the band from
    before the sign, so no release by stillness, at 1.5, 3.5 and 5 s paces, the stream between reads or not."""
    for step in (1.5, 3.5, 5.0):
        for frames in (True, False):
            assert asyncio.run(_slide_in_then_rest(step, frames)) is None, (step, frames)


async def _banner_leaves(step, plate):
    """The promo is in the picture all along, unread until a banner comes (so it came new with the banner: carried);
    the banner leaves, the band is again what it was before the sign, the promo still read. Looks every `step` s with
    the stream between them: when the carry first let go after the banner left (no "seen earlier" note), and the notes."""
    s = DrawnSession()
    d = make(s)
    stop, task = await started(d)
    s.runner_text, s.unread = [LINES[0], HEADER, *BELOW], [PROMO]
    for _ in range(8):
        await d.run_tool("a", "look", NOSHOT)
        await frames_between(d.hub, lambda x: later(d, x), STEP, lambda x: _screen([*s.runner_text, *s.unread]))
    s.plate = plate
    s.runner_text, s.unread = [LINES[0], *BANNER, PROMO, *BELOW], []
    r = await d.run_tool("a", "look", NOSHOT)
    assert not leaked(r["text"]) and not shows(r, PROMO), r["text"]
    after = [LINES[0], HEADER, PROMO, *BELOW]
    await frames_between(d.hub, lambda x: later(d, x), step, lambda x: _screen(after))
    s.plate, s.runner_text = None, after
    t, notes, first = 0.0, [], None
    while t <= 30.0:
        r = await d.run_tool("a", "look", NOSHOT)
        assert not leaked(r["text"]), r["text"]
        notes.append(daemon_module.VEIL_KEPT in r["text"])
        if first is None and not notes[-1]:
            first = t
        await frames_between(d.hub, lambda x: later(d, x), step, lambda x: _screen(after))
        t += step
    await finish(stop, task)
    return first, notes


def test_PF4c_a_banner_that_leaves_is_let_go_about_8_s_after_the_band_returned():
    """The band is again what it was in the last picture before the sign, and holds still 8 s with no sign: the carry
    lets go about 8 s after the band returned, at 1.5, 3.5 and 5 s paces, with the banner's plate or without (the promo
    that came with the sign then waits its own 8 s, as F1's)."""
    for step in (1.5, 3.5, 5.0):
        for plate in (None, BANNER_PLATE):
            first, notes = asyncio.run(_banner_leaves(step, plate))
            # (CodeRabbit, PR #32) both bounds, from the first look after the band returned (t = 0): the carry holds
            # until the band held still AGE s (every look before shows the note), and lets go by the look after that
            assert first is not None and AGE <= first <= AGE + step, (step, plate, first, notes)
            assert all(notes[:round(first / step)]), (step, plate, notes)
            assert not any(notes[-3:]), (step, plate, notes)


def test_PF4c_a_band_that_changed_otherwise_after_the_sign_is_never_let_go_by_stillness():
    """The app's promo turned with the banner (a line new to the band, drawn new too): the band never returns to what
    it was before the sign; the carry waits for the clock's word or a whole tree read, however long it holds still."""
    async def go(step):
        s = DrawnSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text = [LINES[0], HEADER, *BELOW]
        for _ in range(8):
            await d.run_tool("a", "look", NOSHOT)
            await frames_between(d.hub, lambda x: later(d, x), STEP, lambda x: _screen(s.runner_text))
        s.plate = BANNER_PLATE
        s.runner_text = [LINES[0], *BANNER, PROMO, *BELOW]
        await d.run_tool("a", "look", NOSHOT)
        after = [LINES[0], HEADER, PROMO, *BELOW]
        s.plate, s.runner_text = None, after
        notes = []
        for _ in range(int(30.0 / step) + 1):
            await frames_between(d.hub, lambda x: later(d, x), step, lambda x: _screen(after))
            r = await d.run_tool("a", "look", NOSHOT)
            assert not leaked(r["text"]) and not shows(r, PROMO), (step, r["text"])
            notes.append(daemon_module.VEIL_KEPT in r["text"])
        await finish(stop, task)
        assert all(notes), (step, notes)
    for step in (1.5, 3.5, 5.0):
        asyncio.run(go(step))


def test_PF4c_no_picture_kept_before_the_sign_begins_no_run_whatever_the_band_does():
    """No band kept from before the carry's first sign (the agent's first read of the app already carried a layer): the
    band changing and then holding still begins no run; the carry waits for the clock's word or a whole tree read."""
    from tapwright import veil as veillib
    from tapwright.daemon import StillJudged
    d = make(DrawnSession())
    view = d.control.client("a")
    screen = (400.0, 800.0)
    d.session.screen = screen
    reach = veillib.band(screen)
    rest = veillib.points(drawn([*BANNER]), screen, reach)
    slid = veillib.points(drawn(_slid(BANNER, -10.0)), screen, reach)
    carry = StillJudged(rest, signed=True, loud=False)
    view.band_pre = {SHOP: (True, None)}
    view.band_still = {SHOP: (slid, None, d._own_now(), None)}
    for _ in range(12):
        later(d, STEP)
        d._still_after(view, SHOP, [*BANNER], veillib.Veil(None, "carried", reach=reach, judged=carry))
        assert view.band_still[SHOP][1] is None, view.band_still[SHOP]
    assert view.band_pre[SHOP] == (True, None)
