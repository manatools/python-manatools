# vim: set fileencoding=utf-8 :
# vim: set et ts=4 sw=4:
'''
Qt backend YChartSegmentBar.

A single QWidget painted with QPainter: an optional title, one row of
segments whose widths come from YChartSegmentBarBase._segment_layout()
(so every backend shows the same proportions and minimum widths), each
with a frame in the segment color, a lighter free area, a darker used
area and the label elided inside when it fits; an optional legend.

Mouse: click on a segment selects and activates it; hovering shows the
segment tooltip (else the widget help text).  Keyboard: Left/Right move
the selection, Enter/Space activate it.

License: LGPLv2+

@package manatools.aui.backends.qt
'''
import logging
import weakref

from PySide6 import QtWidgets, QtCore, QtGui
from ...yui_common import *
from .chartpieqt import _elide, _plain_tooltip

_GAP = 6            # pixels between title, bar and legend
_ROW_PAD = 4        # extra height of a legend row over the font height
_BAR_GAP = 2        # pixels between segments
_FRAME = 2          # segment frame width
_BAR_MIN_H = 28

Qt = QtCore.Qt


class _SegmentBarCanvas(QtWidgets.QWidget):
    """Paints a YChartSegmentBarQt and reports input back to it."""

    def __init__(self, owner, parent=None):
        super().__init__(parent)
        self._owner = weakref.ref(owner)
        self._bar = None        # (left, width) of the bar at the last paint
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    # -- legend metrics -------------------------------------------------------

    def _legend_rows(self, owner):
        rows = owner._legend_rows()
        if owner.legendPosition() == YChartLegendPosition.Hidden or not any(r[1] for r in rows):
            return []
        return rows

    # -- size -----------------------------------------------------------------

    def _bar_height(self):
        return max(_BAR_MIN_H, self.fontMetrics().height() * 2 + 10)

    def sizeHint(self):
        owner = self._owner()
        fm = self.fontMetrics()
        if owner is None:
            return QtCore.QSize(360, self._bar_height())
        n = max(1, owner.segmentCount())
        w = max(240, n * max(owner.minimumSegmentWidth(), 24) + (n - 1) * _BAR_GAP)
        h = self._bar_height() + 4
        if owner.label():
            h += fm.height() + _GAP
        if self._legend_rows(owner):
            h += _GAP + fm.height() + _ROW_PAD
        return QtCore.QSize(min(w, 900), h)

    def minimumSizeHint(self):
        return QtCore.QSize(96, self._bar_height())

    # -- layout ---------------------------------------------------------------

    def _layout(self, owner):
        """(title rect, bar rect, legend rect) for the current size."""
        fm = self.fontMetrics()
        area = QtCore.QRectF(self.contentsRect()).adjusted(2, 2, -2, -2)
        title = QtCore.QRectF()
        if owner.label():
            h = fm.height()
            title = QtCore.QRectF(area.left(), area.top(), area.width(), h)
            area.setTop(area.top() + h + _GAP)
        legend = QtCore.QRectF()
        if self._legend_rows(owner):
            h = fm.height() + _ROW_PAD
            legend = QtCore.QRectF(area.left(), area.bottom() - h, area.width(), h)
            area.setBottom(legend.top() - _GAP)
        return title, area, legend

    # -- painting -------------------------------------------------------------

    def paintEvent(self, _event):
        owner = self._owner()
        if owner is None:
            return
        painter = QtGui.QPainter(self)
        try:
            self._paint(painter, owner)
        except Exception:
            owner._logger.exception("paint failed")
        finally:
            painter.end()

    def _paint(self, p, owner):
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        pal = self.palette()
        text = pal.color(QtGui.QPalette.ColorRole.WindowText)
        if not self.isEnabled():
            p.setOpacity(0.5)
        fm = self.fontMetrics()

        title_rect, area, legend_rect = self._layout(owner)
        if not title_rect.isNull():
            font = QtGui.QFont(self.font())
            font.setBold(True)
            p.setFont(font)
            p.setPen(text)
            p.drawText(title_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       _elide(p.fontMetrics(), owner.label(), title_rect.width()))
            p.setFont(self.font())

        self._paint_legend(p, owner, legend_rect, text)

        n = owner.segmentCount()
        if area.width() < 8 or area.height() < 8:
            self._bar = None
            return
        self._bar = (area.left(), area.width())
        if n == 0:
            pen = QtGui.QPen(pal.color(QtGui.QPalette.ColorRole.Mid), 1, Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(area, 3, 3)
            p.drawText(area, Qt.AlignmentFlag.AlignCenter, "No segments")
            return

        total = max(1.0, area.width() - (n - 1) * _BAR_GAP)
        layout = owner._segment_layout(total)
        sel = owner.selectedSegment()
        for i, (x0, x1) in enumerate(layout):
            left = area.left() + x0 + i * _BAR_GAP
            rect = QtCore.QRectF(left, area.top(), max(x1 - x0, 1.0), area.height())
            color = QtGui.QColor(owner.segmentColor(i))
            # free area (light tint), used area (translucent color), frame
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(owner._free_fill(i)))
            p.drawRect(rect)
            used = owner.segment(i).usedFraction()
            if used is not None and used > 0:
                fill = QtGui.QColor(color)
                fill.setAlpha(115)
                p.setBrush(fill)
                p.drawRect(QtCore.QRectF(rect.left(), rect.top(),
                                         rect.width() * used, rect.height()))
            p.setPen(QtGui.QPen(color, _FRAME))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(rect.adjusted(_FRAME / 2.0, _FRAME / 2.0,
                                     -_FRAME / 2.0, -_FRAME / 2.0))
            if i == sel:
                p.setPen(QtGui.QPen(text, 2))
                p.drawRect(rect.adjusted(-1, -1, 1, 1))
            self._paint_label(p, owner, i, rect, fm, text)

    def _paint_label(self, p, owner, i, rect, fm, text):
        """The label lines centered in the segment, only the ones that fit."""
        lines = [l for l in owner.segment(i).label().split("\n") if l]
        if not lines:
            return
        fh = fm.height()
        avail_w = rect.width() - 2 * _FRAME - 4
        avail_h = rect.height() - 2 * _FRAME
        lines = lines[:max(0, int(avail_h // fh))]
        if not lines or avail_w < fm.horizontalAdvance("M"):
            return
        p.setPen(text)
        y = rect.center().y() - len(lines) * fh / 2.0
        for line in lines:
            p.drawText(QtCore.QRectF(rect.left() + _FRAME + 2, y, avail_w, fh),
                       Qt.AlignmentFlag.AlignCenter, _elide(fm, line, avail_w))
            y += fh

    def _paint_legend(self, p, owner, rect, text):
        if rect.isNull() or rect.height() <= 0:
            return
        fm = self.fontMetrics()
        swatch = max(8, int(fm.height() * 0.8))
        x = rect.left()
        for i, name, color in self._legend_rows(owner):
            if not name:
                continue
            w = swatch + _GAP + fm.horizontalAdvance(name)
            if x + w > rect.right():
                p.setPen(text)
                p.drawText(QtCore.QRectF(x, rect.top(), rect.width(), rect.height()),
                           Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "…")
                break
            sw = QtCore.QRectF(x, rect.center().y() - swatch / 2.0, swatch, swatch)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(color))
            p.drawRoundedRect(sw, 2, 2)
            font = QtGui.QFont(self.font())
            font.setBold(i == owner.selectedSegment())
            p.setFont(font)
            p.setPen(text)
            p.drawText(QtCore.QRectF(sw.right() + _GAP, rect.top(),
                                     rect.right() - sw.right() - _GAP, rect.height()),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
            p.setFont(self.font())
            x += w + _GAP * 2

    # -- input ----------------------------------------------------------------

    def _segment_at_pos(self, owner, pos):
        if self._bar is None or owner.segmentCount() == 0:
            return -1
        left, width = self._bar
        n = owner.segmentCount()
        total = max(1.0, width - (n - 1) * _BAR_GAP)
        x = pos.x() - left
        # take the per-segment gaps back out of the position
        for i, (x0, x1) in enumerate(owner._segment_layout(total)):
            if x0 + i * _BAR_GAP <= x < x1 + i * _BAR_GAP:
                return i
        return -1

    def mousePressEvent(self, event):
        owner = self._owner()
        if owner is None or event.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)
        i = self._segment_at_pos(owner, event.position())
        if i >= 0:
            owner._segment_clicked(i)
        event.accept()

    def mouseMoveEvent(self, event):
        owner = self._owner()
        if owner is not None:
            over = self._segment_at_pos(owner, event.position()) >= 0
            self.setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(event)

    def keyPressEvent(self, event):
        owner = self._owner()
        if owner is None or owner.segmentCount() == 0:
            return super().keyPressEvent(event)
        n = owner.segmentCount()
        i = owner.selectedSegment()
        key = event.key()
        Key = Qt.Key
        if key in (Key.Key_Return, Key.Key_Enter, Key.Key_Space):
            if i < 0:
                return super().keyPressEvent(event)
            owner._segment_clicked(i)
        elif key == Key.Key_Right:
            owner.setSelectedSegment(0 if i < 0 else min(n - 1, i + 1))
        elif key == Key.Key_Left:
            owner.setSelectedSegment(0 if i < 0 else max(0, i - 1))
        else:
            return super().keyPressEvent(event)
        event.accept()

    def event(self, event):
        if event.type() == QtCore.QEvent.Type.ToolTip:
            owner = self._owner()
            tip = ""
            if owner is not None:
                i = self._segment_at_pos(owner, QtCore.QPointF(event.pos()))
                # Segment labels are data: shown literally.  The help text is
                # passed as is, like every other Qt widget's tooltip.
                tip = _plain_tooltip(owner._segment_tooltip(i)) if i >= 0 else owner.helpText()
            if tip:
                QtWidgets.QToolTip.showText(event.globalPos(), tip, self)
            else:
                QtWidgets.QToolTip.hideText()
                event.ignore()
            return True
        return super().event(event)


class YChartSegmentBarQt(YChartSegmentBarBase):
    """Partition-map bar painted with QPainter."""

    def __init__(self, parent=None, label: str = ""):
        # Attributes first: addChild() on the parent may build us immediately.
        self._logger = logging.getLogger(f"manatools.aui.qt.{self.__class__.__name__}")
        super().__init__(parent, label)

    def _create_backend_widget(self):
        canvas = _SegmentBarCanvas(self)
        try:
            expand = QtWidgets.QSizePolicy.Policy.Expanding
            preferred = QtWidgets.QSizePolicy.Policy.Preferred
            canvas.setSizePolicy(
                expand if (self.stretchable(YUIDimension.YD_HORIZ) or self.weight(YUIDimension.YD_HORIZ)) else preferred,
                expand if (self.stretchable(YUIDimension.YD_VERT) or self.weight(YUIDimension.YD_VERT)) else preferred)
            canvas.setEnabled(bool(self._enabled))
            canvas.setVisible(self.visible())
            canvas.setAccessibleName(self._label or "Segment bar")
        except Exception:
            self._logger.exception("Failed to apply initial widget state")
        self._backend_widget = canvas
        self._logger.debug("_create_backend_widget: <%s>", self.debugLabel())

    # -- backend hooks --------------------------------------------------------

    def _apply_chart(self):
        canvas = getattr(self, "_backend_widget", None)
        if canvas is None:
            return
        try:
            canvas.setAccessibleName(self._label or "Segment bar")
            canvas.updateGeometry()
            canvas.update()
        except Exception:
            self._logger.exception("Failed to redraw chart")

    # -- common widget API ----------------------------------------------------

    def _set_backend_enabled(self, enabled):
        try:
            if getattr(self, "_backend_widget", None) is not None:
                self._backend_widget.setEnabled(bool(enabled))
        except Exception:
            self._logger.exception("Failed to set enabled state")

    def setVisible(self, visible=True):
        super().setVisible(visible)
        try:
            if getattr(self, "_backend_widget", None) is not None:
                self._backend_widget.setVisible(visible)
        except Exception:
            self._logger.exception("setVisible failed")

    def setHelpText(self, help_text: str):
        # Shown by _SegmentBarCanvas.event() when the pointer is not over a segment.
        super().setHelpText(help_text)
