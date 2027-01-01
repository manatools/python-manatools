#!/usr/bin/env python3

"""Headless check of the YChartSegmentBar shared model (YChartSegmentBarBase).

No backend involved: defaults, segment/weight/fraction/width validation,
the proportional layout with the minimum segment width (pinning and
redistribution), hit testing, selection, colors (palette, free-area tint),
tooltip and legend rows, and the Activated event.

Run directly: python3 tests/test_chartsegmentbar_model_headless.py (exit 0 = pass).
"""

import os
import sys

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from manatools.aui.yui import YChartSegment, YChartLegendPosition  # noqa: E402
from manatools.aui.yui_common import (YChartBase, YChartSegmentBarBase,  # noqa: E402
                                      YEventReason, YUIDimension)

FAILURES = []
POSTED = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def raises(exc, fn):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


class _Dialog:
    def _post_event(self, ev):
        POSTED.append(ev)


class Bar(YChartSegmentBarBase):
    redraws = 0

    def _apply_chart(self):
        Bar.redraws += 1

    def findDialog(self):
        return _Dialog()


def close(a, b, eps=1e-9):
    return abs(a - b) < eps


def main():
    b = Bar(None, "Disk")
    check("class", b.widgetClass() == "YChartSegmentBar" and isinstance(b, YChartBase))
    check("defaults", b.segmentCount() == 0 and b.selectedSegment() == -1
          and b.minimumSegmentWidth() == 24
          and b.legendPosition() == YChartLegendPosition.Hidden)
    check("stretch: horizontal only", b.stretchable(YUIDimension.YD_HORIZ)
          and not b.stretchable(YUIDimension.YD_VERT))

    # -- validation ----------------------------------------------------------
    check("weight must be > 0", raises(ValueError, lambda: b.addSegment("a", 0))
          and raises(ValueError, lambda: b.addSegment("a", -1))
          and raises(ValueError, lambda: b.addSegment("a", float("inf"))))
    check("weight type", raises(TypeError, lambda: b.addSegment("a", "1"))
          and raises(TypeError, lambda: b.addSegment("a", True)))
    check("fraction range", raises(ValueError, lambda: b.addSegment("a", 1, None, 1.5))
          and raises(ValueError, lambda: b.addSegment("a", 1, None, -0.1)))
    check("fraction type", raises(TypeError, lambda: b.addSegment("a", 1, None, "0.5"))
          and raises(TypeError, lambda: b.addSegment("a", 1, None, True)))
    check("bad color", raises(ValueError, lambda: b.addSegment("a", 1, "red")))
    check("bad min width", raises(TypeError, lambda: b.setMinimumSegmentWidth(1.5))
          and raises(TypeError, lambda: b.setMinimumSegmentWidth(True))
          and raises(ValueError, lambda: b.setMinimumSegmentWidth(-1)))
    check("bad index", raises(IndexError, lambda: b.segment(0))
          and raises(TypeError, lambda: b.removeSegment("0")))
    check("setSegments atomic", raises(ValueError, lambda: b.setSegments([("a", 1), ("b", 0)]))
          and b.segmentCount() == 0)

    # -- segments ------------------------------------------------------------
    redraws = Bar.redraws
    b.setSegments([
        ("sda1\next4 1.8 TiB", 1.8e12, "#3B6EA5", 0.69, "Mounted on /mnt/d1", "p1"),
        ("sda2", 0.2e12),
        YChartSegment("free", 2.0e12, None, None),
    ])
    check("setSegments one redraw", Bar.redraws == redraws + 1)
    s = b.segment(0)
    check("segment object", isinstance(s, YChartSegment) and s.weight() == 1.8e12
          and s.color() == "#3b6ea5" and s.usedFraction() == 0.69
          and s.tooltip() == "Mounted on /mnt/d1" and s.data() == "p1"
          and s.label().startswith("sda1"))
    check("fraction None = unknown", b.segment(2).usedFraction() is None)
    check("palette fallback", b.segmentColor(0) == "#3b6ea5"
          and b.segmentColor(1) == b.PALETTE[1])

    b.setSegmentColor(0, None)
    check("color back to palette", b.segmentColor(0) == b.PALETTE[0])
    b.setSegmentColor(0, "#3B6EA5")
    b.setSegmentLabel(1, "swap")
    b.setSegmentWeight(1, 0.4e12)
    b.setSegmentUsedFraction(1, 1.0)
    b.setSegmentTooltip(1, "swap space")
    check("per-segment setters", b.segment(1).label() == "swap"
          and b.segment(1).weight() == 0.4e12
          and b.segment(1).usedFraction() == 1.0
          and b.segment(1).tooltip() == "swap space")
    check("setter validates", raises(ValueError, lambda: b.setSegmentWeight(1, 0))
          and raises(ValueError, lambda: b.setSegmentUsedFraction(1, 2))
          and b.segment(1).weight() == 0.4e12)

    # -- layout ---------------------------------------------------------------
    b.setMinimumSegmentWidth(0)
    layout = b._segment_layout(420)     # weights 1.8 : 0.4 : 2.0 of 4.2
    check("proportional layout", close(layout[0][0], 0) and close(layout[0][1], 180)
          and close(layout[1][1], 220) and close(layout[2][1], 420), layout)
    b.setMinimumSegmentWidth(60)
    layout = b._segment_layout(420)
    check("minimum pins small segment", close(layout[1][1] - layout[1][0], 60), layout)
    check("rest redistributed by weight",
          close(layout[0][1] - layout[0][0], 360 * 1.8 / 3.8)
          and close(layout[2][1] - layout[2][0], 360 * 2.0 / 3.8), layout)
    check("layout covers the bar", close(layout[0][0], 0) and close(layout[2][1], 420))
    layout = b._segment_layout(90)      # 3 * 60 > 90: minimum shrinks to 30
    check("too narrow: minimum shrinks", all(close(x1 - x0, 30) for x0, x1 in layout)
          and close(layout[2][1], 90), layout)
    check("empty box", b._segment_layout(0) == [(0.0, 0.0)] * 3)

    # cascading pins: widening one segment pushes another under the minimum
    b2 = Bar()
    b2.setSegments([("a", 100), ("b", 1), ("c", 10)])
    b2.setMinimumSegmentWidth(20)
    layout = b2._segment_layout(100)
    widths = [x1 - x0 for x0, x1 in layout]
    check("cascade keeps every minimum", all(w >= 20 - 1e-9 for w in widths)
          and close(sum(widths), 100), widths)
    check("no segments", Bar()._segment_layout(100) == [])

    # -- hit test -------------------------------------------------------------
    b.setMinimumSegmentWidth(0)
    check("hit test", b._segment_at(10, 420) == 0 and b._segment_at(200, 420) == 1
          and b._segment_at(300, 420) == 2 and b._segment_at(-5, 420) == -1
          and b._segment_at(420, 420) == -1)

    # -- selection -------------------------------------------------------------
    b.setSelectedSegment(1)
    check("select", b.selectedSegment() == 1)
    check("select validates", raises(IndexError, lambda: b.setSelectedSegment(5))
          and raises(TypeError, lambda: b.setSelectedSegment("1")))
    b.setSelectedSegment(-1)
    check("clear selection", b.selectedSegment() == -1)
    b.setSelectedSegment(2)
    b.removeSegment(0)
    check("remove shifts selection", b.selectedSegment() == 1 and b.segmentCount() == 2)
    b.removeSegment(1)
    check("remove selected clears", b.selectedSegment() == -1)
    b.addSegment("back", 2.0e12, None, 0.5)

    # -- colors ----------------------------------------------------------------
    check("mix", YChartSegmentBarBase._mix("#000000", "#ffffff", 0.5) == "#808080"
          and YChartSegmentBarBase._mix("#3b6ea5", "#ffffff", 0.0) == "#3b6ea5")
    free = b._free_fill(0)
    check("free fill is a light tint", free.startswith("#") and len(free) == 7
          and int(free[1:3], 16) > int(b.segmentColor(0)[1:3], 16))

    # -- tooltip and legend ------------------------------------------------------
    b.setSegments([("sda1\next4", 1, None, 0.69, "Mounted"), ("free", 1)])
    tip = b._segment_tooltip(0)
    check("tooltip", tip == "sda1\next4\nused 69%\nMounted", repr(tip))
    check("tooltip minimal", b._segment_tooltip(1) == "free")
    rows = b._legend_rows()
    check("legend first lines", rows == [(0, "sda1", b.PALETTE[0]),
                                         (1, "free", b.PALETTE[1])], rows)

    # -- events -----------------------------------------------------------------
    POSTED.clear()
    check("click selects and posts Activated", b._segment_clicked(1)
          and b.selectedSegment() == 1 and len(POSTED) == 1
          and POSTED[0].widget() is b and POSTED[0].reason() == YEventReason.Activated)
    check("bad click index ignored", not b._segment_clicked(7)
          and not b._segment_clicked("x") and len(POSTED) == 1)
    b.setNotify(False)
    b._segment_clicked(0)
    check("notify off: selects, no event", b.selectedSegment() == 0 and len(POSTED) == 1)
    b.setNotify(True)

    # -- every setter redraws ------------------------------------------------------
    calls = [lambda: b.addSegment("x", 1), lambda: b.setSegmentLabel(0, "y"),
             lambda: b.setSegmentWeight(0, 2), lambda: b.setSegmentColor(0, "#112233"),
             lambda: b.setSegmentUsedFraction(0, 0.5), lambda: b.setSegmentTooltip(0, "t"),
             lambda: b.setMinimumSegmentWidth(10), lambda: b.removeSegment(2),
             lambda: b.deleteAllSegments(), lambda: b.setLabel("t")]
    ok = True
    for fn in calls:
        before = Bar.redraws
        fn()
        ok = ok and Bar.redraws == before + 1
    check("every setter redraws once", ok)

    print("FAILED: " + ", ".join(FAILURES) if FAILURES else "all passed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
