"""
GTK4 backend implementation for YUI (converted from GTK3)
"""
import gi
try:
    gi.require_version('Gtk', '4.0')
    gi.require_version('Gdk', '4.0')
except ValueError as _e:
    raise ImportError(
        f"GTK4 backend unavailable: {_e}. "
        "Another library (e.g. pystray) has already loaded a different GTK version."
    ) from _e
from gi.repository import Gtk, Gdk, GObject, GdkPixbuf, GLib, Gio
from typing import List, Optional, Tuple
import os
import logging
from .yui_common import *
from .backends.gtk import *
from .backends.gtk.commongtk import _open_context_menu


class YUIGtk:
    def __init__(self):
        # Use a dedicated widget factory to match other backends.
        self._widget_factory = YWidgetFactoryGtk()
        self._optional_widget_factory = None
        self._application = YApplicationGtk()
        try:
            self._logger = logging.getLogger(f"manatools.aui.gtk.{self.__class__.__name__}")
        except Exception:
            self._logger = logging.getLogger("manatools.aui.gtk.YUIGtk")
        # GTK already searches its own prefix; add MANATOOLS_ICON_PATH and, on
        # Windows, the Python prefix when GTK is installed elsewhere.
        try:
            display = Gdk.Display.get_default()
            if display is not None:
                theme = Gtk.IconTheme.get_for_display(display)
                current = theme.get_search_path() or []
                for d in icon_theme_dirs():
                    if d not in current:
                        theme.add_search_path(d)
        except Exception:
            self._logger.debug("icon theme search path setup failed", exc_info=True)
    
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
        """Return the available geometry of the first monitor, if available."""
        display = Gdk.Display.get_default()
        monitors = display.get_monitors() if display is not None else None
        if monitors is None or monitors.get_n_items() == 0:
            return None
        geometry = monitors.get_item(0).get_geometry()
        return int(geometry.width), int(geometry.height)

    def shutdown(self):
        """Release UI resources on application exit.

        Provided for parity with the other backends (applications call it
        unconditionally); GTK tears itself down, so only pending main-loop
        iterations are drained here.
        """
        try:
            from gi.repository import GLib
            context = GLib.MainContext.default()
            while context.pending():
                context.iteration(False)
        except Exception:
            self._logger.debug("shutdown: main context drain failed", exc_info=True)

