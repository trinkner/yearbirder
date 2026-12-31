# import the GUI forms that we create with Qt Creator
import code_Cursors
import form_Location
from code_Stylesheet import YBFont

# import classes from other project files
import code_Filter
import code_Basemap
import code_Lists
import code_Individual
import code_Stylesheet
import code_Stats
import code_FilterMenu
from collections import defaultdict
from html import escape as html_escape

# import the Qt components we'll use
# do this so later we won't have to clutter our code with references to parent Qt classes 

from PySide6.QtGui import (
    QAction,
    QColor,
    QCursor,
    QDesktopServices,
    QFont,
    QFontMetrics
    )

from PySide6.QtCore import (
    Qt,
    QUrl,
    Signal,
    QIODevice,
    QByteArray,
    QBuffer,
    )

from PySide6.QtWebEngineCore import (
    QWebEngineSettings,
    QWebEngineProfile,
    )

from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QWidget,
    QMessageBox,
    QPushButton,
    QTableWidgetItem,
    QHeaderView,
    QSizePolicy,
    QMdiSubWindow
    )

from math import (
    floor
)

from PySide6.QtWebEngineWidgets import (
    QWebEngineView,
)

from base64 import (
    b64encode
    )
import code_Stylesheet
from code_Web import satellite_toggle_js


