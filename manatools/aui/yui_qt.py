"""
Qt backend implementation for YUI
"""

import atexit
import sys
from PySide6 import QtWidgets, QtCore, QtGui
import os
import logging
from typing import Optional, Tuple
from .yui_common import *
from .backends.qt import *
from .backends.qt.commonqt import _resolve_icon, _setup_icon_theme, _open_context_menu

class YUIQt:
    def __init__(self):
        self._widget_factory = YWidgetFactoryQt()
        self._optional_widget_factory = None
        # Ensure QApplication exists
        self._qapp = QtWidgets.QApplication.instance()
        if not self._qapp:
            # QtWebEngine (YHtmlView) can only be loaded lazily if contexts
            # are shared before the application object exists.
            try:
                QtCore.QCoreApplication.setAttribute(QtCore.Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
            except Exception:
                pass
            self._qapp = QtWidgets.QApplication(sys.argv)
        _setup_icon_theme()
        self._application = YApplicationQt()
        # logger for the backend manager
        try:
            self._logger = logging.getLogger(f"manatools.aui.qt.{self.__class__.__name__}")
        except Exception:
            self._logger = logging.getLogger("manatools.aui.qt.YUIQt")
        # Popups are destroyed with deleteLater(): without a later event loop
        # they would die during interpreter teardown, after QApplication,
        # which crashes QtWebEngine (YHtmlView).
        atexit.register(self._flush_deferred_deletes)

    def _flush_deferred_deletes(self):
        """Run pending deleteLater() deletions now."""
        try:
            if self._qapp:
                QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete.value)
        except Exception:
            self._logger.debug("deferred deletes flush failed", exc_info=True)

    def widgetFactory(self):
        return self._widget_factory
    
    def optionalWidgetFactory(self):
        return self._optional_widget_factory
    
    def app(self):
        return self._application
    
    def application(self):
        return self._application
    
    def yApp(self):
        return self._application

    def screenSize(self) -> Optional[Tuple[int, int]]:
        """Return the available geometry of the primary screen, if available."""
        qapp = getattr(self, "_qapp", None)
        screen = qapp.primaryScreen() if qapp is not None else None
        if screen is None:
            return None
        geometry = screen.availableGeometry()
        return int(geometry.width()), int(geometry.height())

    def shutdown(self):
        """Release UI resources on application exit.

        Provided for parity with the other backends (applications call it
        unconditionally); Qt tears itself down, so only pending events and
        deletions are flushed here.
        """
        try:
            if self._qapp:
                self._qapp.processEvents()
        except Exception:
            self._logger.debug("shutdown: processEvents failed", exc_info=True)
        self._flush_deferred_deletes()

