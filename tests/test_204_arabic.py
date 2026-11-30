"""(2.0.4, item 5) Text matching folds Arabic as people write it (short vowels and tatweel dropped, the forms of alef, ya and
ta marbuta one, Arabic-Indic digits as ASCII, bidi marks dropped), on both sides of every match."""

import pytest
from fakes import button
from test_daemon import finish, make, started
from test_vision_200 import feed_session, run

from tapwright import daemon as daemon_module
from tapwright import ocr, ui


@pytest.fixture(autouse=True)
def no_pc_ocr(monkeypatch):
    monkeypatch.setattr(ocr, "reader", None)
    monkeypatch.setattr(ocr, "available", lambda: False)



@pytest.mark.parametrize("a,b", [
    ("الأهلي", "الاهلي"),  # alef with hamza above
    ("إسلام", "اسلام"),  # alef with hamza below
    ("آمنة", "امنه"),  # alef with madda, ta marbuta
    ("مدرسة", "مدرسه"),  # ta marbuta
    ("على", "علي"),  # alef maqsura
    ("ی", "ي"),  # a Persian ye
    ("كِتَاب", "كتاب"),  # short vowels
    ("مـــرحبا", "مرحبا"),  # tatweel
    ("السعر ٣٥٠", "السعر 350"),  # Arabic-Indic digits
    ("السعر ۳۵۰", "السعر 350"),  # Persian digits
    ("‏السعر‏", "السعر"),  # bidi marks
])
def test_arabic_is_folded_on_both_sides(a, b):
    assert ui.norm_letters(a) == ui.norm_letters(b)  # (part 3, L1: ya and ta marbuta only as the fallback's)
    for written, shown in ((a, b), (b, a)):
        found = ui.resolve([button("e1", shown, "x"), button("e2", "Other", "y")], ui.Target(text=written))
        assert found.ref == "e1"
        found = ui.resolve([button("e1", shown, "x"), button("e2", "Other", "y")], ui.Target(label=written))
        assert found.ref == "e1"


def test_other_text_is_left_as_it_was():
    assert ui.fold_arabic("Hello, World 123") == "Hello, World 123"
    assert ui.norm_text("  Hello  PM ") == "hello pm"
    assert ui.norm_text("ة") != ui.norm_text("ت")  # (only the forms of one letter are one)


def test_a_tap_by_text_finds_arabic_in_the_picture_as_it_was_written():
    async def go():
        s = feed_session(text=[ocr.Seen("الأهلي ٣", (100.0, 300.0, 80.0, 20.0), 1.0)])
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "tap", {"target": {"text": "الاهلي 3"}, "screenshot": False})
        assert r["text"].startswith("Tapped (140, 310).")
        await finish(stop, task)
    run(go)


def test_wait_for_text_sees_arabic_as_people_write_it():
    assert daemon_module._seen_text("الاهلي", [ocr.Seen("الأهلي", (0.0, 0.0, 10.0, 10.0), 1.0)])
    assert not daemon_module._seen_text("الاهلي", [ocr.Seen("الزمالك", (0.0, 0.0, 10.0, 10.0), 1.0)])
    assert daemon_module._said("الأهلي", ["الاهلي"])


# ---- 2.0.4 part 3, review L1: alef maqsura / ya and ta marbuta / ha are real word pairs ----

def test_a_word_pair_matches_as_written_first():
    assert ui.norm_text("على") != ui.norm_text("علي") and ui.norm_text("كتابة") != ui.norm_text("كتابه")
    items = [button("e1", "على", "on"), button("e2", "علي", "name")]
    assert ui.resolve(items, ui.Target(text="على")).ref == "e1"  # (unique as written: never ambiguous with the name)
    assert ui.resolve(items, ui.Target(text="علي")).ref == "e2"
    assert ui.resolve(items, ui.Target(label="علي")).ref == "e2"
    # the fold is a fallback, and only when it finds one thing
    assert ui.resolve([button("e1", "كتابه", "x"), button("e2", "Other", "y")], ui.Target(text="كتابة")).ref == "e1"
    with pytest.raises(ui.Refused) as e:
        ui.resolve([button("e1", "كتابه", "x"), button("e2", "كتابه", "y")], ui.Target(text="كتابة"))
    assert e.value.code == "not_found"


def test_the_picture_folds_the_pair_only_as_a_unique_fallback():
    on = ocr.Seen("على", (0.0, 0.0, 10.0, 10.0), 1.0)
    name = ocr.Seen("علي", (0.0, 20.0, 10.0, 10.0), 1.0)
    assert daemon_module._seen_text("على", [name]) and not daemon_module._seen_text("على", [name, ocr.Seen("علي", (0.0, 40.0, 10.0, 10.0), 1.0)])
    assert daemon_module._seen_text("على", [on, name])

    async def go():
        s = feed_session(text=[ocr.Seen("على", (100.0, 300.0, 80.0, 20.0), 1.0), ocr.Seen("علي", (100.0, 500.0, 80.0, 20.0), 1.0)])
        d = make(s)
        stop, task = await started(d)
        r = await d.run_tool("a", "tap", {"target": {"text": "علي"}, "screenshot": False})
        assert r["text"].startswith("Tapped (140, 510).")  # (the name as written, not "on": no ambiguity)
        await finish(stop, task)
    run(go)
