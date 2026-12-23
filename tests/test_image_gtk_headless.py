#!/usr/bin/env python3

"""Automated check of YImage on the GTK backend.

Needs a GDK display but no interaction; a headless one works:

    gtk4-broadwayd :5 &
    GDK_BACKEND=broadway BROADWAY_DISPLAY=:5 python3 tests/test_image_gtk_headless.py

Rendering is asynchronous, and under Broadway a state change needs several
frames to reach the texture: every post-update check polls (wait_painted)
instead of waiting a fixed time, so the test passes on Broadway and X11.

Shows the image in a 300x100 window, renders the window to a texture and
looks at what is painted:
- natural size by default; a stretchable axis fills the area and deforms;
  setAutoScale() fits the area, aspect ratio preserved, scaling up too;
- setZeroSize() drops the preferred size in that dimension;
- a theme icon is shown at 48 px;
- setImage() swaps the image; a missing file, an unknown icon name, a file
  that is no image and the empty name all clear the widget (no "missing
  image" placeholder).

Exit code 0 = pass.
"""

import os
import sys
import time

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.dirname(__file__))

import gi  # noqa: E402
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk, Gdk, Graphene  # noqa: E402

from _image_fixtures import Fixtures, check_rejects, is_test_colour  # noqa: E402
from manatools.aui.yui_common import YUIDimension  # noqa: E402
from manatools.aui.backends.gtk.imagegtk import YImageGtk  # noqa: E402

FAILURES = []
WINDOWS = []
H, V = YUIDimension.YD_HORIZ, YUIDimension.YD_VERT


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def iterate(seconds=0.3):
    ctx = GLib.MainContext.default()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.01)


def painted(win):
    """Size of the area covered by the test image, in widget units, or None."""
    w, h = win.get_width(), win.get_height()
    snap = Gtk.Snapshot()
    Gtk.WidgetPaintable.new(win).snapshot(snap, w, h)
    node = snap.to_node()
    if node is None:
        return None
    tex = win.get_renderer().render_texture(node, Graphene.Rect().init(0, 0, w, h))
    scale = tex.get_width() / max(1, w)
    dl = Gdk.TextureDownloader.new(tex)
    dl.set_format(Gdk.MemoryFormat.R8G8B8A8)
    data, stride = dl.download_bytes()
    data = data.get_data()
    xs, ys = [], []
    for y in range(tex.get_height()):
        base = y * stride
        for x in range(tex.get_width()):
            o = base + 4 * x
            if is_test_colour((data[o], data[o + 1], data[o + 2])):
                xs.append(x)
                ys.append(y)
    if not xs:
        return None
    return (round((max(xs) - min(xs) + 1) / scale), round((max(ys) - min(ys) + 1) / scale))


def wait_painted(win, expected, timeout=5.0):
    """Iterate the main loop until painted(win) == *expected*; return the last value.

    Rendering is asynchronous: under Broadway (and on a loaded X11) a state
    change takes several frames to reach the texture, so a single fixed wait
    is flaky.  Polling keeps the checks deterministic on every GDK backend.
    """
    end = time.monotonic() + timeout
    value = painted(win)
    while value != expected and time.monotonic() < end:
        iterate(0.1)
        value = painted(win)
    return value


def host(image, size=(300, 100)):
    image._create_backend_widget()
    picture = image.get_backend_widget()
    win = Gtk.Window()
    win.set_decorated(False)
    win.set_default_size(*size)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    box.append(picture)
    win.set_child(box)
    win.present()
    # wait for the window to be mapped and laid out
    end = time.monotonic() + 5
    while win.get_width() <= 0 and time.monotonic() < end:
        iterate(0.05)
    iterate()
    WINDOWS.append(win)
    return win, picture


def make(fx, name=None, stretch=(), auto=False, zero=()):
    image = YImageGtk(None, fx.wide if name is None else name)
    for dim in stretch:
        image.setStretchable(dim, True)
    if auto:
        image.setAutoScale(True)
    for dim in zero:
        image.setZeroSize(dim, True)
    win, picture = host(image)
    return image, win, picture


def size(picture):
    return picture.get_width(), picture.get_height()


def main():
    if not Gtk.init_check():
        print("no GDK display: skipped")
        return 0
    fx = Fixtures()

    _, win, pic = make(fx)
    check("default: natural size", painted(win) == (40, 20) and size(pic) == (40, 20), (painted(win), size(pic)))
    _, win, pic = make(fx, stretch=(H, V))
    check("stretch both: fills and deforms", painted(win) == (300, 100), painted(win))
    _, win, pic = make(fx, stretch=(H,))
    check("stretch horiz: width only", painted(win) == (300, 20), (painted(win), size(pic)))
    _, win, pic = make(fx, stretch=(V,))
    check("stretch vert: height only", painted(win) == (40, 100), (painted(win), size(pic)))
    image, win, pic = make(fx, auto=True)
    check("autoscale: scales up, aspect kept", painted(win) == (200, 100), painted(win))
    image.setAutoScale(False)
    check("autoscale off: natural size again", wait_painted(win, (40, 20)) == (40, 20), painted(win))

    image, win, pic = make(fx, zero=(H, V))
    check("zero size: no preferred size", size(pic) == (0, 0) and painted(win) is None, (size(pic), painted(win)))
    check("zero size: getters", image.hasZeroSize(H) and image.hasZeroSize(V))
    image.setZeroSize(H, False)
    image.setZeroSize(V, False)
    check("zero size off: natural size back", wait_painted(win, (40, 20)) == (40, 20), (painted(win), size(pic)))
    _, win, pic = make(fx, stretch=(H, V), zero=(H, V))
    check("zero size + stretch: fills the area", painted(win) == (300, 100), painted(win))

    theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
    if theme.has_icon("folder"):
        _, win, pic = make(fx, name="folder")
        check("theme icon: shown at 48 px", pic.get_paintable() is not None and size(pic) == (48, 48), size(pic))
    else:
        print("skip theme icon: no 'folder' icon in the theme")

    image, win, pic = make(fx)
    image.setImage(fx.tall)
    check("setImage: other file", wait_painted(win, (10, 30)) == (10, 30)
          and image.imageFileName() == fx.tall, painted(win))
    for label, name in (("missing file", fx.missing), ("empty name", ""),
                        ("unknown icon name", "mana-no-such-icon"), ("corrupt file", fx.corrupt)):
        image.setImage(fx.tall)
        iterate(0.15)
        image.setImage(name)
        iterate(0.15)
        check(f"setImage: {label} clears", pic.get_paintable() is None and wait_painted(win, None) is None
              and image.imageFileName() == name, (pic.get_paintable(), painted(win)))
    image.setImage(fx.wide)
    check("setImage: shows again after a failure", wait_painted(win, (40, 20)) == (40, 20), painted(win))

    for label, name in (("missing file", fx.missing), ("corrupt file", fx.corrupt), ("empty name", "")):
        _, win, pic = make(fx, name=name)
        check(f"construction: {label} shows nothing", pic.get_paintable() is None)

    late = YImageGtk(None, fx.wide)
    late.setImage(fx.tall)
    win, pic = host(late)
    check("setImage before the widget exists", painted(win) == (10, 30), painted(win))

    # -- invalid input is rejected, not stored ---------------------------------
    image, _, _ = make(fx)
    check_rejects(check, image, fx)

    for win in WINDOWS:
        win.destroy()
    iterate(0.1)

    if FAILURES:
        print(f"\n{len(FAILURES)} FAILED: {FAILURES}")
        return 1
    print("\nall passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
