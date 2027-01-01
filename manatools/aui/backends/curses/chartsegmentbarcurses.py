# vim: set fileencoding=utf-8 :
# vim: set et ts=4 sw=4:
'''
Curses backend YChartSegmentBar.

The partition map is one row of cells (top to bottom, each row only when it
has something to show):

    Disk                                      title (bold)
    [sda1 ext4▓▓░][swap▓▓▓][free░░░░░░░░░]    the bar: one slot per segment,
                                              colored, label inside, the used
                                              share filled with a dark shade
    ■ sda1  ■ swap  ■ free                    legend (when not Hidden)

Widths come from YChartSegmentBarBase._segment_layout() with the minimum
width scaled from pixels to cells, so the proportions match the other
backends.  Every segment is bracketed; the selected segment's brackets are
drawn bold/reverse.  Without working colors the labels and the legend still
identify the segments.  Glyphs come from commoncurses.chart_glyphs() (ASCII
fallback included).

The bar has a fixed height, so it does not stretch vertically here.

Keys: Left/Right move the selection, Enter/Space activate it.

License: LGPLv2+

@package manatools.aui.backends.curses
'''
import curses
import logging
import gettext

from ...yui_common import *
from .commoncurses import _curses_help_text_changed, chart_color_attr, chart_glyphs

_ = gettext.gettext

# One terminal cell stands for roughly this many pixels when scaling
# minimumSegmentWidth() (24 px default -> 3 cells).
_PX_PER_CELL = 8


def _cut(text: str, width: int, ellipsis: str = "…") -> str:
    if width <= 0:
        return ""
    return text if len(text) <= width else text[:max(0, width - 1)] + ellipsis


