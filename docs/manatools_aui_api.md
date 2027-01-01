# manatools AUI — Complete API Reference

## Overview

`manatools.aui` is a backend-agnostic UI abstraction layer inspired by libyui. It supports four backends: **GTK4**, **Qt6 (PySide6)**, **NCurses**, and **Web**. Application code uses a single API regardless of the backend in use.

```python
from manatools.aui.yui import YUI, YUI_ui
```

---

## 1. Backend Selection and Initialization

The backend is selected at startup by reading the `MUI_BACKEND` environment variable. Accepted values are `gtk`, `qt`, `ncurses`, and `web` (case-insensitive). When the variable is not set, backends are probed in this order: Qt → GTK → NCurses. The Web backend must be selected explicitly.

```python
import os
os.environ["MUI_BACKEND"] = "gtk"   # force GTK backend

from manatools.aui.yui import YUI, YUI_ui
```

### Obtaining the UI and application objects

```python
ui  = YUI.ui()          # YUI singleton (also: YUI_ui())
app = YUI.app()         # backend application object
# aliases: YUI.application(), YUI.yApp()
factory = ui.widgetFactory()
backend_name = YUI.backend_name()  # "qt", "gtk", "ncurses", or "web"
screen_size = ui.screenSize()      # (width, height), or None
```

`screenSize()` returns the available primary-screen dimensions for graphical
backends when they can be determined. For NCurses it returns terminal columns
and rows converted to pixels using the AUI's nominal 8x16-pixel cell metrics.
This NCurses value is approximate because curses does not expose terminal font
pixel dimensions. For Web it returns `None` because the browser viewport is
not desktop screen geometry.

### Full-screen mode

`AppArgs` accepts `--full-screen` to request full-screen mode when the
application starts. GTK 4 and Qt 6 apply the request to the main window;
press **F11** to toggle it. Without the option, the window opens normally.
For example, run `MUI_BACKEND=gtk python -m examples.full_screen --full-screen`
from the project root.

Ncurses already fills the terminal viewport, while web fills the browser
viewport. Neither backend controls the host window: `setFullScreen()` and
`toggleFullScreen()` are no-ops, and `fullScreen()` returns `False` because
the host window state is unavailable. F11 is left to the terminal emulator
or browser, subject to their own shortcuts and configuration.

Applications can also control the state directly with
`YUI.application().setFullScreen(True)` and
`YUI.application().toggleFullScreen()`. See
[`examples/full_screen.py`](../examples/full_screen.py) for a runnable example.

### NCurses shutdown

For the NCurses backend, always call `ui.shutdown()` before the process exits to restore the terminal:

```python
ui = YUI_ui()
try:
    ...
finally:
    ui.shutdown()   # NCurses only; no-op on GUI backends
```

### NCurses terminal capabilities

The NCurses backend adapts to what the terminal's terminfo entry (`TERM`)
reports: it runs on monochrome terminals such as `vt100` (no colors, no
cursor-visibility control) as well as on 8-, 16-, 88- and 256-color
terminals. Charts follow the color depth and switch to ASCII glyphs where
Unicode blocks cannot be shown; `MUI_CURSES_ASCII=1` forces ASCII glyphs,
`MUI_CURSES_ASCII=0` forces Unicode (see §8.14e).

```bash
tput colors                       # what curses will see (-1 or 0 = no colors)
TERM=xterm-256color python3 app.py
MUI_CURSES_ASCII=1 python3 app.py # e.g. on a real DEC terminal or a non-UTF-8 console
```

---

## 2. Enums

All enums are importable from `manatools.aui.yui` (they are re-exported from `yui_common`).

### YUIDimension

```python
class YUIDimension(Enum):
    YD_HORIZ  = 0   # Horizontal = 0 (alias)
    Horizontal = 0
    YD_VERT   = 1   # Vertical = 1 (alias)
    Vertical  = 1
```

### YAlignmentType

```python
class YAlignmentType(Enum):
    YAlignUnchanged = 0   # do not force alignment
    YAlignBegin     = 1   # left / top
    YAlignEnd       = 2   # right / bottom
    YAlignCenter    = 3   # center
```

### YDialogType

```python
class YDialogType(Enum):
    YMainDialog   = 0
    YPopupDialog  = 1
    YWizardDialog = 2
```

### YDialogColorMode

```python
class YDialogColorMode(Enum):
    YDialogNormalColor = 0
    YDialogInfoColor   = 1
    YDialogWarnColor   = 2
```

### YEventType

```python
class YEventType(Enum):
    NoEvent       = 0
    WidgetEvent   = 1
    MenuEvent     = 2
    KeyEvent      = 3
    CancelEvent   = 4
    TimeoutEvent  = 5
```

### YEventReason

```python
class YEventReason(Enum):
    Activated            = 0
    ValueChanged         = 1
    SelectionChanged     = 2
    ContextMenuActivated = 3   # right-click (F2 in NCurses) on a widget, see §7 Context menus
    ContextMenuCancelled = 4   # a context menu was dismissed without a pick
```

### YCheckBoxState

```python
class YCheckBoxState(Enum):
    YCheckBox_dont_care = -1   # tri-state: indeterminate
    YCheckBox_off       = 0
    YCheckBox_on        = 1
```

### YButtonRole

```python
class YButtonRole(Enum):
    YCustomButton = 0
    YOKButton     = 1
    YCancelButton = 2
    YHelpButton   = 3
```

### YLogViewFocus

Controls the automatic-scroll policy of a `YLogView` widget.

```python
class YLogViewFocus(Enum):
    HEAD = 0   # anchor at first line — no auto-scroll on append (default)
    TAIL = 1   # follow last line  — scroll to newest on every append
```

| Value | Behaviour |
|---|---|
| `HEAD` | The viewport stays where it is when `appendLines()` is called. The user must scroll manually to see new content. |
| `TAIL` | After every `appendLines()` call the widget automatically scrolls to the **end of the rendered text**. In **normal order** (oldest-at-top) the end is the newest line; in **reverse order** (newest-at-top) the end is the oldest line. The same scroll is applied when the widget is first shown if lines were added before the dialog was displayed. |

### YHtmlBasePolicy

How a `YHtmlView` treats relative URLs (see §8.14b).

```python
class YHtmlBasePolicy(Enum):
    NoBase       = 0   # <base href> ignored; relative links reported verbatim (default)
    DocumentBase = 1   # relative links resolved against the document's <base href>
```

### YChartLegendPosition

Where a chart (`YChartPie`, `YChartBar`, `YChartGauge`) places its legend (see §8.14c, §8.14d, §8.14f).

```python
class YChartLegendPosition(Enum):
    Right  = 0   # legend right of the plot (default)
    Bottom = 1   # legend under the plot
    Hidden = 2   # no legend
```

### YChartBarOrientation

Direction `YChartBar` bars grow in (see §8.14d).

```python
class YChartBarOrientation(Enum):
    Vertical   = 0   # bars grow up, categories along the x axis (default)
    Horizontal = 1   # bars grow right, categories along the y axis
```

---

## 3. Exception Classes

```python
class YUIException(Exception): ...
class YUIWidgetNotFoundException(YUIException): ...
class YUINoDialogException(YUIException): ...
class YUIInvalidWidgetException(YUIException): ...
```

All exceptions derive from `YUIException`. `YUINoDialogException` is raised when dialog-level operations (e.g. `currentDialog()`) are called with no open dialog.

---

## 4. Event Classes

All event objects are returned by `dialog.waitForEvent()` or `dialog.pollEvent()`.

### YEvent (base)

```python
ev.eventType()  -> YEventType
ev.widget()     -> YWidget | None   # widget that generated the event
ev.reason()     -> YEventReason | None
ev.serial()     -> int
```

### YWidgetEvent

Generated when the user interacts with a widget (button press, field change, etc.).

```python
isinstance(ev, YWidgetEvent)  # True when ev.eventType() == YEventType.WidgetEvent
ev.widget()   # the widget
ev.reason()   # e.g. YEventReason.Activated
```

### YKeyEvent

```python
ev.keySymbol()   -> str   # e.g. "F1", "Return", "Escape"
ev.focusWidget() -> YWidget | None
```

### YMenuEvent

Generated when a menu item is activated.

```python
ev.item()    -> YMenuItem | None
ev.id()      -> str | None
ev.widget()  -> YWidget | None   # widget a context menu was opened on;
                                 # None for menu bar items and rich text links
```

For context menu picks `ev.id()` is the `/`-joined labels from the top-level entry down to the item (e.g. `"&Move to/&Trash"`), i.e. the label itself for top-level entries.

### YTimeoutEvent

Fired when `waitForEvent(timeout_millisec)` times out before a user action.

```python
ev.eventType() == YEventType.TimeoutEvent
```

### YCancelEvent

Generated when the user closes the dialog via the window manager (close button, Escape, Ctrl-C in NCurses).

```python
ev.eventType() == YEventType.CancelEvent
```

---

## 5. YWidget Base API

Every widget returned by the factory inherits from `YWidget`. The methods below are available on all widgets regardless of backend.

### Identity

```python
w.id()             -> str    # auto-generated unique identifier
w.widgetClass()    -> str    # class name string (e.g. "YPushButton")
w.widgetPathName() -> str    # full path in widget hierarchy
w.debugLabel()     -> str    # human-readable label for debugging
```

### Tree navigation

```python
w.parent()         -> YWidget | None
w.hasParent()      -> bool
w.firstChild()     -> YWidget | None
w.lastChild()      -> YWidget | None
w.childrenCount()  -> int
w.hasChildren()    -> bool
w.addChild(child)
w.removeChild(child)
w.deleteChildren()          # remove all logical children
w.findDialog()     -> YWidget | None   # nearest ancestor dialog
```

### Enable / disable

```python
w.setEnabled(enabled: bool = True)
w.setDisabled()           # shortcut for setEnabled(False)
w.isEnabled() -> bool
```

### Visibility

```python
w.setVisible(visible: bool = True)
w.visible() -> bool
```

### Layout weight

Weights control how extra space is distributed among siblings in a container. The values are non-negative integers; what matters is the ratio between sibling weights.

```python
w.setWeight(dim: YUIDimension, weight: int)
w.weight(dim: YUIDimension) -> int
```

Example — split a VBox in a 2/3 : 1/3 ratio:

```python
top_widget.setWeight(YUIDimension.YD_VERT, 67)
bot_widget.setWeight(YUIDimension.YD_VERT, 33)
```

Weights of 0 (the default) mean the widget has no preference; allocation falls back to equal distribution or natural sizes.

### Stretchability

```python
w.setStretchable(dim: YUIDimension, stretch: bool)
w.stretchable(dim: YUIDimension) -> bool
```

A stretchable widget expands to fill available space in the given dimension. `setWeight` implies stretchability on that axis.

### Notifications

```python
w.setNotify(notify: bool = True)
w.notify() -> bool
```

When `notify` is `True` (default), the widget posts a `YWidgetEvent` each time its value or selection changes.

```python
w.setNotifyContextMenu(notify: bool = True)
w.notifyContextMenu() -> bool   # default False
```

When set, a right-click on the widget (F2 in NCurses) posts a `YWidgetEvent` with reason `ContextMenuActivated` instead of showing nothing; the application answers with `app.openContextMenu()` (see §7 Context menus). Supported by tables, trees and (multi-)selection boxes. Can be toggled at any time.

### Help text / tooltip

```python
w.setHelpText(text: str)
w.helpText() -> str
```

### Function key shortcut

```python
w.setFunctionKey(fkey_no: int)   # e.g. 1 → F1
w.functionKey() -> int
```

---

## 6. Dialog API

Dialogs are created via the factory (see §7) and manage the event loop.

### Static helpers

