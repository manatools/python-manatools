"""
NCurses backend implementation for YUI
"""

import curses
import curses.ascii
import sys
import os
import time
import logging
from typing import Optional, Tuple
from .yui_common import *
from .backends.curses import *
from .backends.curses.commoncurses import _curses_open_context_menu

class YUICurses:
    def __init__(self):
        self._widget_factory = YWidgetFactoryCurses()
        self._optional_widget_factory = None
        self._application = YApplicationCurses()
        self._stdscr = None
        self._colors_initialized = False
        self._running = False
        
        # Initialize curses
        self._init_curses()
    
    def _init_curses(self):
        try:
            self._stdscr = curses.initscr()
            curses.noecho()
            curses.cbreak()
            try:
                curses.curs_set(1)  # Show cursor
            except curses.error:
                pass                # no cursor visibility control (e.g. vt100)
            self._stdscr.keypad(True)
            # Explicitly map Shift+Tab (\033[Z) to KEY_BTAB so it works on
            # Linux VT consoles (TERM=linux), whose terminfo has no kcbt entry.
            # Terminal emulators already provide the entry; define_key is a no-op there.
            try:
                curses.define_key("\033[Z", curses.KEY_BTAB)
            except Exception:
                pass

            # Enable colors if available
            if curses.has_colors():
                curses.start_color()
                try:
                    curses.use_default_colors()
                    background = -1
                except curses.error:
                    background = curses.COLOR_BLACK     # no default colors
                self._colors_initialized = True
                # Define some color pairs
                curses.init_pair(1, curses.COLOR_WHITE, curses.COLOR_BLUE)
                curses.init_pair(2, curses.COLOR_YELLOW, background)
                curses.init_pair(3, curses.COLOR_GREEN, background)
                curses.init_pair(4, curses.COLOR_RED, background)
        except Exception as e:
            print(f"Error initializing curses: {e}")
            self._cleanup_curses()
            raise
    
    def _resume_curses(self):
        """Put the terminal back in curses mode after shutdown().

        Destroying the last open dialog shuts curses down (cooked mode,
        echo, endwin). An application that then opens another dialog needs
        cbreak/noecho again, or keys reach it only line by line and function
        keys never do.
        """
        if not getattr(self, "_suspended", False) or not self._stdscr:
            return
        try:
            curses.noecho()
            curses.cbreak()
            self._stdscr.keypad(True)
            self._stdscr.refresh()      # leaves the endwin() state
            self._suspended = False
        except curses.error:
            pass

    def _cleanup_curses(self):
        try:
            if self._stdscr:
                self._suspended = True
                curses.nocbreak()
                self._stdscr.keypad(False)
                curses.echo()
                try:
                    curses.curs_set(1)
                except curses.error:
                    pass
                curses.endwin()
        except:
            pass

    def shutdown(self):
        """Restore terminal state for ncurses applications."""
        self._cleanup_curses()
    
    def __del__(self):
        self._cleanup_curses()
    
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
        """Return terminal dimensions in pixels using AUI's approximate cell metrics.

        Curses exposes terminal cells, not font pixel dimensions, so this uses
        the same nominal 8x16-pixel cell size as the ncurses dialog backend.
        """
        stdscr = getattr(self, "_stdscr", None)
        if stdscr is None:
            logging.getLogger(__name__).warning(
                "Unable to determine ncurses terminal size: screen is not initialized")
            return None

        try:
            rows, columns = stdscr.getmaxyx()
        except curses.error:
            logging.getLogger(__name__).warning(
                "Unable to read ncurses terminal size", exc_info=True)
            return None

        if rows <= 0 or columns <= 0:
            logging.getLogger(__name__).warning(
                "Unable to determine ncurses terminal size: invalid dimensions %r x %r",
                columns, rows)
            return None

        cell_width = YDialogCurses._CELL_WIDTH_PX
        cell_height = YDialogCurses._CELL_HEIGHT_PX
        logging.getLogger(__name__).debug(
            "Approximating ncurses pixel dimensions with AUI cell metrics (%d x %d pixels)",
            cell_width, cell_height)
        return int(columns * cell_width), int(rows * cell_height)

