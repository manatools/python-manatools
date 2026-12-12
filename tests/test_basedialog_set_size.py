#!/usr/bin/env python3

"""Tests for BaseDialog setSize() adaptation and backend dispatch."""

import manatools.ui.basedialog as basedialog


class _FakeApp:
    def __init__(self):
        self._title = "orig-title"
        self._icon = "orig-icon"

    def applicationTitle(self):
        return self._title

    def setApplicationTitle(self, value):
        self._title = value

    def applicationIcon(self):
        return self._icon

    def setApplicationIcon(self, value):
        self._icon = value


class _CancelEvent:
    def eventType(self):
        return basedialog.yui.YEventType.CancelEvent


class _FakeDialog:
    def __init__(self):
        self._events = [_CancelEvent()]
        self._width = 320
        self._height = 200
        self.set_size_calls = []
        self.destroy_called = False

    def waitForEvent(self, _timeout):
        if self._events:
            return self._events.pop(0)
        return None

    def width(self):
        return self._width

    def height(self):
        return self._height

    def setSize(self, width, height):
        self.set_size_calls.append((width, height))
        self._width = width
        self._height = height

    def destroy(self):
        self.destroy_called = True


class _TestDialog(basedialog.BaseDialog):
    def __init__(self, fake_dialog, **kwargs):
        super().__init__("size-test", **kwargs)
        self._fake_dialog = fake_dialog

    def _setupUI(self):
        self.dialog = self._fake_dialog
        if self._requestedSize is not None and hasattr(self.dialog, "setSize"):
            self.dialog.setSize(self._requestedSize[0], self._requestedSize[1])


def test_base_dialog_set_size_before_run_is_applied():
    fake_app = _FakeApp()
    fake_dialog = _FakeDialog()
    original_yui = basedialog.yui.YUI

    class _FakeYUI:
        @staticmethod
        def app():
            return fake_app

    try:
        basedialog.yui.YUI = _FakeYUI
        dialog = _TestDialog(fake_dialog, minWidth=320, minHeight=200)
        dialog.setSize(640, 480)
        dialog.run()
        assert fake_dialog.set_size_calls[0] == (640, 480)
        assert dialog.width() == 640
        assert dialog.height() == 480
    finally:
        basedialog.yui.YUI = original_yui


def test_base_dialog_set_size_after_setup_is_applied_immediately():
    dialog = _TestDialog(_FakeDialog(), minWidth=320, minHeight=200)
    dialog._setupUI()
    dialog.setSize(800, 600)
    assert dialog.dialog.set_size_calls[-1] == (800, 600)
    assert dialog.width() == 800
    assert dialog.height() == 600


def test_base_dialog_set_size_invalid_values_are_ignored():
    dialog = _TestDialog(_FakeDialog(), minWidth=320, minHeight=200)
    initial = (dialog.width(), dialog.height())
    for invalid in [(0, 100), (-1, 200), (None, 200), ("100", 200), (100, "200"), (100.5, 200), (True, 200), (100, 100001)]:
        dialog.setSize(invalid[0], invalid[1])
    assert dialog.width() == initial[0]
    assert dialog.height() == initial[1]
    assert dialog._requestedSize is None
