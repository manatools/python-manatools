"""
Web backend ChartSegmentBar implementation.

The partition-map bar is a flex row (``role="listbox"``): one focusable
``role="option"`` child per segment with ``flex-grow`` equal to its weight
and ``min-width`` from minimumSegmentWidth(), so the browser's flex layout
enforces the same minimum-width rule the shared model computes for the
other backends.  Each child carries the frame color, a nested div for the
used fraction, the label (when it fits; overflow is hidden) and a native
``title`` tooltip.  No script, no remote content.  Segments carry
``data-segment="i"``; manatools.js turns a click (or Enter/Space) into an
Activated event with ``data: {segment: i}``, routed by YDialogWeb to
_handle_segment_click().

Author: Matteo Pasotti <xquiet@coriolite.com>

License: LGPLv2+
"""

import logging

from ...yui_common import YChartLegendPosition, YChartSegmentBarBase
from .commonweb import broadcast_attr_updates, escape_attr, escape_html, widget_attrs

logger = logging.getLogger("manatools.aui.web.YChartSegmentBarWeb")


def _num(v: float) -> str:
    return f"{v:.4f}".rstrip("0").rstrip(".") or "0"


class YChartSegmentBarWeb(YChartSegmentBarBase):
    """Partition-map bar rendered as a flex row of colored segments."""

    def __init__(self, parent=None, label: str = ""):
        super().__init__(parent, label)

    # -- backend hooks ------------------------------------------------------

    def _apply_chart(self):
        self._notify_update()

    def _apply_selection(self, old):
        # Only the highlight moves: toggle classes instead of re-sending the
        # whole bar.
        wid = self.id()
        updates = []
        for i, selected in ((old, False), (self._selected, True)):
            if i < 0:
                continue
            sel = " mana-chartsegmentbar-selected" if selected else ""
            updates.append((f'#{wid} [data-segment="{i}"]', "class",
                            "mana-chartsegmentbar-segment" + sel))
        if not broadcast_attr_updates(self, updates):
            self._notify_update()

    def setHelpText(self, help_text: str):
        super().setHelpText(help_text)
        self._notify_update()

    def setVisible(self, visible: bool = True):
        self._visible = bool(visible)
        self._notify_update()

    def _set_backend_enabled(self, enabled: bool):
        self._notify_update()

    def _notify_update(self):
        dialog = self.findDialog()
        if dialog and hasattr(dialog, '_schedule_update'):
            dialog._schedule_update(self)

    def _handle_segment_click(self, index) -> bool:
        """Browser reported a click on segment *index* (untrusted input)."""
        if not self.isEnabled() or not self.visible():
            return False
        if isinstance(index, bool) or not isinstance(index, int):
            return False
        return self._segment_clicked(index)

    # -- rendering ----------------------------------------------------------

    def _render_segment(self, i) -> str:
        s = self._segments[i]
        color = self.segmentColor(i)
        classes = "mana-chartsegmentbar-segment"
        if i == self._selected:
            classes += " mana-chartsegmentbar-selected"
        # flex-grow carries the weight; min-width the shared minimum: the
        # browser's flex layout then matches the model's layout rule.
        style = (f"flex-grow:{_num(s.weight())};"
                 f"min-width:{int(self._min_segment_width)}px;"
                 f"border-color:{escape_attr(color)}")
        tip = self._segment_tooltip(i)
        used = s.usedFraction()
        fill = (f'<div class="mana-chartsegmentbar-used" aria-hidden="true"'
                f' style="width:{_num(used * 100)}%;background:{escape_attr(color)}">'
                f'</div>' if used is not None else "")
        label = "<br>".join(escape_html(line) for line in s.label().split("\n"))
        text = (f'<div class="mana-chartsegmentbar-label">{label}</div>'
                if label else "")
        return (f'<div class="{classes}" data-segment="{i}" role="option"'
                f' tabindex="0" aria-selected="{"true" if i == self._selected else "false"}"'
                f' aria-label="{escape_attr(tip or s.label())}"'
                f' title="{escape_attr(tip)}"'
                f' style="{style};background:{escape_attr(self._free_fill(i))}">'
                f'{fill}{text}</div>')

    def _render_legend(self) -> str:
        rows = self._legend_rows()
        if (self._legend_position == YChartLegendPosition.Hidden or not rows
                or not any(name for _i, name, _c in rows)):
            return ""
        items = []
        for i, name, color in rows:
            classes = "mana-chartsegmentbar-legend-row"
            if i == self._selected:
                classes += " mana-chartsegmentbar-selected"
            items.append(
                f'<li class="{classes}" data-legend-segment="{i}">'
                f'<svg class="mana-chartsegmentbar-swatch" viewBox="0 0 10 10" aria-hidden="true">'
                f'<rect width="10" height="10" rx="2" fill="{escape_attr(color)}"/></svg>'
                f'<span class="mana-chartsegmentbar-legend-label">{escape_html(name)}</span></li>')
        return f'<ul class="mana-chartsegmentbar-legend">{"".join(items)}</ul>'

    def render(self) -> str:
        extra = ["mana-chartsegmentbar-legend-" + self._legend_position.name.lower()]
        if not self._enabled:
            extra.append("mana-disabled")
        attrs = widget_attrs(self.id(), "YChartSegmentBar", True, self._visible,
                             " ".join(extra),
                             extra_attrs={"title": self.helpText() or None})
        title = (f'<div class="mana-chartsegmentbar-title">{escape_html(self._label)}</div>'
                 if self._label else "")
        try:
            if self._segments:
                segments = "".join(self._render_segment(i)
                                   for i in range(len(self._segments)))
            else:
                segments = ('<div class="mana-chartsegmentbar-empty">'
                            'No segments</div>')
            bar = (f'<div class="mana-chartsegmentbar-bar" role="listbox"'
                   f' aria-label="{escape_attr(self._label or "Segment bar")}">'
                   f'{segments}</div>')
            body = bar + self._render_legend()
        except Exception:
            # Never let one widget break the whole dialog page.
            logger.exception("YChartSegmentBar render failed")
            body = '<div class="mana-chart-error">Chart unavailable</div>'
        return (f'<div {attrs}>{title}'
                f'<div class="mana-chartsegmentbar-body">{body}</div></div>')
