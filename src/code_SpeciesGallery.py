import base64
import datetime
import os
import queue
import copy
from functools import partial

from PySide6.QtGui import (
    QPixmap,
    QIcon,
    QImageReader,
)
from PySide6.QtCore import (
    Signal,   # used by _ThumbnailThread.sigFinished
    QByteArray,
    QBuffer,
    QIODevice,
    QSize,
    Qt,
    QThread,
    QTimer,
)
from PySide6.QtWidgets import (
    QMdiSubWindow,
    QLabel,
    QFrame,
    QVBoxLayout,
    QApplication,
    QMessageBox,
)

import form_SpeciesGallery
import code_MediaRefresh
import code_DataBase

# Thumbnail dimensions for gallery cells
THUMB_W = 200
THUMB_H = 150
CELL_SPACING = 6


class _ThumbnailThread(QThread):
    sigFinished = Signal()

    def __init__(self):
        super().__init__()
        self.workQueue = None
        self.resultQueue = None

    def __del__(self):
        try:
            self.wait()
        except RuntimeError:
            pass

    def run(self):
        while True:
            try:
                idx, photoFile = self.workQueue.get_nowait()
            except queue.Empty:
                break
            reader = QImageReader(photoFile)
            reader.setAutoTransform(True)
            imgSize = reader.size()
            if imgSize.isValid():
                imgSize.scale(QSize(THUMB_W, THUMB_H), Qt.KeepAspectRatio)
                reader.setScaledSize(imgSize)
            qimage = reader.read()
            self.resultQueue.put((idx, photoFile, qimage))
            self.workQueue.task_done()
        self.sigFinished.emit()