```python
dialog.currentDialog(doThrow=True)   -> YDialog   # topmost open dialog
dialog.topmostDialog(doThrow=True)   -> YDialog   # alias
dialog.isTopmostDialog()             -> bool
```

### Instance methods

```python
dialog.open()                        # present the dialog (called automatically by waitForEvent)
dialog.activate()                    -> bool  # raise/focus an open dialog
dialog.isOpen()                      -> bool
dialog.width()                       -> int   # current dialog width in pixels (positive)
dialog.height()                      -> int   # current dialog height in pixels (positive)
dialog.setSize(w: int, h: int)      # request a dialog size in pixels
dialog.destroy(doThrow=True)         # close and remove from stack
```

`width()` and `height()` always return positive integers that are safe to pass to
size APIs such as `createMinSize()`. GUI backends return the current window size
in pixels; terminal backends map the current character-grid size to pixels.

`activate()` brings an open dialog to the foreground and focuses it. It returns
`False` if the dialog is not open. Qt restores and raises the window, GTK presents
it, NCurses makes it the current dialog and requests a redraw, and Web focuses the
dialog in the connected browser page (subject to browser window-focus policies).

`setSize(w, h)` validates that both values are positive integers and ignores
invalid requests. On Qt and GTK it behaves like a manual window resize:
if called before `open()` the dialog starts with that size, if called after
`open()` it is applied to the live window. Existing minimum-size constraints
(such as `createMinSize()`) are always respected, so the effective size never
goes below the established minimum. NCurses and Web backends intentionally
implement `setSize()` as a no-op.

### Event loop

```python
ev = dialog.waitForEvent(timeout_millisec: int = 0) -> YEvent
```

Blocks until an event is available. If `timeout_millisec > 0` a `YTimeoutEvent` is delivered after the interval. In GTK and Qt the call runs a nested event-loop iteration so other windows remain responsive.

Events are queued per dialog, in FIFO order:

- an event already queued is returned at once, one per call, oldest first;
- a timeout is reported only when nothing else happened;
- input made while the application is busy between two calls is not lost: it
  arrives at the next call;
- events from widgets that were disabled (or whose container was disabled), or
  removed from the dialog (e.g. by `ReplacePoint.deleteChildren()`), by the
  time they are delivered are dropped; so are menu events for an item that was
  disabled meanwhile.  Disabling a button at the start of a slow handler is
  therefore enough to ignore a second click made in the same loop pass;
- changes made from code (`setValue()`, `selectItem()`, ...) post nothing,
  even on widgets whose toolkit signals fire for them: on Qt, GTK and NCurses
  only events posted while the dialog dispatches toolkit input (inside
  `waitForEvent()` or `pollEvent()`) are kept.  Input dispatched by the
  application itself outside these calls (e.g. its own
  `QApplication.processEvents()`) is not delivered;
- each dialog has its own queue: events for the main dialog made while a popup
  runs its own loop stay queued for the main dialog.  At most 256 events are
  kept; beyond that the oldest are dropped with a warning.

```python
ev = dialog.pollEvent() -> YEvent | None
```

Non-blocking variant: processes pending toolkit events once and returns the oldest queued event, or `None`. It never starts a nested loop and never returns a `YTimeoutEvent` unless one was queued by `wakeUp()`. Useful inside a long redraw to check for user input and stop early.

```python
dialog.wakeUp() -> None
```

Asks the dialog's event loop to return a `YTimeoutEvent` now. It is the only
dialog method that may be called **from any thread**; it is meant for worker
threads, D-Bus or network callbacks that have put something in the
application's own queue and want the GUI thread to look at it.

- If no event is queued, the running `waitForEvent()` returns a
  `YTimeoutEvent` immediately; if no wait is running, the next
  `waitForEvent()` (or `pollEvent()`) returns it at once.
- If an event is already queued, it does nothing: that event is returned
  first and the application gets its chance on the next timeout or wake.
- Several calls before the next wait coalesce into **one** `YTimeoutEvent`.
- On a dialog that is not open (destroyed, or not opened yet) it is a no-op
  and never raises.
- It reuses `YTimeoutEvent` on purpose: loops that already do "on timeout,
  check the backend queue" work unchanged, they only stop needing a short
  timeout.

Everything else, including posting events and touching widgets, belongs to
the GUI thread. Application data never travels through the dialog: it stays
in the application's queue, `wakeUp()` only says "look at it".

### Default button

```python
dialog.setDefaultButton(button)      -> bool   # a YPushButton of this dialog; None clears it
button.setDefault(True)                        # same, from the button side
button.default()                     -> bool
```

A dialog has at most one default button: setting a new one clears the previous. Pressing Enter posts the default button's `YWidgetEvent` (reason `Activated`), also while the focus is in a single-line input (input field, password field, int field, editable combo box); the value typed so far is already readable from the field when the event arrives. Widgets that use Enter themselves keep it: a focused button is pressed instead, a multi-line edit takes the newline, tables and trees activate the row, an open menu picks its item. A disabled or hidden default button does nothing. In the web backend Enter goes to the topmost dialog, so a popup's default button wins over the one of the window behind it.

Leave a destructive confirmation without a default button, so that Enter cannot trigger it by accident.

### Typical event loop pattern

```python
while True:
    ev = dlg.waitForEvent()
    if ev.eventType() == YEventType.CancelEvent:
        break
    if ev.eventType() == YEventType.WidgetEvent:
        if ev.widget() == ok_btn:
            # handle OK
            break
dlg.destroy()
```

### Waking the loop from another thread

The basic pattern: the producer puts its data in a thread-safe queue and
wakes the dialog; the GUI thread drains the queue on `TimeoutEvent`.

```python
import queue, threading

backend_queue = queue.SimpleQueue()

def worker():                            # any thread
    for item in produce():
        backend_queue.put(item)
        dlg.wakeUp()

threading.Thread(target=worker, daemon=True).start()

while True:
    ev = dlg.waitForEvent()              # no timeout: no polling
    et = ev.eventType()
    if et == YEventType.CancelEvent:
        break
    if et == YEventType.TimeoutEvent:
        while True:                      # drain everything, see below
            try:
                item = backend_queue.get_nowait()
            except queue.Empty:
                break
            handle(item)
    elif et == YEventType.WidgetEvent:
        ...
```

Rules that follow from the coalescing:

- **Drain the whole queue on each wake**, or wake again when items are left.
  Ten `put()`/`wakeUp()` pairs may produce a single `TimeoutEvent`; a loop
  that takes one item per timeout would leave nine waiting.  If the queue is
  deliberately drained a few items at a time (to keep the UI responsive),
  re-arm the wake yourself:

  ```python
  drain(backend_queue, max_items=20)
  if not backend_queue.empty():
      dlg.wakeUp()                       # come back for the rest
  ```

- **Wake the dialog whose loop is running.** `wakeUp()` targets one dialog.
  If the application waits on a popup (a progress or transaction dialog) and
  the producer does not know which one is current, wake all of them: waking
  a dialog that is not open is a no-op, and a wake for an open dialog that is
  not waiting is kept for its next `waitForEvent()`.

  ```python
  def notify():                          # producer side
      for d in (main_dialog, progress_dialog):
          if d is not None:
              d.wakeUp()
  ```

- **A timeout is still a timeout.** The application cannot tell a wake from a
  real timeout and should not need to: on `TimeoutEvent` it checks its
  queues and its timers.  Keep a timeout only for work that is genuinely
  periodic (auto refresh, retry deadlines).

#### Migrating a polling loop

Applications written before `wakeUp()` poll with a short timeout so that a
backend queue is noticed quickly.  Three common shapes, and how they change.

**A front end driving a D-Bus service**, whose client puts every reply and
signal in a queue and whose loop polls fast while busy:

```python
# before
def _event_loop_timeout(self):
    return 20 if self._status in BUSY_STATES else 200

while self.running:
    dialog = self._progress_dialog or self.dialog
    event = dialog.waitForEvent(self._event_loop_timeout())
    if event.eventType() == YEventType.TimeoutEvent:
        self._manage_backend_events()      # get_nowait() up to N items
    ...
```

```python
# after: the D-Bus client wakes the dialogs on every put
class BackendClient:
    def __init__(self, wake):
        self.eventQueue = queue.SimpleQueue()
        self._wake = wake                  # callable, safe from any thread

    def _post(self, event, value):         # called from D-Bus callbacks
        self.eventQueue.put({'event': event, 'value': value})
        self._wake()

def _wake_dialogs(self):                   # passed as `wake`
    for d in (self.dialog, self._progress_dialog):
        if d is not None:
            d.wakeUp()

while self.running:
    dialog = self._progress_dialog or self.dialog
    event = dialog.waitForEvent()          # was 20/200 ms
    if event.eventType() == YEventType.TimeoutEvent:
        self._manage_backend_events()
        if not self.backend.eventQueue.empty():
            dialog.wakeUp()                # drained only N items: continue
    ...
```

**A `BaseDialog` application** that drains a service-signal queue in
`doSomethingIntoLoop()` (called after every event), with a timeout so that
the drain also runs when the user does nothing:

```python
# before
class MainDialog(BaseDialog):
    def __init__(self):
        BaseDialog.__init__(self, "Tool", "icon", DialogType.MAIN, 80, 10)
        self.timeout = 100                 # poll the queue 10 times a second
        self.serviceQueue = SimpleQueue()

    def on_service_signal(self, name, value):   # D-Bus signal handler
        self.serviceQueue.put({'event': name, 'value': value})

    def doSomethingIntoLoop(self):
        count_max = 20 if self._reloading else 1
        ...                                # get_nowait() up to count_max
```

```python
# after
class MainDialog(BaseDialog):
    def __init__(self):
        BaseDialog.__init__(self, "Tool", "icon", DialogType.MAIN, 80, 10)
        self.timeout = 0                   # wait for input or a wake
        self.serviceQueue = SimpleQueue()

    def on_service_signal(self, name, value):
        self.serviceQueue.put({'event': name, 'value': value})
        self.dialog.wakeUp()

    def doSomethingIntoLoop(self):
        count_max = 20 if self._reloading else 1
        ...                                # unchanged
        if not self.serviceQueue.empty():
            self.dialog.wakeUp()           # more left: next tick at once
```

`BaseDialog` needs no change: it already maps `TimeoutEvent` to the timeout
handler and calls `doSomethingIntoLoop()` after every event, wakes included.

**An application with a background worker** (a sync, a download) that sets a
flag when done, polled on every timeout:

```python
# before
def run_worker(self):
    def work():
        self.result = self.sync()
        self.done.set()
    threading.Thread(target=work, daemon=True).start()

while True:
    ev = self.dlg.waitForEvent(500)        # notice `done` within 500 ms
    if ev.eventType() == YEventType.TimeoutEvent and self.done.is_set():
        self.done.clear()
        self.show_result(self.result)
    ...
```

```python
# after
def run_worker(self):
    def work():
        self.result = self.sync()
        self.done.set()
        self.dlg.wakeUp()                  # result shown at once
    threading.Thread(target=work, daemon=True).start()

while True:
    # keep a long timeout only for periodic work (e.g. auto sync every
    # few minutes); worker completion no longer depends on it
    ev = self.dlg.waitForEvent(60000)
    if ev.eventType() == YEventType.TimeoutEvent:
        if self.done.is_set():
            self.done.clear()
            self.show_result(self.result)
        self.run_periodic_tasks()
    ...
```

A progress report from the worker works the same way: put the progress in
the queue (or a variable guarded by a lock) and call `wakeUp()`; the GUI
thread updates the widgets.  Never call widget methods from the worker.

#### Checking for input during long work

`pollEvent()` lets a long GUI-thread job (refilling a big table, redrawing a
message list) notice user input and stop early:

