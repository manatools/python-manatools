#!/usr/bin/env python3

"""Headless check of YImage on the web backend.

Renders the widget without a server or a browser and inspects the markup:
image sources (data URI for a file, /icon/<name> for a theme icon, nothing
for a name that cannot be loaded), the scaling class for each combination of
setStretchable() and setAutoScale(), zero size, fallBackName as alternative
text, escaping, and which element each setter asks the dialog to update.

Exit code 0 = pass.
"""

import os
import re
import sys

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.dirname(__file__))

from _image_fixtures import Fixtures, check_rejects, write_png  # noqa: E402
from manatools.aui.yui_common import YUIDimension  # noqa: E402
from manatools.aui.backends.web import imageweb  # noqa: E402
from manatools.aui.backends.web.imageweb import YImageWeb  # noqa: E402
from manatools.aui.backends.web.vboxweb import YVBoxWeb  # noqa: E402

FAILURES = []
H, V = YUIDimension.YD_HORIZ, YUIDimension.YD_VERT
MODES = ("mana-yimage-fit", "mana-yimage-fill", "mana-yimage-fill-w", "mana-yimage-fill-h", "mana-yimage-icon")


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def img_classes(html):
    m = re.search(r'<img class="([^"]*)"', html)
    return m.group(1).split() if m else None


def mode(html):
    classes = img_classes(html) or []
    return [c for c in classes if c in MODES]


class _Dialog:
    """Records the widgets a setter schedules for an update."""

    def __init__(self):
        self.scheduled = []

    def isOpen(self):
        return True

    def _schedule_update(self, widget):
        self.scheduled.append(widget)


