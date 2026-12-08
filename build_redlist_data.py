#! /usr/bin/env python
"""Build src/RedList_data.csv — IUCN Red List categories keyed to eBird's taxonomy.

This is a BUILD-TIME script, not part of the app.  Run it by hand when BirdLife
publishes a new checklist (each year, with the IUCN Red List update) and again
whenever the bundled eBird taxonomy file changes.  It needs one package the app
itself does not (install it into a throwaway venv, not Yearbirder's):

    python3 -m venv /tmp/ybbuild && /tmp/ybbuild/bin/pip install openpyxl
    /tmp/ybbuild/bin/python build_redlist_data.py HBW-BirdLife-checklist.xlsx
    /tmp/ybbuild/bin/python build_redlist_data.py species-filter-results.zip \\
        AviList-v2026-...-extended-version.xlsx

Sources:
  * BirdLife's species data, in either of two forms:
      - the HBW and BirdLife digital checklist (.xlsx, from the taxonomy page,
        https://datazone.birdlife.org/about-our-science/taxonomy), one row per
        species with "<year> IUCN Red List category" and SISRecID columns and
        a row per subspecies (skipped).  Version 11 (2026) came this way;
      - the DataZone species download (Species search with no filters,
        Download): the .zip or the .csv inside it.
    BirdLife
    is the IUCN Red List authority for birds; its SIS IDs are IUCN's taxon ids,
    so https://www.iucnredlist.org/species/<SISID> opens the Red List page.
    BirdLife granted permission on 2026-10-30 to bundle TWO fields from it,
    scientific name and Red List category, plus the SIS ID for the link.  Write
    nothing else from it, and never commit the download itself: the repo is
    public.
  * Optional: the AviList EXTENDED checklist (.xlsx, https://www.avilist.org),
    used only as a crosswalk: it pairs each Cornell Lab species code with a
    BirdLife DataZone URL ending in the SIS ID.  Nothing else from AviList
    reaches the output.  Without it, the crosswalk is the eBird code -> SIS ID
    pairs already in src/RedList_data.csv (first built from AviList's): SIS
    IDs are stable from one BirdLife version to the next.

Each eBird species is matched to a BirdLife species by:

  1. its SIS ID from the crosswalk (catches the ~500 species whose
     scientific names differ, Anser cygnoides vs BirdLife's Anser cygnoid),
     when BirdLife's current list still has that ID;
  2. exact scientific name.

Step 2 fills species AviList leaves blank because its species concept differs
from BirdLife's (American Robin, Red Crossbill).  BirdLife's category then
describes BirdLife's version of the species, so review the non-LC ones the
script prints.  An eBird species neither step matches (mostly splits BirdLife
does not recognize) is left out, and the app shows it as Not Available.

Output is eBirdCode,Status,SISID, one row per matched eBird species.  Status is
the Red List category (LC, NT, VU, EN, CR, EW, EX, DD), with BirdLife's PE and
PEW flags written "CR (PE)" and "CR (PEW)".

After a rebuild, update the BirdLife year in the About credits (code_Web.py)
and the README if the script prints a new one.
"""

import csv
import glob
import io
import os
import re
import sys
import zipfile

HERE     = os.path.dirname(os.path.abspath(__file__))
SRC_DIR  = os.path.join(HERE, "src")
OUT_PATH = os.path.join(SRC_DIR, "RedList_data.csv")

BIRDLIFE_COLUMNS = ["SIS ID", "Scientific name", "RL Category", "PE", "PEW"]
AVILIST_COLUMNS  = {"rank": "RANK",
                    "code": "SPECIES CODE CORNELL LAB",
                    "datazone": "BIRDLIFE DATAZONE URL"}


def readBirdLifeChecklist(path):
    """(rows, citation year) from the HBW-BirdLife checklist .xlsx, with the
    rows in the DataZone download's shape.  Its category column already
    carries the PE/PEW flag ("CR (PE)"), so PE and PEW are left False."""
    import openpyxl

    wb = openpyxl.load_workbook(path, read_only=True)
    sheet = wb[wb.sheetnames[0]]
    year, header, rows = "", None, []
    for row in sheet.iter_rows(values_only=True):
        cells = ["" if c is None else str(c).strip() for c in row]
        if header is None:
            for c in cells:
                m = re.search(r"BirdLife International \((\d{4})\)", c)
                if m:
                    year = m.group(1)
            if "Scientific name" in cells and "SISRecID" in cells:
                header = cells
                catCol = next((i for i, h in enumerate(header)
                               if h.endswith("IUCN Red List category")), None)
                if catCol is None:
                    sys.exit("BirdLife checklist has no IUCN Red List category column")
                sciCol, sisCol = header.index("Scientific name"), header.index("SISRecID")
            continue
        # Species rows carry a SIS ID; subspecies rows (SubsppID) do not.
        if not cells[sisCol] or not cells[sciCol]:
            continue
        rows.append({"SIS ID": cells[sisCol], "Scientific name": cells[sciCol],
                     "RL Category": cells[catCol], "PE": "False", "PEW": "False"})
    if header is None or not rows:
        sys.exit("Not a BirdLife checklist: no Scientific name / SISRecID header row")
    return rows, year


