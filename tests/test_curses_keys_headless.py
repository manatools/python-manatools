#!/usr/bin/env python3

"""Headless check of Enter and resize handling in YDialogCurses.waitForEvent().

No terminal needed: the dialog reads its keys from a fake window, so the
real event loop runs on Linux (ncurses) and on Windows (PDCurses,
windows-curses) alike.

Enter reaches the loop as '\\n', as '\\r' or KEY_ENTER on some terminals,
and as PADENTER from the numeric keypad under PDCurses.  Widgets only
handle '\\n', so each of them must:
- activate the focused push button (the widget receives '\\n');
- activate the default button when the focused widget ignores Enter.
PADENTER only exists in PDCurses; elsewhere its PDCurses value is defined
before the dialog module is imported, so that branch is still covered.

KEY_RESIZE must:
- never reach the focused widget nor end waitForEvent();
- be debounced: a burst re-creates the window once;
- re-create the window at the new size with keypad mode on, and redraw;
- on PDCurses call resize_term(0, 0) before reading the size (the console
  size is only picked up then); on ncurses not call it.  Both platform
  branches are run, the other platform's one by overriding sys.platform
  as seen by the dialog module.
After a resize Enter still activates.

Run directly: python3 tests/test_curses_keys_headless.py (exit 0 = pass).
"""

import curses
import os
import sys
import types

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

PADENTER_SIMULATED = not hasattr(curses, "PADENTER")
if PADENTER_SIMULATED:
    curses.PADENTER = 0x1CB          # PDCurses value

from manatools.aui.yui import YUI  # noqa: E402
from manatools.aui.yui_common import YEventReason, YTimeoutEvent, YWidget, YWidgetEvent  # noqa: E402
from manatools.aui.backends.curses import dialogcurses  # noqa: E402
from manatools.aui.backends.curses.dialogcurses import YDialogCurses  # noqa: E402
from manatools.aui.backends.curses.pushbuttoncurses import YPushButtonCurses  # noqa: E402

if PADENTER_SIMULATED:
    dialogcurses._ENTER_KEYS.add(curses.PADENTER)

FAILURES = []
ENTER_KEYS = (("'\\n'", ord('\n')), ("'\\r'", ord('\r')), ("KEY_ENTER", curses.KEY_ENTER),
              ("PADENTER" + (" (simulated)" if PADENTER_SIMULATED else ""), curses.PADENTER))


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


class FakeWindow:
    """Stands for a curses window: getch() returns the queued keys, then -1."""

    def __init__(self, keys=()):
        self.keys = list(keys)
        self.keypad_on = False

    def nodelay(self, _flag):
        pass

    def keypad(self, flag):
        self.keypad_on = bool(flag)

    def getch(self):
        return self.keys.pop(0) if self.keys else -1


class FakeScreen:
    def __init__(self, size):
        self.size = size

    def getmaxyx(self):
        return self.size

    def clear(self):
        pass

    def refresh(self):
        pass


class FakeUI:
    def __init__(self):
        self._stdscr = FakeScreen((24, 80))


