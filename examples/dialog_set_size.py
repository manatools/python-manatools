#!/usr/bin/env python3
# vim: set fileencoding=utf-8 :
# vim: set et ts=4 sw=4:

"""
Demo dialog for YDialog setSize through BaseDialog.

The dialog has a minimum size of 320x200, starts at 640x480, and lets the user
request a new size with two integer input fields.
"""

import logging
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import manatools.ui.basedialog as basedialog


LOG = logging.getLogger("manatools.examples.dialog_set_size")


def _configure_logging():
    """Configure console and file logging for the demo."""
    LOG.setLevel(logging.DEBUG)
    if not LOG.handlers:
        formatter = logging.Formatter("%(asctime)s %(name)s %(levelname)s: %(message)s")
        stream_handler = logging.StreamHandler()
        stream_handler.setLevel(logging.DEBUG)
        stream_handler.setFormatter(formatter)
        LOG.addHandler(stream_handler)

        log_path = os.path.join(os.getcwd(), "dialog_set_size.log")
        file_handler = logging.FileHandler(log_path, mode="w")
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)
        LOG.addHandler(file_handler)
        LOG.debug("Logging to %s", log_path)


class DialogSetSizeDemo(basedialog.BaseDialog):
    """Interactive demo for BaseDialog.setSize()."""

    def __init__(self):
        super().__init__(
            "Dialog setSize Demo",
            "",
            basedialog.DialogType.MAIN,
            minWidth=320,
            minHeight=200,
        )
        self.setSize(640, 480)
        LOG.debug("Initial requested size set to 640x480")

    def UIlayout(self, layout):
        """Build the UI widgets."""
        controls = self.factory.createHBox(layout)
        self.width_input = self.factory.createIntField(controls, "Width", 1, 100000, 640)
        self.height_input = self.factory.createIntField(controls, "Height", 1, 100000, 480)

        buttons = self.factory.createHBox(layout)
        self.factory.createHStretch(buttons)
        self.set_button = self.factory.createPushButton(buttons, "&Set size")
        self.exit_button = self.factory.createPushButton(buttons, "E&xit")

        self.eventManager.addWidgetEvent(self.set_button, self.on_set_size)
        self.eventManager.addWidgetEvent(self.exit_button, self.on_exit)
        self.eventManager.addCancelEvent(self.on_cancel)

        LOG.debug("UI initialized, current size cache: %dx%d", self.width(), self.height())

    def on_set_size(self):
        """Apply the requested size from inputs."""
        requested_w = self.width_input.value()
        requested_h = self.height_input.value()
        LOG.debug(
            "Set button pressed: requested size=%sx%s, current size=%dx%d",
            requested_w,
            requested_h,
            self.width(),
            self.height(),
        )
        self.setSize(requested_w, requested_h)
        LOG.debug("Size after setSize: %dx%d", self.width(), self.height())

    def on_exit(self):
        """Exit the dialog loop."""
        LOG.debug("Exit button pressed")
        self.ExitLoop()

    def on_cancel(self):
        """Handle Cancel event (Escape/window close)."""
        LOG.debug("Cancel event received")


if __name__ == "__main__":
    _configure_logging()

    if len(sys.argv) > 1:
        os.environ["MUI_BACKEND"] = sys.argv[1]
        LOG.debug("Forced backend via CLI argument: %s", sys.argv[1])

    demo = DialogSetSizeDemo()
    LOG.debug("Startup size before run: %dx%d", demo.width(), demo.height())
    demo.run()
    LOG.debug("Dialog closed, final size: %dx%d", demo.width(), demo.height())
