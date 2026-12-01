#!/usr/bin/env python3

"""Headless checks of the per-dialog event queue, wakeUp() and pollEvent().

For each backend:

1. input made while the application is busy is returned by the next wait;
2. two events in one loop pass come back in order, then a timeout;
3. an event firing with the timeout is never replaced by it;
4. a queued event is returned at once;
5. with no input, waitForEvent(200) times out;
6. a close request made while busy comes back as CancelEvent;
7. a programmatic selection queues nothing;
8. on overflow the newest _MAX_PENDING events stay, with one warning;
9. destroy() empties the queue;
10. events from a widget disabled meanwhile are dropped;
11. events from a widget removed meanwhile are dropped;
12. wakeUp() from a thread ends the wait; wakes coalesce;
13. pollEvent() never blocks.

Qt runs offscreen, GTK only with a display, web headless, ncurses on a
pseudo terminal.  Each backend runs in its own process.
Run directly: python3 tests/test_event_queue.py (exit 0 = pass).
"""

import logging
import os
import subprocess
import sys
import threading
import time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
BACKENDS = ("qt", "gtk", "web", "ncurses")
SKIP = 77

FAILURES = []
LINES = []


def out(line):
    LINES.append(line)


def check(name, cond, detail=""):
    out(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


class Driver:
    """Simulates user input the way each toolkit delivers it."""

    def __init__(self, backend):
        self.backend = backend
        if backend == "qt":
            from PySide6 import QtCore
            self._QtCore = QtCore
        elif backend == "gtk":
            from gi.repository import GLib
            self._GLib = GLib

    def later(self, fn, ms=0):
        """Run fn from the toolkit loop after ms (web: a server-like thread)."""
        if self.backend == "qt":
            self._QtCore.QTimer.singleShot(ms, fn)
        elif self.backend == "gtk":
            def cb():
                fn()
                return False
            if ms:
                self._GLib.timeout_add(ms, cb)
            else:
                self._GLib.idle_add(cb)
        elif self.backend == "web" and ms:
            threading.Timer(ms / 1000.0, fn).start()
        else:
            fn()

    def click(self, dlg, button):
        if self.backend == "qt":
            button._backend_widget.click()
        elif self.backend == "gtk":
            button._backend_widget.emit("clicked")
        elif self.backend == "web":
            dlg._handle_ws_message({"type": "event", "widget_id": button.id(),
                                    "reason": "Activated", "data": {}})
        else:
            inject(dlg, yui.YWidgetEvent(button, yui.YEventReason.Activated))

    def close(self, dlg):
        if self.backend == "qt":
            dlg._qwidget.close()
        elif self.backend == "gtk":
            dlg._window.close()
        elif self.backend == "web":
            dlg._handle_ws_message({"type": "close"})
        else:
            dlg._post_event(yui.YCancelEvent())


def inject(dlg, event):
    """Post an event as the toolkit does while dispatching user input."""
    with dlg._dispatching():
        dlg._post_event(event)


def is_widget_event(ev, widget):
    return ev.eventType() == yui.YEventType.WidgetEvent and ev.widget() is widget


def etype(ev):
    return ev.eventType() if ev is not None else None


def make_dialog(factory, buttons=2):
    dlg = factory.createMainDialog()
    vbox = factory.createVBox(dlg)
    btns = [factory.createPushButton(vbox, f"Button {i}") for i in range(buttons)]
    dlg.open()
    return dlg, vbox, btns


def drain(dlg):
    """Let show/layout settle and drop whatever the opening produced."""
    dlg.waitForEvent(50)
    while dlg.pollEvent() is not None:
        pass


class WarningCounter(logging.Handler):
    def __init__(self):
        super().__init__(logging.WARNING)
        self.count = 0

    def emit(self, record):
        self.count += 1


def run_checks(backend):
    factory = YUI_ui().widgetFactory()
    drv = Driver(backend)
    TO = yui.YEventType.TimeoutEvent

    if backend == "ncurses":
        # the last dialog going away shuts ncurses down: keep one around
        anchor = factory.createMainDialog()  # noqa: F841

    # 1. busy gap
    dlg, _vbox, (b0, _b1) = make_dialog(factory)
    drain(dlg)
    drv.later(lambda: drv.click(dlg, b0))
    time.sleep(0.2)                              # application busy
    ev = dlg.waitForEvent(300)
    check("busy gap: click returned", is_widget_event(ev, b0), etype(ev))
    dlg.destroy()

    if backend in ("qt", "gtk"):
        # the reproduction from the bug report
        dlg = factory.createMainDialog()
        tree = factory.createTree(factory.createVBox(dlg), "Folders")
        tree.setNotify(True)
        tree.addItem(yui.YTreeItem("INBOX"))
        tree.addItem(yui.YTreeItem("Sent"))
        dlg.open()
        drain(dlg)
        if backend == "qt":
            qtree = tree._tree_widget
            drv.later(lambda: qtree.setCurrentItem(qtree.topLevelItem(1)))
        else:
            listbox = tree._listbox
            drv.later(lambda: listbox.select_row(listbox.get_row_at_index(1)))
        time.sleep(0.2)
        ev = dlg.waitForEvent(300)
        check("busy gap: tree selection returned",
              ev.eventType() == yui.YEventType.WidgetEvent
              and tree.selectedItem().label() == "Sent", etype(ev))
        dlg.destroy()

    # 2. two in one pass
    dlg, _vbox, (b0, b1) = make_dialog(factory)
    drain(dlg)
    drv.later(lambda: drv.click(dlg, b0))
    drv.later(lambda: drv.click(dlg, b1))
    e1, e2, e3 = dlg.waitForEvent(500), dlg.waitForEvent(500), dlg.waitForEvent(200)
    check("two in one pass: first", is_widget_event(e1, b0), etype(e1))
    check("two in one pass: second", is_widget_event(e2, b1), etype(e2))
    check("two in one pass: then timeout", e3.eventType() == TO, etype(e3))
    dlg.destroy()

    # 3. timer race
    dlg, _vbox, (b0, _b1) = make_dialog(factory)
    drain(dlg)
    drv.later(lambda: drv.click(dlg, b0), 200)
    e1 = dlg.waitForEvent(200)
    e2 = dlg.waitForEvent(500) if not is_widget_event(e1, b0) else None
    check("timer race: click not replaced by timeout",
          is_widget_event(e1, b0) or is_widget_event(e2, b0), (etype(e1), etype(e2)))
    dlg.destroy()

    # 4. immediate return
    dlg, _vbox, (b0, _b1) = make_dialog(factory)
    drain(dlg)
    inject(dlg, yui.YWidgetEvent(b0, yui.YEventReason.Activated))
    t0 = time.monotonic()
    ev = dlg.waitForEvent(5000)
    dt = time.monotonic() - t0
    check("immediate return: queued event", is_widget_event(ev, b0), etype(ev))
    check("immediate return: under 100 ms", dt < 0.1, f"{dt:.3f}s")

    # 5. plain timeout
    t0 = time.monotonic()
    ev = dlg.waitForEvent(200)
    dt = time.monotonic() - t0
    check("plain timeout: TimeoutEvent", ev.eventType() == TO, etype(ev))
    check("plain timeout: 150-1000 ms", 0.15 <= dt <= 1.0, f"{dt:.3f}s")
    dlg.destroy()

    # 6. cancel while busy
    dlg, _vbox, _btns = make_dialog(factory)
    drain(dlg)
    drv.later(lambda: drv.close(dlg))
    time.sleep(0.1)
    ev = dlg.waitForEvent(500)
    check("cancel while busy: CancelEvent",
          ev.eventType() == yui.YEventType.CancelEvent, etype(ev))
    dlg.destroy()

    # 7. programmatic selection, and other changes made from code
    dlg = factory.createMainDialog()
    vbox = factory.createVBox(dlg)
    tree = factory.createTree(vbox, "Folders")
    items = [yui.YTreeItem("INBOX"), yui.YTreeItem("Sent")]
    for it in items:
        tree.addItem(it)
    box = factory.createSelectionBox(vbox, "Box")
    box_items = [yui.YItem("a"), yui.YItem("b")]
    for it in box_items:
        box.addItem(it)
    intfield = factory.createIntField(vbox, "Int", 0, 10, 1)
    checkbox = factory.createCheckBox(vbox, "Check", False)
    for w in (tree, box, intfield, checkbox):
        w.setNotify(True)
    dlg.open()
    drain(dlg)
    tree.selectItem(items[1])
    ev = dlg.waitForEvent(200)
    check("programmatic selection: nothing queued", ev.eventType() == TO, etype(ev))
    box.selectItem(box_items[1])
    intfield.setValue(5)
    checkbox.setValue(True)
    ev = dlg.waitForEvent(200)
    check("programmatic changes: nothing queued", ev.eventType() == TO,
          (etype(ev), ev.widget() and ev.widget().widgetClass()))
    dlg.destroy()

    # 8. overflow
    dlg, _vbox, _btns = make_dialog(factory)
    drain(dlg)
    counter = WarningCounter()
    qlog = logging.getLogger("manatools.aui.yui_common")
    qlog.addHandler(counter)
    total = dlg._MAX_PENDING + 10
    for i in range(total):
        inject(dlg, yui.YMenuEvent(item=None, id=i))
    qlog.removeHandler(counter)
    ids = []
    while True:
        ev = dlg.pollEvent()
        if ev is None:
            break
        ids.append(ev.id() if ev.eventType() == yui.YEventType.MenuEvent else ev)
    check("overflow: newest kept in order", ids == list(range(10, total)),
          f"{len(ids)} events, first {ids[:3]}")
    check("overflow: one warning", counter.count == 1, counter.count)

    # 9. destroy clears
    dlg._post_event(yui.YCancelEvent())
    dlg.destroy()
    check("destroy clears: queue empty", not dlg._has_pending_events())
    dlg, _vbox, _btns = make_dialog(factory)
    check("destroy clears: new dialog starts empty", not dlg._has_pending_events())
    dlg.destroy()

    # 10. disabled widget
    dlg, _vbox, (b0, _b1) = make_dialog(factory)
    drain(dlg)
    inject(dlg, yui.YWidgetEvent(b0, yui.YEventReason.Activated))
    b0.setEnabled(False)
    ev = dlg.waitForEvent(200)
    check("disabled widget: event dropped", ev.eventType() == TO, etype(ev))
    dlg.destroy()

    # 11. removed widget
    dlg = factory.createMainDialog()
    vbox = factory.createVBox(dlg)
    rp = factory.createReplacePoint(vbox)
    inner = factory.createPushButton(rp, "Inner")
    factory.createPushButton(vbox, "Outer")
    dlg.open()
    drain(dlg)
    inject(dlg, yui.YWidgetEvent(inner, yui.YEventReason.Activated))
    rp.deleteChildren()
    factory.createPushButton(rp, "Replaced")
    rp.showChild()
    ev = dlg.waitForEvent(200)
    check("removed widget: event dropped", ev.eventType() == TO, etype(ev))
    dlg.destroy()

    # 12. wake from a thread
    dlg, _vbox, _btns = make_dialog(factory)
    drain(dlg)
    threading.Timer(0.05, dlg.wakeUp).start()
    t0 = time.monotonic()
    ev = dlg.waitForEvent(5000)
    dt = time.monotonic() - t0
    check("wakeUp: TimeoutEvent", ev.eventType() == TO, etype(ev))
    check("wakeUp: under 500 ms", dt < 0.5, f"{dt:.3f}s")
    workers = [threading.Thread(target=dlg.wakeUp) for _ in range(10)]
    for w in workers:
        w.start()
    for w in workers:
        w.join()
    t0 = time.monotonic()
    e1 = dlg.waitForEvent(5000)
    d1 = time.monotonic() - t0
    t0 = time.monotonic()
    e2 = dlg.waitForEvent(200)
    d2 = time.monotonic() - t0
    check("wakeUp: ten wakes give one timeout", e1.eventType() == TO and d1 < 0.5,
          (etype(e1), f"{d1:.3f}s"))
    check("wakeUp: then a normal wait", e2.eventType() == TO and d2 >= 0.15,
          (etype(e2), f"{d2:.3f}s"))
    dlg.destroy()
    try:
        dlg.wakeUp()
        raised = None
    except Exception as e:  # pragma: no cover - reported as failure
        raised = e
    check("wakeUp: destroyed dialog does not raise", raised is None, raised)
    check("wakeUp: destroyed dialog queues nothing", not dlg._has_pending_events())

    # 13. pollEvent
    dlg, _vbox, (b0, _b1) = make_dialog(factory)
    drain(dlg)
    t0 = time.monotonic()
    ev = dlg.pollEvent()
    dt = time.monotonic() - t0
    check("pollEvent: None when idle", ev is None, etype(ev))
    check("pollEvent: under 50 ms", dt < 0.05, f"{dt:.3f}s")
    inject(dlg, yui.YWidgetEvent(b0, yui.YEventReason.Activated))
    ev = dlg.pollEvent()
    check("pollEvent: returns queued event", ev is not None and is_widget_event(ev, b0),
          etype(ev))
    dlg.destroy()


def child(backend, result_path):
    try:
        run_checks(backend)
    except Exception as e:
        import traceback
        out("FAIL exception: " + "".join(traceback.format_exception(e)))
        FAILURES.append("exception")
    if backend == "ncurses":
        try:
            YUI.ui().shutdown()
        except Exception:
            pass
    with open(result_path, "w") as f:
        f.write("\n".join(LINES) + "\n")
    return 1 if FAILURES else 0


def skip_reason(backend):
    if backend == "gtk" and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return "no display"
    probe = {"qt": "import PySide6", "gtk": "import gi; gi.require_version('Gtk', '4.0'); "
             "from gi.repository import Gtk"}.get(backend)
    if probe and subprocess.run([sys.executable, "-c", probe],
                                capture_output=True).returncode != 0:
        return "toolkit not installed"
    return None


def run_backend(backend, result_path):
    """Run this script for one backend; ncurses gets a pseudo terminal."""
    env = dict(os.environ, MUI_BACKEND=backend, QT_QPA_PLATFORM="offscreen")
    cmd = [sys.executable, os.path.abspath(__file__), "--child", backend, result_path]
    if backend != "ncurses":
        return subprocess.run(cmd, env=env, timeout=180).returncode
    try:
        import pty
        master, slave = pty.openpty()
    except Exception:
        return SKIP
    env["TERM"] = env.get("TERM") or "xterm"
    proc = subprocess.Popen(cmd, env=env, stdin=slave, stdout=slave, stderr=slave)
    os.close(slave)
    # keep the terminal drained so the child never blocks on output
    def pump():
        try:
            while os.read(master, 4096):
                pass
        except OSError:
            pass
    threading.Thread(target=pump, daemon=True).start()
    try:
        return proc.wait(timeout=180)
    finally:
        os.close(master)


def main():
    import tempfile
    failed = False
    for backend in BACKENDS:
        reason = skip_reason(backend)
        if reason:
            print(f"SKIP {backend}: {reason}")
            continue
        with tempfile.TemporaryDirectory() as tmp:
            result_path = os.path.join(tmp, "result.txt")
            rc = run_backend(backend, result_path)
            lines = []
            if os.path.exists(result_path):
                with open(result_path) as f:
                    lines = f.read().splitlines()
        if rc == SKIP:
            print(f"SKIP {backend}: no pseudo terminal")
            continue
        print(f"== {backend}")
        for line in lines:
            print("   " + line)
        if rc != 0 or not lines:
            print(f"FAIL {backend}: exit code {rc}")
            failed = True
    print("FAILED" if failed else "PASSED")
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--child":
        sys.path.insert(0, ROOT)
        from manatools.aui.yui import YUI, YUI_ui  # noqa: E402
        import manatools.aui.yui_common as yui  # noqa: E402
        sys.exit(child(sys.argv[2], sys.argv[3]))
    sys.exit(main())