class Deaf(YWidget):
    """Focusable widget that records the keys it gets and handles none."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.seen = []
        self._focused = True
        self._can_focus = True

    def widgetClass(self):
        return "Deaf"

    def _handle_key(self, key):
        self.seen.append(key)
        return False


def make_dialog(keys=()):
    """An open dialog reading *keys*, with drawing replaced by a counter."""
    dlg = YDialogCurses()
    dlg._is_open = True
    # open() normally starts the event queue; this fake open must too, or
    # every queued input is rejected and waitForEvent only ever times out.
    dlg._open_event_queue()
    dlg._backend_widget = FakeWindow(keys)
    dlg.draws = 0

    def draw():
        dlg.draws += 1
    dlg._draw_dialog = draw
    return dlg


def focus(dlg, widget):
    widget._focused = True
    dlg._focused_widget = widget


def is_activation(ev, widget):
    return isinstance(ev, YWidgetEvent) and ev.widget() is widget and ev.reason() == YEventReason.Activated


def test_enter_keys():
    failure_count = len(FAILURES)
    for name, key in ENTER_KEYS:
        # focused push button
        dlg = make_dialog([key])
        button = YPushButtonCurses(dlg, "OK")
        focus(dlg, button)
        seen = []
        handle = button._handle_key

        def spy(k, handle=handle, seen=seen):
            seen.append(k)
            return handle(k)
        button._handle_key = spy
        ev = dlg.waitForEvent(500)
        check(f"{name}: activates the focused button", is_activation(ev, button), type(ev).__name__)
        check(f"{name}: widget receives '\\n'", seen == [ord('\n')], seen)
        dlg.destroy()

        # default button, focus on a widget that ignores Enter
        dlg = make_dialog([key])
        default = YPushButtonCurses(dlg, "Apply")
        dlg._default_button = default
        deaf = Deaf()
        focus(dlg, deaf)
        ev = dlg.waitForEvent(500)
        check(f"{name}: activates the default button", is_activation(ev, default), type(ev).__name__)
        check(f"{name}: unhandled by the focused widget first", deaf.seen == [ord('\n')], deaf.seen)
        dlg.destroy()
    assert not FAILURES[failure_count:], "\n".join(FAILURES[failure_count:])


def run_resize(platform, burst):
    """Send *burst* KEY_RESIZE on *platform*; return what happened."""
    ui = YUI._instance
    ui._stdscr.size = (24, 80)
    new_size = (30, 100)
    calls = {"resize_term": [], "resizeterm": [], "newwin": []}
    windows = []

    def fake_resize_term(lines, cols):
        calls["resize_term"].append((lines, cols))
        ui._stdscr.size = new_size       # PDCurses: the new size shows up only now

    def fake_resizeterm(lines, cols):
        calls["resizeterm"].append((lines, cols))

    def fake_newwin(*args):
        calls["newwin"].append(args)
        # Enter typed after the resize, read from the re-created window
        win = FakeWindow([ord('\r')])
        windows.append(win)
        return win

    if platform != "win32":
        ui._stdscr.size = new_size       # ncurses: SIGWINCH handling already updated it

    missing = object()
    saved = {n: getattr(curses, n, missing) for n in ("resize_term", "resizeterm", "newwin")}
    saved_sys = dialogcurses.sys
    curses.resize_term, curses.resizeterm, curses.newwin = fake_resize_term, fake_resizeterm, fake_newwin
    dialogcurses.sys = types.SimpleNamespace(platform=platform)
    try:
        dlg = make_dialog([curses.KEY_RESIZE] * burst)
        first_window = dlg._backend_widget
        button = YPushButtonCurses(dlg, "OK")
        deaf = Deaf()
        focus(dlg, deaf)
        ev1 = dlg.waitForEvent(120)      # shorter than the 150 ms debounce
        pending = dlg._resize_pending_until > 0 and dlg._backend_widget is first_window
        draws_before = dlg.draws
        deaf._focused = False
        focus(dlg, button)
        ev2 = dlg.waitForEvent(1500)
        result = dict(calls=calls, ev1=ev1, ev2=ev2, pending=pending, deaf=deaf.seen, button=button,
                      open_after_resize=dlg.isOpen(), window=dlg._backend_widget, windows=windows,
                      size=dlg._last_term_size, redrawn=dlg.draws > draws_before)
        dlg.destroy()
        return result
    finally:
        dialogcurses.sys = saved_sys
        for n, value in saved.items():
            if value is missing:
                delattr(curses, n)
            else:
                setattr(curses, n, value)


def test_resize():
    previous_instance = YUI._instance
    YUI._instance = FakeUI()
    failure_count = len(FAILURES)
    try:
        for platform, label in (("linux", "ncurses"), ("win32", "PDCurses")):
            real = sys.platform.startswith(platform)
            for burst in (1, 3):
                tag = f"{label}{'' if real else ' (simulated)'}, {burst} KEY_RESIZE"
                r = run_resize(platform, burst)
                check(f"{tag}: not delivered to the focused widget", r["deaf"] == [], r["deaf"])
                check(f"{tag}: waitForEvent keeps running (timeout, dialog open)",
                      isinstance(r["ev1"], YTimeoutEvent) and r["open_after_resize"], type(r["ev1"]).__name__)
                check(f"{tag}: debounced, window kept during the burst", r["pending"])
                check(f"{tag}: window re-created once at the new size",
                      r["calls"]["newwin"] == [(30, 100, 0, 0)] and r["window"] is r["windows"][0],
                      r["calls"]["newwin"])
                check(f"{tag}: terminal size recorded", r["size"] == (30, 100), r["size"])
                check(f"{tag}: keypad mode on the new window", r["window"].keypad_on)
                check(f"{tag}: redrawn", r["redrawn"])
                if platform == "win32":
                    check(f"{tag}: resize_term(0, 0) for each resize, before the size is read",
                          r["calls"]["resize_term"] == [(0, 0)] * burst, r["calls"]["resize_term"])
                else:
                    check(f"{tag}: resize_term not called", r["calls"]["resize_term"] == [],
                          r["calls"]["resize_term"])
                check(f"{tag}: Enter ('\\r') still activates afterwards",
                      is_activation(r["ev2"], r["button"]), type(r["ev2"]).__name__)
    finally:
        YUI._instance = previous_instance
    assert not FAILURES[failure_count:], "\n".join(FAILURES[failure_count:])


def main():
    YUI._instance = FakeUI()
    test_enter_keys()
    test_resize()

    if FAILURES:
        print(f"\n{len(FAILURES)} check(s) failed")
        return 1
    print("\nall checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
