#!/usr/bin/env python3

"""Headless check of YChartSegmentBar on the ncurses backend.

Draws the bar into a fake curses window (a character grid, so no terminal
is needed) and checks the rows: title, the bracketed slots (proportional
widths, the scaled minimum width, labels cut to the slot, used/free fill,
selection brackets), the legend, the row plan and the empty bar; colors
(with a stubbed color function) and control characters; then drives
_handle_key(): Left/Right + Enter/Space, notify(False), unfocused and
disabled widgets.

Run directly: python3 tests/test_chartsegmentbar_curses_headless.py (exit 0 = pass).
"""

import curses
import os
import sys

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
os.environ["MUI_CURSES_ASCII"] = "0"     # these checks expect the Unicode glyphs

from manatools.aui.yui_common import YChartLegendPosition, YEventReason, YUIDimension  # noqa: E402
from manatools.aui.backends.curses import chartsegmentbarcurses  # noqa: E402
from manatools.aui.backends.curses.chartsegmentbarcurses import YChartSegmentBarCurses  # noqa: E402

FAILURES = []
POSTED = []
TRACK, USED, SWATCH = "░", "▓", "■"
SEGMENTS = [
    ("sda1\next4", 1.8, "#3b6ea5", 0.69),
    ("swap", 0.4, "#b58900", 1.0),
    ("free", 2.0, None, None),
]


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


class FakeWindow:
    """Records addstr() calls on a character grid."""

    def __init__(self, width, height):
        self.w, self.h = width, height
        self.grid = [[" "] * width for _ in range(height)]
        self.attrs = [[0] * width for _ in range(height)]

    def addstr(self, y, x, text, attr=0):
        if not (0 <= y < self.h) or x < 0:
            raise curses.error("out of window")
        for i, ch in enumerate(text):
            if x + i >= self.w:
                raise curses.error("past right edge")
            self.grid[y][x + i] = ch
            self.attrs[y][x + i] = attr

    def lines(self):
        return ["".join(r).rstrip() for r in self.grid]


class FakeDialog:
    def _post_event(self, ev):
        POSTED.append(ev)

    def mark_dirty(self):
        pass


def make(label="Disk", segments=SEGMENTS, **kw):
    b = YChartSegmentBarCurses(None, label)
    b.findDialog = lambda: FakeDialog()
    b.setSegments(segments)
    for k, v in kw.items():
        getattr(b, k)(v)
    b._create_backend_widget()
    return b


def draw(b, width=42, height=4):
    win = FakeWindow(width, height)
    b._draw(win, 0, 0, width, height)
    return win


