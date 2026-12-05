#!/usr/bin/env python3

"""Headless check of YTable row activation on the ncurses backend.

No terminal needed: the table is driven through _handle_key(). Enter on a
row selects it; Enter on the row that is selected already posts Activated
(the double click of the other backends). Also covered: notify(False),
unfocused and disabled tables, Space, an empty table, multi-selection.

Run directly: python3 tests/test_table_activated_curses_headless.py
(exit 0 = pass).
"""

import curses
import os
import sys

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from manatools.aui.yui_common import YEventReason, YTableHeader, YTableItem  # noqa: E402
from manatools.aui.backends.curses.tablecurses import YTableCurses  # noqa: E402

FAILURES = []
POSTED = []
ENTER = ord('\n')


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


class FakeDialog:
    def _post_event(self, ev):
        POSTED.append(ev)

    def mark_dirty(self):
        pass


def make(rows=3, multi=False):
    header = YTableHeader()
    header.addColumn("name")
    header.addColumn("info")
    table = YTableCurses(None, header, multiSelection=multi)
    table.findDialog = lambda: FakeDialog()
    items = []
    for i in range(rows):
        item = YTableItem()
        item.addCell("row %d" % i)
        item.addCell("info %d" % i)
        table.addItem(item)
        items.append(item)
    table.setNotify(True)
    table._create_backend_widget()
    table._focused = True
    return table, items


def press(table, key):
    """Send *key*; return (handled, reasons posted by it)."""
    del POSTED[:]
    handled = table._handle_key(key)
    return handled, [ev.reason() for ev in POSTED]


def main():
    SEL, ACT = YEventReason.SelectionChanged, YEventReason.Activated

    # -- Enter selects, Enter again activates --------------------------------
    table, items = make()
    handled, got = press(table, ENTER)
    check("enter on unselected row: selects", handled and got == [SEL]
          and table.selectedItem() is items[0], got)
    handled, got = press(table, ENTER)
    check("enter on selected row: activates", handled and got == [ACT], got)
    check("activated event names the table", POSTED and POSTED[0].widget() is table)
    check("activation keeps the selection", table.selectedItems() == [items[0]])
    handled, got = press(table, ENTER)
    check("every further enter activates again", got == [ACT], got)

    # -- moving to another row: first Enter only selects ----------------------
    press(table, curses.KEY_DOWN)
    handled, got = press(table, ENTER)
    check("enter on another row: selects, no activation", got == [SEL]
          and table.selectedItem() is items[1], got)
    handled, got = press(table, ENTER)
    check("enter again: activates that row", got == [ACT]
          and table.selectedItem() is items[1], got)

    # -- keys that must not activate ------------------------------------------
    handled, got = press(table, ord(' '))
    check("space does not activate", ACT not in got, got)
    handled, got = press(table, curses.KEY_DOWN)
    check("arrow does not activate", got == [], got)

    # -- notify(False) ----------------------------------------------------------
    table, items = make()
    press(table, ENTER)
    table.setNotify(False)
    handled, got = press(table, ENTER)
    check("notify off: no event, key still handled", handled and got == [], got)
    check("notify off: selection kept", table.selectedItem() is items[0])
    table.setNotify(True)
    handled, got = press(table, ENTER)
    check("notify back on: activates", got == [ACT], got)

    # -- unfocused / disabled ---------------------------------------------------
    table._focused = False
    handled, got = press(table, ENTER)
    check("unfocused: ignored", not handled and got == [], got)
    table._focused = True
    table.setEnabled(False)
    handled, got = press(table, ENTER)
    check("disabled: ignored", not handled and got == [], got)

    # -- empty table ---------------------------------------------------------
    table, items = make(rows=0)
    handled, got = press(table, ENTER)
    check("empty table: no event", got == [], got)

    # -- multi-selection: Enter toggles, never activates ----------------------
    table, items = make(multi=True)
    handled, got = press(table, ENTER)
    check("multi: enter selects", got == [SEL] and table.selectedItems() == [items[0]], got)
    handled, got = press(table, ENTER)
    check("multi: enter again deselects, no activation", got == [SEL]
          and table.selectedItems() == [], got)

    print("FAILED: " + ", ".join(FAILURES) if FAILURES else "all passed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
