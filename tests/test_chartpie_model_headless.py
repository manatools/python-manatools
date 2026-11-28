#!/usr/bin/env python3

"""Headless check of the YChartPie shared model (YChartPieBase).

No backend involved.  Locks down the setDonutRatio() contract: both limits
(0.0 and MAX_DONUT_RATIO) are accepted and stored exactly; out-of-range and
non-finite ratios raise ValueError, bool raises TypeError, and a rejected
call leaves the ratio unchanged and does not redraw.  Slice values accept
real numbers only: strings such as "5", None and bool raise TypeError,
with nothing changed (setSlices() validates everything first).

Run directly: python3 tests/test_chartpie_model_headless.py (exit 0 = pass).
"""

import os
import sys
from fractions import Fraction

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from manatools.aui.yui_common import YChartPieBase, YChartSlice  # noqa: E402

FAILURES = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def error_of(fn):
    """The exception class *fn* raises, or None."""
    try:
        fn()
    except Exception as e:
        return type(e)
    return None


class Pie(YChartPieBase):
    redraws = 0

    def _apply_chart(self):
        Pie.redraws += 1


def main():
    pie = Pie(None, "Disk")
    check("default ratio is 0 (full pie)", pie.donutRatio() == 0.0)

    # -- boundaries ------------------------------------------------------------
    for ratio in (0.0, 0.5, Pie.MAX_DONUT_RATIO, 0, 1e-12):
        pie.setDonutRatio(ratio)
        check(f"accepted and stored exactly: {ratio!r}", pie.donutRatio() == ratio, pie.donutRatio())
    check("MAX_DONUT_RATIO is 0.9", Pie.MAX_DONUT_RATIO == 0.9)
    check("stored as float", isinstance(pie.donutRatio(), float))

    # -- invalid input: raises, nothing changes, no redraw -----------------------
    pie.setDonutRatio(0.5)
    cases = [
        (-0.1, ValueError),
        (0.95, ValueError),
        (0.9000001, ValueError),
        (-1e-12, ValueError),
        (1, ValueError),
        (float("nan"), ValueError),
        (float("inf"), ValueError),
        (float("-inf"), ValueError),
        (True, TypeError),
        (False, TypeError),
        (None, TypeError),
        ("0.5", TypeError),
        ("", TypeError),
        ([0.5], TypeError),
    ]
    for ratio, expected in cases:
        before = Pie.redraws
        got = error_of(lambda: pie.setDonutRatio(ratio))
        check(f"rejected: {ratio!r} raises {expected.__name__}",
              got is expected and pie.donutRatio() == 0.5 and Pie.redraws == before,
              (got, pie.donutRatio(), Pie.redraws - before))

    try:
        pie.setDonutRatio(0.95)
    except ValueError as e:
        check("message names the allowed range", "0..0.9" in str(e), str(e))

    # -- slice values: real numbers only ----------------------------------------
    pie.setSlices([("a", 1), ("b", 2.5), ("c", Fraction(1, 2))])
    check("int, float and Fraction values accepted", [pie.slice(i).value() for i in range(3)] == [1.0, 2.5, 0.5])
    try:
        import numpy
        pie.setSliceValue(0, numpy.float64(4.0))
        check("numpy scalar accepted", pie.slice(0).value() == 4.0)
    except ImportError:
        pass
    before = Pie.redraws
    for name, fn in [
        ("addSlice('5')", lambda: pie.addSlice("x", "5")),
        ("addSlice(None)", lambda: pie.addSlice("x", None)),
        ("addSlice(True)", lambda: pie.addSlice("x", True)),
        ("setSliceValue('5')", lambda: pie.setSliceValue(0, "5")),
        ("YChartSlice('5')", lambda: YChartSlice("x", "5")),
        ("setSlices with a string value", lambda: pie.setSlices([("a", 1), ("b", "2")])),
    ]:
        check(f"rejected: {name} raises TypeError", error_of(fn) is TypeError, error_of(fn))
    check("rejected values change nothing", pie.sliceCount() == 3 and pie.slice(0).value() in (1.0, 4.0)
          and Pie.redraws == before, (pie.sliceCount(), Pie.redraws - before))

    print("FAILED: " + ", ".join(FAILURES) if FAILURES else "all passed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
