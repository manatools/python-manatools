"""Web backend Image implementation."""
import os
import re
import base64
import mimetypes
import logging
from ...yui_common import (YWidget, YUIDimension, check_bool, check_dimension,
                           check_image_name, looks_like_file_path)
from .commonweb import widget_attrs, escape_attr, schedule_update_if_open

logger = logging.getLogger("manatools.aui.web.YImageWeb")

# Matches bare XDG icon names (no path separators, no extension required).
_ICON_NAME_RE = re.compile(r'^[a-zA-Z0-9_\-]+$')

# A file is inlined in the page as a data URI, so its bytes are carried by
# every render and by every update pushed to every connected page (base64
# costs a third more).  Past this size the image is dropped, as the sanitizer
# does with inline mail images: the page stays usable instead of stalling.
MAX_INLINE_IMAGE_BYTES = 8 * 1024 * 1024


class YImageWeb(YWidget):
    """Image display widget."""

    def __init__(self, parent=None, imageFileName: str = "", fallBackName=None):
        super().__init__(parent)
        self._image_file = check_image_name(imageFileName)
        self._fallback_name = fallBackName
        self._auto_scale = False
        self._zero_size = {YUIDimension.YD_HORIZ: False, YUIDimension.YD_VERT: False}
        # True when the next update must replace the element itself
        self._full_render = False
        # (file identity, data URI) of the last inlined file
        self._inline_cache = None

    def widgetClass(self):
        return "YImage"

    def imageFileName(self) -> str:
        return self._image_file

    def setImage(self, imageFileName: str):
        self._image_file = check_image_name(imageFileName)
        self._notify_update()

    def autoScale(self) -> bool:
        return self._auto_scale

    def setAutoScale(self, on: bool = True):
        self._auto_scale = check_bool(on, "on")
        self._notify_update()

    def hasZeroSize(self, dim) -> bool:
        check_dimension(dim)
        # getattr: a parent may render us before __init__ has finished.
        return bool(getattr(self, "_zero_size", {}).get(dim, False))

    def setZeroSize(self, dim, zeroSize: bool = True):
        """Let the image shrink to nothing in *dim* instead of imposing its
        natural size on the layout."""
        check_dimension(dim)
        check_bool(zeroSize, "zeroSize")
        if not hasattr(self, "_zero_size"):
            self._zero_size = {}
        self._zero_size[dim] = zeroSize
        self._notify_layout()

    def setStretchable(self, dim, new_stretch: bool):
        check_dimension(dim)
        check_bool(new_stretch, "new_stretch")
        super().setStretchable(dim, new_stretch)
        self._notify_layout()

    def _set_backend_enabled(self, enabled: bool):
        self._notify_update()

    def setVisible(self, visible: bool = True):
        self._visible = bool(visible)
        self._notify_layout()

    def _notify_layout(self):
        """Push a change of the element itself (size, stretch, visibility).

        The parent box writes the layout rules (flex grow, alignment) on our
        element, so it is the parent that must be rendered again: replacing
        the element with our own render() would drop them.
        """
        parent = self._parent
        if parent is not None:
            schedule_update_if_open(parent)
        else:
            self._full_render = True
            self._notify_update()

    def _notify_update(self):
        dialog = self.findDialog()
        if dialog and hasattr(dialog, '_schedule_update'):
            dialog._schedule_update(self)

    def _resolve_src(self) -> str:
        """Return a browser-usable src value for the <img> element, or ''.

        Resolution order:
        1. Already a URL (http/https/data) — used as-is.
        2. Filesystem path (absolute or contains os.sep) — read and returned as
           a base64 data URI so the browser never needs to access the filesystem.
        3. Bare icon name matching [a-zA-Z0-9_-] — routed through the existing
           /icon/<name> HTTP endpoint which performs XDG icon theme lookup.

        fallBackName is a text label, never an image source: see render().
        """
        return self._try_resolve(self._image_file)

    def _try_resolve(self, filename: str) -> str:
        if not filename:
            return ""

        # Already a URL or data URI — use directly.
        if filename.startswith(('http://', 'https://', 'data:')):
            return filename

        # Filesystem path → inline as base64 data URI.
        if looks_like_file_path(filename):
            if os.path.isfile(filename):
                return self._inline_file(filename)
            return ""

        # Bare icon name (strip extension if present, e.g. "manafirewall.png" → "manafirewall").
        name = os.path.splitext(filename)[0] if "." in filename else filename
        if _ICON_NAME_RE.match(name):
            return f"/icon/{name}"

        return ""

    def _inline_file(self, filename: str) -> str:
        """Return *filename* as a data URI, '' when it is too large or unreadable.

        The encoded URI is cached: every render and every pushed update needs
        it again, and re-reading plus re-encoding a few MB each time would be
        paid once per connected page.  The cache is keyed on the file's
        identity, so a file replaced on disk is encoded again.
        """
        try:
            stat = os.stat(filename)
        except OSError:
            logger.warning("YImageWeb: cannot read image file: %s", filename)
            return ""
        # The stat() size is advisory: the cap is enforced on the read itself,
        # because the file can grow between the two.
        if stat.st_size > MAX_INLINE_IMAGE_BYTES:
            logger.warning("YImageWeb: image larger than %d bytes, not shown: %s",
                           MAX_INLINE_IMAGE_BYTES, filename)
            return ""
        # st_dev/st_ino identify the file itself: a same-sized replacement
        # with a preserved mtime still gets a different inode.
        key = (filename, stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)
        cached = getattr(self, "_inline_cache", None)
        if cached is not None and cached[0] == key:
            return cached[1]
        try:
            mime, _ = mimetypes.guess_type(filename)
            mime = mime or "image/png"
            with open(filename, "rb") as fh:
                data = fh.read(MAX_INLINE_IMAGE_BYTES + 1)
            if len(data) > MAX_INLINE_IMAGE_BYTES:
                logger.warning("YImageWeb: image larger than %d bytes, not shown: %s",
                               MAX_INLINE_IMAGE_BYTES, filename)
                return ""
            encoded = base64.b64encode(data).decode("ascii")
        except Exception:
            logger.warning("YImageWeb: cannot read image file: %s", filename)
            return ""
        uri = f"data:{mime};base64,{encoded}"
        self._inline_cache = (key, uri)
        return uri

    def render_update(self) -> tuple:
        """Return (target, html, action) for partial DOM updates.

        A new image or scaling mode only changes the <img>: the outer element
        stays in the DOM, with the layout rules its parent box wrote on it.
        """
        if getattr(self, "_full_render", False):
            self._full_render = False
            return f'#{self.id()}', self.render(), 'replace'
        return f'#{self.id()}', self._img_html(), 'html'

    def render(self) -> str:
        # Wrap in a <div> so the widget has a stable container node that can be
        # replaced by _flush_update.  enabled=True: <div> must not carry disabled.
        zero_w = self.hasZeroSize(YUIDimension.YD_HORIZ)
        zero_h = self.hasZeroSize(YUIDimension.YD_VERT)
        box_style = "; ".join(
            ([] if not zero_w else ["min-width: 0", "width: 0", "flex-basis: 0"])
            + ([] if not zero_h else ["min-height: 0", "height: 0"])
            + (["overflow: hidden"] if (zero_w or zero_h) else []))
        attrs = widget_attrs(self.id(), "YImage", True, self._visible,
                             extra_attrs={"style": box_style or None})
        return f'<div {attrs}>{self._img_html()}</div>'

    def _img_html(self) -> str:
        """Return the <img> markup, or '' when there is no loadable image."""
        src = self._resolve_src()
        if not src:
            return ""
        zero_w = self.hasZeroSize(YUIDimension.YD_HORIZ)
        zero_h = self.hasZeroSize(YUIDimension.YD_VERT)
        stretch_w = bool(self.stretchable(YUIDimension.YD_HORIZ))
        stretch_h = bool(self.stretchable(YUIDimension.YD_VERT))
        classes = ["mana-yimage-img"]
        if self._auto_scale:
            # Fit the allocated area, aspect ratio preserved.
            classes.append("mana-yimage-fit")
        elif stretch_w and stretch_h:
            # Fill the allocated area on both axes, deforming freely.
            classes.append("mana-yimage-fill")
        elif stretch_w:
            classes.append("mana-yimage-fill-w")
        elif stretch_h:
            classes.append("mana-yimage-fill-h")
        elif src.startswith("/icon/"):
            # A theme icon is often an SVG without a pixel size of its own.
            classes.append("mana-yimage-icon")
        if zero_w:
            classes.append("mana-yimage-zero-w")
        if zero_h:
            classes.append("mana-yimage-zero-h")
        # fallBackName is the text alternative of the image, as on ncurses.
        alt = self._fallback_name if isinstance(self._fallback_name, str) else ""
        img = (f'<img class="{" ".join(classes)}" src="{escape_attr(src)}"'
               f' alt="{escape_attr(alt)}">')
        return img