class YApplicationGtk:
    def __init__(self):
        self._application_title = "manatools GTK Application"
        self._full_screen = False
        self._product_name = "manatools AUI Gtk"
        self._icon_base_path = None
        self._icon = "manatools"  # default icon name
        # cached resolved GdkPixbuf.Pixbuf (or None)
        self._gtk_icon_pixbuf = None
        # About dialog metadata
        self._app_name = ""
        self._version = ""
        self._authors = ""
        self._description = ""
        self._license = ""
        self._credits = ""
        self._information = ""
        self._logo = ""
        # Wayland: reverse-DNS ID matching the installed .desktop file name
        self._desktop_file_name = ""
        self._color_scheme = YColorScheme.System
        # the desktop's prefer-dark value before we ever touch it, so
        # System can restore it; captured lazily on first setColorScheme
        self._system_prefer_dark = None
        try:
            self._logger = logging.getLogger(f"manatools.aui.gtk.{self.__class__.__name__}")
        except Exception:
            self._logger = logging.getLogger("manatools.aui.gtk.YApplicationGtk")
        # GTK 4.10 bug workaround: the Adwaita CSS theme uses negative margins on
        # the Gtk.Paned separator slider gizmo, causing GTK to emit:
        #   "GtkGizmo (slider) reported min width -2, but sizes must be >= 0"
        # This is a known upstream regression (fixed in GTK >= 4.12) where internal
        # CSS min-width computation passes through a -1px margin that becomes -2 after
        # border-box accounting.  Override the separator minimum size to silence it.
        try:
            display = Gdk.Display.get_default()
            if display is not None:
                _css = Gtk.CssProvider.new()
                _css.load_from_data(
                    "paned > separator { min-width: 1px; min-height: 1px; }", -1
                )
                Gtk.StyleContext.add_provider_for_display(
                    display, _css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
                )
        except Exception:
            try:
                self._logger.warning(
                    "Could not apply paned CSS workaround", exc_info=True
                )
            except Exception:
                pass

    def _resolve_pixbuf(self, icon_spec):
        """Resolve icon_spec into a GdkPixbuf.Pixbuf if possible.
        Prefer local path resolved against iconBasePath if set, else try theme lookup.
        """
        if not icon_spec:
            return None
        # try explicit path (icon_base_path forced)
        try:
            # if base path set and icon_spec not absolute, try join
            if self._icon_base_path:
                cand = icon_spec if os.path.isabs(icon_spec) else os.path.join(self._icon_base_path, icon_spec)
                if os.path.exists(cand) and GdkPixbuf is not None:
                    try:
                        return GdkPixbuf.Pixbuf.new_from_file(cand)
                    except Exception:
                        pass
            # try absolute path
            if os.path.isabs(icon_spec) and os.path.exists(icon_spec) and GdkPixbuf is not None:
                try:
                    return GdkPixbuf.Pixbuf.new_from_file(icon_spec)
                except Exception:
                    pass
        except Exception:
            pass

        # fallback: try icon theme lookup (GTK4 API)
        try:
            display = Gdk.Display.get_default()
            theme = (
                Gtk.IconTheme.get_for_display(display)
                if display is not None
                else None
            )
            if theme is None:
                # GTK3 fallback (older deployments)
                theme = Gtk.IconTheme.get_default()  # type: ignore[attr-defined]
            if theme and GdkPixbuf is not None:
                try:
                    # GTK4: lookup_icon returns a paintable; fall back to GTK3
                    # load_icon for pixbuf-based callers.
                    if hasattr(theme, "lookup_icon"):
                        paintable = theme.lookup_icon(icon_spec, None, 48, 1, Gtk.TextDirection.NONE, 0)
                        if paintable is None:
                            raise AttributeError
                        # We have a GTK4 paintable — we can't turn it into a
                        # GdkPixbuf easily; skip to avoid errors.
                        return None
                    else:
                        # GTK3 path
                        if theme.has_icon(icon_spec):
                            pix = theme.load_icon(icon_spec, 48, 0)  # type: ignore[call-arg]
                            if pix is not None:
                                return pix
                except Exception:
                    pass
        except Exception:
            pass
        return None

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
            # update the top most YDialogGtk window if available
            try:
                dlg = YDialogGtk.currentDialog(doThrow=False)
                if dlg:
                    win = getattr(dlg, "_window", None)
                    if win:
                        try:
                            win.set_title(title)
                        except Exception:
                            pass
            except Exception:
                pass
        except Exception:
            pass

    def applicationTitle(self):
        """Get the application title."""
        return self._application_title

    def setFullScreen(self, enabled: bool = True):
        """Set full-screen mode on the active main window."""
        self._full_screen = bool(enabled)
        dialog = next(
            (
                dialog for dialog in reversed(YDialogGtk._open_dialogs)
                if dialog._dialog_type == YDialogType.YMainDialog
                and dialog._window is not None
            ),
            None,
        )
        if dialog is not None:
            if self._full_screen:
                dialog._window.fullscreen()
            else:
                dialog._window.unfullscreen()

    def fullScreen(self) -> bool:
        """Return whether full-screen mode is enabled."""
        return self._full_screen

    def toggleFullScreen(self):
        """Toggle full-screen mode."""
        self.setFullScreen(not self._full_screen)
    
    def setApplicationIcon(self, Icon):
        """Set application icon spec (theme name or path). If iconBasePath is set, prefer local file."""
        try:
            self._icon = Icon or ""
        except Exception:
            self._icon = ""
        # resolve and cache a GdkPixbuf if possible
        try:
            self._gtk_icon_pixbuf = self._resolve_pixbuf(self._icon)
        except Exception:
            self._gtk_icon_pixbuf = None

        # Try to set a global default icon for windows (best-effort)
        try:
            if self._gtk_icon_pixbuf is not None:
                # Gtk.Window.set_default_icon/from_file may be available
                try:
                    Gtk.Window.set_default_icon(self._gtk_icon_pixbuf)
                except Exception:
                    try:
                        # try using file path if we resolved one from disk
                        if self._icon_base_path:
                            cand = self._icon if os.path.isabs(self._icon) else os.path.join(self._icon_base_path, self._icon)
                            if os.path.exists(cand):
                                Gtk.Window.set_default_icon_from_file(cand)
                        else:
                            # if _icon was an absolute file
                            if os.path.isabs(self._icon) and os.path.exists(self._icon):
                                Gtk.Window.set_default_icon_from_file(self._icon)
                    except Exception:
                        pass
        except Exception:
            pass

        # Apply icon to any open YDialogGtk windows
        try:
            for dlg in getattr(YDialogGtk, "_open_dialogs", []) or []:
                try:
                    win = getattr(dlg, "_window", None)
                    if win:
                        if self._gtk_icon_pixbuf is not None:
                            try:
                                # try direct pixbuf assignment
                                win.set_icon(self._gtk_icon_pixbuf)
                            except Exception:
                                try:
                                    # try setting icon name as fallback
                                    win.set_icon_name(self._icon)
                                except Exception:
                                    pass
                        else:
                            # if we have only a name, try icon name
                            try:
                                win.set_icon_name(self._icon)
                            except Exception:
                                pass
                except Exception:
                    pass
        except Exception:
            pass
    
    def applicationIcon(self):
        return self._icon

    @property
    def desktop_file_name(self) -> str:
        """Reverse-DNS application ID matching the installed .desktop file name.

        On GTK4/Wayland this calls GLib.set_prgname() with the given value.
        When a GTK4 window is created without a Gtk.Application, the Wayland
        compositor reads the xdg_toplevel 'app_id' from GLib.get_prgname().
        Setting this before the first dialog is created lets compositors (KDE
        Plasma, GNOME Shell, etc.) associate the window with the correct
        .desktop entry and show the right icon and name.

        The value must be the base name of the .desktop file without the
        '.desktop' extension, using reverse-DNS notation, e.g.
        'org.mageia.dnfdragora'.  Must be set before the first dialog is shown.
        """
        return self._desktop_file_name

    @desktop_file_name.setter
    def desktop_file_name(self, value: str):
        self._desktop_file_name = value or ""
        if self._desktop_file_name:
            # Set prgname: GTK 4.6+ uses this as xdg_toplevel app_id when it
            # looks like a valid D-Bus name and no Gio.Application is registered.
            try:
                GLib.set_prgname(self._desktop_file_name)
            except Exception:
                try:
                    self._logger.warning(
                        "desktop_file_name: GLib.set_prgname() failed"
                    )
                except Exception:
                    pass
            # Register a Gio.Application with the correct application_id.
            # GTK4's GDK Wayland backend reads g_application_get_default()
            # *before* falling back to g_get_prgname(); by registering here we
            # guarantee the compositor receives the right app_id on every GTK4
            # version.  NON_UNIQUE means register() never acquires a D-Bus
            # service name (no singleton enforcement), so it always succeeds.
            # GNOME Shell / mutter then matches the app_id to the installed
            # .desktop file and shows the correct icon and application name.
            try:
                if not getattr(self, "_gio_application", None):
                    existing = Gio.Application.get_default()
                    if existing is None:
                        # Gtk.Application is preferred over Gio.Application:
                        # GTK4 windows check g_application_get_default() for
                        # the xdg_toplevel app_id, and Gtk.Application hooks
                        # deeper into the GTK4 window lifecycle than plain
                        # Gio.Application.  NON_UNIQUE prevents any D-Bus name
                        # ownership, so register() always succeeds even when
                        # multiple instances are running.
                        _app = Gtk.Application(
                            application_id=self._desktop_file_name,
                            flags=Gio.ApplicationFlags.NON_UNIQUE,
                        )
                        _app.register(None)
                        self._gio_application = _app
            except Exception:
                try:
                    self._logger.warning(
                        "desktop_file_name: Gtk.Application registration failed",
                        exc_info=True,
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
        """Indicate that this is not a text-mode (GTK) application."""
        return False
    
    def openContextMenu(self, items) -> bool:
        """Show a context menu for the widget that posted ContextMenuActivated.

        items is a root YMenuItem or a list of YMenuItem. Non-blocking: a pick
        arrives as YMenuEvent, a dismissal as a YWidgetEvent with reason
        ContextMenuCancelled. Returns False if no menu was shown.
        """
        dlg = YDialogGtk.currentDialog(doThrow=False)
        if dlg is None:
            return False
        return _open_context_menu(dlg, items)

    def setColorScheme(self, scheme):
        """Request a color scheme: YColorScheme.System, Light or Dark.

        Uses Adw.StyleManager when libadwaita is available, otherwise the
        gtk-application-prefer-dark-theme setting. Without libadwaita,
        Light cannot override a dark desktop theme (best effort).
        """
        if not isinstance(scheme, YColorScheme):
            raise TypeError(f"scheme must be a YColorScheme, got {type(scheme).__name__}")
        self._color_scheme = scheme
        # Preferred path: libadwaita style manager (can force both ways)
        try:
            import gi as _gi
            _gi.require_version('Adw', '1')
            from gi.repository import Adw
            mgr = Adw.StyleManager.get_default()
            mapping = {
                YColorScheme.System: Adw.ColorScheme.DEFAULT,
                YColorScheme.Light: Adw.ColorScheme.FORCE_LIGHT,
                YColorScheme.Dark: Adw.ColorScheme.FORCE_DARK,
            }
            mgr.set_color_scheme(mapping[scheme])
            return
        except Exception:
            pass
        # Fallback: plain GTK prefer-dark flag
        try:
            settings = Gtk.Settings.get_default()
            if settings is None:
                self._logger.warning("No Gtk.Settings; color scheme request stored only")
                return
            if self._system_prefer_dark is None:
                self._system_prefer_dark = bool(
                    settings.props.gtk_application_prefer_dark_theme
                )
            if scheme is YColorScheme.System:
                settings.props.gtk_application_prefer_dark_theme = self._system_prefer_dark
            else:
                settings.props.gtk_application_prefer_dark_theme = (
                    scheme is YColorScheme.Dark
                )
        except Exception:
            self._logger.exception("setColorScheme failed")

    def colorScheme(self):
        """The requested color scheme (YColorScheme); default System."""
        return self._color_scheme

    def effectiveColorScheme(self):
        """The resolved scheme: YColorScheme.Light or Dark, never System."""
        if self._color_scheme is not YColorScheme.System:
            return self._color_scheme
        try:
            import gi as _gi
            _gi.require_version('Adw', '1')
            from gi.repository import Adw
            if Adw.StyleManager.get_default().get_dark():
                return YColorScheme.Dark
            return YColorScheme.Light
        except Exception:
            pass
        try:
            settings = Gtk.Settings.get_default()
            if settings is not None:
                if settings.props.gtk_application_prefer_dark_theme:
                    return YColorScheme.Dark
                theme = settings.props.gtk_theme_name or ""
                if "dark" in theme.lower():
                    return YColorScheme.Dark
        except Exception:
            pass
        return YColorScheme.Light

    def busyCursor(self):
        """Set busy cursor (GTK implementation)."""
        current_dialog = YDialogGtk.currentDialog()
        if current_dialog is not None:
            window = getattr(current_dialog, "_window", None)
            if window is None:
                return
            surface = window.get_surface()
            if surface is None:
                return
            display = surface.get_display()
            cursor = Gdk.Cursor.new_from_name("wait", None)
            # Try alternatives if "wait" not available
            if not cursor:
                cursor = Gdk.Cursor.new_from_name("progress", None)
            if not cursor:
                cursor = Gdk.Cursor.new_from_name("grabbing", None)
            if cursor is None:
                return
            surface.set_cursor(cursor)
            display.flush()  # Force update

    def normalCursor(self):
        """Set normal cursor (GTK implementation)."""
        current_dialog = YDialogGtk.currentDialog()
        if current_dialog is not None:
            window = getattr(current_dialog, "_window", None)
            if window is None:
                return
            surface = window.get_surface()
            if surface is None:
                return
            display = surface.get_display()
            cursor = Gdk.Cursor.new_from_name("default", None)
            if cursor is None:
                return
            surface.set_cursor(cursor)
            display.flush()  # Force update

    def _create_gtk4_filters(self, filter_str: str) -> List[Gtk.FileFilter]:
        """
        Create GTK4 file filters from a semicolon-separated filter string.
        """
        filters = []
        
        if not filter_str or filter_str.strip() == "":
            return filters
        
        # Split and clean patterns
        patterns = [p.strip() for p in filter_str.split(';') if p.strip()]
        
        # Create main filter
        main_filter = Gtk.FileFilter()
        
        # Set a meaningful name
        if len(patterns) == 1:
            ext = patterns[0].replace('*.', '').replace('*', '')
            main_filter.set_name(f"{ext.upper()} files")
        else:
            main_filter.set_name("Supported files")
        
        # Add patterns to the filter
        for pattern in patterns:
            pattern = pattern.strip()
            if not pattern:
                continue
                
            # Handle different pattern formats
            if pattern == "*" or pattern == "*.*":
                # All files
                main_filter.add_pattern("*")
            elif pattern.startswith("*."):
                # Pattern like "*.txt"
                main_filter.add_pattern(pattern)
                # Also add without star for some systems
                main_filter.add_pattern(pattern[1:])  # ".txt"
            elif pattern.startswith("."):
                # Pattern like ".txt"
                main_filter.add_pattern(f"*{pattern}")  # "*.txt"
                main_filter.add_pattern(pattern)        # ".txt"
            else:
                # Try as mime type or literal pattern
                if '/' in pattern:  # Looks like a mime type
                    main_filter.add_mime_type(pattern)
                else:
                    main_filter.add_pattern(pattern)
        
        filters.append(main_filter)
        
        # Add "All files" filter
        all_filter = Gtk.FileFilter()
        all_filter.set_name("All files")
        all_filter.add_pattern("*")
        filters.append(all_filter)
        
        return filters

    def askForExistingDirectory(self, startDir: str, headline: str):
        """
        Prompt user to select an existing directory (GTK implementation).
        """
        try:
            # try to find an active YDialogGtk window to use as transient parent
            parent_window = None
            try:
                for od in getattr(YDialogGtk, "_open_dialogs", []) or []:
                    try:
                        w = getattr(od, "_window", None)
                        if w:
                            parent_window = w
                            break
                    except Exception:
                        pass
            except Exception:
                parent_window = None

            # ensure application name is set so recent manager can record resources
            try:
                GLib.set_prgname(self._product_name or "manatools")
            except Exception:
                pass
            # Log portal-related environment to help diagnose behavior differences
            try:
                self._logger.debug("GTK_USE_PORTAL=%s", os.environ.get("GTK_USE_PORTAL"))
                self._logger.debug("XDG_CURRENT_DESKTOP=%s", os.environ.get("XDG_CURRENT_DESKTOP"))
            except Exception:
                pass

            # Use Gtk.FileDialog (GTK 4.10+) exclusively for directory selection
            if not hasattr(Gtk, 'FileDialog'):
                try:
                    self._logger.error('Gtk.FileDialog is not available in this GTK runtime')
                except Exception:
                    pass
                return ""

            try:
                fd = Gtk.FileDialog.new()
                try:
                    fd.set_title(headline or "Select Directory")
                except Exception:
                    pass

                try:
                    fd.set_modal(True)
                except Exception:
                    pass

                if startDir and os.path.exists(startDir):
                    try:
                        fd.set_initial_folder(Gio.File.new_for_path(startDir))
                    except Exception:
                        try:
                            fd.set_initial_folder_uri(GLib.filename_to_uri(startDir, None))
                        except Exception:
                            pass

                loop = GLib.MainLoop()
                result_holder = {'file': None}

                def _on_opened(dialog, result, _lh=loop, _holder=result_holder, _fd=fd):
                    try:
                        f = _fd.select_folder_finish(result)
                        _holder['file'] = f
                    except Exception:
                        _holder['file'] = None
                    try:
                        _fd.close()
                    except Exception:
                        pass
                    try:
                        _lh.quit()
                    except Exception:
                        pass

                # Fallback transient parent for portals/desktops that require it
                if parent_window is None:
                    self._logger.warning("askForExistingDirectory: no parent window found")
                    try:
                        parent_window = Gtk.Window()
                        try:
                            parent_window.set_title(self._application_title)
                        except Exception:
                            pass
                    except Exception:
                        self._logger.exception("askForExistingDirectory: failed to create fallback parent window")
                        parent_window = None

                fd.select_folder(parent_window, None, _on_opened)
                loop.run()
                gf = result_holder.get('file')
                if gf is not None:
                    try:
                        return gf.get_path() or gf.get_uri() or ""
                    except Exception:
                        return ""
                return ""
            except Exception:
                try:
                    self._logger.exception('FileDialog.select_folder failed')
                except Exception:
                    pass
                return ""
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
            # try to use an active dialog window as transient parent
            parent_window = None
            try:
                for od in getattr(YDialogGtk, "_open_dialogs", []) or []:
                    try:
                        w = getattr(od, "_window", None)
                        if w:
                            parent_window = w
                            break
                    except Exception:
                        pass
            except Exception:
                parent_window = None

            if parent_window is None:
                self._logger.info("askForExistingFile: no parent window found")

            try:
                GLib.set_prgname(self._product_name or "manatools")
            except Exception:
                pass
            # Log portal-related environment to help diagnose behavior differences
            try:
                self._logger.debug("GTK_USE_PORTAL=%s", os.environ.get("GTK_USE_PORTAL"))
                self._logger.debug("XDG_CURRENT_DESKTOP=%s", os.environ.get("XDG_CURRENT_DESKTOP"))
            except Exception:
                pass

            # Use Gtk.FileDialog (GTK 4.10+) exclusively for file open
            if not hasattr(Gtk, 'FileDialog'):
                try:
                    self._logger.error('Gtk.FileDialog is not available in this GTK runtime')
                except Exception:
                    pass
                return ""

            try:
                fd = Gtk.FileDialog.new()
                try:
                    fd.set_title(headline or "Open File")
                except Exception:
                    pass
                try:
                    fd.set_modal(True)
                except Exception:
                    pass
                try:
                    fd.set_accept_label("Open")
                except Exception:
                    pass

                # filters
                try:
                    filters = self._create_gtk4_filters(filter)
                    if filters:
                        filter_list = Gio.ListStore.new(Gtk.FileFilter)
                        for file_filter in filters:
                            filter_list.append(file_filter)
                        fd.set_filters(filter_list)
                except Exception:
                    self._logger.exception("askForExistingFile: setting filters failed")
                    pass

                # Determine initial directory: requested path if valid, else default Documents
                initial_dir = None
                if startWith and os.path.exists(startWith):
                    # Set both folder and URI to improve portal compatibility
                    try:
                        target = os.path.dirname(startWith) if os.path.isfile(startWith) else startWith
                        fd.set_initial_folder(Gio.File.new_for_path(target))
                    except Exception:
                        self._logger.exception("askForExistingFile: setting initial folder failed")
                        try:
                            fd.set_initial_folder_uri(GLib.filename_to_uri(target, None))
                        except Exception:
                            pass

                loop = GLib.MainLoop()
                result_holder = {'file': None}

                def _on_opened(dialog, result, _lh=loop, _holder=result_holder, _fd=fd):
                    try:
                        f = _fd.open_finish(result)
                        _holder['file'] = f
                    except Exception:
                        _holder['file'] = None
                    try:
                        _fd.close()
                    except Exception:
                        pass
                    try:
                        _lh.quit()
                    except Exception:
                        pass

                fd.open(parent_window, None, _on_opened)
                loop.run()
                gf = result_holder.get('file')
                if gf is not None:
                    pathname = gf.get_path() or gf.get_uri() or ""
                    self._logger.debug("askForExistingFile: selected file: %s", pathname)
                    return pathname
                return ""
            except Exception:
                try:
                    self._logger.exception('FileDialog.open failed')
                except Exception:
                    pass
                return ""
        except Exception:
            return ""

    def askForSaveFileName(self, startWith: str, filter: str, headline: str):
        """
        Prompt user to choose a filename to save data.

        Returns selected filename or empty string if cancelled.
        """
        try:
            parent_window = None
            try:
                for od in getattr(YDialogGtk, "_open_dialogs", []) or []:
                    try:
                        w = getattr(od, "_window", None)
                        if w:
                            parent_window = w
                            break
                    except Exception:
                        pass
            except Exception:
                parent_window = None

            try:
                GLib.set_prgname(self._product_name or "manatools")
            except Exception:
                pass

            # Use Gtk.FileDialog (GTK 4.10+) exclusively for save
            if not hasattr(Gtk, 'FileDialog'):
                try:
                    self._logger.error('Gtk.FileDialog is not available in this GTK runtime')
                except Exception:
                    pass
                return ""

            try:
                fd = Gtk.FileDialog.new()
                try:
                    fd.set_title(headline or "Save File")
                except Exception:
                    pass
                try:
                    fd.set_modal(True)
                except Exception:
                    pass

                if filter:
                    try:
                        filters = self._create_gtk4_filters(filter)
                        if filters:
                            filter_list = Gio.ListStore.new(Gtk.FileFilter)
                            for file_filter in filters:
                                filter_list.append(file_filter)
                            fd.set_filters(filter_list)
                    except Exception:
                        self._logger.exception("askForSaveFileName: setting filters failed")

                if startWith and os.path.exists(startWith):
                    try:
                        target = os.path.dirname(startWith) if os.path.isfile(startWith) else startWith
                        fd.set_initial_folder(Gio.File.new_for_path(target))
                    except Exception:
                        self._logger.exception("askForSaveFileName: setting initial folder failed")
                        try:
                            fd.set_initial_folder_uri(GLib.filename_to_uri(target, None))
                        except Exception:
                            pass

                loop = GLib.MainLoop()
                result_holder = {'file': None}

                def _on_saved(dialog, result, _lh=loop, _holder=result_holder, _fd=fd):
                    try:
                        f = _fd.save_finish(result)
                        _holder['file'] = f
                    except Exception:
                        _holder['file'] = None
                    try:
                        _fd.close()
                    except Exception:
                        pass
                    try:
                        _lh.quit()
                    except Exception:
                        pass

                # Fallback transient parent creation if none present
                if parent_window is None:
                    self._logger.warning("askForSaveFileName: no parent window found")
                    try:
                        parent_window = Gtk.Window()
                        try:
                            parent_window.set_title(self._application_title)
                        except Exception:
                            pass
                    except Exception:
                        self._logger.exception("askForSaveFileName: failed to create fallback parent window")
                        parent_window = None

                fd.save(parent_window, None, _on_saved)
                loop.run()
                gf = result_holder.get('file')
                if gf is not None:
                    try:
                        return gf.get_path() or gf.get_uri() or ""
                    except Exception:
                        return ""
                return ""
            except Exception:
                try:
                    self._logger.exception('FileDialog.save failed')
                except Exception:
                    pass
                return ""
        except Exception:
            try:
                self._logger.exception("askForSaveFileName failed")
            except Exception:
                pass
            return ""

class YWidgetFactoryGtk:
    def __init__(self):
        pass

    def createMainDialog(self, color_mode=YDialogColorMode.YDialogNormalColor):
        return YDialogGtk(YDialogType.YMainDialog, color_mode)
    
    def createPopupDialog(self, color_mode=YDialogColorMode.YDialogNormalColor):
        return YDialogGtk(YDialogType.YPopupDialog, color_mode)
    
    def createVBox(self, parent):
        return YVBoxGtk(parent)
    
    def createHBox(self, parent):
        return YHBoxGtk(parent)
    
    def createPushButton(self, parent, label):
        return YPushButtonGtk(parent, label)

    def createIconButton(self, parent, iconName, fallbackTextLabel):
        return YPushButtonGtk(parent, label=fallbackTextLabel, icon_name=iconName, icon_only=True)

    def createLabel(self, parent, text, isHeading=False, isOutputField=False):
        return YLabelGtk(parent, text, isHeading, isOutputField)
    
    def createHeading(self, parent, label):
        return YLabelGtk(parent, label, isHeading=True)
    
    def createInputField(self, parent, label, password_mode=False):
        return YInputFieldGtk(parent, label, password_mode)

    def createMultiLineEdit(self, parent, label):
        return YMultiLineEditGtk(parent, label)

    def createIntField(self, parent, label, minVal, maxVal, initialVal):
        return YIntFieldGtk(parent, label, minVal, maxVal, initialVal)
    
    def createCheckBox(self, parent, label, is_checked=False):
        return YCheckBoxGtk(parent, label, is_checked)
    
    def createPasswordField(self, parent, label):
        return YInputFieldGtk(parent, label, password_mode=True)
    
    def createComboBox(self, parent, label, editable=False):
        return YComboBoxGtk(parent, label, editable)
    
    def createSelectionBox(self, parent, label):
        return YSelectionBoxGtk(parent, label)

    #Multi-selection box variant
    def createMultiSelectionBox(self, parent, label):
        return YSelectionBoxGtk(parent, label, multi_selection=True)

    def createMenuBar(self, parent):
        """Create a MenuBar widget (GTK backend)."""
        return YMenuBarGtk(parent)

    # Alignment helpers
    def createLeft(self, parent):
        return YAlignmentGtk(parent, horAlign=YAlignmentType.YAlignBegin,  vertAlign=YAlignmentType.YAlignUnchanged)

    def createRight(self, parent):
        return YAlignmentGtk(parent, horAlign=YAlignmentType.YAlignEnd, vertAlign=YAlignmentType.YAlignUnchanged)

    def createTop(self, parent):
        return YAlignmentGtk(parent, horAlign=YAlignmentType.YAlignUnchanged,   vertAlign=YAlignmentType.YAlignBegin)

    def createBottom(self, parent):
        return YAlignmentGtk(parent, horAlign=YAlignmentType.YAlignUnchanged,   vertAlign=YAlignmentType.YAlignEnd)

    def createHCenter(self, parent):
        return YAlignmentGtk(parent, horAlign=YAlignmentType.YAlignCenter, vertAlign=YAlignmentType.YAlignUnchanged)

    def createVCenter(self, parent):
        return YAlignmentGtk(parent, horAlign=YAlignmentType.YAlignUnchanged,      vertAlign=YAlignmentType.YAlignCenter)

    def createHVCenter(self, parent):
        return YAlignmentGtk(parent, horAlign=YAlignmentType.YAlignCenter, vertAlign=YAlignmentType.YAlignCenter)

    def createAlignment(self, parent, horAlignment: YAlignmentType, vertAlignment: YAlignmentType):
        """Create a generic YAlignment using YAlignmentType enums (or compatible specs)."""
        return YAlignmentGtk(parent, horAlign=horAlignment, vertAlign=vertAlignment)

    def createMinWidth(self, parent, minWidth: int):
        a = YAlignmentGtk(parent)
        try:
            a._min_width_px = int(minWidth)
        except Exception:
            pass
        return a

    def createMinHeight(self, parent, minHeight: int):
        a = YAlignmentGtk(parent)
        try:
            a._min_height_px = int(minHeight)
        except Exception:
            pass
        return a

    def createMinSize(self, parent, minWidth: int, minHeight: int):
        a = YAlignmentGtk(parent)
        try:
            a._min_width_px = int(minWidth)
        except Exception:
            pass
        try:
            a._min_height_px = int(minHeight)
        except Exception:
            pass
        return a

    def createTree(self, parent, label, multiselection=False, recursiveselection = False):
        """Create a Tree widget."""
        return YTreeGtk(parent, label, multiselection, recursiveselection)

    def createTable(self, parent, header: YTableHeader, multiSelection: bool = False):
        """Create a Table widget."""
        from .backends.gtk.tablegtk import YTableGtk
        return YTableGtk(parent, header, multiSelection)

    def createRichText(self, parent, text: str = "", plainTextMode: bool = False):
        """Create a RichText widget (GTK backend)."""
        from .backends.gtk.richtextgtk import YRichTextGtk
        return YRichTextGtk(parent, text, plainTextMode)

    def createHtmlView(self, parent, html: str = ""):
        """Create a read-only, hardened HTML view (GTK backend)."""
        from .backends.gtk.htmlviewgtk import YHtmlViewGtk
        return YHtmlViewGtk(parent, html)

    def createChartPie(self, parent, label: str = ""):
        """Create a pie / donut chart widget (GTK backend)."""
        from .backends.gtk.chartpiegtk import YChartPieGtk
        return YChartPieGtk(parent, label)

    def createChartBar(self, parent, label: str = ""):
        """Create a bar chart widget (GTK backend)."""
        from .backends.gtk.chartbargtk import YChartBarGtk
        return YChartBarGtk(parent, label)

    def createChartGauge(self, parent, label: str = ""):
        """Create a gauge (radial dial) widget (GTK backend)."""
        from .backends.gtk.chartgaugegtk import YChartGaugeGtk
        return YChartGaugeGtk(parent, label)

    def createChartSegmentBar(self, parent, label: str = ""):
        """Create a partition-map segment bar widget (GTK backend)."""
        from .backends.gtk.chartsegmentbargtk import YChartSegmentBarGtk
        return YChartSegmentBarGtk(parent, label)

    def createCheckBoxFrame(self, parent, label: str = "", checked: bool = False):
        """Create a CheckBox Frame widget."""
        return YCheckBoxFrameGtk(parent, label, checked)

    def createProgressBar(self, parent, label, max_value=100):
        return YProgressBarGtk(parent, label, max_value)
    
    def createRadioButton(self, parent, label:str = "", isChecked:bool = False):    
        """Create a Radio Button widget."""
        return YRadioButtonGtk(parent, label, isChecked)

    def createReplacePoint(self, parent):
        """Create a ReplacePoint widget (GTK backend)."""
        return YReplacePointGtk(parent)

    def createDumbTab(self, parent):
        from .backends.gtk import YDumbTabGtk
        return YDumbTabGtk(parent)

    def createSpacing(self, parent, dim: YUIDimension, stretchable: bool = False, size_px: int = 0):
        """Create a Spacing/Stretch widget.

        - `dim`: primary dimension for spacing (YUIDimension)
        - `stretchable`: expand in primary dimension when True (minimum size = `size`)
        - `size_px`: spacing size in pixels (device units, integer)
        """
        return YSpacingGtk(parent, dim, stretchable, size_px)

    def createImage(self, parent, imageFileName, fallBackName=None):
        """Create an image widget.

        Args:
            parent: Parent widget or container.
            imageFileName: Path to an image file or a theme icon name.
            fallBackName: Optional label shown by text-mode backends instead of
                the image.  Ignored by GUI backends.  When omitted the basename
                of *imageFileName* is used by text-mode backends.
        """
        return YImageGtk(parent, imageFileName, fallBackName=fallBackName)
    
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
        """Create a Slider widget (GTK backend)."""
        from .backends.gtk import YSliderGtk
        return YSliderGtk(parent, label, minVal, maxVal, initialVal)
    
    def createVSpacing(self, parent, size_px: int = 16):
        """Create a Vertical Spacing widget."""
        return self.createSpacing(parent, YUIDimension.Vertical, stretchable=False, size_px=size_px)

    def createDateField(self, parent, label):
        """Create a DateField widget (GTK backend)."""
        return YDateFieldGtk(parent, label)

    def createLogView(self, parent, label, visibleLines, storedLines=0,
                      focus=YLogViewFocus.HEAD, reverse=False):
        """Create a LogView widget (GTK backend).

        Parameters
        ----------
        focus : YLogViewFocus, optional
            ``HEAD`` (default) keeps the viewport at the top;
            ``TAIL`` follows the last line on every append.
        reverse : bool
            When ``True`` new lines are prepended so the display is newest-first.
        """
        return YLogViewGtk(parent, label, visibleLines, storedLines,
                               focus=focus, reverse=reverse)

    def createTimeField(self, parent, label):
        """Create a TimeField widget (GTK backend)."""
        from .backends.gtk import YTimeFieldGtk
        try:
            return YTimeFieldGtk(parent, label)
        except Exception as e:
            logging.getLogger(__name__).exception("Failed to create YTimeFieldGtk: %s", e)
            raise

    def createFrame(self, parent, label: str=""):
        """Create a Frame widget."""
        return YFrameGtk(parent, label)

    def createPaned(self, parent, dimension: YUIDimension = YUIDimension.YD_HORIZ):
        """Create a Paned widget (GTK backend)."""
        from .backends.gtk import YPanedGtk
        try:
            return YPanedGtk(parent, dimension)
        except Exception as e:
            logging.getLogger(__name__).exception("Failed to create YPanedGtk: %s", e)
            raise