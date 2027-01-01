# vim: set fileencoding=utf-8 :
# vim: set et ts=4 sw=4:
'''
GTK4 backend YChartSegmentBar.

A Gtk.DrawingArea painted with cairo + PangoCairo: an optional title, one
row of segments whose widths come from YChartSegmentBarBase._segment_layout()
(so every backend shows the same proportions and minimum widths), each with
a frame in the segment color, a lighter free area, a darker used area and
the label ellipsized inside when it fits; an optional legend line.

Mouse: a click on a segment selects and activates it; hovering shows the
segment tooltip (else the widget help text).  Keyboard: Left/Right move the
selection, Enter/Space activate it.

License: LGPLv2+

@package manatools.aui.backends.gtk
'''
import weakref
import logging

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
gi.require_version('PangoCairo', '1.0')
from gi.repository import GLib, Gtk, Gdk, Pango, PangoCairo
from ...yui_common import *
from .chartpiegtk import _rgb

_GAP = 8            # pixels between title, bar and legend
_ROW_PAD = 4        # extra height of a legend row over the text height
_BAR_GAP = 2        # pixels between segments
_FRAME = 2          # segment frame width
_BAR_MIN_H = 28
_USED_ALPHA = 0.45


class _SegmentBarArea(Gtk.DrawingArea):
    """Paints a YChartSegmentBarGtk and reports input back to it."""

    def __init__(self, owner):
        super().__init__()
        self._owner = weakref.ref(owner)
        self._bar = None        # (left, top, width, height) of the last draw

        self.set_draw_func(self._on_draw)
        self.set_focusable(True)
        self.set_has_tooltip(True)
        self.connect("query-tooltip", self._on_query_tooltip)

        click = Gtk.GestureClick()
        click.set_button(Gdk.BUTTON_PRIMARY)
        click.connect("pressed", self._on_pressed)
        self.add_controller(click)

        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self._on_motion)
        self.add_controller(motion)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)

    # -- text helpers -------------------------------------------------------

    def _layout_for(self, text, bold=False, scale=1.0):
        layout = self.create_pango_layout(text)
        attrs = Pango.AttrList()
        if bold:
            attrs.insert(Pango.attr_weight_new(Pango.Weight.BOLD))
        if scale != 1.0:
            attrs.insert(Pango.attr_scale_new(scale))
        layout.set_attributes(attrs)
        return layout

    def _text_size(self, text, bold=False, scale=1.0):
        return self._layout_for(text, bold, scale).get_pixel_size()

    def _fg(self):
        try:
            if hasattr(self, "get_color"):          # GTK >= 4.10
                c = self.get_color()
            else:
                c = self.get_style_context().get_color()
            return (c.red, c.green, c.blue, c.alpha)
        except Exception:
            return (0.0, 0.0, 0.0, 1.0)

    # -- size ---------------------------------------------------------------

    def _bar_height(self):
        return max(_BAR_MIN_H, self._text_size("Ag")[1] * 2 + 10)

    def _has_legend(self, owner):
        return (owner.legendPosition() != YChartLegendPosition.Hidden
                and any(r[1] for r in owner._legend_rows()))

    def _title_height(self, owner):
        return (self._text_size(owner.label(), True)[1] + _GAP) if owner.label() else 0

    def update_size_request(self):
        owner = self._owner()
        if owner is None:
            return
        n = max(1, owner.segmentCount())
        w = max(240, n * max(owner.minimumSegmentWidth(), 24) + (n - 1) * _BAR_GAP)
        h = self._bar_height() + 4 + self._title_height(owner)
        if self._has_legend(owner):
            h += _GAP + self._text_size("Ag")[1] + _ROW_PAD
        self.set_content_width(int(min(w, 900)))
        self.set_content_height(int(h))
        self.set_size_request(96, int(h))

    # -- layout -------------------------------------------------------------

    def _layout(self, owner, width, height):
        """(title rect, bar rect, legend rect); rects are (x, y, w, h)."""
        x, y, w, h = 2.0, 2.0, max(0.0, width - 4.0), max(0.0, height - 4.0)
        title = None
        if owner.label():
            th = self._text_size(owner.label(), True)[1]
            title = (x, y, w, th)
            y += th + _GAP
            h = max(0.0, h - th - _GAP)
        legend = None
        if self._has_legend(owner):
            lh = self._text_size("Ag")[1] + _ROW_PAD
            legend = (x, y + h - lh, w, lh)
            h = max(0.0, h - lh - _GAP)
        return title, (x, y, w, h), legend

    # -- painting -----------------------------------------------------------

    def _on_draw(self, _area, cr, width, height):
        owner = self._owner()
        if owner is None:
            return
        try:
            self.paint(cr, owner, width, height)
        except Exception:
            owner._logger.exception("draw failed")

    def paint(self, cr, owner, width, height):
        fg = self._fg()
        dim = (fg[0], fg[1], fg[2], fg[3] * 0.7)
        alpha = 1.0 if self.is_sensitive() else 0.5
        if alpha < 1.0:
            cr.push_group()

        title, bar, legend = self._layout(owner, width, height)
        if title is not None:
            layout = self._layout_for(owner.label(), True)
            layout.set_width(int(title[2] * Pango.SCALE))
            layout.set_ellipsize(Pango.EllipsizeMode.END)
            cr.set_source_rgba(*fg)
            cr.move_to(title[0], title[1])
            PangoCairo.show_layout(cr, layout)

        self._paint_bar(cr, owner, bar, fg, dim)
        self._paint_legend(cr, owner, legend, fg)

        if self.has_focus():
            cr.set_source_rgba(fg[0], fg[1], fg[2], 0.5)
            cr.set_line_width(1.0)
            cr.set_dash([2.0, 2.0])
            cr.rectangle(0.5, 0.5, width - 1, height - 1)
            cr.stroke()
            cr.set_dash([])

        if alpha < 1.0:
            cr.pop_group_to_source()
            cr.paint_with_alpha(alpha)

    def _paint_bar(self, cr, owner, rect, fg, dim):
        x, y, w, h = rect
        if w < 8 or h < 8:
            self._bar = None
            return
        self._bar = rect
        n = owner.segmentCount()
        if n == 0:
            cr.set_source_rgba(*dim)
            cr.set_line_width(1.0)
            cr.set_dash([4.0, 3.0])
            cr.rectangle(x + 0.5, y + 0.5, w - 1, h - 1)
            cr.stroke()
            cr.set_dash([])
            layout = self._layout_for("No segments")
            tw, th = layout.get_pixel_size()
            cr.move_to(x + (w - tw) / 2.0, y + (h - th) / 2.0)
            PangoCairo.show_layout(cr, layout)
            return

        total = max(1.0, w - (n - 1) * _BAR_GAP)
        sel = owner.selectedSegment()
        for i, (x0, x1) in enumerate(owner._segment_layout(total)):
            left = x + x0 + i * _BAR_GAP
            sw = max(x1 - x0, 1.0)
            color = _rgb(owner.segmentColor(i))
            # free area (light tint), used area (translucent color), frame
            cr.set_source_rgb(*_rgb(owner._free_fill(i)))
            cr.rectangle(left, y, sw, h)
            cr.fill()
            used = owner.segment(i).usedFraction()
            if used is not None and used > 0:
                cr.set_source_rgba(color[0], color[1], color[2], _USED_ALPHA)
                cr.rectangle(left, y, sw * used, h)
                cr.fill()
            cr.set_source_rgb(*color)
            cr.set_line_width(_FRAME)
            cr.rectangle(left + _FRAME / 2.0, y + _FRAME / 2.0, sw - _FRAME, h - _FRAME)
            cr.stroke()
            if i == sel:
                cr.set_source_rgba(*fg)
                cr.set_line_width(2.0)
                cr.rectangle(left - 1, y - 1, sw + 2, h + 2)
                cr.stroke()
            self._paint_label(cr, owner, i, left, y, sw, h, fg)

    def _paint_label(self, cr, owner, i, x, y, w, h, fg):
        """The label lines centered in the segment, only the ones that fit."""
        lines = [l for l in owner.segment(i).label().split("\n") if l]
        if not lines:
            return
        avail_w = w - 2 * _FRAME - 4
        avail_h = h - 2 * _FRAME
        fh = self._text_size("Ag")[1]
        lines = lines[:max(0, int(avail_h // fh))]
        if not lines or avail_w < self._text_size("M")[0]:
            return
        cr.set_source_rgba(*fg)
        top = y + h / 2.0 - len(lines) * fh / 2.0
        for line in lines:
            layout = self._layout_for(line)
            layout.set_width(int(avail_w * Pango.SCALE))
            layout.set_ellipsize(Pango.EllipsizeMode.END)
            layout.set_alignment(Pango.Alignment.CENTER)
            cr.move_to(x + _FRAME + 2, top)
            PangoCairo.show_layout(cr, layout)
            top += fh

    def _paint_legend(self, cr, owner, rect, fg):
        if rect is None or rect[3] <= 0:
            return
        x, y, w, h = rect
        text_h = self._text_size("Ag")[1]
        swatch = max(8, int(text_h * 0.8))
        for i, name, color in owner._legend_rows():
            if not name:
                continue
            tw = self._text_size(name, bold=(i == owner.selectedSegment()))[0]
            need = swatch + _GAP + tw
            if x + need > rect[0] + w:
                layout = self._layout_for("…")
                cr.set_source_rgba(*fg)
                cr.move_to(x, y + (h - text_h) / 2.0)
                PangoCairo.show_layout(cr, layout)
                break
            cr.set_source_rgb(*_rgb(color))
            cr.rectangle(x, y + (h - swatch) / 2.0, swatch, swatch)
            cr.fill()
            layout = self._layout_for(name, bold=(i == owner.selectedSegment()))
            cr.set_source_rgba(*fg)
            cr.move_to(x + swatch + _GAP, y + (h - text_h) / 2.0)
            PangoCairo.show_layout(cr, layout)
            x += need + _GAP * 2

    # -- input --------------------------------------------------------------

    def _segment_at_pos(self, owner, x, y):
        if self._bar is None or owner.segmentCount() == 0:
            return -1
        bx, by, bw, bh = self._bar
        if not by <= y <= by + bh:
            return -1
        n = owner.segmentCount()
        total = max(1.0, bw - (n - 1) * _BAR_GAP)
        pos = x - bx
        # take the per-segment gaps back out of the position
        for i, (x0, x1) in enumerate(owner._segment_layout(total)):
            if x0 + i * _BAR_GAP <= pos < x1 + i * _BAR_GAP:
                return i
        return -1

    def _on_pressed(self, _gesture, _n_press, x, y):
        owner = self._owner()
        if owner is None:
            return
        self.grab_focus()
        i = self._segment_at_pos(owner, x, y)
        if i >= 0:
            owner._segment_clicked(i)

    def _on_motion(self, _controller, x, y):
        owner = self._owner()
        if owner is None:
            return
        over = self._segment_at_pos(owner, x, y) >= 0
        self.set_cursor_from_name("pointer" if over else None)

    def _on_key(self, _controller, keyval, _keycode, _state):
        owner = self._owner()
        if owner is None or owner.segmentCount() == 0:
            return False
        n = owner.segmentCount()
        i = owner.selectedSegment()
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space):
            if i < 0:
                return False
            owner._segment_clicked(i)
        elif keyval == Gdk.KEY_Right:
            owner.setSelectedSegment(0 if i < 0 else min(n - 1, i + 1))
        elif keyval == Gdk.KEY_Left:
            owner.setSelectedSegment(0 if i < 0 else max(0, i - 1))
        else:
            return False
        return True

    def _on_query_tooltip(self, _widget, x, y, _keyboard_mode, tooltip):
        owner = self._owner()
        if owner is None:
            return False
        i = self._segment_at_pos(owner, x, y)
        text = owner._segment_tooltip(i) if i >= 0 else owner.helpText()
        if not text:
            return False
        tooltip.set_text(text)
        return True


class YChartSegmentBarGtk(YChartSegmentBarBase):
    """Partition-map bar drawn on a Gtk.DrawingArea."""

    def __init__(self, parent=None, label: str = ""):
        # Attributes first: addChild() on the parent may build us immediately.
        self._logger = logging.getLogger(f"manatools.aui.gtk.{self.__class__.__name__}")
        super().__init__(parent, label)

    def _create_backend_widget(self):
        area = _SegmentBarArea(self)
        self._backend_widget = area
        self._apply_size_policy()
        try:
            area.set_sensitive(bool(self._enabled))
            area.set_visible(self.visible())
            area.update_property([Gtk.AccessibleProperty.LABEL], [self._label or "Segment bar"])
        except Exception:
            self._logger.exception("Failed to apply initial widget state")
        area.update_size_request()
        self._logger.debug("_create_backend_widget: <%s>", self.debugLabel())

    def _apply_size_policy(self):
        widget = getattr(self, "_backend_widget", None)
        if widget is None:
            return
        try:
            eff_h = bool(self.stretchable(YUIDimension.YD_HORIZ) or self.weight(YUIDimension.YD_HORIZ))
            eff_v = bool(self.stretchable(YUIDimension.YD_VERT) or self.weight(YUIDimension.YD_VERT))
            widget.set_hexpand(eff_h)
            widget.set_vexpand(eff_v)
            widget.set_halign(Gtk.Align.FILL if eff_h else Gtk.Align.START)
            widget.set_valign(Gtk.Align.FILL if eff_v else Gtk.Align.START)
        except Exception:
            self._logger.exception("_apply_size_policy failed")

    # -- backend hooks ------------------------------------------------------

    def _apply_chart(self):
        area = getattr(self, "_backend_widget", None)
        if area is None:
            return
        try:
            area.queue_draw()
        except Exception:
            self._logger.exception("Failed to redraw chart")
        # Measure once per burst of changes, when the main loop is idle.
        if not getattr(self, "_size_idle", 0):
            self._size_idle = GLib.idle_add(self._idle_update_size)

    def _idle_update_size(self):
        self._size_idle = 0
        area = getattr(self, "_backend_widget", None)
        if area is not None:
            try:
                area.update_size_request()
                area.update_property([Gtk.AccessibleProperty.LABEL], [self._label or "Segment bar"])
            except Exception:
                self._logger.exception("Failed to update size request")
        return False

    # -- common widget API --------------------------------------------------

    def setStretchable(self, dimension, stretchable):
        super().setStretchable(dimension, stretchable)
        self._apply_size_policy()

    def _set_backend_enabled(self, enabled):
        try:
            if getattr(self, "_backend_widget", None) is not None:
                self._backend_widget.set_sensitive(bool(enabled))
        except Exception:
            self._logger.exception("Failed to set sensitive state")

    def setVisible(self, visible=True):
        super().setVisible(visible)
        try:
            if getattr(self, "_backend_widget", None) is not None:
                self._backend_widget.set_visible(bool(visible))
        except Exception:
            self._logger.exception("setVisible failed")

    def setHelpText(self, help_text: str):
        # Shown by _SegmentBarArea's query-tooltip when not over a segment.
        super().setHelpText(help_text)
