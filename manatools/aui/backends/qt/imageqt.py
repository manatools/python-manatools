# vim: set fileencoding=utf-8 :
# vim: set et ts=4 sw=4:
"""
Python manatools.aui.backends.qt contains Qt backend for YImage

License: LGPLv2+

Author:  Angelo Naselli <anaselli@linux.it>

@package manatools.aui.backends.qt
"""
from PySide6 import QtWidgets, QtGui, QtCore
import logging
import os
from ...yui_common import *
from .commonqt import _resolve_icon as _qt_resolve_icon


# Size a theme icon is shown at when it has no pixel size of its own, the
# same on every backend (GTK looks it up at 48, the web CSS sizes it to 48).
THEME_ICON_SIZE_PX = 48


class YImageQt(YWidget):
    def __init__(self, parent=None, imageFileName="", fallBackName=None):
        super().__init__(parent)
        self._imageFileName = check_image_name(imageFileName)
        # fallBackName is reserved for text-mode backends; ignored here.
        self._fallback_name = fallBackName
        self._auto_scale = False
        self._zero_size = {YUIDimension.YD_HORIZ: False, YUIDimension.YD_VERT: False}
        self._pixmap = None
        self._qicon = None
        # aspect ratio tracking (w/h). default 1.0
        self._aspect_ratio = 1.0
        self._logger = logging.getLogger(f"manatools.aui.qt.{self.__class__.__name__}")
        self._logger.debug("%s.__init__ file=%s", self.__class__.__name__, imageFileName)

    def widgetClass(self):
        return "YImage"

    def imageFileName(self):
        return self._imageFileName

    def setImage(self, imageFileName):
        """Show *imageFileName* (an image file path or a theme icon name).

        A name that cannot be loaded, the empty one included, clears the
        widget: the previous image never stays on screen.  A name that is not
        a string raises TypeError and changes nothing.
        """
        check_image_name(imageFileName)
        try:
            self._imageFileName = imageFileName
            if getattr(self, '_backend_widget', None) is None:
                return
            self._qicon = None
            self._pixmap = None
            self._icon_natural = None
            self._aspect_ratio = 1.0
            if imageFileName:
                self._load_source(imageFileName)
                if self._qicon is None and self._pixmap is None:
                    self._logger.warning("setImage: cannot load image: %s", imageFileName)
            self._apply_size_policy()
            self._apply_pixmap()
            self._backend_widget.updateGeometry()
        except Exception:
            self._logger.exception("setImage failed")

    def _natural_size(self):
        """Natural (source) size in px: pixmap size, icon size, or 0x0."""
        pm = getattr(self, "_pixmap", None)
        if isinstance(pm, QtGui.QPixmap) and not pm.isNull():
            return pm.width(), pm.height()
        if getattr(self, "_qicon", None) is not None:
            return getattr(self, "_icon_natural", None) or (THEME_ICON_SIZE_PX, THEME_ICON_SIZE_PX)
        return 0, 0

    def _load_source(self, imageFileName):
        """Set _qicon or _pixmap, and _aspect_ratio, from *imageFileName*."""
        # Common Qt helper first: theme icon or file.
        try:
            ico = _qt_resolve_icon(imageFileName)
        except Exception:
            ico = None
        if ico is not None and not ico.isNull():
            is_theme = not looks_like_file_path(imageFileName)
            size = None
            if is_theme:
                # Contract: a theme icon shows at THEME_ICON_SIZE_PX on every
                # backend (GTK looks it up at 48, the web CSS sizes it to 48),
                # whatever sizes the theme ships.
                size = QtCore.QSize(THEME_ICON_SIZE_PX, THEME_ICON_SIZE_PX)
            else:
                try:
                    sizes = ico.availableSizes()
                    if sizes:
                        size = max(sizes, key=lambda sz: sz.width() * sz.height())
                except Exception:
                    size = None
                if size is None:
                    # An SVG icon reports no raster sizes: the file knows its
                    # intrinsic size (QImageReader reads the header only).
                    try:
                        read = QtGui.QImageReader(imageFileName).size()
                        if read.isValid() and read.width() > 0 and read.height() > 0:
                            size = read
                    except Exception:
                        size = None
            # A file that is no image gives an icon that paints nothing.
            probe = ico.pixmap(size if size is not None
                               else QtCore.QSize(THEME_ICON_SIZE_PX, THEME_ICON_SIZE_PX))
            if probe is not None and not probe.isNull():
                self._qicon = ico
                self._icon_natural = ((size.width(), size.height()) if size is not None
                                      else (THEME_ICON_SIZE_PX, THEME_ICON_SIZE_PX))
                if size is not None and size.height() > 0:
                    self._aspect_ratio = max(0.0001, float(size.width()) / float(size.height()))
                return
        # Fallback: plain pixmap from a file path (never a bare name: it
        # would be probed in the current directory).
        if looks_like_file_path(imageFileName) and os.path.isfile(imageFileName):
            pm = QtGui.QPixmap(imageFileName)
            if not pm.isNull():
                self._pixmap = pm
                self._aspect_ratio = max(0.0001, float(pm.width()) / float(pm.height() or 1))

    def autoScale(self):
        return bool(self._auto_scale)

    def setAutoScale(self, on=True):
        check_bool(on, "on")
        try:
            self._auto_scale = on
            # If autoscale is enabled, let Qt expand the widget when stretchable
            self._apply_size_policy()
            self._apply_pixmap()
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
                self._backend_widget.updateGeometry()
        except Exception:
            pass

    def _create_backend_widget(self):
        try:
            # Use a QLabel subclass with resizeEvent to apply pixmap scaling.
            class _ImageLabel(QtWidgets.QLabel):
                def __init__(self, owner, *args, **kwargs):
                    super().__init__(*args, **kwargs)
                    self._owner = owner

                def resizeEvent(self, ev):
                    super().resizeEvent(ev)
                    try:
                        self._owner._apply_pixmap()
                    except Exception:
                        pass

                def sizeHint(self) -> QtCore.QSize:
                    """Return the recommended size for the widget.

                    Stretchable dimensions report 0 so the layout can freely
                    allocate space to this widget.

                    Auto-scale reports the source's natural size, never the
                    currently shown pixmap: the shown pixmap follows the
                    allocation, and hinting it back would feed the layout its
                    own output (grow loop inside an alignment container).
                    """
                    owner = self._owner
                    if owner._auto_scale:
                        width, height = owner._natural_size()
                    else:
                        base_hint = super().sizeHint()
                        width, height = base_hint.width(), base_hint.height()
                        if owner.stretchable(YUIDimension.YD_HORIZ):
                            width = 0
                        if owner.stretchable(YUIDimension.YD_VERT):
                            height = 0
                    # setZeroSize(): no preferred size in that dimension
                    if owner.hasZeroSize(YUIDimension.YD_HORIZ):
                        width = 0
                    if owner.hasZeroSize(YUIDimension.YD_VERT):
                        height = 0
                    return QtCore.QSize(width, height)

                def hasHeightForWidth(self) -> bool:
                    return bool(self._owner._auto_scale)

                def heightForWidth(self, width: int) -> int:
                    """Height the image needs at *width*, aspect ratio kept.

                    Lets layouts reserve real vertical room for an auto-scaled
                    image instead of treating its minimum (0) as enough —
                    without it the enclosing dialog's initial size collapses.
                    """
                    owner = self._owner
                    if not owner._auto_scale or width <= 0:
                        return -1
                    try:
                        ratio = max(0.0001, float(owner._aspect_ratio))
                    except Exception:
                        return -1
                    nat_w, nat_h = owner._natural_size()
                    if nat_w <= 0 or nat_h <= 0:
                        return -1
                    # never ask for more than the natural height: wider
                    # allocations centre the image instead of growing it
                    return min(nat_h, max(1, round(width / ratio)))

                def minimumSizeHint(self) -> QtCore.QSize:
                    """Return the minimum recommended size for the widget.

                    Auto-scale and stretchable dimensions accept a zero minimum.
                    """
                    if self._owner._auto_scale:
                        return QtCore.QSize(0, 0)
                    owner = self._owner
                    base_hint = super().minimumSizeHint()
                    width  = 0 if (owner.stretchable(YUIDimension.YD_HORIZ)
                                   or owner.hasZeroSize(YUIDimension.YD_HORIZ)) else base_hint.width()
                    height = 0 if (owner.stretchable(YUIDimension.YD_VERT)
                                   or owner.hasZeroSize(YUIDimension.YD_VERT)) else base_hint.height()
                    return QtCore.QSize(width, height)

            self._backend_widget = _ImageLabel(self)
            self._backend_widget.setAlignment(QtCore.Qt.AlignCenter)
            if self._imageFileName:
                try:
                    self.setImage(self._imageFileName)
                except Exception:
                    try:
                        if os.path.exists(self._imageFileName):
                            self._pixmap = QtGui.QPixmap(self._imageFileName)
                            self._apply_size_policy()
                            self._apply_pixmap()
                    except Exception:
                        pass
            self._apply_size_policy()
            self._logger.debug("_create_backend_widget: <%s>", self.debugLabel())
        except Exception:
            self._logger.exception("_create_backend_widget failed")

    def _apply_size_policy(self):
        try:
            if getattr(self, '_backend_widget', None) is None:
                return
            
            if self._auto_scale:
                self._backend_widget.setScaledContents(False)
                # When auto-scaling, maintain aspect ratio by default.
                # Preferred (not Expanding): fills free space in a plain box,
                # but keeps the natural-size hint inside an alignment
                # container (createLeft etc.), matching GTK.
                sp = QtWidgets.QSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred,
                                           QtWidgets.QSizePolicy.Policy.Preferred)
                sp.setHeightForWidth(True)
                self._backend_widget.setSizePolicy(sp)
            else:
                self._backend_widget.setScaledContents(True)
                # Respect stretch flags; in autoscale allow height-for-width by not fixing vertical
                horiz = QtWidgets.QSizePolicy.Expanding if self.stretchable(YUIDimension.YD_HORIZ) else QtWidgets.QSizePolicy.Fixed
                vert = QtWidgets.QSizePolicy.Expanding if self.stretchable(YUIDimension.YD_VERT) else QtWidgets.QSizePolicy.Fixed
                try:
                    sp = self._backend_widget.sizePolicy()
                    sp.setHorizontalPolicy(horiz)
                    sp.setVerticalPolicy(vert)
                    self._backend_widget.setSizePolicy(sp)
                except Exception:
                    self._logger.exception("_apply_size_policy: setSizePolicy failed")

                # Reset caps: in autoscale mode allow full growth in both axes.
                try:
                    QWIDGETSIZE_MAX = getattr(QtWidgets, "QWIDGETSIZE_MAX", 16777215)
                    if self._auto_scale:
                        self._backend_widget.setMaximumWidth(QWIDGETSIZE_MAX)
                        self._backend_widget.setMaximumHeight(QWIDGETSIZE_MAX)
                    else:
                        # Non-autoscale: cap non-stretch axes to source size or a sane default
                        pm_w = pm_h = None
                        if isinstance(getattr(self, "_pixmap", None), QtGui.QPixmap) and not self._pixmap.isNull():
                            pm_w, pm_h = self._pixmap.width(), self._pixmap.height()
                        elif getattr(self, "_qicon", None) is not None:
                            pm_w, pm_h = getattr(self, "_icon_natural",
                                                 (THEME_ICON_SIZE_PX, THEME_ICON_SIZE_PX))
                        if self.stretchable(YUIDimension.YD_HORIZ):
                            self._backend_widget.setMaximumWidth(QWIDGETSIZE_MAX)
                        else:
                            if pm_w:
                                self._backend_widget.setMaximumWidth(max(self._backend_widget.maximumWidth(), pm_w))
                        if self.stretchable(YUIDimension.YD_VERT):
                            self._backend_widget.setMaximumHeight(QWIDGETSIZE_MAX)
                        else:
                            if pm_h:
                                self._backend_widget.setMaximumHeight(max(self._backend_widget.maximumHeight(), pm_h))
                except Exception:
                    self._logger.exception("_apply_size_policy: max size tuning failed")
        except Exception:
            self._logger.exception("_apply_size_policy failed")

    def _apply_pixmap(self):
        try:
            if getattr(self, '_backend_widget', None) is None:
                return
            size = self._backend_widget.size()
            if not size.isValid():
                # Widget not yet laid out; use a 1×1 sentinel.  resizeEvent will
                # call _apply_pixmap again once a real allocation is available.
                size = QtCore.QSize(1, 1)

            src_icon = self._qicon
            src_pm = self._pixmap if isinstance(self._pixmap, QtGui.QPixmap) and not self._pixmap.isNull() else None

            # AutoScale ON => keep aspect ratio to widget size (height-for-width will grow height as width grows)
            if self._auto_scale:
                # compute target size from current width and aspect ratio; clamp to widget size
                try:
                    ratio = max(0.0001, float(self._aspect_ratio))
                except Exception:
                    ratio = 1.0
                target_w = max(1, size.width())
                target_h = int(max(1, target_w / ratio))
                target_h = min(target_h, size.height())

                if src_icon is not None:
                    pm = src_icon.pixmap(QtCore.QSize(target_w, target_h))
                    if pm and not pm.isNull():
                        # QIcon never hands out a pixmap larger than its
                        # source: scale up to fit the area when it is smaller.
                        fit = pm.size().scaled(QtCore.QSize(target_w, max(1, size.height())),
                                               QtCore.Qt.KeepAspectRatio)
                        if fit != pm.size():
                            pm = pm.scaled(fit, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
                        self._backend_widget.setPixmap(pm)
                        return
                if src_pm is not None:
                    scaled = src_pm.scaled(QtCore.QSize(target_w, max(1, size.height())), QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
                    self._backend_widget.setPixmap(scaled)
                else:
                    self._backend_widget.clear()
                return

            # AutoScale OFF => stretch along selected dimensions, allow deformation.
            # For non-stretchable axes use the source's natural size.
            # If the source is a theme icon (no pixmap), query available sizes.
            nat_w = nat_h = THEME_ICON_SIZE_PX
            if src_pm is not None:
                nat_w, nat_h = src_pm.width(), src_pm.height()
            elif src_icon is not None:
                nat_w, nat_h = getattr(self, "_icon_natural",
                                       (THEME_ICON_SIZE_PX, THEME_ICON_SIZE_PX))
            target_w = size.width()  if self.stretchable(YUIDimension.YD_HORIZ) else nat_w
            target_h = size.height() if self.stretchable(YUIDimension.YD_VERT)  else nat_h
            target_w = max(1, target_w)
            target_h = max(1, target_h)

            if src_icon is not None:
                pm = src_icon.pixmap(QtCore.QSize(target_w, target_h))
                if pm and not pm.isNull():
                    self._backend_widget.setPixmap(pm)
                    return

            if src_pm is not None:
                scaled = src_pm.scaled(target_w, target_h, QtCore.Qt.IgnoreAspectRatio, QtCore.Qt.SmoothTransformation)
                self._backend_widget.setPixmap(scaled)
            else:
                self._backend_widget.clear()
        except Exception:
            self._logger.exception("_apply_pixmap failed")

    def setStretchable(self, dim, new_stretch):
        check_dimension(dim)
        check_bool(new_stretch, "new_stretch")
        try:
            super().setStretchable(dim, new_stretch)
        except Exception:
            pass
        try:
            self._apply_size_policy()
            self._apply_pixmap()
        except Exception:
            pass
