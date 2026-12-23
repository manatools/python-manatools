#!/usr/bin/env python3

"""Headless check of the YColorScheme API on every importable backend.

Per backend application class (skipped with a message when the toolkit is
missing): default colorScheme() is System, setColorScheme() rejects strings
with TypeError, a Dark round-trip works and effectiveColorScheme() never
returns System.  The web backend is also exercised end to end: a dialog is
booted with MUI_BACKEND=web, GET / carries the requested scheme as
data-bs-theme, setColorScheme() broadcasts a set_theme message, and a
synthetic theme_resolved report over POST /event drives
effectiveColorScheme() while the request is System.

No display and no browser needed.  Run directly:
    python3 tests/test_color_scheme.py
(exit 0 = pass).
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
# must be set before any QApplication is created
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from manatools.aui.yui_common import YColorScheme  # noqa: E402

FAILURES = []
SKIPPED = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def skip(name, reason):
    print(f"SKIP {name}  ({reason})")
    SKIPPED.append(name)


def api_round_trip(tag, app):
    """The backend-agnostic contract every YApplication must honour."""
    check(f"{tag}: default is System", app.colorScheme() is YColorScheme.System,
          app.colorScheme())
    try:
        app.setColorScheme("dark")
        check(f"{tag}: string raises TypeError", False, "no exception")
    except TypeError:
        check(f"{tag}: string raises TypeError", True)
    check(f"{tag}: string left state untouched",
          app.colorScheme() is YColorScheme.System, app.colorScheme())
    app.setColorScheme(YColorScheme.Dark)
    check(f"{tag}: Dark round-trip", app.colorScheme() is YColorScheme.Dark,
          app.colorScheme())
    check(f"{tag}: effective of Dark is Dark",
          app.effectiveColorScheme() is YColorScheme.Dark,
          app.effectiveColorScheme())
    app.setColorScheme(YColorScheme.System)
    check(f"{tag}: back to System", app.colorScheme() is YColorScheme.System,
          app.colorScheme())
    check(f"{tag}: effective never System",
          app.effectiveColorScheme() in (YColorScheme.Light, YColorScheme.Dark),
          app.effectiveColorScheme())


# -- enum ---------------------------------------------------------------------

def check_enum():
    check("enum: three members",
          {m.value for m in YColorScheme} == {"system", "light", "dark"},
          list(YColorScheme))
    check("enum: round-trip by value",
          YColorScheme("dark") is YColorScheme.Dark)


# -- Qt -----------------------------------------------------------------------

def check_qt():
    try:
        from PySide6 import QtWidgets
        from manatools.aui.yui_qt import YApplicationQt
    except Exception as exc:
        skip("qt", f"Qt backend unavailable: {exc}")
        return
    # Before any QApplication exists, setColorScheme must store the request
    # and must not crash (it can only log that it has nothing to apply to).
    if QtWidgets.QApplication.instance() is None:
        app = YApplicationQt()
        try:
            app.setColorScheme(YColorScheme.Dark)
            check("qt: set without QApplication does not crash",
                  app.colorScheme() is YColorScheme.Dark, app.colorScheme())
        except Exception as exc:
            check("qt: set without QApplication does not crash", False, exc)
    else:
        skip("qt: set without QApplication", "a QApplication already exists")
    # With an (offscreen) QApplication the full contract must hold.  The
    # offscreen platform may ignore QStyleHints.setColorScheme, so only the
    # AUI-level state is asserted, never the toolkit-resolved value.
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    api_round_trip("qt", YApplicationQt())


# -- GTK ----------------------------------------------------------------------

def check_gtk():
    try:
        from manatools.aui.yui_gtk import YApplicationGtk
    except Exception as exc:
        skip("gtk", f"GTK backend unavailable: {exc}")
        return
    # Headless: Gtk.Settings.get_default() is None without a display and the
    # implementation must cope (request stored, effective best-effort).
    api_round_trip("gtk", YApplicationGtk())


# -- ncurses ------------------------------------------------------------------

def check_curses():
    try:
        from manatools.aui.yui_curses import YApplicationCurses
    except Exception as exc:
        skip("ncurses", f"NCurses backend unavailable: {exc}")
        return
    # Constructible without initscr: no terminal setup happens here.
    app = YApplicationCurses()
    api_round_trip("ncurses", app)
    # Documented best-effort: until the restyle lands, System resolves Dark.
    check("ncurses: System resolves to Dark (documented)",
          app.effectiveColorScheme() is YColorScheme.Dark,
          app.effectiveColorScheme())


# -- web: plain application object --------------------------------------------

def check_web_app():
    try:
        from manatools.aui.yui_web import YApplicationWeb
    except Exception as exc:
        skip("web", f"Web backend unavailable: {exc}")
        return
    app = YApplicationWeb()
    api_round_trip("web", app)
    check("web: System without a browser report resolves Light",
          app.effectiveColorScheme() is YColorScheme.Light,
          app.effectiveColorScheme())


# -- web: end to end against the real server ----------------------------------

def get(url):
    with urllib.request.urlopen(url, timeout=5) as r:
        return r.read().decode("utf-8", "replace")


def post_event(base, payload, origin):
    req = urllib.request.Request(
        base + "/event", data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Origin": origin},
        method="POST")
    with urllib.request.urlopen(req, timeout=5) as r:
        return r.status


def theme_report(base, scheme, origin):
    return post_event(base, {"type": "event", "widget_id": "",
                             "reason": "theme_resolved",
                             "data": {"scheme": scheme}}, origin)


def check_web_server():
    os.environ["MUI_BACKEND"] = "web"
    from manatools.aui.yui import YUI, YUI_ui
    YUI._instance = None
    YUI._backend = None
    if YUI.backend().value != "web":
        skip("web server", f"backend is {YUI.backend().value}, expected web")
        return

    ui = YUI_ui()
    f = ui.widgetFactory()
    app = ui.application()
    dlg = f.createMainDialog()
    vbox = f.createVBox(dlg)
    f.createLabel(vbox, "color scheme check")
    f.createPushButton(vbox, "&OK")
    dlg.open()  # non-blocking: starts the process-wide server

    deadline = time.time() + 8
    while time.time() < deadline:
        if getattr(getattr(dlg, "_server", None), "port", 0):
            break
        time.sleep(0.1)
    port = getattr(getattr(dlg, "_server", None), "port", 0)
    if not port:
        check("web server: boots", False, "no port after 8s")
        return
    base = f"http://127.0.0.1:{port}"
    origin = f"http://127.0.0.1:{port}"

    try:
        check("web page: System renders data-bs-theme=auto",
              'data-bs-theme="auto"' in get(base + "/"))

        # record what setColorScheme pushes to connected browsers
        server = dlg._server
        sent = []
        orig_broadcast = server.broadcast
        server.broadcast = lambda msg: (sent.append(msg), orig_broadcast(msg))
        try:
            app.setColorScheme(YColorScheme.Dark)
            check("web page: Dark renders data-bs-theme=dark",
                  'data-bs-theme="dark"' in get(base + "/"))
            check("web push: set_theme dark broadcast",
                  {"type": "set_theme", "scheme": "dark"} in sent, sent)
            app.setColorScheme(YColorScheme.Light)
            check("web page: Light renders data-bs-theme=light",
                  'data-bs-theme="light"' in get(base + "/"))
            app.setColorScheme(YColorScheme.System)
            check("web page: back to System renders auto",
                  'data-bs-theme="auto"' in get(base + "/"))
            check("web push: set_theme system broadcast",
                  {"type": "set_theme", "scheme": "system"} in sent, sent)
        finally:
            server.broadcast = orig_broadcast

        # browser report: System resolves to what the browser said
        status = theme_report(base, "dark", origin)
        check("web report: POST accepted from localhost origin",
              status in (200, 204), f"status={status}")
        check("web report: System + dark report resolves Dark",
              app.effectiveColorScheme() is YColorScheme.Dark,
              app.effectiveColorScheme())
        theme_report(base, "light", origin)
        check("web report: light report resolves Light",
              app.effectiveColorScheme() is YColorScheme.Light,
              app.effectiveColorScheme())

        # whitelist: junk schemes are ignored
        theme_report(base, "hotdog", origin)
        check("web report: junk scheme ignored",
              app.effectiveColorScheme() is YColorScheme.Light,
              app.effectiveColorScheme())

        # a forced scheme always wins over an earlier report
        app.setColorScheme(YColorScheme.Dark)
        check("web report: forced Dark shadows the light report",
              app.effectiveColorScheme() is YColorScheme.Dark,
              app.effectiveColorScheme())
        app.setColorScheme(YColorScheme.System)

        # security: the new reason goes through the same origin check
        try:
            theme_report(base, "dark", "http://evil.example.com")
            check("web report: foreign origin rejected", False,
                  "unexpectedly accepted")
        except urllib.error.HTTPError as e:
            check("web report: foreign origin rejected", e.code == 403,
                  f"HTTP {e.code}")
        check("web report: foreign report did not change state",
              app.effectiveColorScheme() is YColorScheme.Light,
              app.effectiveColorScheme())
    finally:
        dlg.destroy()


def main():
    check_enum()
    check_qt()
    check_gtk()
    check_curses()
    check_web_app()
    check_web_server()

    if SKIPPED:
        print("skipped: " + ", ".join(SKIPPED))
    print("FAILED: " + ", ".join(FAILURES) if FAILURES else "all passed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
