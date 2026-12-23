#!/usr/bin/env python3

"""Color scheme demo: switch between System, Light and Dark at runtime.

Pick a scheme in the combo box: the application re-skins live on the
selection change (where the backend can) and the label shows what the
scheme resolved to.  On the web backend, System follows the browser
preference and the resolved value is reported back by the page.

Run with a backend name or MUI_BACKEND:
    python3 examples/colorscheme.py web|qt|gtk|ncurses
"""

import os
import sys

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


def test_colorscheme(backend_name=None):
    if backend_name:
        print(f"Setting backend to: {backend_name}")
        os.environ['MUI_BACKEND'] = backend_name
    else:
        print("Using auto-detection")
    try:
        from manatools.aui.yui import YUI, YUI_ui, YColorScheme
        import manatools.aui.yui_common as yui

        backend = YUI.backend()
        print(f"Using backend: {backend.value}")

        ui = YUI_ui()
        factory = ui.widgetFactory()
        app = ui.application()
        app.setApplicationTitle(f"Color scheme {backend.value} demo")
        dialog = factory.createMainDialog()

        vbox = factory.createVBox(dialog)
        factory.createHeading(vbox, "Color scheme")
        factory.createLabel(vbox, f"Backend: {backend.value}")

        schemes = [YColorScheme.System, YColorScheme.Light, YColorScheme.Dark]
        combo = factory.createComboBox(vbox, "Scheme:")
        for scheme in schemes:
            combo.addItem(yui.YItem(scheme.name, scheme is app.colorScheme()))
        combo.setNotify(True)

        status = factory.createLabel(
            vbox, f"Current: {app.colorScheme().name} "
                  f"(effective: {app.effectiveColorScheme().name})")
        status.setStretchable(yui.YUIDimension.YD_HORIZ, True)

        quit_btn = factory.createPushButton(vbox, "&Quit")

        def update_status():
            status.setText(f"Current: {app.colorScheme().name} "
                           f"(effective: {app.effectiveColorScheme().name})")

        dialog.open()
        while True:
            ev = dialog.waitForEvent()
            if ev.eventType() == yui.YEventType.CancelEvent:
                break
            if ev.eventType() != yui.YEventType.WidgetEvent:
                continue
            w = ev.widget()
            if w is quit_btn:
                break
            if w is combo:
                chosen = YColorScheme[combo.value()]
                if chosen is not app.colorScheme():
                    app.setColorScheme(chosen)
                    update_status()
                    print(f"Applied: {chosen.name} -> "
                          f"effective {app.effectiveColorScheme().name}")

        print(f"Final scheme: {app.colorScheme().name} "
              f"(effective: {app.effectiveColorScheme().name})")
        dialog.destroy()

    except Exception as e:
        print(f"Error in color scheme demo with backend {backend_name}: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        test_colorscheme(sys.argv[1])
    else:
        test_colorscheme()
