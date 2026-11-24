class Filter():
    locationType = ""           # str   choices are Region, Country, County, State, Location, EBirdRegion, or ""
    locationName = ""           # str   name of region or location  or ""
    regionLabel  = ""           # str   display label when locationType == "EBirdRegion"
    startDate = ""              # str   format yyyy-mm-dd  or ""
    endDate = ""                # str   format yyyy-mm-dd  or ""
    startSeasonalMonth = ""     # str   format mm
    startSeasonalDay = ""       # str   format dd
    endSeasonalMonth  = ""      # str   format  mm
    endSeasonalDay  = ""        # str   format dd
    checklistID = ""            # str   number taken from main sightings CSV file
    speciesName = ""            # str    species name
    scientificName = ""
    speciesList = []            # list of species names
    family = ""                 #str  family name
    time = ""                   #str  format HH:MM in 24-hour format
    order = "" 
    commonNameSearch = ""       #str commonNameSearch string
    conservationStatus = ""     #str a code_DataBase.CONSERVATION_FILTER_CHOICES key, or ""

    sightingHasPhoto = ""
    speciesHasPhoto = ""
    validPhotoSpecies = []      # list of species names that are valid according to the photo species filter setting     
    camera = ""
    lens = ""
    startShutterSpeed = ""
    endShutterSpeed = ""
    startAperture = ""
    endAperture = ""
    startFocalLength = ""
    endFocalLength = ""
    startIso = ""
    endIso = ""
    startRating = ""
    endRating = ""

    speciesHasRecording = ""
    validRecordingSpecies = []
    channels = ""
    startRecordingRating = ""
    endRecordingRating = ""
    startDuration = ""
    endDuration = ""
    startSampleRate = ""
    endSampleRate = ""
    bitDepths = []
    device = ""
    microphone = ""

        
    def setLocationType(self,  locationType):
        self.locationType = locationType


    def getLocationType(self):
        return(self.locationType)


    def setLocationName(self,  locationName):
        self.locationName = locationName


    def getLocationName(self):
        return(self.locationName)        

        
    def setStartDate(self,  startDate):
        self.startDate = startDate


    def getStartDate(self):
        return(self.startDate)  


    def setEndDate(self,  endDate):
        self.endDate = endDate


    def getEndDate(self):
        return(self.endDate)   


    def setStartSeasonalMonth(self,  startSeasonalMonth):
        self.startSeasonalMonth = startSeasonalMonth


    def getStartSeasonalMonth(self):
        return(self.startSeasonalMonth)               

        
    def setEndSeasonalMonth(self,  endSeasonalMonth):
        self.endSeasonalMonth = endSeasonalMonth


    def getEndSeasonalMonth(self):
        return(self.endSeasonalMonth)

  
    def setStartSeasonalDay(self,  startSeasonalDay):
        self.startSeasonalDay = startSeasonalDay


    def getStartSeasonalDay(self):
        return(self.startSeasonalDay)


    def setEndSeasonalDay(self,  endSeasonalDay):
        self.endSeasonalDay = endSeasonalDay


    def getEndSeasonalDay(self):
        return(self.endSeasonalDay)

 
    def setChecklistID(self,  checklistID):
        self.checklistID = checklistID


    def getChecklistID(self):
        return(self.checklistID)        


    def setSpeciesName(self,  speciesName):
        self.speciesName = speciesName


    def getSpeciesName(self):
        return(self.speciesName)       


    def setScientificName(self, scientficName):
        self.scientificName = scientficName


    def getScientificName(self):
        return(self.scientificName)  


    def setSpeciesList(self,  speciesList):
        self.speciesList = speciesList


    def getSpeciesList(self):
        return(self.speciesList)           

    
    def setFamily(self,  family):
        self.family = family


    def getFamily(self):
        return(self.family)  
    
    
    def getOrder(self):
        return(self.order)        


    def setOrder(self, order):
        self.order = order


    def getCommonNameSearch(self):
        return(self.commonNameSearch)        


    def setCommonNameSearch(self, commonNameSearch):
        self.commonNameSearch = commonNameSearch


    def getConservationStatus(self):
        return(self.conservationStatus)


    def setConservationStatus(self, conservationStatus):
        self.conservationStatus = conservationStatus

        
    def setTime(self,  time):
        self.time = time

    
    def getTime(self):
        return(self.time)
    

    def setStartRating(self, startRating):
        self.startRating = startRating
        
        
    def getStartRating(self):
        return(self.startRating)


    def setEndRating(self, endRating):
        self.endRating = endRating
        
        
    def getEndRating(self):
        return(self.endRating)
    
    
    def setSightingHasPhoto(self, sightingHasPhoto):
        self.sightingHasPhoto = sightingHasPhoto


    def getSightingHasPhoto(self):
        return(self.sightingHasPhoto)


    def setSpeciesHasPhoto(self, speciesHasPhoto):
        self.speciesHasPhoto = speciesHasPhoto

    
    def getSpeciesHasPhoto(self):
        return(self.speciesHasPhoto)  


    def setValidPhotoSpecies(self, validPhotoSpecies):
        self.validPhotoSpecies = validPhotoSpecies

    
    def getValidPhotoSpecies(self):
        return(self.validPhotoSpecies)  


    def setCamera(self, camera):
        self.camera = camera

    
    def getCamera(self):
        return(self.camera)    


    def setLens(self, lens):
        self.lens = lens

    
    def getLens(self):
        return(self.lens)    

    
    def setStartShutterSpeed(self, startShutterSpeed):
        self.startShutterSpeed = startShutterSpeed

    
    def getStartShutterSpeed(self):
        return(self.startShutterSpeed)    


    def setEndShutterSpeed(self, endShutterSpeed):
        self.endShutterSpeed = endShutterSpeed

    
    def getEndShutterSpeed(self):
        return(self.endShutterSpeed)    


    def setStartAperture(self, startAperture):
        self.startAperture = startAperture

    
    def getStartAperture(self):
        return(self.startAperture)    


    def setEndAperture(self, endAperture):
        self.endAperture = endAperture

    
    def getEndAperture(self):
        return(self.endAperture)        


    def setStartFocalLength(self, startFocalLength):
        self.startFocalLength = startFocalLength

    
    def getStartFocalLength(self):
        return(self.startFocalLength)    


    def setEndFocalLength(self, endFocalLength):
        self.endFocalLength = endFocalLength

    
    def getEndFocalLength(self):
        return(self.endFocalLength)   

    
    def setStartIso(self, startIso):
        self.startIso = startIso

    
    def getStartIso(self):
        return(self.startIso)    


    def setEndIso(self, endIso):
        self.endIso = endIso

    
    def getEndIso(self):
        return(self.endIso)


    def setSpeciesHasRecording(self, speciesHasRecording):
        self.speciesHasRecording = speciesHasRecording

    def getSpeciesHasRecording(self):
        return self.speciesHasRecording

    def setValidRecordingSpecies(self, validRecordingSpecies):
        self.validRecordingSpecies = validRecordingSpecies

    def getValidRecordingSpecies(self):
        return self.validRecordingSpecies

    def setChannels(self, channels):
        self.channels = channels

    def getChannels(self):
        return self.channels

    def setStartRecordingRating(self, startRecordingRating):
        self.startRecordingRating = startRecordingRating

    def getStartRecordingRating(self):
        return self.startRecordingRating

    def setEndRecordingRating(self, endRecordingRating):
        self.endRecordingRating = endRecordingRating

    def getEndRecordingRating(self):
        return self.endRecordingRating

    def setStartDuration(self, startDuration):
        self.startDuration = startDuration

    def getStartDuration(self):
        return self.startDuration

    def setEndDuration(self, endDuration):
        self.endDuration = endDuration

    def getEndDuration(self):
        return self.endDuration

    def setStartSampleRate(self, startSampleRate):
        self.startSampleRate = startSampleRate

    def getStartSampleRate(self):
        return self.startSampleRate

    def setEndSampleRate(self, endSampleRate):
        self.endSampleRate = endSampleRate

    def getEndSampleRate(self):
        return self.endSampleRate

    def setBitDepths(self, bitDepths):
        self.bitDepths = bitDepths

    def getBitDepths(self):
        return self.bitDepths

    def setDevice(self, device):
        self.device = device

    def getDevice(self):
        return self.device

    def setMicrophone(self, microphone):
        self.microphone = microphone

    def getMicrophone(self):
        return self.microphone

    def hasPhotoFilter(self):
        return any([
            self.sightingHasPhoto != "",
            self.speciesHasPhoto != "",
            self.camera != "",
            self.lens != "",
            self.startShutterSpeed != "",
            self.endShutterSpeed != "",
            self.startAperture != "",
            self.endAperture != "",
            self.startFocalLength != "",
            self.endFocalLength != "",
            self.startIso != "",
            self.endIso != "",
            self.startRating != "",
            self.endRating != "",
        ])

    def hasRecordingFilter(self):
        return any([
            self.speciesHasRecording != "",
            self.channels != "",
            self.startRecordingRating != "",
            self.endRecordingRating != "",
            self.startDuration != "",
            self.endDuration != "",
            self.startSampleRate != "",
            self.endSampleRate != "",
            self.bitDepths != [],
            self.device != "",
            self.microphone != "",
        ])

    def hasMediaConstraint(self):
        """True when this filter's result set depends on the media catalog —
        i.e. any photo or recording constraint is active.  Used to skip
        pure-sightings reports when the media catalog changes."""
        return self.hasPhotoFilter() or self.hasRecordingFilter()

    def hasPositiveMediaFilter(self):
        """True when the filter selects sightings BY their photos or
        recordings, so it matches particular media files.  A "No photo",
        "Not photographed" or "Not recorded" setting selects sightings for
        their LACK of media, so there are no files to count."""
        negative = (self.sightingHasPhoto == "No photo"
                    or self.speciesHasPhoto == "Not photographed"
                    or self.speciesHasRecording == "Not recorded")
        return self.hasMediaConstraint() and not negative

    def clearPhotoFilter(self):
        self.sightingHasPhoto = ""
        self.speciesHasPhoto = ""
        self.validPhotoSpecies = []
        self.camera = ""
        self.lens = ""
        self.startShutterSpeed = ""
        self.endShutterSpeed = ""
        self.startAperture = ""
        self.endAperture = ""
        self.startFocalLength = ""
        self.endFocalLength = ""
        self.startIso = ""
        self.endIso = ""
        self.startRating = ""
        self.endRating = ""

    def clearRecordingFilter(self):
        self.speciesHasRecording = ""
        self.validRecordingSpecies = []
        self.channels = ""
        self.startRecordingRating = ""
        self.endRecordingRating = ""
        self.startDuration = ""
        self.endDuration = ""
        self.startSampleRate = ""
        self.endSampleRate = ""
        self.bitDepths = []
        self.device = ""
        self.microphone = ""


    def describeScope(self, db):
        """Return a human-readable summary of this filter's sighting scope —
        taxonomy (most specific level set), location (its single active level),
        date range, and seasonal range, joined with "; ".  Returns
        "All species, locations, and dates" when nothing is set.  Shared by
        buildWindowTitle and the media-refresh confirmations."""
        locationName       = self.getLocationName()
        locationType       = self.getLocationType()
        startDate          = self.getStartDate()
        endDate            = self.getEndDate()
        startSeasonalMonth = self.getStartSeasonalMonth()
        startSeasonalDay   = self.getStartSeasonalDay()
        endSeasonalMonth   = self.getEndSeasonalMonth()
        endSeasonalDay     = self.getEndSeasonalDay()
        speciesName        = self.getSpeciesName()
        family             = self.getFamily()
        order              = self.getOrder()
        commonNameSearch   = self.getCommonNameSearch()
        conservationStatus = self.getConservationStatus()

        # Taxonomy: use only the most specific level that has been set
        if speciesName != "":
            taxonomyLabel = speciesName
        elif family != "":
            taxonomyLabel = family[0:family.index("(") - 1] if "(" in family else family
        elif order != "":
            taxonomyLabel = order[0:order.index("(") - 1] if "(" in order else order
        else:
            taxonomyLabel = ""

        windowTitle = taxonomyLabel

        if commonNameSearch != "":
            windowTitle = windowTitle + "; Search: " + commonNameSearch

        if conservationStatus != "":
            windowTitle = windowTitle + "; " + conservationStatus

        # Location: the filter carries at most one active level
        if locationName != "":
            if locationType == "Region":
                locationName = db.GetRegionName(locationName)
            if locationType == "Country":
                locationName = db.GetCountryName(locationName)
            if locationType == "State":
                locationName = db.GetStateName(locationName)
            windowTitle = windowTitle + "; " + locationName

        if startDate != "":
            dateTitle = startDate + " to " + endDate
            if startDate == endDate:
                dateTitle = startDate
            windowTitle = windowTitle + "; " + dateTitle

        if not ((startSeasonalMonth == "") or (endSeasonalMonth == "")):
            monthRange = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
            rangeTitle = (monthRange[int(startSeasonalMonth)-1] + "-" + startSeasonalDay +
                          " to " + monthRange[int(endSeasonalMonth)-1] + "-" + endSeasonalDay)
            windowTitle = windowTitle + "; " + rangeTitle

        if windowTitle == "":
            windowTitle = "All species, locations, and dates"

        if windowTitle[0:2] == "; ":
            windowTitle = windowTitle[2:]

        return windowTitle

    def describeMedia(self):
        """Return a human-readable summary of this filter's Media Filter
        settings, joined with "; " like describeScope, or "" when none are set.
        Shared by window titles (buildWindowTitle) and the third header line of
        the text reports (MainWindow.SetChildDetailsLabels), so both read alike.
        Values appear as the Media Filter combos show them, with a unit or
        label added where a bare number would be ambiguous ("f/5.6", "ISO 800",
        "Photo rating 4 to 5")."""

        def _range(lo, hi, fmt=lambda v: v):
            if lo != "" and hi != "":
                return fmt(lo) if lo == hi else fmt(lo) + " to " + fmt(hi)
            if lo != "":
                return fmt(lo) + " or more"
            if hi != "":
                return fmt(hi) + " or less"
            return ""

        def _fNumber(v):
            v = str(v)
            return v if v.lower().startswith("f") else "f/" + v

        parts = []

        def _add(text, label=""):
            if text:
                parts.append(label + text)

        presence = {"Has photo":        "Sightings with photos",
                    "No photo":         "Sightings without photos",
                    "Photographed":     "Photographed species",
                    "Not photographed": "Unphotographed species",
                    "Recorded":         "Recorded species",
                    "Not recorded":     "Unrecorded species"}

        # Photos
        _add(presence.get(self.sightingHasPhoto, self.sightingHasPhoto))
        _add(presence.get(self.speciesHasPhoto, self.speciesHasPhoto))
        _add(_range(self.startRating, self.endRating), "Photo rating ")
        _add(self.camera)
        _add(self.lens)
        _add(_range(self.startShutterSpeed, self.endShutterSpeed,
                    lambda v: str(v) + " s"))
        _add(_range(self.startAperture, self.endAperture, _fNumber))
        _add(_range(self.startFocalLength, self.endFocalLength))
        _add(_range(self.startIso, self.endIso), "ISO ")

        # Recordings
        _add(presence.get(self.speciesHasRecording, self.speciesHasRecording))
        _add(_range(self.startRecordingRating, self.endRecordingRating),
             "Recording rating ")
        _add(self.channels)
        _add(_range(self.startDuration, self.endDuration))
        _add(_range(self.startSampleRate, self.endSampleRate))
        _add(", ".join(self.bitDepths))
        _add(self.device)
        _add(self.microphone)

        return "; ".join(str(p) for p in parts)


    def buildWindowTitle(self, prefix, db, count=None, countUnit=""):
        """Return a descriptive MDI child window title for this filter.

        Taxonomy: shows only the most specific level set — species, then family,
        then order.  Location: shows only the single active level (the filter
        only ever carries one at a time).  An optional count and unit label are
        appended in parentheses, e.g. "(42 Species)".  Any Media Filter
        settings follow the sighting scope, before the count, since every
        report that takes this filter narrows its results by them too.
        """
        windowTitle = self.describeScope(db)
        media = self.describeMedia()
        if media:
            windowTitle = windowTitle + "; " + media
        countSuffix = " (" + str(count) + (" " + countUnit if countUnit else "") + ")" if count is not None else ""
        return prefix + ": " + windowTitle + countSuffix


    def debugAll(self):
        returnString = (
            "locationType: " + self.locationType + '   ' +
            "locationName: " + self.locationName + "   " +
            "startDate: " + self.startDate + "   " +
            "endDate: " + self.endDate + "   " +
            "time: " + self.time + "   " +
            "startSeasonalMonth: " + self.startSeasonalMonth + "   " +
            "startSeasonalDay: " + self.startSeasonalDay + "   " +
            "endSeasonalMonth: " + self.endSeasonalMonth + "   " +
            "endSeasonalDay: " + self.endSeasonalDay + "   " +
            "checklistID: " + self.checklistID + "   " +
            "speciesName: " + self.speciesName + "   " +
            "family:" +self.family + "   " + 
            "speciesList:"
            )
        return(returnString,  self.speciesList)
