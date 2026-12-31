# import project files
import form_Photos
from code_Stylesheet import YBFont, ybPoints
import code_Enlargement
from code_DataBase import fullSpeciesName
import code_Filter
import code_SeasonalSort
import code_ThumbnailCache

import datetime
import os
import queue

# import basic Python libraries
from math import floor

from functools import partial

from PySide6.QtGui import (
    QPixmap,
    QFont,
    QIcon,
    )

from PySide6.QtCore import (
    Signal,
    Qt,
    QThread,
    QTimer,
    QByteArray,
    QBuffer,
    QIODevice,
    )

import base64

from PySide6.QtWidgets import (
    QMdiSubWindow,
    QLabel,
    QMessageBox,
    QProgressBar,
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QApplication,
    )



class threadLoadThumbnail(QThread):
    """Worker thread that loads a scaled-down thumbnail for a single photo.

    Results are placed directly into a shared Python queue rather than emitted
    as Qt signals — this prevents the main thread's event queue from being
    flooded, which was starving the Cocoa display cycle and preventing the
    status bar from updating visually.
    """

    sigThreadFinished = Signal()

    def __init__(self):
        QThread.__init__(self)
        self.workQueue = None
        self.resultQueue = None   # Python queue shared with Photos

    def __del__(self):
        try:
            self.wait()
        except RuntimeError:
            pass

    def run(self):

        while True:

            # Block until work arrives, so the pool can be started up-front and
            # decode thumbnails in parallel while the grid is still being built.
            item = self.workQueue.get()
            if item is None:        # sentinel → no more work, exit cleanly
                break
            row, photoFile, kind = item

            # Tier 1 (the in-memory pixmapCache) is checked before a file is
            # ever queued here; ensure() covers the rest — disk hit, else
            # derive/decode and store.  The kind selects the artifact: the card
            # view's THUMB_SIZE thumbnail or Browse Grid's small one.
            qimage = code_ThumbnailCache.ensure(photoFile, kind)

            self.resultQueue.put((row, photoFile, qimage))

        self.sigThreadFinished.emit()


