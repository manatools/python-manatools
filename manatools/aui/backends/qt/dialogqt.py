# vim: set fileencoding=utf-8 :
# vim: set et ts=4 sw=4:
'''
Python manatools.aui.backends.qt contains all Qt backend classes

License: LGPLv2+

Author:  Angelo Naselli <anaselli@linux.it>

@package manatools.aui.backends.qt
'''

from PySide6 import QtWidgets, QtCore, QtGui
from ...yui_common import (
    YSingleChildContainerWidget,
    YUIDimension,
    YPropertySet,
    YProperty,
    YPropertyType,
    YUINoDialogException,
    YDialogType,
    YDialogColorMode,
    YEvent,
    YCancelEvent,
    YTimeoutEvent,
    YDialogEventQueue,
)
from .commonqt import _resolve_icon
from ... import yui as yui_mod
import os
import logging
import signal
import socket
import time


class _YDialogWakeRelay(QtCore.QObject):
    """Carries YDialogQt.wakeUp() from any thread to the GUI thread."""
    wake = QtCore.Signal()

    def __init__(self, dialog):
        super().__init__()
        self._dialog = dialog
        # Queued: the slot always runs on the thread that created the relay.
        self.wake.connect(self._on_wake, QtCore.Qt.ConnectionType.QueuedConnection)

    @QtCore.Slot()
    def _on_wake(self):
        dialog = self._dialog
        if dialog is not None and dialog._deliver_wake():
            dialog._quit_event_loop()


