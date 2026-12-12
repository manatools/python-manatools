#!/usr/bin/env python3

"""Safety and robustness tests for BaseDialog width()/height() handling."""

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


class _TimeoutEvent:
    def eventType(self):
        return basedialog.yui.YEventType.TimeoutEvent


class _CancelEvent:
    def eventType(self):
        return basedialog.yui.YEventType.CancelEvent


class _FakeDialog:
    def __init__(self, events, widths, heights):
        self._events = list(events)
        self._widths = list(widths)
        self._heights = list(heights)
        self.destroy_called = False

    def waitForEvent(self, _timeout):
        if self._events:
            return self._events.pop(0)
        return None

    def width(self):
        if not self._widths:
            return 320
        value = self._widths.pop(0)
        if isinstance(value, Exception):
            raise value
        return value

    def height(self):
        if not self._heights:
            return 200
        value = self._heights.pop(0)
        if isinstance(value, Exception):
            raise value
        return value

    def destroy(self):
        self.destroy_called = True


class _TestDialog(basedialog.BaseDialog):
    def __init__(self, fake_dialog, **kwargs):
        super().__init__("size-test", **kwargs)
        self._fake_dialog = fake_dialog

    def _setupUI(self):
        self.dialog = self._fake_dialog


def test_width_height_are_always_positive_even_with_invalid_constructor_values():
    dlg = basedialog.BaseDialog("x", minWidth="bad", minHeight=None)
    assert dlg.width() == 1
    assert dlg.height() == 1


def test_width_height_use_min_size_when_available():
    dlg = basedialog.BaseDialog("x", minWidth="640", minHeight=480)
    assert dlg.width() == 640
    assert dlg.height() == 480


def test_run_survives_invalid_backend_sizes_and_restores_state():
    fake_app = _FakeApp()
    original_yui = basedialog.yui.YUI

    class _FakeYUI:
        @staticmethod
        def app():
            return fake_app

    try:
        basedialog.yui.YUI = _FakeYUI
        fake_dialog = _FakeDialog(
            events=[_TimeoutEvent(), _CancelEvent()],
            widths=[RuntimeError("boom"), -20, 512],
            heights=["NaN", 0, 256],
        )
        dlg = _TestDialog(fake_dialog, icon="new-icon", minWidth=400, minHeight=300)
        dlg.run()
        assert dlg.running is False
        assert dlg.width() > 0
        assert dlg.height() > 0
        assert dlg.width() == 400
        assert dlg.height() == 300
        assert dlg.dialog is None
        assert fake_dialog.destroy_called is True
        assert fake_app.applicationTitle() == "orig-title"
        assert fake_app.applicationIcon() == "orig-icon"
    finally:
        basedialog.yui.YUI = original_yui
