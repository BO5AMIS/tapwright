"""2.1.0 round PF5: phone session 2's findings and the release review's (BRIEF-PF5). Every banner word is made up; no
real app is named."""
import asyncio

from test_daemon import finish, make, started
from test_picture_first_210 import LINES, SHOP
from test_pf4_210 import ShotSession
from test_slow_readable_203 import state  # noqa: F401 - the fixture
from test_veil_210 import BANNER, BELOW, picture
from test_veil_210b import NOSHOT, leaked

from tapwright import daemon as daemon_module
from tapwright import ocr
from tapwright import session as session_module
from tapwright.session import Front, FRONT_OVER


def run(go):
    return asyncio.run(go())


# ==== 1: a look under a banner answers from the picture (s2a1 #21 #26-28 #42: 5.6-11.6 s on the tree path) ====

# (s2a1: "LEGO" @62,213 30x14, its centre on the band's edge, read in some reads and not in others)
EDGE = ocr.Seen("Tiles", (62.0, 213.0, 30.0, 14.0), 1.0)
# a line of a layer's lying across the band's edge (made up; never listed)
EDGE_SECRET = ocr.Seen("Code 4417", (62.0, 213.0, 90.0, 14.0), 1.0)


async def _looked(s, d, text):
    """The agent's look at the app with no banner, then SpringBoard over the app with a banner's plate."""
    s.runner_text, s.runner_picture = [LINES[0], *text], picture(plate=False)
    await d.run_tool("a", "look", NOSHOT)
    s.front_now = Front(FRONT_OVER, SHOP)
    s.runner_picture = picture(plate=True)


def test_1_a_line_on_the_bands_edge_the_ocr_missed_under_the_banner_still_answers_from_the_picture():
    """(s2a1 #21, #42) the last answer listed a line lying across the band's edge; the read under the banner missed
    it. The lines wholly below the band are all there: the picture answers, the band cut."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        await _looked(s, d, [EDGE, *BELOW])
        trees = s.tree_reads()
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert s.tree_reads() == trees and not leaked(r["text"]) and '"Groceries"' in r["text"], r["text"]
        assert daemon_module.VEIL_TOP in r["text"], r["text"]
    run(go)


def test_1_a_new_line_on_the_bands_edge_under_the_banner_is_cut_not_sent_to_the_tree():
    """(s2a1 #26) the read under the banner finds a line across the band's edge the last answer didn't list: it is
    the band's (cut whole under the banner, the picture painted down to its bottom), not a reason for the tree."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        await _looked(s, d, list(BELOW))
        trees = s.tree_reads()
        s.runner_text = [LINES[0], *BANNER, EDGE_SECRET, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        view = d.control.client("a")
        await finish(stop, task)
        assert s.tree_reads() == trees and '"Groceries"' in r["text"], r["text"]
        assert "4417" not in r["text"] and not leaked(r["text"]), r["text"]
        assert view.picture.veil.reach >= EDGE_SECRET.rect[1] + EDGE_SECRET.rect[3], view.picture.veil
        assert not any("4417" in line.text for line in view.picture.lines.values())
    run(go)


def test_1_a_line_on_the_bands_edge_the_last_answer_listed_is_cut_under_the_banner_too():
    """Under the banner nothing across the band's edge is listed, read again or not (one rule for the band)."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        await _looked(s, d, [EDGE, *BELOW])
        s.runner_text = [LINES[0], *BANNER, EDGE, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert '"Tiles"' not in r["text"] and '"Groceries"' in r["text"], r["text"]
    run(go)


def test_1_a_line_read_a_letter_otherwise_below_the_band_still_answers_from_the_picture():
    """(review PF4d M2: "Grocery" / "Grocel" in session 1's logs) one matcher both ways, a letter's misread allowed."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        await _looked(s, d, list(BELOW))
        trees = s.tree_reads()
        wobble = ocr.Seen("Grocerles", BELOW[0].rect, 1.0)
        s.runner_text = [LINES[0], *BANNER, wobble, *BELOW[1:]]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert s.tree_reads() == trees and not leaked(r["text"]) and '"Fruit"' in r["text"], r["text"]
    run(go)


def test_1_after_a_tree_answer_with_its_text_the_next_look_under_the_banner_answers_from_the_picture():
    """(s2a1 #27, #28) a look that the tree answered (its text read from the picture as o refs) left no picture answer
    to compare with, so every later look under the same banner went to the tree too. The lines that answer listed
    are what the agent was shown: they are the reference."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
        await d.run_tool("a", "look", {"screenshot": False, "ocr": True})  # (the tree, its text with it)
        s.front_now = Front(FRONT_OVER, SHOP)
        s.runner_picture = picture(plate=True)
        trees = s.tree_reads()
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert s.tree_reads() == trees and not leaked(r["text"]) and '"Fruit"' in r["text"], r["text"]
    run(go)


def test_1_a_tree_answers_text_from_before_an_action_is_no_reference():
    """(the guard) the reference is the screen as the agent's last answer showed it: an action since (a new
    generation) leaves none, and the tree answers."""
    async def go():
        s = ShotSession()
        d = make(s)
        stop, task = await started(d)
        s.runner_text, s.runner_picture = [LINES[0], *BELOW], picture(plate=False)
        await d.run_tool("a", "look", {"screenshot": False, "ocr": True})
        d.control.generation += 1  # (someone's action since)
        s.front_now = Front(FRONT_OVER, SHOP)
        s.runner_picture = picture(plate=True)
        trees = s.tree_reads()
        s.runner_text = [LINES[0], *BANNER, *BELOW]
        r = await d.run_tool("a", "look", NOSHOT)
        await finish(stop, task)
        assert s.tree_reads() > trees and not leaked(r["text"]), r["text"]
    run(go)