```python
def fill_list(self, rows):
    for i, row in enumerate(rows):
        self.list.addItem(make_item(row))
        if i % 200 == 0:
            ev = self.dlg.pollEvent()
            if ev is not None:
                self.pending_event = ev    # handle it after the refill,
                break                      # or defer the rest to the next tick
```

Events returned by `pollEvent()` are removed from the queue: keep the event
and handle it, or it is lost.  Without `pollEvent()` the input is not lost
either: it stays queued and the next `waitForEvent()` returns it.

---

## 7. Application API

The object returned by `YUI.app()` is the backend-specific Application object. Obtain it with:

```python
app = YUI.app()          # YUI.application() and YUI.yApp() are aliases
```

### Title and icon

```python
app.setApplicationTitle(title: str)
app.applicationTitle() -> str

app.setApplicationIcon(icon_spec: str)   # theme name or file path
app.applicationIcon() -> str

app.setIconBasePath(path: str)           # prefix for icon resolution
app.iconBasePath() -> str
```

### Product and about metadata

```python
app.setProductName(name: str)    /  app.productName() -> str
app.setApplicationName(name: str) / app.applicationName() -> str
app.setVersion(version: str)     /  app.version() -> str
app.setAuthors(authors: str)     /  app.authors() -> str
app.setDescription(desc: str)    /  app.description() -> str
app.setLicense(text: str)        /  app.license() -> str
app.setCredits(credits: str)     /  app.credits() -> str
app.setInformation(info: str)    /  app.information() -> str
app.setLogo(path: str)           /  app.logo() -> str
```

### Mode and cursor

```python
app.isTextMode() -> bool          # True for NCurses backend
app.busyCursor()                  # show busy indicator (best-effort)
app.normalCursor()                # restore normal cursor
```

### File chooser helpers

Blocking helpers that return the selected path or `""` when canceled.

```python
app.askForExistingDirectory(startDir: str, headline: str) -> str
app.askForExistingFile(startWith: str, filter: str, headline: str) -> str
app.askForSaveFileName(startWith: str, filter: str, headline: str) -> str
```

`filter` is a semicolon-separated list of glob patterns (e.g. `"*.txt;*.md"`). GTK uses `Gtk.FileDialog` (GTK 4.10+, portal-aware); Qt uses `QFileDialog` (synchronous); NCurses renders an in-terminal browser overlay.

### Context menus

```python
app.openContextMenu(items: YMenuItem | list[YMenuItem]) -> bool
```

Opens a popup menu for the widget that just posted `ContextMenuActivated` (see `setNotifyContextMenu()` in §5). `items` is a root `YMenuItem` whose children are the entries, or a list of `YMenuItem`; separators, disabled items, icons, `&` mnemonics and nested submenus are supported, hidden items are left out. The call does not block: the outcome arrives from the next `waitForEvent()`:

- a pick: `YMenuEvent` with `ev.item()` the picked `YMenuItem`, `ev.id()` its label path and `ev.widget()` the widget the menu was opened on;
- a dismissal (Esc, click outside, …): `YWidgetEvent(widget, ContextMenuCancelled)`. Never a `YCancelEvent`, so a dismissed menu does not close the dialog.

Returns `False`, showing nothing, when there is no pending context request or no item can be picked.

Before posting `ContextMenuActivated` the widget selects the row under the pointer (cursor row in NCurses) if it was not selected, so `selectedItem()` / `selectedItems()` tell what the menu is about; right-clicking inside an existing multi-selection keeps it. Right-clicking an empty area keeps the selection as it is.

The menu is a snapshot of the items at open time, so one menu can be built once and reused for every row and widget, adjusting it per row just before opening:

```python
menu = YMenuItem("context", is_menu=True)
item_open   = menu.addItem("&Open", icon_name="document-open")
menu.addSeparator()
item_delete = menu.addItem("&Delete", icon_name="edit-delete")
move = menu.addMenu("&Move to")
move.addItem("&Trash")

table.setNotifyContextMenu(True)

while True:
    ev = dlg.waitForEvent()
    if ev.eventType() == YEventType.WidgetEvent:
        if ev.reason() == YEventReason.ContextMenuActivated:
            rows = ev.widget().selectedItems()
            item_delete.setEnabled(bool(rows) and not any(r.label().startswith("locked") for r in rows))
            app.openContextMenu(menu)
        elif ev.reason() == YEventReason.ContextMenuCancelled:
            pass                                    # nothing picked
    elif ev.eventType() == YEventType.MenuEvent and ev.widget() is not None:
        if ev.item() is item_delete:                # compare items, not labels
            delete(ev.widget().selectedItems())
```

| Backend | Opens with | Rendering |
|---------|------------|-----------|
| Qt | right-click, Menu key | `QMenu` at the pointer (below the focused row from the keyboard) |
| GTK | right-click, long-press, Menu key, Shift+F10 | `Gtk.PopoverMenu` with nested submenus |
| NCurses | F2 on the cursor row (footer shows `F2=Menu`) | framed dropdown below the row, submenus to the side |
| Web | right-click, long-press, Menu key, Shift+F10 | floating menu at the pointer; outside the enabled widgets the browser menu stays |

Keyboard inside the menu: arrows move and open/close submenus, Enter picks, Esc closes one level. In NCurses and web a mnemonic letter picks its item directly; Qt and GTK follow their toolkit's menu behaviour.

### Practical examples

```python
app = YUI.app()
app.setApplicationTitle("MyApp")
app.setIconBasePath("/usr/share/myapp/icons")
app.setApplicationIcon("myapp-icon")     # theme name or absolute path

fn = app.askForExistingFile("/home/user", "*.iso;*.img", "Open image")
if fn:
    print("Selected:", fn)
```

---

## 8. Widget Factory

The factory is obtained from the UI singleton:

```python
factory = YUI.ui().widgetFactory()
# or equivalently:
factory = YUI_ui().widgetFactory()
```

All `createXxx()` calls return a `YWidget` subclass with the backend widget attached. The parent argument must be an open dialog or a container widget that has already been added to a dialog.

### 8.1 Dialogs

```python
factory.createMainDialog(color_mode=YDialogColorMode.YDialogNormalColor) -> YDialog
factory.createPopupDialog(color_mode=YDialogColorMode.YDialogNormalColor) -> YDialog
```

A dialog is the root container. Every widget tree must start from a dialog. The `color_mode` hint changes the visual style on capable backends (GTK / Qt apply a tint; NCurses may adjust attribute sets).

### 8.2 Layout containers

```python
factory.createVBox(parent) -> YWidget   # stack children vertically
factory.createHBox(parent) -> YWidget   # stack children horizontally
```

Children add themselves to the container in creation order. To control how the space is divided, call `setWeight()` on each child after creation (see §5).

#### Paned (split pane)

```python
factory.createPaned(parent, dimension: YUIDimension = YUIDimension.YD_HORIZ) -> YWidget
```

A two-child split container with a resizable divider. `dimension` controls the split axis:
- `YUIDimension.YD_HORIZ` — side-by-side panes
- `YUIDimension.YD_VERT` — top/bottom panes

The initial split position is derived from the `weight()` values of the two children (first-child weight / total weight). Default is 50/50.

```python
paned = factory.createPaned(dlg, YUIDimension.YD_VERT)
left  = factory.createVBox(paned)
right = factory.createVBox(paned)
left.setWeight(YUIDimension.YD_VERT, 30)
right.setWeight(YUIDimension.YD_VERT, 70)
```

### 8.3 Alignment and size helpers

#### Alignment shortcuts

```python
factory.createLeft(parent)     # align child to left   (YAlignBegin  / YAlignUnchanged)
factory.createRight(parent)    # align child to right  (YAlignEnd    / YAlignUnchanged)
factory.createTop(parent)      # align child to top    (YAlignUnchanged / YAlignBegin)
factory.createBottom(parent)   # align child to bottom (YAlignUnchanged / YAlignEnd)
factory.createHCenter(parent)  # center child horizontally
factory.createVCenter(parent)  # center child vertically
factory.createHVCenter(parent) # center in both axes
```

Each returns a single-child container; add exactly one child widget to it.

#### Generic alignment

```python
factory.createAlignment(parent,
                         horAlignment: YAlignmentType,
                         vertAlignment: YAlignmentType) -> YWidget
```

For arbitrary combinations of `YAlignmentType` values.

#### Minimum size constraints

```python
factory.createMinWidth(parent, minWidth: int)  -> YWidget   # min width in pixels
factory.createMinHeight(parent, minHeight: int) -> YWidget  # min height in pixels
factory.createMinSize(parent, minWidth: int, minHeight: int) -> YWidget
```

These return single-child containers that impose a minimum size floor on their child. Internally they use an alignment widget with `setMinWidth/setMinHeight` applied.

### 8.4 Spacing and stretch

```python
factory.createSpacing(parent,
                       dim: YUIDimension,
                       stretchable: bool = False,
                       size_px: int = 0) -> YWidget
```

A blank spacer. When `stretchable=True` it expands to fill available space; when `False` it is a fixed gap of `size_px` pixels (pixel-to-character-cell conversion is applied on NCurses: 8 px/col horizontally, 16 px/row vertically).

Convenience variants:

```python
factory.createHStretch(parent)             # stretchable horizontal spacer
factory.createVStretch(parent)             # stretchable vertical spacer
factory.createHSpacing(parent, size_px=8)  # fixed horizontal gap (≈1 char)
factory.createVSpacing(parent, size_px=16) # fixed vertical gap (≈1 row)
```

### 8.5 Buttons

```python
factory.createPushButton(parent, label: str) -> YWidget
factory.createIconButton(parent, iconName: str, fallbackTextLabel: str) -> YWidget
```

`createIconButton` uses the icon on GUI backends; falls back to `fallbackTextLabel` on NCurses. Both support `setNotify()`, `setStretchable()` and `setFunctionKey()` from the base API.

An `&` in the label marks the next character as the keyboard shortcut (`"&Save"`); write `&&` for a literal ampersand. `setDefault(True)` makes the button the dialog default, the one Enter presses (see §6, Default button).

### 8.6 Labels

```python
factory.createLabel(parent, text: str,
                     isHeading: bool = False,
                     isOutputField: bool = False) -> YWidget
factory.createHeading(parent, label: str) -> YWidget   # shortcut: isHeading=True
```

`isOutputField=True` styles the label as a read-only output field where supported.

### 8.7 Text input

```python
factory.createInputField(parent, label: str, password_mode: bool = False) -> YWidget
factory.createPasswordField(parent, label: str) -> YWidget   # alias: password_mode=True
factory.createMultiLineEdit(parent, label: str) -> YWidget
factory.createIntField(parent, label: str,
                        minVal: int, maxVal: int, initialVal: int) -> YWidget
```

`createPasswordField` is a convenience wrapper for `createInputField(..., password_mode=True)`.

Common methods on input widgets:

```python
w.value()           -> str | int    # current text / integer value
w.setValue(v)                       # set text / integer value
w.label()          -> str
w.setLabel(label: str)
```

The label of an input widget takes the same `&` shortcut marker as a button label (`"&Port"`, `&&` for a literal ampersand): the shortcut moves the focus to the field. This holds for the other captioned widgets too (combo box, selection box, tree, log view, date and time fields, slider). A label without `&` is shown as written, underscores included.

### 8.8 CheckBox

```python
factory.createCheckBox(parent, label: str, is_checked: bool = False) -> YWidget
```

Value access:

```python
w.value()           -> YCheckBoxState   # YCheckBox_on / _off / _dont_care
w.setValue(state)                       # YCheckBoxState or bool
```

### 8.9 RadioButton

```python
factory.createRadioButton(parent, label: str = "", isChecked: bool = False) -> YWidget
```

Radio buttons within the same container are automatically grouped. Use `value()` / `setValue()` for state access.

### 8.10 ComboBox

```python
factory.createComboBox(parent, label: str, editable: bool = False) -> YWidget
```