def main():
    fx = Fixtures()

    # -- sources -------------------------------------------------------------
    html = YImageWeb(None, fx.wide).render()
    check("file: inlined as a data URI", 'src="data:image/png;base64,' in html, html[:160])
    check("file: natural size, no scaling class", mode(html) == [], img_classes(html))
    html = YImageWeb(None, "dialog-warning").render()
    check("theme icon: served by /icon/", 'src="/icon/dialog-warning"' in html, html)
    check("theme icon: fixed size class", mode(html) == ["mana-yimage-icon"], img_classes(html))
    check("theme icon: extension stripped", 'src="/icon/logo"' in YImageWeb(None, "logo.png").render())
    for label, name in (("missing file", fx.missing), ("empty name", ""),
                        ("unsafe name", '"><script>alert(1)</script>')):
        html = YImageWeb(None, name).render()
        check(f"{label}: no <img>", "<img" not in html and "<script" not in html and html.endswith("></div>"), html)
    check("no inline handlers", "onerror" not in YImageWeb(None, fx.wide).render())

    # -- fallBackName is text, never an image ----------------------------------
    html = YImageWeb(None, fx.wide, "My <logo> \"x\"").render()
    check("fallBackName: alternative text, escaped",
          'alt="My &lt;logo&gt; &quot;x&quot;"' in html, html[-80:])
    html = YImageWeb(None, fx.missing, "folder").render()
    check("fallBackName: not used as an image", "<img" not in html, html)
    check("no fallBackName: empty alt", 'alt=""' in YImageWeb(None, fx.wide).render())

    # -- scaling modes ---------------------------------------------------------
    def scaled(name, stretch=(), auto=False):
        image = YImageWeb(None, name)
        for dim in stretch:
            image.setStretchable(dim, True)
        image.setAutoScale(auto)
        return mode(image.render())

    for name, label in ((fx.wide, "file"), ("folder", "theme icon")):
        check(f"{label}: stretch both fills", scaled(name, (H, V)) == ["mana-yimage-fill"])
        check(f"{label}: stretch horiz", scaled(name, (H,)) == ["mana-yimage-fill-w"])
        check(f"{label}: stretch vert", scaled(name, (V,)) == ["mana-yimage-fill-h"])
        check(f"{label}: autoscale fits", scaled(name, (), True) == ["mana-yimage-fit"])
        check(f"{label}: autoscale wins over stretch", scaled(name, (H, V), True) == ["mana-yimage-fit"])

    # -- zero size ---------------------------------------------------------------
    image = YImageWeb(None, fx.wide)
    image.setZeroSize(H, True)
    html = image.render()
    check("zero width: box style", "min-width: 0" in html and "width: 0" in html and "overflow: hidden" in html
          and "min-height" not in html, html[:200])
    check("zero width: getters", image.hasZeroSize(H) and not image.hasZeroSize(V))
    check("zero width: image class", "mana-yimage-zero-w" in img_classes(html), img_classes(html))
    image.setZeroSize(H, False)
    check("zero size off", "width: 0" not in image.render())

    # -- updates -------------------------------------------------------------------
    image = YImageWeb(None, fx.wide)
    target, html, action = image.render_update()
    check("update: only the <img> is replaced", action == "html" and target == f"#{image.id()}"
          and html.startswith("<img") and "<div" not in html, (target, action, html[:40]))
    image.setImage(fx.missing)
    check("update: missing image empties the box", image.render_update()[1] == "")
    check("imageFileName follows setImage", image.imageFileName() == fx.missing)

    dlg = _Dialog()
    box = YVBoxWeb(None)
    box.findDialog = lambda: dlg
    child = YImageWeb(box, fx.wide)
    child.findDialog = lambda: dlg
    dlg.scheduled.clear()
    child.setImage(fx.tall)
    child.setAutoScale(True)
    check("setImage/setAutoScale update the image", dlg.scheduled == [child, child], dlg.scheduled)
    for label, call in (("setStretchable", lambda: child.setStretchable(V, True)),
                        ("setZeroSize", lambda: child.setZeroSize(H, True)),
                        ("setVisible", lambda: child.setVisible(False))):
        dlg.scheduled.clear()
        call()
        check(f"{label} re-renders the parent box", dlg.scheduled == [box], dlg.scheduled)
    check("hidden in render", "display: none" in child.render(), child.render()[:160])

    orphan = YImageWeb(None, fx.wide)
    orphan.findDialog = lambda: dlg
    dlg.scheduled.clear()
    orphan.setVisible(False)
    target, html, action = orphan.render_update()
    check("no parent: the element itself is replaced", dlg.scheduled == [orphan] and action == "replace"
          and html.startswith("<div"), (dlg.scheduled, action))
    check("... once", orphan.render_update()[2] == "html")

    # -- invalid input is rejected, not stored ---------------------------------
    check_rejects(check, YImageWeb(None, fx.wide), fx)

    # -- a file too large to inline is not shown -------------------------------
    big = os.path.join(fx.dir, "big.png")
    write_png(big, 64, 64)
    image = YImageWeb(None, big)
    check("large file: inlined below the cap", "<img" in image.render())
    saved, imageweb.MAX_INLINE_IMAGE_BYTES = imageweb.MAX_INLINE_IMAGE_BYTES, 16
    try:
        image = YImageWeb(None, big)
        check("large file: dropped above the cap", "<img" not in image.render(), image.render())
        # The cap must hold on the read too: a file that grows past it after
        # the stat() is still dropped.
        real_stat = imageweb.os.stat
        imageweb.os.stat = lambda f, *a, **kw: os.stat_result(
            real_stat(f, *a, **kw)[:6] + (10,) + real_stat(f, *a, **kw)[7:])
        try:
            image = YImageWeb(None, big)
            check("large file: cap enforced on the read", "<img" not in image.render(), image.render())
        finally:
            imageweb.os.stat = real_stat
    finally:
        imageweb.MAX_INLINE_IMAGE_BYTES = saved

    # -- the data URI is encoded once per file state ---------------------------
    image = YImageWeb(None, fx.wide)
    first = image.render()
    encodes = []
    real_encode = imageweb.base64.b64encode
    imageweb.base64.b64encode = lambda data: (encodes.append(len(data)), real_encode(data))[1]
    try:
        again = image.render()
        check("data URI encoded once, then cached", not encodes and again == first, encodes)
        os.utime(fx.wide, (0, 0))           # same path, new mtime
        image.render()
        check("cache keyed on the file, not the path", len(encodes) == 1, encodes)

        # A replacement with the same path, size and mtime is a new inode:
        # the cache must re-encode it.
        encodes.clear()
        st = os.stat(fx.wide)
        swap = fx.wide + ".swap"
        with open(fx.wide, "rb") as fh:
            data = fh.read()
        with open(swap, "wb") as fh:
            fh.write(data[:-3] + bytes(3))   # same size, other bytes
        os.utime(swap, ns=(st.st_atime_ns, st.st_mtime_ns))
        os.replace(swap, fx.wide)
        replaced = image.render()
        check("cache misses a same-size same-mtime replacement",
              len(encodes) == 1 and replaced != again, encodes)
    finally:
        imageweb.base64.b64encode = real_encode

    if FAILURES:
        print(f"\n{len(FAILURES)} FAILED: {FAILURES}")
        return 1
    print("\nall passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