def main():
    b = make()
    win = draw(b)
    lines = win.lines()
    print("\n".join("     |" + line for line in lines))
    check("rows: title bar (legend hidden)", b._height == 2, b._height)
    check("not stretchable vertically", not b.stretchable(YUIDimension.YD_VERT)
          and b.stretchable(YUIDimension.YD_HORIZ))
    check("title bold", lines[0] == "Disk" and win.attrs[0][0] & curses.A_BOLD)
    bar = lines[1]
    check("bar: bracketed slots", bar.count("[") == 3 and bar.count("]") == 3
          and bar.startswith("[") and bar.endswith("]"), bar)
    check("bar: first label line inside", "sda1" in bar and "ext4" not in bar, bar)
    check("bar: wide label whole, narrow label cut", "free" in bar and "s…" in bar, bar)
    # weights 1.8 : 0.4 : 2.0 -> the free slot is the widest, swap the smallest
    w_sda = bar.index("]") + 1
    w_swap = bar.index("]", w_sda) + 1 - w_sda
    w_free = len(bar) - (w_sda + w_swap)
    check("bar: proportional slots", w_free > w_sda > w_swap, (w_sda, w_swap, w_free))
    check("bar: used fill in sda1", USED in bar[:w_sda], bar[:w_sda])
    check("bar: free slot has track only", USED not in bar[w_sda + w_swap:]
          and TRACK in bar[w_sda + w_swap:], bar)

    # -- minimum width -----------------------------------------------------------
    b.setMinimumSegmentWidth(80)        # 80 px -> 10 cells
    bar = draw(b).lines()[1]
    w_sda = bar.index("]") + 1
    w_swap = bar.index("]", w_sda) + 1 - w_sda
    check("minimum width scaled to cells", w_swap >= 10, (w_swap, bar))
    b.setMinimumSegmentWidth(24)

    # -- selection ----------------------------------------------------------------
    b.setSelectedSegment(1)
    win = draw(b)
    bar = win.lines()[1]
    open_b = bar.index("[", bar.index("]"))     # second slot's opening bracket
    check("selection: reversed brackets", win.attrs[1][open_b] & curses.A_REVERSE, open_b)
    check("selection: first slot normal", not win.attrs[1][0] & curses.A_REVERSE)
    b.setSelectedSegment(-1)

    # -- legend --------------------------------------------------------------------
    b.setLegendPosition(YChartLegendPosition.Bottom)
    lines = draw(b).lines()
    check("legend row added", b._height == 3 and lines[2].startswith(f"{SWATCH} sda1"), lines[2])
    b.setLegendPosition(YChartLegendPosition.Hidden)

    # -- empty bar -------------------------------------------------------------------
    empty = make(segments=[])
    check("empty bar", "(no segments)" in draw(empty).lines()[1], draw(empty).lines())
    check("no title: one row", make(label="", segments=[])._height == 1)

    # -- colors (stubbed) ------------------------------------------------------------
    real = chartsegmentbarcurses.chart_color_attr
    chartsegmentbarcurses.chart_color_attr = lambda hexc: {"#3b6ea5": 1 << 8,
                                                           "#b58900": 2 << 8}.get(hexc, 3 << 8)
    try:
        win = draw(b)
        bar = win.lines()[1]
        fill = bar.index(TRACK)
        check("color: fill in segment color", win.attrs[1][fill] == 1 << 8,
              (fill, win.attrs[1][fill]))
    finally:
        chartsegmentbarcurses.chart_color_attr = real

    # -- control characters stay on their row ------------------------------------------
    evil = make(label="a\nb\tc", segments=[("x\rboom", 1)])
    lines = draw(evil).lines()
    check("control chars replaced", lines[0] == "a?b?c" and "x?boo" in lines[1], lines[:2])

    # -- keys ---------------------------------------------------------------------------
    POSTED.clear()
    b._focused = True
    check("key: Right selects first", b._handle_key(curses.KEY_RIGHT) and b.selectedSegment() == 0)
    check("key: Right moves", b._handle_key(curses.KEY_RIGHT) and b.selectedSegment() == 1)
    b._handle_key(curses.KEY_RIGHT)
    check("key: Right stops at the end", b._handle_key(curses.KEY_RIGHT) and b.selectedSegment() == 2)
    check("key: Left moves", b._handle_key(curses.KEY_LEFT) and b.selectedSegment() == 1)
    check("key: Enter activates", b._handle_key(ord('\n')) and len(POSTED) == 1
          and POSTED[0].widget() is b and POSTED[0].reason() == YEventReason.Activated)
    check("key: Space activates", b._handle_key(ord(' ')) and len(POSTED) == 2)
    check("key: others ignored", not b._handle_key(ord('a')) and len(POSTED) == 2)
    b.setNotify(False)
    check("notify off: selects, no event", b._handle_key(ord('\n')) and len(POSTED) == 2)
    b.setNotify(True)
    b._focused = False
    check("unfocused: ignored", not b._handle_key(ord('\n')))
    b._focused = True
    b.setEnabled(False)
    check("disabled: ignored", not b._handle_key(ord('\n')) and len(POSTED) == 2)
    b.setEnabled(True)
    check("empty: keys ignored", not empty.__class__._handle_key(empty, curses.KEY_RIGHT))

    print("FAILED: " + ", ".join(FAILURES) if FAILURES else "all passed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
