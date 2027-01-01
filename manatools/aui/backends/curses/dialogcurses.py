# vim: set fileencoding=utf-8 :
# vim: set et ts=4 sw=4:
'''
Python manatools.aui.backends.curses contains all curses backend classes

License: LGPLv2+

Author:  Angelo Naselli <anaselli@linux.it>

@package manatools.aui.backends.curses
'''
import curses
import curses.ascii
import gettext
import sys
import os
import time
import logging
from ...yui_common import *
from ... import yui as yui_mod
from .commoncurses import _curses_request_context_menu

_ = gettext.gettext

# Module-level safe logging setup for dialog backend; main application may override
_mod_logger = logging.getLogger("manatools.aui.curses.dialog.module")
if not logging.getLogger().handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s %(name)s %(levelname)s: %(message)s"))
    _mod_logger.addHandler(_h)
    _mod_logger.setLevel(logging.INFO)

# Enter arrives as '\r' or KEY_ENTER on some terminals and as PADENTER from
# the numeric keypad under PDCurses (windows-curses); widgets only handle '\n'.
_ENTER_KEYS = {ord('\r'), curses.KEY_ENTER}
if hasattr(curses, 'PADENTER'):
    _ENTER_KEYS.add(curses.PADENTER)

class YDialogCurses(YDialogEventQueue, YSingleChildContainerWidget):
    """Ncurses dialog container with focus, help, and default button support."""
    _open_dialogs = []
    _current_dialog = None
    _CELL_WIDTH_PX = 8
    _CELL_HEIGHT_PX = 16
    _FALLBACK_COLS = 80
    _FALLBACK_ROWS = 24
    
    def __init__(self, dialog_type=YDialogType.YMainDialog, color_mode=YDialogColorMode.YDialogNormalColor):
        self._init_event_queue()
        super().__init__()
        # per-instance logger
        self._logger = logging.getLogger(f"manatools.aui.ncurses.{self.__class__.__name__}")
        if not self._logger.handlers and not logging.getLogger().handlers:
            for h in _mod_logger.handlers:
                self._logger.addHandler(h)
        self._logger.debug("YDialogCurses.__init__ dialog_type=%s color_mode=%s", dialog_type, color_mode)
        self._dialog_type = dialog_type
        self._color_mode = color_mode
        self._is_open = False
        self._window = None
        self._focused_widget = None
        self._last_draw_time = 0
        self._draw_interval = 0.1  # seconds
        self._needs_redraw = True   # set on any state change; cleared after each draw
        # Debounce for resize handling (avoid flicker)
        self._resize_pending_until = 0.0
        self._last_term_size = (0, 0)  # (h, w)
        # Transient help overlay (triggered by F1)
        self._help_overlay_text = None
        self._help_overlay_until = 0.0
        self._help_overlay_pos = None  # (y, x) where to draw the overlay; None = auto fallback
        self._default_button = None
        # Context menu: pending F2 request (source widget + anchor) and the open popup
        self._context_menu_source = None
        self._context_menu_anchor = None
        self._context_menu = None
        YDialogCurses._open_dialogs.append(self)
    
    def widgetClass(self):
        return "YDialog"
    
    @staticmethod
    def currentDialog(doThrow=True):
        open_dialog = YDialogCurses._open_dialogs[-1] if YDialogCurses._open_dialogs else None
        if not open_dialog and doThrow:
            raise YUINoDialogException("No dialog is currently open")
        return open_dialog

    @staticmethod
    def topmostDialog(doThrow=True):
        ''' same as currentDialog '''
        return YDialogCurses.currentDialog(doThrow=doThrow)
    
    def isTopmostDialog(self):
        '''Return whether this dialog is the topmost open dialog.'''
        return YDialogCurses._open_dialogs[-1] == self if YDialogCurses._open_dialogs else False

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

    def open(self):
        # The last dialog destroyed shut curses down: bring it back first.
        try:
            ui = yui_mod.YUI.ui()
            if hasattr(ui, "_resume_curses"):
                ui._resume_curses()
        except Exception:
            self._logger.debug("curses resume failed", exc_info=True)
        if not self._window:
            self._create_backend_widget()
        
        self._open_event_queue()
        self._is_open = True
        YDialogCurses._current_dialog = self
        self._logger.debug("dialog opened; current_dialog set")
        
        # Focus the first non-button focusable widget, so a dialog that pairs
        # an input field with a default button starts typing in the field.
        # The default button stays the Enter target either way (the event
        # loop fires it when Enter goes unhandled); it only takes initial
        # focus when nothing but buttons is focusable.
        focusable = self._find_focusable_widgets()
        if focusable:
            from .pushbuttoncurses import YPushButtonCurses
            non_buttons = [w for w in focusable
                           if not isinstance(w, YPushButtonCurses)]
            if non_buttons:
                self._focused_widget = non_buttons[0]
            else:
                self._focused_widget = self._default_button or focusable[0]
            self._focused_widget._focused = True
        
        # open() must be non-blocking (finalize and show). Event loop is
        # started by waitForEvent() to match libyui semantics.
        return True
    
    def isOpen(self):
        return self._is_open

    def activate(self) -> bool:
        """Make this open dialog current and request a redraw."""
        if not self._is_open:
            return False

        current_dialog = YDialogCurses._current_dialog
        if current_dialog is not None and current_dialog is not self:
            focused_widget = getattr(current_dialog, "_focused_widget", None)
            if focused_widget is not None:
                focused_widget._focused = False

        if self in YDialogCurses._open_dialogs:
            YDialogCurses._open_dialogs.remove(self)
            YDialogCurses._open_dialogs.append(self)
        YDialogCurses._current_dialog = self

        if self._focused_widget is None:
            focusable = self._find_focusable_widgets()
            if focusable:
                self._focused_widget = (
                    self._default_button
                    if self._default_button in focusable
                    else focusable[0]
                )
        if self._focused_widget is not None:
            self._focused_widget._focused = True
        self._needs_redraw = True
        return True

    @classmethod
    def _cells_to_width_px(cls, cols):
        try:
            cols = int(cols)
        except Exception:
            cols = cls._FALLBACK_COLS
        if cols <= 0:
            cols = cls._FALLBACK_COLS
        return max(1, cols * cls._CELL_WIDTH_PX)

    @classmethod
    def _cells_to_height_px(cls, rows):
        try:
            rows = int(rows)
        except Exception:
            rows = cls._FALLBACK_ROWS
        if rows <= 0:
            rows = cls._FALLBACK_ROWS
        return max(1, rows * cls._CELL_HEIGHT_PX)

    def _terminal_cells(self):
        """Return terminal size as (rows, cols), with safe defaults."""
        try:
            if getattr(self, "_backend_widget", None) is not None:
                rows, cols = self._backend_widget.getmaxyx()
                if rows > 0 and cols > 0:
                    return rows, cols
        except Exception:
            pass

        try:
            ui = yui_mod.YUI.ui()
            stdscr = getattr(ui, "_stdscr", None)
            if stdscr is not None:
                rows, cols = stdscr.getmaxyx()
                if rows > 0 and cols > 0:
                    return rows, cols
        except Exception:
            pass

        return self._FALLBACK_ROWS, self._FALLBACK_COLS

    def width(self):
        """Return the dialog width in pixels (terminal grid mapped with 1 cell = 8 px)."""
        _rows, cols = self._terminal_cells()
        return self._cells_to_width_px(cols)

    def height(self):
        """Return the dialog height in pixels (terminal grid mapped with 1 row = 16 px)."""
        rows, _cols = self._terminal_cells()
        return self._cells_to_height_px(rows)

    def setSize(self, w, h):
        """No-op on ncurses: terminal-driven dialogs cannot be resized programmatically."""
        pass

    def mark_dirty(self):
        """Signal that the dialog visual state has changed and needs a redraw.

        Widgets and external callers should use this instead of directly
        resetting ``_last_draw_time``; the event loop calls ``_draw_dialog()``
        on the next iteration (subject to the rate-limiting interval).
        """
        self._needs_redraw = True

    def destroy(self, doThrow=True):
        self._clear_default_button()
        self._close_event_queue()
        self._is_open = False
        if self in YDialogCurses._open_dialogs:
            YDialogCurses._open_dialogs.remove(self)
        if YDialogCurses._current_dialog == self:
            YDialogCurses._current_dialog = None
        try:
            self._logger.debug("dialog destroyed; remaining open=%d", len(YDialogCurses._open_dialogs))
        except Exception:
            pass
        if not YDialogCurses._open_dialogs:
            try:
                ui = yui_mod.YUI.ui()
                if hasattr(ui, "shutdown"):
                    ui.shutdown()
            except Exception:
                pass
        return True
    
    @classmethod
    def deleteTopmostDialog(cls, doThrow=True):
        if cls._open_dialogs:
            dialog = cls._open_dialogs[-1]
            return dialog.destroy(doThrow)
        return False
    
    @classmethod
    def currentDialog(cls, doThrow=True):
        if not cls._open_dialogs:
            if doThrow:
                raise YUINoDialogException("No dialog open")
            return None
        return cls._open_dialogs[-1]

    def setDefaultButton(self, button):
        """Set or clear the dialog default push button."""
        if button is None:
            self._clear_default_button()
            return True
        try:
            if button.widgetClass() != "YPushButton":
                raise ValueError("Default button must be a YPushButton instance")
        except Exception:
            self._logger.error("Invalid widget passed to setDefaultButton", exc_info=True)
            return False
        try:
            dlg = button.findDialog() if hasattr(button, "findDialog") else None
        except Exception:
            dlg = None
        if dlg not in (None, self):
            try:
                self._logger.error("Button belongs to another dialog; cannot set as default")
            except Exception:
                pass
            return False
        try:
            button.setDefault(True)
        except Exception:
            self._logger.exception("Failed to mark button as default")
            return False
        # Mirror GTK/Qt behavior: highlight default button and give it focus so
        # the user can immediately activate it with space/enter.
        try:
            self._focus_widget(button)
        except Exception:
            pass
        return True
    
    def _create_backend_widget(self):
        # Use the main screen
        self._backend_widget = curses.newwin(0, 0, 0, 0)
        # keypad(True) must be called on the window used for getch() so that
        # function keys (F1, F10, arrow keys, KEY_BTAB, …) are decoded properly.
        self._backend_widget.keypad(True)
        try:
            self._logger.debug("_create_backend_widget created backend window")
        except Exception:
            pass

    def setVisible(self, visible: bool = True):
        """Show or hide the dialog.

        ncurses has no native window-hide concept, so visibility is emulated:
        * *hiding* (``visible=False``): the curses window is erased and the
          terminal is refreshed immediately so the screen area is cleared.
        * *showing* (``visible=True``): ``_needs_redraw`` is set so the event
          loop redraws the dialog on its very next iteration.

        :meth:`_draw_dialog` also checks this flag and skips all rendering
        while the dialog is hidden.
        """
        super().setVisible(visible)
        try:
            if getattr(self, "_backend_widget", None) is not None:
                if not visible:
                    # Immediately erase the terminal area occupied by this window.
                    try:
                        self._backend_widget.erase()
                        self._backend_widget.refresh()
                        self._logger.debug(
                            "setVisible(False): terminal area erased for <%s>",
                            self.debugLabel())
                    except Exception:
                        self._logger.debug(
                            "setVisible(False): erase/refresh failed for <%s>",
                            self.debugLabel(), exc_info=True)
                else:
                    # Mark dirty so the event loop redraws on its next tick.
                    self._needs_redraw = True
                    self._logger.debug(
                        "setVisible(True): redraw scheduled for <%s>",
                        self.debugLabel())
        except Exception:
            self._logger.exception(
                "setVisible(%s) failed for dialog <%s>",
                visible, self.debugLabel())

    def _set_backend_enabled(self, enabled):
        """Enable/disable the dialog and propagate to contained widgets."""
        try:
            # propagate logical enabled state to entire subtree using setEnabled on children
            # so each widget's hook executes and updates its state.
            child = self.child()
            if child is not None:
                child.setEnabled(enabled)
            
            # If disabling and dialog had focused widget, clear focus
            if not enabled:
                try:
                    if getattr(self, "_focused_widget", None):
                        self._focused_widget._focused = False
                        self._focused_widget = None
                except Exception:
                    pass
            # Mark dirty so the disabled/enabled visual state is redrawn promptly.
            try:
                self._needs_redraw = True
            except Exception:
                pass
        except Exception:
            pass

    def _draw_dialog(self):
        """Draw the entire dialog (called by event loop).

        Skips all rendering when the dialog is hidden so that a caller can
        use :meth:`setVisible` to suppress the ncurses output without
        stopping the event loop.
        """
        if not hasattr(self, '_backend_widget') or not self._backend_widget:
            return
        # Do not draw while the dialog is hidden (visibility emulation).
        if not self._visible:
            return

        try:
            height, width = self._backend_widget.getmaxyx()
            #self._logger.debug("Dialog window size: height=%d width=%d", height, width)
            
            # Clear screen
            self._backend_widget.clear()

            # Draw border
            self._backend_widget.border()
            
            # Draw title
            title = " manatools YUI NCurses Dialog "
            try:                
                appobj = yui_mod.YUI.ui().application()
                atitle = appobj.applicationTitle()
                if atitle:
                    title = atitle
                appobj.setApplicationTitle(title)
            except Exception:
                # ignore and keep default
                pass
            title_x = max(0, (width - len(title)) // 2)
            self._backend_widget.addstr(0, title_x, title, curses.A_BOLD)
            
            # Draw content area - fixed coordinates for child
            content_height = height - 4
            content_width = width - 4
            content_y = 2
            content_x = 2
            #self._logger.debug("Dialog content area: y=%d x=%d h=%d w=%d", content_y, content_x, content_height, content_width)
            
            # Draw child content
            if self.hasChildren():
                self._draw_child_content(content_y, content_x, content_width, content_height)
            
            # Draw footer with instructions
            # Fixed hints (always present) + widget-specific hints from key_hints()
            fixed_hints = (
                _("TAB=Next")
                + " | " + _("Shift-TAB=Prev")
                + " | " + _("F10=Quit")
            )
            widget_hints = ""
            if self._focused_widget is not None:
                try:
                    widget_hints = getattr(self._focused_widget, "key_hints", lambda: "")() or ""
                except Exception:
                    widget_hints = ""
                # Advertise F1 only when the focused widget has help to show.
                try:
                    if self._focused_widget.helpText():
                        fixed_hints += " | " + _("F1=Help")
                except Exception:
                    pass
            if self._context_menu is not None:
                widget_hints = self._context_menu.key_hints()
            elif self._focused_widget is not None and self._focused_widget.notifyContextMenu():
                widget_hints = (widget_hints + " | " if widget_hints else "") + _("F2=Menu")
            if widget_hints:
                footer_text = " " + fixed_hints + " | " + widget_hints + " "
            else:
                footer_text = " " + fixed_hints + " "
            footer_x = max(0, (width - len(footer_text)) // 2)
            if footer_x + len(footer_text) < width:
                self._backend_widget.addstr(height - 1, footer_x, footer_text, curses.A_DIM)

            # Draw focus indicator: prefer widget label, otherwise use debugLabel() or 'unknown'
            if self._focused_widget:
                lbl = getattr(self._focused_widget, '_label', None)
                if not lbl:
                    lbl = (self._focused_widget.debugLabel()
                           if hasattr(self._focused_widget, 'debugLabel') else 'Unknown')
                focus_text = " " + _("Focus") + ": " + str(lbl) + " "
                if len(focus_text) < width:
                    self._backend_widget.addstr(height - 1, 2, focus_text, curses.A_REVERSE)
                #ifthe focused widget has an expnded list (menus, combos,...), draw it on top
                if hasattr(self._focused_widget, "_draw_expanded_list"):
                    self._focused_widget._draw_expanded_list(self._backend_widget)
            # An open context menu is modal and sits above everything else
            if self._context_menu is not None:
                self._context_menu.draw(self._backend_widget)
            
            # Draw help overlay if active and not expired
            try:
                now = time.time()
                if getattr(self, "_help_overlay_text", None) and getattr(self, "_help_overlay_until", 0) > now:
                    help_txt = str(self._help_overlay_text)
                    # Prefer to draw the help text inside the focused widget's area when possible.
                    overlay_y = None
                    overlay_x = None
                    overlay_width = None
                    try:
                        h, w = self._backend_widget.getmaxyx()
                    except Exception:
                        h, w = 24, 80
                    # 1) explicit suggested position (from when F1 was pressed)
                    if getattr(self, "_help_overlay_pos", None):
                        overlay_y, overlay_x = self._help_overlay_pos
                    else:
                        fw = self._focused_widget
                        if fw is not None:
                            # Try a number of heuristic attributes that widgets commonly expose
                            try:
                                if getattr(fw, "_combo_y", None) is not None and getattr(fw, "_combo_x", None) is not None:
                                    overlay_y, overlay_x = fw._combo_y, fw._combo_x
                                elif getattr(fw, "_y", None) is not None and getattr(fw, "_x", None) is not None:
                                    overlay_y, overlay_x = fw._y, fw._x
                                elif getattr(fw, "_widget_y", None) is not None and getattr(fw, "_widget_x", None) is not None:
                                    overlay_y, overlay_x = fw._widget_y, fw._widget_x
                                elif getattr(fw, "_draw_y", None) is not None and getattr(fw, "_draw_x", None) is not None:
                                    overlay_y, overlay_x = fw._draw_y, fw._draw_x
                            except Exception:
                                overlay_y = overlay_x = None
                            # Attempt to obtain widget width if provided to limit overlay width to widget area
                            try:
                                overlay_width = getattr(fw, "_combo_width", None) or getattr(fw, "_width", None) or getattr(fw, "_w", None)
                            except Exception:
                                overlay_width = None
                    # Fallback to safe location near footer/content if we couldn't determine widget area
                    if overlay_y is None:
                        overlay_y = max(1, h - 3)
                    if overlay_x is None:
                        overlay_x = 2
                    # Compute remaining / available width
                    try:
                        max_allowed = max(5, w - overlay_x - 1)
                    except Exception:
                        max_allowed = 10
                    # If widget-specific width was provided, prefer it (but clamp to available)
                    if overlay_width:
                        try:
                            overlay_width = int(overlay_width)
                        except Exception:
                            overlay_width = None
                    remain = overlay_width if overlay_width and overlay_width > 0 else max_allowed
                    remain = min(remain, max_allowed)
                    if remain < 5:
                        remain = 5
                    # Clip/truncate help text to fit
                    display = help_txt
                    if len(display) > remain:
                        display = display[: max(0, remain - 1)] + "…"
                    # Draw overlay inside widget area (standout)
                    try:
                        self._backend_widget.addnstr(overlay_y, overlay_x, display, remain, curses.A_STANDOUT)
                    except Exception:
                        try:
                            self._backend_widget.addnstr(overlay_y, overlay_x, display, remain)
                        except Exception:
                            pass
                else:
                    # overlay expired -> cleanup fields
                    if getattr(self, "_help_overlay_text", None):
                        self._help_overlay_text = None
                        self._help_overlay_until = 0.0
                        self._help_overlay_pos = None
            except Exception:
                pass
            
            # Refresh main window first
            self._backend_widget.refresh()
            
        except curses.error as e:
            # Ignore curses errors (like writing beyond screen bounds)
            pass

    def _draw_child_content(self, start_y, start_x, max_width, max_height):
        """Draw the child widget content respecting container hierarchy"""
        if not self.hasChildren():
            return
            
        # Draw only the root child - it will handle drawing its own children
        child = self.child()
        if hasattr(child, '_draw'):
            child._draw(self._backend_widget, start_y, start_x, max_width, max_height)            
        

    def _cycle_focus(self, forward=True):
        """Cycle focus between focusable widgets"""
        focusable = self._find_focusable_widgets()
        if not focusable:
            return
        
        current_index = -1
        if self._focused_widget:
            for i, widget in enumerate(focusable):
                if widget == self._focused_widget:
                    current_index = i
                    break
        
        if current_index == -1:
            new_index = 0
        else:
            if forward:
                new_index = (current_index + 1) % len(focusable)
            else:
                new_index = (current_index - 1) % len(focusable)
        
        # If the currently focused widget is an expanded combo, collapse it
        # so tabbing away closes the dropdown but does not change selection.
        if self._focused_widget:
            try:
                if getattr(self._focused_widget, "_expanded", False):
                    self._focused_widget._expanded = False
            except Exception:
                pass
            self._focused_widget._focused = False
        
        self._focused_widget = focusable[new_index]
        self._focused_widget._focused = True
        # Mark dirty on focus change
        self._needs_redraw = True

    def _focus_widget(self, widget):
        """Force focus on a specific widget when possible."""
        if widget is None:
            return False
        try:
            if not getattr(widget, "_can_focus", False):
                return False
        except Exception:
            return False
        try:
            if not widget.isEnabled() or not widget.visible():
                return False
        except Exception:
            return False
        # Skip updates if the widget already owns focus
        if getattr(widget, "_focused", False):
            self._focused_widget = widget
            return True
        # Clear previous focus
        if getattr(self, "_focused_widget", None) is not None:
            try:
                self._focused_widget._focused = False
            except Exception:
                pass
        self._focused_widget = widget
        try:
            widget._focused = True
        except Exception:
            pass
        try:
            self._needs_redraw = True
        except Exception:
            pass
        return True

    def _find_focusable_widgets(self):
        """Find all widgets that can receive focus"""
        focusable = []
        
        def find_in_widget(widget):
            if hasattr(widget, '_can_focus') and widget._can_focus:
                focusable.append(widget)
            for child in widget._children:
                find_in_widget(child)
        
        if self.hasChildren():
            find_in_widget(self.child())
        
        return focusable

    
    def _post_event(self, event):
        """Queue an event; waitForEvent will return it.

        Main thread only; other threads use wakeUp().
        """
        if not self._queue_event(event):
            return
        # If dialog is not open anymore, ensure cleanup
        if isinstance(event, YCancelEvent):
            # Mark closed so loop can clean up
            self._is_open = False

    def waitForEvent(self, timeout_millisec=0):
        """
        Run the ncurses event loop until an event is posted or timeout occurs.
        timeout_millisec == 0 -> block indefinitely until an event (no timeout).
        Returns a YEvent (YWidgetEvent, YTimeoutEvent, YCancelEvent, ...).

        Events are queued per dialog: an event already pending is returned at
        once, one per call, oldest first.  A timeout is reported only if
        nothing else happened.
        """
        # Ensure dialog is open/finalized
        if not self._is_open:
            self.open()

        deadline = None
        if timeout_millisec and timeout_millisec > 0:
            deadline = time.time() + (timeout_millisec / 1000.0)

        while True:
            self._run_event_loop(deadline)
            ev = self._pop_event()
            if ev is None:
                if not self._is_open:
                    ev = YCancelEvent()
                elif deadline and time.time() >= deadline:
                    ev = YTimeoutEvent()
                elif self._events_dropped:
                    # only stale events were queued: keep waiting
                    continue
            break

        if not self._is_open:
            try:
                self.destroy()
            except Exception:
                pass

        return ev if ev is not None else YEvent()

    def pollEvent(self):
        """
        Handle pending input once and return the oldest queued event, or
        None.  Never blocks.
        """
        if not self._is_open:
            self.open()
        self._run_event_loop(None, once=True)
        ev = self._pop_event()
        if not self._is_open:
            try:
                self.destroy()
            except Exception:
                pass
        return ev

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
            # the event loop polls the flag on every iteration
            self._request_wake()
        except Exception:
            self._logger.debug("wakeUp failed", exc_info=True)

    def _run_event_loop(self, deadline, once=False):
        """Dispatch input until an event is queued, the deadline passes or the
        dialog closes; with ``once`` handle at most one key."""
        with self._dispatching():
            self._dispatch_input(deadline, once)

    def _dispatch_input(self, deadline, once):
        from manatools.aui.yui import YUI
        ui = YUI.ui()

        if self._wake_pending:
            self._deliver_wake()
        passes = 0
        while self._is_open and not self._has_pending_events() and not (once and passes):
            passes += 1
            try:
                if self._wake_pending and self._deliver_wake():
                    break
                now = time.time()

                # Apply pending resize once debounce expires
                if self._resize_pending_until and now >= self._resize_pending_until:
                    try:
                        ui._stdscr.clear()
                        ui._stdscr.refresh()
                        new_h, new_w = ui._stdscr.getmaxyx()
                        try:
                            curses.resizeterm(new_h, new_w)
                        except Exception:
                            pass
                        # Recreate backend window (full-screen)
                        self._backend_widget = curses.newwin(new_h, new_w, 0, 0)
                        # Restore keypad on the new window so function keys keep working.
                        self._backend_widget.keypad(True)
                        self._last_term_size = (new_h, new_w)
                    except Exception:
                        pass
                    # Clear pending flag and mark dirty for immediate redraw
                    self._resize_pending_until = 0.0
                    self._needs_redraw = True

                # Maintain redraw cadence while a help overlay is active (to detect expiry)
                if getattr(self, '_help_overlay_text', None) is not None:
                    self._needs_redraw = True
                # Only redraw when state changed; prevents idle 10 Hz redraws that
                # flicker on VT framebuffers where clear()+refresh() is not atomic.
                if self._needs_redraw and (now - self._last_draw_time) >= self._draw_interval:
                    self._draw_dialog()
                    self._needs_redraw = False
                    self._last_draw_time = now

                # Non-blocking input.
                # IMPORTANT: read from _backend_widget, NOT from _stdscr.
                # ncurses calls wrefresh(win) internally before waiting in getch().
                # If we used _stdscr (which is blank), that implicit wrefresh would
                # overwrite the virtual screen with spaces, erasing whatever
                # _draw_dialog() just painted in _backend_widget — making the
                # dialog appear blank until the next forced redraw.
                # Reading from _backend_widget triggers wrefresh(_backend_widget)
                # instead, which re-paints the correct content before waiting.
                self._backend_widget.nodelay(True)
                key = self._backend_widget.getch()

                if key == -1:
                    if deadline and time.time() >= deadline:
                        self._queue_timeout_if_idle()
                        break
                    if once:
                        break
                    time.sleep(0.01)
                    continue

                if key in _ENTER_KEYS:
                    key = ord('\n')
                
                #any key received, clear help overlay if active
                self._help_overlay_text = None
                self._help_overlay_until = 0.0
                self._help_overlay_pos = None
                # An open context menu is modal: it gets every key but resize.
                if self._context_menu is not None and key != curses.KEY_RESIZE:
                    menu = self._context_menu
                    result = menu.handle_key(key)
                    self._needs_redraw = True
                    if result is not None:
                        self._context_menu = None
                        action, item = result
                        if action == "pick":
                            self._post_event(YMenuEvent(item=item, id=context_menu_item_path(item, menu.top_items),
                                                        widget=menu.source))
                        else:
                            self._post_event(YWidgetEvent(menu.source, YEventReason.ContextMenuCancelled))
                    continue
                if key == curses.KEY_F2 and self._focused_widget is not None:
                    fw = self._focused_widget
                    row = getattr(fw, "_context_menu_row", None)
                    if _curses_request_context_menu(fw, row() if callable(row) else None):
                        self._needs_redraw = True
                        continue
                # Global keys
                if key == curses.KEY_F10:
                    self._post_event(YCancelEvent())
                    break
                elif key == curses.KEY_RESIZE:
                    # PDCurses (Windows) only picks up the new console size
                    # after resize_term(0, 0)
                    if sys.platform == 'win32':
                        try:
                            curses.resize_term(0, 0)
                        except Exception:
                            pass
                    # Debounce resize; do not redraw immediately to avoid flicker
                    try:
                        new_h, new_w = ui._stdscr.getmaxyx()
                        self._last_term_size = (new_h, new_w)
                    except Exception:
                        pass
                    # Wait 150ms after the last resize event before applying
                    self._resize_pending_until = time.time() + 0.15
                    continue

                # Handle hide/show for paned via focused child
                if key in (ord('+'), ord('-')):
                    try:
                        if self._bubble_key_to_paned(key):
                            # handled by a YPanedCurses ancestor; mark dirty
                            self._needs_redraw = True
                            continue
                    except Exception:
                        pass

                # Focus navigation
                if key == ord('\t'):
                    self._cycle_focus(forward=True)
                    self._needs_redraw = True
                    continue
                elif key == curses.KEY_BTAB:
                    self._cycle_focus(forward=False)
                    self._needs_redraw = True
                    continue

                # Dispatch key to focused widget
                # Handle transient help overlay dismissal: any key (other than F1) should remove it and continue
                if getattr(self, "_help_overlay_text", None) and key != curses.KEY_F1:
                    # clear overlay immediately and mark dirty, then proceed to normal handling
                    try:
                        self._help_overlay_text = None
                        self._help_overlay_until = 0.0
                        self._help_overlay_pos = None
                        self._needs_redraw = True
                    except Exception:
                        pass
                handled = False
                # F1: show help overlay if possible
                if key == curses.KEY_F1:
                    try:
                        fw = self._focused_widget
                        if fw is not None:
                            ht = None
                            try:
                                ht = fw.helpText() if callable(getattr(fw, "helpText", None)) else None
                            except Exception:
                                ht = None
                            if ht:
                                # compute suggested overlay position (try widget coords)
                                pos = None
                                try:
                                    y = getattr(fw, "_combo_y", None)
                                    x = getattr(fw, "_combo_x", None)
                                    if y is not None and x is not None:
                                        pos = (y, x)
                                except Exception:
                                    pos = None
                                self._help_overlay_text = str(ht)
                                self._help_overlay_pos = pos
                                self._help_overlay_until = time.time() + 5.0
                                self._needs_redraw = True
                                # F1 handled
                                handled = True
                                # force immediate redraw next loop iteration
                    except Exception:
                        pass

                # If F1 handled we skip further dispatch to widgets
                if handled:
                    continue

                # Dispatch key to focused widget
                if self._focused_widget and hasattr(self._focused_widget, '_handle_key'):
                    handled = self._focused_widget._handle_key(key)
                    if handled:
                        self._needs_redraw = True

                # Global mnemonic fallback for pushbuttons when not handled
                if not handled and ((key >= ord('a') and key <= ord('z')) or (key >= ord('A') and key <= ord('Z'))):
                    if self._activate_pushbutton_mnemonic(chr(key)):
                        self._needs_redraw = True
                        handled = True

                # Trigger default button when Enter/Return pressed and no widget handled it
                if not handled and key in (curses.KEY_ENTER, ord('\n'), ord('\r')):
                    if self._activate_default_button():
                        self._needs_redraw = True
                        continue

            except KeyboardInterrupt:
                self._post_event(YCancelEvent())
                break
            except Exception:
                self._logger.exception("Error processing ncurses dialog event")
                time.sleep(0.05)

    def _activate_pushbutton_mnemonic(self, ch):
        """Find an enabled pushbutton with matching mnemonic and activate it.
        Returns True if a button was found and an event posted.
        """
        try:
            target = None
            ch_low = ch.lower()

            def visit(widget):
                nonlocal target
                if target is not None:
                    return
                try:
                    if getattr(widget, 'widgetClass', lambda: '')() == 'YPushButton':
                        if widget.isEnabled() and getattr(widget, '_mnemonic', None):
                            if str(widget._mnemonic).lower() == ch_low:
                                target = widget
                                return
                except Exception:
                    pass
                for c in getattr(widget, '_children', []) or []:
                    visit(c)

            if self.hasChildren():
                visit(self.child())
            if target is not None:
                try:
                    self._post_event(YWidgetEvent(target, YEventReason.Activated))
                except Exception:
                    pass
                return True
        except Exception:
            pass
        return False

    def _bubble_key_to_paned(self, key) -> bool:
        """Send '+' or '-' to the nearest YPanedCurses ancestor of the focused widget."""
        try:
            fw = self._focused_widget
            w = fw
            while w is not None:
                try:
                    if hasattr(w, "widgetClass") and w.widgetClass() == "YPaned":
                        if hasattr(w, "_handle_key"):
                            return bool(w._handle_key(key))
                        return False
                except Exception:
                    pass
                try:
                    w = w.parent() if hasattr(w, "parent") else getattr(w, "_parent", None)
                except Exception:
                    w = getattr(w, "_parent", None)
            return False
        except Exception:
            return False

    def _register_default_button(self, button):
        """Internal: ensure only one default button is tracked for this dialog."""
        if getattr(self, "_default_button", None) == button:
            return
        if getattr(self, "_default_button", None) is not None:
            try:
                self._default_button._apply_default_state(False, notify_dialog=False)
            except Exception:
                self._logger.exception("Failed to clear previous default button")
        self._default_button = button

    def _unregister_default_button(self, button):
        """Internal: drop reference when button is no longer default."""
        if getattr(self, "_default_button", None) == button:
            self._default_button = None

    def _clear_default_button(self):
        """Clear the current default button if any."""
        if getattr(self, "_default_button", None) is not None:
            try:
                self._default_button._apply_default_state(False, notify_dialog=False)
            except Exception:
                self._logger.exception("Failed to reset default button state")
            self._default_button = None

    def _activate_default_button(self):
        """Post an activation event for the default button if available."""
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
