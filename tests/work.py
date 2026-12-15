"""The redaction's own work, counted: how many lines of tapwright/accounts.py a call runs (sys.settrace's line events in
that file's frames, its generators and comprehensions included). A count, not a time: it is the same on a loaded CI runner
as on an idle computer, so a "stays fast" test asserts that the work grows linearly with the text (the text 4 times as
long: at most LINEAR times the work), which a quadratic or backtracking loop in the redaction's Python breaks (16 times).
(CI on 2e7e930: a wall-clock limit of 0.2 s failed at 0.29 s on a loaded runner.)

What it doesn't count: work inside one call of Python's own C code (one regular expression's match, one str.find, one
join). The redaction's loops are all Python, and each regular expression it runs is a fixed pattern over the text once."""
import os
import sys
from typing import Callable, TypeVar

from tapwright import accounts

T = TypeVar("T")
LINEAR = 6.0  # the text 4 times as long: linear work grows about 4 times (less, with the fixed cost), quadratic 16 times
_FILE = os.path.normcase(os.path.abspath(accounts.__file__))


def steps(call: "Callable[..., T]", *args: object) -> "tuple[T, int]":
    """(what the call returned, the lines of tapwright/accounts.py it ran)."""
    count = 0

    def local(frame, event, arg):  # noqa: ANN001 - sys.settrace's signature
        nonlocal count
        if event == "line":
            count += 1
        return local

    known: dict[str, bool] = {}

    def tracer(frame, event, arg):  # noqa: ANN001
        name = frame.f_code.co_filename
        ours = known.get(name)
        if ours is None:
            ours = known[name] = os.path.normcase(os.path.abspath(name)) == _FILE
        return local if ours else None

    before = sys.gettrace()
    sys.settrace(tracer)
    try:
        out = call(*args)
    finally:
        sys.settrace(before)
    return out, count


def grows_linearly(call: "Callable[[str], object]", text_of: "Callable[[int], str]", n: int) -> tuple[int, int]:
    """The lines `call` runs on text_of(n) and on text_of(4 * n); asserts the second is at most LINEAR times the first."""
    _, small = steps(call, text_of(n))
    _, big = steps(call, text_of(4 * n))
    assert small > 0 and big <= LINEAR * small, (small, big)
    return small, big
