# vim: set fileencoding=utf-8 :
# vim: set et ts=4 sw=4:
'''
Python manatools.aui.backends.gtk contains all GTK backend classes

License: LGPLv2+

Author:  Angelo Naselli <anaselli@linux.it>

@package manatools.aui.backends.gtk
'''

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
from gi.repository import Gtk, Gdk, GObject, GdkPixbuf, GLib
import cairo
import threading
import os
import time
import logging
from ...yui_common import *
from ... import yui as yui_mod


class _YDialogMeasureWindow(Gtk.Window):
    """Gtk.Window subclass delegating size measurement to YDialogGtk."""

    def __init__(self, owner, title=""):
        """Initialize the measuring window.

        Args:
            owner: Owning YDialogGtk instance.
            title: Initial window title.
        """
        super().__init__(title=title)
        self._owner = owner

    def do_measure(self, orientation, for_size):
        """GTK4 virtual method for size measurement.

        Args:
            orientation: Gtk.Orientation (HORIZONTAL or VERTICAL)
            for_size: Size in the opposite orientation (-1 if not constrained)

        Returns:
            tuple: (minimum_size, natural_size, minimum_baseline, natural_baseline)
        """
        try:
            return self._owner.do_measure(orientation, for_size)
        except Exception:
            self._owner._logger.exception("Dialog backend do_measure delegation failed", exc_info=True)
            return (0, 0, -1, -1)