class SpeciesGallery(QMdiSubWindow, form_SpeciesGallery.Ui_frmSpeciesGallery):

    def __init__(self):
        super().__init__()
        self.setupUi(self)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.mdiParent = None
        self.filter = None

        # list of (photo_dict, sighting_dict), one per species, taxonomic order
        self._galleryItems = []
        # list of (imgLabel, nameLabel, frame) parallel to _galleryItems
        self._cells = []
        self._pixmapCache = {}
        self._numCols = 4
        self._abort = False
        self.threadsRemaining = 0

        self.threadCount = min(os.cpu_count() or 4, 8)
        self.workQueue = queue.Queue()
        self.resultQueue = queue.Queue()
        self.threads = []
        for _ in range(self.threadCount):
            t = _ThumbnailThread()
            t.workQueue = self.workQueue
            t.resultQueue = self.resultQueue
            t.sigFinished.connect(self._threadFinished)
            self.threads.append(t)

        self._drainTimer = QTimer(self)
        self._drainTimer.timeout.connect(self._drainResultQueue)

        self.buttonSlideshow.clicked.connect(self.launchSlideshow)
        self.buttonShowAll.clicked.connect(self.showAllPhotos)

    # ------------------------------------------------------------------
    # Qt event overrides
    # ------------------------------------------------------------------

    def closeEvent(self, event):
        self._abort = True
        self._drainTimer.stop()
        while not self.workQueue.empty():
            try:
                self.workQueue.get_nowait()
                self.workQueue.task_done()
            except queue.Empty:
                break
        while not self.resultQueue.empty():
            try:
                self.resultQueue.get_nowait()
            except queue.Empty:
                break
        super().closeEvent(event)

    def _layoutHeader(self):
        """Fit the header to its labels (one to three lines plus the count)
        and put the scroll area under it."""
        header_h = max(self.headerFrame.sizeHint().height(), 50) + 10
        self.headerFrame.setGeometry(5, 27, self.width() - 10, header_h)
        self.scrollArea.setGeometry(5, 27 + header_h, self.width() - 10,
                                    self.height() - 35 - header_h)

    def resizeEvent(self, event):
        self._layoutHeader()
        # Defer reflow until the next event-loop iteration so Qt has finished
        # the layout pass and the viewport reports its final size.
        QTimer.singleShot(0, self._onResize)
        return super().resizeEvent(event)

    # ------------------------------------------------------------------
    # Layout helpers
    # ------------------------------------------------------------------

    def _calcCols(self):
        """Number of columns that fit in the scroll-area viewport.

        Called only from _onResize which is deferred via singleShot(0), so
        Qt has completed the layout pass and the viewport width is reliable.
        """
        available = self.scrollArea.viewport().width() - 4  # small buffer
        return max(1, available // (THUMB_W + CELL_SPACING))

    def _onResize(self):
        if self._abort:
            return
        newCols = self._calcCols()
        if newCols != self._numCols and self._cells:
            self._numCols = newCols
            self._reflowGrid()

    def _reflowGrid(self):
        """Re-place existing cell widgets under the new column count without
        re-loading any thumbnails."""
        for _, _, frame in self._cells:
            self.gridPhotos.removeWidget(frame)
        for i, (_, _, frame) in enumerate(self._cells):
            row, col = divmod(i, self._numCols)
            self.gridPhotos.addWidget(frame, row, col)

    # ------------------------------------------------------------------
    # Print / PDF support
    # ------------------------------------------------------------------

    def html(self):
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

        cells = []
        for p, s in self._galleryItems:
            pixmap = QPixmap(p["fileName"])
            if pixmap.isNull():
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
                '<b>' + s["commonName"] + '</b><br>'
                '<i>' + s["scientificName"] + '</i><br>'
                + s["location"] + '<br>'
                + weekday + ', ' + s["date"]
            )

            cells.append('<td>' + img_tag + '<div class="caption">' + caption + '</div></td>')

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

    # ------------------------------------------------------------------
    # Main fill entry point
    # ------------------------------------------------------------------

    @code_MediaRefresh.media_report(is_content=True)   # rebuild on media changes
    def FillGallery(self, filter):
        self.filter = filter
        db = self.mdiParent.db

        sightings = db.GetSightingsWithPhotos(filter)
        if not sightings:
            return False

        # Build species -> (rating, photo_dict, sighting_dict, taxonomic_order)
        best = {}
        for s in sightings:
            taxo = float(s.get("taxonomicOrder", 0))
            name = s["commonName"]
            for p in s["photos"]:
                if db.TestIndividualPhoto(p, filter):
                    try:
                        rating = float(p["rating"]) if p["rating"] else 0.0
                    except (ValueError, TypeError):
                        rating = 0.0
                    if name not in best or rating > best[name][0]:
                        best[name] = (rating, p, s, taxo)

        if not best:
            return False

        # Sort by taxonomic order, then common name as tiebreaker
        self._galleryItems = [
            (entry[1], entry[2])
            for entry in sorted(best.values(), key=lambda x: (x[3], x[2]["commonName"]))
        ]

        # Count full species the way every species total does (Date Totals
        # etc.); slash, spuh and hybrid tiles still show, but are reported
        # separately so the two windows agree.
        speciesCount = sum(1 for name in best if code_DataBase.isFullSpecies(name))
        otherCount   = len(best) - speciesCount
        self.mdiParent.SetChildDetailsLabels(self, filter)
        self.styleHeader(self.mdiParent.fontSize)
        self._layoutHeader()   # a refresh at the same size gets no resizeEvent
        countText = f"{speciesCount:,} species with photos"
        if otherCount:
            countText += f", plus {otherCount:,} other {'taxon' if otherCount == 1 else 'taxa'}"
        self.lblCount.setText(countText)
        self.setWindowTitle(
            filter.buildWindowTitle("Species Gallery", db, count=speciesCount, countUnit="Species"))

        icon = QIcon()
        icon.addPixmap(QPixmap(":/icon_camera_white.png"), QIcon.Normal, QIcon.Off)
        self.setWindowIcon(icon)

        # Resize the subwindow to fit 4 columns with room to breathe
        self.resize(860, 700)
        QApplication.processEvents()

        self._numCols = self._calcCols()
        self._stopLoading()
        self._buildCells()
        self._fillGrid()
        self._startLoading()
        return True

    # ------------------------------------------------------------------
    # Cell construction and grid layout
    # ------------------------------------------------------------------

    def _buildCells(self):
        """Create a placeholder cell frame for every gallery item."""
        # Discard the previous fill's cells first.  _fillGrid only removes the
        # widgets it is about to add, so leftovers would stay parented to the
        # grid and keep showing species that are no longer in the gallery — and
        # their click handlers hold indexes into the old item list.  FillGallery
        # runs again on every media change (see code_MediaRefresh), so this is
        # the normal path, not an edge case.
        for _, _, frame in self._cells:
            self.gridPhotos.removeWidget(frame)
            frame.hide()          # removeWidget leaves it parented and visible
            frame.setParent(None)
            frame.deleteLater()
        self._cells = []
        for idx, (p, s) in enumerate(self._galleryItems):
            frame = QFrame()
            frame.setFixedSize(THUMB_W, THUMB_H + 36)
            frame.setStyleSheet(
                "QFrame { background: #2a2b35; border-radius: 4px; }"
                "QFrame:hover { background: #363848; }"
            )
            frame.setCursor(Qt.PointingHandCursor)
            frame.mousePressEvent = partial(self._cellClicked, idx)

            vlay = QVBoxLayout(frame)
            vlay.setContentsMargins(0, 0, 0, 4)
            vlay.setSpacing(2)

            imgLbl = QLabel()
            imgLbl.setFixedSize(THUMB_W, THUMB_H)
            imgLbl.setAlignment(Qt.AlignCenter)
            imgLbl.setStyleSheet("background: transparent; border-radius: 4px 4px 0 0;")
            vlay.addWidget(imgLbl)

            nameLbl = QLabel(s["commonName"])
            nameLbl.setFixedWidth(THUMB_W)
            nameLbl.setWordWrap(True)
            nameLbl.setAlignment(Qt.AlignCenter)
            nameLbl.setStyleSheet(
                "color: #c8ccdf; font-size: 10px; background: transparent; padding: 0 2px;"
            )
            vlay.addWidget(nameLbl)

            self._cells.append((imgLbl, nameLbl, frame))

            # Apply any already-cached pixmap immediately
            photoFile = p["fileName"]
            if photoFile in self._pixmapCache:
                pm = self._pixmapCache[photoFile]
                imgLbl.setPixmap(pm.scaled(imgLbl.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _fillGrid(self):
        """Place all cell frames into the grid layout."""
        for _, _, frame in self._cells:
            self.gridPhotos.removeWidget(frame)
        for i, (_, _, frame) in enumerate(self._cells):
            row, col = divmod(i, self._numCols)
            self.gridPhotos.addWidget(frame, row, col)
        QApplication.processEvents()

    # ------------------------------------------------------------------
    # Thumbnail loading
    # ------------------------------------------------------------------

    def _stopLoading(self):
        """Quiesce the loader threads before a re-fill.  Results are addressed by
        cell index, so a thumbnail still in flight from the previous fill would
        land on whichever species now occupies that index.  Emptying the work
        queue first bounds the wait to the one image each thread already holds."""
        self._drainTimer.stop()
        while not self.workQueue.empty():
            try:
                self.workQueue.get_nowait()
                self.workQueue.task_done()
            except queue.Empty:
                break
        for t in self.threads:
            if t.isRunning():
                t.wait(3000)
        while not self.resultQueue.empty():
            try:
                self.resultQueue.get_nowait()
            except queue.Empty:
                break
        self.threadsRemaining = 0

    def _startLoading(self):
        uncached = [
            (idx, p["fileName"])
            for idx, (p, _) in enumerate(self._galleryItems)
            if p["fileName"] not in self._pixmapCache
        ]
        if not uncached:
            return

        for item in uncached:
            self.workQueue.put(item)

        threadsToStart = min(self.threadCount, len(uncached))
        self.threadsRemaining = threadsToStart
        for i in range(threadsToStart):
            self.threads[i].start()
        self._drainTimer.start(50)

    def _drainResultQueue(self):
        while True:
            try:
                idx, photoFile, qimage = self.resultQueue.get_nowait()
            except queue.Empty:
                break

            if self._abort:
                continue

            pm = QPixmap.fromImage(qimage)
            self._pixmapCache[photoFile] = pm

            if idx < len(self._cells):
                imgLbl = self._cells[idx][0]
                imgLbl.setPixmap(
                    pm.scaled(imgLbl.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

        # <= 0, not == 0: a sigFinished queued by a thread _stopLoading waited on
        # is still delivered after the counter has been reset for the new fill,
        # so it can go negative.  isRunning() is what actually decides.
        if (self.threadsRemaining <= 0
                and not any(t.isRunning() for t in self.threads)
                and self.resultQueue.empty()):
            self._drainTimer.stop()

    def _threadFinished(self):
        if not self._abort:
            self.threadsRemaining -= 1

    # ------------------------------------------------------------------
    # Click handler — opens Photos window filtered to the clicked species
    # ------------------------------------------------------------------

    def _cellClicked(self, idx, event):
        if idx >= len(self._galleryItems):
            return
        p, s = self._galleryItems[idx]

        species_filter = copy.deepcopy(self.filter)
        species_filter.speciesName = s["commonName"]
        species_filter.speciesList = []

        self._openPhotos(species_filter, grid=True)

    def _openPhotos(self, photoFilter, grid=False):
        """Spawn a photo browser, pre-checking that it will have content.

        grid=True opens Browse Grid (a species click, where the result is many
        photos of one bird); otherwise Browse Cards.
        PositionChildWindow restores any maximized sibling, so adding a subwindow
        and immediately removing it again flashes an empty child — validate the
        query before touching the MDI area, as MainWindow.createPhotos does."""
        import code_Photos

        if not self.mdiParent.db.GetSightingsWithPhotos(photoFilter):
            self._noPhotosMessage()
            return

        if grid:
            # Hand Browse Grid to MainWindow rather than building it here: its
            # path assembles the cells while the window is hidden and reveals
            # it once they are in place, which matters far more for a grid of
            # thumbnails than for the card view below.
            self.mdiParent.createPhotosGridForFilter(photoFilter)
            return

        sub = code_Photos.Photos()
        sub.mdiParent = self.mdiParent
        self.mdiParent.mdiArea.addSubWindow(sub)
        self.mdiParent.PositionChildWindow(sub, self)
        sub.show()
        # Fallback: the filter passed sightings but no individual photo matched.
        if sub.FillPhotos(photoFilter) is False:
            sub.close()
            self._noPhotosMessage()

    def _noPhotosMessage(self):
        QMessageBox.information(self.mdiParent, "No Photos",
                                "No photos match the current filter.")

    # ------------------------------------------------------------------
    # Slideshow
    # ------------------------------------------------------------------

    def showAllPhotos(self):
        self._openPhotos(self.filter)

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