- `editable=False` — drop-down list only.
- `editable=True` — allows free-text entry in addition to list selection.

Methods (inherited from `YSelectionWidget`):

```python
w.addItem(item: YItem | str)
w.addItems(items: list[YItem | str])
w.deleteAllItems()
w.selectedItem()   -> YItem | None
w.value()          -> str           # label of selected item
w.setValue(text: str)               # select by label
```

### 8.11 SelectionBox and MultiSelectionBox

```python
factory.createSelectionBox(parent, label: str) -> YWidget
factory.createMultiSelectionBox(parent, label: str) -> YWidget
```

`SelectionBox` allows one selection at a time; `MultiSelectionBox` allows zero or more. Both use the same `YSelectionWidget` API:

```python
w.addItem(item: YItem | str)
w.addItems(items: list[YItem | str])
w.deleteAllItems()
w.selectItem(item: YItem, selected: bool = True)
w.selectedItem()   -> YItem | None      # first selected (single / first in multi)
w.selectedItems()  -> list[YItem]       # all selected (multi)
w.hasSelectedItem() -> bool
w.itemsCount()     -> int
```

### 8.12 Tree

```python
factory.createTree(parent, label: str,
                    multiselection: bool = False,
                    recursiveselection: bool = False) -> YWidget
```

Items are `YTreeItem` objects (see §9.2). Use the same `YSelectionWidget` methods (`addItem`, `deleteAllItems`, `selectedItem`, etc.) to populate and query.

### 8.13 Table

```python
factory.createTable(parent, header: YTableHeader, multiSelection: bool = False) -> YWidget
```

`header` is a `YTableHeader` instance describing column titles and types (see §9.3). Rows are `YTableItem` objects (see §9.4).

Methods (from `YSelectionWidget`):

```python
w.addItem(row: YTableItem)
w.addItems(rows: list[YTableItem])
w.deleteAllItems()
w.selectedItem()  -> YTableItem | None
w.selectedItems() -> list[YTableItem]
```

With `setNotify(True)`, selecting a row posts a `YWidgetEvent` with reason `SelectionChanged`, and activating one posts `Activated`: a double click, or Return/Enter on the selected row (in NCurses, Enter on the row that is selected already; in the browser, a double click only). In single-selection mode the activated row is the selected one, so the handler can use `selectedItem()`. A double click on a checkbox cell does not activate.

Tables, trees and selection boxes support right-click context menus via `setNotifyContextMenu()` (§5) and `app.openContextMenu()` (§7).

### 8.14 RichText

```python
factory.createRichText(parent, text: str = "", plainTextMode: bool = False) -> YWidget
```

Renders HTML/rich text on GUI backends. `plainTextMode=True` disables markup interpretation.

```python
w.setValue(text: str)       # update content
w.value()     -> str
```

### 8.14b HtmlView

```python
factory.createHtmlView(parent, html: str = "") -> YWidget
```

Read-only view for **untrusted** HTML (e.g. mail bodies). Unlike `RichText`,
content is always sanitized before any engine sees it (`manatools/aui/yui_html.py`):
scripts, event handlers, frames, plugins, forms, SVG/MathML and `javascript:`
links are removed; CSS is kept but filtered (`@import`, `expression()`,
bindings, escapes and remote `url()` dropped); remote images are blocked
unless allowed; `cid:` images are inlined through an application resolver.
Links **never navigate**: activating one stores its original target and posts
a `YWidgetEvent` with reason `Activated` (when `notify()` is on).

```python
w.setHtml(html: str, base_policy: YHtmlBasePolicy = YHtmlBasePolicy.NoBase)
w.html()        -> str                  # as passed, before sanitizing
w.basePolicy()  -> YHtmlBasePolicy
w.setValue(html: str)                   # alias of setHtml(), keeps the base policy
w.value()       -> str
w.setAllowRemote(allow: bool = True)    # default False: remote images/CSS blocked
w.allowRemote() -> bool
w.remoteContentBlocked() -> bool        # current content tried to load remote resources
w.setCidResolver(resolver)              # resolver(content_id) -> (bytes, mime) | None
w.cidResolver()
w.lastActivatedUrl() -> str | None      # original href of the last activated link
```

```python
view = factory.createHtmlView(vbox)
view.setCidResolver(lambda cid: parts.get(cid))       # {cid: (bytes, "image/png")}
view.setHtml(message_html)
...
ev = dlg.waitForEvent()
if ev.eventType() == yui.YEventType.WidgetEvent and ev.widget() == view:
    open_externally(view.lastActivatedUrl())          # the app decides, never the view
```

| Backend | Engine | Fallback |
|---|---|---|
| Qt | QtWebEngine (JS/plugins off, off-the-record profile, request interceptor, no navigation/new windows) | QTextBrowser (inline `data:` images only) |
| GTK | WebKitGTK 6.0 (JS off, ephemeral session, `decide-policy` refuses navigation) | Pango markup in a selectable `Gtk.Label` |
| NCurses | — | Flattened text (lists, quotes, table rows) with link navigation (arrows + Enter) |
| Web | Sandboxed `<iframe sandbox="">` served from `/htmlview/<token>` with its own CSP; links answer 204 | — |

Only raster `data:`/`cid:` images (png, jpeg, gif, webp, bmp) are displayed.
Input past 8 MB is truncated; element nesting is capped at 256 levels.
Each `cid:` image is capped at 8 MB, a document resolves at most 256 distinct
`cid:` values, and all inlined copies together (every reference counts) at
32 MB; images past a limit are dropped.

### 8.14c ChartPie

```python
factory.createChartPie(parent, label: str = "") -> YWidget
```

Pie or donut chart with an optional title and a legend (label, value,
percent per slice). The model and all the math live in `YChartPieBase`
(`yui_common.py`); backends only paint it, so values, percentages, colors
and events are the same everywhere. Stretchable in both directions.

All charts (pie, bar, gauge) derive from `YChartBase`, which provides the title
(`setLabel`/`label`), `setLegendPosition`/`legendPosition`, the palette
(`YChartBase.PALETTE`, Okabe-Ito, colorblind-safe), `#rrggbb` color
validation and the Activated event.

Clicking a slice or a legend row (Enter/Space on the keyboard) selects it and
posts a `YWidgetEvent` with reason `Activated` when `notify()` is on; read
the slice with `selectedSlice()`. Arrow keys only move the selection.

```python
# title
w.setLabel(label: str)
w.label()        -> str
# slices (values: finite numbers >= 0; colors: "#rrggbb" or None = palette)
w.addSlice(label: str, value, color: str | None = None, data=None) -> int   # index
w.setSlices(slices)                      # YChartSlice or (label, value[, color[, data]]) tuples;
                                         # all validated first, one redraw, clears the selection
w.setSliceValue(index: int, value)
w.setSliceLabel(index: int, label: str)
w.setSliceColor(index: int, color: str | None)
w.removeSlice(index: int)
w.deleteAllSlices()
w.sliceCount()   -> int
w.slice(index)   -> YChartSlice
w.sliceColor(index) -> str               # color actually drawn (custom or palette)
w.total()        -> float
w.slicePercent(index) -> float           # 0..100, 0 when the total is 0
# look
w.setLegendPosition(pos: YChartLegendPosition)
w.legendPosition() -> YChartLegendPosition
w.setShowPercent(show: bool = True)      # percent column in the legend
w.showPercent()  -> bool
w.setDonutRatio(ratio: float)            # hole radius / outer radius, 0..0.9; 0 = pie
w.donutRatio()   -> float
w.setCenterText(text: str)               # shown in the hole (donut mode only)
w.centerText()   -> str
# selection
w.selectedSlice() -> int                 # -1 = none
w.setSelectedSlice(index: int)           # highlight only, no event; -1 clears
```

Invalid input raises: `ValueError` for negative/non-finite values, values
beyond `YChartBase.MAX_VALUE` (±1e300, so sums and percentages stay finite),
a donut ratio outside 0..0.9 or a color that is not `#rrggbb`, `TypeError`
for a value or ratio that is not a real number (a `bool`, a string such as
`"0.5"`, `None`) or a non-int index,
`IndexError` for an index out of range. Zero-value slices stay in the legend
but are not drawn; a chart with no slices (or a zero total) shows "No data".
Slices without a color cycle through the palette (`YChartBase.PALETTE`). Every setter redraws; on the web
backend rapid changes are sent as one update.

```python
chart = factory.createChartPie(vbox, "Disk usage (GB)")
chart.setSlices([("System", 18.5), ("Home", 42), ("Free", 29.5, "#999999")])
chart.setDonutRatio(0.55)
chart.setCenterText(f"{chart.total():g}")
...
ev = dlg.waitForEvent()
if ev.eventType() == yui.YEventType.WidgetEvent and ev.widget() == chart:
    s = chart.slice(chart.selectedSlice())
    status.setValue(f"{s.label()}: {s.value():g} ({chart.slicePercent(chart.selectedSlice()):.1f}%)")
```

| Backend | Rendering |
|---|---|
| Qt | `QWidget` painted with `QPainter` (no QtCharts); hover tooltips per slice, else the help text |
| GTK | `Gtk.DrawingArea` with cairo + PangoCairo; slice separators cut out so the theme background shows |
| NCurses | No disc: one row per slice with color block, label, value, percent and a proportional bar; `Hidden` keeps only the bars, `Right`/`Bottom` look the same; donut center text shown under the title; colors and glyphs per terminal: §8.14e |
| Web | Server-generated inline SVG + HTML legend (no script, labels escaped); clicks sent as `{slice: <index>}` |

Demo: `examples/chartpie.py [web|qt|gtk|ncurses]`; headless checks:
`tests/test_chartpie_model_headless.py`, `tests/test_chartpie_{web,qt,gtk,curses}_headless.py`.

### 8.14d ChartBar

```python
factory.createChartBar(parent, label: str = "") -> YWidget
```

Bar chart over **categories x series**: each category is a group of bars,
one per series; series carry the legend entries and colors (a single series
is a plain bar chart). Bars are side by side (grouped, default) or piled up
(`setStacked(True)`); values may be negative (bars below the zero line). A
value axis with rounded 1/2/5 x 10^n steps (always including 0) carries
compact tick labels (`1.5k`, `20M`) and optional gridlines. The model and
all the math (axis, bar geometry, hit test) live in `YChartBarBase`;
backends only paint it. Stretchable in both directions.

Clicking a bar (Enter/Space on the keyboard) selects it and posts a
`YWidgetEvent` with reason `Activated` when `notify()` is on; read it with
`selectedCategory()` / `selectedSeries()`. In stacked mode every segment is
its own bar. Arrow keys only move the selection.

```python
# title / legend (from YChartBase)
w.setLabel(label: str)
w.setLegendPosition(pos: YChartLegendPosition)   # legend lists the series
# series (colors: "#rrggbb" or None = palette)
w.addSeries(name: str, color: str | None = None) -> int     # new series is 0 everywhere
w.setSeriesName(s: int, name: str)
w.seriesName(s)   -> str
w.setSeriesColor(s: int, color: str | None)
w.seriesColor(s)  -> str                 # color actually drawn
w.removeSeries(s: int)
w.seriesCount()   -> int
# categories
w.addCategory(label: str, values=None) -> int  # values[s] per series, missing = 0
w.setCategoryLabel(c: int, label: str)
w.categoryLabel(c) -> str
w.removeCategory(c: int)
w.categoryCount()  -> int
# values (finite numbers, negatives allowed)
w.setValue(c: int, s: int, value)
w.value(c, s)      -> float
w.categoryTotal(c) -> float              # sum over the series
w.setData(categories, series, rows=None) # bulk replace, one redraw, selection cleared;
                                         # series: names or (name, color); rows[c][s],
                                         # short or missing rows padded with 0
w.deleteAllData()
# look
w.setOrientation(o: YChartBarOrientation)
w.orientation()  -> YChartBarOrientation
w.setStacked(stacked: bool = True)
w.stacked()      -> bool
w.setShowValues(show: bool = True)       # number at each bar end (default False)
w.showValues()   -> bool
w.setShowGrid(show: bool = True)         # gridlines (default True); axis always drawn
w.showGrid()     -> bool
# selection
w.selectedCategory() -> int              # -1 = none
w.selectedSeries()   -> int
w.setSelectedBar(c: int, s: int)         # highlight only, no event; (-1, -1) clears
```