class YDialogGtk(YDialogEventQueue, YSingleChildContainerWidget):
    """Gtk4 dialog window with nested-loop event handling and default button support."""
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
        self._window = None
        self._glib_loop = None
        self._default_button = None
        self._default_key_controller = None
        self._content_widget = None
        self._requested_size = None
        self._last_size = None
        YDialogGtk._open_dialogs.append(self)
        self._logger = logging.getLogger(f"manatools.aui.gtk.{self.__class__.__name__}")
    
    def widgetClass(self):
        return "YDialog"
    
    @staticmethod
    def currentDialog(doThrow=True):
        open_dialog = YDialogGtk._open_dialogs[-1] if YDialogGtk._open_dialogs else None
        if not open_dialog and doThrow:
            raise YUINoDialogException("No dialog is currently open")
        return open_dialog

    @staticmethod
    def topmostDialog(doThrow=True):
        ''' same as currentDialog '''
        return YDialogGtk.currentDialog(doThrow=doThrow)
    
    def isTopmostDialog(self):
        '''Return whether this dialog is the topmost open dialog.'''
        return YDialogGtk._open_dialogs[-1] == self if YDialogGtk._open_dialogs else False

    def open(self):
        # Finalize and show the dialog in a non-blocking way.
        if not self._is_open:
            if not self._window:
                self._create_backend_widget()
            if (self._dialog_type == YDialogType.YMainDialog
                    and yui_mod.YUI.application().fullScreen()):
                self._window.fullscreen()
            # in Gtk4, show_all is not recommended; use present() or show
            try:
                self._window.present()
            except Exception:
                try:
                    self._window.show()
                except Exception:
                    pass
            self._is_open = True
        # accept events only now: presenting the window auto-selects the first
        # row of list boxes, which is not user input
        self._open_event_queue()
    
    def isOpen(self):
        return self._is_open

    def activate(self) -> bool:
        """Present this dialog if it is open."""
        if not self._is_open or self._window is None:
            return False
        self._window.present()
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
        declared = self._declared_min_size()
        if declared:
            try:
                min_w = max(min_w, int(declared[0]))
                min_h = max(min_h, int(declared[1]))
            except Exception:
                pass

        if self._window is not None:
            try:
                hmin = self._window.measure(Gtk.Orientation.HORIZONTAL, -1)[0]
                min_w = max(min_w, int(hmin))
            except Exception:
                pass
            try:
                vmin = self._window.measure(Gtk.Orientation.VERTICAL, -1)[0]
                min_h = max(min_h, int(vmin))
            except Exception:
                pass
        return (max(1, min_w), max(1, min_h))

    def _apply_requested_size(self):
        """Apply a pending setSize() request respecting minimum constraints."""
        if self._window is None or self._requested_size is None:
            return
        req_w, req_h = self._requested_size
        min_w, min_h = self._minimum_dialog_size()
        target_w = max(req_w, min_w)
        target_h = max(req_h, min_h)
        try:
            self._window.set_default_size(int(target_w), int(target_h))
        except Exception:
            self._logger.exception("Failed to apply dialog size request", exc_info=True)

    def setSize(self, w, h):
        """Request a dialog size in pixels; invalid values are ignored."""
        parsed = self._parse_size_input(w, h)
        if parsed is None:
            self._logger.warning("Ignoring invalid setSize(%r, %r) request", w, h)
            return
        self._requested_size = parsed
        if self._window is not None:
            self._apply_requested_size()

    def _declared_min_size(self):
        """Return the largest declared MinSize (width, height) in the dialog subtree."""
        root = self.child()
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

    def width(self):
        """Return the current dialog width in pixels as a positive int."""
        candidates = []
        if self._window is not None:
            try:
                candidates.append(self._window.get_width())
            except Exception:
                pass
            try:
                default_size = self._window.get_default_size()
                if isinstance(default_size, tuple) and len(default_size) == 2:
                    candidates.append(default_size[0])
            except Exception:
                pass
        elif self._last_size is not None:
            candidates.append(self._last_size[0])

        for value in candidates:
            normalized = self._normalize_dialog_size(value, 0)
            if normalized > 0:
                return normalized

        declared = self._declared_min_size()
        if declared:
            return self._normalize_dialog_size(declared[0], self._FALLBACK_WIDTH_PX)
        return self._FALLBACK_WIDTH_PX

    def height(self):
        """Return the current dialog height in pixels as a positive int."""
        candidates = []
        if self._window is not None:
            try:
                candidates.append(self._window.get_height())
            except Exception:
                pass
            try:
                default_size = self._window.get_default_size()
                if isinstance(default_size, tuple) and len(default_size) == 2:
                    candidates.append(default_size[1])
            except Exception:
                pass
        elif self._last_size is not None:
            candidates.append(self._last_size[1])

        for value in candidates:
            normalized = self._normalize_dialog_size(value, 0)
            if normalized > 0:
                return normalized

        declared = self._declared_min_size()
        if declared:
            return self._normalize_dialog_size(declared[1], self._FALLBACK_HEIGHT_PX)
        return self._FALLBACK_HEIGHT_PX
    
    def destroy(self, doThrow=True):
        self._clear_default_button()
        self._close_event_queue()
        if self._window:
            # Keep the size readable after the window is gone: callers query
            # width()/height() once they get the cancel event.
            self._last_size = (self.width(), self.height())
            try:
                self._window.destroy()
            except Exception:
                try:
                    self._window.close()
                except Exception:
                    pass
            self._window = None
        self._is_open = False
        if self in YDialogGtk._open_dialogs:
            YDialogGtk._open_dialogs.remove(self)
        
        # Stop GLib main loop if no dialogs left (nested loops only)
        if not YDialogGtk._open_dialogs:
            try:
                if self._glib_loop and self._glib_loop.is_running():
                    self._glib_loop.quit()
            except Exception:
                pass
        return True

    def _post_event(self, event):
        """Internal: queue an event and quit the local GLib.MainLoop if running.

        GUI thread only; other threads use wakeUp().
        """
        if self._queue_event(event):
            self._quit_event_loop()

    def _quit_event_loop(self):
        loop = self._glib_loop
        if loop is not None and loop.is_running():
            try:
                loop.quit()
            except Exception:
                pass

    def _process_pending_events(self):
        # Gtk.events_pending()/Gtk.main_iteration() do not exist in GTK4; use MainContext iteration.
        try:
            ctx = GLib.MainContext.default()
            while ctx.pending():
                ctx.iteration(False)
        except Exception:
            # be defensive if API differs on some bindings
            pass

    def waitForEvent(self, timeout_millisec=0):
        """
        Run a GLib.MainLoop until an event is posted or timeout occurs.
        Returns a YEvent (YWidgetEvent, YTimeoutEvent, ...).

        Events are queued per dialog: an event already pending (for instance
        input made while the application was busy) is returned at once, one
        per call, oldest first.  A timeout is reported only if nothing else
        happened.
        """
        # Ensure dialog is finalized/open (finalize if caller didn't call open()),
        # unless it was closed with events still to deliver (e.g. the cancel).
        if not self.isOpen() and not self._has_pending_events():
            self.open()

        deadline = None
        if timeout_millisec and timeout_millisec > 0:
            deadline = time.monotonic() + timeout_millisec / 1000.0

        with self._dispatching():
            while True:
                # Let GTK/GLib process pending events (show/layout) before entering nested loop;
                # input queued while the application was busy is posted here.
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
        """Run a nested GLib.MainLoop until an event is posted or the timeout expires."""
        self._glib_loop = GLib.MainLoop()

        def on_timeout():
            # a timeout never displaces an event posted in the same pass
            try:
                self._queue_timeout_if_idle()
            except Exception:
                pass
            # mark timeout id consumed so cleanup won't try to remove it again
            self._timeout_id = None
            self._quit_event_loop()
            return False  # don't repeat

        self._timeout_id = None
        if timeout_millisec is not None:
            self._timeout_id = GLib.timeout_add(timeout_millisec, on_timeout)

        # Handle Ctrl-C gracefully: add a GLib SIGINT source to quit the loop and post CancelEvent
        self._sigint_source_id = None
        try:
            def _on_sigint(*_args):
                try:
                    self._post_event(YCancelEvent())
                except Exception:
                    pass
                self._quit_event_loop()
                return True
            # GLib.unix_signal_add is available on Linux; use default priority
            if hasattr(GLib, 'unix_signal_add'):
                self._sigint_source_id = GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, 2, _on_sigint)  # 2 = SIGINT
        except Exception:
            self._sigint_source_id = None

        # run nested loop; suppress KeyboardInterrupt raised by GI fallback on exit
        try:
            self._glib_loop.run()
        except KeyboardInterrupt:
            # Convert to a cancel event and continue cleanup
            try:
                self._post_event(YCancelEvent())
            except Exception:
                pass

        # cleanup
        if self._timeout_id:
            try:
                GLib.source_remove(self._timeout_id)
            except Exception:
                pass
            self._timeout_id = None
        # remove SIGINT source if installed
        try:
            if self._sigint_source_id:
                GLib.source_remove(self._sigint_source_id)
        except Exception:
            pass
        self._sigint_source_id = None
        self._glib_loop = None

    def pollEvent(self):
        """
        Process pending GLib events once and return the oldest queued event,
        or None.  Never blocks.
        """
        if not self.isOpen() and not self._has_pending_events():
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
                GLib.idle_add(self._on_wake_idle)
        except Exception:
            self._logger.debug("wakeUp failed", exc_info=True)

    def _on_wake_idle(self):
        if self._deliver_wake():
            self._quit_event_loop()
        return False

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
            self._logger.error("Refusing to set a default button owned by another dialog")
            return False
        try:
            button.setDefault(True)
        except Exception:
            self._logger.exception("Failed to activate default button")
            return False
        return True

    def _window_min_size_cap(self, orientation):
        """Upper bound for the window minimum size in one orientation.

        On Wayland the measured minimum becomes the xdg_toplevel min_size;
        GNOME's Mutter disables half-tiling when the minimum width exceeds
        half the work area and maximizing when it exceeds the work area.
        Capping the advertised minimum at half the monitor width and 90% of
        the monitor height keeps both window-management features available
        while the natural size (and set_default_size) still honours MinSize.
        """
        try:
            display = Gdk.Display.get_default()
            monitor = None
            if self._window is not None:
                surface = self._window.get_surface()
                if surface is not None:
                    monitor = display.get_monitor_at_surface(surface)
            if monitor is None:
                monitors = display.get_monitors()
                if monitors is not None and monitors.get_n_items() > 0:
                    monitor = monitors.get_item(0)
            if monitor is not None:
                geo = monitor.get_geometry()
                if orientation == Gtk.Orientation.HORIZONTAL:
                    return max(1, geo.width // 2)
                return max(1, int(geo.height * 0.9))
        except Exception:
            self._logger.debug("Monitor geometry lookup failed", exc_info=True)
        if orientation == Gtk.Orientation.HORIZONTAL:
            return self._FALLBACK_WIDTH_PX
        return self._FALLBACK_HEIGHT_PX

    def do_measure(self, orientation, for_size):
        """GTK4 virtual method for size measurement.

        Args:
            orientation: Gtk.Orientation (HORIZONTAL or VERTICAL)
            for_size: Size in the opposite orientation (-1 if not constrained)

        Returns:
            tuple: (minimum_size, natural_size, minimum_baseline, natural_baseline)
        """
        container = getattr(self, "_content_widget", None)
        if container is not None:
            try:
                cmin, cnat, _bmin, _bnat = container.measure(orientation, for_size)
                margin = 20
                minimum_size = int(cmin + margin)
                natural_size = int(cnat + margin)
                # Cap the advertised minimum so GNOME/Mutter on Wayland keeps
                # half-tiling and maximizing enabled (issue #21); the window
                # still opens at its natural/MinSize dimensions.
                minimum_size = min(minimum_size, self._window_min_size_cap(orientation))
                # Please do not remove next line: it is useful for debugging size measurement issues in different GTK versions/bindings.
                #self._logger.debug(
                #    "Dialog do_measure orientation=%s for_size=%s -> min=%s nat=%s",
                #    orientation,
                #    for_size,
                #    minimum_size,
                #    natural_size,
                #)
                return (minimum_size, natural_size, -1, -1)
            except Exception:
                self._logger.exception("Dialog content measure failed", exc_info=True)

        if orientation == Gtk.Orientation.HORIZONTAL:
            return (420, 600, -1, -1)
        return (280, 400, -1, -1)
    
    def _create_backend_widget(self):
        # Determine window title from YApplicationGtk instance stored on the YUI backend
        title = "Manatools GTK Dialog"
        try:
            appobj = yui_mod.YUI.ui().application()
            atitle = appobj.applicationTitle()
            if atitle:
                title = atitle
            # try to obtain resolved pixbuf from application and store for window icon
            _resolved_pixbuf = None
            try:
                _resolved_pixbuf = getattr(appobj, "_gtk_icon_pixbuf", None)
            except Exception:
                _resolved_pixbuf = None
        except Exception:
            try:
                self._logger.warning("Could not determine application title for dialog", exc_info=True)
            except Exception:
                pass
            pass

        # Create Gtk4 Window
        self._window = _YDialogMeasureWindow(self, title=title)

        # GTK4 equivalent of GTK3 set_wmclass(): associate the window with the
        # registered Gtk.Application.  Without this, a plain Gtk.Window that is
        # NOT a Gtk.ApplicationWindow has no application link, so:
        #   - on Wayland: GDK falls back to g_get_prgname() for the
        #     xdg_toplevel app_id (which we also set correctly, so this is
        #     belt-and-suspenders)
        #   - on X11/XWayland: GTK4 sets the WM_CLASS res_class from the
        #     application_id only when the window is linked to an application;
        #     without the link, res_class is derived from argv[0] / prgname in
        #     a way that may not match StartupWMClass in the .desktop file.
        # Calling set_application() makes GNOME Shell and other compositors
        # correctly identify the window → .desktop entry → icon.
        try:
            import gi.repository.Gio as _Gio
            _default_app = _Gio.Application.get_default()
            if _default_app is not None:
                import gi.repository.Gtk as _Gtk
                if isinstance(_default_app, _Gtk.Application):
                    self._window.set_application(_default_app)
        except Exception:
            try:
                self._logger.warning(
                    "YDialogGtk: set_application() failed", exc_info=True
                )
            except Exception:
                pass

        # In GTK4 Wayland, per-window icons do not exist — the compositor
        # derives the icon from the xdg_toplevel app_id → .desktop file →
        # Icon= field → icon theme.  The set_icon() / set_icon_name() calls
        # below are GTK3 leftovers; they fail silently on GTK4 but are kept
        # for X11/Xwayland fall-back compatibility.
        try:
            if _resolved_pixbuf is not None:
                try:
                    self._window.set_icon(_resolved_pixbuf)
                except Exception:
                    try:
                        # fallback to name if pixbuf not accepted
                        icname = getattr(appobj, "applicationIcon", lambda : None)()
                        if icname:
                            self._window.set_icon_name(icname)
                    except Exception:
                        pass
            else:
                try:
                    # try setting icon name if application provided it
                    icname = getattr(appobj, "applicationIcon", lambda : None)()
                    if icname:
                        self._window.set_icon_name(icname)
                except Exception:
                    pass
        except Exception:
            pass
        #try:
        #    self._window.set_default_size(600, 400)
        #except Exception:
        #    pass

        # If the dialog's direct child is a MinSize alignment container, use its
        # _min_width_px/_min_height_px as the initial default window size.  This
        # prevents GTK from choosing the "natural" window size (which for widgets
        # with hexpand=True equals the screen width) while still allowing the
        # user to resize the window after it is shown.
        try:
            ch = self.child()
            if ch is not None:
                mw = getattr(ch, "_min_width_px", 0)
                mh = getattr(ch, "_min_height_px", 0)
                if mw and mh and int(mw) > 0 and int(mh) > 0:
                    self._window.set_default_size(int(mw), int(mh))
        except Exception:
            pass

        # For popup dialogs, make the window transient for the previous dialog so
        # the compositor/WM places it centered above the parent and keeps it on top.
        # set_modal(True) is needed on some desktops to activate the centering hint.
        if self._dialog_type == YDialogType.YPopupDialog:
            try:
                # The new dialog is already in _open_dialogs; parent is [-2].
                open_list = YDialogGtk._open_dialogs
                idx = open_list.index(self)
                if idx > 0:
                    parent_dlg = open_list[idx - 1]
                    parent_win = getattr(parent_dlg, "_window", None)
                    if parent_win is not None:
                        self._window.set_transient_for(parent_win)
                        self._window.set_modal(True)
            except Exception:
                self._logger.debug("set_transient_for failed (best-effort)", exc_info=True)

        # Content container with margins (window.set_child used in Gtk4)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        content.set_margin_start(10)
        content.set_margin_end(10)
        content.set_margin_top(10)
        content.set_margin_bottom(10)
        self._content_widget = content
        
        child = self.child()
        if child:
            child_widget = child.get_backend_widget()
            # ensure child is shown properly
            try:
                content.append(child_widget)
            except Exception:
                try:
                    content.add(child_widget)
                except Exception:
                    pass

        try:
            self._window.set_child(content)
        except Exception:
            # fallback for older bindings
            try:
                self._window.add(content)
            except Exception:
                pass
        try:
            self._apply_requested_size()
        except Exception:
            self._logger.exception("Failed to apply requested initial dialog size", exc_info=True)

        self._backend_widget = self._window
        self._backend_widget.set_sensitive(self._enabled)
        # Install key controller to trigger the default button with Enter/Return.
        try:
            controller = Gtk.EventControllerKey()
            controller.connect("key-pressed", self._on_default_key_pressed)
            self._window.add_controller(controller)
            self._default_key_controller = controller
            # A focused entry consumes Return for its own "activate" signal,
            # so the key never bubbles up to the controller above: catch it
            # on the way down, for single-line editables only.
            capture = Gtk.EventControllerKey()
            capture.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            capture.connect("key-pressed", self._on_default_key_captured)
            self._window.add_controller(capture)
            self._default_key_capture = capture
        except Exception:
            self._logger.exception("Failed to install default button key controller")
        # Connect destroy/close handlers
        try:
            # Gtk4: use 'close-request' if available, otherwise 'destroy'
            if hasattr(self._window, "connect"):
                try:
                    self._window.connect("close-request", self._on_delete_event)
                except Exception:
                    try:
                        self._window.connect("destroy", self._on_destroy)
                    except Exception:
                        pass
        except Exception:
            self._logger.error("Failed to connect window close/destroy handlers", exc_info=True)
        try:
            self._logger.debug("_create_backend_widget: <%s>", self.debugLabel())
        except Exception:
            pass
    
    def _on_destroy(self, widget):
        try:
            self.destroy()
        except Exception:
            pass

    def _on_delete_event(self, *args):
        # close-request handler in Gtk4: destroy, then queue the cancel event
        # (destroy() empties the queue) so that waitForEvent still returns it
        was_open = self._events_accepting
        try:
            self.destroy()
        except Exception:
            pass
        if was_open:
            self._queue_event(YCancelEvent(), force=True)
            self._quit_event_loop()
        # returning False/True not used in this simplified handler
        return False

    def setVisible(self, visible):
        """Set widget visibility."""
        if self._backend_widget:
            try:
                self._backend_widget.set_visible(visible)
            except Exception:
                pass
        super().setVisible(visible)

    def _set_backend_enabled(self, enabled):
        """Enable/disable the dialog window backend."""
        try:
            if self._window is not None:
                try:
                    self._window.set_sensitive(enabled)
                except Exception:
                    # fallback: propagate to child content
                    try:
                        child = getattr(self, "_window", None)
                        if child and hasattr(child, "set_sensitive"):
                            child.set_sensitive(enabled)
                    except Exception:
                        pass
        except Exception:
            pass

    def _on_default_key_pressed(self, controller, keyval, keycode, state):
        """Activate the default button when Return/Enter is pressed."""
        try:
            if keyval in (Gdk.KEY_Return, Gdk.KEY_ISO_Enter, Gdk.KEY_KP_Enter):
                if self._activate_default_button():
                    return True
        except Exception:
            self._logger.exception("Default key handler failed")
        return False

    def _on_default_key_captured(self, controller, keyval, keycode, state):
        """Return/Enter typed in an entry activates the default button.

        Only single-line editables (Gtk.Entry, Gtk.SpinButton, ...) are
        served here: buttons, text views, lists and popovers handle the key
        themselves and anything they leave reaches _on_default_key_pressed.
        """
        try:
            if keyval == Gdk.KEY_F11:
                yui_mod.YUI.application().toggleFullScreen()
                return True
            if keyval not in (Gdk.KEY_Return, Gdk.KEY_ISO_Enter, Gdk.KEY_KP_Enter):
                return False
            mods = state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK
                            | Gdk.ModifierType.SHIFT_MASK)
            if mods:
                return False
            focus = self._window.get_focus() if self._window is not None else None
            if focus is None or not isinstance(focus, Gtk.Editable):
                return False
            # an entry inside a popover (search, date picker) is not ours
            if focus.get_ancestor(Gtk.Popover) is not None:
                return False
            # typed digits of a spin button are only parsed on activate
            spin = focus.get_ancestor(Gtk.SpinButton)
            if spin is not None:
                spin.update()
            return bool(self._activate_default_button())
        except Exception:
            self._logger.exception("Default key capture handler failed")
        return False

    def _register_default_button(self, button):
        """Ensure this dialog tracks a single default push button."""
        if getattr(self, "_default_button", None) == button:
            return
        if getattr(self, "_default_button", None) is not None:
            try:
                self._default_button._apply_default_state(False, notify_dialog=False)
            except Exception:
                self._logger.exception("Failed to clear previous default button")
        self._default_button = button

    def _unregister_default_button(self, button):
        """Drop dialog reference when button is no longer default."""
        if getattr(self, "_default_button", None) == button:
            self._default_button = None

    def _clear_default_button(self):
        """Clear any current default button."""
        if getattr(self, "_default_button", None) is not None:
            try:
                self._default_button._apply_default_state(False, notify_dialog=False)
            except Exception:
                self._logger.exception("Failed to reset default button state")
            self._default_button = None

    def _activate_default_button(self):
        """Invoke the current default button if enabled and visible."""
        button = getattr(self, "_default_button", None)
        if button is None:
            return False
        try:
            if not button.isEnabled() or not button.visible():
                return False
        except Exception:
            return False
        try:
            self._post_event(YWidgetEvent(button, YEventReason.Activated))
            return True
        except Exception:
            self._logger.exception("Failed to activate default button")
            return False
