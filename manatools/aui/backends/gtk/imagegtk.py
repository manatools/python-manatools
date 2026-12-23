# vim: set fileencoding=utf-8 :
# vim: set et ts=4 sw=4:
"""
Python manatools.aui.backends.gtk contains GTK backend for YImage

License: LGPLv2+

Author:  Angelo Naselli <anaselli@linux.it>

@package manatools.aui.backends.gtk
"""
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import Gtk, GdkPixbuf, Gdk, GObject
import logging
import os
from ...yui_common import *


class _Picture(Gtk.Picture):
    """Gtk.Picture whose size request follows the YImage flags.

    - setZeroSize(dim): no preferred size in that dimension.
    - setAutoScale(): Gtk.Picture's own height-for-width request.
    - otherwise: the image's own pixel size on each axis, whatever the size
      of the other one, so a stretchable axis deforms the image instead of
      dragging the other axis along.
    """
    __gtype_name__ = '_YImagePicture'

    def __init__(self, owner):
        super().__init__()
        self._owner = owner

    def do_measure(self, orientation, for_size):
        owner = self._owner
        horizontal = orientation == Gtk.Orientation.HORIZONTAL
        dim = YUIDimension.YD_HORIZ if horizontal else YUIDimension.YD_VERT
        if owner.hasZeroSize(dim):
            return (0, 0, -1, -1)
        if owner.autoScale():
            return self._chain_measure(orientation, for_size, horizontal)
        paintable = self.get_paintable()
        if paintable is None:
            return (0, 0, -1, -1)
        natural = paintable.get_intrinsic_width() if horizontal else paintable.get_intrinsic_height()
        if natural <= 0:
            return self._chain_measure(orientation, for_size, horizontal)
        return (0, natural, -1, -1)

    def _chain_measure(self, orientation, for_size, horizontal):
        """Gtk.Picture's own measurement, without its horizontal baselines.

        Gtk.Picture answers a horizontal measure with baselines of 0, which
        GTK rejects ("reported a horizontal baseline") because a baseline is
        only meaningful vertically.
        """
        minimum, natural, min_baseline, nat_baseline = Gtk.Picture.do_measure(
            self, orientation, for_size)
        if horizontal:
            min_baseline = nat_baseline = -1
        return (minimum, natural, min_baseline, nat_baseline)