class YChartSegmentBarCurses(YChartSegmentBarBase):
    """Partition map shown as one row of bracketed, colored slots."""

    def __init__(self, parent=None, label: str = ""):
        # Attributes first: addChild() on the parent may draw us immediately.
        self._can_focus = True
        self._focused = False
        self._height = 1
        self._logger = logging.getLogger(f"manatools.aui.ncurses.{self.__class__.__name__}")
        super().__init__(parent, label)
        self._update_height()

    def _create_backend_widget(self):
        self._backend_widget = self
        self._logger.debug("_create_backend_widget: <%s>", self.debugLabel())

    # -- backend hooks ------------------------------------------------------

    def _apply_chart(self):
        self._update_height()
        dlg = self.findDialog()
        if dlg is not None:
            try:
                dlg.mark_dirty()
            except Exception:
                pass

    def _show_legend(self) -> bool:
        return (self._legend_position != YChartLegendPosition.Hidden
                and any(r[1] for r in self._legend_rows()))

    def _row_plan(self) -> list:
        """Names of the rows drawn, top to bottom."""
        rows = []
        if self._label:
            rows.append("title")
        rows.append("bar")
        if self._show_legend():
            rows.append("legend")
        return rows

    def _update_height(self):
        self._height = len(self._row_plan())

    def _min_cells(self) -> int:
        """minimumSegmentWidth() scaled from pixels to cells (brackets
        included, so a slot never loses both label and fill)."""
        return max(3, round(self._min_segment_width / _PX_PER_CELL))

    # -- common widget API --------------------------------------------------

    def setHelpText(self, help_text: str):
        super().setHelpText(help_text)
        _curses_help_text_changed(self)

    def setVisible(self, visible=True):
        super().setVisible(visible)
        self._can_focus = bool(visible)

    def _set_backend_enabled(self, enabled):
        self._can_focus = bool(enabled) and self.visible()
        if not enabled:
            self._focused = False

    def minWidth(self):
        return 16

    def key_hints(self) -> str:
        return _("\u2190\u2192=Select ENTER=Activate")

    # -- drawing ------------------------------------------------------------

    @staticmethod
    def _put(window, y, x, text, attr=0):
        # Labels are data: control characters (newline, tab, backspace...)
        # would move the cursor and scramble other rows.  One-for-one
        # replacement keeps the column widths computed with len().
        if not text.isprintable():
            text = "".join(ch if ch.isprintable() else "?" for ch in text)
        try:
            window.addstr(y, x, text, attr)
        except curses.error:
            pass

    def _draw(self, window, y, x, width, height):
        if not self._visible or width <= 0 or height <= 0:
            return
        try:
            self._draw_widget(window, y, x, width, height)
        except Exception:
            self._logger.exception("_draw failed")

    def _draw_widget(self, window, y, x, width, height):
        dim = 0 if self.isEnabled() else curses.A_DIM
        g = chart_glyphs(window)
        bottom = y + height
        focus = (curses.A_REVERSE if self._focused else 0)
        for row in self._row_plan():
            if y >= bottom:
                break
            if row == "title":
                self._put(window, y, x, _cut(self._label, width, g.ellipsis),
                          curses.A_BOLD | dim | focus)
            elif row == "bar":
                self._draw_bar(window, y, x, width, g, dim,
                               focus if not self._label else 0)
            elif row == "legend":
                self._draw_legend(window, y, x, width, g, dim)
            y += 1

    def _draw_bar(self, window, y, x, width, g, dim, focus):
        n = len(self._segments)
        if n == 0:
            self._put(window, y, x, _cut(_("(no segments)"), width, g.ellipsis),
                      curses.A_DIM | focus)
            return
        layout = self._segment_layout(float(width), self._min_cells())
        # Snap the cell boundaries so the slots cover the row exactly.
        bounds = [0] * (n + 1)
        for i, (_x0, x1) in enumerate(layout):
            bounds[i + 1] = min(width, int(round(x1)))
        for i in range(n):
            left, right = bounds[i], bounds[i + 1]
            w = right - left
            if w < 1:
                continue
            seg = self._segments[i]
            attr = chart_color_attr(self.segmentColor(i)) | dim
            selected = i == self._selected
            bracket = curses.A_BOLD | (curses.A_REVERSE if selected else 0) | dim | focus
            inner_w = max(0, w - 2)
            # inner cells: the label first, the rest filled by used share
            # (dark shade) then free space (light shade)
            label = _cut(seg.label().split("\n", 1)[0], inner_w, g.ellipsis)
            fill_w = inner_w - len(label)
            used = seg.usedFraction()
            used_w = 0 if used is None else int(round(used * inner_w))
            used_w = max(0, min(used_w - len(label), fill_w))
            inner = (g.patterns[1] * used_w + g.track * (fill_w - used_w))
            self._put(window, y, x + left, "[", bracket)
            if inner_w > 0:
                self._put(window, y, x + left + 1, label,
                          attr | curses.A_BOLD | (curses.A_REVERSE if selected else 0))
                if inner:
                    self._put(window, y, x + left + 1 + len(label), inner, attr)
            if w > 1:
                self._put(window, y, x + right - 1, "]", bracket)

    def _draw_legend(self, window, y, x, width, g, dim):
        cx = x
        for i, name, color in self._legend_rows():
            if not name:
                continue
            cell = f"{g.swatch} {name}  "
            if cx + len(cell) > x + width:
                self._put(window, y, cx, _cut(g.ellipsis, x + width - cx, g.ellipsis), dim)
                break
            attr = chart_color_attr(color) | dim
            self._put(window, y, cx, g.swatch, attr)
            self._put(window, y, cx + 2, name,
                      dim | (curses.A_BOLD if i == self._selected else 0))
            cx += len(cell)

    # -- input --------------------------------------------------------------

    def _handle_key(self, key):
        if not self._focused or not self.isEnabled() or not self.visible():
            return False
        n = len(self._segments)
        if n == 0:
            return False
        i = self._selected
        if key in (ord(' '), ord('\n'), ord('\r'), curses.KEY_ENTER):
            if i < 0:
                return False
            return self._segment_clicked(i)
        if key == curses.KEY_RIGHT:
            self.setSelectedSegment(0 if i < 0 else min(n - 1, i + 1))
            return True
        if key == curses.KEY_LEFT:
            self.setSelectedSegment(0 if i < 0 else max(0, i - 1))
            return True
        return False
