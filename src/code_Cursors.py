"""Cursors that are safe to use on every platform.

On macOS, Qt has no native wait or move cursor, so it draws Qt.WaitCursor and
Qt.SizeAllCursor from PNGs bundled inside QtGui, at
:/qt-project.org/mac/cursors/images/ (spincursor.png, sizeallcursor.png;
waitcursor.png backs Qt.BusyCursor).  Those PNGs embed the ICC profile of the
monitor their author used.  When Qt converts one for AppKit,
QImage::toCGImage() hands CoreGraphics a color space built from it, and since
macOS 26.7.3 (with Qt 6.11.1) CGImageCreate faults on that with a
pointer-authentication trap (SIGTRAP): the whole app dies.  Any color space
crashes there, even plain sRGB; the same images without one are fine.

The cursors are not only ours to avoid.  Qt sets them itself (QToolBar's drag
handle sets SizeAllCursor on hover), and QtWebEngine maps a page's CSS
`cursor: wait`, `move` and `all-scroll` to them, so any outside site shown in
a web view could crash the app.  So rather than steer around them call site by
call site, installSafeCursors() registers copies of those PNGs with the color
space removed (src/cursors/, compiled into cursors_rc.py) at the SAME resource
paths.  Resources registered later win, so Qt then builds every one of these
cursors from our copies.  It must run after PySide6.QtGui is loaded (which
registers Qt's originals) and before any window shows a cursor; yearbirder.py
calls it first thing.

Verified with bare PySide6 scripts: before, Qt.WaitCursor, Qt.SizeAllCursor
and CSS wait/move/all-scroll in a QWebEngineView all crash; after, all pass.

To rebuild the copies (e.g. after a Qt upgrade changes the originals), load
each original with QImage, call setColorSpace(QColorSpace()), save it into
src/cursors/images/, and run
    venv/bin/pyside6-rcc src/cursors/cursors.qrc -o src/cursors_rc.py
"""

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor, QImage

_RESOURCE_DIR = ":/qt-project.org/mac/cursors/images/"
_installed = False


def installSafeCursors():
    """Replace Qt's macOS cursor images with color-space-free copies.
    Harmless to call more than once, and a no-op off macOS (Qt only reads
    these images on macOS)."""
    global _installed
    if _installed or sys.platform != "darwin":
        return
    import cursors_rc  # noqa: F401  (registering the resource is the point)
    _installed = True


def safeCursorsActive():
    """True when Qt's move cursor image carries no color space — i.e. the
    workaround is in effect (or a future Qt shipped clean images)."""
    if sys.platform != "darwin":
        return True
    img = QImage(_RESOURCE_DIR + "sizeallcursor.png")
    return img.isNull() or not img.colorSpace().isValid()


def waitCursor():
    """The busy/wait cursor for setOverrideCursor().  Safe because
    installSafeCursors() has replaced the image Qt draws it from."""
    installSafeCursors()
    return QCursor(Qt.WaitCursor)
