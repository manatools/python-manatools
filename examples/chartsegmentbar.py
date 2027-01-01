#!/usr/bin/env python3

"""YChartSegmentBar demo: a partition map that changes at runtime and
reports clicks.

Run with a backend name or MUI_BACKEND:
    python3 examples/chartsegmentbar.py web|qt|gtk|ncurses
"""

import os
import random
import sys

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

SEGMENTS = [
    ("sda1\next4 120 GiB", 120, "#3b6ea5", 0.72, "Mounted on /"),
    ("sda2\nswap 16 GiB", 16, "#b58900", 1.0, "Swap space"),
    ("sda3\nxfs 300 GiB", 300, "#2aa198", 0.35, "Mounted on /home"),
    ("free\n64 GiB", 64, "#999999", None, "Unallocated"),
]


def test_chartsegmentbar(backend_name=None):
    if backend_name:
        print(f"Setting backend to: {backend_name}")
        os.environ['MUI_BACKEND'] = backend_name
    else:
        print("Using auto-detection")
    try:
        from manatools.aui.yui import YUI, YUI_ui, YChartLegendPosition
        import manatools.aui.yui_common as yui

        backend = YUI.backend()
        print(f"Using backend: {backend.value}")

        ui = YUI_ui()
        factory = ui.widgetFactory()
        ui.application().setApplicationTitle(f"YChartSegmentBar {backend.value} demo")
        dialog = factory.createMainDialog()

        vbox = factory.createVBox(dialog)
        bar = factory.createChartSegmentBar(vbox, "/dev/sda — 500 GiB")
        bar.setSegments(SEGMENTS)
        bar.setNotify(True)
        bar.setHelpText("Click a partition")

        status = factory.createLabel(vbox, "Click a partition")
        status.setStretchable(yui.YUIDimension.YD_HORIZ, True)

        row = factory.createHBox(vbox)
        rand_btn = factory.createPushButton(row, "Randomize usage")
        shrink_btn = factory.createPushButton(row, "Tiny partition")
        clear_btn = factory.createPushButton(row, "Clear selection")
        minw_combo = factory.createComboBox(row, "Min width")
        for px in ("0", "24", "80"):
            minw_combo.addItem(yui.YItem(px, px == "24"))
        legend_combo = factory.createComboBox(row, "Legend")
        legend_combo.addItem(yui.YItem("Hidden", True))
        legend_combo.addItem(yui.YItem("Bottom"))
        legend_combo.addItem(yui.YItem("Right"))
        quit_btn = factory.createPushButton(vbox, "Quit")

        dialog.open()
        while True:
            ev = dialog.waitForEvent()
            if ev.eventType() == yui.YEventType.CancelEvent:
                break
            if ev.eventType() != yui.YEventType.WidgetEvent:
                continue
            w = ev.widget()
            if w is quit_btn:
                break
            if w is bar:
                i = bar.selectedSegment()
                if i >= 0:
                    s = bar.segment(i)
                    used = s.usedFraction()
                    text = s.label().split("\n", 1)[0]
                    if used is not None:
                        text += f" — used {used * 100:.0f}%"
                    status.setValue(f"Clicked: {text}")
            elif w is rand_btn:
                for i in range(bar.segmentCount()):
                    if bar.segment(i).usedFraction() is not None:
                        bar.setSegmentUsedFraction(i, random.random())
            elif w is shrink_btn:
                # A 1 GiB partition: the minimum width keeps it clickable.
                bar.addSegment("sdb1\n1 GiB", 1, "#d55e00", 0.9, "Tiny")
            elif w is clear_btn:
                bar.setSelectedSegment(-1)
            elif w is minw_combo:
                item = minw_combo.selectedItem()
                if item is not None:
                    bar.setMinimumSegmentWidth(int(item.label()))
            elif w is legend_combo:
                item = legend_combo.selectedItem()
                if item is not None:
                    bar.setLegendPosition(YChartLegendPosition[item.label()])

        dialog.destroy()

    except Exception as e:
        print(f"Error testing ChartSegmentBar with backend {backend_name}: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        test_chartsegmentbar(sys.argv[1])
    else:
        test_chartsegmentbar()
