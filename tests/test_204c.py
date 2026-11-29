"""Tapwright 2.0.4, part 3: the review of 2.0.4's Lows (L5, L6, L8) and the lead's doubt item, one test (or more) per fix."""
import pytest
from fakes import el

from tapwright import ui


# ---- L8: a filled field doesn't match by its placeholder ----

def test_a_filled_field_is_not_found_by_its_placeholder():
    empty = el("e1", "field", "", "search", placeholder="Search", value="Search")  # (WebDriverAgent: the placeholder as value)
    filled = el("e1", "field", "", "search", placeholder="Search", value="red shoes")
    assert ui.resolve([empty], ui.Target(text="Search")).ref == "e1"
    assert ui.resolve([el("e1", "field", "", "search", placeholder="Search")], ui.Target(text="Sea")).ref == "e1"
    with pytest.raises(ui.Refused) as e:
        ui.resolve([filled], ui.Target(text="Search"))
    assert e.value.code == "not_found"
    with pytest.raises(ui.Refused):
        ui.resolve([filled], ui.Target(text="Sea"))
