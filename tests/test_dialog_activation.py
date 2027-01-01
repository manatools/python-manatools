"""Backend-independent dialog activation API tests."""

import importlib
from types import SimpleNamespace

import pytest


BACKENDS = [
    ("qt", "manatools.aui.yui_qt", "YDialogQt"),
    ("gtk", "manatools.aui.yui_gtk", "YDialogGtk"),
    ("curses", "manatools.aui.yui_curses", "YDialogCurses"),
    ("web", "manatools.aui.backends.web.dialogweb", "YDialogWeb"),
]


def _dialog_class(module_name, class_name, backend):
    try:
        module = importlib.import_module(module_name)
    except Exception as exc:
        pytest.skip(f"{backend} backend unavailable: {exc}")
    return getattr(module, class_name)


@pytest.mark.parametrize(
    "backend,module_name,class_name",
    BACKENDS,
    ids=[backend[0] for backend in BACKENDS],
)
def test_open_dialog_activation_uses_backend_api(
    backend, module_name, class_name, monkeypatch
):
    dialog_class = _dialog_class(module_name, class_name, backend)
    dialog = object.__new__(dialog_class)
    dialog._is_open = True
    activation_calls = []

    if backend == "qt":
        from PySide6.QtCore import Qt
        dialog._qwidget = SimpleNamespace(
            isMinimized=lambda: True,
            windowState=lambda: Qt.WindowState.WindowMinimized,
            setWindowState=lambda state: activation_calls.append(("restore", state)),
            raise_=lambda: activation_calls.append("raise"),
            activateWindow=lambda: activation_calls.append("activate"),
        )
        expected_calls = [("restore", Qt.WindowState.WindowNoState), "raise", "activate"]
    elif backend == "gtk":
        dialog._window = SimpleNamespace(
            present=lambda: activation_calls.append("present")
        )
        expected_calls = ["present"]
    elif backend == "web":
        dialog._id = "activation-test"
        dialog._broadcast = lambda message: activation_calls.append(message)
        expected_calls = [{
            "type": "activate",
            "dialog_id": "activation-test",
        }]
    else:
        dialog._focused_widget = None
        dialog._default_button = None
        dialog._needs_redraw = False
        dialog._find_focusable_widgets = lambda: []
        monkeypatch.setattr(dialog_class, "_open_dialogs", [dialog])
        monkeypatch.setattr(dialog_class, "_current_dialog", None)
        expected_calls = []

    assert dialog.activate() is True
    if backend == "curses":
        assert dialog_class._current_dialog is dialog
        assert dialog._needs_redraw is True
    else:
        assert activation_calls == expected_calls


@pytest.mark.parametrize(
    "backend,module_name,class_name",
    BACKENDS,
    ids=[backend[0] for backend in BACKENDS],
)
def test_closed_dialog_activation_returns_false(
    backend, module_name, class_name
):
    dialog_class = _dialog_class(module_name, class_name, backend)
    dialog = object.__new__(dialog_class)
    dialog._is_open = False

    assert dialog.activate() is False


def test_base_dialog_activation_delegates_to_backend():
    try:
        from manatools.ui.basedialog import BaseDialog
    except Exception as exc:
        pytest.skip(f"BaseDialog dependencies unavailable: {exc}")

    dialog = object.__new__(BaseDialog)
    dialog.dialog = SimpleNamespace(activate=lambda: True)
    assert dialog.activate() is True

    dialog.dialog = None
    assert dialog.activate() is False