class YApplicationCurses:
    def __init__(self):
        self._application_title = "manatools Curses Application"
        self._product_name = "manatools AUI Curses"
        self._icon_base_path = ""
        self._icon = ""
        # About dialog metadata
        self._app_name = ""
        self._version = ""
        self._authors = ""
        self._description = ""
        self._license = ""
        self._credits = ""
        self._information = ""
        self._logo = ""
        # Wayland: no-op for ncurses (terminal has no window manager class)
        self._desktop_file_name = ""
        self._color_scheme = YColorScheme.System
        # Default directories: resolved via XDG, since the documents directory
        # name is locale-dependent and must not be hardcoded.
        self._default_documents_dir = documents_dir()

    def iconBasePath(self):
        return self._icon_base_path
    
    def setIconBasePath(self, new_icon_base_path):
        self._icon_base_path = new_icon_base_path
    
    def setProductName(self, product_name):
        self._product_name = product_name
    
    def productName(self):
        return self._product_name

    def setFullScreen(self, enabled: bool = True):
        """Do nothing: the terminal owns its window's full-screen state."""
        return

    def fullScreen(self) -> bool:
        """Return False: the terminal's window state is not available."""
        return False

    def toggleFullScreen(self):
        """Do nothing: the terminal owns its window's full-screen state."""
        return

    def setApplicationIcon(self, Icon):
        """Set the application icon."""
        self._icon = Icon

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

    def askForExistingDirectory(self, startDir: str, headline: str):
        """
        NCurses overlay dialog to select an existing directory.
        Presents a navigable list of directories similar to a simple file manager.
        """
        try:
            start_dir = startDir if (startDir and os.path.isdir(startDir)) else os.path.expanduser('~')
            return self._browse_paths(start_dir, select_file=False, headline=headline or "Select Directory", reason='directory')
        except Exception:
            return ""

    def askForExistingFile(self, startWith: str, filter: str, headline: str):
        """
        NCurses overlay dialog to select an existing file.
        Shows a navigable list of directories and files, honoring simple filters like "*.txt;*.md".
        """
        try:
            if startWith and os.path.isfile(startWith):
                start_dir = os.path.dirname(startWith)
            elif startWith and os.path.isdir(startWith):
                start_dir = startWith
            else:
                # Default to Documents if available, else home
                start_dir = self._default_documents_dir if os.path.isdir(self._default_documents_dir) else os.path.expanduser('~')
            return self._browse_paths(start_dir, select_file=True, headline=headline or "Open File", filter_str=filter, reason='file')
        except Exception:
            return ""

    def askForSaveFileName(self, startWith: str, filter: str, headline: str):
        """
        NCurses overlay to choose a filename: navigate directories and type the name.
        """
        try:
            if startWith and os.path.isfile(startWith):
                start_dir = os.path.dirname(startWith)
                default_name = os.path.basename(startWith)
            elif startWith and os.path.isdir(startWith):
                start_dir = startWith
                default_name = ""
            else:
                start_dir = self._default_documents_dir if os.path.isdir(self._default_documents_dir) else os.path.expanduser('~')
                default_name = ""
            return self._browse_paths(start_dir, select_file=True, headline=headline or "Save File", filter_str=filter, reason='save', default_name=default_name)
        except Exception:
            return ""

    def applicationIcon(self):
        """Get the application icon."""
        return self._icon

    def setApplicationTitle(self, title):
        """Set the application title."""
        self._application_title = title
        if sys.platform == 'win32':
            # The legacy Windows console prints OSC sequences verbatim
            try:
                import ctypes
                ctypes.windll.kernel32.SetConsoleTitleW(str(title))
            except Exception:
                pass
            return
        # Update terminal/window title for xterm-like terminals when stdout is a TTY
        escape_sequences = [
            f"\033]0;{title}\007",   # Standard
            f"\033]1;{title}\007",   # Icon name
            f"\033]2;{title}\007",   # Window title
            f"\033]30;{title}\007",  # Konsole variant 1
            f"\033]31;{title}\007",  # Konsole variant 2
        ]
        try:
            for seq in escape_sequences:
                sys.stdout.write(seq)
            sys.stdout.flush()            
        except Exception:
            pass

    def applicationTitle(self):
        """Get the application title."""
        return self._application_title

    @property
    def desktop_file_name(self) -> str:
        """No-op on ncurses: terminal applications have no Wayland app_id.
        Stored for API compatibility with the Qt and GTK backends.
        """
        return self._desktop_file_name

    @desktop_file_name.setter
    def desktop_file_name(self, value: str):
        self._desktop_file_name = value or ""
        # No action needed for ncurses; terminal has no WM class / Wayland app_id.

    def setApplicationIcon(self, Icon):
        """Set the application title."""
        self._icon = Icon

    def applicationIcon(self):
        """Get the application title."""
        return self.__icon
    
    def isTextMode(self) -> bool:
        """Indicate that this is a text-mode (ncurses) application."""
        return True

    def openContextMenu(self, items) -> bool:
        """Show a context menu for the widget that posted ContextMenuActivated.

        items is a root YMenuItem or a list of YMenuItem. Non-blocking: a pick
        arrives as YMenuEvent, a dismissal as a YWidgetEvent with reason
        ContextMenuCancelled. Returns False if no menu was shown.
        """
        dlg = YDialogCurses.currentDialog(doThrow=False)
        if dlg is None:
            return False
        return _curses_open_context_menu(dlg, items)

    def setColorScheme(self, scheme):
        """Request a color scheme: YColorScheme.System, Light or Dark.

        Stored only for now: curses widgets draw on the terminal's own
        colors. The planned ncurses restyle (semantic color roles) will
        read colorScheme() as its theme selector.
        """
        if not isinstance(scheme, YColorScheme):
            raise TypeError(f"scheme must be a YColorScheme, got {type(scheme).__name__}")
        self._color_scheme = scheme

    def colorScheme(self):
        """The requested color scheme (YColorScheme); default System."""
        return self._color_scheme

    def effectiveColorScheme(self):
        """The resolved scheme: YColorScheme.Light or Dark, never System.

        Best effort: terminals rarely expose their background, so System
        is assumed Dark (the common terminal default).
        """
        if self._color_scheme is not YColorScheme.System:
            return self._color_scheme
        return YColorScheme.Dark

    def busyCursor(self):
        """Set busy cursor (not applicable in ncurses)."""
        pass

    def normalCursor(self):
        """Set normal cursor (not applicable in ncurses)."""
        pass

    # --- Internal helpers for ncurses file/directory chooser ---
    # The listing and filter logic is backend-agnostic and lives in yui_common
    # so every backend's chooser behaves identically.
    def _parse_filter_patterns(self, filter_str: str):
        return parse_filter_patterns(filter_str)

    def _list_entries(self, current_dir: str, select_file: bool, patterns):
        return list_entries(current_dir, select_file, patterns)

    def _browse_paths(self, start_dir: str, select_file: bool, headline: str, filter_str: str = "", reason: str = "file", default_name: str = ""):
        """
            Unified ncurses overlay to navigate directories and pick a file, directory or save path.
            - `reason` in ('file', 'directory', 'save') controls final behavior.
            - Uses a `YTableCurses` with a single "Name" column to list entries.
            - Avoids race between refresh and button-based selection by keeping
              the current selection in a label/input field that is updated on
              SelectionChanged and read when the Select/Save button is pressed.
        """
        current_dir = start_dir if os.path.isdir(start_dir) else os.path.expanduser('~')
        patterns = self._parse_filter_patterns(filter_str)

        # Build dialog UI
        dlg = YDialogCurses(YDialogType.YPopupDialog, YDialogColorMode.YDialogNormalColor)
        root = YVBoxCurses(dlg)
        YLabelCurses(root, headline, isHeading=True)
        path_lbl = YLabelCurses(root, f"Current: {current_dir}")

        # Table with single "Name" column
        header = YTableHeader()
        header.addColumn("Name")
        table = YTableCurses(root, header, multiSelection=False)
        try:
            table.setWeight(YUIDimension.YD_VERT, 1)
        except Exception:
            pass

        # Selection preview and optional filename input (useful for save)
        selected_lbl = YLabelCurses(root, "Selected: ")
        filename_input = None
        if reason == 'save':
            filename_input = YInputFieldCurses(root, label="Filename:")
            try:
                if default_name:
                    filename_input.setValue(default_name)
            except Exception:
                pass

        # Buttons
        buttons = YHBoxCurses(root)
        btn_label = "Save" if reason == 'save' else "Select"
        btn_select = YPushButtonCurses(buttons, btn_label)
        btn_cancel = YPushButtonCurses(buttons, "Cancel")

        selected_item_data = None

        def refresh_listing(dir_path):
            nonlocal selected_item_data
            try:
                table.deleteAllItems()
                for (label, path, typ) in self._list_entries(dir_path, select_file, patterns):
                    it = YTableItem(label)
                    try:
                        it.addCell(label)
                        it.setData({'path': path, 'type': typ})
                    except Exception:
                        pass
                    table.addItem(it)
                # reset selection state when navigating
                selected_item_data = None
                try:
                    selected_lbl.setText("Selected: ")
                except Exception:
                    pass
            except Exception:
                pass

        refresh_listing(current_dir)
        try:
            dlg.open()
        except Exception:
            return ""

        # Event loop
        result = ""
        while True:
            ev = dlg.waitForEvent()
            if isinstance(ev, YCancelEvent):
                result = ""
                break
            if isinstance(ev, YWidgetEvent):
                w = ev.widget()
                if w == btn_cancel and ev.reason() == YEventReason.Activated:
                    result = ""
                    break

                # Select/Save pressed: read from selection preview / input field
                if w == btn_select and ev.reason() == YEventReason.Activated:
                    try:
                        # If save: prefer filename_input value; if a file was selected,
                        # use that name as default when input is empty.
                        if reason == 'save':
                            name = None
                            try:
                                if filename_input is not None:
                                    name = filename_input.value()
                            except Exception:
                                name = None
                            if selected_item_data and selected_item_data.get('type') == 'file':
                                sel_base = os.path.basename(selected_item_data.get('path'))
                                if not name:
                                    name = sel_base
                            if name:
                                result = os.path.join(current_dir, name)
                                break
                            # if no name, ignore press
                            continue

                        # Directory selection: if a directory row is selected, return it,
                        # otherwise return current_dir
                        if reason == 'directory':
                            if selected_item_data and selected_item_data.get('type') == 'dir':
                                result = selected_item_data.get('path')
                            else:
                                result = current_dir
                            break

                        # File selection: if a file row is selected, return it
                        if reason == 'file':
                            if selected_item_data and selected_item_data.get('type') == 'file':
                                result = selected_item_data.get('path')
                                break
                            # nothing selected: ignore
                            continue
                    except Exception:
                        continue

                # Table selection changed: either navigate into directories or update preview
                if w == table and ev.reason() == YEventReason.SelectionChanged:
                    try:
                        sel = table.selectedItems()
                        if not sel:
                            selected_item_data = None
                            try:
                                selected_lbl.setText("Selected: ")
                            except Exception:
                                pass
                            continue
                        item = sel[0]
                        data = item.data() if hasattr(item, 'data') else None
                        if not data or 'path' not in data:
                            selected_item_data = None
                            try:
                                selected_lbl.setText("Selected: ")
                            except Exception:
                                pass
                            continue
                        if data.get('type') == 'dir':
                            # navigate into directory
                            current_dir = data['path']
                            try:
                                path_lbl.setText(f"Current: {current_dir}")
                            except Exception:
                                pass
                            refresh_listing(current_dir)
                            continue
                        else:
                            # file selected: update preview and prefill filename when saving
                            selected_item_data = data
                            try:
                                selected_lbl.setText(f"Selected: {os.path.basename(data.get('path'))}")
                            except Exception:
                                pass
                            if reason == 'save' and filename_input is not None:
                                try:
                                    filename_input.setValue(os.path.basename(data.get('path')))
                                except Exception:
                                    pass
                    except Exception:
                        continue

        try:
            dlg.destroy()
        except Exception:
            pass
        return result