Invalid input raises like `YChartPie`: `ValueError` (non-finite value or
beyond ±1e300, bad color, too many values or rows), `TypeError` (value
that is not a real number: `bool`, string, `None`; non-int index, wrong
enum), `IndexError` (index out of range). Zero values are kept
but not drawn; a chart without categories or series shows "No data".
Removing a series or category keeps the selection on the same bar (or
clears it if that bar went away). With more bars than pixels (thousands of
categories) Qt/GTK draw bars thinner than a pixel merged per pixel line and
a click selects the nearest bar within one pixel; value labels are left out
on bars narrower than 3 px. Every setter redraws; on the web backend
rapid changes are sent as one update.

```python
chart = factory.createChartBar(vbox, "Load (%)")
chart.setData(["Jan", "Feb", "Mar"],
              ["CPU", "RAM", ("Swap", "#cc0000")],
              [[30, 20, 5], [45, 25, -8], [28, 40, 12]])
chart.setShowValues(True)
...
ev = dlg.waitForEvent()
if ev.eventType() == yui.YEventType.WidgetEvent and ev.widget() == chart:
    c, s = chart.selectedCategory(), chart.selectedSeries()
    status.setValue(f"{chart.categoryLabel(c)} / {chart.seriesName(s)}: {chart.value(c, s):g}")
```

| Backend | Rendering |
|---|---|
| Qt | `QWidget` painted with `QPainter` (no QtCharts); real font metrics for axis/labels; tooltip per bar, else the help text |
| GTK | `Gtk.DrawingArea` with cairo + PangoCairo, same layout as Qt |
| NCurses | Always horizontal block bars: grouped = one row per (category, series), stacked = one row per category with colored segments (fill patterns without colors); zero column `│` with negatives on its left; axis row with min / 0 / max; one-line series legend; value column shows stacked totals; colors and glyphs per terminal: §8.14e |
| Web | Server-generated inline SVG (axis, grid, bars, value labels) + HTML legend; text widths are estimated, crowded category labels are thinned out; clicks sent as `{bar: [c, s]}` |

Keyboard (Qt/GTK): the two arrows along the category axis move between
categories, the other two between series. NCurses: Up/Down walk the rows,
Left/Right the segments of a stacked row.

Demo: `examples/chartbar.py [web|qt|gtk|ncurses]`; headless checks:
`tests/test_chartbar_model_headless.py`, `tests/test_chartbar_{web,qt,gtk,curses}_headless.py`.

### 8.14e Charts on NCurses: colors, glyphs and monochrome terminals

`YChartPie`, `YChartBar` and `YChartGauge` are drawn with colored block
characters in a terminal. What they look like depends on two things the terminal reports:
how many colors it has (`curses.COLORS`, the terminfo `colors` value shown
by `tput colors`) and whether it can show the Unicode block glyphs.

#### Color depth

| Terminal colors | Examples | How chart colors are chosen |
|---|---|---|
| none | `vt100`, `vt220` | No color. Rows are identified by their labels (pie: slice label; grouped bars: category + series column), stacked bar segments by fill patterns, the selection by reverse video (focused) or bold |
| 8 | `xterm`, `linux` console, `screen`, `rxvt` | Fixed distinct ANSI colors for the palette (table below); bright yellow is drawn as yellow + bold. Custom colors: nearest of the xterm 16 ANSI colors, bright ones as base color + bold |
| 16 | `xterm-16color` | Same fixed palette colors using the bright half (8-15) instead of bold; custom colors: nearest xterm ANSI color |
| 88 | `xterm-88color`, `rxvt-unicode` | 4x4x4 color cube (16-79); fixed distinct cube entries for the palette (the cube is too coarse for nearest-color: orange and vermillion would collide); custom colors: nearest cube entry |
| 256 | `xterm-256color`, `screen-256color`, `rxvt-unicode-256color` | 6x6x6 color cube (16-231), nearest level per channel, for palette and custom colors |
| 16777216 (direct) | `xterm-direct` | The exact RGB value of every color (numbers 0-7 stay ANSI, so near-black `#000000`-`#000007` becomes `#000008`) |

Terminals between 16 and 88 colors are treated as 16-color terminals,
between 256 and direct color as 256-color terminals. A true-color terminal
only gets exact colors when `TERM` names a direct-color entry; with
`TERM=xterm-256color` it is driven as a 256-color terminal. Black is never chosen as a
foreground color (it would be invisible on dark backgrounds); greys map
only to the grey entries (dark grey, light grey, white) so a near-black
does not turn red. Backgrounds keep the terminal default
(`use_default_colors()`), or black where the terminal has no default color.

The default chart palette (`YChartBase.PALETTE`) on each depth:

| # | Palette color | 8 colors | 16 colors | 88 colors | 256 colors | direct |
|---|---|---|---|---|---|---|
| 0 | orange `#e69f00` | yellow | 3 yellow | 68 | 178 | exact |
| 1 | sky blue `#56b4e9` | cyan | 14 bright cyan | 43 | 74 | exact |
| 2 | bluish green `#009e73` | green | 2 green | 21 | 35 | exact |
| 3 | yellow `#f0e442` | yellow + bold | 11 bright yellow | 72 | 221 | exact |
| 4 | blue `#0072b2` | blue | 4 blue | 22 | 25 | exact |
| 5 | vermillion `#d55e00` | red | 1 red | 48 | 166 | exact |
| 6 | reddish purple `#cc79a7` | magenta | 5 magenta | 53 | 175 | exact |
| 7 | grey `#999999` | white | 7 white (light grey) | 37 | 102 | exact |

Charts with more than 8 slices or series cycle through the palette, so
entries 8 and up repeat the colors above (labels still tell them apart).

Color pairs are shared by every chart, one per terminal color actually
used, and taken from the top of the terminal's pair range downwards
(`COLOR_PAIRS - 1`, capped at 255: Python's `curses.color_pair()` keeps
only 8 bits of the pair id, so higher pairs, e.g. on `xterm-256color` with
its 65536 pairs, would show no color), leaving the low pair ids to other
widgets. On an 8-color terminal with 64 pairs the palette needs 7 pairs
(57-63). Pair ids below 32 are never taken; colors that would need one are
drawn without color, exactly like on a monochrome terminal (only charts
with many distinct custom colors on a 64-pair terminal can get there).

#### Glyphs

| Element | Unicode | ASCII |
|---|---|---|
| bar / slice block | `█` | `#` |
| legend swatch | `■` | `#` |
| stacked segments without color (series 0, 1, 2, 3, ...) | `█ ▓ ▒ ░` | `# = + :` |
| zero column (bar chart with negative values), gauge target marker | `│` | `\|` |
| gauge track (meter part beyond the value) | `░` | `-` |
| gauge band strip (with colors) | `▀` | `=` |
| cut label, "more rows" marker | `…`, `↑N ↓N` | `~`, `^N vN` |
| key hints in the footer | `↑↓=Move` | `Up/Down=Move` |

ASCII glyphs are used when `MUI_CURSES_ASCII` is `1`/`yes`/`true`/`on`,
when `TERM` is a DEC VT entry (`vt52`, `vt100`, `vt220`, ... — real DEC
terminals have no Unicode), or when the window's output encoding cannot
encode the Unicode glyphs. `MUI_CURSES_ASCII=0`/`no`/`false`/`off` forces
Unicode, e.g. for `TERM=vt100` inside a modern UTF-8 terminal emulator.
Python usually writes UTF-8 even under a C or Latin-1 locale, so a
terminal emulator that is *not* UTF-8 is not detected automatically: set
`MUI_CURSES_ASCII=1` there. The dialog frame uses curses line drawing
(terminfo ACS) and works everywhere; texts of other widgets are unaffected.

#### Monochrome terminals in practice

- `YChartPie`: one row per slice with label, value, percent and bar, so
  slices are readable without color; the selected row is reversed when the
  chart has focus, bold otherwise.
- `YChartBar`, grouped: one row per (category, series) with a series column
  as soon as there are two series; colors are not needed.
- `YChartBar`, stacked: one row per category; segments and the matching
  legend entries use the fill patterns above. The selected segment is
  reversed (focused) or bold.
- `YChartGauge`: the value is printed as text, so colors are not needed;
  without colors the band strip and the legend swatches use the shaded
  patterns (band 0, 1, 2: `▓ ▒ ░`, ASCII `= + :`) so no band looks like
  the solid value bar. The value row is reversed when the gauge has focus.
- Attributes: bold, reverse and underline are available on `vt100`; dim is
  not, so a disabled chart looks like an enabled one there (it still takes
  no focus and ignores keys).
- On 8-color terminals bright yellow relies on the terminal rendering bold
  as bright; terminals that only thicken the font show palette entries 0
  and 3 (orange, yellow) as the same yellow.

```bash
TERM=vt100 MUI_BACKEND=ncurses python3 examples/chartbar.py            # monochrome, ASCII
TERM=xterm MUI_BACKEND=ncurses python3 examples/chartbar.py            # 8 colors
TERM=rxvt-unicode MUI_BACKEND=ncurses python3 examples/chartbar.py     # 88 colors
TERM=xterm-256color MUI_BACKEND=ncurses python3 examples/chartbar.py   # 256 colors
```

Headless checks of the mapping and glyph rules:
`tests/test_chart_curses_colors_headless.py`.

### 8.14f ChartGauge

```python
factory.createChartGauge(parent, label: str = "") -> YWidget
```

A radial dial showing one value inside a range: a grey track, a filled
value arc, optional colored **bands** (thresholds such as normal / high /
critical) on a thin outer ring, ticks with labels on rounded 1/2/5 x 10^n
steps, an optional **target** marker and needle, and the value as large
text (with unit and fixed decimals) plus an optional subtitle. The dial
covers `sweepAngle()` degrees (180 = half circle, default 240, up to 300),
symmetric around 12 o'clock. The model and all the math (angles, ticks,
band clipping, colors, fitting the dial in a box, hit test) live in
`YChartGaugeBase`; backends only paint it. Stretchable in both directions
(GUI and web).

The value arc starts at `minimum()`, or at 0 when the range spans 0 (so a
-50..50 gauge fills from the middle), and takes the color of the band
containing the value (the last one when bands overlap), else
`valueColor()`. A value outside the range is kept as given: the dial stops
at the range end, the text shows the real value. The legend lists the bands
that have a label; without labelled bands there is no legend.

Clicking the dial (Enter/Space on the keyboard) posts a `YWidgetEvent` with
reason `Activated` when `notify()` is on. There is no selection.