class Photos(QMdiSubWindow, form_Photos.Ui_frmPhotos):

    # create "resized" as a signal that the window can emit
    # we respond to this signal with the form's resizeMe method below
    resized = Signal()
    contentReady = Signal()   # grid built and thumbnails applied — reveal OK

    # ── Subclass seam (see code_PhotosGrid.PhotosGrid) ────────────────────────
    # Everything that loads and tracks thumbnails addresses cells by row index
    # through self._photoButtons[row] -> QLabel.  A subclass that fills that
    # dict inherits the worker pool, the disk cache, the drain timer, the
    # progress overlay, sorting, deletion, print and slideshow unchanged, and
    # only has to say how cells are built and arranged: override the three
    # layout hooks below (_beginLayout / _addCell / _endLayout) plus the
    # re-arranging half of SortAndDisplayPhotos.
    THUMB_KIND = "photo"                                  # cache artifact to load
    CELL_SIZE  = code_ThumbnailCache.THUMB_DISPLAY_SIZE   # on-screen thumbnail box
    # Results at or below this count open fitted to their content instead of
    # the default tall window.  One card view card fills the width; Browse
    # Grid raises it to what fits on its opening row.
    FIT_TO_CONTENT_MAX = 1

    def __init__(self):
        super().__init__()
        self.setupUi(self)
        self.setAttribute(Qt.WA_DeleteOnClose,True)
        self.mdiParent = ""
        self.resized.connect(self.resizeMe)
        self.currentSpeciesList = []
        self.lblDetails.setVisible(False)
        self.filter = ()
        self.photoList = []
        self._singleMode = False   # True only for FillSinglePhoto windows
        self.pixmapCache = {}
        self._missingPhotoSpecies = set()
        # Qt caps a QGridLayout's total height at ~524k px, which squashes the
        # photo rows once there are more than ~1,600 photos.  Use a QVBoxLayout of
        # per-row widgets instead (no such cap until ~50k photos); the form's
        # gridPhotos is left unused.
        self.gridPhotos.setContentsMargins(0, 0, 0, 0)
        self.rowsLayout = QVBoxLayout()
        self.rowsLayout.setContentsMargins(8, 6, 8, 6)   # gutters frame the cards
        self.rowsLayout.setSpacing(6)
        self.verticalLayout_3.addLayout(self.rowsLayout)
        self.verticalLayout_3.addStretch(1)
        self._rowWidgets = {}
        self._abort = False
        self._sorting = False
        self._photoButtons = {}
        self.rdoSortSpecies.toggled.connect(lambda checked: self._sortKeyChanged() if checked else None)
        self.rdoSortDate.toggled.connect(lambda checked: self._sortKeyChanged() if checked else None)
        self.rdoSortSeasonal.toggled.connect(lambda checked: self._sortKeyChanged() if checked else None)
        self.rdoSortRating.toggled.connect(lambda checked: self._sortKeyChanged() if checked else None)
        self.rdoSortTaxonomy.toggled.connect(lambda checked: self._sortKeyChanged() if checked else None)
        self.rdoSortAscending.toggled.connect(lambda checked: self.SortAndDisplayPhotos() if checked else None)
        self.rdoSortDescending.toggled.connect(lambda checked: self.SortAndDisplayPhotos() if checked else None)
        self.buttonSlideshow.clicked.connect(self.launchSlideshow)

        # dynamic thread pool sized to CPU count, capped at 8 for disk-bound work
        self.threadCount = min(os.cpu_count() or 4, 8)
        self.workQueue = queue.Queue()
        self.resultQueue = queue.Queue()
        self.threadsRemaining = 0
        self.threads = []

        for _ in range(self.threadCount):
            t = threadLoadThumbnail()
            t.workQueue = self.workQueue
            t.resultQueue = self.resultQueue
            t.sigThreadFinished.connect(self.thumbnailThreadFinished)
            self.threads.append(t)

        self._loadedCount = 0
        self._totalUncached = 0
        self._building = False   # True while the grid is being built (drain owns no overlay text then)

        # Timer drains resultQueue in the main thread at regular intervals.
        # Because no Qt signals are fired from worker threads, the event loop
        # stays idle between ticks and Cocoa can flush the display normally.
        self._drainTimer = QTimer(self)
        self._drainTimer.timeout.connect(self._drainResultQueue)


    def closeEvent(self, event):
        self._abort = True
        self._building = False
        self._drainTimer.stop()
        # Discard pending work, then sentinel each (blocking) worker so it exits
        # promptly after its current decode.
        try:
            while True:
                self.workQueue.get_nowait()
        except queue.Empty:
            pass
        for _ in range(self.threadCount):
            self.workQueue.put(None)
        # drain the result queue so nothing lingers
        while not self.resultQueue.empty():
            try:
                self.resultQueue.get_nowait()
            except queue.Empty:
                break
        self.mdiParent.progressOverlay.hide()
        # No compaction here.  Every edit this window can make was journalled to
        # the catalog as it happened, so there is nothing to flush — and a
        # compaction rewrites the file from memory, which silently drops any
        # record the open eBird export cannot see.  Compacting is the File menu's
        # Compact Media Catalog, where the user chooses it.
        # Keep the on-disk thumbnail cache bounded (off the load path).
        code_ThumbnailCache.enforce_cap()
        super().closeEvent(event)


    def resizeEvent(self, event):
        #routine to handle events on objects, like clicks, lost focus, gained forcus, etc.
        self.resized.emit()
        return super().resizeEvent(event)


    def resizeMe(self):

        windowWidth  = self.width() - 10
        windowHeight = self.height()
        headerHeight = max(self.headerFrame.sizeHint().height(), 60) + 16
        self.headerFrame.setGeometry(5, 27, windowWidth - 5, headerHeight)
        self.scrollArea.setGeometry(5, 27 + headerHeight, windowWidth - 5,
                                    windowHeight - 35 - headerHeight)


    def scaleMe(self):

        fontSize = self.mdiParent.fontSize
        scaleFactor = self.mdiParent.scaleFactor

        self.lblLocation.setFont(QFont(YBFont, fontSize))
        metrics = self.lblLocation.fontMetrics()
        cboText = self.lblLocation.text()
        if cboText == "":
            cboText = "Dummy Text"
        itemTextWidth = int(metrics.boundingRect(cboText).width())
        itemTextHeight = int(metrics.boundingRect(cboText).height())
        #scale the font for all widgets in window
        for w in self.children():
            try:
                w.setFont(QFont(YBFont, fontSize))
            except:
                pass

        self.lblLocation.setFont(QFont(YBFont, floor(fontSize * 1.4 )))
        self.lblLocation.setStyleSheet("QLabel { font: bold }");
        self.lblDateRange.setFont(QFont(YBFont, floor(fontSize * 1.2 )))
        self.lblDateRange.setStyleSheet("QLabel { font: bold }");
        self.lblDetails.setFont(QFont(YBFont, floor(fontSize * 1.2 )))
        self.lblDetails.setStyleSheet("QLabel { font: bold }");
        self.lblSpecies.setFont(QFont(YBFont, fontSize))
        self.lblSortBy.setFont(QFont(YBFont, fontSize))
        self.rdoSortSpecies.setFont(QFont(YBFont, fontSize))
        self.rdoSortDate.setFont(QFont(YBFont, fontSize))
        self.rdoSortSeasonal.setFont(QFont(YBFont, fontSize))
        self.rdoSortRating.setFont(QFont(YBFont, fontSize))
        self.rdoSortTaxonomy.setFont(QFont(YBFont, fontSize))
        self.rdoSortAscending.setFont(QFont(YBFont, fontSize))
        self.rdoSortDescending.setFont(QFont(YBFont, fontSize))

        for c in self.layLists.findChildren(QLabel):
            c.setFont(QFont(YBFont, fontSize))

        windowWidth =  int(800  * scaleFactor)
        if 0 < len(self.photoList) <= self.FIT_TO_CONTENT_MAX:
            windowHeight = self._fittedHeight(windowWidth)
        else:
            windowHeight = int(800 * scaleFactor)

        # Never resize while maximized.  Qt honours the resize but leaves the
        # subwindow reporting isMaximized() == True, so it ends up small while
        # the MDI still believes it is in maximized mode — the siblings then
        # draw their restored frames around a stunted window.  This is not
        # hypothetical ordering: FillPhotos calls processEvents as it builds,
        # which lets PositionChildWindow's deferred showMaximized fire part way
        # through, so scaleMe can and does run on an already-maximized window.
        # A maximized window is already the size it should be.
        if self.isMaximized():
            return

        self.resize(windowWidth, windowHeight)


    def _fittedHeight(self, windowWidth):
        """Window height showing the header banner and the cards with no dead
        space below — measured, so it serves both the card and grid views.

        Inverts resizeMe's chain: 27px title offset + header + scroll area +
        8px bottom margin, the scroll area being exactly the content's height.
        Call only after the cards are built.
        """
        headerHeight = max(self.headerFrame.sizeHint().height(), 60) + 16
        contentWidth = windowWidth - 15
        contentHeight = self.layLists.heightForWidth(contentWidth)
        if contentHeight < 0:
            contentHeight = self.layLists.sizeHint().height()
        return 27 + headerHeight + contentHeight + 8


    def html(self):
        # Heading from window title ("Photos: <filter details>")
        title = self.windowTitle()
        if ': ' in title:
            type_part, filter_part = title.split(': ', 1)
            heading = '<h1>' + type_part + '</h1><h2>' + filter_part + '</h2>'
        else:
            heading = '<h1>' + title + '</h1>'

        html = """<!DOCTYPE html>
<html><head></head>
<style>
* { font-family: "Times New Roman", Times, serif; }
h1 { font-size: 16pt; margin-bottom: 2px; }
h2 { font-size: 11pt; font-weight: normal; margin-top: 0; margin-bottom: 8px; }
table { width: 100%; border-collapse: collapse; }
td { width: 50%; vertical-align: top; padding: 6px; text-align: center; }
.caption { font-size: 8pt; margin-top: 4px; text-align: left; }
</style>
<body>
"""
        html += heading

        # Build one cell per photo with an embedded base64 image and caption.
        cells = []
        for p, s in self.photoList:
            if p["fileName"] in self.pixmapCache:
                pixmap = self.pixmapCache[p["fileName"]]
            else:
                pixmap = QPixmap(p["fileName"])

            if pixmap.isNull():
                self._missingPhotoSpecies.add(s["commonName"])
                continue

            pixmap = pixmap.scaled(540, 400, Qt.KeepAspectRatio, Qt.SmoothTransformation)

            byte_array = QByteArray()
            buf = QBuffer(byte_array)
            buf.open(QIODevice.OpenModeFlag.WriteOnly)
            pixmap.save(buf, "PNG")
            encoded = base64.b64encode(bytes(byte_array)).decode('ascii')
            img_tag = '<img src="data:image/png;base64,' + encoded + '" width="270">'

            try:
                weekday = datetime.datetime(
                    int(s["date"][0:4]), int(s["date"][5:7]), int(s["date"][8:10])
                ).strftime("%A")
            except Exception:
                weekday = ""

            caption = (
                '<b>' + fullSpeciesName(s) + '</b><br>'
                '<i>' + s["scientificName"] + '</i><br>'
                + s["location"] + '<br>'
                + weekday + ', ' + s["date"]
            )

            cells.append('<td>' + img_tag + '<div class="caption">' + caption + '</div></td>')

        # Lay out 6 photos per page: 2 columns × 3 rows.
        for i in range(0, len(cells), 6):
            page_cells = cells[i:i+6]
            if len(page_cells) % 2 != 0:
                page_cells.append('<td></td>')
            html += '<table>'
            for j in range(0, len(page_cells), 2):
                html += '<tr>' + page_cells[j] + page_cells[j + 1] + '</tr>'
            html += '</table>'
            if i + 6 < len(cells):
                html += '<div style="page-break-after: always;"></div>'

        html += '</body></html>'
        return html


    def FillPhotos(self, filter, photoTest=None, titleText=None):
        """Fill the browser with every photo matching `filter`.

        photoTest is an optional extra per-photo predicate, photoTest(p, s) ->
        bool, applied on top of the Media Filter.  It exists for selections the
        Media Filter cannot express — "photos with no ISO recorded", say, which
        is a missing value rather than a range — so Catalog Health can show the
        files behind one of its counts.  titleText then names that selection in
        the window title in place of the generic "Photos".
        """

        self.scaleMe()
        self.resizeMe()
        self._missingPhotoSpecies = set()

        # save the filter settings passed to this routine to the form for future use
        self.filter = filter
        self._singleMode = False

        # Arm the time-based reveal gate, then prime the overlay.  It only becomes
        # visible if the whole operation runs longer than the threshold, so small
        # photo sets (instant on any machine) never flash a progress bar.
        overlay = self.mdiParent.progressOverlay
        overlay.armGate(1000)
        overlay.showForPhotos()
        QApplication.processEvents()

        # Phase 1 — query the catalog with a genuinely progressing bar so a large
        # unfiltered query no longer looks hung behind a static "Preparing" message.
        _dbShown = {"done": False}
        def _dbProgress(done, total):
            if not _dbShown["done"]:
                overlay.showDeterminate("Reading catalog…", total)
                _dbShown["done"] = True
            overlay.setProgress(done)
            QApplication.processEvents()

        photoSightings = self.mdiParent.db.GetSightingsWithPhotos(
            filter, progress_callback=_dbProgress)

        if len(photoSightings) == 0:
            overlay.hide()
            return False

        # Phase 2 — single pass over the matched photos: count species/photos for
        # the header AND build photoList (previously two passes over every photo).
        species = set()
        photoCount = 0
        self.photoList = []
        for i, s in enumerate(photoSightings):
            for p in s["photos"]:
                if self.mdiParent.db.TestIndividualPhoto(p, filter):
                    if photoTest is not None and not photoTest(p, s):
                        continue
                    photoCount += 1
                    species.add(s["commonName"])
                    self.photoList.append([p, s])
            if self._abort:
                overlay.hide()
                return False
            if i % 200 == 0:
                QApplication.processEvents()

        # An extra predicate can empty a set the Media Filter alone would have
        # filled, so bail out the same way an empty query does rather than
        # building an empty window.
        if photoCount == 0:
            overlay.hide()
            return False

        self.lblSpecies.setText("Species: " + str(len(species)) + ". Photos: " + str(photoCount))
        self.mdiParent.SetChildDetailsLabels(self, filter)
        self.setWindowTitle(filter.buildWindowTitle(
            titleText or "Photos", self.mdiParent.db,
            count=photoCount, countUnit="Photos"))

        # Sort and populate the grid (shows its own "Preparing photos…" progress)
        self._buildRows()

        icon = QIcon()
        icon.addPixmap(QPixmap(":/icon_camera_white.png"), QIcon.Normal, QIcon.Off)
        self.setWindowIcon(icon)

        # don't show if we don't have any photos to show
        if len(self.photoList) == 0:
            self.mdiParent.progressOverlay.hide()
            self.close()

        # fit the window to its content if only a few photos are showing
        if 0 < len(self.photoList) <= self.FIT_TO_CONTENT_MAX:
            self.scaleMe()

        # tell MainWindow that we succeeded filling the list
        return(True)

    def FillSinglePhoto(self, photoData, sightingData):
        """Show exactly one known photo, bypassing the normal filter-driven
        query — used when launched from a Find Results hit on that photo's
        Notes, where only the specific matched file (not its whole checklist)
        should be shown."""
        self.scaleMe()
        self.resizeMe()
        self._missingPhotoSpecies = set()

        filter = code_Filter.Filter()
        filter.setSpeciesName(sightingData["commonName"])
        filter.setLocationName(sightingData["location"])
        filter.setLocationType("Location")
        filter.setStartDate(sightingData["date"])
        filter.setEndDate(sightingData["date"])
        self.filter = filter
        self._singleMode = True

        self.photoList = [[photoData, sightingData]]

        self.lblSpecies.setText("Species: 1. Photos: 1")
        self.mdiParent.SetChildDetailsLabels(self, filter)
        self.setWindowTitle(filter.buildWindowTitle("Photos", self.mdiParent.db, count=1, countUnit="Photos"))

        self._buildRows()

        icon = QIcon()
        icon.addPixmap(QPixmap(":/icon_camera_white.png"), QIcon.Normal, QIcon.Off)
        self.setWindowIcon(icon)

        self.scaleMe()   # smaller window layout for a single photo, as FillPhotos does

        return(True)


    def _sortKeyChanged(self):
        """A sort key was picked: reset the direction to that key's natural
        reading — Rating means best first, everything else reads ascending —
        then sort once.  The direction radios' signals are blocked while they
        are set so they don't kick off a second, identical sort."""
        wanted = (self.rdoSortDescending if self.rdoSortRating.isChecked()
                  else self.rdoSortAscending)
        if not wanted.isChecked():
            self.rdoSortAscending.blockSignals(True)
            self.rdoSortDescending.blockSignals(True)
            wanted.setChecked(True)
            self.rdoSortAscending.blockSignals(False)
            self.rdoSortDescending.blockSignals(False)
        self.SortAndDisplayPhotos()

    def _captureDateTime(self, i):
        """The photo's own capture datetime as "YYYY-MM-DD HH:MM" — what the
        caption shows, not the checklist's start time, which every photo on a
        checklist would share, losing their within-checklist order.  Normalised
        so EXIF-derived and checklist-fallback keys compare cleanly."""
        p, s = self.photoList[i]
        dt = p.get("exifDatetime") or ""
        if len(dt) >= 16:
            # keep the seconds when EXIF has them, so a burst taken within one
            # minute still sorts in shooting order
            return dt[0:4] + "-" + dt[5:7] + "-" + dt[8:10] + " " + dt[11:19]
        return s.get("date", "") + " " + s.get("time", "")

    def _sortPhotoList(self):
        """Sort photoList by the checked radio, in the checked direction;
        returns the permutation (new position -> old index) so row widgets and
        bookkeeping can follow the data.

        Every key is written to sort ascending and reversed by the shared
        `reverse` flag — including Rating, which used to hardcode best-first and
        now gets it from the Descending default _sortKeyChanged applies.  Note
        sorted() is stable, so reversing keeps tied items in their original
        relative order rather than flipping them too."""
        order = self._sortOrder()
        self.photoList = [self.photoList[i] for i in order]
        return order

    def _sortOrder(self):
        """The permutation _sortPhotoList applies, without applying it."""
        idx = range(len(self.photoList))
        reverse = self.rdoSortDescending.isChecked()
        # Alphabetical and Taxonomy group each species' photos together; within
        # a species they fall in capture-time order (shared with the direction).
        if self.rdoSortSpecies.isChecked():
            order = sorted(idx, key=lambda i: (self.photoList[i][1]["commonName"],
                                               self._captureDateTime(i)),
                           reverse=reverse)
        elif self.rdoSortDate.isChecked():
            order = sorted(idx, key=self._captureDateTime, reverse=reverse)
        elif self.rdoSortSeasonal.isChecked():
            # Day of year, ignoring which year: every January photo together,
            # then February, and so on.  seasonalKey returns "MM-DD-YYYY", so
            # photos sharing a day fall into year order, and the full datetime
            # breaks the remaining ties into time-of-day order.
            def _seasonal(i):
                dt = self._captureDateTime(i)
                return (code_SeasonalSort.seasonalKey(dt), dt)
            order = sorted(idx, key=_seasonal, reverse=reverse)
        elif self.rdoSortRating.isChecked():
            def _rating(i):
                try:
                    return float(self.photoList[i][0]["rating"] or 0)
                except (ValueError, TypeError):
                    return 0.0
            # Within a rating: taxonomic order, then capture time, both
            # ascending whichever way the ratings run.  Sort by those first,
            # then stably by rating (sorted keeps ties in place even with
            # reverse=True).
            byTaxon = sorted(idx, key=lambda i: (float(self.photoList[i][1]["taxonomicOrder"]),
                                                 self.photoList[i][1]["commonName"],
                                                 self._captureDateTime(i)))
            order = sorted(byTaxon, key=_rating, reverse=reverse)
        elif self.rdoSortTaxonomy.isChecked():
            order = sorted(idx, key=lambda i: (float(self.photoList[i][1]["taxonomicOrder"]),
                                               self.photoList[i][1]["commonName"],
                                               self._captureDateTime(i)),
                           reverse=reverse)
        else:
            order = list(idx)
        return order

    def SortAndDisplayPhotos(self):
        """Radio-button sort: reorder the EXISTING row widgets in place.

        Every row already holds its data and thumbnail, so a sort is just a
        permutation — no rebuild, no thumbnail reloads, no overlay.  Refused
        while the initial load is running (in-flight worker results are
        addressed to the old row numbers); falls back to a full build if the
        rows don't exist yet."""
        if not self.photoList:
            return
        if self._sorting or self._building or self.threadsRemaining > 0:
            return
        if not self._rowWidgets:
            self._buildRows()
            return
        self._sorting = True

        order = self._sortPhotoList()

        # Detach every row item from the layout (the widgets survive), then
        # re-insert them in the new order and remap the row-indexed
        # bookkeeping.  The click handlers carry baked-in row numbers, so
        # they are rebound to the rows' new positions.
        while self.rowsLayout.count():
            self.rowsLayout.takeAt(0)
        newButtons, newRows = {}, {}
        for new_row, old_row in enumerate(order):
            w = self._rowWidgets.get(old_row)
            if w is None:
                continue
            self.rowsLayout.addWidget(w)
            newRows[new_row] = w
            btn = self._photoButtons.get(old_row)
            if btn is not None:
                btn.mousePressEvent = partial(self._photoClicked, new_row)
                newButtons[new_row] = btn
        self._rowWidgets = newRows
        self._photoButtons = newButtons
        self.scrollArea.verticalScrollBar().setValue(0)
        self._sorting = False

    # ── Layout hooks (overridden by PhotosGrid) ───────────────────────────────

    def _beginLayout(self):
        """Drop the previous fill's widgets before a rebuild."""
        for i in reversed(range(self.rowsLayout.count())):
            w = self.rowsLayout.itemAt(i).widget()
            if w:
                w.setParent(None)

    def _addCell(self, row, p, s):
        """Build the widgets for one photo and place them.

        Must register the thumbnail QLabel as self._photoButtons[row] — that is
        what the worker drain fills — and its container as self._rowWidgets[row].
        """
        buttonPhoto = QLabel()
        buttonPhoto.setFixedWidth(self.CELL_SIZE.width())
        buttonPhoto.setMinimumHeight(self.CELL_SIZE.height())
        buttonPhoto.setAlignment(Qt.AlignCenter)
        buttonPhoto.setCursor(Qt.PointingHandCursor)
        buttonPhoto.mousePressEvent = partial(self._photoClicked, row)

        labelCaption = QLabel()
        labelCaption.setTextFormat(Qt.RichText)
        labelCaption.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        labelCaption.setText(self._cardCaption(p, s))
        labelCaption.setObjectName("mediaCaption")

        # One container widget per row in a QVBoxLayout (avoids the grid's
        # ~524k-px height cap that squashed rows past ~1,600 photos).
        # The row carries the shared media-card background; children are
        # transparent over it.
        rowWidget = QWidget()
        rowWidget.setObjectName("mediaCard")
        rowWidget.setAttribute(Qt.WA_StyledBackground, True)
        rowWidget.setMinimumHeight(self.CELL_SIZE.height())
        rowLayout = QHBoxLayout(rowWidget)
        rowLayout.setContentsMargins(6, 6, 6, 6)   # inset content off the rounded corners
        rowLayout.setSpacing(2)
        rowLayout.addWidget(buttonPhoto)
        rowLayout.addWidget(labelCaption, 1)   # caption absorbs the extra width
        rowWidget.mediaCaption = (labelCaption, p, s)   # see refreshMedia

        self.rowsLayout.addWidget(rowWidget)
        self._photoButtons[row] = buttonPhoto
        self._rowWidgets[row] = rowWidget

    def _cardCaption(self, p, s):
        return ("<br><br>"
                '<span style="font-size: 1.1em; font-weight: bold;">' + fullSpeciesName(s) + "</span><br>"
                "<i>" + s["scientificName"] + "</i><br><br>" +
                s["location"] + "<br>" +
                self.captureDateLine(p, s) + "<br><br>" +
                "Rating: " + p["rating"])

    def _endLayout(self):
        """Called once every cell has been added (grid flushes its last row)."""
        pass

    # ── Live rating updates ───────────────────────────────────────────────────

    def refreshMedia(self):
        """MainWindow.notifyMediaChanged calls this after any catalog change,
        including a rating set in an Enlargement opened from this window.  The
        Enlargement edits the same record dicts this window holds, so the new
        rating is already in photoList; show it in each card's text and, when
        sorted by Rating, move the card to its new place.  The scroll position
        is kept, so the rating session carries on where it was."""
        if not self.photoList:
            return
        if self._sorting or self._building or self.threadsRemaining > 0:
            # in-flight loads address cells by their old row numbers
            QTimer.singleShot(300, self.refreshMedia)
            return
        for row, w in self._rowWidgets.items():
            self._refreshCellText(w)
        if not self.rdoSortRating.isChecked():
            return
        if self._sortOrder() == list(range(len(self.photoList))):
            return   # already in rating order: leave playback and layout alone
        bar = self.scrollArea.verticalScrollBar()
        pos = bar.value()
        self.SortAndDisplayPhotos()
        bar.setValue(pos)
        QTimer.singleShot(0, lambda: bar.setValue(pos))   # after any reflow

    def _refreshCellText(self, w):
        """Re-render a card's caption from its record (see _addCell)."""
        ref = getattr(w, "mediaCaption", None)
        if ref is not None:
            label, record, s = ref
            label.setText(self._cardCaption(record, s))


    @staticmethod
    def captureDate(p, s):
        """"YYYY-MM-DD" for a photo — its own EXIF capture date when the
        catalog has one, else the checklist's.  The date half of
        captureDateLine, for callers with no room for a weekday and a time."""
        exif_dt = p.get("exifDatetime")
        if exif_dt and len(exif_dt) >= 10:
            return exif_dt[0:4] + "-" + exif_dt[5:7] + "-" + exif_dt[8:10]
        return s.get("date", "")

    @staticmethod
    def captureDateLine(p, s):
        """"Weekday, YYYY-MM-DD HH:MM" for a photo — its own EXIF capture time
        when the catalog has one, else the checklist's date/time."""
        exif_dt = p.get("exifDatetime")
        if exif_dt and len(exif_dt) >= 10:
            dispDate = exif_dt[0:4] + "-" + exif_dt[5:7] + "-" + exif_dt[8:10]
            dispTime = exif_dt[11:16] if len(exif_dt) >= 16 else ""
        else:
            dispDate, dispTime = s.get("date", ""), s.get("time", "")
        try:
            weekday = datetime.datetime(
                int(dispDate[0:4]), int(dispDate[5:7]), int(dispDate[8:10])
            ).strftime("%A")
        except Exception:
            weekday = ""
        line = dispDate + ((" " + dispTime) if dispTime else "")
        return (weekday + ", " + line) if weekday else line

    def _buildRows(self):
        """Full grid build (initial fill): sort, then create every row and
        stream the thumbnails in from the worker pool."""
        if not self.photoList:
            return

        # guard against re-entrant calls while threads are still running
        if self._sorting:
            return
        self._sorting = True

        QApplication.processEvents()

        self._sortPhotoList()

        # clear the existing rows (subclasses clear their own containers too)
        self._beginLayout()

        # create placeholder rows for every photo immediately so the layout is
        # fully established before any thumbnails arrive from threads
        self._photoButtons = {}
        self._rowWidgets = {}

        # Start the worker pool and the result drain BEFORE building the grid, so
        # thumbnails decode in parallel and pop into their cells as the grid is
        # built — rather than the grid appearing empty and filling all at once at
        # the end.  Workers block on the queue and exit on a None sentinel.
        overlay = self.mdiParent.progressOverlay
        overlay.armGate(1000, force=False)   # arm for direct re-sorts; keep FillPhotos' clock otherwise
        overlay.showDeterminate("Loading photos…", len(self.photoList))

        self._loadedCount = 0
        self._totalUncached = 0
        self._building = True
        nThreads = min(self.threadCount, max(1, len(self.photoList)))
        self.threadsRemaining = nThreads
        for i in range(nThreads):
            self.threads[i].start()
        self._drainTimer.start(50)

        for row, (p, s) in enumerate(self.photoList):

            if row % 50 == 0:
                overlay.setProgress(row)
                QApplication.processEvents()   # lay out new cells + let the drain fill them

            self._addCell(row, p, s)

            # Queue uncached thumbnails for the (already-running) workers as each
            # row is created, so decoding overlaps grid construction.
            if p["fileName"] not in self.pixmapCache:
                self._totalUncached += 1
                self.workQueue.put((row, p["fileName"], self.THUMB_KIND))

        self._endLayout()

        # Grid built: sentinel the workers so each exits once it drains the queue.
        # Keep _building True through the rest of this method: the drain fires
        # during the processEvents below and should keep filling cells, but must
        # NOT update the overlay text or declare completion until we've handed it
        # the loading tail — otherwise a fast drain could finish and hide the
        # overlay, which we'd then re-show in a stuck state.
        for _ in range(nThreads):
            self.workQueue.put(None)

        # Apply any cached thumbnails not yet shown.  Scale to the fixed
        # display size, NOT btn.size(): the window is hidden and unlaid-out
        # during the build, so cell geometry is not valid yet.
        for row, (p, s) in enumerate(self.photoList):
            if p["fileName"] in self.pixmapCache:
                btn = self._photoButtons.get(row)
                if btn:
                    cur = btn.pixmap()
                    if cur is None or cur.isNull():   # skip cells the drain already filled
                        pm = self.pixmapCache[p["fileName"]]
                        if not pm.isNull():
                            btn.setPixmap(pm.scaled(
                                self.CELL_SIZE,
                                Qt.KeepAspectRatio, Qt.SmoothTransformation))

        self.scrollArea.verticalScrollBar().setValue(0)

        if self._totalUncached > 0:
            # Loading tail: switch the bar to "Loading photos" for whatever the
            # workers haven't caught up on yet (mainly the cold-cache case).
            overlay.startLoading(self._totalUncached)
            overlay.setPhotoValue(self._loadedCount)

        # Hand the overlay to the drain timer; it now owns the "Loading photos"
        # tail and will finish (hide + reset) once the workers have all exited.
        self._building = False


    def _drainResultQueue(self):
        """Called by QTimer every 50 ms. Drains all results the worker threads
        have produced since the last tick, then updates the status label.
        Because worker threads put results into a plain Python queue instead of
        emitting Qt signals, the event loop is idle between ticks and the Cocoa
        display system can flush the screen normally."""

        prevCount = self._loadedCount

        while True:
            try:
                row, photoFile, qimage = self.resultQueue.get_nowait()
            except queue.Empty:
                break

            if self._abort:
                continue

            pm = QPixmap.fromImage(qimage)
            if pm.isNull():
                try:
                    self._missingPhotoSpecies.add(self.photoList[row][1]["commonName"])
                except (IndexError, KeyError):
                    pass
                btn = self._photoButtons.get(row)
                if btn:
                    btn.setText(
                        f"File not found:\n{os.path.basename(photoFile)}")
                    # note: btn is a QLabel; the card provides the background
                    btn.setStyleSheet(
                        f"QLabel {{ color: #e2e4ec; font-size: {ybPoints(10):g}pt; }}")
            else:
                self.pixmapCache[photoFile] = pm
                btn = self._photoButtons.get(row)
                if btn:
                    btn.setPixmap(pm.scaled(
                        self.CELL_SIZE,
                        Qt.KeepAspectRatio, Qt.SmoothTransformation))

            self._loadedCount += 1

        # Update the "Loading photos" bar — but only after the build loop has
        # released the overlay (during the build it shows "Preparing grid").
        if (not self._abort and not self._building
                and self._loadedCount > prevCount):
            self.mdiParent.progressOverlay.setPhotoValue(self._loadedCount)

        # Finish once the build is done, all workers have exited, and the queue
        # is fully drained.
        if (not self._building and self.threadsRemaining == 0
                and self.resultQueue.empty()):
            self._drainTimer.stop()
            self._finishLoading()


    def thumbnailThreadFinished(self):

        if self._abort:
            return

        self.threadsRemaining -= 1


    def _finishLoading(self):

        self.mdiParent.progressOverlay.hide()
        self.scrollArea.verticalScrollBar().setValue(0)
        self._sorting = False
        self.contentReady.emit()

        if self._missingPhotoSpecies:
            n = len(self._missingPhotoSpecies)
            if n <= 5:
                species_list = "\n".join(
                    f"  \u2022 {name}" for name in sorted(self._missingPhotoSpecies))
                detail = f"Photos could not be found for:\n\n{species_list}"
            else:
                detail = "Photos could not be found for more than 5 species."
            QMessageBox.warning(
                self.mdiParent,
                "Missing Photos",
                f"{detail}\n\n"
                "These files may have been moved or deleted outside of Yearbirder.",
                QMessageBox.StandardButton.Ok,
            )


    def _photoClicked(self, row, event):
        self.showEnlargement(row)


    def handlePhotoDeletion(self, filename):
        self.pixmapCache.pop(filename, None)

        idx = next((i for i, (p, s) in enumerate(self.photoList) if p["fileName"] == filename), None)
        if idx is None:
            return

        rw = self._rowWidgets.get(idx)
        if rw:
            rw.setParent(None)

        self.photoList.pop(idx)

        if not self.photoList:
            self.close()
            return

        # Re-index the remaining rows (keys shift down past the deleted one).
        new_buttons = {}
        new_rows = {}
        for old_row in sorted(self._photoButtons.keys()):
            if old_row == idx:
                continue
            new_row = old_row if old_row < idx else old_row - 1
            btn = self._photoButtons[old_row]
            if new_row != old_row:
                btn.mousePressEvent = partial(self._photoClicked, new_row)
            new_buttons[new_row] = btn
            if old_row in self._rowWidgets:
                new_rows[new_row] = self._rowWidgets[old_row]
        self._photoButtons = new_buttons
        self._rowWidgets = new_rows

        self._refreshCounts()


    def _refreshCounts(self):
        """Re-derive the header line and window title from photoList.  Rows
        removed in place (handlePhotoDeletion) never re-run FillPhotos, which is
        what normally sets these — without this the counts keep reporting the
        photos that were removed."""
        species = {s["commonName"] for (_, s) in self.photoList}
        self.lblSpecies.setText(
            "Species: " + str(len(species)) + ". Photos: " + str(len(self.photoList)))
        if self.filter:
            self.setWindowTitle(self.filter.buildWindowTitle(
                "Photos", self.mdiParent.db,
                count=len(self.photoList), countUnit="Photos"))


    def showEnlargement(self, row):

        sub = code_Enlargement.Enlargement()

        # save the MDI window as the parent for future use in the child
        sub.mdiParent = self
        sub.photoList = list(self.photoList)
        sub.currentIndex = row

        # add and position the child to our MDI area
        self.mdiParent.mdiArea.addSubWindow(sub)
        willMaximize = self.mdiParent.PositionChildWindow(sub, self.mdiParent)

        # Fill BEFORE showing so the window's first paint has content: on Windows
        # show() paints synchronously, so showing an empty child first flashes a
        # white subwindow for one frame.  And when spawned from a maximized
        # parent, skip show() entirely — PositionChildWindow's deferred
        # showMaximized is the first appearance (avoids a small-size flash).
        sub.fillEnlargement()
        if not willMaximize:
            sub.show()


    def launchSlideshow(self):
        import code_Slideshow
        dlg = code_Slideshow.SlideshowDialog(self.mdiParent)
        if dlg.exec() != code_Slideshow.QDialog.DialogCode.Accepted:
            return
        photoList = code_Slideshow.buildPhotoList(
            self.mdiParent.db, self.filter, dlg.sortOrder()
        )
        if not photoList:
            QMessageBox.information(self.mdiParent, "No Results",
                                    "No photos found for the current filter.")
            return
        self.mdiParent._slideshow = code_Slideshow.SlideshowWindow(
            photoList, dlg.secondsPerPhoto(), dlg.showTitleBar()
        )
        self.mdiParent._slideshow.show()