class YDialogQt(YDialogEventQueue, YSingleChildContainerWidget):
    """Qt6 main window wrapper that manages dialog state and default buttons."""
    _open_dialogs = []
    _FALLBACK_WIDTH_PX = 640
    _FALLBACK_HEIGHT_PX = 480
    _MAX_DIALOG_SIZE_PX = 100000
    
    def __init__(self, dialog_type=YDialogType.YMainDialog, color_mode=YDialogColorMode.YDialogNormalColor):
        self._init_event_queue()
        super().__init__()
        self._dialog_type = dialog_type
        self._color_mode = color_mode
        self._is_open = False
        self._qwidget = None
        self._qt_event_loop = None
        # created here so that it lives on the GUI thread
        self._wake_relay = _YDialogWakeRelay(self)
        # SIGINT handling state
        self._sigint_r = None
        self._sigint_w = None
        self._sigint_notifier = None
        self._prev_wakeup_fd = None
        self._prev_sigint_handler = None
        self._default_button = None
        self._requested_size = None
        YDialogQt._open_dialogs.append(self)
        self._logger = logging.getLogger(f"manatools.aui.qt.{self.__class__.__name__}")
    
    def widgetClass(self):
        return "YDialog"
    
    @staticmethod
    def currentDialog(doThrow=True):
        '''Return the currently open dialog (topmost), or raise if none.'''
        open_dialog = YDialogQt._open_dialogs[-1] if YDialogQt._open_dialogs else None
        if not open_dialog and doThrow:
            raise YUINoDialogException("No dialog is currently open")
        return open_dialog
    
    @staticmethod
    def topmostDialog(doThrow=True):
        ''' same as currentDialog '''
        return YDialogQt.currentDialog(doThrow=doThrow)
    
    def isTopmostDialog(self):
        '''Return whether this dialog is the topmost open dialog.'''
        return YDialogQt._open_dialogs[-1] == self if YDialogQt._open_dialogs else False

    def open(self):
        """
        Finalize and show the dialog in a non-blocking way.

        Matches libyui semantics: open() should only finalize and make visible.
        If the application expects blocking behavior it should call waitForEvent()
        which will start a nested event loop as required.
        """
        if not self._is_open:
            if not self._qwidget:
                self._create_backend_widget()
            
            if (self._dialog_type == YDialogType.YMainDialog
                    and yui_mod.YUI.application().fullScreen()):
                self._qwidget.showFullScreen()
            else:
                self._qwidget.show()
            self._is_open = True
            # Center popup over the parent dialog (X11 only; on Wayland move() is a no-op).
            if self._dialog_type == YDialogType.YPopupDialog:
                self._center_over_parent()
        # accept events only now: building and showing the window is not user input
        self._open_event_queue()

    def _center_over_parent(self):
        """Move this popup so it is centered above the parent dialog window.

        Works reliably on X11.  On Wayland, QWidget.move() is a no-op because
        Wayland compositors control window placement; proper Wayland centering
        requires switching popup dialogs from QMainWindow to QDialog (deferred,
        see sow/POPUP-CENTERING-TODO).  The call is safe to make on any platform
        because it is wrapped in try/except and never raises.
        """
        try:
            open_list = YDialogQt._open_dialogs
            idx = open_list.index(self)
            if idx <= 0:
                return
            parent_dlg = open_list[idx - 1]
            parent_win = getattr(parent_dlg, "_qwidget", None)
            if parent_win is None:
                return
            # Ensure Qt has processed pending layout / show events so geometry() is valid.
            QtWidgets.QApplication.processEvents()
            parent_geo = parent_win.geometry()
            my_geo = self._qwidget.geometry()
            new_x = parent_geo.x() + (parent_geo.width()  - my_geo.width())  // 2
            new_y = parent_geo.y() + (parent_geo.height() - my_geo.height()) // 2
            # Clip to available screen area so the popup does not go off-screen.
            screen = self._qwidget.screen()
            if screen is None:
                screen = parent_win.screen()
            if screen is not None:
                avail = screen.availableGeometry()
                new_x = max(avail.x(), min(new_x, avail.x() + avail.width()  - my_geo.width()))
                new_y = max(avail.y(), min(new_y, avail.y() + avail.height() - my_geo.height()))
            self._qwidget.move(new_x, new_y)
        except Exception:
            self._logger.debug("_center_over_parent failed (best-effort)", exc_info=True)
     
    def isOpen(self):
         return self._is_open

    def activate(self) -> bool:
        """Restore and focus this dialog if it is open."""
        if not self._is_open or self._qwidget is None:
            return False
        if self._qwidget.isMinimized():
            self._qwidget.setWindowState(
                self._qwidget.windowState() & ~QtCore.Qt.WindowState.WindowMinimized
            )
        self._qwidget.raise_()
        self._qwidget.activateWindow()
        return True

    @staticmethod
    def _normalize_dialog_size(value, fallback):
        """Return a strictly positive integer size in pixels."""
        try:
            size = int(value)
        except Exception:
            size = 0
        if size <= 0:
            return int(fallback)
        return size

    @classmethod
    def _parse_size_input(cls, width, height):
        """Validate setSize() inputs and return a tuple (width, height) or None."""
        for value in (width, height):
            if isinstance(value, bool) or not isinstance(value, int):
                return None
        if width <= 0 or height <= 0:
            return None
        if width > cls._MAX_DIALOG_SIZE_PX or height > cls._MAX_DIALOG_SIZE_PX:
            return None
        return (int(width), int(height))

    def _minimum_dialog_size(self):
        """Return effective dialog minimum size as (width, height)."""
        min_w = 1
        min_h = 1
        if self._qwidget is not None:
            try:
                min_w = max(min_w, int(self._qwidget.minimumWidth()))
            except Exception:
                pass
            try:
                min_h = max(min_h, int(self._qwidget.minimumHeight()))
            except Exception:
                pass
            try:
                hint = self._qwidget.minimumSizeHint()
                if hint is not None and hint.isValid():
                    min_w = max(min_w, int(hint.width()))
                    min_h = max(min_h, int(hint.height()))
            except Exception:
                pass

        try:
            declared = self._find_declared_min_size(self.child())
        except Exception:
            declared = None
        if declared:
            try:
                min_w = max(min_w, int(declared[0]))
                min_h = max(min_h, int(declared[1]))
            except Exception:
                pass
        return (max(1, min_w), max(1, min_h))

    def _apply_requested_size(self):
        """Apply a pending setSize() request respecting minimum constraints."""
        if self._qwidget is None or self._requested_size is None:
            return
        req_w, req_h = self._requested_size
        min_w, min_h = self._minimum_dialog_size()
        target_w = max(req_w, min_w)
        target_h = max(req_h, min_h)
        try:
            self._qwidget.resize(int(target_w), int(target_h))
        except Exception:
            self._logger.exception("Failed to apply dialog size request")

    def setSize(self, w, h):
        """Request a dialog size in pixels; invalid values are ignored."""
        parsed = self._parse_size_input(w, h)
        if parsed is None:
            self._logger.warning("Ignoring invalid setSize(%r, %r) request", w, h)
            return
        self._requested_size = parsed
        if self._qwidget is not None:
            self._apply_requested_size()

    def width(self):
        """Return the current dialog width in pixels as a positive int."""
        candidates = []
        if self._qwidget is not None:
            try:
                candidates.append(self._qwidget.width())
            except Exception:
                pass
            try:
                candidates.append(self._qwidget.geometry().width())
            except Exception:
                pass
            try:
                hint = self._qwidget.sizeHint()
                if hint is not None:
                    candidates.append(hint.width())
            except Exception:
                pass
            try:
                min_hint = self._qwidget.minimumSizeHint()
                if min_hint is not None:
                    candidates.append(min_hint.width())
            except Exception:
                pass

        for value in candidates:
            normalized = self._normalize_dialog_size(value, 0)
            if normalized > 0:
                return normalized

        declared = self._find_declared_min_size(self.child())
        if declared:
            return self._normalize_dialog_size(declared[0], self._FALLBACK_WIDTH_PX)
        return self._FALLBACK_WIDTH_PX

    def height(self):
        """Return the current dialog height in pixels as a positive int."""
        candidates = []
        if self._qwidget is not None:
            try:
                candidates.append(self._qwidget.height())
            except Exception:
                pass
            try:
                candidates.append(self._qwidget.geometry().height())
            except Exception:
                pass
            try:
                hint = self._qwidget.sizeHint()
                if hint is not None:
                    candidates.append(hint.height())
            except Exception:
                pass
            try:
                min_hint = self._qwidget.minimumSizeHint()
                if min_hint is not None:
                    candidates.append(min_hint.height())
            except Exception:
                pass

        for value in candidates:
            normalized = self._normalize_dialog_size(value, 0)
            if normalized > 0:
                return normalized

        declared = self._find_declared_min_size(self.child())
        if declared:
            return self._normalize_dialog_size(declared[1], self._FALLBACK_HEIGHT_PX)
        return self._FALLBACK_HEIGHT_PX
    
    def _get_parent_qwidget(self):
        """Return the Qt widget of the dialog directly below this one in the stack.

        Used to parent popup QDialog instances to their logical owner window so
        that they are mapped as XCB transient-for children rather than standalone
        top-level windows (see _create_backend_widget docstring).
        """
        open_list = YDialogQt._open_dialogs
        try:
            idx = open_list.index(self)
        except ValueError:
            return None
        if idx > 0:
            parent_dlg = open_list[idx - 1]
            return getattr(parent_dlg, "_qwidget", None)
        return None

    def destroy(self, doThrow=True):
        self._clear_default_button()
        self._close_event_queue()
        if self._qwidget:
            widget = self._qwidget
            self._qwidget = None
            widget.close()
            if self._dialog_type == YDialogType.YPopupDialog:
                # QDialog is parented to the main window; Qt keeps the C++ object
                # alive until the parent is destroyed unless we explicitly schedule
                # deletion.  deleteLater() queues deletion for the next event-loop
                # cycle, preventing unbounded memory accumulation.
                widget.deleteLater()
        self._is_open = False
        if self in YDialogQt._open_dialogs:
            YDialogQt._open_dialogs.remove(self)
        return True
    
    @classmethod
    def deleteTopmostDialog(cls, doThrow=True):
        if cls._open_dialogs:
            dialog = cls._open_dialogs[-1]
            return dialog.destroy(doThrow)
        return False

    @classmethod
    def deleteAllDialogs(cls, doThrow=True):
        """Delete all open dialogs (best-effort)."""
        ok = True
        try:
            while cls._open_dialogs:
                try:
                    dlg = cls._open_dialogs[-1]
                    dlg.destroy(doThrow)
                except Exception:
                    ok = False
                    try:
                        cls._open_dialogs.pop()
                    except Exception:
                        break
        except Exception:
            ok = False
        return ok
    
    @classmethod
    def currentDialog(cls, doThrow=True):
        if not cls._open_dialogs:
            if doThrow:
                raise YUINoDialogException("No dialog open")
            return None
        return cls._open_dialogs[-1]

    def setDefaultButton(self, button):
        """Set or clear the default push button for this dialog."""
        if button is None:
            self._clear_default_button()
            return True
        try:
            if button.widgetClass() != "YPushButton":
                raise ValueError("Default button must be a YPushButton")
        except Exception:
            self._logger.error("Invalid widget passed to setDefaultButton", exc_info=True)
            return False
        try:
            dlg = button.findDialog() if hasattr(button, "findDialog") else None
        except Exception:
            dlg = None
        if dlg not in (None, self):
            self._logger.error("Refusing to reuse a button owned by a different dialog")
            return False
        try:
            button.setDefault(True)
        except Exception:
            self._logger.exception("Failed to flag button as default")
            return False
        return True
    
    def _create_backend_widget(self):
        """Create the Qt window and initialize title, icon, content, and initial size.

        Popup dialogs use QDialog parented to the current main window.  This is
        critical on Qt/XCB and XWayland: a standalone QMainWindow is mapped as a
        full top-level XCB window.  When such a window is destroyed, the XCB
        platform layer flushes and may rebuild its internal screen-sibling list,
        leaving QScreen::virtualSiblings() in an inconsistent state for sibling
        windows.  Any subsequent Qt operation that queries screen geometry
        (tooltip positioning, font-DPI calculations, window placement) then
        crashes with SIGSEGV deep inside the C++ platform code.  A QDialog
        parented to a QMainWindow is mapped as an XCB transient-for window and
        is NOT a standalone top-level; its destruction does not trigger a screen
        topology flush, so the parent window's screen state remains valid.

        Main dialogs keep QMainWindow for full application-window behaviour
        (menu bar, status bar, title bar controls).
        """
        if self._dialog_type == YDialogType.YPopupDialog:
            # Popup: transient child window; see docstring for the crash rationale.
            parent_widget = self._get_parent_qwidget()
            self._qwidget = QtWidgets.QDialog(parent_widget)
            # ESC on QDialog triggers reject(), which may not pass through
            # closeEvent on all Qt/WM combinations. Hook rejected() directly
            # so waitForEvent() always receives a YCancelEvent.
            self._qwidget.rejected.connect(self._on_popup_rejected)
        else:
            self._qwidget = QtWidgets.QMainWindow()
        # Determine window title:from YApplicationQt instance stored on the YUI backend
        title = "Manatools Qt Dialog"
        
        try:
            appobj = yui_mod.YUI.ui().application()
            atitle = appobj.applicationTitle()
            if atitle:
                title = atitle
            # try to obtain a resolved QIcon from the application backend if available
            app_qicon = None
            if appobj:
                # prefer cached Qt icon if set by setApplicationIcon
                app_qicon = getattr(appobj, "_qt_icon", None)
                # otherwise try to resolve applicationIcon string on the fly
                if not app_qicon:
                    try:
                        icon_spec = appobj.applicationIcon()
                        if icon_spec:
                            app_qicon = _resolve_icon(icon_spec)
                    except Exception:
                        pass
            # if we have a qicon, set it on the QApplication and the new window
            if app_qicon:
                try:
                    qapp = QtWidgets.QApplication.instance()
                    if qapp:
                        qapp.setWindowIcon(app_qicon)
                except Exception:
                    pass
            # store resolved qicon locally to apply to this window
            _resolved_qicon = app_qicon
        except Exception:
            # ignore and keep default
            _resolved_qicon = None

        self._qwidget.setWindowTitle(title)
        try:
            if _resolved_qicon:
                self._qwidget.setWindowIcon(_resolved_qicon)
        except Exception:
            pass

        if self._dialog_type == YDialogType.YPopupDialog:
            # QDialog: set the layout directly on the dialog widget.
            # There is no central widget or menu bar; all content goes in one VBox.
            if self.child():
                layout = QtWidgets.QVBoxLayout(self._qwidget)
                layout.setSizeConstraint(QtWidgets.QLayout.SetMinimumSize)
                layout.addWidget(self.child().get_backend_widget())
        else:
            # QMainWindow: content lives inside a central widget so that the menu
            # bar and status bar are properly separated from the content area.
            central_widget = QtWidgets.QWidget()
            self._qwidget.setCentralWidget(central_widget)
            if self.child():
                layout = QtWidgets.QVBoxLayout(central_widget)
                layout.setSizeConstraint(QtWidgets.QLayout.SetMinimumSize)
                layout.addWidget(self.child().get_backend_widget())

        try:
            self._apply_initial_size()
        except Exception:
            self._logger.exception("Failed to apply initial dialog size", exc_info=True)
        try:
            self._apply_requested_size()
        except Exception:
            self._logger.exception("Failed to apply requested initial dialog size", exc_info=True)
        
        self._backend_widget = self._qwidget
        self._qwidget.closeEvent = self._on_close_event
        shortcut = QtGui.QShortcut(
            QtGui.QKeySequence(QtCore.Qt.Key.Key_F11), self._qwidget
        )
        shortcut.setContext(QtCore.Qt.ShortcutContext.WindowShortcut)
        shortcut.activated.connect(yui_mod.YUI.application().toggleFullScreen)
        self._fullscreen_shortcut = shortcut
        # Use _set_backend_enabled instead of calling setEnabled() directly on
        # _backend_widget.  For YMainDialog, _set_backend_enabled only touches
        # centralWidget()/menuBar() and never disables the QMainWindow itself.
        # Calling QMainWindow.setEnabled(False) here would prevent later calls
        # to centralWidget().setEnabled(True) from making the window interactive
        # again, because Qt keeps the parent's disabled state as a hard block.
        self._set_backend_enabled(bool(self._enabled))
        try:
            self._logger.debug("_create_backend_widget: <%s>", self.debugLabel())
        except Exception:
            pass

    def _apply_initial_size(self):
        """Apply initial size policy based on dialog type and content hints.

        Main dialogs: do NOT force an arbitrary size.  The central-widget layout
        uses SetMinimumSize, so Qt will automatically enforce the minimum size
        demanded by all child widgets (including the YAlignmentQt created by
        createMinSize).  Calling resize() with a hard-coded value smaller than
        the content minimum would just produce a clipped window at startup.

        Popup dialogs: size to content via adjustSize() + sizeHint().
        """
        if getattr(self, "_qwidget", None) is None:
            return

        if self._dialog_type == YDialogType.YMainDialog:
            # Nothing to do: SetMinimumSize constraint on the layout automatically
            # sizes the window to at least the layout's minimumSizeHint().
            return

        # Popup: if a MinSize alignment exists in the logical child tree,
        # treat it as a lower bound (minimum), not as a forced fixed size.
        # This prevents clipping controls in dialogs whose natural size is
        # larger than the declared minimum.
        declared_w = 0
        declared_h = 0
        try:
            declared = self._find_declared_min_size(self.child())
        except Exception:
            declared = None
        if declared:
            try:
                w, h = int(declared[0]), int(declared[1])
                if w > 0 and h > 0:
                    declared_w, declared_h = w, h
                    self._qwidget.setMinimumSize(w, h)
                    self._logger.debug("Applied popup minimum from declared MinSize: %sx%s", w, h)
            except Exception:
                self._logger.exception("Failed to apply declared popup MinSize", exc_info=True)

        # Popup: derive initial size from content to better match GTK behavior.
        try:
            self._qwidget.adjustSize()
        except Exception:
            self._logger.exception("adjustSize failed for popup dialog", exc_info=True)

        try:
            hint = self._qwidget.minimumSizeHint()
            pref = self._qwidget.sizeHint()
            if hint is not None and hint.isValid():
                target_w = max(int(hint.width()), int(declared_w))
                target_h = max(int(hint.height()), int(declared_h))
                # The preferred size is the content size adjustSize() already
                # produced; the minimum alone under-reserves height-for-width
                # children (e.g. an auto-scaled banner image).
                if pref is not None and pref.isValid():
                    target_w = max(target_w, int(pref.width()))
                    target_h = max(target_h, int(pref.height()))
                self._qwidget.resize(target_w, target_h)
                self._logger.debug("Applied popup size from sizeHint/min: %sx%s", target_w, target_h)
        except Exception:
            self._logger.exception("Failed to apply popup sizeHint", exc_info=True)

    def _find_declared_min_size(self, root):
        """Return the largest declared MinSize (width, height) in logical subtree.

        Alignment widgets created by createMinSize carry `_min_width_px` and
        `_min_height_px`. For popups we treat these as an explicit caller hint.
        """
        if root is None:
            return None

        best_w = 0
        best_h = 0
        stack = [root]
        while stack:
            node = stack.pop()
            try:
                mw = int(getattr(node, "_min_width_px", 0) or 0)
            except Exception:
                mw = 0
            try:
                mh = int(getattr(node, "_min_height_px", 0) or 0)
            except Exception:
                mh = 0

            if mw > 0 and mh > 0:
                best_w = max(best_w, mw)
                best_h = max(best_h, mh)

            try:
                if node.hasChildren():
                    for ch in node.childrenBegin():
                        stack.append(ch)
            except Exception:
                continue

        if best_w > 0 and best_h > 0:
            return (best_w, best_h)
        return None
    
    def setVisible(self, visible: bool = True):
        """Show or hide the dialog window.

        Delegates to the underlying Qt widget (QMainWindow for main dialogs,
        QDialog for popups) and keeps the YWidget logical visibility flag in
        sync via the base-class call.  If the backend window has not been
        created yet the flag is stored and applied the next time the window
        is realised.
        """
        super().setVisible(visible)
        try:
            if getattr(self, "_qwidget", None) is not None:
                self._qwidget.setVisible(bool(visible))
                self._logger.debug(
                    "setVisible(%s) applied to dialog <%s>",
                    visible, self.debugLabel())
        except Exception:
            self._logger.exception(
                "setVisible(%s) failed for dialog <%s>",
                visible, self.debugLabel())

    def _set_backend_enabled(self, enabled):
        """Enable/disable the dialog window and propagate to logical child widgets.

        For main dialogs the Qt window is disabled by acting on its parts
        (central widget and menu bar) rather than on the QMainWindow itself.
        Calling QMainWindow.setEnabled() propagates the state to *every*
        descendant widget including child QDialog windows, which would
        inadvertently disable any open popup.  Targeting only the central widget
        and the menu bar achieves the same visible effect (greyed-out content,
        non-interactive menus) without touching sibling dialog windows.

        For popup dialogs (QDialog) setEnabled() is called directly on the
        widget, so an explicit setEnabled(False) on the popup always works.
        """
        try:
            qw = getattr(self, "_qwidget", None)
            if qw is not None:
                if self._dialog_type == YDialogType.YMainDialog:
                    # Disable/enable only the parts owned by this window so that
                    # child QDialog windows are never touched by the propagation.
                    try:
                        central = qw.centralWidget()
                        if central is not None:
                            central.setEnabled(bool(enabled))
                    except Exception:
                        pass
                    try:
                        mb = qw.menuBar()
                        if mb:
                            mb.setEnabled(bool(enabled))
                    except Exception:
                        pass
                else:
                    qw.setEnabled(bool(enabled))
        except Exception:
            pass
        # propagate logical enabled state to contained YWidget(s)
        try:
            if self.child():
                try:
                    self.child().setEnabled(enabled)
                except Exception:
                    pass
        except Exception:
            pass

    def _on_close_event(self, event):
        self._is_open = False
        # Post a cancel event so waitForEvent returns a YCancelEvent when the user
        # closes the window with the window manager 'X' button.
        try:
            self._post_event(YCancelEvent())
        except Exception:
            pass
        # Do not call destroy() from closeEvent: destroy() itself calls
        # QMainWindow.close(), which re-enters Qt close/hide handling and can
        # crash on popup teardown. The caller that receives YCancelEvent is
        # responsible for invoking destroy()/close() once the event loop exits.
        event.accept()

    def _on_popup_rejected(self):
        """Handle QDialog reject path (typically ESC key on popup dialogs)."""
        self._is_open = False
        try:
            self._post_event(YCancelEvent())
        except Exception:
            pass
    
    def _post_event(self, event):
        """Internal: queue an event and quit the local event loop if running.

        GUI thread only; other threads use wakeUp().
        """
        if self._queue_event(event):
            self._quit_event_loop()

    def _quit_event_loop(self):
        loop = self._qt_event_loop
        if loop is not None and loop.isRunning():
            loop.quit()

    def _process_pending_events(self):
        app = QtWidgets.QApplication.instance()
        if app:
            app.processEvents()

    def waitForEvent(self, timeout_millisec=0):
        """
        Ensure dialog is finalized/open, then run a nested Qt QEventLoop until an
        event is posted or timeout occurs. Returns a YEvent (YWidgetEvent, YTimeoutEvent, ...).

        Events are queued per dialog: an event already pending (for instance
        input made while the application was busy) is returned at once, one
        per call, oldest first.  A timeout is reported only if nothing else
        happened.

        If the application called open() previously this will just block until an event.
        If open() was not called, it will finalize and show the dialog here (so creation
        followed by immediate waitForEvent behaves like libyui).
        """
        # Ensure dialog is created and visible (finalize if needed)
        if not self._qwidget:
            self.open()

        deadline = None
        if timeout_millisec and timeout_millisec > 0:
            deadline = time.monotonic() + timeout_millisec / 1000.0

        with self._dispatching():
            while True:
                # give Qt a chance to process pending show/layout events; input
                # queued while the application was busy is posted here
                self._process_pending_events()
                ev = self._pop_event()
                if ev is not None:
                    return ev

                remaining = None
                if deadline is not None:
                    remaining = int((deadline - time.monotonic()) * 1000)
                    if remaining <= 0:
                        return YTimeoutEvent()

                self._run_event_loop(remaining)

                ev = self._pop_event()
                if ev is not None:
                    return ev
                if not self._events_dropped:
                    return YEvent()
                # the loop was woken only by stale events: keep waiting

    def _run_event_loop(self, timeout_millisec):
        """Run a nested QEventLoop until an event is posted or the timeout expires."""
        loop = QtCore.QEventLoop()
        self._qt_event_loop = loop

        timer = None
        if timeout_millisec is not None:
            timer = QtCore.QTimer()
            timer.setSingleShot(True)
            def on_timeout():
                # a timeout never displaces an event posted in the same pass
                self._queue_timeout_if_idle()
                if loop.isRunning():
                    loop.quit()
            timer.timeout.connect(on_timeout)
            timer.start(timeout_millisec)

        # Robust SIGINT (Ctrl-C) handling: use wakeup fd + QSocketNotifier to exit loop
        self._setup_sigint_notifier(loop)

        # PySide6 / Qt6 uses exec()
        loop.exec()

        # cleanup
        if timer and timer.isActive():
            timer.stop()
        # teardown SIGINT notifier and restore previous wakeup fd
        self._teardown_sigint_notifier()
        self._qt_event_loop = None

    def pollEvent(self):
        """
        Process pending Qt events once and return the oldest queued event, or
        None.  Never blocks.
        """
        if not self._qwidget:
            self.open()
        with self._dispatching():
            self._process_pending_events()
        return self._pop_event()

    def wakeUp(self):
        """
        Wake the event loop: the running waitForEvent() returns a
        YTimeoutEvent now, or, if no wait is running, the next
        waitForEvent()/pollEvent() returns one at once.

        - Safe to call from any thread: it is the only such dialog method.
          Typical use: a worker or D-Bus callback puts data in the
          application's own queue, then calls wakeUp(); the GUI thread
          drains that queue on TimeoutEvent.
        - Does nothing if another event is already queued: that event comes
          first.
        - Several calls before the next wait coalesce into one YTimeoutEvent,
          so drain the whole application queue on each timeout (or call
          wakeUp() again if items are left).
        - No-op, never raises, on a dialog that is not open.
        """
        try:
            if self._request_wake():
                self._wake_relay.wake.emit()
        except Exception:
            self._logger.debug("wakeUp failed", exc_info=True)

    def _setup_sigint_notifier(self, loop):
        """Install a wakeup fd and QSocketNotifier to gracefully quit on Ctrl-C."""
        try:
            # non-blocking socket pair rather than a pipe: on Windows both
            # signal.set_wakeup_fd and QSocketNotifier only accept sockets
            rsock, wsock = socket.socketpair()
            rsock.setblocking(False)
            wsock.setblocking(False)
            prev = None
            try:
                # store previous wakeup fd to restore later
                prev = signal.set_wakeup_fd(wsock.fileno())
            except Exception:
                prev = None
            self._sigint_r = rsock
            self._sigint_w = wsock
            self._prev_wakeup_fd = prev
            # install a noop SIGINT handler to prevent KeyboardInterrupt
            try:
                self._prev_sigint_handler = signal.getsignal(signal.SIGINT)
            except Exception:
                self._prev_sigint_handler = None
            try:
                def _noop_sigint(_sig, _frm):
                    # no-op; wakeup fd + notifier will handle termination
                    pass
                signal.signal(signal.SIGINT, _noop_sigint)
            except Exception:
                pass
            # notifier to watch read end
            notifier = QtCore.QSocketNotifier(self._sigint_r.fileno(), QtCore.QSocketNotifier.Read)
            def _on_readable():
                try:
                    # drain bytes written by signal module
                    while True:
                        try:
                            if not self._sigint_r.recv(1024):
                                break
                        except BlockingIOError:
                            break
                        except KeyboardInterrupt:
                            # suppress default Ctrl-C exception; we'll quit gracefully
                            break
                        except Exception:
                            break
                except Exception:
                    pass
                # Post cancel event and quit the loop
                try:
                    self._post_event(YCancelEvent())
                except Exception:
                    pass
                try:
                    if loop is not None and loop.isRunning():
                        loop.quit()
                except Exception:
                    pass
            notifier.activated.connect(_on_readable)
            self._sigint_notifier = notifier
        except Exception:
            # fall back: plain signal handler attempting to quit
            def _on_sigint(_sig, _frm):
                try:
                    self._post_event(YCancelEvent())
                except Exception:
                    pass
                try:
                    if loop is not None and loop.isRunning():
                        loop.quit()
                except Exception:
                    pass
            try:
                signal.signal(signal.SIGINT, _on_sigint)
            except Exception:
                pass

    def _teardown_sigint_notifier(self):
        """Remove SIGINT notifier and restore previous wakeup fd."""
        try:
            if self._sigint_notifier is not None:
                try:
                    self._sigint_notifier.setEnabled(False)
                except Exception:
                    pass
                self._sigint_notifier = None
        except Exception:
            pass
        try:
            if self._sigint_r is not None:
                try:
                    self._sigint_r.close()
                except Exception:
                    pass
                self._sigint_r = None
            if self._sigint_w is not None:
                try:
                    self._sigint_w.close()
                except Exception:
                    pass
                self._sigint_w = None
        except Exception:
            pass
        try:
            # restore previous wakeup fd
            if self._prev_wakeup_fd is not None:
                try:
                    signal.set_wakeup_fd(self._prev_wakeup_fd)
                except Exception:
                    pass
            else:
                # reset to default (no wakeup fd)
                try:
                    signal.set_wakeup_fd(-1)
                except Exception:
                    pass
        except Exception:
            pass
        # restore previous SIGINT handler
        try:
            if self._prev_sigint_handler is not None:
                try:
                    signal.signal(signal.SIGINT, self._prev_sigint_handler)
                except Exception:
                    pass
            else:
                try:
                    signal.signal(signal.SIGINT, signal.default_int_handler)
                except Exception:
                    pass
        except Exception:
            pass

    def _register_default_button(self, button):
        """Ensure only one Qt push button is tracked as default."""
        if getattr(self, "_default_button", None) == button:
            return
        if getattr(self, "_default_button", None) is not None:
            try:
                self._default_button._apply_default_state(False, notify_dialog=False)
            except Exception:
                self._logger.exception("Failed to clear previous default button")
        self._default_button = button

    def _unregister_default_button(self, button):
        """Drop reference when the dialog loses its default button."""
        if getattr(self, "_default_button", None) == button:
            self._default_button = None

    def _clear_default_button(self):
        """Clear existing default button, if any."""
        if getattr(self, "_default_button", None) is not None:
            try:
                self._default_button._apply_default_state(False, notify_dialog=False)
            except Exception:
                self._logger.exception("Failed to reset default button state")
            self._default_button = None