```python
# title / legend (from YChartBase)
w.setLabel(label: str)
w.setLegendPosition(pos: YChartLegendPosition)   # legend lists the labelled bands
# range and value (finite numbers within ±1e300)
w.setRange(minimum, maximum)             # minimum < maximum; default 0..100
w.minimum() -> float
w.maximum() -> float
w.setValue(value)                        # kept as given, drawn clamped to the range
w.value()   -> float
# value text
w.setUnit(text: str)                     # appended verbatim: "%" -> "72%", " GB" -> "3.4 GB"
w.unit()    -> str
w.setDecimals(n: int)                    # 0..6 fixed decimals; -1 = automatic (default)
w.decimals() -> int
w.setShowValue(show: bool = True)        # value text in the dial (default True)
w.showValue() -> bool
w.setSubtitle(text: str)                 # small line under the value ("" = none)
w.subtitle() -> str
# look
w.setSweepAngle(degrees)                 # 180..300, default 240
w.sweepAngle() -> float
w.setShowNeedle(show: bool = True)       # needle pointing at the value (default False)
w.showNeedle() -> bool
w.setShowTicks(show: bool = True)        # ticks + labels (default True)
w.showTicks() -> bool
w.setValueColor(color: str | None)       # arc color outside every band; None = default blue
w.valueColor() -> str                    # color actually used
# target marker
w.setTarget(value | None)                # None removes it; outside the range: kept, not drawn
w.target()  -> float | None
# bands (colors: "#rrggbb" or None = band palette: green, orange, vermillion, ...)
w.addBand(start, end, color: str | None = None, label: str = "") -> int   # start < end
w.setBands(bands)                        # YChartBand or (start, end[, color[, label]]) tuples;
                                         # all validated first, one redraw
w.band(index)  -> YChartBand
w.bandCount()  -> int
w.bandColor(index) -> str                # color actually drawn
w.removeBand(index: int)
w.deleteAllBands()
```

Bands may extend past the range (they are clipped) and may overlap (the
later band wins). Ticks always label both range ends; an inner tick closer
than half a step to an end is left out. Invalid input raises like the other
charts: `ValueError` (non-finite or out-of-limit number, `minimum >= maximum`,
band `start >= end`, sweep or decimals out of range, bad color),
`TypeError` (number that is not a real number: `bool`, string, `None`;
non-int decimals or index), `IndexError` (band
index out of range). Every setter redraws; on the web backend rapid changes
are sent as one update.

```python
gauge = factory.createChartGauge(vbox, "CPU load")
gauge.setBands([(0, 60, None, "Normal"), (60, 85, None, "High"), (85, 100, None, "Critical")])
gauge.setUnit("%")
gauge.setDecimals(0)
gauge.setTarget(75)
gauge.setValue(cpu_percent())
...
ev = dlg.waitForEvent()
if ev.eventType() == yui.YEventType.WidgetEvent and ev.widget() == gauge:
    status.setValue(f"{gauge.label()}: {gauge.value():g}{gauge.unit()}")
```

Text placement: the value block sits in the middle of the dial; with the
needle it moves under the hub, and on flat dials (sweep below about 230
degrees) it sits just above the baseline.

| Backend | Rendering |
|---|---|
| Qt | `QWidget` painted with `QPainter` (no QtCharts); value text scaled to the dial; tooltip "title: value (band)" plus the target over the dial, else the help text |
| GTK | `Gtk.DrawingArea` with cairo + PangoCairo, same layout as Qt |
| NCurses | No dial: a horizontal meter — value + subtitle row, band strip, value bar with target marker `│`, tick labels, one-line legend; rows without content are left out, `sweepAngle()` and `showNeedle()` have no effect; fixed height (not stretchable vertically); colors and glyphs per terminal: §8.14e |
| Web | Server-generated inline SVG (one focusable button) + HTML legend; text widths are estimated; clicks sent as `{gauge: true}` |

Demo: `examples/chartgauge.py [web|qt|gtk|ncurses]`; headless checks:
`tests/test_chartgauge_model_headless.py`, `tests/test_chartgauge_{web,qt,gtk,curses}_headless.py`.

### 8.14g ChartSegmentBar

```python
factory.createChartSegmentBar(parent, label: str = "") -> YWidget
```

A partition-map style bar (as in GParted): one horizontal row of
**segments** whose width is proportional to a weight, each with a frame in
its own color, a lighter free area, a darker **used** area
(`usedFraction`, 0..1 or `None` = unknown), its label drawn inside when it
fits (`"\n"` splits lines) and a tooltip. The model and the layout math
live in `YChartSegmentBarBase`, so all backends compute identical widths:
no segment gets narrower than `minimumSegmentWidth()` (the freed space is
redistributed over the others by weight; when even that does not fit the
minimum shrinks so the bar never overflows). Stretchable horizontally
only.

Clicking a segment (Left/Right + Enter/Space on the keyboard) selects it
(`selectedSegment()`) and posts a `YWidgetEvent` with reason `Activated`
when `notify()` is on. The legend (one swatch + first label line per
segment) is **Hidden by default** — labels live inside the segments;
`setLegendPosition()` enables it.

```python
# title / legend (from YChartBase)
w.setLabel(label: str)
w.setLegendPosition(pos: YChartLegendPosition)   # default Hidden
# segments (colors: "#rrggbb" or None = palette)
w.addSegment(label, weight, color=None, usedFraction=None,
             tooltip="", data=None) -> int       # weight > 0
w.setSegments(segments)                  # YChartSegment or (label, weight[, color[,
                                         #  usedFraction[, tooltip[, data]]]]) tuples;
                                         # all validated first, one redraw, selection cleared
w.segment(index)  -> YChartSegment       # read-only: label() weight() color()
                                         #  usedFraction() tooltip() data()
w.segmentCount()  -> int
w.segmentColor(index) -> str             # color actually drawn
w.removeSegment(index: int)
w.deleteAllSegments()
w.setSegmentLabel(index, label)
w.setSegmentWeight(index, weight)        # > 0
w.setSegmentColor(index, color | None)
w.setSegmentUsedFraction(index, fraction | None)   # 0..1
w.setSegmentTooltip(index, tooltip)
# minimum width
w.setMinimumSegmentWidth(w: int)         # backend units (px; scaled to cells on
w.minimumSegmentWidth() -> int           #  ncurses); 0 = purely proportional; default 24
# selection
w.setSelectedSegment(index: int)         # -1 clears; no event posted
w.selectedSegment() -> int               # -1 when nothing is selected
```

The tooltip of a segment is its label lines plus `used NN%` plus the
custom tooltip. Invalid input raises like the other charts: `ValueError`
(weight <= 0 or non-finite, fraction outside 0..1, negative minimum width,
bad color), `TypeError` (number that is not a real number: `bool`, string,
`None`; non-int width or index), `IndexError` (segment index out of
range). Every setter redraws; on the web backend rapid changes are sent as
one update and a selection change as an attribute-only update.

```python
bar = factory.createChartSegmentBar(vbox, "/dev/sda — 500 GiB")
bar.setSegments([
    ("sda1\next4 120 GiB", 120, "#3b6ea5", 0.72, "Mounted on /"),
    ("free\n64 GiB", 64, "#999999", None, "Unallocated"),
])
bar.setNotify(True)
...
ev = dlg.waitForEvent()
if ev.eventType() == yui.YEventType.WidgetEvent and ev.widget() == bar:
    i = bar.selectedSegment()
    status.setValue(f"Clicked: {bar.segment(i).label()}")
```

| Backend | Rendering |
|---|---|
| Qt | `QWidget` painted with `QPainter`: framed rectangles, translucent used area, label lines elided inside; tooltip per segment, else the help text |
| GTK | `Gtk.DrawingArea` with cairo + PangoCairo, same layout as Qt |
| NCurses | One row of bracketed colored slots `[label▓▓░░]`: the first label line cut to the slot, dark shade = used share, light shade = free; the selected slot's brackets are reversed; minimum width scaled px -> cells (~8 px/cell); fixed height; colors and glyphs per terminal: §8.14e |
| Web | Flex row (`role="listbox"` of focusable `role="option"` divs): `flex-grow` = weight, `min-width` from the model, nested used-area div, `title` tooltips; clicks sent as `{segment: i}` |

Demo: `examples/chartsegmentbar.py [web|qt|gtk|ncurses]`; headless checks:
`tests/test_chartsegmentbar_model_headless.py`, `tests/test_chartsegmentbar_{web,qt,gtk,curses}_headless.py`.

### 8.15 LogView

```python
factory.createLogView(
    parent,
    label: str,
    visibleLines: int,
    storedLines: int = 0,
    focus: YLogViewFocus = YLogViewFocus.HEAD,
    reverse: bool = False,
) -> YWidget
```

A scrollable, append-only text log area.

| Parameter | Description |
|---|---|
| `label` | Optional caption drawn above the text area. |
| `visibleLines` | Minimum number of text rows shown. |
| `storedLines` | Ring-buffer depth: the widget retains at most this many lines (0 = unlimited). |
| `focus` | Scroll-focus policy (see `YLogViewFocus`). `HEAD` (default) keeps the viewport pinned; `TAIL` auto-scrolls to the **end of the rendered text** on every `appendLines()` and also when the widget first becomes visible (if lines were pre-loaded before the dialog was shown). |
| `reverse` | Display order. `False` (default) = oldest line at the top, newest at the bottom. `True` = newest line at the top, oldest at the bottom. The internal buffer is **always** stored in chronological order; `reverse` only changes the rendering direction. |

#### Methods

```python
lv.appendLines(text: str)          # append one or more newline-separated lines
lv.clearText()                     # remove all lines
lv.logText()        -> str         # all retained lines joined with '\n'
lv.setLogText(text: str)           # replace entire content
lv.lastLine()       -> str         # last line in retained buffer
lv.lines()          -> int         # number of retained lines
lv.label()          -> str
lv.setLabel(label: str)
lv.visibleLines()   -> int
lv.setVisibleLines(n: int)
lv.maxLines()       -> int
lv.setMaxLines(n: int)

# Focus and display-order accessors (runtime changeable)
lv.focus()          -> YLogViewFocus
lv.setFocus(f: YLogViewFocus)      # change scroll policy without clearing
lv.reverse()        -> bool
lv.setReverse(r: bool)             # flip display order; internal buffer unchanged
```

#### Usage examples

```python
from manatools.aui.yui import YLogViewFocus

# --- TAIL mode: transaction log that always shows the latest message ---
# appendLines() scrolls to the bottom (newest line in normal order).
# Also works correctly if lines are pre-loaded before the dialog is shown.
tx_log = factory.createLogView(
    vbox, "Transaction log", visibleLines=20, storedLines=2000,
    focus=YLogViewFocus.TAIL)
tx_log.appendLines("Resolving dependencies...")   # viewport scrolls to bottom

# --- TAIL + reverse mode: journal-style, newest at top, auto-scroll to bottom ---
# Display order: newest first (top). TAIL scrolls to the END of the rendered text,
# which in reverse order is the OLDEST line (bottom of the widget).
# This is the geometrical opposite of HEAD+normal: both show the oldest line
# in the viewport, but in reverse order the newest line is still visible at top.
journal = factory.createLogView(
    vbox, "Recent events", visibleLines=10, storedLines=500,
    focus=YLogViewFocus.TAIL, reverse=True)
journal.appendLines("Service started")   # viewport scrolls to bottom (oldest line)

# --- HEAD mode (default): progress trace, user scrolls manually ---
trace = factory.createLogView(vbox, "Trace", 8)
trace.appendLines("Build started\nCompiling foo.c\nCompiling bar.c")
# viewport stays at line 1 even after 100 more appends

# --- Runtime policy change ---
trace.setFocus(YLogViewFocus.TAIL)  # start following new lines
trace.setReverse(True)              # flip to newest-first; existing lines reversed
```

### 8.16 Frame

```python
factory.createFrame(parent, label: str = "") -> YWidget
factory.createCheckBoxFrame(parent, label: str = "", checked: bool = False) -> YWidget
```

`createFrame` is a single-child decorative container with a border and optional title. `createCheckBoxFrame` adds a checkbox that enables/disables its child.

Inside a vertical box a frame spans the box width, whatever the width of its child; the child keeps its own alignment inside the outline.

### 8.17 ReplacePoint

```python
factory.createReplacePoint(parent) -> YWidget
```

A single-child placeholder whose content can be replaced at runtime by swapping the child widget.

### 8.18 DumbTab