class YApplicationQt:
    def __init__(self):
        self._application_title = "manatools Qt Application"
        self._full_screen = False
        self._product_name = "manatools AUI Qt"
        self._icon_base_path = None
        self._icon = "manatools"  # default icon name
        # cached QIcon resolved from _icon (None if not resolved)
        self._qt_icon = None
        # About dialog metadata
        self._app_name = ""
        self._version = ""
        self._authors = ""
        self._description = ""
        self._license = ""
        self._credits = ""
        self._information = ""
        self._logo = ""
        # Wayland/Plasma: reverse-DNS ID matching the installed .desktop file name
        self._desktop_file_name = ""
        self._color_scheme = YColorScheme.System
        try:
            self._logger = logging.getLogger(f"manatools.aui.qt.{self.__class__.__name__}")
        except Exception:
            self._logger = logging.getLogger("manatools.aui.qt.YApplicationQt")

    def iconBasePath(self):
        return self._icon_base_path
    
    def setIconBasePath(self, new_icon_base_path):
        self._icon_base_path = new_icon_base_path
    
    def setProductName(self, product_name):
        self._product_name = product_name
    
    def productName(self):
        return self._product_name
    
    def setApplicationTitle(self, title):
        """Set the application title and try to update dialogs/windows."""
        self._application_title = title
        try:
            # update the top most YDialogQt window if available
            try:
                dlg = YDialogQt.currentDialog(doThrow=False)
                if dlg:
                    win = getattr(dlg, "_qwidget", None)
                    if win:
                        try:
                            win.setWindowTitle(title)
                        except Exception:
                            pass
            except Exception:
                pass
        except Exception:
            pass

    def setApplicationIcon(self, Icon):
        """Set application icon spec (theme name or path). Try to apply it to QApplication and active dialogs.

        If iconBasePath is set, icon is considered relative to that path and will force local file usage.
        """
        try:
            self._icon = Icon
        except Exception:
            self._icon = ""
        # resolve into a QIcon and cache
        try:
            self._qt_icon = _resolve_icon(self._icon)
        except Exception:
            self._qt_icon = None

        # apply to global QApplication
        try:
            app = QtWidgets.QApplication.instance()
            if app and self._qt_icon:
                try:
                    app.setWindowIcon(self._qt_icon)
                except Exception:
                    pass
        except Exception:
            pass

        # apply to any open YDialogQt windows (if backend used)
        try:
            # avoid importing the whole module if not available
            from . import yui as yui_mod
            # try to update dialogs known in YDialogQt._open_dialogs
            dlg_cls = getattr(yui_mod, "YDialogQt", None)
            if dlg_cls is None:
                # fallback to import local symbol if module structure different
                dlg_cls = globals().get("YDialogQt", None)
            if dlg_cls is not None:
                for dlg in getattr(dlg_cls, "_open_dialogs", []) or []:
                    try:
                        w = getattr(dlg, "_qwidget", None)
                        if w and self._qt_icon:
                            try:
                                w.setWindowIcon(self._qt_icon)
                            except Exception:
                                pass
                    except Exception:
                        pass
        except Exception:
            # best-effort; ignore failures
            pass

    def applicationTitle(self):
        """Get the application title."""
        return self._application_title

    def setFullScreen(self, enabled: bool = True):
        """Set full-screen mode on the active main window."""
        self._full_screen = bool(enabled)
        dialog = next(
            (
                dialog for dialog in reversed(YDialogQt._open_dialogs)
                if dialog._dialog_type == YDialogType.YMainDialog
                and dialog._qwidget is not None
            ),
            None,
        )
        if dialog is not None:
            if self._full_screen:
                dialog._qwidget.showFullScreen()
            else:
                dialog._qwidget.showNormal()

    def fullScreen(self) -> bool:
        """Return whether full-screen mode is enabled."""
        return self._full_screen

    def toggleFullScreen(self):
        """Toggle full-screen mode."""
        self.setFullScreen(not self._full_screen)

    @property
    def desktop_file_name(self) -> str:
        """Reverse-DNS application ID matching the installed .desktop file name.

        On Qt/Wayland (KDE Plasma) this calls QGuiApplication.setDesktopFileName()
        so that the Wayland compositor can associate the window's app_id with the
        correct .desktop entry and display the right icon and application name in
        the task manager / dock.

        The value must be the base name of the .desktop file without the
        '.desktop' extension, using reverse-DNS notation, e.g.
        'org.mageia.dnfdragora'.  Must be set before the first dialog is shown.
        """
        return self._desktop_file_name

    @desktop_file_name.setter
    def desktop_file_name(self, value: str):
        self._desktop_file_name = value or ""
        if self._desktop_file_name:
            try:
                from PySide6.QtGui import QGuiApplication as _QGuiApp
                _QGuiApp.setDesktopFileName(self._desktop_file_name)
            except Exception:
                try:
                    self._logger.warning(
                        "desktop_file_name: QGuiApplication.setDesktopFileName() failed"
                    )
                except Exception:
                    pass

    # --- About metadata as Python properties ---
    @property
    def application_name(self) -> str:
        return self._app_name or self._product_name or ""

    @application_name.setter
    def application_name(self, name: str):
        self._app_name = name or ""

    @property
    def version(self) -> str:
        return self._version or ""

    @version.setter
    def version(self, value: str):
        self._version = value or ""

    @property
    def authors(self) -> str:
        return self._authors or ""

    @authors.setter
    def authors(self, value: str):
        self._authors = value or ""

    @property
    def description(self) -> str:
        return self._description or ""

    @description.setter
    def description(self, value: str):
        self._description = value or ""

    @property
    def license(self) -> str:
        return self._license or ""

    @license.setter
    def license(self, value: str):
        self._license = value or ""

    @property
    def credits(self) -> str:
        return self._credits or ""

    @credits.setter
    def credits(self, value: str):
        self._credits = value or ""

    @property
    def information(self) -> str:
        return self._information or ""

    @information.setter
    def information(self, value: str):
        self._information = value or ""

    @property
    def logo(self) -> str:
        return self._logo or ""

    @logo.setter
    def logo(self, value: str):
        self._logo = value or ""

    def isTextMode(self) -> bool:
        """Indicate that this is not a text-mode (Qt) application."""
        return False

    def openContextMenu(self, items) -> bool:
        """Show a context menu for the widget that posted ContextMenuActivated.

        items is a root YMenuItem or a list of YMenuItem. Non-blocking: a pick
        arrives as YMenuEvent, a dismissal as a YWidgetEvent with reason
        ContextMenuCancelled. Returns False if no menu was shown.
        """
        dlg = YDialogQt.currentDialog(doThrow=False)
        if dlg is None:
            return False
        return _open_context_menu(dlg, items)

    def setColorScheme(self, scheme):
        """Request a color scheme: YColorScheme.System, Light or Dark.

        Needs PySide6 >= 6.8 (QStyleHints.setColorScheme) to force a
        scheme; on older versions the request is stored and logged only.
        """
        if not isinstance(scheme, YColorScheme):
            raise TypeError(f"scheme must be a YColorScheme, got {type(scheme).__name__}")
        self._color_scheme = scheme
        app = QtWidgets.QApplication.instance()
        if app is None:
            self._logger.debug("setColorScheme: no QApplication yet; request stored only")
            return
        hints = app.styleHints()
        if not hasattr(hints, "setColorScheme"):
            self._logger.warning("QStyleHints.setColorScheme unavailable (PySide6 < 6.8); color scheme request stored only")
            return
        mapping = {
            YColorScheme.System: QtCore.Qt.ColorScheme.Unknown,
            YColorScheme.Light: QtCore.Qt.ColorScheme.Light,
            YColorScheme.Dark: QtCore.Qt.ColorScheme.Dark,
        }
        try:
            hints.setColorScheme(mapping[scheme])
        except Exception:
            self._logger.exception("setColorScheme failed")

    def colorScheme(self):
        """The requested color scheme (YColorScheme); default System."""
        return self._color_scheme

    def effectiveColorScheme(self):
        """The resolved scheme: YColorScheme.Light or Dark, never System."""
        if self._color_scheme is not YColorScheme.System:
            return self._color_scheme
        app = QtWidgets.QApplication.instance()
        try:
            if app and app.styleHints().colorScheme() == QtCore.Qt.ColorScheme.Dark:
                return YColorScheme.Dark
        except Exception:
            pass
        return YColorScheme.Light

    def busyCursor(self):
        """Set busy cursor (Qt backend)."""
        try:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        except Exception:
            pass

    def normalCursor(self):
        """Set normal cursor (Qt backend)."""
        try:
            QtWidgets.QApplication.restoreOverrideCursor()
        except Exception:
            pass

    def askForExistingDirectory(self, startDir: str, headline: str):
        """
        Prompt user to select an existing directory.

        Parameters:
        - startDir: initial folder to display (string, may be empty)
        - headline: explanatory text for the dialog

        Returns: selected directory path as string, or empty string if cancelled.
        """
        try:
            start = startDir or ""
            # Use QFileDialog static helper for convenience
            res = QtWidgets.QFileDialog.getExistingDirectory(None, headline or "Select Directory", start)
            return res or ""
        except Exception:
            try:
                self._logger.exception("askForExistingDirectory failed")
            except Exception:
                pass
            return ""

    def askForExistingFile(self, startWith: str, filter: str, headline: str):
        """
        Prompt user to select an existing file.

        Parameters:
        - startWith: initial directory or file
        - filter: semicolon-separated string containing a list of filters (e.g. "*.txt;*.md")
        - headline: explanatory text for the dialog

        Returns: selected filename as string, or empty string if cancelled.
        """
        try:
            start = startWith or ""
            flt = filter.replace(";", " ") + ";;All files (*)" if filter else "All files (*)"
            
            fn, _ = QtWidgets.QFileDialog.getOpenFileName(None, headline or "Open File", start, flt)
            return fn or ""
        except Exception:
            try:
                self._logger.exception("askForExistingFile failed")
            except Exception:
                pass
            return ""

    def askForSaveFileName(self, startWith: str, filter: str, headline: str):
        """
        Prompt user to choose a filename to save data.

        Parameters are as in `askForExistingFile`.

        Returns: selected filename as string, or empty string if cancelled.
        """
        try:
            start = startWith or ""
            flt = filter.replace(";", " ") + ";;All files (*)" if filter else "All files (*)"
            fn, _ = QtWidgets.QFileDialog.getSaveFileName(None, headline or "Save File", start, flt)
            return fn or ""
        except Exception:
            try:
                self._logger.exception("askForSaveFileName failed")
            except Exception:
                pass
            return ""

    def setApplicationIcon(self, Icon):
        """Set the application title."""
        self._icon = Icon

    def applicationIcon(self):
        """Get the application icon."""
        return self._icon

