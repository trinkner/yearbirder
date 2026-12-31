"""Right-click menus that name what they would set the Sighting Filter to.

A list or table's filter actions ("Set Filter to Species", ...) are shown
relabeled for the row under the pointer: "Set Sighting Filter to Steller's
Jay", "Set Sighting Filter to First Date (2026-04-04)".  The actions keep
their own handlers, which read the widget's current row, so the menu makes the
clicked row current first.

Actions are often shared between several widgets of a window, so their own
labels are put back when the menu closes.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QListWidget, QMenu

PREFIX = "Set Sighting Filter to "


def label(name):
    """The menu text for setting the filter to name.  "&" would otherwise be
    read as a menu accelerator ("Trinidad & Tobago")."""
    return PREFIX + name.replace("&", "&&")


def cell(widget, row, column=0):
    """Text at row (and column, for a table), or "" if there is none."""
    if isinstance(widget, QListWidget):
        item = widget.item(row)
    else:
        item = widget.item(row, column)
    return item.text() if item is not None else ""


def install(widget, nameFor):
    """Give widget a named filter menu built from its own actions.

    nameFor(action, row) returns the text to name for that action on that
    row: a name ("Guatemala"), or a worded one ("First Date (2026-04-04)").
    An empty result leaves the action out, so a row with nothing to filter
    on (a blank county, a table's empty last row) gets no menu at all.
    """
    widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    widget.customContextMenuRequested.connect(
        lambda pos, widget=widget: _show(widget, nameFor, pos))


def installColumns(widget, spec):
    """install() for the common case: spec maps each action to the column
    holding its name, or to (column, wording) where wording has one {} for
    the cell text: {action: (3, "First Date ({})")}.  In a list the column
    is ignored."""
    def nameFor(action, row):
        entry = spec.get(action)
        if entry is None:
            return ""
        column, wording = entry if isinstance(entry, tuple) else (entry, "{}")
        text = cell(widget, row, column)
        return wording.format(text) if text else ""
    install(widget, nameFor)


def _show(widget, nameFor, pos):
    index = widget.indexAt(pos)
    if not index.isValid():
        return
    row = index.row()
    widget.setCurrentIndex(index)
    widget.setFocus()   # some handlers read the window's focus widget

    menu = QMenu(widget)
    saved = []
    try:
        for action in widget.actions():
            name = nameFor(action, row)
            if not name:
                continue
            saved.append((action, action.text()))
            action.setText(label(name))
            menu.addAction(action)
        if saved:
            menu.exec(widget.viewport().mapToGlobal(pos))
    finally:
        for action, text in saved:
            action.setText(text)
