#!/usr/bin/env python3

"""Unit tests for YDialog width()/height() accessors across backends."""

import importlib

import pytest


def _load_backend(module_name, factory_name, dialog_name, skip_reason, dialog_module_name=None):
    try:
        module = importlib.import_module(module_name)
    except Exception as exc:
        pytest.skip(f"{skip_reason}: {exc}")
    if dialog_module_name:
        try:
            dialog_module = importlib.import_module(dialog_module_name)
        except Exception as exc:
            pytest.skip(f"{skip_reason}: {exc}")
        return getattr(module, factory_name), getattr(dialog_module, dialog_name)
    return getattr(module, factory_name), getattr(module, dialog_name)


@pytest.mark.parametrize(
    "backend,module_name,factory_name,dialog_name,skip_reason,dialog_module_name",
    [
        ("qt", "manatools.aui.yui_qt", "YWidgetFactoryQt", "YDialogQt", "Qt backend unavailable", None),
        ("gtk", "manatools.aui.yui_gtk", "YWidgetFactoryGtk", "YDialogGtk", "GTK backend unavailable", None),
        ("curses", "manatools.aui.yui_curses", "YWidgetFactoryCurses", "YDialogCurses", "ncurses backend unavailable", None),
        ("web", "manatools.aui.yui_web", "YWidgetFactoryWeb", "YDialogWeb", "Web backend unavailable", "manatools.aui.backends.web.dialogweb"),
    ],
)
def test_dialog_size_accessors_are_positive_and_usable_for_create_min_size(
    backend, module_name, factory_name, dialog_name, skip_reason, dialog_module_name
):
    factory_cls, dialog_cls = _load_backend(
        module_name, factory_name, dialog_name, skip_reason, dialog_module_name=dialog_module_name
    )
    dialog = dialog_cls()
    try:
        assert hasattr(dialog, "width"), f"{backend} dialog has no width() accessor"
        assert hasattr(dialog, "height"), f"{backend} dialog has no height() accessor"

        width = dialog.width()
        height = dialog.height()

        assert isinstance(width, int), f"{backend} width() must return int"
        assert isinstance(height, int), f"{backend} height() must return int"
        assert width > 0, f"{backend} width() must be > 0"
        assert height > 0, f"{backend} height() must be > 0"

        factory = factory_cls()
        min_size = factory.createMinSize(dialog, width, height)
        assert min_size is not None, f"{backend} createMinSize() must accept dialog dimensions"
    finally:
        if backend == "curses":
            open_dialogs = getattr(dialog_cls, "_open_dialogs", [])
            if dialog in open_dialogs:
                open_dialogs.remove(dialog)
        else:
            try:
                dialog.destroy(doThrow=False)
            except Exception:
                pass


def test_curses_dialog_size_fallback_maps_character_grid_to_pixels():
    _factory_cls, dialog_cls = _load_backend(
        "manatools.aui.yui_curses",
        "YWidgetFactoryCurses",
        "YDialogCurses",
        "ncurses backend unavailable",
    )
    dialog = dialog_cls()
    try:
        class _FakeWindow:
            @staticmethod
            def getmaxyx():
                return (31, 97)

        dialog._backend_widget = _FakeWindow()
        assert dialog.width() == 97 * dialog_cls._CELL_WIDTH_PX
        assert dialog.height() == 31 * dialog_cls._CELL_HEIGHT_PX
    finally:
        open_dialogs = getattr(dialog_cls, "_open_dialogs", [])
        if dialog in open_dialogs:
            open_dialogs.remove(dialog)


def test_web_dialog_size_uses_reported_viewport_when_available():
    _factory_cls, dialog_cls = _load_backend(
        "manatools.aui.yui_web",
        "YWidgetFactoryWeb",
        "YDialogWeb",
        "Web backend unavailable",
        dialog_module_name="manatools.aui.backends.web.dialogweb",
    )
    dialog = dialog_cls()
    try:
        dialog._handle_ws_message(
            {"type": "viewport", "data": {"width": 1280, "height": 720}}
        )
        assert dialog.width() == 1280
        assert dialog.height() == 720
    finally:
        try:
            dialog.destroy(doThrow=False)
        except Exception:
            pass


def test_gtk_dialog_size_is_kept_after_window_close():
    """The last window size is still readable once the user closed the window."""
    _factory_cls, dialog_cls = _load_backend(
        "manatools.aui.yui_gtk",
        "YWidgetFactoryGtk",
        "YDialogGtk",
        "GTK backend unavailable",
    )

    class _FakeWindow:
        @staticmethod
        def get_width():
            return 1200

        @staticmethod
        def get_height():
            return 800

        @staticmethod
        def get_default_size():
            return (1200, 800)

        @staticmethod
        def destroy():
            pass

    dialog = dialog_cls()
    try:
        dialog._window = _FakeWindow()
        dialog._on_delete_event()
        assert dialog._window is None
        assert (dialog.width(), dialog.height()) == (1200, 800)
    finally:
        if dialog in dialog_cls._open_dialogs:
            dialog.destroy(doThrow=False)
