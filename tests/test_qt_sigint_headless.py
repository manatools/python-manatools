#!/usr/bin/env python3

"""Headless check of Ctrl-C (SIGINT) handling in YDialogQt.waitForEvent().

waitForEvent() wakes its Qt event loop on SIGINT through a socket pair
registered with signal.set_wakeup_fd() and watched by a QSocketNotifier
(sockets, because Windows accepts nothing else for either).  Over several
dialog create/open/wait/destroy cycles this checks that:
- while waiting, the notifier is armed and the wakeup fd is the socket
  pair's write end (not the plain signal-handler fallback);
- a SIGINT during waitForEvent() returns one YCancelEvent promptly;
- several SIGINTs in a burst still give a single YCancelEvent, and the next
  waitForEvent() is not woken by stale bytes (it times out normally);
- after every waitForEvent() the socket pair and the notifier are released,
  the wakeup fd and the SIGINT handler are restored;
- no file descriptors leak across cycles (Linux, /proc/self/fd);
- once no dialog waits, SIGINT raises KeyboardInterrupt again.

Runs on Linux and Windows (QT_QPA_PLATFORM=offscreen).
Run directly: python3 tests/test_qt_sigint_headless.py (exit 0 = pass).
"""

import os
import signal
import sys
import time

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["MUI_BACKEND"] = "qt"

from PySide6 import QtCore  # noqa: E402

from manatools.aui.yui import YUI_ui  # noqa: E402
from manatools.aui.yui_common import YCancelEvent, YTimeoutEvent  # noqa: E402

CYCLES = 5
FAILURES = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def open_fds():
    try:
        return len(os.listdir("/proc/self/fd"))
    except OSError:            # not Linux
        return None


def when_waiting(dlg, action):
    """Run *action* once dlg.waitForEvent() has its event loop running (the
    first show of a window can take a while before it gets there)."""
    def poll():
        loop = dlg._qt_event_loop
        if loop is not None and loop.isRunning():
            action()
        else:
            QtCore.QTimer.singleShot(5, poll)
    QtCore.QTimer.singleShot(5, poll)


def ctrl_c(times=1):
    for _ in range(times):
        signal.raise_signal(signal.SIGINT)


def wakeup_fd():
    """Current wakeup fd (set_wakeup_fd returns the previous one)."""
    fd = signal.set_wakeup_fd(-1)
    signal.set_wakeup_fd(fd)
    return fd


def check_released(tag, dlg, handler):
    check(f"{tag}: socket pair and notifier released",
          dlg._sigint_r is None and dlg._sigint_w is None and dlg._sigint_notifier is None)
    check(f"{tag}: wakeup fd restored", wakeup_fd() == -1, wakeup_fd())
    check(f"{tag}: SIGINT handler restored", signal.getsignal(signal.SIGINT) is handler,
          signal.getsignal(signal.SIGINT))


def cycle(factory, n, handler):
    dlg = factory.createMainDialog()
    box = factory.createVBox(dlg)
    factory.createLabel(box, f"cycle {n}")
    dlg.open()

    probe = {}

    def look_then_ctrl_c():
        w = dlg._sigint_w
        probe["armed"] = (dlg._sigint_notifier is not None and w is not None
                          and wakeup_fd() == w.fileno())
        ctrl_c()
    when_waiting(dlg, look_then_ctrl_c)
    t0 = time.monotonic()
    ev = dlg.waitForEvent(5000)
    took = time.monotonic() - t0
    check(f"cycle {n}: Ctrl-C returns YCancelEvent", isinstance(ev, YCancelEvent), type(ev).__name__)
    check(f"cycle {n}: promptly", took < 2.0, f"{took:.2f}s")
    check(f"cycle {n}: woken through the socket pair and notifier", probe.get("armed") is True, probe)
    check_released(f"cycle {n} (single)", dlg, handler)

    when_waiting(dlg, lambda: ctrl_c(times=3))
    ev = dlg.waitForEvent(5000)
    check(f"cycle {n}: burst of 3 gives YCancelEvent", isinstance(ev, YCancelEvent), type(ev).__name__)
    ev = dlg.waitForEvent(200)
    check(f"cycle {n}: next wait times out (no stale wakeup)", isinstance(ev, YTimeoutEvent),
          type(ev).__name__)
    check_released(f"cycle {n} (burst)", dlg, handler)

    dlg.destroy()


def main():
    handler = signal.getsignal(signal.SIGINT)
    factory = YUI_ui().widgetFactory()

    fds = []
    for n in range(1, CYCLES + 1):
        cycle(factory, n, handler)
        fds.append(open_fds())

    if fds[0] is not None:
        # The first cycle may open lazily created Qt descriptors; count from the second.
        check("no file descriptors leak across cycles", fds[1] == fds[-1], fds)
    else:
        print("skip file descriptor count (no /proc/self/fd)")

    try:
        signal.raise_signal(signal.SIGINT)
        time.sleep(0.05)
        interrupted = False
    except KeyboardInterrupt:
        interrupted = True
    check("outside waitForEvent: SIGINT raises KeyboardInterrupt", interrupted)

    if FAILURES:
        print(f"\n{len(FAILURES)} check(s) failed")
        return 1
    print("\nall checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