```python
factory.createDumbTab(parent) -> YWidget
```

A tabbed container without a built-in stack; the application is responsible for showing/hiding child panes when tab events arrive.

### 8.19 MenuBar

```python
factory.createMenuBar(parent) -> YWidget
```

A menu bar. Populate it by adding `YMenuItem` objects (see §9.1). A `YMenuEvent` is delivered when the user selects an item.

### 8.20 ProgressBar

```python
factory.createProgressBar(parent, label: str, max_value: int = 100) -> YWidget
```

```python
w.setValue(value: int)    # current progress (0 … max_value)
w.value() -> int
```

### 8.21 Slider

```python
factory.createSlider(parent, label: str,
                      minVal: int, maxVal: int, initialVal: int) -> YWidget
```

```python
w.setValue(value: int)
w.value() -> int
```

### 8.22 Date / Time fields

```python
factory.createDateField(parent, label: str) -> YWidget
factory.createTimeField(parent, label: str) -> YWidget
```

Value is a string in ISO format (`"YYYY-MM-DD"` / `"HH:MM:SS"`).

```python
w.value()           -> str
w.setValue(text: str)
```

### 8.23 Image

```python
factory.createImage(parent,
                     imageFileName: str,
                     fallBackName: str = None) -> YWidget
```

Displays an image on the GTK4, Qt6 and web backends. On the NCurses backend, where pixel rendering is not possible, a decorative box frame is drawn instead with a short label inside.

| Parameter | Description |
|---|---|
| `imageFileName` | Absolute path to an image file **or** a freedesktop theme icon name (e.g. `"dialog-warning"`, `"application-exit"`). |
| `fallBackName` | *(optional)* Text standing in for the image: shown centred inside the NCurses placeholder frame (the basename of `imageFileName` when omitted) and used as the alternative text of the image on web. It is never tried as an image name. Ignored by GTK4 and Qt6. |

#### Stretching and scaling