class Location(QMdiSubWindow, form_Location.Ui_frmLocation):

    resized = Signal()    
    
    def __init__(self):
        super(self.__class__, self).__init__()
        self.setupUi(self)
        self.setAttribute(Qt.WA_DeleteOnClose,True)
        self.mdiParent = ""        
        self.resized.connect(self.resizeMe)                      
        self.tblDates.currentItemChanged.connect(self.FillSpeciesForDate)
        self.lstSpecies.doubleClicked.connect(self.ClickedLstSpecies)       
        self.tblDates.doubleClicked.connect(self.ClickedTblDates)
        self.tblSpecies.doubleClicked.connect(self.ClickedTblSpecies)
        self.tblChecklists.doubleClicked.connect(self.ClickedTblChecklists)
        self.tblDates.setShowGrid(False)
        self._addFilterActions()
        
        self.horizontalLayout_2.setContentsMargins(5, 5, 5, 5)
        self.horizontalLayout_2.setSpacing(4)
        self.webMap = QWebEngineView(self.tabMap)
        self.webMap.setObjectName("webMap")
        self.horizontalLayout_2.addWidget(self.webMap)  

        # Statistics tab, rightmost: the Statistics report for this one place
        # (filled in FillStatistics).  The window opens on the Species tab.
        self.tabStatistics = QWidget()
        self.tabStatistics.setObjectName("tabStatistics")
        statsLayout = QHBoxLayout(self.tabStatistics)
        statsLayout.setContentsMargins(0, 0, 0, 0)
        self.webStats = QWebEngineView(self.tabStatistics)
        self.webStats.setObjectName("webStats")
        # dark from the first frame, so the tab never flashes white
        self.webStats.page().setBackgroundColor(QColor("#1e1f26"))
        statsLayout.addWidget(self.webStats)
        self.tabLocation.addTab(self.tabStatistics, "Statistics")
        self.tabLocation.setCurrentWidget(self.tabDates)   # the "Species" tab


    def _addFilterActions(self):
        """Right-click menus that send a species or a date to the main filter,
        as the Species window and the species lists do.

        Each pane gets its own actions, reading that pane's current row.  The
        menu names what each would set ("Set Sighting Filter to Steller's
        Jay"), read from the same column; code_FilterMenu makes the clicked
        row current before it opens.
        """
        def attach(widget, entries):
            spec = {}
            for column, wording, handler in entries:
                action = QAction(self)
                action.triggered.connect(handler)
                widget.addAction(action)
                spec[action] = (column, wording)
            code_FilterMenu.installColumns(widget, spec)

        # Species tab: Tax, Species, First, Last, Checklists, % of Checklists
        attach(self.tblSpecies, [
            (1, "{}",
             lambda: self._setSpeciesFilterFrom(self._cellText(self.tblSpecies, 1))),
            (2, "First Date ({})",
             lambda: self._setDateFilterFrom(self._cellText(self.tblSpecies, 2))),
            (3, "Last Date ({})",
             lambda: self._setDateFilterFrom(self._cellText(self.tblSpecies, 3))),
        ])
        # Dates tab: the dates table (Rank, Date, Species, Checklists) and the
        # species seen on the selected date.
        attach(self.tblDates, [
            (1, "{}",
             lambda: self._setDateFilterFrom(self._cellText(self.tblDates, 1))),
        ])
        attach(self.lstSpecies, [
            (0, "{}",
             lambda: self._setSpeciesFilterFrom(
                 self.lstSpecies.currentItem().text()
                 if self.lstSpecies.currentItem() is not None else "")),
        ])
        # Checklists tab: Date, Time, Species, eBird
        attach(self.tblChecklists, [
            (0, "{}",
             lambda: self._setDateFilterFrom(self._cellText(self.tblChecklists, 0))),
        ])

    @staticmethod
    def _cellText(table, column):
        """Text of `column` in the table's current row, or "" if none."""
        item = table.item(table.currentRow(), column)
        return item.text() if item is not None else ""

    def _setSpeciesFilterFrom(self, species):
        if species:
            self.mdiParent.setSpeciesFilter(species)

    def _setDateFilterFrom(self, date):
        # The Species table ends in an empty row; ignore anything not a date.
        if len(date) == 10 and date[4] == "-" and date[7] == "-":
            self.mdiParent.setDateFilter(date)


    def ClickedLstSpecies(self):
        species = self.lstSpecies.currentItem().text()
        self.CreateIndividual(species)


    def ClickedTblDates(self):
        thisDate = self.tblDates.item(self.tblDates.currentRow(),  1).text()
        thisLocation = self.location
        
        tempFilter = code_Filter.Filter()
        
        tempFilter.setLocationType("Location")
        tempFilter.setLocationName(thisLocation)
        tempFilter.setStartDate(thisDate)
        tempFilter.setEndDate(thisDate)
        
        self.CreateSpeciesList(tempFilter)


    def ClickedTblSpecies(self):

        selectedRow = self.tblSpecies.currentRow()
        selectedColumn = self.tblSpecies.currentColumn()        

        if selectedColumn > 1:
            thisDate = self.tblSpecies.item(selectedRow, selectedColumn).text()
            thisLocation = self.location
            
            tempFilter = code_Filter.Filter()

            tempFilter.setLocationType("Location")
            tempFilter.setLocationName(thisLocation)
            tempFilter.setStartDate(thisDate)
            tempFilter.setEndDate(thisDate)

            self.CreateSpeciesList(tempFilter)
        
        else:
            thisSpecies = self.tblSpecies.item(selectedRow,  1).text()
            self.CreateIndividual(thisSpecies)


    def CreateIndividual(self,  species):
        sub = code_Individual.Individual()
        sub.mdiParent = self.mdiParent
        sub.FillIndividual(species)
        self.parent().parent().addSubWindow(sub)
        self.mdiParent.PositionChildWindow(sub, self)        
        sub.show()
        sub.resizeMe()


    def CreateSpeciesList(self,  filter):
        QApplication.setOverrideCursor(code_Cursors.waitCursor())
        
        sub = code_Lists.Lists()
        sub.mdiParent = self.mdiParent
        sub.FillSpecies(filter)
        self.parent().parent().addSubWindow(sub)
        self.mdiParent.PositionChildWindow( sub, self)
        sub.show()
        sub.scaleMe()

        QApplication.restoreOverrideCursor()


    def FillLocation(self, location):
        self.location = location
        thisLocationDates= []
        
        filter = code_Filter.Filter()
        filter.setLocationType("Location")
        filter.setLocationName(location)
        
        thisLocationDates = self.mdiParent.db.GetDates(filter)
        thisLocationDates.sort()
        
        self.tblDates.setColumnCount(4)       
        self.tblDates.setRowCount(len(thisLocationDates))        
        self.tblDates.horizontalHeader().setVisible(True)
        self.tblDates.setHorizontalHeaderLabels(['Rank', 'Date', 'Species', 'Checklists'])
        header = self.tblDates.horizontalHeader()
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        
        # "Location:" in the thematic blue, like the other reports' headers
        self.lblLocation.setTextFormat(Qt.RichText)
        self.lblLocation.setText(
            f'<span style="color:{code_Stylesheet.CHART_PRIMARY}">Location:</span> '
            + html_escape(location))
        if thisLocationDates:
            self.lblFirstVisited.setText("First visited: " + thisLocationDates[0])
            self.lblMostRecentlyVisited.setText("Most recently visited: " + thisLocationDates[-1])
        else:
            self.lblFirstVisited.setText("First visited: —")
            self.lblMostRecentlyVisited.setText("Most recently visited: —")

        hierarchy_parts = []
        if location in self.mdiParent.db.locationDict and self.mdiParent.db.locationDict[location]:
            s = self.mdiParent.db.locationDict[location][0]
            country = self.mdiParent.db.GetCountryName(s["state"][0:2])
            state   = self.mdiParent.db.GetStateName(s["state"])
            county  = s["county"]
            if country:
                hierarchy_parts.append(country)
            if state:
                hierarchy_parts.append(state)
            if county:
                hierarchy_parts.append(county)
        self.lblLocationHierarchy.setText(" • ".join(hierarchy_parts))
        
        dateArray = []
        for d in thisLocationDates:
            if d != "":
                dSpecies = set()
                checklistCount = set()
                for sighting in self.mdiParent.db.locationDict[location]:
                    if d == sighting["date"]:
                        dSpecies.add(sighting["commonName"])
                        checklistCount.add(sighting["checklistID"])
                dateArray.append([len(dSpecies),  d, len(checklistCount)])
        dateArray.sort(reverse=True)
        
        rank = 0
        lastDateTotal = 0
        R = 0
        for date in dateArray:            
            rankItem = QTableWidgetItem()
            if date[0] != lastDateTotal:
                rank = R + 1
            rankItem.setData(Qt.DisplayRole, rank)
            dateItem = QTableWidgetItem()
            dateItem.setText(date[1])
            totalSpeciesItem = QTableWidgetItem()
            totalSpeciesItem.setData(Qt.DisplayRole, date[0])
            totalSpeciesItem.setTextAlignment(Qt.AlignCenter|Qt.AlignVCenter)
            totalChecklistsItem = QTableWidgetItem()
            totalChecklistsItem.setData(Qt.DisplayRole, date[2])
            totalChecklistsItem.setTextAlignment(Qt.AlignCenter|Qt.AlignVCenter)
            
            self.tblDates.setItem(R, 0, rankItem)  
            self.tblDates.setItem(R, 1, dateItem)
            self.tblDates.setItem(R, 2, totalSpeciesItem)
            self.tblDates.setItem(R, 3, totalChecklistsItem)
            lastDateTotal = date[0]
            R = R + 1
        
        self.tblDates.selectRow(0)
        
        self.lblDatesSeen.setText("Dates: " + str(self.tblDates.rowCount()))
        # display all dates for the selected location
        self.tblDates.setSortingEnabled(True)
        self.tblDates.sortItems(0, Qt.SortOrder.AscendingOrder)
        self.tblDates.setCurrentCell(0, 1)
            
        self.coordinates = self.mdiParent.db.GetLocationCoordinates(location)

        # display the species in the species for date list
        self.FillSpeciesForDate()
        # display the main all-species list
        self.FillSpecies()
        # display the checklists tab
        self.FillChecklists(filter)
        # display the statistics tab
        self.FillStatistics(filter)

        self.scaleMe()
        self.resizeMe()


    def FillStatistics(self, filter):
        """The Statistics report limited to this location: the same figures
        as Reports > Statistics, without the Regions section, the per-place
        counts or the notes under the columns."""
        db = self.mdiParent.db
        sightings = db.GetSightings(filter)
        report = code_Stats.StatsReport(self.mdiParent)
        has_photos = db.photoDataFileOpenFlag
        stats = report._computeStats(sightings, filter, has_photos)
        self.webStats.setHtml(
            report._generateHtml(stats, has_photos, dark=True, compact=True))


    def FillMap(self):
        import folium, tempfile

        lat, lon = float(self.coordinates[0]), float(self.coordinates[1])

        location_map = folium.Map(location=[lat, lon], zoom_start=13,
                                  tiles=code_Basemap.streetTiles())
        folium.CircleMarker(
            location=[lat, lon],
            radius=8,
            color="#4f8ef7",
            fill=True,
            fill_color="#4f8ef7",
            fill_opacity=0.85,
            tooltip=self.location,
        ).add_to(location_map)

        html = location_map.get_root().render()
        html = html.replace("</body>", satellite_toggle_js() + "</body>")
        with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False,
                                         encoding='utf-8') as f:
            f.write(html)
            tmp_path = f.name

        settings = QWebEngineProfile.defaultProfile().settings()
        settings.setAttribute(
            QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
        self.webMap.setUrl(QUrl.fromLocalFile(tmp_path))


    def FillChecklists(self, filter):
        checklists = self.mdiParent.db.GetChecklists(filter)

        self.tblChecklists.setColumnCount(4)
        self.tblChecklists.setRowCount(len(checklists))
        self.tblChecklists.setHorizontalHeaderLabels(['Date', 'Time', 'Species', ''])
        header = self.tblChecklists.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.tblChecklists.setColumnWidth(3, 66)
        self.tblChecklists.setShowGrid(False)

        R = 0
        for c in checklists:
            dateItem = QTableWidgetItem()
            dateItem.setData(Qt.UserRole, c[0])   # checklistID stored here
            dateItem.setText(c[4])

            timeItem = QTableWidgetItem()
            timeItem.setText(c[5])

            speciesCountItem = QTableWidgetItem()
            speciesCountItem.setData(Qt.DisplayRole, c[6])
            speciesCountItem.setTextAlignment(Qt.AlignCenter | Qt.AlignVCenter)

            ebirdBtn = QPushButton("eBird")
            ebirdBtn.setStyleSheet(
                "QPushButton { background-color: #2d7a2d; color: white; border-radius: 3px;"
                "              padding: 2px 6px; font-size: 11px; }"
                "QPushButton:hover { background-color: #3a9e3a; }"
                "QPushButton:pressed { background-color: #1f5c1f; }"
            )
            checklistId = c[0]
            ebirdBtn.clicked.connect(lambda checked=False, cid=checklistId: self.openEBirdChecklist(cid))

            self.tblChecklists.setItem(R, 0, dateItem)
            self.tblChecklists.setItem(R, 1, timeItem)
            self.tblChecklists.setItem(R, 2, speciesCountItem)
            self.tblChecklists.setCellWidget(R, 3, ebirdBtn)
            R += 1

        self.lblChecklists.setText("Checklists: " + str(len(checklists)))


    def ClickedTblChecklists(self):
        currentRow = self.tblChecklists.currentRow()
        checklistID = self.tblChecklists.item(currentRow, 0).data(Qt.UserRole)

        f = code_Filter.Filter()
        f.setChecklistID(checklistID)
        location = self.mdiParent.db.GetLocations(f)[0]
        date = self.mdiParent.db.GetDates(f)[0]

        f = code_Filter.Filter()
        f.setChecklistID(checklistID)
        f.setLocationName(location)
        f.setLocationType("Location")
        f.setStartDate(date)
        f.setEndDate(date)

        sub = code_Lists.Lists()
        sub.mdiParent = self.mdiParent
        sub.FillSpecies(f)
        self.parent().parent().addSubWindow(sub)
        self.mdiParent.PositionChildWindow(sub, self)
        sub.show()
        sub.scaleMe()
        sub.resizeMe()


    def openEBirdChecklist(self, checklistId):
        if not self.mdiParent.db.ebirdApiKey.strip():
            QMessageBox.warning(
                self,
                "eBird API Key Required",
                "No eBird API key is configured.\n\nPlease add your key under Preferences.",
                QMessageBox.StandardButton.Ok,
            )
            return
        QDesktopServices.openUrl(QUrl(f"https://ebird.org/checklist/{checklistId}"))


    def FillSpecies(self):
        location = self.location
        tempFilter = code_Filter.Filter()
        tempFilter.setLocationType("Location")
        tempFilter.setLocationName(location)
       
        # get species data from db 
        thisWindowList = self.mdiParent.db.GetSpeciesWithData(tempFilter)
       
        # set up tblSpecies column headers and widths
        self.tblSpecies.setColumnCount(6)
        self.tblSpecies.setRowCount(len(thisWindowList)+1)
        self.tblSpecies.horizontalHeader().setVisible(True)
        self.tblSpecies.setHorizontalHeaderLabels(['Tax', 'Species', 'First',  'Last', 'Checklists', '% of Chlists'])
        header = self.tblSpecies.horizontalHeader()
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tblSpecies.setShowGrid(False)
        
        font = QFont()
        font.setBold(True)
        count = 0
        nonSpeciesTaxaCount = 0

        # add species and dates to table row by row        
        R = 0
        for species in thisWindowList:    
            taxItem = QTableWidgetItem()
            taxItem.setData(Qt.DisplayRole, R + 1)
            speciesItem = QTableWidgetItem()
            speciesItem.setText(species[0])
            firstItem = QTableWidgetItem()
            firstItem.setData(Qt.DisplayRole, species[1])
            lastItem = QTableWidgetItem()
            lastItem.setData(Qt.DisplayRole, species[2])
            checklistsItem = QTableWidgetItem()
            checklistsItem.setData(Qt.DisplayRole, species[5])
            checklistsItem.setTextAlignment(Qt.AlignCenter|Qt.AlignVCenter)
            percentageItem = QTableWidgetItem()
            percentageItem.setData(Qt.DisplayRole, species[6])
            percentageItem.setTextAlignment(Qt.AlignCenter|Qt.AlignVCenter)
            
            self.tblSpecies.setItem(R, 0, taxItem)    
            self.tblSpecies.setItem(R, 1, speciesItem)
            self.tblSpecies.setItem(R, 2, firstItem)
            self.tblSpecies.setItem(R, 3, lastItem)
            self.tblSpecies.setItem(R, 4, checklistsItem)
            self.tblSpecies.setItem(R, 5, percentageItem)
            
            self.tblSpecies.item(R, 1).setFont(font)
            
            # set the species to gray if it's not a true species
            if " x " in species[0] or "sp." in species[0] or "/" in species[0]:
                self.tblSpecies.item(R, 1).setForeground(Qt.gray)
                nonSpeciesTaxaCount += 1
            else:
                self.tblSpecies.item(R, 1).setForeground(code_Stylesheet.speciesColor)
                count += 1             
                        
            R += 1

        labelText = "Species: " + str(count)
        if nonSpeciesTaxaCount > 0:
            labelText = labelText + " + " + str(nonSpeciesTaxaCount) + " taxa"
                            
        self.lblSpecies.setText(labelText)
        

    def SetDate(self,  date):
        if self.tblDates.rowCount() > 0:
            for d in range(self.tblDates.rowCount()):
                if self.tblDates.item(d,  1).text() == date:
                    self.tblDates.setCurrentCell(d,  1)
                    self.FillSpeciesForDate()
                    self.tabLocation.setCurrentWidget(self.tabDates)   # "Species"
                    break


    def FillSpeciesForDate(self):
        self.lstSpecies.clear()
        location = self.location
        if self.tblDates.item(self.tblDates.currentRow(),  1) is not None:
            
            date = self.tblDates.item(self.tblDates.currentRow(),  1).text()      

            tempFilter = code_Filter.Filter()
            tempFilter.setStartDate(date)
            tempFilter.setEndDate(date)
            tempFilter.setLocationName(location)
            tempFilter.setLocationType("Location")

            species = self.mdiParent.db.GetSpecies(tempFilter)

            font = QFont()
            font.setBold(True)
            
            count = 0
            nonSpeciesTaxaCount = 0 
            
            R = 0
            for s in species:
                
                self.lstSpecies.addItem(s)
                self.lstSpecies.item(R).setFont(font)
                # set the species to gray if it's not a true species
                if " x " in s or "sp." in s or "/" in s:
                    self.lstSpecies.item(R).setForeground(Qt.gray)
                    nonSpeciesTaxaCount += 1
                else:
                    self.lstSpecies.item(R).setForeground(code_Stylesheet.speciesColor)
                    count += 1             
                
                R += 1
            
            labelText = "Species: " + str(count)
            if nonSpeciesTaxaCount > 0:
                labelText = labelText + " + " + str(nonSpeciesTaxaCount) + " taxa"                
                
            self.lstSpecies.setCurrentRow(0)
            self.lstSpecies.setSpacing(2)
                        
            self.lblSpeciesSeen.setText(labelText)


    def html(self):
    
        QApplication.setOverrideCursor(code_Cursors.waitCursor())

        # create start to basic html format
        html = """
            <!DOCTYPE html>
            <html>
            <head>
            </head>
            <style>
            * {
                font-size: 75%;
                font-family: "Times New Roman", Times, serif;
                }
            th {
                text-align: left;
            }
            </style>
            <body>
            """
        
        # add title information
        html = html + (
            "<H1>" + 
            html_escape("Location: " + self.location) + 
            "</H1>"
            )
        
        html = html + (
            "<H3>" + 
            self.lblFirstVisited.text() + 
            "</H3>"
            )        

        html = html + (
            "<H3>" + 
            self.lblMostRecentlyVisited.text() + 
            "</H3>"
            )               

        # grab the map image from the map tap
        # process it into a byte array and encode it
        # so we can insert it inline into the html
        myPixmap = self.webMap.grab()
        myPixmap = myPixmap.scaledToWidth(600, Qt.SmoothTransformation)

        myByteArray = QByteArray()
        myBuffer = QBuffer(myByteArray)
        myBuffer.open(QIODevice.OpenModeFlag.WriteOnly)
        myPixmap.save(myBuffer, "PNG")

        encodedImage = b64encode(myByteArray)
        
        html = html + ("""
        <img src="data:image/png;base64, 
        """)
        
        html = html + str(encodedImage)[1:]
        
        html = html + ("""        
        "  />
        """)

        html = html + (
            "<H4>" + 
            "Species"
            "</H4>"
            )    

        html=html + (
            "<font size='2'>" +
            "<p>"
            )
       
        # loopthrough the species listed in tblSpecies
        for r in range(self.tblSpecies.rowCount()):
            html= html + (
                self.tblSpecies.item(r, 1).text()
                + "<br>"
                )

        html= html + (
            "<H4>" +
            "Dates" +
            "</H4>"
            )
 
        # create filter set to our current location
        filter = code_Filter.Filter()
        filter.setLocationType("Location")
        filter.setLocationName(self.location)

        # for each date in tblDates, find the species and display them in a table
        for r in range(self.tblDates.rowCount()):

            html= html + (
                "<b>" +
                self.tblDates.item(r, 1).text() +
                "</b>"
                )    

            filter.setStartDate(self.tblDates.item(r, 1).text())
            filter.setEndDate(self.tblDates.item(r, 1).text())
            species = self.mdiParent.db.GetSpecies(filter)

            html = html + (    
                "<br>"                        
                "<table width='100%'>"
                "<tr>"
                )

            # set up counter R to start a new row after listing each 3 species
            R = 1
            for s in species:
                html = html + (
                    "<td>" +
                    s + 
                    "</td>"
                    )
                if R == 3:
                    html = html + (
                        "</tr>"
                        "<tr>"
                        )
                    R = 0
                R = R + 1

            html= html + (
                "<br>" +
                "<br>" +
                "<br>" +
                "</table>"
                )

        html = html + (
            "<font size>" +            
            "</body>" +
            "</html>"
            )
        
        QApplication.restoreOverrideCursor()   
        
        return(html)


    def resizeEvent(self, event):
        #routine to handle events on objects, like clicks, lost focus, gained forcus, etc.        
        self.resized.emit()
        return super(self.__class__, self).resizeEvent(event)
        
        
    def resizeMe(self):

        windowWidth =  self.frameGeometry().width()
        windowHeight = self.frameGeometry().height()
        self.scrollArea.setGeometry(5, 27, windowWidth -10 , windowHeight-35)
        self.FillMap()


    def scaleMe(self):
               
        scaleFactor = self.mdiParent.scaleFactor
        windowWidth =  int(800  * scaleFactor)
        windowHeight = int(720 * scaleFactor)   # tall enough for the full Statistics tab
        try:   # but never taller than the workspace on a small screen
            windowHeight = min(windowHeight, self.mdiParent.mdiArea.height() - 20)
        except AttributeError:
            pass
        self.resize(windowWidth, windowHeight)
        
        fontSize = self.mdiParent.fontSize
        scaleFactor = self.mdiParent.scaleFactor     
        #scale the font for all widgets in window
        for w in self.children():
            try:
                w.setFont(QFont(YBFont, fontSize))
            except:
                pass 
        
        baseFont = QFont(QFont(YBFont, floor(fontSize * 1.2)))
        locationFont = QFont(QFont(YBFont, floor(fontSize * 1.4)))
        locationFont.setBold(True)
        self.lblLocation.setFont(locationFont)
        self.lblFirstVisited.setFont(baseFont)
        self.lblMostRecentlyVisited.setFont(baseFont)
        self.lblLocationHierarchy.setFont(baseFont)

        # half a header line of space above the tabs
        self.spacerHeaderTabs.changeSize(
            0, QFontMetrics(baseFont).lineSpacing() // 2,
            QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self.verticalLayout.invalidate()

        header = self.tblSpecies.horizontalHeader()
        metrics = QFontMetrics(QFont(YBFont, fontSize))

        dateTextWidth = int(metrics.boundingRect("2222-22-22").width())
        rowHeight = self.mdiParent.rowHeight

        #find the width of the widest integer in the Tax column, but use a minimum if needed        
        taxText = str(self.tblSpecies.rowCount())
        taxTextWidth = int(metrics.boundingRect(taxText).width())
        if taxTextWidth < int(metrics.boundingRect("Tax").width()) * 1.5:
            taxTextWidth = int(metrics.boundingRect("Tax").width()) * 1.5
        
        header.resizeSection(0,  floor(2.5 * taxTextWidth))
        header.resizeSection(2,  floor(1.5 * dateTextWidth))
        header.resizeSection(3,  floor(1.5 * dateTextWidth))
        self.tblSpecies.verticalHeader().setDefaultSectionSize(rowHeight)

        header = self.tblDates.horizontalHeader()
        textWidth = int(metrics.boundingRect("Rank").width())
        header.resizeSection(0,  floor(1.75 * textWidth))
        header.resizeSection(1,  floor(1.5 * dateTextWidth))
        self.tblDates.verticalHeader().setDefaultSectionSize(rowHeight)

        header = self.tblChecklists.horizontalHeader()
        timeTextWidth = int(metrics.boundingRect("22:22 AM").width())
        speciesWidth = int(metrics.boundingRect("Species").width())
        header.resizeSection(1, floor(1.75 * timeTextWidth))
        header.resizeSection(2, floor(1.45 * speciesWidth))
        header.resizeSection(3, 66)
        self.tblChecklists.verticalHeader().setDefaultSectionSize(rowHeight)

        self.FillMap()
