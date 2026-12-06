#!/usr/bin/env python3

"""Headless end-to-end check of YTable row activation on the web backend.

Boots a dialog with MUI_BACKEND=web, then talks to the real server:
- POST /event with reason Activated and data.activatedIndex (what the browser
  sends on a row double click) selects the row and posts an Activated
  YWidgetEvent;
- anything but a valid row index is ignored, and so is a disabled table;
- notify(False) selects the row but posts nothing;
- a plain click still posts SelectionChanged;
- a multi-selection table posts Activated and keeps its selection.

No browser is driven, so the double click itself is not simulated; the served
manatools.js is only checked for the dblclick wiring and for the guard that
keeps a double click on a checkbox from activating the row.

Run directly: python3 tests/test_table_activated_web_headless.py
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

from manatools.aui.yui import YUI, YUI_ui  # noqa: E402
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


def activate(base, table, index):
    return post_event(base, {"type": "event", "widget_id": table.id(), "reason": "Activated",
                             "data": {"activatedIndex": index}})


def fill(table, prefix, checkbox=False):
    items = []
    for i in range(3):
        item = yui.YTableItem()
        item.addCell("%s %d" % (prefix, i))
        item.addCell("info %d" % i)
        if checkbox:
            item.addCell(False)
        table.addItem(item)
        items.append(item)
    return items


def is_activated(ev, table):
    return (ev.eventType() == yui.YEventType.WidgetEvent and ev.widget() is table
            and ev.reason() == yui.YEventReason.Activated)


def is_timeout(ev):
    return ev.eventType() == yui.YEventType.TimeoutEvent


def main():
    YUI._instance = None
    YUI._backend = None
    f = YUI_ui().widgetFactory()
    dlg = f.createMainDialog()
    vbox = f.createVBox(dlg)

    header = yui.YTableHeader()
    header.addColumn("name")
    header.addColumn("info")
    header.addColumn("", checkBox=True)
    table = f.createTable(vbox, header)
    items = fill(table, "row", checkbox=True)
    table.setNotify(True)

    mheader = yui.YTableHeader()
    mheader.addColumn("name")
    mheader.addColumn("info")
    multi = f.createTable(vbox, mheader, True)
    mitems = fill(multi, "multi")
    multi.setNotify(True)
    f.createPushButton(vbox, "&OK")

    threading.Thread(target=dlg.open, daemon=True).start()
    for _ in range(50):
        if getattr(getattr(dlg, "_server", None), "port", 0):
            break
        time.sleep(0.1)
    time.sleep(0.5)
    base = f"http://127.0.0.1:{dlg._server.port}"

    # -- browser side: wiring only ----------------------------------------------
    js = get(base + "/static/js/manatools.js")
    check("js: rows listen for dblclick",
          re.search(r"on\('\.mana-ytable [^']*tbody tr',\s*'dblclick',\s*handleTableRowDblClick\)", js))
    m = re.search(r"function handleTableRowDblClick\(event\)\s*\{(.*?)\n    \}", js, re.S)
    body = m.group(1) if m else ""
    check("js: sends Activated with activatedIndex",
          "reason: 'Activated'" in body and "activatedIndex" in body, body[:200])
    guard = body.find('input[type="checkbox"]')
    check("js: checkbox double click returns before sending",
          0 <= guard < body.find("sendEvent") and "return" in body[guard:body.find("sendEvent")],
          body[:200])

    # -- double click on a row --------------------------------------------------
    check("nothing selected at start", table.selectedItem() is None)
    activate(base, table, 1)
    ev = dlg.waitForEvent(2000)
    check("activate: event posted", is_activated(ev, table), (ev.eventType(), ev.widget()))
    check("activate: row selected", table.selectedItems() == [items[1]], table.selectedItems())
    ev = dlg.waitForEvent(300)
    check("activate: exactly one event", is_timeout(ev), ev.eventType())

    activate(base, table, 1)
    ev = dlg.waitForEvent(2000)
    check("activate selected row: event posted", is_activated(ev, table))
    activate(base, table, 0)
    ev = dlg.waitForEvent(2000)
    check("activate another row: selection follows", is_activated(ev, table)
          and table.selectedItems() == [items[0]], table.selectedItems())

    # -- invalid indices ----------------------------------------------------------
    for bad in (3, 99, -1, "1", None, True, False, [1], {"x": 1}, 1.0, 1.5):
        activate(base, table, bad)
    ev = dlg.waitForEvent(500)
    check("invalid indices: no event", is_timeout(ev), (ev.eventType(), ev.widget()))
    check("invalid indices: selection untouched", table.selectedItems() == [items[0]],
          table.selectedItems())
    post_event(base, {"type": "event", "widget_id": "no-such-widget", "reason": "Activated",
                      "data": {"activatedIndex": 0}})
    ev = dlg.waitForEvent(300)
    check("unknown widget: no event", is_timeout(ev), ev.eventType())

    # -- disabled table -----------------------------------------------------------
    table.setEnabled(False)
    activate(base, table, 2)
    ev = dlg.waitForEvent(500)
    check("disabled: no event, selection untouched", is_timeout(ev)
          and table.selectedItems() == [items[0]], (ev.eventType(), table.selectedItems()))
    table.setEnabled(True)

    # -- notify(False) ------------------------------------------------------------
    table.setNotify(False)
    activate(base, table, 2)
    ev = dlg.waitForEvent(500)
    check("notify off: no event", is_timeout(ev), ev.eventType())
    check("notify off: row still selected", table.selectedItems() == [items[2]],
          table.selectedItems())
    table.setNotify(True)
    activate(base, table, 2)
    ev = dlg.waitForEvent(2000)
    check("notify back on: event posted", is_activated(ev, table))

    # -- a plain click is still a selection ----------------------------------------
    post_event(base, {"type": "event", "widget_id": table.id(), "reason": "SelectionChanged",
                      "data": {"selectedIndex": 1}})
    ev = dlg.waitForEvent(2000)
    check("click: SelectionChanged, not Activated",
          ev.eventType() == yui.YEventType.WidgetEvent and ev.widget() is table
          and ev.reason() == yui.YEventReason.SelectionChanged
          and table.selectedItems() == [items[1]],
          (ev.eventType(), table.selectedItems()))

    # -- multi-selection ------------------------------------------------------------
    multi.selectItem(mitems[0], True)
    multi.selectItem(mitems[2], True)
    before = list(multi.selectedItems())
    activate(base, multi, 1)
    ev = dlg.waitForEvent(2000)
    check("multi: event posted", is_activated(ev, multi), (ev.eventType(), ev.widget()))
    check("multi: selection untouched", multi.selectedItems() == before, multi.selectedItems())

    dlg.destroy()
    print("FAILED: " + ", ".join(FAILURES) if FAILURES else "all passed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