By default the image is shown at its natural size (a theme icon at the theme's size: 48 px on GTK4 and web). Two mechanisms change that:

**`setStretchable(dim, True)`** — marks the widget as willing to expand in the given dimension. The layout manager gives the widget all available space in that axis (equivalent to `hexpand`/`vexpand` in GTK4 and `QSizePolicy.Expanding` in Qt6). The image is then **scaled to fill the allocated area**, each axis on its own: the stretched axis fills the area, the other one keeps the natural size. Calling it on both axes produces a fully-stretched image that deforms freely.

**`setAutoScale(True)`** — the widget takes the available space on both axes and the image is scaled, up or down, to fit within it with a **preserved aspect ratio**. This is the recommended mode for banners or logos.

```python
img = factory.createImage(vbox, "/usr/share/myapp/logo.png")

# Fill the available area, deforming the image:
img.setStretchable(YUIDimension.YD_HORIZ, True)
img.setStretchable(YUIDimension.YD_VERT, True)

# OR: scale to fit preserving aspect ratio:
img.setAutoScale(True)

# Fixed size icon (e.g. dialog decoration, no stretching):
img.setStretchable(YUIDimension.YD_HORIZ, False)
img.setStretchable(YUIDimension.YD_VERT, False)
img.setAutoScale(False)
```

**`setZeroSize(dim, True)`** — the image reports no preferred size in that dimension, so it does not impose its own size on the layout. Alone it makes the image take no room; combine it with `setStretchable()` or a layout weight to let the image use whatever space the other widgets leave.

```python
img.setZeroSize(dim, zeroSize: bool = True)
img.hasZeroSize(dim) -> bool
```

#### Replacing the image at runtime

```python
img.setImage(newPath: str)   # reload from a new file or theme name
img.imageFileName() -> str   # current source path / icon name
img.autoScale()     -> bool
```

A name that cannot be loaded — a missing file, a file that is no image, an unknown theme icon, the empty string — clears the widget; the previous image does not stay on screen. `imageFileName()` returns the name as given.

#### Invalid arguments

Every setter validates its arguments and raises before changing anything, so a wrong value is reported instead of being stored and silently ignored:

| Call | Raises |
|---|---|
| `setImage(x)` with a non-`str` (`None`, an int, `bytes`, a bool) | `TypeError` |
| `setAutoScale(x)`, `setZeroSize(dim, x)`, `setStretchable(dim, x)` with a non-`bool` | `TypeError` |
| `setZeroSize(dim, …)`, `hasZeroSize(dim)`, `setStretchable(dim, …)` with a `dim` that is not a `YUIDimension` | `TypeError` |

The empty string is valid: it clears the image.

#### Backend-specific notes

| Backend | Behaviour |
|---|---|
| **GTK4** | Uses a `Gtk.Picture`: files are loaded as a `Gdk.Texture`, theme icons through `Gtk.IconTheme`. Scaling follows the allocation (`ContentFit` `FILL` when stretchable, `CONTAIN` with auto-scale). |
| **Qt6** | Uses a `QLabel` subclass. Scaling is applied in `resizeEvent` so the image always tracks the label's allocated size. Under a platform without an icon theme (e.g. `offscreen`) theme icon names are not found. |
| **Web** | An `<img>` in a `<div>`. A file is inlined in the page as a data URI, up to `imageweb.MAX_INLINE_IMAGE_BYTES` (8 MB) — a larger file is not shown, since its bytes travel with every page and every update; a theme icon is fetched from `/icon/<name>`. Scaling is done in CSS, which sizes the height from the width: when only the horizontal axis is stretchable the height follows the aspect ratio instead of keeping the natural size, and an auto-scaled image in a box without a fixed height fills the width. An unknown theme icon leaves an empty 48 px box. |
| **NCurses** | No pixel rendering. A Unicode box is drawn at the widget's character-cell allocation. The `fallBackName` text (or image basename) is displayed centred inside the frame. `setZeroSize()` hides the placeholder; `setAutoScale()` is stored only. |

#### NCurses `fallBackName` usage

```python
# Dialog warning icon with a meaningful NCurses label
icon = factory.createImage(parent, "dialog-warning", fallBackName="!")

# Application logo with descriptive text
logo = factory.createImage(parent, "/usr/share/myapp/logo.png",
                            fallBackName="MyApp")
```

---

## 9. Model Classes

### 9.1 YItem

Used by selection widgets (ComboBox, SelectionBox, MultiSelectionBox).

```python
item = YItem(label: str, selected: bool = False, icon_name: str = "")

item.label()             -> str
item.setLabel(label: str)
item.selected()          -> bool
item.setSelected(selected: bool = True)
item.iconName()          -> str
item.setIconName(name: str)
item.hasIconName()       -> bool
item.index()             -> int
item.data()              -> any        # arbitrary application data
item.setData(data)
```

### 9.2 YMenuItem

Used with `createMenuBar()` and `app.openContextMenu()` (§7). Items can be nested arbitrarily.

```python
menu = YMenuItem(label: str, icon_name: str = "",
                  enabled: bool = True,
                  is_menu: bool = False,
                  is_separator: bool = False)

menu.label()        -> str
menu.setLabel(label: str)
menu.iconName()     -> str
menu.setIconName(name: str)
menu.enabled()      -> bool
menu.setEnabled(on: bool = True)
menu.visible()      -> bool
menu.setVisible(on: bool = True)   # propagates to children
menu.isMenu()       -> bool
menu.isSeparator()  -> bool
menu.parentItem()   -> YMenuItem | None
menu.hasChildren()  -> bool

# Building the tree:
child_item = menu.addItem(label: str, icon_name: str = "")  -> YMenuItem
submenu    = menu.addMenu(label: str, icon_name: str = "")  -> YMenuItem
sep        = menu.addSeparator()                             -> YMenuItem
```

### 9.3 YTreeItem

Tree items for `createTree()`. `YTreeItem` extends `YItem` and can have child items.

```python
node = YTreeItem(label: str,
                  parent: YTreeItem = None,
                  selected: bool = False,
                  is_open: bool = False,
                  icon_name: str = "")

# Inherited from YItem:
node.label() / node.setLabel()
node.selected() / node.setSelected()
node.iconName() / node.setIconName() / node.hasIconName()
node.data() / node.setData()

# Tree-specific:
node.isOpen()           -> bool
node.parentItem()       -> YTreeItem | None
node.hasChildren()      -> bool
child = node.addChild(item: YTreeItem | str) -> YTreeItem
```

Nesting example:

```python
root = YTreeItem("Root", is_open=True)
child = root.addChild("Child")
grandchild = YTreeItem("Grandchild", parent=child)
tree_widget.addItem(root)
```

### 9.4 YTableHeader

Describes the column structure of a `createTable()` widget.

```python
header = YTableHeader()
header.addColumn(header: str,
                  checkBox: bool = False,
                  alignment: YAlignmentType = YAlignmentType.YAlignBegin)

header.columns()         -> int
header.hasColumn(col: int) -> bool
header.header(col: int)  -> str
header.isCheckboxColumn(col: int) -> bool
header.alignment(col: int) -> YAlignmentType
```

### 9.5 YTableCell

A single cell within a table row.

```python
cell = YTableCell(label: str = "",
                   icon_name: str = "",
                   sort_key: str = "",
                   parent: YTableItem = None,
                   column: int = -1,
                   checked: bool = None)  # None = not a checkbox column

cell.label()         -> str
cell.setLabel(label: str)
cell.iconName()      -> str
cell.setIconName(name: str)
cell.hasIconName()   -> bool
cell.sortKey()       -> str
cell.hasSortKey()    -> bool
cell.column()        -> int
cell.parent()        -> YTableItem | None
cell.itemIndex()     -> int    # row index in the table
cell.checked()       -> bool   # False when not a checkbox cell
cell.setChecked(val: bool = True)
```

A cell with an icon name shows the icon before its label, in a non-checkbox
column. The name is resolved by the backend's common image loader: a theme
icon name (`"folder"`) or an image file path. Qt, GTK and web render it;
ncurses ignores it. On web a file path is inlined in the page as a data URI,
once per row using it, so prefer theme icon names for large tables. After
`setIconName()` on a cell of a shown table call `rebuildTable()`.

### 9.6 YTableItem

A table row. Extends `YTreeItem` and holds a list of `YTableCell`.

```python
row = YTableItem(label: str = "")

# Convenience constructors:
row.addCell(cell_or_label, icon_name="", sort_key="")
row.addCells(*labels)    # e.g. row.addCells("Alice", "30", "Engineer")
row.deleteCells()

# Cell access:
row.cellCount()         -> int
row.hasCell(index: int) -> bool
row.cell(index: int)    -> YTableCell | None

# Convenience accessors (column 0 by default):
row.label(index: int = 0)    -> str
row.iconName(index: int = 0) -> str
row.checked(index: int = 0)  -> bool
```

### 9.7 YChartSlice

One slice of a `YChartPie` (§8.14c). Read-only: change slices through the
chart setters so it redraws.

```python
YChartSlice(label: str = "", value=0, color: str | None = None, data=None)
s.label() -> str
s.value() -> float
s.color() -> str | None     # custom "#rrggbb", None when the palette is used
s.data()                    # application payload
```

### 9.8 YChartBand

One colored range (threshold band) of a `YChartGauge` (§8.14f). Read-only:
change bands through the gauge setters so it redraws.

```python
YChartBand(start, end, color: str | None = None, label: str = "")   # start < end
b.start() -> float
b.end()   -> float
b.color() -> str | None     # custom "#rrggbb", None when the band palette is used
b.label() -> str            # shown in the legend; "" = not listed
```

---

## 10. Layout Reference

### Weight-based space distribution

Both `VBox` and `HBox` distribute extra space among their children proportionally to their weights on the relevant axis. Children with weight 0 receive space only as needed; children with non-zero weights share the remaining space.

```python
# 2/3 – 1/3 vertical split inside a VBox
top.setWeight(YUIDimension.YD_VERT, 2)
bot.setWeight(YUIDimension.YD_VERT, 1)
```

Absolute values are not significant — only ratios. `setWeight(dim, 67)` and `setWeight(dim, 33)` produce the same result as `setWeight(dim, 2)` and `setWeight(dim, 1)`.

### Paned split position

`createPaned` derives the initial split position from the first child's weight divided by the total weight of both children. If both children have weight 0 the divider starts at 50%. Weights also set the `QSplitter` stretch factors on Qt and the initial `Gtk.Paned` position on GTK.

### Stretchable vs. weight

`setStretchable(dim, True)` marks a widget as willing to expand; `setWeight` additionally controls the proportion. Use weights when siblings should share an unequal ratio; use stretchable for widgets that should simply fill remaining space equally.

```python
# three buttons; middle one gets twice as much horizontal space:
left.setStretchable(YUIDimension.YD_HORIZ, True)
mid.setWeight(YUIDimension.YD_HORIZ, 2)
right.setStretchable(YUIDimension.YD_HORIZ, True)
```

---

## 11. Complete Example

```python
import os
from manatools.aui.yui import (
    YUI, YUI_ui,
    YItem, YTreeItem, YTableHeader, YTableItem,
    YEventType, YEventReason, YUIDimension, YDialogColorMode,
)

ui = YUI_ui()
factory = ui.widgetFactory()

# Main dialog
dlg = factory.createMainDialog()
vbox = factory.createVBox(dlg)

# Combo
combo = factory.createComboBox(vbox, "Choose language:")
combo.addItems([YItem("Python", selected=True), YItem("Ruby"), YItem("Rust")])

# Splitter: tree on left, log on right
paned = factory.createPaned(vbox, YUIDimension.YD_HORIZ)
left  = factory.createVBox(paned)
right = factory.createVBox(paned)
left.setWeight(YUIDimension.YD_HORIZ, 40)
right.setWeight(YUIDimension.YD_HORIZ, 60)

tree = factory.createTree(left, "Packages:")
root = YTreeItem("base-system", is_open=True)
root.addChild("glibc")
root.addChild("bash")
tree.addItem(root)

log = factory.createLogView(right, "Output:", visibleLines=8)

# Buttons row
hbox = factory.createHBox(vbox)
factory.createHStretch(hbox)         # push buttons to the right
ok_btn     = factory.createPushButton(hbox, "OK")
cancel_btn = factory.createPushButton(hbox, "Cancel")

# Event loop
while True:
    ev = dlg.waitForEvent()
    if ev.eventType() == YEventType.CancelEvent:
        break
    if ev.eventType() == YEventType.WidgetEvent:
        if ev.widget() == cancel_btn:
            break
        if ev.widget() == ok_btn:
            sel = tree.selectedItem()
            print("Package:", sel.label() if sel else "(none)")
            print("Language:", combo.value())
            break

dlg.destroy()

# NCurses backend: restore terminal
if app.isTextMode():
    ui.shutdown()
```

---

## 12. Backend Differences Summary

| Feature | GTK | Qt | NCurses |
|---|---|---|---|
| Icons in widgets | Yes (GdkPixbuf) | Yes (QIcon) | Ignored |
| File dialogs | Gtk.FileDialog (GTK 4.10+) | QFileDialog | In-terminal overlay |
| `busyCursor()` | Best-effort | QApplication override cursor | No-op |
| `createPaned` divider | Gtk.Paned (idle-deferred) | QSplitter | Simulated in chars |
| `createImage` | Full image rendering (`Gtk.Picture`; scales with the allocation when stretchable) | Full image rendering (QLabel+QPixmap; scales on resizeEvent when stretchable) | Unicode box frame with `fallBackName` text |
| `createRichText` | HTML via WebKit / Gtk.Label | QTextBrowser | Plain text fallback |
| `createHtmlView` | WebKitGTK 6.0, else Pango label | QtWebEngine, else QTextBrowser | Flattened text with link navigation |
| `createChartPie` | cairo on Gtk.DrawingArea | QPainter | Bar list (one row per slice) |
| `createChartBar` | cairo on Gtk.DrawingArea | QPainter | Horizontal block bars (orientation ignored) |
| `createChartGauge` | cairo on Gtk.DrawingArea | QPainter | Horizontal meter (sweep and needle ignored) |
| Scrollbar auto-scroll | Supported | Supported | Limited |
| `shutdown()` required | No | No | Yes |

All `createXxx()` methods are implemented across all three backends unless noted above.

---

---

## 14. manatools.ui — High-level UI Helpers

`manatools.ui` provides ready-made helpers and base classes that sit on top of the AUI factory API. They handle the dialog lifecycle, event loop and title-bar save/restore automatically, so callers only need to supply a small `info` dictionary.

### 14.1 Import

```python
from manatools.ui import common
from manatools.ui.basedialog import BaseDialog, DialogType
from manatools.ui.helpdialog import HelpDialog
```

### 14.2 Message-box helpers (`manatools.ui.common`)

All helpers accept an `info` dictionary with the following keys. Keys marked *optional* may be omitted.

| Key | Type | Description |
|---|---|---|
| `title` | `str` | Window/title-bar label (optional) |
| `text` | `str` | Message body |
| `richtext` | `bool` | Render `text` as HTML/rich markup (default `False`) |
| `default_button` | `int` | Preselect button: `1` = affirmative, other = negative (optional) |
| `size` | `dict` \| `list/tuple` | Minimum size hint – see below |

#### Size hint

```python
# Dict form (pixels):
{'width': 480, 'height': 160}
# Legacy aliases accepted: 'column'/'columns', 'lines'/'rows'

# List / tuple form:
[480, 160]   # [width, height]
```

#### `destroyUI()`

```python
common.destroyUI()
```

No-op stub kept for API compatibility with legacy code. AUI handles backend lifecycle internally.

#### `msgBox(info)` → `int`

Plain message dialog with a single **Ok** button.

```python
common.msgBox({'title': 'Done', 'text': 'Operation completed.'})
```

Returns `1` always; `0` if `info` is falsy.

#### `infoMsgBox(info)` → `int`

Same as `msgBox` but displays a standard *information* icon next to the text.

#### `warningMsgBox(info)` → `int`

Same as `msgBox` but displays a standard *warning* icon.

#### `askOkCancel(info)` → `bool`

Dialog with **Ok** and **Cancel** buttons.

```python
confirmed = common.askOkCancel({
    'title': 'Confirm',
    'text': 'Delete selected items?',
    'default_button': 1,   # Ok is the default
})
```

Returns `True` (Ok pressed) or `False` (Cancel / window close).

#### `askYesOrNo(info)` → `bool`

Same as `askOkCancel` but labels the buttons **Yes** and **No**.

Returns `True` (Yes) or `False` (No / window close).

#### `AboutDialog(info=None, *, dialog_mode=AboutDialogMode.CLASSIC, size=None)`

Displays application metadata in classic or tabbed layout.

```python
from manatools.ui.common import AboutDialog, AboutDialogMode

AboutDialog(
    dialog_mode=AboutDialogMode.TABBED,
    size={'width': 480, 'height': 320},
)
```

Metadata (name, version, authors, description, license, credits, information, logo) is read from `YUI.app()` application attributes set earlier. The deprecated `info` dict overrides individual fields but emits a `DeprecationWarning`.

`AboutDialogMode`:

```python
class AboutDialogMode(Enum):
    CLASSIC = 1   # inline rich-text sections with Info / Credits buttons
    TABBED  = 2   # sections presented as DumbTab pages
```

### 14.3 `BaseDialog` (`manatools.ui.basedialog`)

`BaseDialog` is the base class for full application dialogs with an event manager.

```python
class BaseDialog:
    def __init__(self, title: str,
                 icon: str = "",
                 dialogType: DialogType = DialogType.MAIN,
                 minWidth: int = -1,
                 minHeight: int = -1): ...
```

Subclasses must override:

```python
def UIlayout(self, layout):
    """Build the dialog widget tree. `layout` is a VBox inside the dialog."""
    raise NotImplementedError
```

Optional override:

```python
def doSomethingIntoLoop(self):
    """Called once per event-loop iteration after events are dispatched."""
    pass
```

#### Key properties

```python
dialog.running  -> bool     # True while the event loop is active
dialog.activate() -> bool   # restore/focus the open dialog through its backend
dialog.timeout  -> int      # waitForEvent timeout in ms (0 = infinite)
dialog.factory  -> YWidgetFactory
dialog.eventManager -> EventManager
```

#### Running and stopping

```python
d = MyDialog()
d.run()          # blocks until ExitLoop() is called or dialog is closed

# inside any event handler:
self.ExitLoop()  # requests the loop to stop after the current iteration
```

#### `EventManager` (`manatools.eventmanager`)

Dispatches YUI events to registered Python callbacks. Obtained via `dialog.eventManager`.

```python
em = dialog.eventManager

# Widget events
em.addWidgetEvent(widget, callback)
em.addWidgetEvent(widget, callback, sendWidget=True)  # callback(widget, event)
em.removeWidgetEvent(widget, callback)

# Menu events
em.addMenuEvent(menuItem, callback)          # menuItem=None catches all
em.addMenuEvent(menuItem, callback, sendMenuItem=True)
em.removeMenuEvent(menuItem, callback)

# Timeout events
em.addTimeOutEvent(callback)
em.removeTimeOutEvent(callback)

# Cancel events
em.addCancelEvent(callback)
em.removeCancelEvent(callback)
```

Callback signatures:

```python
# Default (sendWidget/sendMenuItem = False):
def on_button():  ...

# With widget/item forwarding:
def on_button(widget, event): ...
```

#### Minimal `BaseDialog` example

```python
from manatools.ui import basedialog

class MyDialog(basedialog.BaseDialog):
    def __init__(self):
        super().__init__("My dialog", minWidth=400, minHeight=200)

    def UIlayout(self, layout):
        vbox = self.factory.createVBox(layout)
        self.label = self.factory.createLabel(vbox, "Hello, world!")
        btn = self.factory.createPushButton(vbox, "&Close")
        self.eventManager.addWidgetEvent(btn, self.on_close)

    def on_close(self):
        self.ExitLoop()

MyDialog().run()
```

### 14.4 `HelpDialog` (`manatools.ui.helpdialog`)

A popup rich-text help browser based on `BaseDialog`.

```python
from manatools.ui.helpdialog import HelpDialog
from manatools.basehelpinfo import HelpInfoBase

class MyHelp(HelpInfoBase):
    def home(self):
        return "<h2>Help</h2><p>Welcome to MyApp help.</p>"

    def show(self, url):
        # return HTML for internal links; None to open externally
        return None

HelpDialog(MyHelp(), title="Help", minWidth=500, minHeight=350).run()
```

- Internal links in rich text trigger `HelpInfoBase.show(url)`; if it returns a non-empty string the view is updated in place.
- External URLs (where `show()` returns `None`/empty) are opened via `webbrowser.open()`.
- `_normalize_dimension(value)` is a static helper that returns a positive int or 0 for invalid values.

### 14.5 Common pitfalls

- **`old_title` / `backupIcon` initialization** — all helpers initialize these variables to `None` before the `try` block so the `finally` clause never raises `UnboundLocalError` if dialog creation fails early.
- **Single `destroy()` path** — dialogs are destroyed exclusively in the `finally` block; do not call `dlg.destroy()` elsewhere in the same function to avoid double-free.
- **`DialogType.MAIN` vs `DialogType.POPUP`** — `MAIN` creates a `YMainDialog`; `POPUP` creates a `YPopupDialog` and stacks on top of the current topmost dialog. Most helpers use `POPUP`.

---

## 15. License and Contribution

This document is part of the `python-manatools` project (LGPLv2+). Update both code docstrings and this file when the API changes.
