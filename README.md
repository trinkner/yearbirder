<table><tr>
<td><img src="icons/Yearbirder_Icon_1024.png" alt="Yearbirder" height="120"></td>
<td><img src="src/readme_photos/demo_Lists.png" alt="Lists" height="120"></td>
<td><img src="src/readme_photos/demo_Reports1.png" alt="Reports" height="120"></td>
<td><img src="src/readme_photos/demo_Graphs1.png" alt="Graphs" height="120"></td>
<td><img src="src/readme_photos/demo_Maps1.png" alt="Maps" height="120"></td>
<td><img src="src/readme_photos/demo_Photos1.png" alt="Photos" height="120"></td>
<td><img src="web/images/demo_Recordings.png" alt="Recordings" height="120"></td>
<td><img src="src/readme_photos/demo_CommunitySightings.png" alt="Community Sightings" height="120"></td>
</tr></table>

# Yearbirder

**Current release: v2.18** (October 2026)

A desktop application for exploring and analyzing your personal [eBird](https://ebird.org) data, bird photos, and sound recordings.

Yearbirder lets you filter, browse, and visualize your personal eBird sightings in ways the eBird website does not — across every location, species, date, and season in your personal history. If you photograph or record birds, Yearbirder catalogs that media alongside your sightings: browse and rate your photos, study your recordings as spectrograms with synchronized playback, and filter both by the same criteria as your sightings.

Full version history and downloads: [yearbirder.org](https://yearbirder.org)

---

## What's New in v2.27

- **Trip Report** — new Countries, States and Counties tabs show the species seen in each region and those seen only there; a new Statistics tab summarizes the trip. Create PDF includes all four.
- **Filter menus** — right-click menus throughout Yearbirder name what they set, such as “Set Sighting Filter to Guatemala”.
- **Location window** — opens on the Species tab; the Statistics tab moved to the right end.
- **Fixes** — Community Sightings, Notable Sightings, regional species lists and the Hotspot Map now use counties outside the US, such as Hampshire, instead of the whole state; the Sightings Explorer no longer crashes on macOS; the Species Gallery counts full species, matching Date Totals; in a full-screen enlargement, a cursor hidden with F7 stays hidden while zooming and panning; browse windows sorted by rating re-sort when a rating changes in an enlargement.

## What's New in v2.26

- **Dependencies** — updated dependency software packages to December 2026 releases for security and bug fixes; macOS 14.4 or later is now required.
- **Fixes** — on macOS, the first launch of Yearbirder no longer shows a “Data Access Blocked” notification. A third-party component Yearbirder uses to display web pages looked in Google Chrome’s folders for a feature Chrome uses to play copy-protected video; macOS blocked it, so no Chrome data was read. Yearbirder doesn’t need that feature, and the search is now turned off.

## What's New in v2.25

- **Conservation status** — updated to the 2026 IUCN Red List from BirdLife International's Version 11 checklist; about 100 more species now show a status.
- **PDF file names** — Save as PDF suggests a file name built from the report type, place, species and date, and opens in the folder you last saved to.
- **Photos in shooting order** — Manage Photos and the Animated Sequence Map show photos in the order they were taken, rather than just the order of their associated checklists.

## What's New in v2.24.1

- **Fixes** — on macOS 26.7.3, Yearbirder no longer crashes when the pointer passes over the left end of the toolbar or over certain web pages.

## What's New in v2.24

- **User Interface** — added window type to window headers.
- **Statistics follows the filters** — opened from the Reports menu, the Statistics report now follows the Sighting Filter and Media Filter. The copy shown at startup still covers all your data.
- **Location statistics** — the Location window opens on a new Statistics tab, showing the Statistics report for that one place.
- **Fixes** — saved PDFs print their text in black again instead of a washed-out gray.

## What's New in v2.23

- **Fixes** — fixed a bug that caused crashes on macOS 26.7.3; closing a maximized window restores the earlier window layout; Rename Media lists only the media kind the Media Filter selects.

## What's New in v2.22

- **Conservation status from BirdLife** — status now comes from BirdLife International, the Red List authority for birds, and covers far more eBird species. A color-coded circle shows the category in the Individual window and in a new Status column in the Species list, which sorts the most threatened first.
- **Conservation Status filter** — the Sighting Filter limits any report to one IUCN Red List category, or to all threatened species (Critically Endangered, Endangered and Vulnerable).
- **Media counts in the lists** — the Species and Locations lists gain Photos and Recordings columns that follow the filter; double-click a count to open those files in Browse Grid. A single checklist gains Photos and Recordings buttons.
- **Checklists list tallies** — a Tallies column sums the birds counted, and Species counts only the species that match the filter.
- **Locations list** — Country, State and County columns, any of which a right-click sets as the filter.
- **Regions follow the eBird Glossary** — eBird’s listing regions match its own definitions, the ABA Area includes Hawaii, and new regions include the Middle East, Indian Subcontinent, Southeast Asia, Sub-Saharan Africa, Western Palearctic, Neotropics and Nearctic.
- **Startup windows** — a new Preferences tab chooses which windows open at startup: Lifelist, Statistics, Date Totals and Location Totals.
- **Close All Windows shortcut** — ⌥⌘W on the Mac, Ctrl+Shift+W on Windows.
- **Fixes** — data files with sightings in Bermuda, the Falklands or St Helena load; Belize, Martinique, Turks and Caicos, Russia, Cuba, the US Virgin Islands and nine African countries fall in the right regions; whole-country locations no longer show a bare state code such as “CR-”; Manage Photos and Manage Recordings warn before discarding edits to cataloged media; closing the media catalog closes every media window; the Compare Lists cards are shorter; the Location Totals window shows its icon; the Windows menu bar text is larger.

## What's New in v2.21

- **2026 eBird taxonomy** — bundled, with banding codes rebuilt from the latest IBP list. Species eBird has split and IBP has not yet show their eBird entry code.
- **Unattached Media** — a new File menu command lets the user reattach photos and recordings left behind when eBird renames or splits a species, suggesting the likely new species for each.
- **Conservation status** — the Individual window shows each species’ IUCN Red List category from BirdLife International, and gains Birds of the World and IUCN Red List buttons.
- **Stay signed in** — sign-ins to Birds of the World and other sites opened from Yearbirder now last between sessions.
- **Subspecies media** — photos and recordings can be assigned to a sighting’s subspecies group.
- **Recordings reports** — Recordings Overview, Recording Gear and Time of Day, matching the photo reports.
- **Set the filter by right-clicking** — countries, states, counties, locations, dates and species in the Individual and Location windows.
- **PDF footers** — every saved PDF shows the Yearbirder version, the date and page numbers.
- **Fixes** — the Photographed and Recorded filters include slash taxa; Enlargements show a renamed file’s new name and follow a reassigned photo; open Individual windows pick up media changes; untimed checklists appear in the Manage Photos and Manage Recordings picker; community map location dots open reports over the map’s date range; the Species List’s Find box no longer clips letters; Photo Overview is renamed Photos Overview.

## What's New in v2.20

- **Hotspot maps** — now allow display of states (previously just counties), and country maps for small countries that do not have state-level regions.
- **Photo and recording details panes** — now list the media's region after the location.
- **Fixes** — on Windows, state and province names with accented characters are no longer mangled; “Family” is spelled correctly on the Sighting Filter; Check for Updates opens the download page rather than the GitHub release, so Microsoft Store users are not offered an installer that would sit alongside the copy they already have.

## What's New in v2.18

- **Shaded region maps for Europe** — thirteen European countries now map by their own administrative regions (French régions, Italian regioni, Spanish comunidades and the rest), alongside the existing US, Canadian, Indian and British maps. A continent menu groups them, and a toggle inside the map switches between shading by species count and by checklist count.
- **Photo statistics** — new **Birding Statistics** and **Technical Statistics** submenus under Photos: totals per species and per time period, coverage of the species you have seen, and the camera settings you actually shoot at — ISO, shutter speed, aperture and focal length, against photo count or average rating. Two-setting charts plot one against another with dot size for quantity and color for average rating; clicking a dot opens a Browse Grid of exactly those photos. Every report respects the current filter.
- **Your media catalog is safer** — compacting now happens only when you ask for it, and tells you first if any media is attached to sightings the open eBird data file does not contain, listing them with their dates and locations and keeping them unless you say otherwise. The same check guards Backup, so a backup can never come out smaller than the catalog it was made from.
- **More in the Trip Report** — the Dates tab lists the species seen only on the selected date, and hovering a location dot on the trip map shows the species recorded there.
- **Media files match the names birders type** — filename matching accepts four-letter alpha codes, including both valid forms for hyphenated names, so COWP and CWPI both find Common Wood-Pigeon.
- **Fixes** — switching off a Bluetooth headset mid-playback no longer crashes the app; By Year and By Month lists carry their counts; Manage Photos redraws its Remove and Skip boxes; maximized windows are no longer shrunk by new content.

## What's New in v2.17

- **Sort photos and recordings by season** — a new **Seasonal Date** sort orders your media by where in the year it was taken, ignoring the year, so several springs of the same species sit side by side. The same ordering the lists offer on their date columns, now a sort key.
- **The date on every grid card** — Browse Grid shows each photo's and recording's capture date beneath the species name.
- **Sort direction moved to the right** — Ascending and Descending sit at the right-hand end of the browse banner, separated from the sort keys.
- **What's New, in the app** — a What's New item joins the User Guide menu, showing the notes for the version you are running rather than the newest published, so it never describes features your build lacks.
- **The User Guide is on the web** — the complete guide now lives at [yearbirder.org/guide](https://yearbirder.org/guide/), readable and searchable without opening the app.

## What's New in v2.16

- **Big Report is now the Trip Report** — same report, a name that says what it is for: **Reports → Trip Report** or the **Trip Report** toolbar button.
- **A day-by-day Itinerary** — a new **Itinerary** tab retells a trip in the order you birded it: checklists grouped by date, each stop with its time, location, protocol, duration, distance, and comments beside the species recorded there. The **Map** tab numbers each location by the order you first birded it, to match.
- **A redesigned Trip Report PDF** — a title block, summary strip, banded sections, striped tables, the Itinerary as its own section, and a footer with the date and page number on every page. The map no longer prints with blank patches, and the Species table prints the count, first date, and last date under the right headings.
- **Much better species guesses from file names** — file names are read word by word, weighting the words that tell a checklist's birds apart, so `LincolnSparrow` is no longer read as a House Sparrow. Typos such as `Linclon` are forgiven, a tie leaves the species for you to choose, and American Goldfinch photos are no longer read as Canada Goose (whose code CANG hides inside "AmeriCANGoldfinch").
- **See how sure a guess is** — Add and Manage Photos and Recordings color a suggested species **green** for an exact code or name match and **amber** for a partial or typo-corrected one.
- **Search by banding code** — `b:OSFL` in **Name Search** finds the Olive-sided Flycatcher, alongside `s:` for scientific names.
- **Interface refinements** — slimmer drop-down arrows throughout, Sighting Filter date fields that match the menus beside them, and photo and recording browsers that open sized to fit a small set of results.

## What's New in v2.15

- **Record which microphone you used** — no recorder writes the microphone into an audio file, so the one piece of gear you most want to filter by was the one piece Yearbirder could never know. Define your **rigs** in **Preferences → Recording Gear** — each a recording device paired with a microphone — then assign one to your recordings in **Add Recordings** or **Manage Recordings**. A batch bar sets a whole window of recordings at once, and the Media Filter gains a **Microphone** setting.
- **Correct a recording device your file names wrongly** — assigning a rig sets both the device and the microphone, so you can put right a file that names its recorder incorrectly. Yearbirder never modifies your audio files, only its own catalog, and **Use each file's original metadata** restores both fields.
- **Better species guesses from file names** — a banding or eBird code now outranks a chance word match, so `BHGR_BoulderCommunityGarden` is read as a Black-headed Grosbeak rather than a Common Grackle matched on the "Comm" of "Community".
- **The Explorer remembers where you were** — the Community Sightings Explorer reopens on the region and past-days setting you last used, and a **My County** button jumps to your home county.

## What's New in v2.14

- **Open a hotspot's sightings from the map** — clicking a dot on the Hotspot Map now opens an **All Community Sightings** report for that hotspot, instead of doing nothing. Hovering still shows the hotspot's name, species count and last observation date. The same fix revives click-through on the species maps.

## What's New in v2.13

- **Sort dates by day of year** — right-click any date column header and choose **Sort by day of year (seasonal)** to order rows by where each date falls in the year, ignoring the year: every January date first, every December date last. Sort your species by **First** this way and they lay themselves out in the order they arrive through the season. Available on every date column in the Species, Locations, Checklists and Find Results lists, and on Date Totals.
- **Street maps no longer watermarked** — the previous tile service began requiring a paid key and stamping "API KEY REQUIRED" across every map. Street maps now come from Esri, the same provider that has always supplied the satellite view. Nothing to set up.
- **Edit a photo's assignment from the Enlargement view** — right-click a photo and choose **Edit species or location assignment…** to open Manage Photos on just that photo, instead of hunting for it among everything else.
- **Return to a full-screen photo** — switching to another app while viewing a photo or recording full screen and switching back now returns you to what you were looking at, rather than to the main window.

## What's New in v2.12

- **Sort photos and recordings in either direction** — **Ascending** and **Descending** buttons join the four sort options in both browse views, so you can see your newest photos first or work up from your lowest-rated recordings.
- **Spectrograms on the recording growth curve** — hovering a point on `Recordings → Recorded Species Growth Over Time` shows a spectrogram of each species first recorded that day; clicking opens those recordings in a Browse Grid, ready to play.
- **My County and My Patch always available** — the quick-jump buttons now sit at the top of the Sighting Filter whether or not they are set, and offer to take you to Preferences to set them.
- **Lists show their sort column** — list windows open with the sort arrow visible on the column they are already sorted by.

## What's New in v2.11

- **Browse Grid for photos and recordings** — `Photos → Browse Grid` and `Recordings → Browse Grid` lay your media out as a grid instead of one card per row, for filtered results too large to scan a row at a time. Recording cells keep their own **Play** button and scrubber, so you can audition without leaving the grid.
- **Two browse views** — the original browsers are renamed **Browse Cards**; both views share the same four sorting options, Slideshow button, and live updates. The Photos and Recordings toolbar buttons open the grid views.
- **macOS app icon** — now matches the size and rounded-square shape of other apps in the Dock and ⌘-Tab switcher.

## What's New in v2.10

- **Instant previews for new recordings** — spectrogram views are prepared when a recording is added, so it opens immediately in the browser and enlargement view.
- **Compact catalog and cache** — a new command tidies the media catalog and sweeps cached previews that no longer belong to it; removing media frees its cache automatically.
- **Past-days slider in the Community Sightings Explorer** — set how many days of eBird history the community reports cover, from one day to a full month.
- **Filter-aware refresh** — re-reading technical data from your files honors both the Sighting and Media filters, preserving each item's rating and notes.
- **Navigation conveniences** — double-click an enlarged photo to return to best fit; the space bar toggles playback in a recording enlargement; setting only the top of a rating range fills in the bottom.

## What's New in v2.0

- **Sound recordings** — Yearbirder now manages your bird recordings alongside your photos. Add WAV files to your media catalog, browse them as spectrograms with built-in playback, and study any recording in a full **Recording Enlargement** view with continuous zoom, frequency-range, and contrast controls. A **Recordings** menu provides charts, maps, and galleries mirroring the photo reports.
- **Notes on photos and recordings** — attach free-text notes to any item, saved in your media catalog alongside the rating.
- **Audio calibration** — correct for Bluetooth or interface latency so the spectrogram's playback cursor stays aligned with what you hear.
- **My County and My Patch** — quick-jump buttons that set the Sighting Filter to your saved county or regular birding location.

Later 2.0x releases refined this work; see the [full version history](https://yearbirder.org/history).

## What's New in v1.50

- **Community → Species List** — The former "Regional Taxonomy" report has been renamed **Species List** and is now at **Community → Species List**.
- **Species List in Community Sightings Explorer** — The Explorer now includes a **Species List** button. Opens the eBird species checklist for the selected region with seen/photo badges reflecting only your own sightings in that country or state; no badges are shown for regions where you have no sightings.
- **Satellite and Reset controls on Location and Trip Report maps** — The map tab in the Location window and the Trip Report window now has the same **Satellite/Map** toggle and **Reset** button found on all other Yearbirder maps.
- **User Guide keyboard shortcut** — Press **Cmd-?** (Mac) or **F1** (Windows/Linux) to open the User Guide.
- **eBird button on checklists** — The Checklists List now has a green **eBird** button on every row that opens that checklist on the eBird website. A matching button appears in the sidebar when viewing a single checklist's species list. Requires an eBird API key.
- **Statistics — file date information** — The Statistics report now shows the download date of your eBird data file and the time of your most recent sighting at the bottom of the sightings column. When a media catalog is open, the date the catalog was last updated appears at the bottom of the photos column.

## What's New in v1.492

- **Windows: eBird API fixed** — Resolved a Windows-only issue where all Community features silently failed to contact the eBird API in the installer build due to SSL certificate handling in the bundled runtime.
- **Windows: map tile backgrounds fixed** — Resolved a Windows-only issue where sightings maps, hotspot maps, animated maps, and choropleth maps showed a plain gray background instead of the map tile layer.

## What's New in v1.49

- **Community menu** — A new **Community** menu consolidates the reports that contact eBird's servers: Regional Taxonomy, Notable Community Sightings (Past 3 days), All Community Sightings (Past 3 days), Hotspot Map, and Community Sightings Explorer. All community features require a free eBird API key (set in Preferences).
- **Hotspot Map** — A new **Community → Hotspot Map** command displays all public eBird hotspots in the selected region as bubble markers, with each bubble sized by checklist count. Also accessible from the Community Sightings Explorer. Requires an eBird API key.
- **Species List** — The former “Regional Species” report was renamed and moved to **Community → Species List** (previously “Regional Taxonomy”). When a specific eBird location is selected in the Sighting Filter, the report queries that exact location’s species list. Private locations are automatically detected and labeled “(Personal Location)” in the report header.
- **”(Past 3 days)” labeling** — The Notable Community Sightings and All Community Sightings menu items and Explorer buttons now include “(Past 3 days)” to make the reporting window explicit.
- **Single-location All Community Sightings** — When a specific location is selected, the All Community Sightings report now shows **All-time List** and **Map** buttons in the header, opening the Species List and Hotspot Map respectively for that location — even when no checklists have been submitted in the past three days.
- **Community Sightings Explorer** — Now includes a **Hotspot Map** button alongside the existing Notable and All Community Sightings buttons.
- **Photo Filter keyboard shortcut** — Press **Cmd-P** (Mac) or **Ctrl-P** (Windows) to show or hide the Photo Filter panel.
- **Badge display fixes** — Corrected several bugs where Life, State, County, and Year badges on the Notable Community Sightings and All Community Sightings reports showed incorrect results, including cases where the wrong region's data was used to evaluate firsts.

## What's New in v1.48

- **Community Sightings Explorer** — A new **Community Sightings Explorer…** window lets you browse Notable and All Community Sightings for any region in the world, independently of the Sighting Filter. Pick a country, then optionally a state/province and county from cascading drop-downs (countries are loaded from the eBird API with United States and Canada sorted to the top). Requires a free eBird API key.
- **Clickable species names in community reports** — In both the Notable Community Sightings and All Community Sightings reports, clicking a species common name (shown in blue) opens an **Individual Species** window for that species. If the species is not in your own data, clicking it does nothing. Hybrid species names remain non-clickable.
- **Lifer sort fixed in All Community Sightings** — Life-bird species are now sorted correctly in taxonomic order in the All Community Sightings report. Previously, lifers sorted to the bottom of the list due to a missing taxonomic order lookup.
- **Removed redundant Reports count** — The All Community Sightings header no longer shows a Reports count (which always equalled the species count, since the eBird API returns one entry per species).

## What's New in v1.47

- **Regional Taxonomy report** — Generates an interactive species checklist for the currently selected region using live eBird API data. Seen species are marked with a checkmark; unseen species appear in gray. When a media catalog is open, a blue dot marks each species you have photographed. Filter buttons let you focus on seen, unseen, photographed, or not-yet-photographed species. Requires a free eBird API key (set in Preferences).
- **eBird API key in Preferences** — A new field in Preferences stores your personal eBird API key, required for community reports. Get a free key at [ebird.org/api/keygen](https://ebird.org/api/keygen).
- **Notable Community Sightings** — **Community → Notable Community Sightings (Past 3 days)** queries the eBird API for species flagged as notable in the selected region over the past three days, sorted taxonomically. Color-coded badge bubbles mark Life, State, County, and Year firsts relative to your data. Click **+** to expand each species’ checklist entries; duplicate entries (same location, time, and observer) are removed automatically. Hybrid species appear in gray without badges. Requires an eBird API key.
- **All Community Sightings** — **Community → All Community Sightings (Past 3 days)** shows every species reported in the selected region over the past three days, one row per species showing the most recent sighting. An **All Locations** button opens a new window listing all sightings of that species across the region. The same taxonomic ordering, badge bubbles, and filter bar from Notable Sightings apply here too. Requires an eBird API key.

## What's New in v1.44

- **Animated First Sightings Map** — a new animated map that plays back the first sighting of each species under the current filter; unlike the Animated Lifer Map (which always shows life lifers), this map respects your active filter, so you can watch your county firsts, year firsts, or any filtered species list accumulate chronologically
- **Animated map tooltips** — during playback of either animated map, a tooltip tracks each newly plotted species, showing its name, rank, date, and location
- **Fix** — crash in Animated Sequence Map with large photo collections

## What's New in v1.41

- **Media catalog safeguards** — a series of fixes prevents accidental data loss when opening, switching, or closing media catalogs; the app now guards against overwriting an existing catalog when a new eBird data file is opened
- **No catalog, no problem** — adding photos without a catalog open now prompts you to create one before saving; if you cancel, your in-progress work is preserved and you can try again
- **Unsaved-changes protection** — closing the Manage Photos window or the media catalog while changes are pending now asks whether to save or discard, rather than silently discarding
- **Catalog-switching guard** — opening a different media catalog while Manage Photos is open is blocked to prevent conflicts; switching catalogs with unsaved changes prompts to save first
- **CSV catalogs must be converted** — legacy CSV media catalogs must now be converted to the new `.jsonl` format before they can be used; the app guides you through the conversion and will not open a CSV without it
- **Default catalog tracking fixed** — declining "Set as default catalog?" now correctly preserves the previous default; the Preferences dialog always shows the stored default rather than the currently open catalog
- **Menu visibility** — the Photos menu, Close eBird Data File, and catalog-related File menu items are now shown and hidden based on what is actually open, reducing clutter

## What's New in v1.4

- **eBird species code in Rename Photos** — the Species Name Format picker now includes *eBird Species Code* (e.g. `gretit1`) alongside Common Name and Scientific Name
- **Smarter photo-to-species matching** — when adding photos to the catalog, filename matching now checks eBird codes, BBL banding codes, common names, and scientific names as substrings, handling arbitrary filename patterns from any camera or workflow; previously only whole-word token matching was used
- **Duration-aware checklist matching** — photo EXIF timestamps are now matched to the checklist whose *window* (start time + duration) is closest, so a photo taken mid-checklist correctly matches that checklist rather than the next one to start
- **Sighting Filter** — the filter panel is now labeled *Sighting Filter* to distinguish it from the Photo Filter
- **Chart names updated** — photo-related charts are now named *Families & Orders by Photos*, *Total Photos*, *New Species Photographed Each Year*, and *Photographed Species Growth Over Time*

---

## Features

- **Species, Locations, and Checklists lists** — sortable, filterable tables of your sightings
- **Individual Species window** — full sighting history, location and year breakdowns, monthly patterns, and photo thumbnails for any species
- **Location window** — complete sighting history for a single location, with species list, yearly and monthly breakdowns, and a map showing the site
- **Date Totals** — species counts by year, month, and individual date
- **Location Totals** — species counts by region, country, state, county, and named location
- **Powerful filter panel** — filter everything simultaneously by region, country, state, county, location, taxonomic order, family, species, date range, and seasonal range; the Date Options picker includes a **Select Year** mode that reveals a second dropdown listing every year in your data, so you can filter to any specific calendar year in one step
- **Trip Report** — comprehensive multi-tab report combining species, dates, locations, and checklists
- **Compare Lists** — compare any two species lists side by side
- **Species List** — interactive regional species checklist from the eBird API showing seen/unseen status and, when a media catalog is open, photographed status; filter by seen, unseen, photographed, or not-yet-photographed. When a specific location is selected, queries that location directly; private locations are labeled "(Personal Location)"
- **Hotspot Map** — map of public eBird hotspots in the selected region, with bubbles sized by checklist count; accessible from the Community menu or the Community Sightings Explorer
- **Community Sightings Explorer** — browse Notable and All Community Sightings, open a Species List, or open a Hotspot Map for any country, state/province, or county worldwide, independently of the Sighting Filter; country list loaded live from the eBird API with US and Canada at the top
- **Notable Community Sightings** — live eBird report of species flagged as notable in the selected region over the past three days; Life/State/County/Year badge bubbles highlight firsts relative to your data; collapsible checklist entries; duplicate entries removed automatically; click any blue species name to open an Individual Species window
- **All Community Sightings** — live eBird snapshot of every species reported in the selected region in the past three days; one row per species showing the most recent sighting; All Locations button for per-species detail; same taxonomic ordering and badge bubbles as the Notable report; click any blue species name to open an Individual Species window
- **Graphs** — fourteen chart types:
  - *Total Species Bar Graph* — species count per year
  - *Cumulative Species Curve* — cumulative species seen over time
  - *Species Heatmap* — species count by month and year
  - *Species Accumulation* — new species added each year vs. repeats
  - *Top Locations* — top 20 locations by species count
  - *Checklist Scatter* — duration vs. species count per checklist, colored by season
  - *Locations by Species & Checklists* — locations plotted by species count vs. checklist count
  - *Species by Locations & Count* — species plotted by distinct location count vs. individual count
  - *Phenology Chart* — sighting dates by day-of-year across years
  - *First of Year Chart* — first sighting of each species per year, plotted by month
  - *Last of Year Chart* — last sighting of each species per year, plotted by month
  - *Pie Chart by Species* — species count by taxonomic family or order
  - *Pie Chart by Individual Tallies* — individual bird count by taxonomic family or order
  - *Locations by Checklists* — checklist count by location as a pie chart
  - *YTD Reports* — horizontal bar charts comparing year-to-date species, locations, checklists, and photographs across all years in your data
- **Maps** — nine interactive map types:
  - *Locations Map* — all your sighting locations plotted on a zoomable map
  - *Animated Lifer Map* — watch your life list build up chronologically, dot by dot
  - *Animated First Sightings Map* — like the Lifer Map but filter-aware; animate county firsts, year firsts, or any filtered species list
  - *Effort Map by Time* — bubble map sized by cumulative birding time per location
  - *Effort Map by Checklists* — bubble map sized by checklist count per location
  - *Species Total Map* — bubble map sized by species total per location
  - *Individuals Total Map* — bubble map sized by individual bird count per location
  - *Choropleth by Species* — US states, US counties, Canada, India, Great Britain, and world countries shaded by species count
  - *Choropleth by Checklists* — same regions shaded by checklist count
- **Photos** — associate your JPEG bird photos with your sightings; browse, filter, and rate them by camera, lens, aperture, shutter speed, focal length, and ISO; **File → Open Media Catalog** defaults to the media catalog directory stored in Preferences
  - *Browse Photos* — thumbnail gallery of every photo matching the current filter, sortable by taxonomy, date, rating, or name
  - *Species Gallery* — one best-rated photo per species, arranged in taxonomic order; click any tile to see all photos of that species
  - *Geolocated Photos* — geotagged photos plotted on a clustered interactive map; hover for a thumbnail preview, click to open the full enlargement
  - *Batch Edit Photos* — edit species, date, time, location, or rating for multiple photos at once
  - **Adding photos** — when adding photos to the catalog, Yearbirder automatically suggests the species by matching the filename against the closest checklist using the EXIF timestamp; matching checks eBird species codes (e.g. `gretit1`), BBL banding codes, common names, and scientific names as substrings, handling arbitrary filename patterns from any camera or workflow
  - **Rename Photos** — batch-rename photo files using configurable components including date, time, species name, and location; the species name component supports **Common Name**, **Scientific Name**, or **eBird Species Code** format
- **Print and PDF export** — export any window to the printer or a PDF file

---

## Download

**macOS** — download the signed and notarized `Yearbirder_v2.18.dmg` from the [Releases page](https://github.com/trinkner/yearbirder/releases/latest), open it, and drag Yearbirder to your Applications folder.

**Windows** — download the installer from [yearbirder.org/download](https://yearbirder.org/download) and run it.

Both are also linked from [yearbirder.org](https://yearbirder.org).

---

## Requirements

Only needed if you run Yearbirder from source — the macOS and Windows downloads
above are self-contained and need no Python installation.

- Python 3.12 or later (download from [python.org](https://www.python.org/downloads/))
- macOS 14.4 or later, or Windows 10/11
- [PySide6](https://pypi.org/project/PySide6/) — Qt 6 bindings (LGPL); supplies the UI, the embedded maps (Qt WebEngine), and audio playback (Qt Multimedia)
- [folium](https://pypi.org/project/folium/) — interactive maps
- [matplotlib](https://pypi.org/project/matplotlib/) — charts
- [numpy](https://pypi.org/project/numpy/) — chart and spectrogram math
- [natsort](https://pypi.org/project/natsort/) — natural sort ordering
- [piexif](https://pypi.org/project/piexif/) — reads and writes photo EXIF data
- [soundfile](https://pypi.org/project/soundfile/) — decodes WAV recordings
- [soxr](https://pypi.org/project/soxr/) — high-quality resampling for playback

Two further packages are optional. Yearbirder runs without them, with a small
loss of function:

- [mutagen](https://pypi.org/project/mutagen/) — reads ID3 date/time tags embedded in WAV recordings by some recorders; without it those recordings fall back to their checklist's date
- [certifi](https://pypi.org/project/certifi/) — CA bundle for the eBird API calls; without it the system trust store is used instead

After installing Python, install the dependencies with:

```
pip install -r requirements.txt
```

`requirements.txt` pins every library to the exact version the released apps
are built with. On macOS, `./make_venv.sh` creates a ready-to-use environment
from it in `venv/` (or `./make_venv.sh venv-new` to build one alongside).

Both the macOS app and the Windows installer are built with Python 3.14.

---

## Running Yearbirder

```
python3 yearbirder.py
```

---

## Getting Your eBird Data

1. Go to [https://ebird.org/downloadMyData](https://ebird.org/downloadMyData)
2. Click **Request My Observations**
3. eBird will email you a link to download a `.csv` file containing your complete sightings history
4. In Yearbirder, click **File → Open** and select that file — if you have set a default eBird data folder in Preferences, the dialog will open there automatically

---

## Building a Standalone App (macOS)

Yearbirder uses [PyInstaller](https://pyinstaller.org) to create a distributable `.app` bundle. From the project root directory:

```
pyinstaller Yearbirder.spec
```

The finished app will be in `dist/Yearbirder.app`.

---

## License

Yearbirder is free, open-source software licensed under the [GNU General Public License v3](https://www.gnu.org/licenses/gpl-3.0.html).

### Third-party data

Some data files in `src/` are not Yearbirder's own work and are **not** covered by the GPL. Each keeps its own terms:

- **`src/RedList_data.csv`** holds 2026 IUCN Red List categories from BirdLife International (2026), *BirdLife International digital checklist of the birds of the world*, Version 11, downloaded from the [BirdLife DataZone](https://datazone.birdlife.org/about-our-science/taxonomy) and redistributed with BirdLife's written permission (October 2026). It is **not** openly licensed: permission covers its use in Yearbirder only, so do not reuse it elsewhere without asking BirdLife. It keeps three fields per species (eBird species code, Red List category, BirdLife SIS ID), made by `build_redlist_data.py`, which matches eBird species to BirdLife's by scientific name and by species-code-to-SIS-ID links first taken from *AviList: The Global Avian Checklist*, v2026, © 2026 by the AviList Core Team ([doi.org/10.2173/avilist.v2026](https://doi.org/10.2173/avilist.v2026)), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **`src/eBird_Taxonomy_*.csv`** is the eBird taxonomy, built from the eBird API by `build_taxonomy.py`. eBird data is provided by the Cornell Lab of Ornithology; see the [eBird Terms of Use](https://www.birds.cornell.edu/home/ebird-api-terms-of-use/).
- **`src/eBird_BBLCodes.csv`** holds the four-letter alpha codes published by [The Institute for Bird Populations](https://www.birdpop.org/pages/birdSpeciesCodes.php), matched to eBird's names by `build_bbl_codes.py`.

Yearbirder is not affiliated with or endorsed by BirdLife International, the IUCN, AviList, the Cornell Lab of Ornithology or The Institute for Bird Populations.

Created by Richard Trinkner.