class YWidgetFactoryCurses:
    def __init__(self):
        pass
    
    def createMainDialog(self, color_mode=YDialogColorMode.YDialogNormalColor):
        return YDialogCurses(YDialogType.YMainDialog, color_mode)

    def createPopupDialog(self, color_mode=YDialogColorMode.YDialogNormalColor):
        return YDialogCurses(YDialogType.YMainDialog, color_mode)
    
    def createVBox(self, parent):
        return YVBoxCurses(parent)
    
    def createHBox(self, parent):
        return YHBoxCurses(parent)
    
    def createLabel(self, parent, text, isHeading=False, isOutputField=False):
        return YLabelCurses(parent, text, isHeading, isOutputField)
    
    def createHeading(self, parent, label):
        return YLabelCurses(parent, label, isHeading=True)
    
    def createInputField(self, parent, label, password_mode=False):
        return YInputFieldCurses(parent, label, password_mode)

    def createIntField(self, parent, label, minVal, maxVal, initialVal):
        return YIntFieldCurses(parent, label, minVal, maxVal, initialVal)

    def createMultiLineEdit(self, parent, label):
        return YMultiLineEditCurses(parent, label)
    
    def createPushButton(self, parent, label):
        return YPushButtonCurses(parent, label)

    def createIconButton(self, parent, iconName, fallbackTextLabel):
        ''' create a button with a fallback text label in ncurses'''
        return YPushButtonCurses(parent, label=fallbackTextLabel, icon_name=iconName, icon_only=True)
    
    def createCheckBox(self, parent, label, is_checked=False):
        return YCheckBoxCurses(parent, label, is_checked)
    
    def createComboBox(self, parent, label, editable=False):
        return YComboBoxCurses(parent, label, editable)
    
    def createSelectionBox(self, parent, label):
        return YSelectionBoxCurses(parent, label)

    #Multi-selection box variant
    def createMultiSelectionBox(self, parent, label):
        return YSelectionBoxCurses(parent, label, multi_selection=True)

    # Alignment helpers
    def createLeft(self, parent):
        return YAlignmentCurses(parent, horAlign=YAlignmentType.YAlignBegin,  vertAlign=YAlignmentType.YAlignUnchanged)

    def createRight(self, parent):
        return YAlignmentCurses(parent, horAlign=YAlignmentType.YAlignEnd, vertAlign=YAlignmentType.YAlignUnchanged)

    def createTop(self, parent):
        return YAlignmentCurses(parent, horAlign=YAlignmentType.YAlignUnchanged,   vertAlign=YAlignmentType.YAlignBegin)

    def createBottom(self, parent):
        return YAlignmentCurses(parent, horAlign=YAlignmentType.YAlignUnchanged,   vertAlign=YAlignmentType.YAlignEnd)

    def createHCenter(self, parent):
        return YAlignmentCurses(parent, horAlign=YAlignmentType.YAlignCenter, vertAlign=YAlignmentType.YAlignUnchanged)

    def createVCenter(self, parent):
        return YAlignmentCurses(parent, horAlign=YAlignmentType.YAlignUnchanged,      vertAlign=YAlignmentType.YAlignCenter)

    def createHVCenter(self, parent):
        return YAlignmentCurses(parent, horAlign=YAlignmentType.YAlignCenter, vertAlign=YAlignmentType.YAlignCenter)

    def createAlignment(self, parent, horAlignment: YAlignmentType, vertAlignment: YAlignmentType):
        """Create a generic YAlignment using YAlignmentType enums (or compatible specs)."""
        return YAlignmentCurses(parent, horAlign=horAlignment, vertAlign=vertAlignment)

    def createMinWidth(self, parent, minWidth: int):
        a = YAlignmentCurses(parent, horAlign=YAlignmentType.YAlignUnchanged, vertAlign=YAlignmentType.YAlignUnchanged)
        try:
            a.setMinWidth(int(minWidth))
        except Exception:
            pass
        return a

    def createMinHeight(self, parent, minHeight: int):
        a = YAlignmentCurses(parent, horAlign=YAlignmentType.YAlignUnchanged, vertAlign=YAlignmentType.YAlignUnchanged)
        try:
            a.setMinHeight(int(minHeight))
        except Exception:
            pass
        return a

    def createMinSize(self, parent, minWidth: int, minHeight: int):
        a = YAlignmentCurses(parent, horAlign=YAlignmentType.YAlignUnchanged, vertAlign=YAlignmentType.YAlignUnchanged)
        try:
            a.setMinSize(int(minWidth), int(minHeight))
        except Exception:
            pass
        return a

    def createTree(self, parent, label, multiselection=False, recursiveselection = False):
        """Create a Tree widget."""
        return YTreeCurses(parent, label, multiselection, recursiveselection)    
 
    def createFrame(self, parent, label: str=""):
        """Create a Frame widget."""
        return YFrameCurses(parent, label)

    def createCheckBoxFrame(self, parent, label: str = "", checked: bool = False):
        """Create a CheckBox Frame widget."""
        return YCheckBoxFrameCurses(parent, label, checked)
    
    def createProgressBar(self, parent, label, max_value=100):
        """Create a Progress Bar widget."""
        return YProgressBarCurses(parent, label, max_value)

    def createRadioButton(self, parent, label="", isChecked=False):
        """Create a Radio Button widget."""
        return YRadioButtonCurses(parent, label, isChecked)

    def createTable(self, parent, header: YTableHeader, multiSelection=False):
        """Create a Table widget (curses backend)."""
        return YTableCurses(parent, header, multiSelection)

    def createRichText(self, parent, text: str = "", plainTextMode: bool = False):
        """Create a RichText widget (curses backend)."""
        return YRichTextCurses(parent, text, plainTextMode)

    def createHtmlView(self, parent, html: str = ""):
        """Create a read-only HTML view rendered as text (curses backend)."""
        return YHtmlViewCurses(parent, html)

    def createChartPie(self, parent, label: str = ""):
        """Create a pie chart (shown as a bar list in a terminal)."""
        return YChartPieCurses(parent, label)

    def createChartBar(self, parent, label: str = ""):
        """Create a bar chart (always horizontal block bars in a terminal)."""
        return YChartBarCurses(parent, label)

    def createChartGauge(self, parent, label: str = ""):
        """Create a gauge (a horizontal meter in a terminal)."""
        return YChartGaugeCurses(parent, label)

    def createChartSegmentBar(self, parent, label: str = ""):
        """Create a partition-map segment bar (one row of colored slots)."""
        return YChartSegmentBarCurses(parent, label)

    def createMenuBar(self, parent):
        """Create a MenuBar widget (curses backend)."""
        return YMenuBarCurses(parent)

    def createReplacePoint(self, parent):
        """Create a ReplacePoint widget (curses backend)."""
        return YReplacePointCurses(parent)

    def createDumbTab(self, parent):
        """Create a DumbTab widget (curses backend)."""
        return YDumbTabCurses(parent)

    def createSpacing(self, parent, dim: YUIDimension, stretchable: bool = False, size_px: int = 0):
        """Create a Spacing/Stretch widget.

        - `dim`: primary dimension for spacing (YUIDimension)
        - `stretchable`: expand in primary dimension when True (minimum size = `size`)
        - `size_px`: spacing size in pixels (integer), converted to character cells
            using 8 px/char horizontally and ~16 px/row vertically.
        """
        return YSpacingCurses(parent, dim, stretchable, size_px)

    def createImage(self, parent, imageFileName, fallBackName=None):
        """Create an image widget as an empty frame for curses.

        Args:
            parent: Parent widget or container.
            imageFileName: Path to an image file or a theme icon name.
                Not rendered in curses; used only as a fallback label source.
            fallBackName: Optional text shown centred inside the placeholder
                frame.  When omitted the basename of *imageFileName* is used.
        """
        return YImageCurses(parent, imageFileName, fallBackName=fallBackName)
    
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
    
    def createVSpacing(self, parent, size_px: int = 16):
        """Create a Vertical Spacing widget."""
        return self.createSpacing(parent, YUIDimension.Vertical, stretchable=False, size_px=size_px)

    def createSlider(self, parent, label: str, minVal: int, maxVal: int, initialVal: int):
        """Create a Slider widget (ncurses backend)."""
        return YSliderCurses(parent, label, minVal, maxVal, initialVal)

    def createDateField(self, parent, label):
        """Create a DateField widget (curses backend)."""
        return YDateFieldCurses(parent, label)

    def createLogView(self, parent, label, visibleLines, storedLines=0,
                      focus=YLogViewFocus.HEAD, reverse=False):
        """Create a LogView widget (ncurses backend).

        Parameters
        ----------
        focus : YLogViewFocus, optional
            ``HEAD`` (default) keeps the viewport at the top;
            ``TAIL`` follows the last line on every append.
        reverse : bool
            When ``True`` new lines are prepended so the display is newest-first.
        """
        return YLogViewCurses(parent, label, visibleLines, storedLines,
                                  focus=focus, reverse=reverse)

    def createTimeField(self, parent, label):
        """Create a TimeField widget (ncurses backend)."""
        from .backends.curses import YTimeFieldCurses
        try:
            return YTimeFieldCurses(parent, label)
        except Exception as e:
            logging.getLogger(__name__).exception("Failed to create YTimeFieldCurses: %s", e)
            raise

    def createPaned(self, parent, dimension: YUIDimension = YUIDimension.YD_HORIZ):
        """Create a Paned widget (ncurses backend)."""
        from .backends.curses import YPanedCurses
        try:
            return YPanedCurses(parent, dimension)
        except Exception as e:
            logging.getLogger(__name__).exception("Failed to create YPanedCurses: %s", e)
            raise