def readBirdLife(path):
    """(rows, citation year) from the checklist .xlsx, or the DataZone .zip or
    its .csv."""
    if path.lower().endswith(".xlsx"):
        return readBirdLifeChecklist(path)
    year = ""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            csvName = next(n for n in z.namelist() if n.lower().endswith(".csv"))
            text = z.read(csvName).decode("utf-8-sig")
            if "readme.txt" in z.namelist():
                m = re.search(r"BirdLife International \((\d{4})\)",
                              z.read("readme.txt").decode("utf-8-sig"))
                year = m.group(1) if m else ""
    else:
        with open(path, encoding="utf-8-sig") as f:
            text = f.read()
    rows = list(csv.DictReader(io.StringIO(text)))
    missing = [c for c in BIRDLIFE_COLUMNS if rows and c not in rows[0]]
    if not rows or missing:
        sys.exit("Not a BirdLife species download; missing columns: " + ", ".join(missing))
    return rows, year


def readAviListCrosswalk(path):
    """Cornell Lab species code -> BirdLife SIS ID, from the AviList extended file."""
    import openpyxl

    wb = openpyxl.load_workbook(path, read_only=True)
    rows = wb[wb.sheetnames[0]].iter_rows(values_only=True)
    header = [str(h or "").strip() for h in next(rows)]
    missing = [c for c in AVILIST_COLUMNS.values() if c not in header]
    if missing:
        sys.exit("Not an AviList extended file; missing columns: " + ", ".join(missing))
    idx = {k: header.index(c) for k, c in AVILIST_COLUMNS.items()}

    def cell(row, key):
        i = idx[key]
        return str(row[i]).strip() if i < len(row) and row[i] is not None else ""

    crosswalk = {}
    for row in rows:
        if cell(row, "rank") != "species":
            continue
        idMatch = re.search(r"/(\d+)/?$", cell(row, "datazone"))
        code = cell(row, "code")
        if code and idMatch:
            crosswalk.setdefault(code, idMatch.group(1))
    return crosswalk


def readPreviousCrosswalk():
    """eBird code -> SIS ID from the RedList_data.csv this run replaces."""
    if not os.path.exists(OUT_PATH):
        sys.exit("No AviList file given and no previous " + OUT_PATH + " to reuse")
    with open(OUT_PATH, encoding="utf-8") as f:
        return {r["eBirdCode"]: r["SISID"] for r in csv.DictReader(f) if r["SISID"]}


def statusOf(row):
    status = row["RL Category"].strip()
    if row["PEW"] == "True":
        return status + " (PEW)"
    if row["PE"] == "True":
        return status + " (PE)"
    return status


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: build_redlist_data.py <BirdLife checklist .xlsx, or DataZone"
                 " .zip/.csv> [AviList extended .xlsx]")

    birdLifeRows, year = readBirdLife(sys.argv[1])
    bySIS = {r["SIS ID"].strip(): r for r in birdLifeRows}
    bySciName = {r["Scientific name"].strip(): r for r in birdLifeRows}
    if len(sys.argv) >= 3:
        crosswalk = readAviListCrosswalk(sys.argv[2])
        print("Crosswalk: AviList,", os.path.basename(sys.argv[2]))
    else:
        crosswalk = readPreviousCrosswalk()
        print("Crosswalk: SIS IDs from the existing RedList_data.csv")

    # The app picks the newest taxonomy file by name, so match against the same one.
    taxonomyFile = max(glob.glob(os.path.join(SRC_DIR, "eBird_Taxonomy*.csv")))
    with open(taxonomyFile, encoding="utf-8-sig") as f:
        species = [r for r in csv.DictReader(f) if r["CATEGORY"] == "species"]

    out = []
    viaCrosswalk = viaSciName = 0
    review = []
    unmatched = []
    for t in species:
        code, sciName = t["SPECIES_CODE"], t["SCI_NAME"]
        row = bySIS.get(crosswalk.get(code, ""))
        if row:
            viaCrosswalk += 1
        else:
            row = bySciName.get(sciName)
            if not row:
                unmatched.append(t)
                continue
            viaSciName += 1
            if row["RL Category"] != "LC":
                review.append((t["PRIMARY_COM_NAME"], sciName, statusOf(row)))
        out.append((code, statusOf(row), row["SIS ID"].strip()))

    with open(OUT_PATH, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["eBirdCode", "Status", "SISID"])
        w.writerows(out)

    statuses = {}
    for _, s, _ in out:
        statuses[s] = statuses.get(s, 0) + 1
    print("Taxonomy:", os.path.basename(taxonomyFile))
    print(f"eBird species: {len(species)}   matched via crosswalk SIS ID: {viaCrosswalk}"
          f"   via scientific name: {viaSciName}   Not Available: {len(unmatched)}")
    print("Status counts:", ", ".join(f"{k} {v}" for k, v in sorted(statuses.items())))
    print(f"\nScientific-name matches that are not LC ({len(review)}); BirdLife's"
          " species concept may differ from eBird's:")
    for name, sci, status in sorted(review, key=lambda r: r[2]):
        print(f"  {status:9} {name} ({sci})")
    if year:
        print(f"\nBirdLife citation year: {year}; check the About credits and README.")
    print("Wrote", OUT_PATH)


if __name__ == "__main__":
    main()
