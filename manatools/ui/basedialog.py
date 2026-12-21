# vim: set fileencoding=utf-8 :
# vim: set et ts=4 sw=4:
'''
ManaTools is a generic launcher application that can run
internal or external modules, such as system configuration tools.

ManaTools is also a collection of configuration tools that allows
users to configure most of their system components in a very simple,
intuitive and attractive interface. It consists of some modules
that can be also run as autonomous applications.

Python-ManaTools is a python framework to write manatools application
written in python, this project started from perl manatools experience
and its aim is to give an easy and common interface to develop and add
new modules based on libYui. Every modules can be run using QT, Gtk or
ncurses interface.

License: LGPLv2+

Author:  Angelo Naselli <anaselli@linux.it>

@package manatools.ui.basedialog
'''

from ..aui import yui as yui

from enum import Enum
import logging

logger = logging.getLogger("manatools.ui.basedialog")

from .. import event as event
from .. import eventmanager as eventManager

class DialogType(Enum):
    MAIN  = 1
    POPUP = 2

class BaseDialog :
  """
  BaseDialog is the base class to build libyui dialogs
  Example of usage:

  class MyDialog(basedialog.BaseDialog):
    def __init__(self):
      basedialog.BaseDialog.__init__(self, "My beautiful dialog")
    
    def UIlayout(self, layout):
      self.quitButton = self.factory.createPushButton(layout, "&Quit")
      self.eventManager.addWidgetEvent(self.quitButton, self.onQuitEvent)
    
    def onQuitEvent(self) :
       print ("Quit button pressed")
       self.ExitLoop()

  if __name__ == '__main__':
    d = MyDialog()
    d.run()
  """

  def __init__(self, title, icon="", dialogType=DialogType.MAIN, minWidth=-1, minHeight=-1):
    '''
    BaseDialog constructor
    @param title dialog title
    @param icon dialog icon
    @param dialogType (DialogType.MAIN or DialogType.POPUP)
    @param minWidth > 0 min width size in pixels
    @param minHeight > 0 min height size in pixels
    '''
    logger.debug("BaseDialog init title=%s icon=%s dialogType=%s minWidth=%s minHeight=%s", title, icon, dialogType, minWidth, minHeight)
    self._dialogType = dialogType
    self._icon = icon
    self._title = title
    self._mgaFactory = None
    self.dialog = None
    self._running = False
    self._eventManager = eventManager.EventManager()
    self._timeout = 0
    self._width = 0
    self._height = 0
    self._requestedSize = None
    self._minSize = None
    min_width = self._coerce_positive_int(minWidth, default=0)
    min_height = self._coerce_positive_int(minHeight, default=0)
    if min_width > 0 and min_height > 0 :
      self._minSize = { 'minHeight' : min_height, 'minWidth' : min_width}
      self._width = min_width
      self._height = min_height

  @staticmethod
  def _coerce_positive_int(value, default=1):
    '''
    Return value as a positive int; fallback to default when invalid.
    '''
    try:
      ivalue = int(value)
    except Exception:
      return int(default)
    if ivalue <= 0:
      return int(default)
    return ivalue

  def _sync_dialog_size(self):
    '''
    Refresh cached dialog size from backend accessors using safe normalization.
    '''
    if self.dialog is None:
      return
    try:
      width = self.dialog.width()
      height = self.dialog.height()
    except Exception:
      logger.exception("Failed to read dialog size from backend")
      return
    self._width = self._coerce_positive_int(width, default=self.width())
    self._height = self._coerce_positive_int(height, default=self.height())

  @staticmethod
  def _parse_size_request(width, height):
    '''
    Validate a setSize request.
    Returns a (width, height) tuple when valid, otherwise None.
    '''
    for value in (width, height):
      if isinstance(value, bool) or not isinstance(value, int):
        return None
    if width <= 0 or height <= 0:
      return None
    if width > 100000 or height > 100000:
      return None
    return (int(width), int(height))

  @property 
  def running(self):
    '''
    return if the dialog is running
    '''
    return  self._running

  @property
  def timeout(self):
    '''
    time in millisec to wait before sending a timeout event, e.g. no other events have been received.
    A value <= 0 means no timeout (wait forever).
    '''
    return self._timeout

  @timeout.setter
  def timeout(self, value):
    '''
    time in millisec to wait before sending a timeout event, e.g. no other events have been received.
    A value <= 0 means no timeout (wait forever).
    '''
    self._timeout = value if value >= 0 else 0

  def height(self):
    '''
    Return the current dialog height as a positive integer.
    '''
    if self._height > 0:
      return self._height
    if self._minSize is not None:
      return self._coerce_positive_int(self._minSize.get('minHeight', 1), default=1)
    return 1
  
  def width(self):
    '''
    Return the current dialog width as a positive integer.
    '''
    if self._width > 0:
      return self._width
    if self._minSize is not None:
      return self._coerce_positive_int(self._minSize.get('minWidth', 1), default=1)
    return 1

  def setSize(self, w, h):
    '''
    Request a dialog size in pixels.
    Invalid values are ignored.
    '''
    parsed = self._parse_size_request(w, h)
    if parsed is None:
      logger.warning("Ignoring invalid BaseDialog.setSize(%r, %r) request", w, h)
      return
    self._requestedSize = parsed
    self._width = parsed[0]
    self._height = parsed[1]
    if self.dialog is not None and hasattr(self.dialog, "setSize"):
      try:
        self.dialog.setSize(parsed[0], parsed[1])
        self._sync_dialog_size()
      except Exception:
        logger.exception("Failed to apply BaseDialog size request to backend dialog")

  def UIlayout(self, layout):
    '''
    Implement this method in subclasses to build the dialog widget tree.

    @param layout  A VBox that is the content root of the dialog.  Append all
                   top-level widgets here.  When minWidth/minHeight were given
                   to BaseDialog.__init__() this VBox sits inside a MinSize
                   container that enforces the overall dialog minimum size.

    Per-column minimum widths
    -------------------------
    When the layout contains a ReplacePoint whose content changes at runtime,
    sibling columns can be squeezed.  Use protect_column_min_width() to wrap
    any column that must keep a guaranteed minimum width::

      hbox = self.factory.createHBox(layout)
      tree_col = self.createMinSize(hbox, 160, 1)  # Min width 160px, min height 1px to prevent collapse
      tree_col.setWeight(MUI.YUIDimension.YD_HORIZ, 25)
      self.tree = self.factory.createTree(tree_col, "")
      frame = self.factory.createFrame(hbox, "")
      frame.setWeight(MUI.YUIDimension.YD_HORIZ, 75)
      self.rp = self.factory.createReplacePoint(frame)
    '''
    raise NotImplementedError("UIlayout is not implemented")

  def doSomethingIntoLoop(self):
    '''
    super class should implement this to do something inside the
    event handler loop, just after the events have been managed
    '''
    pass

  def run(self):
    '''
    run the Dialog
    '''
    self._setupUI()
    self._sync_dialog_size()

    app = yui.YUI.app()
    backup_title = app.applicationTitle()
    backup_icon = None
    if self._icon:
      try:
        backup_icon = app.applicationIcon()
      except Exception:
        pass

    app.setApplicationTitle(self._title)
    if self._icon:
      app.setApplicationIcon(self._icon)

    self._running = True
    try:
      self._handleEvents()
    finally:
      self._running = False
      # Restore title/icon even if _handleEvents raised.
      try:
        app.setApplicationTitle(backup_title)
      except Exception:
        logger.exception("Failed to restore application title")
      if self._icon and backup_icon is not None:
        try:
          app.setApplicationIcon(backup_icon)
        except Exception:
          logger.exception("Failed to restore application icon")
      # Always destroy the dialog to avoid leaked modal windows.
      if self.dialog is not None:
        try:
          self.dialog.destroy()
        except Exception:
          logger.exception("Failed to destroy dialog during cleanup")
        self.dialog = None

  def activate(self):
    '''Restore and focus this dialog through its active UI backend.

    Returns True when the backend activated an open dialog, or False when
    this dialog has not been opened or is no longer open.
    '''
    if self.dialog is None:
      return False
    return self.dialog.activate()

  @property
  def eventManager(self):
    '''
    return the event manager to add and remove wdiget, item and cancel events
    .. seealso:: manatools.eventmanager 
    '''
    return self._eventManager

  @property
  def factory(self):
    '''
    return yui widget factory
    '''
    return yui.YUI.widgetFactory()
  
  def _setupUI(self):
    '''
    Create the dialog window, build an optional overall MinSize container, and
    invoke UIlayout().

    Subclassing
    -----------
    Override UIlayout(layout) - do not override _setupUI unless necessary.
    The dialog is opened lazily on the first call to dialog.waitForEvent().
    '''
    self.dialog = self.factory.createPopupDialog() if self._dialogType == DialogType.POPUP else self.factory.createMainDialog()

    # If a minimum size is requested, wrap the layout inside a MinSize container.
    # IMPORTANT: MinSize is a single-child container -> add a VBox inside it and
    # pass that VBox to UIlayout so multiple children can be attached there.
    content_vbox = None
    if self._minSize is not None:
        min_container = self.factory.createMinSize(self.dialog, self._minSize['minWidth'], self._minSize['minHeight'])
        content_vbox = self.factory.createVBox(min_container)        
    else:
        content_vbox = self.factory.createVBox(self.dialog)
    layout_parent = content_vbox
    # Build the dialog layout using the chosen parent (MinSize->VBox or root VBox)
    self.UIlayout(layout_parent)

    if self._requestedSize is not None and hasattr(self.dialog, "setSize"):
      try:
        self.dialog.setSize(self._requestedSize[0], self._requestedSize[1])
      except Exception:
        logger.exception("Failed to apply pending BaseDialog size request")

  def _handleEvents(self):
    '''
    manage dialog events
    '''
    while self._running == True:

      event = self.dialog.waitForEvent(self.timeout)
      if event is not None:
        eventType = event.eventType()
        #event type checking
        if (eventType == yui.YEventType.WidgetEvent) :
          # widget selected
          widget  = event.widget()
          self.eventManager.widgetEvent(widget, event)
        elif (eventType == yui.YEventType.MenuEvent) :
          ### MENU ###
          item = event.item()
          self.eventManager.menuEvent(item, event)
        elif (eventType == yui.YEventType.CancelEvent) :
          # ESC/close must always terminate the loop even if a cancel handler
          # raises; otherwise popup dialogs can remain logically running.
          try:
            self.eventManager.cancelEvent()
          except Exception:
            logger.exception("Unhandled exception in cancel event handler")
          self._running = False
          break
        elif (eventType == yui.YEventType.TimeoutEvent) :
          self.eventManager.timeoutEvent()
        else:
          logger.warning("Unmanaged event type %s", eventType)
      else:
        pass

      self._sync_dialog_size()

      self.doSomethingIntoLoop()

  def ExitLoop(self):
    '''
    Force to exit the handle event loop, after next event managed
    If a handler wanted to make the application exit should run this.
    Note that Cancel event handler does not require to force the application to exit,
    a Quit button or menu handlers do instead.
    '''
    self._running = False
