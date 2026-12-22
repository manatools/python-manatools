"""Tests for backend screen-size reporting."""

import importlib
import logging
from types import SimpleNamespace

import pytest


def _load_backend(module_name, class_name, skip_reason):
    try:
        module = importlib.import_module(module_name)
    except Exception as exc:
        pytest.skip(f"{skip_reason}: {exc}")
    return module, getattr(module, class_name)

def test_backend_name_returns_active_backend_value(monkeypatch):
    module, _backend_class = _load_backend(
        "manatools.aui.yui", "YUI", "YUI backend API unavailable")
    monkeypatch.setattr(
        module.YUI, "backend",
        classmethod(lambda cls: module.Backend.GTK))

    assert module.YUI.backend_name() == "gtk"


def test_qt_screen_size_uses_available_primary_geometry():
    _module, backend_class = _load_backend(
        "manatools.aui.yui_qt", "YUIQt", "Qt backend unavailable")
    geometry = SimpleNamespace(width=lambda: 1920, height=lambda: 1080)
    screen = SimpleNamespace(availableGeometry=lambda: geometry)
    backend = backend_class.__new__(backend_class)
    backend._qapp = SimpleNamespace(primaryScreen=lambda: screen)

    assert backend.screenSize() == (1920, 1080)


def test_qt_screen_size_returns_none_without_primary_screen():
    _module, backend_class = _load_backend(
        "manatools.aui.yui_qt", "YUIQt", "Qt backend unavailable")
    backend = backend_class.__new__(backend_class)
    backend._qapp = SimpleNamespace(primaryScreen=lambda: None)

    assert backend.screenSize() is None


def test_gtk_screen_size_uses_first_monitor_geometry(monkeypatch):
    module, backend_class = _load_backend(
        "manatools.aui.yui_gtk", "YUIGtk", "GTK backend unavailable")
    monitor = SimpleNamespace(
        get_geometry=lambda: SimpleNamespace(width=1600, height=900))
    monitors = SimpleNamespace(
        get_n_items=lambda: 1,
        get_item=lambda index: monitor,
    )
    display = SimpleNamespace(get_monitors=lambda: monitors)
    monkeypatch.setattr(
        module, "Gdk",
        SimpleNamespace(Display=SimpleNamespace(get_default=lambda: display)))
    backend = backend_class.__new__(backend_class)

    assert backend.screenSize() == (1600, 900)

def test_gtk_screen_size_returns_none_without_a_display(monkeypatch):
    module, backend_class = _load_backend(
        "manatools.aui.yui_gtk", "YUIGtk", "GTK backend unavailable")
    monkeypatch.setattr(
        module, "Gdk",
        SimpleNamespace(Display=SimpleNamespace(get_default=lambda: None)))
    backend = backend_class.__new__(backend_class)

    assert backend.screenSize() is None


def test_curses_screen_size_returns_live_columns_then_rows():
    module, backend_class = _load_backend(
        "manatools.aui.yui_curses", "YUICurses", "NCurses backend unavailable")
    backend = backend_class.__new__(backend_class)
    dimensions = [24, 80]
    backend._stdscr = SimpleNamespace(getmaxyx=lambda: tuple(dimensions))
    cell_width = module.YDialogCurses._CELL_WIDTH_PX
    cell_height = module.YDialogCurses._CELL_HEIGHT_PX

    assert backend.screenSize() == (80 * cell_width, 24 * cell_height)

    dimensions[:] = [40, 120]
    assert backend.screenSize() == (120 * cell_width, 40 * cell_height)


def test_curses_screen_size_warns_when_not_initialized(caplog):
    _module, backend_class = _load_backend(
        "manatools.aui.yui_curses", "YUICurses", "NCurses backend unavailable")
    backend = backend_class.__new__(backend_class)

    with caplog.at_level(logging.WARNING):
        assert backend.screenSize() is None

    assert "screen is not initialized" in caplog.text


def test_curses_screen_size_warns_when_curses_cannot_read_dimensions(caplog):
    module, backend_class = _load_backend(
        "manatools.aui.yui_curses", "YUICurses", "NCurses backend unavailable")
    backend = backend_class.__new__(backend_class)

    def fail_getmaxyx():
        raise module.curses.error("not initialized")

    backend._stdscr = SimpleNamespace(getmaxyx=fail_getmaxyx)
    with caplog.at_level(logging.WARNING):
        assert backend.screenSize() is None

    assert "Unable to read ncurses terminal size" in caplog.text


@pytest.mark.parametrize(
    "module_name,class_name,skip_reason",
    [("manatools.aui.yui_web", "YUIWeb", "Web backend unavailable")],
)
def test_non_desktop_backends_report_no_screen_size(
    module_name, class_name, skip_reason
):
    _module, backend_class = _load_backend(module_name, class_name, skip_reason)

    assert backend_class.__new__(backend_class).screenSize() is None