class YWidgetFactoryQt:
    def __init__(self):
        pass
    
    def createMainDialog(self, color_mode=YDialogColorMode.YDialogNormalColor):
        return YDialogQt(YDialogType.YMainDialog, color_mode)
    
    def createPopupDialog(self, color_mode=YDialogColorMode.YDialogNormalColor):
        return YDialogQt(YDialogType.YPopupDialog, color_mode)
    
    def createVBox(self, parent):
        return YVBoxQt(parent)
    
    def createHBox(self, parent):
        return YHBoxQt(parent)
    
    def createPushButton(self, parent, label):
        return YPushButtonQt(parent, label)
    
    def createIconButton(self, parent, iconName, fallbackTextLabel):
        return YPushButtonQt(parent, label=fallbackTextLabel, icon_name=iconName, icon_only=True)
    
    def createLabel(self, parent, text, isHeading=False, isOutputField=False):
        return YLabelQt(parent, text, isHeading, isOutputField)
    
    def createHeading(self, parent, label):
        return YLabelQt(parent, label, isHeading=True)
    
    def createInputField(self, parent, label, password_mode=False):
        return YInputFieldQt(parent, label, password_mode)

    def createMultiLineEdit(self, parent, label):
        return YMultiLineEditQt(parent, label)

    def createIntField(self, parent, label, minVal, maxVal, initialVal):
        return YIntFieldQt(parent, label, minVal, maxVal, initialVal)
    
    def createCheckBox(self, parent, label, is_checked=False):
        return YCheckBoxQt(parent, label, is_checked)
    
    def createPasswordField(self, parent, label):
        return YInputFieldQt(parent, label, password_mode=True)
    
    def createComboBox(self, parent, label, editable=False):
        return YComboBoxQt(parent, label, editable)
    
    def createSelectionBox(self, parent, label):
        return YSelectionBoxQt(parent, label)

    #Multi-selection box variant
    def createMultiSelectionBox(self, parent, label):
        return YSelectionBoxQt(parent, label, multi_selection=True)

    def createProgressBar(self, parent, label, max_value=100):
        return YProgressBarQt(parent, label, max_value)

    # Alignment helpers
    def createLeft(self, parent):
        return YAlignmentQt(parent, horAlign=YAlignmentType.YAlignBegin, vertAlign=YAlignmentType.YAlignUnchanged)

    def createRight(self, parent):
        return YAlignmentQt(parent, horAlign=YAlignmentType.YAlignEnd, vertAlign=YAlignmentType.YAlignUnchanged)

    def createTop(self, parent):
        return YAlignmentQt(parent, horAlign=YAlignmentType.YAlignUnchanged, vertAlign=YAlignmentType.YAlignBegin)

    def createBottom(self, parent):
        return YAlignmentQt(parent, horAlign=YAlignmentType.YAlignUnchanged, vertAlign=YAlignmentType.YAlignEnd)

    def createHCenter(self, parent):
        return YAlignmentQt(parent, horAlign=YAlignmentType.YAlignCenter, vertAlign=YAlignmentType.YAlignUnchanged)

    def createVCenter(self, parent):
        return YAlignmentQt(parent, horAlign=YAlignmentType.YAlignUnchanged, vertAlign=YAlignmentType.YAlignCenter)

    def createHVCenter(self, parent):
        return YAlignmentQt(parent, horAlign=YAlignmentType.YAlignCenter, vertAlign=YAlignmentType.YAlignCenter)

    def createAlignment(self, parent, horAlignment: YAlignmentType, vertAlignment: YAlignmentType):
        """Create a generic YAlignment using YAlignmentType enums (or compatible specs)."""
        return YAlignmentQt(parent, horAlign=horAlignment, vertAlign=vertAlignment)

    def createMinWidth(self, parent, minWidth: int):
        a = YAlignmentQt(parent)
        try:
            a.setMinWidth(int(minWidth))
        except Exception:
            pass
        return a

    def createMinHeight(self, parent, minHeight: int):
        a = YAlignmentQt(parent)
        try:
            a.setMinHeight(int(minHeight))
        except Exception:
            pass
        return a

    def createMinSize(self, parent, minWidth: int, minHeight: int):
        a = YAlignmentQt(parent)
        try:
            a.setMinSize(int(minWidth), int(minHeight))
        except Exception:
            pass
        return a
    
    def createTree(self, parent, label, multiselection=False, recursiveselection = False):
        """Create a Tree widget."""
        return YTreeQt(parent, label, multiselection, recursiveselection)
    
    def createFrame(self, parent, label: str=""):
        """Create a Frame widget."""
        return YFrameQt(parent, label)
    
    def createCheckBoxFrame(self, parent, label: str = "", checked: bool = False):
        """Create a CheckBox Frame widget."""
        return YCheckBoxFrameQt(parent, label, checked)

    def createRadioButton(self, parent, label:str = "", isChecked:bool = False):    
        """Create a Radio Button widget."""
        return YRadioButtonQt(parent, label, isChecked)
    
    def createTable(self, parent, header: YTableHeader, multiSelection: bool = False):
        """Create a Table widget."""
        return YTableQt(parent, header, multiSelection)   

    def createRichText(self, parent, text: str = "", plainTextMode: bool = False):
        """Create a RichText widget (Qt backend)."""
        return YRichTextQt(parent, text, plainTextMode)

    def createHtmlView(self, parent, html: str = ""):
        """Create a read-only, hardened HTML view (Qt backend)."""
        return YHtmlViewQt(parent, html)

    def createChartPie(self, parent, label: str = ""):
        """Create a pie / donut chart widget."""
        return YChartPieQt(parent, label)

    def createChartBar(self, parent, label: str = ""):
        """Create a bar chart widget."""
        return YChartBarQt(parent, label)

    def createChartGauge(self, parent, label: str = ""):
        """Create a gauge (radial dial) widget."""
        return YChartGaugeQt(parent, label)

    def createChartSegmentBar(self, parent, label: str = ""):
        """Create a partition-map segment bar widget."""
        return YChartSegmentBarQt(parent, label)

    def createMenuBar(self, parent):
        """Create a MenuBar widget (Qt backend)."""
        return YMenuBarQt(parent)

    def createReplacePoint(self, parent):
        """Create a ReplacePoint widget (Qt backend)."""
        return YReplacePointQt(parent)

    def createDumbTab(self, parent):
        """Create a DumbTab (tab bar with single content area, Qt backend)."""
        return YDumbTabQt(parent)

    def createSpacing(self, parent, dim: YUIDimension, stretchable: bool = False, size_px: int = 0):
        """Create a Spacing/Stretch widget.

        - `dim`: primary dimension for spacing (YUIDimension)
        - `stretchable`: expand in primary dimension when True (minimum size = `size`)
        - `size_px`: spacing size in pixels (device units, integer)
        """
        return YSpacingQt(parent, dim, stretchable, size_px)

    def createImage(self, parent, imageFileName, fallBackName=None):
        """Create an image widget.

        Args:
            parent: Parent widget or container.
            imageFileName: Path to an image file or a theme icon name.
            fallBackName: Optional label shown by text-mode backends instead of
                the image.  Ignored by GUI backends.  When omitted the basename
                of *imageFileName* is used by text-mode backends.
        """
        return YImageQt(parent, imageFileName, fallBackName=fallBackName)

    # Create a Spacing widget variant
    def createHStretch(self, parent):
        """Create a Horizontal Stretch widget."""
        return self.createSpacing(parent, YUIDimension.Horizontal, stretchable=True)
    
    def createVStretch(self, parent):
        """Create a Vertical Stretch widget."""
        return self.createSpacing(parent, YUIDimension.Vertical, stretchable=True)
    
    def createHSpacing(self, parent, size_px: int = 8):
        """Create a Horizontal Spacing widget."""
        return self.createSpacing(parent, YUIDimension.Horizontal, stretchable=False, size_px=size_px)

    def createSlider(self, parent, label: str, minVal: int, maxVal: int, initialVal: int):
        """Create a Slider widget (Qt backend)."""
        return YSliderQt(parent, label, minVal, maxVal, initialVal)
    
    def createVSpacing(self, parent, size_px: int = 16):
        """Create a Vertical Spacing widget."""
        return self.createSpacing(parent, YUIDimension.Vertical, stretchable=False, size_px=size_px)

    def createDateField(self, parent, label):
        """Create a DateField widget (Qt backend)."""
        return YDateFieldQt(parent, label)

    def createLogView(self, parent, label, visibleLines, storedLines=0,
                      focus=YLogViewFocus.HEAD, reverse=False):
        """Create a LogView widget (Qt backend).

        Parameters
        ----------
        focus : YLogViewFocus, optional
            ``HEAD`` (default) keeps the viewport at the top;
            ``TAIL`` follows the last line on every append.
        reverse : bool
            When ``True`` new lines are prepended so the display is newest-first.
        """
        return YLogViewQt(parent, label, visibleLines, storedLines,
                              focus=focus, reverse=reverse)

    def createTimeField(self, parent, label):
        """Create a TimeField widget (Qt backend)."""
        from .backends.qt import YTimeFieldQt
        try:
            return YTimeFieldQt(parent, label)
        except Exception as e:
            logging.getLogger(__name__).exception("Failed to create YTimeFieldQt: %s", e)
            raise

    def createPaned(self, parent, dimension: YUIDimension = YUIDimension.YD_HORIZ):
        """Create a Paned widget (Qt backend)."""
        from .backends.qt import YPanedQt
        try:
            return YPanedQt(parent, dimension)
        except Exception as e:
            logging.getLogger(__name__).exception("Failed to create YPanedQt: %s", e)
            raise
