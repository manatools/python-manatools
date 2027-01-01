#!/usr/bin/env python3

"""Headless end-to-end check of YChartSegmentBar on the web backend.

Boots a dialog with MUI_BACKEND=web, then talks to the real server:
- the page embeds the bar as a flex listbox: one focusable option per
  segment with flex-grow = weight, min-width, frame color, used-area div,
  escaped multi-line label and title tooltip;
- POST /event with data.segment selects the segment and posts an Activated
  YWidgetEvent; bad payloads, disabled bars and notify(False) post nothing;
- a selection change is pushed as an attribute-only update; model changes
  as one coalesced update;
- a failing render shows a placeholder instead of breaking the page.

No browser needed.  Run directly: python3 tests/test_chartsegmentbar_web_headless.py
(exit 0 = pass).
"""

import json
import os
import re
import sys
import threading
import time
import urllib.request

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
os.environ["MUI_BACKEND"] = "web"

from manatools.aui.yui import YUI, YUI_ui, YChartLegendPosition  # noqa: E402
import manatools.aui.yui_common as yui  # noqa: E402

FAILURES = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def get(url):
    with urllib.request.urlopen(url, timeout=5) as r:
        return r.read().decode("utf-8", "replace")


def post_event(base, payload):
    req = urllib.request.Request(base + "/event", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=5) as r:
        return r.status


def bar_html(page, widget_id):
    """The widget's outer div with its nested divs (balanced tag scan)."""
    start = page.find(f'<div id="{widget_id}"')
    if start < 0:
        return ""
    depth, i = 0, start
    for m in re.finditer(r'<div\b|</div>', page[start:]):
        depth += 1 if m.group(0) == "<div" else -1
        if depth == 0:
            return page[start:start + m.end()]
    return page[start:]


def main():
    YUI._instance = None
    YUI._backend = None
    f = YUI_ui().widgetFactory()
    dlg = f.createMainDialog()
    vbox = f.createVBox(dlg)
    bar = f.createChartSegmentBar(vbox, "Disk <sda>")
    bar.setSegments([
        ("sda1\next4 1.8 TiB", 1.8, "#3B6EA5", 0.69, "Mounted on <d1>"),
        ("sda2 & swap", 0.4, None, 1.0),
        ("free", 2.0),
    ])
    f.createPushButton(vbox, "&OK")

    check("widget class", bar.widgetClass() == "YChartSegmentBar")

    threading.Thread(target=dlg.open, daemon=True).start()
    for _ in range(50):
        if getattr(getattr(dlg, "_server", None), "port", 0):
            break
        time.sleep(0.1)
    time.sleep(0.5)
    base = f"http://127.0.0.1:{dlg._server.port}"

    html = bar_html(get(base + "/"), bar.id())
    check("page: widget rendered", 'data-widget-class="YChartSegmentBar"' in html, html[:300])
    check("page: listbox of options", 'role="listbox"' in html
          and html.count('role="option"') == 3 and html.count("data-segment=") == 3)
    check("page: focusable segments", html.count('tabindex="0"') == 3)
    check("page: flex-grow = weight", "flex-grow:1.8" in html and "flex-grow:0.4" in html
          and "flex-grow:2" in html)
    check("page: minimum width", html.count("min-width:24px") == 3)
    check("page: frame color", "border-color:#3b6ea5" in html)
    check("page: used area", html.count("mana-chartsegmentbar-used") == 2
          and "width:69%" in html and "width:100%" in html)
    check("page: unknown fraction has no used area",
          html.split("data-segment=\"2\"")[1].count("mana-chartsegmentbar-used") == 0)
    check("page: multi-line label escaped", "sda1<br>ext4 1.8 TiB" in html
          and "sda2 &amp; swap" in html)
    check("page: tooltip", 'title="sda1' in html and "used 69%" in html
          and "Mounted on &lt;d1&gt;" in html and "<d1>" not in html)
    check("page: title escaped", "Disk &lt;sda&gt;" in html and "<sda>" not in html)
    check("page: legend hidden by default", "mana-chartsegmentbar-legend-row" not in html)
    check("page: no inline handlers", not re.search(r"\son[a-z]+=", html))

    sent = []
    orig_broadcast = dlg._broadcast
    dlg._broadcast = lambda msg: (sent.append(msg), orig_broadcast(msg))

    # -- click ---------------------------------------------------------------
    bar.setNotify(True)
    post_event(base, {"type": "event", "widget_id": bar.id(), "reason": "Activated",
                      "data": {"segment": 1}})
    ev = dlg.waitForEvent(2000)
    check("click: event posted", ev.eventType() == yui.YEventType.WidgetEvent
          and ev.widget() is bar and ev.reason() == yui.YEventReason.Activated,
          (ev.eventType(), ev.widget()))
    check("click: selects", bar.selectedSegment() == 1)

    for bad in (7, -1, "1", None, [1], {"i": 1}, True):
        post_event(base, {"type": "event", "widget_id": bar.id(), "reason": "Activated",
                          "data": {"segment": bad}})
    ev = dlg.waitForEvent(500)
    check("click: bad payloads ignored", ev.eventType() == yui.YEventType.TimeoutEvent
          and bar.selectedSegment() == 1, ev.eventType())

    bar.setEnabled(False)
    post_event(base, {"type": "event", "widget_id": bar.id(), "data": {"segment": 0}})
    ev = dlg.waitForEvent(500)
    check("click: disabled ignored", ev.eventType() == yui.YEventType.TimeoutEvent)
    bar.setEnabled(True)

    bar.setNotify(False)
    post_event(base, {"type": "event", "widget_id": bar.id(), "data": {"segment": 0}})
    ev = dlg.waitForEvent(500)
    check("click: notify off, selects, no event",
          ev.eventType() == yui.YEventType.TimeoutEvent and bar.selectedSegment() == 0)
    bar.setNotify(True)

    # -- selection pushes attribute-only updates -----------------------------
    time.sleep(0.3)
    sent.clear()
    bar.setSelectedSegment(2)
    time.sleep(0.1)
    ups = [u for m in sent if m.get("type") == "update" for u in m.get("updates", [])]
    check("selection: attr-only update", ups and all(u.get("action") == "attr" for u in ups)
          and any("mana-chartsegmentbar-selected" in str(u.get("value")) for u in ups), ups)

    # -- live updates --------------------------------------------------------
    sent.clear()
    bar.setSegmentLabel(2, "unallocated")
    bar.setSegmentUsedFraction(2, 0.1)
    bar.setLegendPosition(YChartLegendPosition.Bottom)
    time.sleep(0.4)
    updates = [u for m in sent if m.get("type") == "update" for u in m.get("updates", [])]
    check("update: coalesced to one", len(updates) == 1, len(updates))
    upd = updates[0]["html"] if updates else ""
    check("update: new label", "unallocated" in upd)
    check("update: new used area", "width:10%" in upd)
    check("update: legend shown", upd.count("mana-chartsegmentbar-legend-row") == 3
          and "sda1" in upd)

    try:
        bar.addSegment("x", 1, '#000" onload="x')
        check("color: injection rejected", False)
    except ValueError:
        check("color: injection rejected", True)

    # -- a failing widget must not break the page ----------------------------
    real = bar._render_segment
    bar._render_segment = lambda i: 1 / 0
    try:
        page = get(base + "/")
        check("render error: page still served", "Chart unavailable" in page
              and "mana-ychartsegmentbar" in page)
    except Exception as e:
        check("render error: page still served", False, e)
    bar._render_segment = real

    dlg.destroy()
    print("FAILED: " + ", ".join(FAILURES) if FAILURES else "all passed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