class YImageGtk(YWidget):
    """GTK4 image widget backed by Gtk.Picture for native scaling and SVG support.

    Gtk.Picture natively implements height-for-width geometry, preserves aspect
    ratios through ContentFit.CONTAIN, and renders SVG files at display resolution
    via librsvg when loaded with Gdk.Texture — no manual pixbuf rescaling needed.
    """

    def __init__(self, parent=None, imageFileName="", fallBackName=None):
        super().__init__(parent)
        self._imageFileName = check_image_name(imageFileName)
        # fallBackName is reserved for text-mode backends; ignored here.
        self._fallback_name = fallBackName
        self._auto_scale = False
        self._zero_size = {YUIDimension.YD_HORIZ: False, YUIDimension.YD_VERT: False}
        self._logger = logging.getLogger(f"manatools.aui.gtk.{self.__class__.__name__}")
        self._logger.debug("%s.__init__ file=%s", self.__class__.__name__, imageFileName)

    def widgetClass(self):
        return "YImage"

    def imageFileName(self):
        return self._imageFileName

    def setImage(self, imageFileName):
        """Show *imageFileName*; a name that is not a string raises TypeError."""
        check_image_name(imageFileName)
        try:
            self._imageFileName = imageFileName
            if getattr(self, '_backend_widget', None) is None:
                return
            self._load_paintable(imageFileName)
            self._backend_widget.queue_resize()
        except Exception:
            self._logger.exception("setImage failed")

    def _load_paintable(self, imageFileName):
        """Load imageFileName into the Gtk.Picture backend widget.

        Attempts in order:
        1. Gdk.Texture.new_from_filename  (GTK >= 4.6, file path only)
        2. Gdk.Texture.new_from_file      (GTK >= 4.0, via Gio.File, file path only)
        3. GdkPixbuf → Gdk.Texture        (raster fallback, file path only)
        4. Gtk.IconTheme paintable        (bare icon name resolution)

        File-based attempts (1–3) are only tried when *imageFileName* looks like
        a real filesystem path, i.e. it is absolute or contains a path separator.
        A name that cannot be loaded, the empty one included, clears the
        picture: neither the previous image nor the theme's "missing image"
        placeholder is shown.

        Bare names such as ``'manafirewall'`` are icon names, NOT relative file
        paths — treating them as relative paths is wrong because a same-named
        executable may exist in the current working directory, which would cause
        ``GdkPixbuf.new_from_file`` to receive a binary script as input.
        """
        # A name is treated as a file path only when it is absolute or contains
        # a directory separator.  Bare names go straight to icon theme lookup.
        is_file_path = looks_like_file_path(imageFileName)

        if is_file_path and os.path.isfile(imageFileName):
            # Attempt 1: new_from_filename — SVG rendered at display resolution
            try:
                texture = Gdk.Texture.new_from_filename(imageFileName)
                self._backend_widget.set_paintable(texture)
                return
            except AttributeError:
                self._logger.debug(
                    "_load_paintable: Gdk.Texture.new_from_filename not available (GTK < 4.6)"
                )
            except Exception:
                self._logger.debug(
                    "_load_paintable: Gdk.Texture.new_from_filename failed for %s", imageFileName
                )

            # Attempt 2: Gio.File variant (GTK >= 4.0)
            try:
                import gi.repository.Gio as Gio
                gfile = Gio.File.new_for_path(imageFileName)
                texture = Gdk.Texture.new_from_file(gfile)
                self._backend_widget.set_paintable(texture)
                return
            except Exception:
                self._logger.debug(
                    "_load_paintable: Gdk.Texture.new_from_file failed for %s", imageFileName
                )

            # Attempt 3: GdkPixbuf raster
            try:
                pixbuf = GdkPixbuf.Pixbuf.new_from_file(imageFileName)
                texture = Gdk.Texture.new_for_pixbuf(pixbuf)
                self._backend_widget.set_paintable(texture)
                return
            except Exception:
                self._logger.warning(
                    "_load_paintable: cannot decode image: %s", imageFileName
                )
            self._backend_widget.set_paintable(None)
            return

        # Attempt 4: resolve as a theme icon name.
        # Gtk.IconTheme.lookup_icon() returns a Gtk.IconPaintable which
        # implements Gdk.Paintable — it can be passed to set_paintable() directly
        # without needing widget realization (unlike Gtk.Image.get_paintable()).
        if imageFileName and not is_file_path:
            try:
                base_name = (
                    os.path.splitext(imageFileName)[0]
                    if "." in imageFileName
                    else imageFileName
                )
                display = Gdk.Display.get_default()
                if display:
                    theme = Gtk.IconTheme.get_for_display(display)
                    # lookup_icon() answers an unknown name with the theme's
                    # "missing image" placeholder: ask first.
                    icon_paintable = None if not theme.has_icon(base_name) else theme.lookup_icon(
                        base_name,
                        fallbacks=None,
                        size=48,
                        scale=1,
                        direction=Gtk.TextDirection.LTR,
                        flags=Gtk.IconLookupFlags.FORCE_REGULAR,
                    )
                    if icon_paintable is not None:
                        self._backend_widget.set_paintable(icon_paintable)
                        return
            except Exception:
                self._logger.debug(
                    "_load_paintable: theme icon lookup failed for %s", imageFileName
                )

        if imageFileName:
            self._logger.warning("_load_paintable: could not load image: %s", imageFileName)
        self._backend_widget.set_paintable(None)

    def autoScale(self):
        return bool(self._auto_scale)

    def setAutoScale(self, on=True):
        check_bool(on, "on")
        try:
            self._auto_scale = on
            self._apply_size_policy()
        except Exception:
            self._logger.exception("setAutoScale failed")

    def hasZeroSize(self, dim):
        check_dimension(dim)
        return bool(self._zero_size.get(dim, False))

    def setZeroSize(self, dim, zeroSize=True):
        check_dimension(dim)
        check_bool(zeroSize, "zeroSize")
        self._zero_size[dim] = zeroSize
        try:
            self._apply_size_policy()
            if getattr(self, '_backend_widget', None) is not None:
                self._backend_widget.queue_resize()
        except Exception:
            pass

    def _create_backend_widget(self):
        try:
            self._backend_widget = _Picture(self)
            # Allow the picture to shrink below its natural pixel size so
            # height-for-width / CONTAIN scaling works correctly.
            self._backend_widget.set_can_shrink(True)
            if self._imageFileName:
                self._load_paintable(self._imageFileName)
            self._apply_size_policy()
            self._logger.debug("_create_backend_widget: <%s>", self.debugLabel())
        except Exception:
            self._logger.exception("_create_backend_widget failed")

    def _apply_size_policy(self):
        """Propagate stretch/auto_scale flags to the Gtk.Picture widget.

        Key GTK4 rules:
        - hexpand/vexpand: request extra space from the parent layout.
        - halign/valign FILL: the widget fills its entire allocated rectangle
          (required so that get_width() returns the full container width).
        - ContentFit.CONTAIN: scale image to fit while preserving aspect ratio
          (GTK >= 4.8).  For older GTK, set_keep_aspect_ratio(True) is equivalent.
        """
        try:
            if getattr(self, '_backend_widget', None) is None:
                return

            # setAutoScale() takes the whole allocated area, like both axes
            # stretchable, but keeps the aspect ratio.
            stretch_h = self._auto_scale or self.stretchable(YUIDimension.YD_HORIZ)
            stretch_v = self._auto_scale or self.stretchable(YUIDimension.YD_VERT)

            self._backend_widget.set_hexpand(stretch_h)
            self._backend_widget.set_vexpand(stretch_v)
            self._backend_widget.set_halign(
                Gtk.Align.FILL if stretch_h else Gtk.Align.CENTER
            )
            self._backend_widget.set_valign(
                Gtk.Align.FILL if stretch_v else Gtk.Align.CENTER
            )

            # autoScale: fit, aspect ratio preserved.  Stretchable only: fill
            # the allocation, each axis on its own (the image deforms).
            # Neither: natural size, shrinking when there is less room.
            if self._auto_scale:
                fit_name, keep_aspect = "CONTAIN", True
            elif stretch_h or stretch_v:
                fit_name, keep_aspect = "FILL", False
            else:
                fit_name, keep_aspect = "SCALE_DOWN", True
            try:
                self._backend_widget.set_content_fit(getattr(Gtk.ContentFit, fit_name))
            except AttributeError:
                # GTK < 4.8: keep_aspect_ratio is the equivalent flag.
                self._backend_widget.set_keep_aspect_ratio(keep_aspect)
            self._backend_widget.queue_resize()
        except Exception:
            self._logger.exception("_apply_size_policy failed")

    def setStretchable(self, dim, new_stretch):
        check_dimension(dim)
        check_bool(new_stretch, "new_stretch")
        try:
            super().setStretchable(dim, new_stretch)
        except Exception:
            pass
        try:
            self._apply_size_policy()
        except Exception:
            pass
