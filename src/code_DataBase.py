# import basic Python libraries
import os
import re
import csv
import unicodedata
import json
import zipfile
import io
import sys
from copy import deepcopy
from collections import defaultdict, Counter
import datetime
import code_Filter
import json
import hashlib
import piexif
from math import floor
import wave
from natsort import natsorted

# libsndfile (via soundfile) reads audio-format metadata for ALL formats the app
# supports — 24-bit, 32-bit float (Zoom F3), FLAC, AIFF — where the stdlib `wave`
# module fails.  Guarded so the data layer degrades gracefully if it's missing.
try:
    import soundfile as _sf
except Exception:
    _sf = None

# libsndfile subtype -> friendly bit-depth label shown in the Media Filter.
_BIT_DEPTH_LABELS = {
    "PCM_S8": "8-bit", "PCM_U8": "8-bit",
    "PCM_16": "16-bit", "PCM_24": "24-bit", "PCM_32": "32-bit",
    "FLOAT": "32-bit float", "DOUBLE": "64-bit float",
}
# Display order for the bit-depth multi-select (low fidelity -> high).
_BIT_DEPTH_ORDER = ["8-bit", "16-bit", "24-bit", "32-bit", "32-bit float", "64-bit float"]


def _bit_depth_label(subtype):
    """Friendly bit-depth label for a libsndfile subtype, or '' if unknown."""
    return _BIT_DEPTH_LABELS.get(subtype, "")


def _hz_from_rate_str(s):
    """Parse a sample-rate string ('48000 Hz', '48 kHz', '44.1 kHz') to an int
    number of Hz, or None.  Accepts either the catalog ('… Hz') or combo
    ('… kHz') format so the same matcher handles both."""
    if not s:
        return None
    t = str(s).strip().lower()
    try:
        if "khz" in t:
            return int(round(float(t.replace("khz", "").strip()) * 1000))
        if "hz" in t:
            return int(round(float(t.replace("hz", "").strip())))
        return int(round(float(t)))
    except Exception:
        return None


def _khz_label(hz):
    """Format an Hz int as a kHz combo label ('48 kHz', '44.1 kHz')."""
    return f"{hz / 1000:g} kHz"


def _glean_audio_format(fileName):
    """Return (sampleRate_str, bitDepth_str, channels_str) for an audio file via
    libsndfile.  Handles every format the app supports; empty strings on any
    failure or if soundfile is unavailable."""
    if _sf is None:
        return "", "", ""
    try:
        info = _sf.info(fileName)
        return (f"{info.samplerate} Hz",
                _bit_depth_label(info.subtype),
                "Stereo" if info.channels == 2 else "Mono")
    except Exception:
        return "", "", ""


def _exif_datetime_from_dict(exif_dict):
    """(datetime_str 'YYYY:MM:DD HH:MM:SS' | None, subsec_str | None, bad_flag).

    Mirrors code_RenameMedia._readExifDatetime but operates on an already-loaded
    piexif dict, so a caller that has read EXIF (e.g. getPhotoData) can capture
    the photo's exact shooting time without a second file read.  bad_flag is True
    when EXIF was present but the date was invalid or undecodable.
    """
    try:
        dt_raw = exif_dict.get("Exif", {}).get(piexif.ExifIFD.DateTimeOriginal)
    except Exception:
        return None, None, False
    if dt_raw is None:
        return None, None, False
    try:
        dt_str = dt_raw.decode("utf-8")
    except Exception:
        return None, None, True
    try:
        if len(dt_str) < 19:
            raise ValueError
        year = int(dt_str[0:4]); month = int(dt_str[5:7]); day = int(dt_str[8:10])
        hour = int(dt_str[11:13]); minute = int(dt_str[14:16])
        if not (1 <= month <= 12 and 1 <= day <= 31 and 0 <= hour <= 23
                and 0 <= minute <= 59 and year > 0):
            raise ValueError
    except (ValueError, IndexError):
        return None, None, True
    sub_raw = exif_dict.get("Exif", {}).get(piexif.ExifIFD.SubSecTimeOriginal)
    sub_str = None
    if sub_raw is not None:
        try:
            sub_str = sub_raw.decode("utf-8").strip("\x00").strip()
        except Exception:
            pass
    return dt_str, sub_str, False


def baseSpeciesName(name):
    """The species part of an eBird name: "Red Crossbill (Douglas-fir or
    type 4)" -> "Red Crossbill".  The same rule ReadDataFile applies to every
    sighting's commonName; "(hybrid)" names are kept whole, as there."""
    if "(" in name and "hybrid" not in name:
        return name[:name.index("(")].rstrip()
    return name


def isFullSpecies(name):
    """True unless name is a slash ("Alder/Willow Flycatcher"), spuh ("gull
    sp.") or hybrid ("Mallard x American Black Duck") entry.  The rule every
    species total applies (Date Totals, Location Totals, Compare ...)."""
    return "/" not in name and "sp." not in name and " x " not in name


def fullSpeciesName(sighting):
    """A sighting's full eBird name, subspecies group included when it has one
    ("Red Crossbill (Douglas-fir or type 4)"); otherwise its common name.

    This is the name media is assigned, saved and shown under.  The plain
    commonName drops the subspecies, so two groups of one species on the same
    checklist — Type 2 and Type 4 crossbills, Oregon and Slate-colored juncos
    — were indistinguishable: media went to whichever came first, and a
    choice could not survive a restart.  Lists, totals and filters keep using
    commonName, which is right for counting species.
    """
    return sighting.get("subspeciesName") or sighting.get("commonName", "")


def _photo_exif_fields(p):
    """Optional catalog fields carrying a photo's cached EXIF capture time.

    Emitted only when the value is known (the ``exifDatetime`` key is present),
    so legacy records that were never gleaned stay un-cached and are read on
    demand the first time Rename Media needs them."""
    if "exifDatetime" not in p:
        return {}
    return {
        "ExifDateTime":    p.get("exifDatetime") or "",
        "ExifSubSec":      p.get("exifSubsec") or "",
        "ExifDateInvalid": bool(p.get("exifDateInvalid")),
    }


def _recording_meta_fields(a):
    """Optional catalog fields carrying a recording's cached embedded date/time."""
    if "metaDate" not in a:
        return {}
    return {
        "MetaDate": a.get("metaDate") or "",
        "MetaTime": a.get("metaTime") or "",
    }


from PySide6.QtWidgets import (
    QApplication,
    QMessageBox
    )


# Module-level constants shared across methods
_MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

def _hhmm_to_minutes(t):
    """Parse an 'HH:MM' time string to minutes since midnight, or None when the
    value is blank or malformed (e.g. a checklist with no recorded start time)."""
    try:
        return 60 * int(t[0:2]) + int(t[3:5])
    except (ValueError, IndexError, TypeError):
        return None


def _checklist_distance(c, photo_minutes):
    """Return minutes between photo_minutes and the nearest edge of checklist c.

    Returns 0 if the photo was taken during the checklist (i.e. within the
    window [start, start+duration]).  c is a GetChecklists() row where
    c[5] = start time "HH:MM" and c[7] = duration (str, int, or empty/None).
    Checklists without a usable start time sort last.
    """
    start = _hhmm_to_minutes(c[5])
    if start is None:
        return float('inf')
    dur   = int(c[7]) if c[7] else 0
    end   = start + dur
    if start <= photo_minutes <= end:
        return 0
    return min(abs(photo_minutes - start), abs(photo_minutes - end))


# Score offset that puts an eBird/BBL code hit in a tier above every
# common/scientific name fragment.  A code in a filename is deliberate; a name
# fragment can collide by accident and used to tie with one — "BHGR" (Black-headed
# Grosbeak) and the "Comm" of "CommunityGarden" (Common Grackle) both scored 4,
# and the tie went to whichever species came first in taxonomic order.
#
# The code must appear as a WHOLE token, not merely as a substring.  A 4-letter
# code is short enough to turn up inside an ordinary bird name once the spaces
# are gone: "AmericanGoldfinch" contains "CANG", so every American Goldfinch
# photo was being matched to Canada Goose.
_CODE_MATCH_BONUS = 100

# Minimum length for a common/scientific name fragment to count as a match.
# Longer than a 4-letter banding code on purpose: at 4, ordinary words in a
# location name collide with bird names ("Community" -> "Comm" -> Common
# Grackle).  Measured against MyEBirdData.csv, raising 4 -> 5 drops accidental
# location/species collisions by ~79%.  The only species with names shorter
# than this (Rook, Ruff, Sora) all carry codes identical to their names, so the
# code tier above still matches them.
_NAME_FRAGMENT_MIN_LEN = 5

# Score offset for a whole-word name match, between the fragment tier (a
# fragment can reach the length of the longest species name, ~25) and the code
# tier at 100.  Word matching knows where the words are, so it outranks any
# run of characters that merely happens to appear in the filename.
_WORD_MATCH_BONUS = 50

# A word must cover at least this share of a species name's discriminating
# weight for the word tier to claim a match.  Below it we fall through to the
# fragment tier rather than acting on one weak word — a lone "Sparrow" in a
# filename should not pick a sparrow out of a checklist holding several.
_WORD_MATCH_MIN_COVERAGE = 0.5

# Only words this long are fuzzy-matched.  Short words are too easy to reach by
# accident: at 4, one edit turns "Blue" into "Blues", "Bald" into "Bold", and
# any location word into a bird.  At 5 the shortest real gain is "Baird"/"Barid".
_FUZZY_MIN_LEN = 5

# Credit for a fuzzy (one-edit) word match, against 1.0 for an exact one, so a
# species matching exactly always outranks one matching only through a typo.
_FUZZY_CREDIT = 0.75

# How much a filename match is worth trusting, reported alongside the species so
# callers can show the user which assignments deserve a second look.
#   HIGH – a species code, or every word of the name present and spelled right
#   LOW  – part of the name, or a word reached only through a typo correction
#   NONE – nothing matched, or two species matched equally well
SPECIES_MATCH_HIGH = "high"
SPECIES_MATCH_LOW  = "low"
SPECIES_MATCH_NONE = "none"


def _parse_name_search(text):
    """Split a Name Search string into (mode, needle), both lowercased.

    The widget searches common names by default; "s:" switches it to the
    scientific name and "b:" to the BBL banding code, so "b:osfl" finds the
    Olive-sided Flycatcher.  A prefix with nothing after it ("s:", "b:") yields
    an empty needle, which the caller treats as matching nothing rather than
    everything.
    """
    search = (text or "").strip().lower()
    for prefix, mode in (("s:", "scientific"), ("b:", "banding")):
        if search.startswith(prefix):
            return mode, search[len(prefix):].strip()
    return "common", search


def _osa_distance(a, b, max_distance=1):
    """Optimal string alignment distance between a and b, bounded.

    Like Levenshtein but counts an adjacent transposition as ONE edit, which
    matters here because transposition is the commonest typing slip and plain
    Levenshtein scores it as two ("Lincoln" -> "Linclon").  Returns
    max_distance + 1 as soon as the true distance is known to exceed the
    bound, so the usual case costs almost nothing.
    """
    len_a, len_b = len(a), len(b)
    if abs(len_a - len_b) > max_distance:
        return max_distance + 1

    twoBack = None
    previous = list(range(len_b + 1))
    for i in range(1, len_a + 1):
        current = [i] + [0] * len_b
        for j in range(1, len_b + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            current[j] = min(previous[j] + 1,          # deletion
                             current[j - 1] + 1,       # insertion
                             previous[j - 1] + cost)   # substitution
            if (i > 1 and j > 1
                    and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]):
                current[j] = min(current[j], twoBack[j - 2] + 1)   # transposition
        if min(current) > max_distance:
            return max_distance + 1
        twoBack, previous = previous, current
    return previous[len_b]


def _filename_fields(stem):
    """Split a filename stem into fields, each a list of lowercase word tokens.

    Removing the spaces from "Lincoln's Sparrow" to build a filename destroys
    the word boundaries, but it leaves two things behind that put them back:
    the separators between fields, and the capitalisation inside them.  So
    "2026-09-11-095012_LinclonSparrow_BoulderCommunityGarden" becomes
    [[], ['linclon', 'sparrow'], ['boulder', 'community', 'garden']].

    Fields are kept apart on purpose.  A species name lives in one field, so
    scoring each separately stops a bird being assembled out of words that
    were never next to each other — the "CommunityGarden" -> Common Grackle
    collision, in a form that no minimum length can reach.

    A filename typed all in one case ("lincolnsparrow") yields a single token
    per field and simply finds no word matches; the fragment tier still sees it.
    """
    fields = []
    for field in re.split(r'[\s_]+', stem):
        tokens = []
        for chunk in re.split(r'[^A-Za-z]+', field):
            if chunk:
                # PascalCase/camelCase, keeping acronyms whole: "RTHawk" -> RT, Hawk
                tokens.extend(re.findall(
                    r'[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+', chunk))
        fields.append([t.lower() for t in tokens])
    return fields


def _filename_code_tokens(stem):
    """The set of tokens a species code could legitimately be, from one stem.

    Like _filename_fields but digit-aware, because eBird codes can carry digits
    ("gretit1", "houspa13"): digits stay attached to the letters before them
    instead of splitting the token.  "DSC0123_AMGO" -> {'dsc0123', 'amgo'}.
    """
    tokens = set()
    for chunk in re.split(r'[^A-Za-z0-9]+', stem):
        if not chunk:
            continue
        for token in re.findall(
                r'[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+\d*|[A-Z]+\d*|\d+', chunk):
            tokens.add(token.lower())
    return tokens


def _species_name_words(name):
    """Split a species name into words, each as the set of spellings a filename
    might plausibly use.

    The possessive is the reason this returns a set rather than a string.
    "Lincoln's Sparrow" has to match both the spelling the app's own Rename
    produces (it deletes the apostrophe, giving "LincolnsSparrow") and the one
    people type by hand, which usually drops the possessive altogether
    ("LincolnSparrow").  Returns [{'lincolns', 'lincoln'}, {'sparrow'}].
    """
    words = []
    seen = set()
    for raw in re.split(r"[\s\-/]+", name.lower()):
        word = re.sub(r"[^a-z']", "", raw)
        if not word:
            continue
        plain = word.replace("'", "")
        if not plain or plain in seen:
            continue
        seen.add(plain)
        forms = {plain}
        if word.endswith("'s"):
            forms.add(word[:-2])            # "lincoln's" -> "lincoln"
        words.append((plain, forms))
    return words


def _ascii_fold(text):
    """Lower-case, strip accents, keep only a-z.

    A code is typed on a keyboard: nobody types the umlaut in Rüppell's Warbler,
    so "RUWA" has to reach the same code "RüWa" would.  Without the fold the
    accented initial is simply deleted, leaving a three-letter code that fails
    the four-letter test and matches nothing at all.
    """
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return re.sub(r"[^a-z]", "",
                  decomposed.encode("ascii", "ignore").decode("ascii"))


def _species_code_variants(name):
    """Every 4-letter code a birder might reasonably type for this species.

    The official BBL code is not enough, and neither is any single generated
    one, because a hyphenated name has two defensible readings and birders use
    both.  "Common Wood-Pigeon" is three words to a parser but two to a person,
    who writes COWP; the parser's reading gives CWPI.  Both are returned, and
    the caller decides between them by seeing which one the filename contains.

    The same split explains why this matters far more outside North America:
    for a hyphenated MODIFIER ("Black-headed Gull" -> BHGU) splitting is what a
    person does anyway, so the codes agree.  It is hyphenated COMPOUND NOUNS —
    Scops-Owl, Bee-eater, Crag-Martin, Penduline-Tit, Night Heron — that
    disagree, and European lists are full of them.

    Returns a set of lower-case 4-letter codes, accents folded.  Empty for
    hybrids, spuhs and slashes, which have no meaningful code.
    """
    base = name.split(" (")[0]
    if " x " in base or "sp." in base or "/" in base:
        return set()

    codes = set()
    for joinHyphens in (True, False):
        words = [w for w in (base if joinHyphens
                             else base.replace("-", " ")).split(" ") if w]

        def initials(word, count):
            # Within a kept hyphenated compound, take one letter per part
            # ("Wood-Pigeon" -> "WP"), which is what a person writing COWP does.
            parts = [p for p in word.split("-") if p]
            if len(parts) > 1:
                return "".join(p[0] for p in parts)[:count]
            return word[:count]

        if len(words) == 1:
            code = initials(words[0], 4)
        elif len(words) == 2:
            code = initials(words[0], 2) + initials(words[1], 2)
        elif len(words) == 3:
            code = (initials(words[0], 1) + initials(words[1], 1)
                    + initials(words[2], 2))
        elif len(words) == 4:
            code = "".join(initials(w, 1) for w in words)
        else:
            continue

        code = _ascii_fold(code)
        if len(code) == 4:
            codes.add(code)

    return codes


def _word_credit(forms, tokens):
    """How well one species-name word is matched by a field's tokens: 1.0 exact,
    _FUZZY_CREDIT for a single edit, 0.0 for nothing."""
    for form in forms:
        if form in tokens:
            return 1.0
    for form in forms:
        if len(form) < _FUZZY_MIN_LEN:
            continue
        for token in tokens:
            if _osa_distance(form, token, 1) <= 1:
                return _FUZZY_CREDIT
    return 0.0


def _longest_substr_in(needle, haystack, min_len=4):
    """Return the length of the longest substring of needle found in haystack.

    For each start position i, tries the longest possible remaining substring
    first and breaks as soon as a match is found — O(n²) in the worst case but
    fast in practice because species names are short and early exits are common.
    Returns 0 when no substring of length >= min_len exists in haystack.
    """
    n = len(needle)
    best = 0
    for i in range(n):
        if n - i <= best:       # remaining tail can't beat current best
            break
        for j in range(n, i + min_len - 1, -1):
            length = j - i
            if length <= best:  # this slice can't improve score; move to next i
                break
            if needle[i:j] in haystack:
                best = length
                break           # found longest match starting at i
    return best


#routine to open helper files (json, csv, etc.) in fashion compatible with PyInstaller for when code is bundled into an app.
# Countries with a regional choropleth in europe-regions.json.  Generated by
# build_europe_regions.py; keep this list in step with that script's output.
# Ordered by display name, which is the order the Europe menu uses.
EUROPE_CHOROPLETH_COUNTRIES = [
    "AT", "CZ", "FR", "DE", "GR", "IT", "NL", "NO", "PL", "PT", "RO", "ES", "SE",
    "CH",
    ]


def resource_path(filename):
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, filename)
    return filename


# IUCN Red List categories as RedList_data.csv writes them, with their display
# names.  A species with no row is shown as Not Available ("NA", not an IUCN
# category): it is one BirdLife does not recognize as a species, usually an
# eBird split, so a true IUCN Not Evaluated would be the wrong claim.
# Windows Preferences > Startup can open when Yearbirder starts, in the order
# they open, with their checkbox labels and defaults.  The Lifelist (the
# unfiltered Species list) and Statistics were what startup always opened.
STARTUP_WINDOWS = (
    ("lifelist",       "Lifelist"),
    ("statistics",     "Statistics"),
    ("dateTotals",     "Date Totals"),
    ("locationTotals", "Location Totals"),
)
STARTUP_WINDOW_DEFAULTS = {"lifelist": True, "statistics": True,
                           "dateTotals": False, "locationTotals": False}

IUCN_CATEGORIES = {
    "EX":       "Extinct",
    "EW":       "Extinct in the Wild",
    "CR (PEW)": "Critically Endangered (Possibly Extinct in the Wild)",
    "CR (PE)":  "Critically Endangered (Possibly Extinct)",
    "CR":       "Critically Endangered",
    "EN":       "Endangered",
    "VU":       "Vulnerable",
    "NT":       "Near Threatened",
    "LC":       "Least Concern",
    "DD":       "Data Deficient",
    "NA":       "Not Available",
}

# Pill colors for the Individual window, keyed by the base category (PE and
# PEW are shown as CR).  The IUCN's own colors, except NT and VU: the IUCN's
# yellow-green (#CCE226) and yellow (#F9E814) are too alike to tell apart at
# pill size, so NT leans green (lime) and VU leans orange (amber), keeping
# the scale's green-to-red order.  LC is a purer green than the IUCN's and NT
# a yellower lime (hues ~127 and ~71) so the two commonest pills differ
# clearly; NT stays well short of VU's saturated amber (hue ~45).
IUCN_COLORS = {
    "EX": "#000000",
    "EW": "#542344",
    "CR": "#D81E05",
    "EN": "#FC7F3F",
    "VU": "#FFC20E",
    "NT": "#B8D33A",
    "LC": "#40C850",
    "DD": "#D1D1C6",
    "NA": "#A0A0A0",
}

# The Sighting Filter's Conservation Status choices, most to least severe,
# with the base categories each one matches.  PE and PEW match Critically
# Endangered, as their pills do; Threatened is the IUCN's own grouping.
CONSERVATION_FILTER_CHOICES = {
    "Threatened (CR, EN, VU)": ("CR", "EN", "VU"),
    "Extinct":               ("EX",),
    "Extinct in the Wild":   ("EW",),
    "Critically Endangered": ("CR",),
    "Endangered":            ("EN",),
    "Vulnerable":            ("VU",),
    "Near Threatened":       ("NT",),
    "Least Concern":         ("LC",),
    "Data Deficient":        ("DD",),
    "Not Available":         ("NA",),
}


def _safe_rating(val, default=0):
    """Return val as an int in 0-5, or default if val is missing/invalid."""
    try:
        r = int(val)
        return r if 0 <= r <= 5 else default
    except (TypeError, ValueError):
        return default


def _read_wav_metadata_datetime(filepath):
    """Extract recording date/time from WAV file metadata.

    Walks the RIFF structure manually to read all relevant chunk types, then
    falls back to a prepended-ID3 scan for files written by tools like mutagen.

    Priority: BWF bext > embedded id3 chunk > RIFF INFO TITL > ICMT > ICRD > prepended ID3

    Returns (date_str 'YYYY-MM-DD', time_str 'HH:MM') or ('', '').
    """
    import struct as _struct

    def _parse_date(s):
        # Accept -, ., / or : as separators (BWF OriginationDate is usually
        # YYYY-MM-DD but some recorders write YYYY:MM:DD).
        m = re.match(r'(20\d\d)[-./:](0[1-9]|1[0-2])[-./:](0[1-9]|[12]\d|3[01])',
                     (s or '').strip())
        return f'{m.group(1)}-{m.group(2)}-{m.group(3)}' if m else ''

    def _parse_time(s):
        m = re.match(r'([01]\d|2[0-3])[:.h]([0-5]\d)', (s or '').strip())
        return f'{m.group(1)}:{m.group(2)}' if m else ''

    def _id3_datetime(tags):
        """Pull date/time from a mutagen ID3Tags-like object."""
        try:
            frame = tags.get('TDRC')
            if frame:
                ts = str(frame.text[0]) if hasattr(frame, 'text') else str(frame)
                d = _parse_date(ts[:10])
                if d:
                    return d, (_parse_time(ts[11:16]) if len(ts) >= 16 else '')
        except Exception:
            pass
        try:
            frame = tags.get('TIT2')
            if frame:
                title = str(frame.text[0]) if hasattr(frame, 'text') else str(frame)
                m2 = re.match(r'(20\d\d-\d\d-\d\d)[ T](\d\d[.:]\d\d)', title.strip())
                if m2:
                    d = _parse_date(m2.group(1))
                    if d:
                        return d, _parse_time(m2.group(2))
        except Exception:
            pass
        try:
            for key in list(tags.keys()):
                if key.startswith('COMM'):
                    frame = tags[key]
                    text = str(frame.text[0]) if hasattr(frame, 'text') else str(frame)
                    dm = re.search(r'Date[:\s]+(\d{4}-\d{2}-\d{2})', text)
                    tm_m = re.search(r'Time[:\s]+(\d{2})[:\.](\d{2})', text)
                    if dm:
                        d = _parse_date(dm.group(1))
                        if d:
                            return d, (f'{tm_m.group(1)}:{tm_m.group(2)}' if tm_m else '')
        except Exception:
            pass
        return None

    try:
        with open(filepath, 'rb') as fh:
            header = fh.read(12)
            if len(header) < 12:
                return '', ''

            # ── Files with a prepended ID3 header (not standard, but mutagen can write these)
            if header[:3] == b'ID3':
                try:
                    from mutagen.id3 import ID3
                    r = _id3_datetime(ID3(filepath))
                    return r if r else ('', '')
                except Exception:
                    return '', ''

            if header[:4] != b'RIFF' or header[8:12] != b'WAVE':
                return '', ''

            bext_result = id3_result = titl_result = icmt_result = icrd_result = None

            pos = 12
            while True:
                fh.seek(pos)
                chunk_hdr = fh.read(8)
                if len(chunk_hdr) < 8:
                    break
                cid = chunk_hdr[:4]
                csz = _struct.unpack_from('<I', chunk_hdr, 4)[0]
                data_pos = pos + 8

                # ── BWF bext ─────────────────────────────────────────────────
                # Per EBU Tech 3285, the 'bext' chunk layout is:
                #   Description 0-255, Originator 256-287, OriginatorReference
                #   288-319, OriginationDate 320-329 (10 bytes, YYYY-MM-DD),
                #   OriginationTime 330-337 (8 bytes, HH:MM:SS).
                if cid == b'bext' and csz >= 338 and not bext_result:
                    fh.seek(data_pos)
                    data = fh.read(min(csz, 512))
                    orig_date = data[320:330].split(b'\x00')[0].decode('ascii', 'replace').strip()
                    orig_time = data[330:338].split(b'\x00')[0].decode('ascii', 'replace').strip()
                    d = _parse_date(orig_date)
                    if d:
                        bext_result = (d, _parse_time(orig_time[:5]))

                # ── Embedded ID3 chunk ('id3 ' or 'ID3 ') ────────────────────
                # Standard location for ID3 inside RIFF/WAVE (RFC 2361 / BWF extension).
                elif cid in (b'id3 ', b'ID3 ') and not id3_result:
                    try:
                        import io as _io
                        from mutagen.id3 import ID3
                        fh.seek(data_pos)
                        r = _id3_datetime(ID3(fileobj=_io.BytesIO(fh.read(csz))))
                        if r:
                            id3_result = r
                    except Exception:
                        pass

                # ── RIFF INFO LIST chunk ──────────────────────────────────────
                # Consumer apps (including Shure MOTIV) write INFO sub-chunks:
                # TITL "YYYY-MM-DD HH.MM.SS", ICMT/CMNT with Date:/Time: fields,
                # ICRD with a date string.
                elif cid == b'LIST':
                    fh.seek(data_pos)
                    list_type = fh.read(4)
                    if list_type == b'INFO':
                        sub_pos = data_pos + 4
                        sub_end = data_pos + csz
                        while sub_pos + 8 <= sub_end:
                            fh.seek(sub_pos)
                            sh = fh.read(8)
                            if len(sh) < 8:
                                break
                            sid = sh[:4]
                            ssz = _struct.unpack_from('<I', sh, 4)[0]
                            fh.seek(sub_pos + 8)
                            val = fh.read(ssz).split(b'\x00')[0].decode('latin-1', 'replace').strip()
                            if sid in (b'TITL', b'INAM') and not titl_result:
                                m2 = re.match(r'(20\d\d-\d\d-\d\d)[ T](\d\d[.:]\d\d)', val)
                                if m2:
                                    d = _parse_date(m2.group(1))
                                    if d:
                                        titl_result = (d, _parse_time(m2.group(2)))
                            elif sid in (b'ICMT', b'CMNT') and not icmt_result:
                                dm = re.search(r'Date[:\s]+(\d{4}-\d{2}-\d{2})', val)
                                tm_m = re.search(r'Time[:\s]+(\d{2})[:\.](\d{2})', val)
                                if dm:
                                    d = _parse_date(dm.group(1))
                                    if d:
                                        icmt_result = (d, f'{tm_m.group(1)}:{tm_m.group(2)}' if tm_m else '')
                            elif sid == b'ICRD' and not icrd_result:
                                d = _parse_date(val)
                                if d:
                                    icrd_result = (d, _parse_time(val[11:16]) if len(val) >= 16 else '')
                            sub_pos += 8 + ssz + (ssz % 2)

                pos += 8 + csz + (csz % 2)  # RIFF chunks are word-aligned

    except Exception:
        return '', ''

    result = bext_result or id3_result or titl_result or icmt_result or icrd_result
    return result if result else ('', '')


def _read_wav_device(filepath):
    """Return the recording device/model from WAV metadata, or ''.

    Priority: BWF 'bext' Originator (field recorders, e.g. 'ZOOM F3') > a
    'Recorded with <device>' phrase in a RIFF INFO comment (e.g. the Shure MOTIV
    app writes 'Recorded with Shure MV88.').  Files with no metadata return ''.
    """
    import struct as _struct
    try:
        with open(filepath, 'rb') as fh:
            header = fh.read(12)
            if len(header) < 12 or header[:4] != b'RIFF' or header[8:12] != b'WAVE':
                return ''
            originator = ''
            comment = ''
            pos = 12
            while True:
                fh.seek(pos)
                chunk_hdr = fh.read(8)
                if len(chunk_hdr) < 8:
                    break
                cid = chunk_hdr[:4]
                csz = _struct.unpack_from('<I', chunk_hdr, 4)[0]
                data_pos = pos + 8
                if cid == b'bext' and csz >= 288 and not originator:
                    fh.seek(data_pos)
                    data = fh.read(min(csz, 288))
                    originator = data[256:288].split(b'\x00')[0].decode('latin-1', 'replace').strip()
                elif cid == b'LIST':
                    fh.seek(data_pos)
                    if fh.read(4) == b'INFO' and not comment:
                        sub_pos = data_pos + 4
                        sub_end = data_pos + csz
                        while sub_pos + 8 <= sub_end:
                            fh.seek(sub_pos)
                            sh = fh.read(8)
                            if len(sh) < 8:
                                break
                            sid = sh[:4]
                            ssz = _struct.unpack_from('<I', sh, 4)[0]
                            if sid in (b'ICMT', b'CMNT', b'COMM'):
                                fh.seek(sub_pos + 8)
                                comment = fh.read(ssz).split(b'\x00')[0].decode('latin-1', 'replace')
                                break
                            sub_pos += 8 + ssz + (ssz % 2)
                pos += 8 + csz + (csz % 2)
            if originator:
                return originator
            if comment:
                m = re.search(r'[Rr]ecorded with\s+(.+?)\s*[.\n]', comment)
                if m:
                    return m.group(1).strip()
    except Exception:
        return ''
    return ''


class DataBase():

    # this is the class that will store all our data and the data-seeking logic 
    
    def __init__(self):
        self.allSpeciesList = []
        self.familyList = []
        self.orderList = []
        self.masterFamilyOrderList = []
        self.masterLocationList = []
        self.regionList = []
        self.countryList = []
        self.stateList = []
        self.countyList = []
        self.locationList = []
        self.validPhotoSpecies = []
        self.cameraList = []
        self.lensList = []
        self.shutterSpeedList = []
        self.apertureList = []
        self.focalLengthList=[]
        self.isoList = []
        self.durationList = []
        self.sampleRateList = []
        self.bitDepthList = []
        self.deviceList = []
        self.micList = []
        self.sightingList = []
        self.eBirdFileOpenFlag = False
        self.eBirdFilePath = ""
        self.photoDataFileOpenFlag = False
        self.photosNeedSaving = False
        self.countryStateCodeFileFound = False
        self.speciesDict = {}
        self.yearDict = {}
        self.monthDict = {}
        self.dateDict = {}
        self.countryDict = {}
        self.stateDict = {}
        self.countyDict = {}
        self.locationDict = {}
        self.locationIDDict = {}  # location name -> eBird location ID (e.g. "L2222695")
        self.checklistDict = {}
        self.orderDict = {}
        self.familyDict = {}
        self.familySpeciesDict = {}
        self.orderSpeciesDict = {}
        self.bblCodeDict = {}
        self.bblCodeByCommonName = {} # commonName -> BBL code, fallback when the sci name moved genus
        self.redListDict = None       # eBird code -> (IUCN status, IUCN id); loaded on first use
        self.eBirdCodeDict = {}       # sciName -> eBird species code, populated by ReadTaxonomyDataFile
        self.taxonOrderBySciName = {} # sciName -> float taxon order, populated by ReadTaxonomyDataFile
        self.sciNameByCommonName = {} # commonName -> sciName for the whole taxonomy, populated by ReadTaxonomyDataFile
        self._regionCache = {}
        self._seenLocations = set()
        self.photoDataFile = ""
        self.photoDataFileDefault = ""
        self.jsonlSkippedLines = 0
        self.csvSkippedRows = 0
        # Catalog records that found no sighting on load — see
        # _noteUnmatchedRecord.  Anything that rewrites the catalog would drop
        # these, so they are kept to carry forward and to show the user.
        self.unmatchedCatalogRecords = []
        self.photoRecordsInCatalog = 0
        self.startupFolder = ""
        self.ebirdApiKey = ""
        self.myCounty = ""
        self.myPatch = ""
        # hex(QAudioDevice.id()) -> {"ms": int, "name": str} — calibrated
        # output-latency compensation per playback device (Preferences tab)
        self.audioLatencyByDevice = {}
        # Recording rigs: [{"name","recorder","microphone"}, ...] from the Gear
        # tab.  A rig is an input convenience only — Manage Recordings writes the
        # recorder/microphone onto each recording, never the rig itself, so
        # renaming or deleting a rig can't rewrite catalogued history.
        # Several rigs may share a recorder (one body, many mics); the ambiguity
        # that creates is resolved by rigsForRecorder() at assignment time.
        self.rigs = []
        # Community Sightings Explorer's last region: {"code","label","path"}.
        # Not a Preferences-dialog setting — written whenever the Explorer's
        # region changes, so the window reopens where the user left it.
        self.explorerRegion = {}
        # Explorer's past-days slider. 0 means "never set" — the Explorer then
        # keeps its own default rather than forcing a value from here.
        self.explorerBackDays = 0
        self.pdfFolder = ""   # last folder a PDF was saved to
        # Manage Recordings' batch-gear banner: collapsed by default so the
        # optional bulk controls don't outrank the species/date/location work
        # the window is actually for.  Not a Preferences-dialog setting —
        # written whenever the user toggles it, like explorerRegion.
        self.showBatchOptions = False
        # Fingerprint of the unattached media the user was last told about
        # (see unattachedFingerprint), so the notice after a load appears only
        # when something new has come unattached, not on every launch.
        self.unattachedMediaNotice = ""
        # Windows to open when Yearbirder starts (Preferences > Startup).  The
        # defaults are what startup always opened before the setting existed.
        self.startupWindows = dict(STARTUP_WINDOW_DEFAULTS)
        self._countryLookup = {}   # shortCode -> longName, built by ReadCountryStateCodeFile
        self._stateLookup = {}     # shortCode -> longName, built by ReadCountryStateCodeFile
        self._countriesWithoutStates = set()   # countries eBird does NOT subdivide
        self.monthNameDict = ({
            "01":"Jan",
            "02":"Feb",
            "03":"Mar",
            "04":"Apr",
            "05":"May",
            "06":"Jun",
            "07":"Jul",
            "08":"Aug",
            "09":"Sep",
            "10":"Oct",
            "11":"Nov",
            "12":"Dec"
            })
        self.monthNumberDict = ({
            "Jan":"01",
            "Feb":"02",
            "Mar":"03",
            "Apr":"04",
            "May":"05",
            "Jun":"06",
            "Jul":"07",
            "Aug":"08",
            "Sep":"09",
            "Oct":"10",
            "Nov":"11",
            "Dec":"12"
            })            
        self.regionNameDict = ({
            "ABA":"ABA Area",
            "ABC":"ABA Continental",
            "AOU":"AOU Area",
            "NAM":"North America",
            "SAM":"South America",
            "AFR":"Africa",
            "EUR":"Europe",
            "ASI":"Asia",
            "EUA":"Eurasia",
            "SPO":"South Polar",
            "WHE":"Western Hemisphere",
            "EHE":"Eastern Hemisphere",
            "WIN":"West Indies",
            "CAM":"Central America",
            "USL":"USA Lower 48",
            "AUA":"Australasia (ABA)",
            "AUE":"Australasia (eBird)",
            "AUS":"Australia and Territories",
            "ATL":"Atlantic/Arctic Oceans",
            "IOC":"Indian Ocean",
            "PAC":"Pacific Ocean",
            "MDE":"Middle East",
            "ISC":"Indian Subcontinent",
            "SEA":"Southeast Asia",
            "SSA":"Sub-Saharan Africa",
            "WPA":"Western Palearctic",
            "OSM":"OSME Region",
            "NTR":"Neotropics",
            "NEA":"Nearctic"
            })
        # The reverse lookup, derived so each region is named in one place.
        self.regionCodeDict = {name: code for code, name in self.regionNameDict.items()}

        # Use resource_path helper routine (in module, below) to open files in way safe for PyInstaller app bundle
        # Load JSON files using resource_path
        stateJsonFile   = resource_path("us-states.json")
        countyJsonFile  = resource_path("us-counties-lower48.json")
        countryJsonFile = resource_path("world-countries.json")
        caProvJsonFile  = resource_path("ca-provinces.json")
        inStatesJsonFile = resource_path("in-states.json")
        gbCountiesJsonFile = resource_path("gb-counties.json")
        
        # load us-states json shape file for later use with choropleths
        with open(stateJsonFile, encoding='utf-8') as f:
            self.state_geo = json.loads(f.read())

        # load us-counties-lower48 json shape file for later use with choropleths
        with open(countyJsonFile, encoding='utf-8') as f:
            self.county_geo = json.loads(f.read())
        
        # save county code data for easy lookup when processing eBird data file
        self.countyCodeDict = {}
        self.countyCodeList = set()
        self._countyFipsLookup = {}  # (countyName, stateAbbr) -> FIPS code
        for c in self.county_geo["features"]:

            # save master list of all US county codes for use with choropleths
            self.countyCodeList.add(c["id"])

            name = c["properties"]["name"]
            fips = c["id"]
            state_abbr = c["properties"]["state"]
            if name not in self.countyCodeDict:
                self.countyCodeDict[name] = [[fips, state_abbr]]
            else:
                self.countyCodeDict[name].append([fips, state_abbr])
            self._countyFipsLookup[(name, state_abbr)] = fips
        
        # load world-countries json shape file for later use with choropleths
        with open(countryJsonFile, encoding='utf-8') as f:
            self.country_geo = json.loads(f.read())

        # load ca-provinces json shape file for later use with choropleths
        with open(caProvJsonFile, encoding='utf-8') as f:
            self.ca_province_geo = json.loads(f.read())

        # load in-states json shape file for later use with choropleths
        with open(inStatesJsonFile, encoding='utf-8') as f:
            self.in_state_geo = json.loads(f.read())

        # load gb-counties json shape file for later use with choropleths
        with open(gbCountiesJsonFile, encoding='utf-8') as f:
            self.gb_county_geo = json.loads(f.read())

        # europe-regions.json is NOT loaded here.  It covers 13 countries, and a
        # user who never opens a European map should not pay to parse any of it,
        # so europeRegionGeo() loads it on first use instead.
        self._europe_region_geo = None
        

    def europeRegionGeo(self, countryCode):
        """GeoJSON for one country's regions, or None if we have no map for it.

        europe-regions.json holds all 13 supported countries in one file, keyed by
        full eBird subnational1 code ("DE-BY", "FR-ARA"), so a country's slice is
        just the features whose id carries its prefix.

        The returned features are a deep copy: the choropleth loaders write
        speciesTotal/clickKey/tipKey straight into feature properties, and the
        cached file has to stay clean for the next window.
        """
        from copy import deepcopy

        if countryCode not in EUROPE_CHOROPLETH_COUNTRIES:
            return None

        if self._europe_region_geo is None:
            path = resource_path("europe-regions.json")
            try:
                with open(path, encoding='utf-8') as f:
                    self._europe_region_geo = json.loads(f.read())
            except (OSError, ValueError):
                self._europe_region_geo = {"type": "FeatureCollection", "features": []}

        prefix = countryCode + "-"
        features = [f for f in self._europe_region_geo["features"]
                    if f["id"].startswith(prefix)]
        if not features:
            return None

        return {"type": "FeatureCollection", "features": deepcopy(features)}


    def matchPhoto(self, file, exif_dict=None):

        # method to suggest a commonName, date, time, and location for a photo

        # get just the filename portion from the full-path filename
        fileName = os.path.basename(file)

        # use provided exif_dict (pre-loaded by caller) or load from file
        if exif_dict is None:
            try:
                photoExif = piexif.load(file)
            except:
                photoExif = {}
        else:
            photoExif = exif_dict
        
        # get photo date from EXIF
        try:
            photoDateTime = photoExif["Exif"][piexif.ExifIFD.DateTimeOriginal].decode("utf-8")

            # parse EXIF data for date/time components
            photoDate = photoDateTime[0:4] + "-" + photoDateTime[5:7] + "-" + photoDateTime[8:10]
            photoTime = photoDateTime[11:13] + ":" + photoDateTime[14:16]
        except:
            photoDate = ""
            photoTime = ""

        # preserve the raw EXIF time before any resolution; used by the AM/PM fallback below
        exifPhotoTime = photoTime

        # check whether the EXIF date/time match any checklist (for UI warnings)
        dateMatchFound = False
        timeMatchFound = False
        if photoDate != "":
            _df = code_Filter.Filter()
            _df.setStartDate(photoDate)
            _df.setEndDate(photoDate)
            dateMatchFound = len(self.GetLocations(_df, "OnlyLocations")) > 0
            if dateMatchFound and photoTime != "":
                _tf = code_Filter.Filter()
                _tf.setStartDate(photoDate)
                _tf.setEndDate(photoDate)
                _tf.setTime(photoTime)
                timeMatchFound = len(self.GetLocations(_tf, "OnlyLocations")) > 0
            elif dateMatchFound:
                timeMatchFound = True

        # use date and time to select a sighting location from db
        filter = code_Filter.Filter()
        filter.setStartDate(photoDate)
        filter.setEndDate(photoDate)
        filter.setTime(photoTime)
        locations = self.GetLocations(filter, "OnlyLocations")
        
        # if we find only one location, return it
        if len(locations) == 1:
            photoLocation = locations[0]
            # Resolve photoTime from the EXIF time to the actual checklist start time.
            # The EXIF time may fall within a checklist's active window without matching its
            # start time exactly, which would cause the time combo box to default to the
            # first (wrong) checklist.  Find the start time closest to the photo's EXIF time
            # among all checklists that were active at the photo time.
            if photoTime != "":
                filterWithLocation = code_Filter.Filter()
                filterWithLocation.setStartDate(photoDate)
                filterWithLocation.setEndDate(photoDate)
                filterWithLocation.setLocationName(photoLocation)
                filterWithLocation.setLocationType("Location")
                filterWithLocation.setTime(photoTime)
                startTimes = self.GetStartTimes(filterWithLocation)
                if startTimes:
                    photoMinutes = 60 * int(photoTime[0:2]) + int(photoTime[3:5])
                    _valid = [t for t in startTimes if _hhmm_to_minutes(t) is not None]
                    if _valid:
                        photoTime = min(_valid, key=lambda t: abs(_hhmm_to_minutes(t) - photoMinutes))

        else:
            photoLocation = ""

        # if no single location matched the photo, but we have a date, find which checklist is closest to the photo datetime
        if photoLocation == "" and photoDate != "":
            # try finding a checklist with the right date
            filter = code_Filter.Filter()
            filter.setStartDate(photoDate)
            filter.setEndDate(photoDate)
            locations = self.GetLocations(filter, "OnlyLocations")

            if len(locations) == 1:
                photoLocation = locations[0]
                if photoTime != "":
                    # Pick the checklist whose window [start, start+duration] is closest
                    # to the photo time; distance = 0 when the photo falls inside the window.
                    checklists = self.GetChecklists(filter)
                    if checklists:
                        photoMinutes = 60 * int(photoTime[0:2]) + int(photoTime[3:5])
                        photoTime = min(checklists,
                                        key=lambda c: _checklist_distance(c, photoMinutes))[5]
                else:
                    possibleStartTimes = self.GetStartTimes(filter)
                    if possibleStartTimes:
                        photoTime = possibleStartTimes[0]
            
            # if more than one location was found, find which was visited closest to the photo time
            elif len(locations) > 1 and photoTime != "":
                filter = code_Filter.Filter()
                filter.setStartDate(photoDate)
                filter.setEndDate(photoDate)
                checklists = self.GetChecklists(filter)
                if checklists:
                    photoMinutesSinceMidnight = 60 * int(photoTime[0:2]) + int(photoTime[3:5])
                    best = min(checklists,
                               key=lambda c: _checklist_distance(c, photoMinutesSinceMidnight))
                    photoLocation = best[3]
                    photoTime     = best[5]

        # AM/PM fallback: if a date matched but no checklist window covers the photo's EXIF
        # time, the camera clock may be 12 hours off — retry with the time toggled by 12 hours
        if dateMatchFound and not timeMatchFound and exifPhotoTime != "":
            toggledHour = (int(exifPhotoTime[0:2]) + 12) % 24
            toggledTime = f"{toggledHour:02d}:{exifPhotoTime[3:5]}"

            filter = code_Filter.Filter()
            filter.setStartDate(photoDate)
            filter.setEndDate(photoDate)
            filter.setTime(toggledTime)
            toggledLocations = self.GetLocations(filter, "OnlyLocations")

            if len(toggledLocations) == 1:
                photoLocation = toggledLocations[0]
                photoTime = toggledTime
                filterWithLocation = code_Filter.Filter()
                filterWithLocation.setStartDate(photoDate)
                filterWithLocation.setEndDate(photoDate)
                filterWithLocation.setLocationName(photoLocation)
                filterWithLocation.setLocationType("Location")
                filterWithLocation.setTime(toggledTime)
                startTimes = self.GetStartTimes(filterWithLocation)
                if startTimes:
                    toggledMinutes = 60 * toggledHour + int(toggledTime[3:5])
                    _valid = [t for t in startTimes if _hhmm_to_minutes(t) is not None]
                    if _valid:
                        photoTime = min(_valid, key=lambda t: abs(_hhmm_to_minutes(t) - toggledMinutes))
            elif len(toggledLocations) > 1:
                filter = code_Filter.Filter()
                filter.setStartDate(photoDate)
                filter.setEndDate(photoDate)
                checklists = self.GetChecklists(filter)
                if checklists:
                    toggledMinutes = 60 * toggledHour + int(toggledTime[3:5])
                    best = min(checklists, key=lambda c: _checklist_distance(c, toggledMinutes))
                    photoLocation = best[3]
                    photoTime = best[5]

        # try to use file name to match commonName using date, time, and location found already
        if photoLocation != "" and photoDate != "" and photoTime != "":
            filter = code_Filter.Filter()
            filter.setLocationType("Location")
            filter.setLocationName(photoLocation)
            filter.setStartDate(photoDate)
            filter.setEndDate(photoDate)
            filter.setTime(photoTime)
            possibleCommonNames = self.GetSpecies(filter)

            # Original case on purpose — the capitalisation is what remains of
            # the spaces removed to build the filename.
            photoCommonName, photoSpeciesConfidence = self._matchSpeciesFromFileName(
                possibleCommonNames, os.path.splitext(str(fileName))[0])

        else:
            photoCommonName = ""
            photoSpeciesConfidence = SPECIES_MATCH_NONE
        
        photoMatchData = {}
        photoMatchData["photoLocation"] = photoLocation
        photoMatchData["photoDate"] = photoDate
        photoMatchData["photoTime"] = photoTime
        photoMatchData["photoCommonName"] = photoCommonName
        photoMatchData["photoSpeciesConfidence"] = photoSpeciesConfidence
        photoMatchData["dateMatchFound"] = dateMatchFound
        photoMatchData["timeMatchFound"] = timeMatchFound

        return(photoMatchData)


    def removeUnfoundPhotos(self):

        count = 0
        
        # method to remove photos from database
        # create filter with no settings to retrieve every photo in db
        filter = code_Filter.Filter()
        
        # get all sightings with photos
        sightings = self.GetSightingsWithPhotos(filter)

        for s in sightings:
            for p in s["photos"]:
                if not os.path.isfile(p):
                    s["photos"].remove(p)
                    count += 1

        # return the number of removed files
        return(count)
    

    def removePhotoFromDatabase(self, location, date, time, commonName, photoFileName):

        # method to remove photos from database
        filter = code_Filter.Filter()
        filter.setLocationType("Location")
        filter.setLocationName(location)
        if date != "":
            filter.setStartDate(date)
            filter.setEndDate(date)
        if time != "":
            filter.setTime(time)
        filter.setSpeciesName(commonName)
        
        # get sightings that match the filter. Should only be a single sighting.
        sightings = self.GetSightingsWithPhotos(filter)

        for s in sightings:
            if "photos" in s:
                for p in s["photos"]:
                    if os.path.normcase(p["fileName"]) == os.path.normcase(photoFileName):
                        s["photos"].remove(p)

            # if we've removed all the photos for this sighting, we need to remove the "photos" entry in the dict
            if len(s["photos"]) == 0:
                s.pop("photos", None)
                

    def getPhotoData(self, fileName, exif_dict=None):

        photoData = {}

        # use provided exif_dict (pre-loaded by caller) or load from file
        if exif_dict is None:
            try:
                exif_dict = piexif.load(fileName)
            except:
                exif_dict = {}
             
        try:
            photoCamera = exif_dict["0th"][piexif.ImageIFD.Model].decode("utf-8")
        except:
            photoCamera = ""
        try:
            photoLens = exif_dict["Exif"][piexif.ExifIFD.LensModel].decode("utf-8")
        except:
            photoLens = ""
        try:        
            shutterSpeedFraction = exif_dict["Exif"][piexif.ExifIFD.ExposureTime]
            photoShutterSpeed = floor(shutterSpeedFraction[1]/shutterSpeedFraction[0])
            photoShutterSpeed = "1/" + str(photoShutterSpeed)
        except:
            photoShutterSpeed = ""
        try:
            photoAperture = exif_dict["Exif"][piexif.ExifIFD.FNumber]
            photoAperture = round(photoAperture[0] / photoAperture[1], 1)
        except:
            photoAperture = ""                    
        try:
            photoISO = exif_dict["Exif"][piexif.ExifIFD.ISOSpeedRatings]
        except:
            photoISO = ""                
        try:
            photoFocalLength = exif_dict["Exif"][piexif.ExifIFD.FocalLength]
            photoFocalLength = floor(photoFocalLength[0] / photoFocalLength[1])
            photoFocalLength = str(photoFocalLength) + " mm"                    
        except:
            photoFocalLength = ""  
        
        # get photo date from EXIF
        try:
            photoDateTime = exif_dict["Exif"][piexif.ExifIFD.DateTimeOriginal].decode("utf-8")
            
            #parse EXIF data for date/time components
            photoExifDate = photoDateTime[0:4] + "-" + photoDateTime[5:7] + "-" + photoDateTime[8:10]
            photoExifTime = photoDateTime[11:13] + ":" + photoDateTime[14:16]
        except:
            photoExifDate = "Date unknown"
            photoExifTime = "Time unknown"
        
        # Exact shooting time for Rename Media — extracted from the EXIF already
        # loaded above, so it is cached in the catalog and never re-read per file.
        exif_dt, exif_sub, exif_bad = _exif_datetime_from_dict(exif_dict)

        photoData["fileName"] = fileName
        photoData["camera"] = photoCamera
        photoData["lens"] = photoLens
        photoData["shutterSpeed"] = str(photoShutterSpeed)
        photoData["aperture"] = str(photoAperture)
        photoData["iso"] = str(photoISO)
        photoData["focalLength"] = str(photoFocalLength)
        photoData["time"] = photoExifTime
        photoData["date"] = photoExifDate
        photoData["rating"] = "0"
        photoData["notes"] = ""
        photoData["exifDatetime"] = exif_dt
        photoData["exifSubsec"] = exif_sub
        photoData["exifDateInvalid"] = exif_bad

        return(photoData)


    def getComboDataForPhoto(self, photoMatchData, allDates=None):
        """Pre-compute all combo box data for a photo so worker threads can do
        this work in parallel rather than blocking the main thread.

        allDates (the unfiltered date list for the date combo) is identical for
        every photo and scans the whole database to build — callers processing
        many photos should compute it once and pass it in."""

        photoDate = photoMatchData["photoDate"]
        photoLocation = photoMatchData["photoLocation"]
        photoTime = photoMatchData["photoTime"]

        # all dates in db (for the date combo box)
        if allDates is None:
            allDates = self.GetDates(code_Filter.Filter())

        # locations visited on the matched date
        locationsByDate = []
        if photoDate:
            f = code_Filter.Filter()
            f.setStartDate(photoDate)
            f.setEndDate(photoDate)
            locationsByDate = self.GetLocations(f)

        # start times for the matched date + location
        timesByDateAndLocation = []
        if photoDate and photoLocation:
            f = code_Filter.Filter()
            f.setStartDate(photoDate)
            f.setEndDate(photoDate)
            f.setLocationName(photoLocation)
            f.setLocationType("Location")
            timesByDateAndLocation = self.GetStartTimes(f)

        # species on the matched checklist
        speciesByChecklist = []
        if photoDate and photoLocation and photoTime:
            f = code_Filter.Filter()
            f.setLocationType("Location")
            f.setLocationName(photoLocation)
            f.setStartDate(photoDate)
            f.setEndDate(photoDate)
            f.setTime(photoTime)
            speciesByChecklist = self.GetSpecies(f)

        return {
            "allDates": allDates,
            "locationsByDate": locationsByDate,
            "timesByDateAndLocation": timesByDateAndLocation,
            "speciesByChecklist": speciesByChecklist,
        }


    # ------------------------------------------------------------------
    # Audio: filename date parsing, metadata, checklist matching, combo data
    # ------------------------------------------------------------------

    def _parseDateTimeFromFilename(self, filepath):
        """Try to parse a recording date/time from the filename.
        Returns (date_str 'YYYY-MM-DD', time_str 'HH:MM') or ('', '')."""
        name = os.path.splitext(os.path.basename(filepath))[0]
        S = r'[^0-9]?'
        year_p = r'(20\d\d)'
        mon_p  = r'(0[1-9]|1[0-2])'
        day_p  = r'(0[1-9]|[12]\d|3[01])'
        hr_p   = r'([01]\d|2[0-3])'
        min_p  = r'([0-5]\d)'

        # YYYY[sep]MM[sep]DD optionally followed by [sep]HH[sep]MM
        m = re.search(
            year_p + S + mon_p + S + day_p +
            r'(?:' + S + hr_p + S + min_p + r')?',
            name,
        )
        if m:
            y, mo, d = m.group(1), m.group(2), m.group(3)
            h, mi = m.group(4), m.group(5)
            return f"{y}-{mo}-{d}", (f"{h}:{mi}" if h and mi else "")

        # MM[sep]DD[sep]YYYY optionally followed by [sep]HH[sep]MM
        m = re.search(
            mon_p + S + day_p + S + year_p +
            r'(?:' + S + hr_p + S + min_p + r')?',
            name,
        )
        if m:
            mo, d, y = m.group(1), m.group(2), m.group(3)
            h, mi = m.group(4), m.group(5)
            return f"{y}-{mo}-{d}", (f"{h}:{mi}" if h and mi else "")

        # Fall back to a 2-digit year: YY[sep]MM[sep]DD optionally followed by
        # [sep]HH[sep]MM — e.g. the Zoom F3's 260702_007 → 2026-07-02.  Only
        # reached when no 4-digit-year date matched, so YYYYMMDD is preferred.
        # The lookbehind stops YY from being grabbed out of the middle of a
        # longer digit run; a 2-digit year is assumed to be 20YY.
        yy_p = r'(\d\d)'
        m = re.search(
            r'(?<!\d)' + yy_p + S + mon_p + S + day_p +
            r'(?:' + S + hr_p + S + min_p + r')?',
            name,
        )
        if m:
            yy, mo, d = m.group(1), m.group(2), m.group(3)
            h, mi = m.group(4), m.group(5)
            return f"20{yy}-{mo}-{d}", (f"{h}:{mi}" if h and mi else "")

        return "", ""

    def getRecordingData(self, fileName):
        """Return a dict of file-level audio metadata."""
        recordingData = {"fileName": fileName, "rating": "0", "notes": ""}

        meta_date, meta_time = _read_wav_metadata_datetime(fileName)
        fn_date, fn_time = self._parseDateTimeFromFilename(fileName)
        # Embedded file metadata date/time, kept separately from the assigned
        # date/time so the UI can show the user what the file itself records.
        recordingData["metaDate"] = meta_date or ""
        recordingData["metaTime"] = meta_time or ""
        if meta_date:
            recordingData["date"] = meta_date
            recordingData["time"] = meta_time
            recordingData["dateSource"] = "metadata"
        else:
            recordingData["date"] = fn_date if fn_date else "Date unknown"
            recordingData["time"] = fn_time if fn_time else "Time unknown"
            recordingData["dateSource"] = "filename"

        try:
            mtime = os.path.getmtime(fileName)
            recordingData["mtime"] = datetime.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
        except Exception:
            recordingData["mtime"] = ""

        # Audio format metadata via libsndfile (all formats incl. 24-bit, 32-bit
        # float, FLAC); the stdlib wave module can't read those.
        try:
            info = _sf.info(fileName) if _sf is not None else None
            if info is None:
                raise ValueError
            dur = info.frames / info.samplerate if info.samplerate else 0
            m_part, s_part = divmod(int(dur), 60)
            recordingData["duration"] = f"{m_part}:{s_part:02d}"
            recordingData["sampleRate"] = f"{info.samplerate} Hz"
            recordingData["bitDepth"] = _bit_depth_label(info.subtype)
            recordingData["channels"] = "Stereo" if info.channels == 2 else "Mono"
        except Exception:
            recordingData["duration"] = ""
            recordingData["sampleRate"] = ""
            recordingData["bitDepth"] = ""
            recordingData["channels"] = ""

        recordingData["device"] = _read_wav_device(fileName)
        # What the FILE itself reported, kept apart from "device" because the
        # catalog's value may be a user override.  Re-read on every card build
        # (this method already runs per card), so the way back to the file's own
        # value never has to be stored — the WAV is never written, so it can't
        # drift.  Derived, never persisted: the catalog writers list keys
        # explicitly.
        recordingData["fileDevice"] = recordingData["device"]
        # No recorder writes the microphone into the file (checked across BWF
        # bext / RIFF INFO / iXML), so it is only ever set by the user, via a
        # rig in Manage Recordings.
        recordingData["microphone"] = ""

        return recordingData

    def getRecordingMetaDatetime(self, filepath):
        """Return a recording's embedded (date 'YYYY-MM-DD', time 'HH:MM'), or
        ('', ''). Lightweight header read used by Rename Media to backfill the
        cached metaDate/metaTime for catalogs that predate that field."""
        return _read_wav_metadata_datetime(filepath)

    def readWavMetadateDatetime(self, filepath):
        """Return WAV metadata datetime as an EXIF-format string, or None.

        Returns 'YYYY:MM:DD HH:MM:00' when both date and time are found,
        'YYYY:MM:DD' when only a date is found, or None when no metadata
        datetime exists.  The EXIF format makes the result usable directly
        in the exifDatetime slot in Rename Media rows.
        """
        d, t = _read_wav_metadata_datetime(filepath)
        if not d:
            return None
        exif_date = d.replace('-', ':')
        if t and len(t) >= 5:
            return f'{exif_date} {t[0:2]}:{t[3:5]}:00'
        return exif_date

    def matchRecording(self, file):
        """Suggest a checklist match for a WAV file, preferring embedded metadata
        over filename-based date/time parsing when metadata is available."""
        meta_date, meta_time = _read_wav_metadata_datetime(file)
        fn_date, fn_time = self._parseDateTimeFromFilename(file)
        recordingDate = meta_date or fn_date
        recordingTime = meta_time or fn_time
        rawRecordingTime = recordingTime

        dateMatchFound = False
        timeMatchFound = False
        if recordingDate:
            _df = code_Filter.Filter()
            _df.setStartDate(recordingDate)
            _df.setEndDate(recordingDate)
            dateMatchFound = len(self.GetLocations(_df, "OnlyLocations")) > 0
            if dateMatchFound and recordingTime:
                _tf = code_Filter.Filter()
                _tf.setStartDate(recordingDate)
                _tf.setEndDate(recordingDate)
                _tf.setTime(recordingTime)
                timeMatchFound = len(self.GetLocations(_tf, "OnlyLocations")) > 0
            elif dateMatchFound:
                timeMatchFound = True

        recordingLocation = ""
        f = code_Filter.Filter()
        f.setStartDate(recordingDate)
        f.setEndDate(recordingDate)
        f.setTime(recordingTime)
        locations = self.GetLocations(f, "OnlyLocations")

        if len(locations) == 1:
            recordingLocation = locations[0]
            if recordingTime:
                fwl = code_Filter.Filter()
                fwl.setStartDate(recordingDate)
                fwl.setEndDate(recordingDate)
                fwl.setLocationName(recordingLocation)
                fwl.setLocationType("Location")
                fwl.setTime(recordingTime)
                startTimes = self.GetStartTimes(fwl)
                if startTimes:
                    am = 60 * int(recordingTime[0:2]) + int(recordingTime[3:5])
                    _valid = [t for t in startTimes if _hhmm_to_minutes(t) is not None]
                    if _valid:
                        recordingTime = min(_valid, key=lambda t: abs(_hhmm_to_minutes(t) - am))
        else:
            recordingLocation = ""

        if recordingLocation == "" and recordingDate:
            f2 = code_Filter.Filter()
            f2.setStartDate(recordingDate)
            f2.setEndDate(recordingDate)
            locs2 = self.GetLocations(f2, "OnlyLocations")
            if len(locs2) == 1:
                recordingLocation = locs2[0]
                if recordingTime:
                    checklists = self.GetChecklists(f2)
                    if checklists:
                        am = 60 * int(recordingTime[0:2]) + int(recordingTime[3:5])
                        recordingTime = min(checklists, key=lambda c: _checklist_distance(c, am))[5]
                else:
                    pts = self.GetStartTimes(f2)
                    if pts:
                        recordingTime = pts[0]
            elif len(locs2) > 1 and recordingTime:
                checklists = self.GetChecklists(f2)
                if checklists:
                    am = 60 * int(recordingTime[0:2]) + int(recordingTime[3:5])
                    best = min(checklists, key=lambda c: _checklist_distance(c, am))
                    recordingLocation = best[3]
                    recordingTime = best[5]

        # Species name matching from filename (same algorithm as matchPhoto)
        recordingCommonName = ""
        recordingSpeciesConfidence = SPECIES_MATCH_NONE
        if recordingLocation and recordingDate and recordingTime:
            f3 = code_Filter.Filter()
            f3.setLocationType("Location")
            f3.setLocationName(recordingLocation)
            f3.setStartDate(recordingDate)
            f3.setEndDate(recordingDate)
            f3.setTime(recordingTime)
            possibleNames = self.GetSpecies(f3)

            # original case: see the note in matchPhoto
            recordingCommonName, recordingSpeciesConfidence = self._matchSpeciesFromFileName(
                possibleNames, os.path.splitext(os.path.basename(file))[0])

        return {
            "recordingLocation": recordingLocation,
            "recordingDate": recordingDate,
            "recordingTime": recordingTime,
            "recordingCommonName": recordingCommonName,
            "recordingSpeciesConfidence": recordingSpeciesConfidence,
            "dateMatchFound": dateMatchFound,
            "timeMatchFound": timeMatchFound,
        }

    def getComboDataForAudio(self, audioMatchData, allDates=None):
        """Pre-compute combo box data for a new recording file (date-first cascade).

        allDates (the unfiltered date list) is identical for every recording
        and scans the whole database to build — callers processing many files
        should compute it once and pass it in."""
        recordingDate = audioMatchData.get("recordingDate", "")
        recordingLocation = audioMatchData.get("recordingLocation", "")
        recordingTime = audioMatchData.get("recordingTime", "")

        if allDates is None:
            allDates = self.GetDates(code_Filter.Filter())

        locationsByDate = []
        if recordingDate:
            f = code_Filter.Filter()
            f.setStartDate(recordingDate)
            f.setEndDate(recordingDate)
            locationsByDate = self.GetLocations(f)

        timesByDateAndLocation = []
        if recordingDate and recordingLocation:
            f = code_Filter.Filter()
            f.setStartDate(recordingDate)
            f.setEndDate(recordingDate)
            f.setLocationName(recordingLocation)
            f.setLocationType("Location")
            timesByDateAndLocation = self.GetStartTimes(f)

        speciesByChecklist = []
        if recordingDate and recordingLocation and recordingTime:
            f = code_Filter.Filter()
            f.setLocationType("Location")
            f.setLocationName(recordingLocation)
            f.setStartDate(recordingDate)
            f.setEndDate(recordingDate)
            f.setTime(recordingTime)
            speciesByChecklist = self.GetSpecies(f)

        return {
            "allDates": allDates,
            "locationsByDate": locationsByDate,
            "timesByDateAndLocation": timesByDateAndLocation,
            "speciesByChecklist": speciesByChecklist,
        }

    def getComboDataForAudioExisting(self, sighting):
        """Pre-compute combo box data for an audio recording already in the catalog."""
        allLocations = list(self.locationList)

        f = code_Filter.Filter()
        f.setLocationName(sighting["location"])
        f.setLocationType("Location")
        datesByLocation = self.GetDates(f)

        f2 = code_Filter.Filter()
        f2.setLocationName(sighting["location"])
        f2.setLocationType("Location")
        f2.setStartDate(sighting["date"])
        f2.setEndDate(sighting["date"])
        timesByLocationAndDate = self.GetStartTimes(f2)

        f3 = code_Filter.Filter()
        f3.setChecklistID(sighting.get("checklistID", ""))
        speciesByChecklist = self.GetSpecies(f3)

        return {
            "allLocations": allLocations,
            "datesByLocation": datesByLocation,
            "timesByLocationAndDate": timesByLocationAndDate,
            "speciesByChecklist": speciesByChecklist,
        }

    def addPhotoToDatabase(self, filter, photoData, skip_file_check=False):

        if not skip_file_check and not os.path.isfile(photoData["fileName"]):
            return None

        # Fast path: if filter has checklistID + speciesName, scan directly
        # instead of running the full GetSightings filter machinery.
        checklistID = filter.getChecklistID()
        speciesName = filter.getSpeciesName()
        if checklistID and speciesName and checklistID in self.checklistDict:
            candidates = self.checklistDict[checklistID]
            s = next((c for c in candidates
                      if c["commonName"] == speciesName
                      or c.get("subspeciesName") == speciesName), None)
        else:
            sightings = self.GetSightings(filter)
            s = sightings[0] if sightings else None

        if s is not None:
            if "photos" not in s:
                s["photos"] = [photoData]
            elif photoData not in s["photos"]:
                s["photos"].append(photoData)
            self.addPhotoDataToDb(photoData)
            return s

        return None

    def writePhotoDataToFile(self, fileName, preserveUnmatched=True):

        filter = code_Filter.Filter()
        photoSightings = self.GetSightingsWithPhotos(filter)
        recordingSightings = self.GetSightingsWithRecordings(filter)

        written_photos = set()
        written_audio = set()

        try:
            with open(fileName, mode='w', encoding='utf-8') as f:
                # Wave 1: photos
                for s in photoSightings:
                    for p in s["photos"]:
                        record = {
                            "type":        "photo",
                            "ChecklistID": s["checklistID"],
                            "CommonName":  fullSpeciesName(s),
                            "Location":    s.get("location", ""),
                            "Date":        s.get("date", ""),
                            "FileName":    p["fileName"],
                            "Camera":      p["camera"],
                            "Lens":        p["lens"],
                            "ShutterSpeed": p["shutterSpeed"],
                            "Aperture":    p["aperture"],
                            "ISO":         p["iso"],
                            "FocalLength": p["focalLength"],
                            "Rating":      p["rating"],
                            "Notes":       p.get("notes", ""),
                        }
                        record.update(_photo_exif_fields(p))
                        f.write(json.dumps(record) + '\n')
                        written_photos.add(p["fileName"])
                # Wave 2: audio
                for s in recordingSightings:
                    for a in s["audio"]:
                        record = {
                            "type":        "audio",
                            "ChecklistID": s["checklistID"],
                            "CommonName":  fullSpeciesName(s),
                            "Location":    s.get("location", ""),
                            "Date":        s.get("date", ""),
                            "FileName":    a["fileName"],
                            "Duration":    a.get("duration", ""),
                            "SampleRate":  a.get("sampleRate", ""),
                            "BitDepth":    a.get("bitDepth", ""),
                            "Channels":    a.get("channels", ""),
                            "Device":      a.get("device", ""),
                            "Microphone":  a.get("microphone", ""),
                            "Rating":      a.get("rating", "0"),
                            "Notes":       a.get("notes", ""),
                        }
                        record.update(_recording_meta_fields(a))
                        f.write(json.dumps(record) + '\n')
                        written_audio.add((a["fileName"], s["checklistID"],
                                           fullSpeciesName(s)))

                # Wave 3: records that never attached on load.  They are
                # invisible to the two waves above — that is the whole problem
                # — so without this the rewrite deletes them.  Written last and
                # verbatim, minus any the waves above have already claimed: the
                # loader lets the last line for a key win, so a preserved record
                # must never be allowed to shadow a live one.  (A photo's key is
                # its filename alone; a recording's is file + checklist +
                # species.)
                if preserveUnmatched:
                    for item in self.unmatchedCatalogRecords:
                        raw = item["raw"]
                        if item["kind"] == "photo":
                            if item["fileName"] in written_photos:
                                continue
                        else:
                            key = (item["fileName"], item["checklistID"],
                                   item["commonName"])
                            if key in written_audio:
                                continue
                        f.write(json.dumps(raw) + '\n')
        except IOError as err:
            msg = QMessageBox()
            msg.setIcon(QMessageBox.Icon.Warning)
            msg.setText("Error occurred while saving the media catalog to disk.\n" + str(err))
            msg.setWindowTitle("Save Error")
            msg.setStandardButtons(QMessageBox.StandardButton.Ok)
            msg.exec()


    def appendPhotoToJsonl(self, sighting, photoData):
        if not self.photoDataFile or not self.photoDataFile.lower().endswith(".jsonl"):
            return
        record = {
            "type":        "photo",
            "ChecklistID": sighting["checklistID"],
            "CommonName":  fullSpeciesName(sighting),
            # Where and when the sighting was: carried in the record so it can
            # still be identified to the user if the sighting ever drops out of
            # the open eBird data file.
            "Location":    sighting.get("location", ""),
            "Date":        sighting.get("date", ""),
            "FileName":    photoData["fileName"],
            "Camera":      photoData["camera"],
            "Lens":        photoData["lens"],
            "ShutterSpeed": photoData["shutterSpeed"],
            "Aperture":    photoData["aperture"],
            "ISO":         photoData["iso"],
            "FocalLength": photoData["focalLength"],
            "Rating":      photoData["rating"],
            "Notes":       photoData.get("notes", ""),
        }
        record.update(_photo_exif_fields(photoData))
        with open(self.photoDataFile, mode='a', encoding='utf-8') as f:
            f.write(json.dumps(record) + '\n')


    def appendPhotoDeletionToJsonl(self, fileName):
        if not self.photoDataFile or not self.photoDataFile.lower().endswith(".jsonl"):
            return
        with open(self.photoDataFile, mode='a', encoding='utf-8') as f:
            f.write(json.dumps({"FileName": fileName, "deleted": True}) + '\n')

    def addRecordingToDatabase(self, filter, recordingData, skip_file_check=False):
        if not skip_file_check and not os.path.isfile(recordingData["fileName"]):
            return None

        checklistID = filter.getChecklistID()
        speciesName = filter.getSpeciesName()
        if checklistID and speciesName and checklistID in self.checklistDict:
            candidates = self.checklistDict[checklistID]
            s = next((c for c in candidates
                      if c["commonName"] == speciesName
                      or c.get("subspeciesName") == speciesName), None)
        else:
            sightings = self.GetSightings(filter)
            s = sightings[0] if sightings else None

        if s is not None:
            if "audio" not in s:
                s["audio"] = [recordingData]
            elif recordingData not in s["audio"]:
                s["audio"].append(recordingData)
            return s

        return None

    def removeRecordingFromDatabase(self, location, date, time, commonName, audioFileName):
        f = code_Filter.Filter()
        f.setLocationName(location)
        f.setLocationType("Location")
        f.setStartDate(date)
        f.setEndDate(date)
        f.setTime(time)
        f.setSpeciesName(commonName)
        sightings = self.GetSightingsWithRecordings(f)
        for s in sightings:
            if "audio" in s:
                s["audio"] = [a for a in s["audio"] if a["fileName"] != audioFileName]
                if not s["audio"]:
                    del s["audio"]

    def removeRecordingFileFromDatabase(self, audioFileName, commonName=None):
        """Strip the audio entry from sightings.  With commonName, only that
        species' sightings are touched — the file stays assigned to any other
        species."""
        for s in self.sightingList:
            if "audio" in s:
                if commonName is not None and fullSpeciesName(s) != commonName:
                    continue
                s["audio"] = [a for a in s["audio"] if a["fileName"] != audioFileName]
                if not s["audio"]:
                    del s["audio"]

    def isMediaFileReferenced(self, fileName):
        """True if any sighting still references this media file, as a photo or a
        recording.  Used after a catalog removal to decide whether the file's
        on-disk cache can be evicted (a recording may remain assigned to other
        species; an edited file is removed then re-added, so it stays referenced)."""
        for s in self.sightingList:
            for p in s.get("photos", []):
                if p.get("fileName") == fileName:
                    return True
            for a in s.get("audio", []):
                if a.get("fileName") == fileName:
                    return True
        return False

    def getSpeciesForRecordingFile(self, audioFileName):
        """Sorted unique full names (subspecies included) of every sighting
        this file is assigned to — the names its catalog records carry."""
        species = set()
        for s in self.sightingList:
            for a in s.get("audio", []):
                if a["fileName"] == audioFileName:
                    species.add(fullSpeciesName(s))
        return sorted(species)

    def appendRecordingToJsonl(self, sighting, recordingData):
        if not self.photoDataFile or not self.photoDataFile.lower().endswith(".jsonl"):
            return
        record = {
            "type": "audio",
            "ChecklistID": sighting["checklistID"],
            "Location":    sighting.get("location", ""),
            "Date":        sighting.get("date", ""),
            "CommonName":  fullSpeciesName(sighting),
            "FileName":    recordingData["fileName"],
            "Duration":    recordingData.get("duration", ""),
            "SampleRate":  recordingData.get("sampleRate", ""),
            "BitDepth":    recordingData.get("bitDepth", ""),
            "Channels":    recordingData.get("channels", ""),
            "Device":      recordingData.get("device", ""),
            "Microphone":  recordingData.get("microphone", ""),
            "Rating":      recordingData.get("rating", "0"),
            "Notes":       recordingData.get("notes", ""),
        }
        record.update(_recording_meta_fields(recordingData))
        with open(self.photoDataFile, mode='a', encoding='utf-8') as f:
            f.write(json.dumps(record) + '\n')

    def appendRecordingDeletionToJsonl(self, fileName, commonName=None):
        """Deletion record for a recording.  Without commonName it revokes the
        file for every species (the original format); with commonName the
        replay only drops that species' assignment."""
        if not self.photoDataFile or not self.photoDataFile.lower().endswith(".jsonl"):
            return
        record = {"type": "audio", "FileName": fileName, "deleted": True}
        if commonName is not None:
            record["CommonName"] = commonName
        with open(self.photoDataFile, mode='a', encoding='utf-8') as f:
            f.write(json.dumps(record) + '\n')

    def photoDataFromCatalogRecord(self, row):
        """In-memory photo dict for one catalog record — what the loader
        attaches, and what Unattached Media reassigns."""
        photoData = {}
        photoData["fileName"] = row.get("FileName", "")
        photoData["camera"] = row.get("Camera", "")
        photoData["lens"] = row.get("Lens", "")
        photoData["shutterSpeed"] = row.get("ShutterSpeed", "")
        photoData["aperture"] = row.get("Aperture", "")
        photoData["iso"] = row.get("ISO", "")
        photoData["focalLength"] = row.get("FocalLength", "")
        rating = row.get("Rating", "0")
        photoData["rating"] = rating if rating in ["0","1","2","3","4","5"] else "0"
        photoData["notes"] = row.get("Notes", "")
        # Cached EXIF capture time (present only once gleaned); absent →
        # Rename Media reads it on demand and caches it back.
        if "ExifDateTime" in row:
            photoData["exifDatetime"] = row.get("ExifDateTime") or None
            photoData["exifSubsec"] = row.get("ExifSubSec") or None
            photoData["exifDateInvalid"] = bool(row.get("ExifDateInvalid"))
        return photoData


    def recordingDataFromCatalogRecord(self, row):
        """In-memory recording dict for one catalog record — what the loader
        attaches, and what Unattached Media reassigns."""
        recordingData = {}
        recordingData["fileName"] = fn = row.get("FileName", "")
        recordingData["duration"] = row.get("Duration", "")
        sr_val = row.get("SampleRate", "")
        bd_val = row.get("BitDepth", "")
        ch_val = row.get("Channels", "")
        # Backfill format fields for catalogs written before these were
        # captured (one cheap header read via libsndfile).
        if (not sr_val or not bd_val or not ch_val) and os.path.isfile(fn):
            g_sr, g_bd, g_ch = _glean_audio_format(fn)
            sr_val = sr_val or g_sr
            bd_val = bd_val or g_bd
            ch_val = ch_val or g_ch
        recordingData["sampleRate"] = sr_val
        recordingData["bitDepth"] = bd_val
        recordingData["channels"] = ch_val
        # Recording device: backfill from the file if not persisted yet.
        dev_val = row.get("Device", "")
        if not dev_val and "Device" not in row and os.path.isfile(fn):
            dev_val = _read_wav_device(fn)
        recordingData["device"] = dev_val
        # Microphone is never in the file — absent means nobody has
        # assigned a rig to this recording yet.
        recordingData["microphone"] = row.get("Microphone", "")
        rating = row.get("Rating", "0")
        recordingData["rating"] = rating if rating in ["0","1","2","3","4","5"] else "0"
        recordingData["notes"] = row.get("Notes", "")
        # Cached embedded date/time (present only once gleaned); absent →
        # Rename Media reads it on demand and caches it back.
        if "MetaDate" in row:
            recordingData["metaDate"] = row.get("MetaDate") or ""
            recordingData["metaTime"] = row.get("MetaTime") or ""
        return recordingData


    def suggestSpeciesForUnattached(self, item):
        """The one species on an unattached item's checklist it most likely
        became, or "" when there is no single answer.

        Only for media whose checklist is still in the eBird file but no longer
        has the old name — a rename, a split, a refined identification.  Tests
        run in order, each looking for exactly one candidate among the
        checklist's species; a test with several candidates stops the search
        (a guess between two is no suggestion):
          1. one name contains the other ("Warbling Vireo" →
             "Western Warbling Vireo");
          2. same genus, when the old name is in the taxonomy file;
          3. same last word, the group noun ("Hooded Crow" → "Carrion Crow").
        The user confirms every suggestion before anything is saved.
        """
        if item.get("reason") != "species":
            return ""
        old = item.get("commonName", "")
        if not old:
            return ""
        # Candidates by FULL name, the name media is saved under — so a
        # checklist with two crossbill types offers both, and a suggestion
        # names the exact group.
        peers = {}
        for s in self.checklistDict.get(item.get("checklistID", ""), []):
            peers.setdefault(fullSpeciesName(s), s)
        peers.pop(old, None)
        if not peers:
            return ""

        # Compare on the species part: a saved subspecies group ("Willet
        # (Western)") must still find "Prairie Willet", and its last word is
        # "Willet", not "(Western)".
        oldBase = baseSpeciesName(old).lower()

        def _contains(name):
            b = baseSpeciesName(name).lower()
            return oldBase in b or b in oldBase

        oldSci = (self.sciNameByCommonName.get(old)
                  or self.sciNameByCommonName.get(baseSpeciesName(old), ""))
        oldGenus = oldSci.split(" ")[0] if oldSci else ""

        def _sameGenus(name):
            sci = peers[name].get("scientificName", "")
            return bool(oldGenus) and sci.split(" ")[0] == oldGenus

        oldNoun = oldBase.split(" ")[-1]

        def _sameNoun(name):
            return baseSpeciesName(name).split(" ")[-1].lower() == oldNoun

        for test in (_contains, _sameGenus, _sameNoun):
            hits = [n for n in peers if test(n)]
            if len(hits) == 1:
                return hits[0]
            if len(hits) > 1:
                return ""
        return ""


    def unattachedFingerprint(self):
        """A short digest of the unattached media, so the notice after a load
        fires only when the set has changed since the user last saw it."""
        keys = sorted((u["kind"], u["fileName"], u["checklistID"], u["commonName"])
                      for u in self.unmatchedCatalogRecords)
        return hashlib.sha1(json.dumps(keys).encode("utf-8")).hexdigest() if keys else ""


    def forgetUnattached(self, item):
        """Drop one unattached item once it has been reassigned, so a later
        catalog rewrite doesn't also write its stale record back out (see the
        Wave 3 note in writePhotoDataToFile)."""
        self.unmatchedCatalogRecords = [
            u for u in self.unmatchedCatalogRecords if u is not item]


    def _noteUnmatchedRecord(self, record, kind):
        """Remember a catalog record that found no sighting on load.

        Everything that rewrites the catalog does so from memory, so a record
        that never attached is invisible to the writer and would be dropped.
        Capturing it here — at the one place that knows it failed — keeps the
        raw line so it can be written back out, and lets the user be shown
        exactly what is at stake before anything rewrites the file.

        Three situations produce one of these, and they want different
        remedies, so the reason is recorded alongside:

        * the open eBird data file is older than the catalog;
        * the checklist was deleted on the eBird web site;
        * the checklist is still there but its species list changed — a
          refined identification ("jaeger sp." becoming "Pomarine Jaeger"), an
          eBird taxonomy revision, or that one species being removed.

        The first two are indistinguishable from the file alone and both leave
        the checklist missing; the third leaves it present, so that much can be
        told apart and is worth telling apart — deleting a renamed species'
        media is almost always wrong.
        """
        checklistID = record.get("ChecklistID", "")
        peers = self.checklistDict.get(checklistID, [])

        # Where and when — what a birder recognises a sighting by, never the
        # checklist number.  Three sources, best first:
        #  1. the record itself, for anything written since records began
        #     carrying Location/Date;
        #  2. any surviving sighting on the same checklist, which covers the
        #     species-changed case and older records alike;
        #  3. the photo's cached EXIF date (a recording's embedded one), which
        #     at least dates it when the checklist is gone altogether.
        # No disk access either way: this runs inside the catalog load.
        location = record.get("Location", "")
        date = record.get("Date", "")
        if peers:
            location = location or peers[0].get("location", "")
            date = date or peers[0].get("date", "")
        if not date:
            # EXIF writes YYYY:MM:DD; normalise so the column reads as a date.
            # Harmless for MetaDate, which is already hyphenated.
            date = (record.get("ExifDateTime") or "" if kind == "photo"
                    else record.get("MetaDate") or "")[:10].replace(":", "-")

        self.unmatchedCatalogRecords.append({
            "raw":         record,          # written back verbatim if preserved
            "kind":        kind,            # "photo" | "audio"
            "reason":      "species" if checklistID in self.checklistDict else "checklist",
            "fileName":    record.get("FileName", ""),
            "commonName":  record.get("CommonName", ""),
            "checklistID": checklistID,
            "location":    location,
            "date":        date,
        })


    def compactJsonlFile(self, preserveUnmatched=True):
        """Rewrite the catalog as one line per record.

        preserveUnmatched=False discards the records that never attached on
        load — only ever at the user's explicit say-so, having been shown
        exactly which ones (see _noteUnmatchedRecord).
        """
        if self.photoDataFile and self.photoDataFile.lower().endswith(".jsonl"):
            self.writePhotoDataToFile(self.photoDataFile,
                                      preserveUnmatched=preserveUnmatched)
            self.photosNeedSaving = False
            if not preserveUnmatched:
                self.unmatchedCatalogRecords = []


    def readPhotoDataFromFile(self, fileName):

        self.photoDataFile = fileName
        self.unmatchedCatalogRecords = []

        if fileName.lower().endswith(".csv"):
            self._readPhotoDataFromCsv(fileName)
        else:
            self._readPhotoDataFromJsonl(fileName)

        self.refreshPhotoLists()
        self.photoDataFileOpenFlag = True


    _CSV_REQUIRED_FIELDS = ("ChecklistID", "CommonName", "FileName", "Camera",
                             "Lens", "ShutterSpeed", "Aperture", "ISO", "FocalLength")

    def _readPhotoDataFromCsv(self, fileName):
        self.csvSkippedRows = 0
        try:
            with open(fileName, mode='r', encoding='utf-8') as photoDataFile:
                csv_reader = csv.DictReader(photoDataFile)
                for row in csv_reader:
                    try:
                        if any(f not in row for f in self._CSV_REQUIRED_FIELDS):
                            self.csvSkippedRows += 1
                            continue
                        photoData = {}
                        filter = code_Filter.Filter()
                        filter.setChecklistID(row["ChecklistID"])
                        filter.setSpeciesName(row["CommonName"])
                        photoData["fileName"] = row["FileName"]
                        photoData["camera"] = row["Camera"]
                        photoData["lens"] = row["Lens"]
                        photoData["shutterSpeed"] = row["ShutterSpeed"]
                        photoData["aperture"] = row["Aperture"]
                        photoData["iso"] = row["ISO"]
                        photoData["focalLength"] = row["FocalLength"]
                        rating = row.get("Rating", "0")
                        photoData["rating"] = rating if rating in ["0","1","2","3","4","5"] else "0"
                        photoData["notes"] = row.get("Notes", "")
                        if "ExifDateTime" in row:
                            photoData["exifDatetime"] = row.get("ExifDateTime") or None
                            photoData["exifSubsec"] = row.get("ExifSubSec") or None
                            photoData["exifDateInvalid"] = bool(row.get("ExifDateInvalid"))
                        if self.addPhotoToDatabase(filter, photoData,
                                                   skip_file_check=True) is None:
                            self._noteUnmatchedRecord(dict(row), "photo")
                    except Exception:
                        # One unusable row must not cost the rest of the catalog.
                        self.csvSkippedRows += 1
        except Exception:
            pass


    def _readPhotoDataFromJsonl(self, fileName):
        try:
            self.jsonlSkippedLines = 0
            photo_state = {}      # fn → record or None
            recordings_state = {}      # (fn, checklistID, commonName) → record

            with open(fileName, encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        record = json.loads(line)
                    except json.JSONDecodeError:
                        self.jsonlSkippedLines += 1
                        continue
                    fn = record.get("FileName", "")
                    if not fn:
                        continue
                    record_type = record.get("type", "photo")
                    if record_type == "audio":
                        if record.get("deleted"):
                            # A CommonName on the deletion scopes it to that
                            # species; older records have none and drop the
                            # file for every species.
                            # A scoped deletion also retires a record saved
                            # under the plain species name before records
                            # carried the full (subspecies) name: that plain
                            # record is the same assignment, older.
                            cn = record.get("CommonName", "")
                            cnBase = baseSpeciesName(cn)
                            for k in [k for k in recordings_state
                                      if k[0] == fn and (not cn or k[2] == cn
                                                         or k[2] == cnBase)]:
                                del recordings_state[k]
                        else:
                            key = (fn, record.get("ChecklistID", ""), record.get("CommonName", ""))
                            recordings_state[key] = record
                    else:
                        photo_state[fn] = None if record.get("deleted") else record

            # A recording saved under its plain species name before records
            # carried the full name, then saved again under the full name,
            # leaves both records live — and the plain one would attach to the
            # FIRST sighting of that species on the checklist, which may be a
            # different subspecies group.  The full-name record supersedes it.
            fullKeys = {(fn, chk, baseSpeciesName(cn))
                        for (fn, chk, cn) in recordings_state
                        if baseSpeciesName(cn) != cn}
            for k in [k for k in recordings_state if k in fullKeys]:
                del recordings_state[k]

            self.photoRecordsInCatalog = (
                sum(1 for v in photo_state.values() if v is not None) + len(recordings_state)
            )

        except Exception:
            # Unreadable or unparseable file: nothing to attach.
            self.jsonlSkippedLines += 1
            return

        # Attach the records outside the file guard, one at a time, so one
        # unusable record costs one record.  This loop used to sit inside a
        # blanket `except Exception: pass` covering the entire read, where any
        # failure stopped the load where it stood and said nothing — and since
        # every photo is written before the first recording, a failure among the
        # photos silently cost every recording in the catalog.
        for fn, row in photo_state.items():
            try:
                if row is None:
                    continue
                filter = code_Filter.Filter()
                filter.setChecklistID(row.get("ChecklistID", ""))
                filter.setSpeciesName(row.get("CommonName", ""))
                photoData = self.photoDataFromCatalogRecord(row)
                if self.addPhotoToDatabase(filter, photoData, skip_file_check=True) is None:
                    self._noteUnmatchedRecord(row, "photo")

            except Exception:
                # One unusable record must not cost the rest of the catalog.
                self.jsonlSkippedLines += 1

        for (fn, checklistID, commonName), row in recordings_state.items():
            try:
                filter = code_Filter.Filter()
                filter.setChecklistID(checklistID)
                filter.setSpeciesName(commonName)
                recordingData = self.recordingDataFromCatalogRecord(row)
                if self.addRecordingToDatabase(filter, recordingData,
                                               skip_file_check=True) is None:
                    self._noteUnmatchedRecord(row, "audio")
            except Exception:
                # One unusable record must not cost the rest of the catalog.
                self.jsonlSkippedLines += 1


    def refreshPhotoLists(self):
        
        self.cameraList = []
        self.lensList = []
        self.shutterSpeedList = []
        self.apertureList = []
        self.focalLengthList=[]
        self.isoList = []
        
        cameraSet = set()
        lensSet = set()
        shutterSpeedSet = set()
        apertureSet= set()
        focalLengthSet = set()
        isoSet = set()
        
        for s in self.sightingList:
            if "photos" in s:
                for p in s["photos"]:
                    if p["camera"] != "":
                        cameraSet.add(p["camera"])
                    if p["lens"] != "":
                        lensSet.add(p["lens"])
                    if p["shutterSpeed"] != "":
                        shutterSpeedSet.add(p["shutterSpeed"])
                    if p["aperture"] != "":
                        apertureSet.add(p["aperture"])
                    if p["iso"] != "":
                        isoSet.add(p["iso"])
                    if p["focalLength"] != "":
                        focalLengthSet.add(p["focalLength"])
                    
        self.cameraList = list(cameraSet)
        self.lensList = list(lensSet)
        self.shutterSpeedList = natsorted(list(shutterSpeedSet), reverse=True)
        self.apertureList = natsorted(list(apertureSet))
        self.isoList = natsorted(list(isoSet))
        self.focalLengthList = natsorted(list(focalLengthSet))

        self.refreshRecordingsLists()


    def refreshRecordingsLists(self):
        import math
        duration_set = set()
        rate_set = set()
        depth_set = set()
        device_set = set()
        has_unknown_device = False
        mic_set = set()
        has_unknown_mic = False
        for s in self.sightingList:
            if "audio" in s:
                for a in s["audio"]:
                    dur_str = a.get("duration", "")
                    if dur_str:
                        try:
                            parts = dur_str.split(":")
                            total_sec = int(parts[0]) * 60 + int(parts[1])
                            rounded = math.ceil(total_sec / 5) * 5
                            if rounded > 0:
                                duration_set.add(rounded)
                        except (ValueError, IndexError):
                            pass
                    hz = _hz_from_rate_str(a.get("sampleRate", ""))
                    if hz:
                        rate_set.add(hz)
                    bd = a.get("bitDepth", "")
                    if bd:
                        depth_set.add(bd)
                    dev = a.get("device", "")
                    if dev:
                        device_set.add(dev)
                    else:
                        has_unknown_device = True
                    mic = a.get("microphone", "")
                    if mic:
                        mic_set.add(mic)
                    else:
                        has_unknown_mic = True
        self.durationList = [f"{d}s" for d in sorted(duration_set)]
        # Sample rates as kHz combo labels, low→high; bit depths in fidelity order.
        self.sampleRateList = [_khz_label(hz) for hz in sorted(rate_set)]
        self.bitDepthList = [d for d in _BIT_DEPTH_ORDER if d in depth_set]
        # Recording devices found (alphabetical); "Unknown" last if any recording
        # has no device metadata, so those can still be filtered.
        self.deviceList = sorted(device_set)
        if has_unknown_device:
            self.deviceList.append("Unknown")
        # Microphones assigned via rigs, exactly the same shape as deviceList:
        # "Unknown" covers everything not yet assigned.  It is listed even when
        # nothing has a microphone yet, so the combo appears as soon as there
        # are recordings at all — hiding it hid its own tooltip, which is what
        # tells the user that rigs in Add or Manage Recordings are how a
        # microphone gets assigned.
        self.micList = sorted(mic_set)
        if has_unknown_mic:
            self.micList.append("Unknown")


    def CountSpecies(self, speciesList):
        
        # method to count true species in a list. Entries with parens, /, or sp. or hybrids should not be counted,
        # unless no non-paren entries exist for that species.append
        speciesSet = set()
        
        # use a set (which deletes duplicates) to hold species names
        # remove parens from species names if they exist
        for s in speciesList:
            if "(" in s and " x " not in s:
                speciesSet.add(s.split(" (")[0])
            elif "sp." in s:
                pass
            elif "/" in s:
                pass
            elif " x " in s:
                pass
            else:
                speciesSet.add(s)
        
        # count the species, including species whose parens have been removed
        count = len(speciesSet)
        
        return(count)
        
        
    def ReadCountryStateCodeFile(self, dataFile):
        
        # initialize variable used to store CSV file's data
        countryCodeData = []
        
        # open the country and state code data file
        # and read its lines into a list for future searching.
        #
        # The encoding is explicit because this file is UTF-8 and 636 of its
        # 3,938 lines carry non-ASCII names.  Without it Python falls back to
        # the locale encoding, which is UTF-8 on macOS but cp1252 on Windows —
        # where every one of those names decoded into mojibake ("Hlavní město
        # Praha" became "HlavnÃ­ mÄ›sto Praha") in the Sightings Filter.
        # errors='replace' made it silent: cp1252 maps almost every byte, so
        # nothing raised.  utf-8-sig rather than utf-8 so a future copy of this
        # file saved with a BOM doesn't put a stray \ufeff on the first field.
        with open(dataFile, 'r', encoding='utf-8-sig', errors='replace') as csvfile:
            csvdata = csv.reader(csvfile, delimiter=',', quotechar='"')
            for line in csvdata:
                countryCodeData.append(line)
        csvfile.close()
        
        # Which countries eBird subdivides at all.  The file carries one
        # placeholder row per country, coded "XX-" with a bare hyphen and named
        # for the country itself, alongside a row per real subnational1 ("SM-01").
        # A country whose only row is the placeholder has no states or provinces
        # in eBird — 53 of the 253 are like this, mostly islands and city-states
        # such as Singapore, Bermuda, Hong Kong and the Vatican.  Checked
        # against the live API for a dozen countries and exact in every case.
        _known = {c[0] for c in countryCodeData if c and c[0] and c[0] != "country_code"}
        _divided = {c[0] for c in countryCodeData
                    if len(c) > 1 and c[1] and not c[1].endswith("-")}
        # Stored as the undivided set, not the divided one, so that an
        # unrecognised code falls on the cautious side: "not in this set" means
        # "assume it has states", which refuses a whole-country request rather
        # than asking eBird for a country we know nothing about.
        self._countriesWithoutStates = _known - _divided

        # clear the countryList and stateList because we'll use longer names
        self.countryList = []
        self.stateList = []

        # search through each location in the master location file
        # append the long country and state names when found in the country state code data
        for c in countryCodeData:

#             # append two place holders in the masterLocationList for long country and state names
#             l.append("")
#             l.append("")
#             
            for l in self.masterLocationList:

                # find the long country name by looking for a perfect match of "cc-" for the state code
                # this match is actually for the country because states have characters
                # after the - character
                if l["countryCode"] + "-" == c[1]:

                    # when found, save the long country name to the masterLocationList
                    l["countryName"] = c[2]
                    self.countryList.append(c[2])

                # look for a perfect match for the state code
                elif l["stateCode"] == c[1]:
                    
                    # when found, save the long state name to the masterLocationList
                    l["stateName"] = c[2]
                    self.stateList.append(c[2])
                    
                    # no need to keep searching. We've found our long names.
                    break
                    
        # get rid of duplicates in master country and state lists using the set command
        self.countryList = list(set(self.countryList))
        self.stateList = list(set(self.stateList))

        # sort the master country and state lists
        self.countryList.sort()
        self.stateList.sort()

        # self.countryCodeData = countryCodeData

        # Pre-build O(1) lookup dicts so GetCountryName/GetStateName don't iterate all records
        self._countryLookup = {}
        self._stateLookup = {}
        for l in self.masterLocationList:
            if "countryCode" in l and "countryName" in l:
                self._countryLookup[l["countryCode"]] = l["countryName"]
            if "stateCode" in l and "stateName" in l:
                self._stateLookup[l["stateCode"]] = l["stateName"]

        self.countryStateCodeFileFound = True


    def _computeRegionCodes(self, country, state):
        """Compute region code list for a (country, state) pair, with caching.

        The eBird listing regions follow the eBird Glossary
        (support.ebird.org, article 48000948655), at the country or state
        level: eBird's own boundaries sometimes follow coordinates or ocean
        limits that a country or state code cannot express.  The regions after
        them are Yearbirder's own."""
        key = (country, state)
        cached = self._regionCache.get(key)
        if cached is not None:
            return cached

        regionCodes = []

        # Asian Russia: the provinces roughly east of the Urals
        asianRussia = [
            "RU-YAN", "RU-KHM", "RU-TYU", "RU-OMS", "RU-TOM", "RU-NVS",
            "RU-ALT", "RU-KEM", "RU-AL", "RU-KK", "RU-KYA", "RU-TY",
            "RU-IRK", "RU-SA", "RU-BU", "RU-ZAB", "RU-AMU", "RU-KHA",
            "RU-YEV", "RU-PRI", "RU-MAG", "RU-CHU", "RU-KAM", "RU-SAK"
            ]
        # European Turkey: west of the Bosporus and north of the Sea of
        # Marmara, with Istanbul and Çanakkale
        europeanTurkey = ["TR-22", "TR-39", "TR-59", "TR-34", "TR-17"]
        # Egypt east of Suez, which eBird counts as Asia
        asianEgypt = ["EG-PTS", "EG-JS", "EG-SIN"]
        # Mexico's tropical south and southeast, which the Neotropics take;
        # the other states are Nearctic.  A location filed as all of Mexico
        # ("MX-") is in neither.
        neotropicalMexico = ["MX-CHP", "MX-TAB", "MX-CAM", "MX-YUC",
                             "MX-ROO", "MX-OAX", "MX-VER", "MX-GRO"]
        # Bonaire is South America; Saba and St. Eustatius, the rest of
        # Caribbean Netherlands, are West Indies
        bonaire = state == "BQ-BO"

        # ----------------------------------------
        # ABA Area: the 50 states (with Hawaii and Midway), Canada and
        # St. Pierre et Miquelon.  ABA Continental leaves out Hawaii and Midway.
        if country in ["US", "CA", "PM"] or state == "UM-71":
            regionCodes.append("ABA")
        if country in ["US", "CA", "PM"] and state != "US-HI":
            regionCodes.append("ABC")

        # ----------------------------------------
        # AOU Area: the ABA Area, Mexico, Central America and the West
        # Indies, plus Johnston Atoll, Bermuda, Clipperton and San Andrés;
        # not Trinidad and Tobago, Aruba, Bonaire or Curaçao
        if country in [
            "US", "CA", "PM", "MX", "BZ", "GT", "SV", "HN", "NI", "CR", "PA",
            "BS", "CU", "KY", "JM", "HT", "DO", "PR", "VI", "VG", "TC",
            "AI", "MF", "SX", "BL", "KN", "AG", "MS", "GP", "DM", "MQ",
            "LC", "VC", "BB", "GD", "BM", "CP"
            ] or (country == "BQ" and not bonaire):
            regionCodes.append("AOU")
        if state in ["CO-SAP", "UM-67", "UM-71"]:
            regionCodes.append("AOU")

        # ----------------------------------------
        # USA Lower 48
        if country == "US" and state not in ["US-AK", "US-HI"]:
            regionCodes.append("USL")

        # ----------------------------------------
        # West Indies: the Bahamas, Greater Antilles, Lesser Antilles to
        # Barbados and Grenada, and San Andrés and Providencia; not the
        # islands in South America (Aruba, Curaçao, Bonaire, Trinidad and
        # Tobago)
        if country in [
            "BS", "TC", "CU", "KY", "JM", "HT", "DO", "PR", "VI", "VG",
            "AI", "MF", "SX", "BL", "KN", "AG", "MS", "GP", "DM", "MQ",
            "LC", "VC", "BB", "GD"
            ] or (country == "BQ" and not bonaire):
            regionCodes.append("WIN")
        if state == "CO-SAP":
            regionCodes.append("WIN")

        # ----------------------------------------
        # Central America: Belize to Panama
        if country in ["BZ", "GT", "SV", "HN", "NI", "CR", "PA"]:
            regionCodes.append("CAM")

        # ----------------------------------------
        # North America: the ABA Area, Greenland, Mexico, the West Indies and
        # Central America; not Hawaii, Midway, Johnston, Bermuda or Clipperton
        if ((country in ["US", "CA", "PM"] and state != "US-HI")
                or country in ["GL", "MX"]
                or "WIN" in regionCodes or "CAM" in regionCodes):
            regionCodes.append("NAM")

        # ----------------------------------------
        # South America: the continent with Trinidad and Tobago, Aruba,
        # Curaçao and Bonaire; not the Galápagos or the Falklands
        if country in [
            "AR", "BO", "BR", "CL", "CO", "GF", "GY", "PY", "PE", "SR",
            "UY", "VE", "TT", "AW", "CW"
            ] or bonaire or (country == "EC" and state != "EC-W"):
            regionCodes.append("SAM")

        # ----------------------------------------
        # Atlantic/Arctic Oceans: Bermuda, the Falklands, and St. Helena,
        # Ascension and Tristan da Cunha.  Pelagic waters beyond 200 miles
        # cannot be told from a country code.
        if country in ["BM", "FK", "SH"]:
            regionCodes.append("ATL")

        # ----------------------------------------
        # Africa: the continent with Cape Verde, the Canaries, São Tomé and
        # Annobón; Egypt but its Asian governorates.  The islands of the
        # Indian Ocean and St. Helena belong to the ocean regions.
        if country in [
            "DZ", "AO", "BJ", "BW", "BF", "BI", "CM", "CV", "CF", "TD",
            "CG", "CD", "DJ", "GQ", "ER", "SZ", "ET", "GA", "GM", "GH",
            "GN", "GW", "CI", "KE", "LS", "LR", "LY", "MW", "ML", "MR",
            "MA", "MZ", "NA", "NE", "NG", "ST", "RW", "SN", "SL", "SO",
            "ZA", "SS", "SD", "TZ", "TG", "TN", "UG", "ZM", "ZW", "EH"
            ] or state == "ES-CN":
            regionCodes.append("AFR")
        if country == "EG" and state not in asianEgypt:
            regionCodes.append("AFR")

        # ----------------------------------------
        # Indian Ocean: Madagascar, the Comoros, the Seychelles, the
        # Maldives and the other islands of the Indian Ocean
        if country in ["MG", "KM", "SC", "MV", "MU", "RE", "YT", "IO"]:
            regionCodes.append("IOC")

        # ----------------------------------------
        # Europe: with its Atlantic and Mediterranean islands, European
        # Turkey, western Kazakhstan and Russia west of the Urals; not the
        # Canaries, Cyprus or the Caucasus
        if country in [
            "AL", "AD", "AT", "BY", "BE", "BA", "BG", "HR", "CZ", "DK",
            "EE", "FO", "FI", "FR", "DE", "GI", "GR", "HU", "IS", "IE",
            "IM", "IT", "LV", "LI", "LT", "LU", "MK", "MT", "MD", "MC",
            "ME", "NL", "NO", "PL", "PT", "RO", "SM", "RS", "SK", "SI",
            "SE", "CH", "UA", "GB", "VA", "JE", "GG", "XK", "AX", "SJ"
            ]:
            regionCodes.append("EUR")
        if country == "ES" and state != "ES-CN":
            regionCodes.append("EUR")
        if country == "RU" and state not in asianRussia:
            regionCodes.append("EUR")
        if state in europeanTurkey or state in ["KZ-ATY", "KZ-ZAP"]:
            regionCodes.append("EUR")

        # ----------------------------------------
        # Asia: with Cyprus, the Caucasus, Asian Turkey, Kazakhstan but its
        # west, Russia east of the Urals, Indonesia but Papua, and Egypt's
        # Asian governorates
        if country in [
            "AF", "AM", "AZ", "BH", "BD", "BT", "BN", "KH", "CN", "CX",
            "CC", "CY", "GE", "HK", "IN", "IR", "IQ", "IL", "JP", "JO",
            "KW", "KG", "LA", "LB", "MO", "MY", "MN", "MM", "NP", "KP",
            "OM", "PK", "PS", "PH", "QA", "SA", "SG", "KR", "LK", "SY",
            "TW", "TJ", "TH", "TL", "TM", "AE", "UZ", "VN", "YE"
            ]:
            regionCodes.append("ASI")
        if country == "TR" and state not in europeanTurkey:
            regionCodes.append("ASI")
        if country == "KZ" and state not in ["KZ-ATY", "KZ-ZAP"]:
            regionCodes.append("ASI")
        if country == "ID" and state != "ID-IJ":
            regionCodes.append("ASI")
        if state in asianEgypt or state in asianRussia:
            regionCodes.append("ASI")

        # Eurasia: Europe and Asia together
        if "EUR" in regionCodes or "ASI" in regionCodes:
            regionCodes.append("EUA")

        # ----------------------------------------
        # Australasia (eBird): Australia without Cocos, Christmas and Heard,
        # New Zealand, Papua New Guinea, the Solomons, Vanuatu, New
        # Caledonia, and Indonesia's Papua and Maluku
        if country in ["AU", "AC", "NF", "NZ", "PG", "SB", "VU", "NC"]:
            regionCodes.append("AUE")
        if state in ["ID-IJ", "ID-MA"]:
            regionCodes.append("AUE")

        # Australasia (ABA): Australia and Papua New Guinea, with Indonesia's
        # Papua and Maluku
        if country in ["AU", "PG"] or state in ["ID-IJ", "ID-MA"]:
            regionCodes.append("AUA")

        # Australia and its territories
        if country in ["AU", "AC", "NF", "CC", "CX", "HM"]:
            regionCodes.append("AUS")

        # ----------------------------------------
        # Pacific Ocean: its islands, New Zealand included, except those in
        # Australasia, North America or South America — so Hawaii, Midway,
        # Johnston, Clipperton and the Galápagos are in
        if country in [
            "NZ", "FJ", "FM", "MH", "PW", "KI", "NR", "GU", "MP", "WS",
            "AS", "TO", "TV", "PF", "NU", "CK", "TK", "WF", "PN", "UM", "CP"
            ] or state in ["US-HI", "EC-W"]:
            regionCodes.append("PAC")

        # ----------------------------------------
        # South Polar: Antarctica, Bouvet, South Georgia and the South
        # Sandwich Islands, and Heard and McDonald
        if country in ["AQ", "BV", "GS", "HM"]:
            regionCodes.append("SPO")

        # ----------------------------------------
        # Western Hemisphere: North and South America, with Hawaii, Midway,
        # Johnston, Clipperton, Bermuda, the Galápagos and the Falklands
        if ("NAM" in regionCodes or "SAM" in regionCodes
                or country in ["CP", "BM", "FK"]
                or state in ["US-HI", "UM-67", "UM-71", "EC-W"]):
            regionCodes.append("WHE")

        # Eastern Hemisphere: everything else but South Polar
        if "WHE" not in regionCodes and "SPO" not in regionCodes:
            regionCodes.append("EHE")


        # ----------------------------------------
        # Regions beyond eBird's and the ABA's listing areas.  Regions may
        # overlap (Middle East sits inside Asia), and each is built from
        # whole countries except where a state split is noted.

        # Middle East: Arabia, the Levant, Iraq, Iran, plus Turkey and Cyprus,
        # and Egypt only east of Suez (the governorates the Asia rule uses).
        if country in [
            "BH", "IR", "IQ", "IL", "JO", "KW", "LB", "OM", "PS", "QA",
            "SA", "SY", "AE", "YE", "TR", "CY"
            ] or state in asianEgypt:
            regionCodes.append("MDE")

        # Indian Subcontinent
        if country in ["IN", "PK", "NP", "BT", "BD", "LK", "MV"]:
            regionCodes.append("ISC")

        # Southeast Asia: Indonesia without Papua, as the Asia rule has it
        if country in ["MM", "TH", "LA", "KH", "VN", "MY", "SG", "BN", "PH", "TL"]:
            regionCodes.append("SEA")
        if country == "ID" and state != "ID-IJ":
            regionCodes.append("SEA")

        # Sub-Saharan Africa: Africa without the Mediterranean north and the
        # Canaries
        if ("AFR" in regionCodes and country not in ["DZ", "EG", "LY", "MA", "TN", "EH"]
                and state != "ES-CN"):
            regionCodes.append("SSA")

        # Western Palearctic, eBird's countries (after Cramp and Simmons):
        # Europe, the Canaries and Cape Verde, North Africa, the Levant,
        # Iraq, Kuwait, Cyprus, the Caucasus and Turkey.  eBird also takes in
        # some provinces of Mauritania, Mali, Niger, Chad and Saudi Arabia,
        # which the glossary does not name, so they are left out.
        if "EUR" in regionCodes or country in [
            "CV", "EH", "MA", "TN", "DZ", "LY", "EG", "PS", "IL", "JO",
            "LB", "KW", "IQ", "SY", "CY", "AZ", "AM", "GE", "TR"
            ] or state == "ES-CN":
            regionCodes.append("WPA")

        # OSME Region (Ornithological Society of the Middle East, the Caucasus
        # and Central Asia): the Middle East plus the Caucasus, Central Asia
        # and Afghanistan
        if "MDE" in regionCodes or country in [
            "GE", "AM", "AZ", "KZ", "KG", "TJ", "TM", "UZ", "AF"
            ]:
            regionCodes.append("OSM")

        # Neotropics: South and Central America, the West Indies, the
        # Galápagos, and Mexico's tropical south and southeast
        if ("SAM" in regionCodes or "CAM" in regionCodes or "WIN" in regionCodes
                or state == "EC-W" or state in neotropicalMexico):
            regionCodes.append("NTR")

        # Nearctic: the Neotropics' northern counterpart — the US but Hawaii,
        # Canada, St. Pierre et Miquelon, Greenland, Bermuda, and the rest of
        # Mexico
        if ((country in ["US", "CA", "PM", "GL", "BM"] and state != "US-HI")
                or (country == "MX" and state != "MX-"
                    and state not in neotropicalMexico)):
            regionCodes.append("NEA")

        # Several rules can name the same region; list each region once, so
        # nothing that counts by region counts a sighting twice.
        regionCodes = list(dict.fromkeys(regionCodes))

        self._regionCache[key] = regionCodes
        return regionCodes

    def ReadDataFile(self, DataFile, progress_callback=None):

        self.ClearDatabase()

        # extract data from zip file if user has chosen a zip file
        import zipfile

        if zipfile.is_zipfile(DataFile):

            filehandle = open(DataFile, 'rb')

            zfile = zipfile.ZipFile(filehandle)

            try:
                csvfile = io.StringIO(zfile.read("MyEBirdData.csv").decode('utf-8'))

            except (KeyError):
                self.eBirdFileOpenFlag = False
                return

        # use csv reader to process csv file if user has selected a csv file

        if os.path.splitext(DataFile)[1] == ".csv":
            csvfile = open(DataFile, 'r', encoding='utf-8')

        # Count total data rows so the caller can show a determinate progress bar.
        # A single pass over the raw text is fast even for large files.
        total_rows = max(sum(1 for _ in csvfile) - 1, 1)  # −1 for the header row
        csvfile.seek(0)

        # process CSV values from csvfile.
        csvdata = csv.DictReader(csvfile)

        # initialize temporary list variable to hold location data
        thisMasterLocationEntry = []

        _row_num = 0
        for line in csvdata:
            _row_num += 1
            if progress_callback and _row_num % 500 == 0:
                progress_callback(int(100 * _row_num / total_rows))
              
            # convert date format from mm-dd-yyyy to yyyy-mm-dd for international standard and sorting ability
            # THIS IS NO LONGER NECESSARY, AS IN MARCH 2019 EBIRD CHANGED THE DATA FORMAT TO THE ONE WE PREFER
            # line[10] = line[10][6:] + "-" + line[10][0:2] + "-" + line[10][3:5]
            
            # append state name in parentheses to county name to differentiate between
            # counties that have the same name but are in different states
            if line["County"] != "":
                line["County"] = line["County"] + " (" + line["State/Province"] + ")" 
                           
            # add blank elements to list so we can later add family and order names if taxonomic file exists
            # also add blank line for subspecies name
            
            # store full name (maybe a subspecies) in sighting
            subspeciesName = line["Common Name"]
            line["Subspecies"] = subspeciesName
            
            # remove any subspecies data in parentheses in species name
            # but keep "(hybrid)" if it's in the name
            if "(" in line["Common Name"]:
                if "hybrid" not in line["Common Name"]:
                    line["Common Name"] = line["Common Name"][:line["Common Name"].index("(") - 1]    
             
            # convert 12-hour time format to 24-hour format for easier sorting and display
            time = line["Time"]
            if "AM" in time:
                time = line["Time"][0:5]
            if "PM" in time:
                time = line["Time"][0:5]
                hour = int(line["Time"][0:2])
                hour = str(hour + 12)
                if hour == "24":
                    hour = "12"
                time = hour + line["Time"][2:5]  
            line["Time"] = time
            
            # add sighting to the main database for use by later searches etc.
            # this sightingList will be used in nearly every search performed by user
            
            # convert line's CSV data into our own dictionary to remove spaces, abbreviations, etc.
            thisSightingDict = dict(
                checklistID=line["Submission ID"],
                commonName=line["Common Name"],
                scientificName=line["Scientific Name"],
                subspeciesName=line["Subspecies"],
                taxonomicOrder=line["Taxonomic Order"],
                count=line["Count"],
                country=line["State/Province"][0:2],
                state=line["State/Province"],
                county=line["County"],
                locationID=line.get("Location ID", ""),
                location=line["Location"],
                latitude=line["Latitude"],
                longitude=line["Longitude"],
                date=line["Date"],
                time=line["Time"],
                protocol=line["Protocol"],
                duration=line["Duration (Min)"],
                allObsReported=line["All Obs Reported"],
                distance=line["Distance Traveled (km)"],
                areaCovered=line["Area Covered (ha)"],
                observers=line["Number of Observers"],
                breedingCode=line["Breeding Code"],
                checklistComments=line["Checklist Comments"],
                regionCodes=[]
                )
            
            if thisSightingDict["areaCovered"] is None:
                thisSightingDict["areaCovered"] = ""
            if thisSightingDict["distance"] is None:
                thisSightingDict["distance"] = ""
            if thisSightingDict["observers"] is None:
                thisSightingDict["observers"] = ""
            if thisSightingDict["breedingCode"] is None:
                thisSightingDict["breedingCode"] = ""
            if "Observation Details" in line:
                thisSightingDict["speciesComments"]=line["Observation Details"]
            if "Species Comments" in line:
                thisSightingDict["speciesComments"]=line["Species Comments"]
            if thisSightingDict["speciesComments"] is None:
                thisSightingDict["speciesComments"] = ""
            if thisSightingDict["checklistComments"] is None:
                thisSightingDict["checklistComments"] = ""
            thisSightingDict["family"] = ""
            thisSightingDict["order"] = ""

            # If a US sighting, use countyCodeDict to assign the unique 5-digit FIPS code for the county
            # we'll use this for choropleths
            if thisSightingDict["country"] == "US" and thisSightingDict["state"] not in ["US-HI", "US-AK"]:
                countyNameWithoutParentheses = thisSightingDict["county"].split(" (")[0]
                if countyNameWithoutParentheses != "":
                    fips = self._countyFipsLookup.get((countyNameWithoutParentheses, thisSightingDict["state"][3:5]))
                    if fips:
                        thisSightingDict["countyCode"] = fips

            # compute region codes using cached helper
            regionCodes = self._computeRegionCodes(thisSightingDict["country"], thisSightingDict["state"])
            thisSightingDict["regionCodes"] = regionCodes

            # add sighting to checklistDict, even if it's a sp or / species
            # use checklistID as the key
            checklistID = thisSightingDict["checklistID"]
            self.checklistDict.setdefault(checklistID, []).append(thisSightingDict)  

            # add sighting to other dicts only if it's a full species, not a / or sp.
            commonName = thisSightingDict["commonName"]

            #if ("/" not in commonName) and ("sp." not in commonName):
                
            self.allSpeciesList.append(commonName)

            # use species common name as key
            self.speciesDict.setdefault(commonName, []).append(thisSightingDict)

            # also add subspecies as key to speciesDict
            # to facilitate lookup.  A sighting with no subspecies has the
            # species name here too; filing it again under the same key listed
            # it twice, which double-counted every sum over a species-filtered
            # list (tallies, checklist counts).
            subspeciesName = thisSightingDict["subspeciesName"]
            if subspeciesName != commonName:
                self.speciesDict.setdefault(subspeciesName, []).append(thisSightingDict)

            # add sighting to yearDict
            # use 4-digit year as the key
            year = thisSightingDict["date"][0:4]
            self.yearDict.setdefault(year, []).append(thisSightingDict)

            # add sighting to monthDict
            # use 2-digit month as the key
            month = thisSightingDict["date"][5:7]
            self.monthDict.setdefault(month, []).append(thisSightingDict)

            # add sighting to dateDict
            # use full date (yyyy-mm-dd) as the key
            date = thisSightingDict["date"]
            self.dateDict.setdefault(date, []).append(thisSightingDict)

            # add sighting to regionDict
            # use 3-character code as key
            regionCodes = thisSightingDict["regionCodes"]
            for r in regionCodes:
                self.regionDict.setdefault(r, []).append(thisSightingDict)

            # add sighting to countryDict
            # use 2-character code as key
            countryCode = thisSightingDict["country"]
            self.countryDict.setdefault(countryCode, []).append(thisSightingDict)

            # add sighting to stateDict
            # use cc-ss code as the key
            stateCode = thisSightingDict["state"]
            self.stateDict.setdefault(stateCode, []).append(thisSightingDict)

            # add sighting to countyDict
            # use county name as key
            # don't add sightings whose county name is absent
            county = thisSightingDict["county"]
            if county != "":
                self.countyDict.setdefault(county, []).append(thisSightingDict)

            # add sighting to locationDict
            # use location name as key
            location = thisSightingDict["location"]
            self.locationDict.setdefault(location, []).append(thisSightingDict)
            
            # get just the location data from this particular sighting
            # thisMasterLocationEntry = [country, state, county, location]
            thisMasterLocationEntry = {
                "regionCodes": regionCodes,
                "countryCode": countryCode,
                "stateCode": stateCode,
                "county": county,
                "location": location,
            }

            # if this location isn't already in the list, add it
            # we use this list later for populating the filter list of countries, states, counties, locations
            if location not in self._seenLocations:
                self._seenLocations.add(location)
                self.masterLocationList.append(thisMasterLocationEntry)
                for r in regionCodes:
                    self.regionList.append(self.GetRegionName(r))
                self.countryList.append(countryCode)
                self.stateList.append(stateCode)
                if county != "":
                    self.countyList.append(county)
                self.locationList.append(location)
                loc_id = thisSightingDict.get("locationID", "")
                if loc_id:
                    self.locationIDDict[location] = loc_id
                
            self.sightingList.append(thisSightingDict)

        if progress_callback:
            progress_callback(100)

        csvfile.close()
        
        # use set function to remove duplicates and then return to a list
        self.allSpeciesList = list(set(self.allSpeciesList))
        self.regionList = list(set(self.regionList))
        self.countryList = list(set(self.countryList))
        self.stateList = list(set(self.stateList))
        self.locationList = list(set(self.locationList))

        # sort 'em 
        self.regionList.sort()
        self.locationList.sort()
        self.countryList.sort()
        self.stateList.sort()
        # self.masterLocationList.sort()
        
        # remove parenthetical state names from counties, unless needed to
        # differentiate counties with same name in different states
        countyNamesWithoutParens = Counter(cdk.split(" (")[0] for cdk in self.countyDict.keys())
        countyKeyChanges = []

        for cdk in self.countyDict.keys():
            if countyNamesWithoutParens[cdk.split(" (")[0]] == 1:
                for s in self.countyDict[cdk]:
                    s["county"] = cdk.split(" (")[0]
                countyKeyChanges.append([cdk, cdk.split(" (")[0]])
        
        for ckc in countyKeyChanges:
            self.countyDict[str(ckc[1])] = self.countyDict.pop(str(ckc[0]))
            for ml in self.masterLocationList:
                if ml["county"] == str(ckc[0]):
                    ml["county"] = str(ckc[1])
            
        self.countyList = list(self.countyDict.keys())
        self.countyList.sort()

        # set flat indicating that a data file is now open
        self.eBirdFileOpenFlag = True
        self.eBirdFilePath = DataFile


    def ReadTaxonomyDataFile(self, taxonomyDataFile):

        # open the CSV taxonomy file and build a dict keyed by SCI_NAME for O(1) lookup
        # utf-8-sig strips the UTF-8 BOM so the first column name is 'TAXON_ORDER', not '﻿TAXON_ORDER'
        with open(taxonomyDataFile, "r", encoding='utf-8-sig', errors='replace') as csvfile:
            csvdata = csv.DictReader(csvfile, delimiter=',', quotechar='"')
            taxDict = {row["SCI_NAME"]: row for row in csvdata}

        # determine which column name this file uses for taxonomic order
        firstRow = next(iter(taxDict.values())) if taxDict else {}
        orderCol = "ORDER1" if "ORDER1" in firstRow else "ORDER"

        # track minimum TAXON_ORDER per family/order for taxonomic sorting
        familyTaxonOrder = {}   # family -> min TAXON_ORDER float
        orderTaxonOrder  = {}   # order  -> min TAXON_ORDER float
        masterFamilyOrderSet = set()

        # loop through sighting list to get each species and add order and family
        thisSciName = ""
        thisOrder = ""
        thisFamily = ""
        thisQuickEntryCode = ""

        for s in self.sightingList:

            # if this species already has order/family found, no need to search again
            if thisSciName != s["scientificName"]:

                taxEntry = taxDict.get(s["scientificName"])
                if taxEntry:
                    thisSciName = taxEntry["SCI_NAME"]
                    thisOrder = taxEntry[orderCol]
                    thisFamily = taxEntry["FAMILY"]
                    thisQuickEntryCode = taxEntry["SPECIES_CODE"]
                    self.eBirdCodeDict[thisSciName] = thisQuickEntryCode

                    try:
                        taxon_order = float(taxEntry.get("TAXON_ORDER", 0))
                    except (ValueError, TypeError):
                        taxon_order = 0.0
                    if thisFamily and (thisFamily not in familyTaxonOrder or taxon_order < familyTaxonOrder[thisFamily]):
                        familyTaxonOrder[thisFamily] = taxon_order
                    if thisOrder and (thisOrder not in orderTaxonOrder or taxon_order < orderTaxonOrder[thisOrder]):
                        orderTaxonOrder[thisOrder] = taxon_order
                    masterFamilyOrderSet.add((thisFamily, thisOrder))

                    # add species to orderSpeciesDict
                    if thisOrder not in self.orderSpeciesDict:
                        self.orderSpeciesDict[thisOrder] = [s["commonName"]]
                    else:
                        self.orderSpeciesDict[thisOrder].append(s["commonName"])

                    # add species to familySpeciesDict
                    if thisFamily not in self.familySpeciesDict:
                        self.familySpeciesDict[thisFamily] = [s["commonName"]]
                    else:
                        self.familySpeciesDict[thisFamily].append(s["commonName"])

            # append the order and family names to the sighting
            s["order"] = thisOrder
            s["family"] = thisFamily
            s["quickEntryCode"] = thisQuickEntryCode

            # populate orderDict and familyDict for fast filtering
            if thisOrder:
                self.orderDict.setdefault(thisOrder, []).append(s)
            if thisFamily:
                self.familyDict.setdefault(thisFamily, []).append(s)

        # sort by taxonomic order and store
        self.familyList = sorted(familyTaxonOrder.keys(), key=lambda f: familyTaxonOrder[f])
        self.orderList  = sorted(orderTaxonOrder.keys(),  key=lambda o: orderTaxonOrder[o])
        self.masterFamilyOrderList = [[f, o] for f, o in masterFamilyOrderSet]

        # Common name -> scientific name across the whole taxonomy, not just the
        # species in the sightings: suggestSpeciesForUnattached needs the genus
        # of a name the eBird file may no longer use.
        self.sciNameByCommonName = {
            _row.get("PRIMARY_COM_NAME", ""): _sci for _sci, _row in taxDict.items()}

        # persist full sci-name → taxon-order mapping for community sightings sorting
        self.taxonOrderBySciName = {}
        for _sci, _row in taxDict.items():
            try:
                _to = float(_row.get("TAXON_ORDER", 0))
                if _to:
                    self.taxonOrderBySciName[_sci] = _to
            except (ValueError, TypeError):
                pass


    def ReadBBLCodeFile(self, bblFile):

        # initialize variable to hold the csv data from the BBL Code file
        # open the CSV taxonomy file, using "replace" for any problematic characters
        # Explicit UTF-8: the platform default is cp1252 on Windows (see the
        # note in code_Explorer._load_state_data).  This file is ASCII today,
        # so this is insurance against a future update carrying accents.
        with open(bblFile, "r", encoding="utf-8", errors='replace') as csvfile:
            csvdata = csv.reader(csvfile, delimiter=',', quotechar='"')
            next(csvdata, None)  # header row
            # store the BBL code in a dictionary, using the sci name as the key,
            # and again by common name for GetBBLCode's fallback
            for row in csvdata:
                self.bblCodeDict[str(row[2]).strip()] = row[0].strip()
                self.bblCodeByCommonName[str(row[1]).strip()] = row[0].strip()
        
                
    def GetFamilies(self, filter, filteredSightingList=[]):
        familiesList = []

        # set filteredSightingList to master list if no filteredSightingList specified
        if filteredSightingList == []:
            filteredSightingList = self.GetMinimalFilteredSightingsList(filter)

        # for each sighting, test date if necessary. Append new dates to return list.
        # don't consider spuh or slash species
        cf = self.CompileFilter(filter)
        for s in filteredSightingList:
            if "sp." not in s["commonName"] and "/" not in s["commonName"] and " x " not in s["commonName"]:
                if self.TestSightingCompiled(s, cf) is True:
                    if s["family"] not in familiesList:
                        familiesList.append(s["family"])

        return(familiesList)

    def GetSightings(self, filter):
        returnList = []

        filteredSightingList = self.GetMinimalFilteredSightingsList(filter)

        cf = self.CompileFilter(filter)
        for s in filteredSightingList:
            # this is not a single checklist, so remove spuh and slash sightings
            if filter.getChecklistID() == "":
                commonName = s["commonName"]
                # if "/" not in commonName and "sp." not in commonName:
                if self.TestSightingCompiled(s, cf) is True:
                    returnList.append(s)
            else:
                # this is a single checklist, so allow spuh and slash sightings
                if self.TestSightingCompiled(s, cf) is True:
                    returnList.append(s)

        return(returnList)


    def GetSpeciesWithPhotos(self, filter):
        """Every taxon with a photo under the filter — the Media Filter's
        "Photographed" list (and, by subtraction, "Not photographed").

        Slashes and spuhs count too.  This is a filter on which sightings to
        show, not a species tally: excluding them hid every sighting of a
        photographed "Saltmarsh/Prairie Willet" from a Photographed map, and
        listed it under Not photographed, since allSpeciesList includes them.
        """
        returnSet = set()

        filteredSightingList = self.GetMinimalFilteredSightingsList(filter)

        cf = self.CompileFilter(filter)
        for s in filteredSightingList:
            if "photos" in s and self.TestSightingCompiled(s, cf) is True:
                returnSet.add(s["commonName"])

        return(returnSet)


    def GetSpeciesWithoutPhotos(self, filter):
        
        unphotographedSpeciesSet = set()

        photographedSpeciesSet = self.GetSpeciesWithPhotos(filter)

        for species in self.allSpeciesList:
            if species not in photographedSpeciesSet:
                unphotographedSpeciesSet.add(species)        
        
        return(unphotographedSpeciesSet)
    

    def GetSpeciesWithRecordings(self, filter):
        returnSet = set()
        filteredSightingList = self.GetMinimalFilteredSightingsList(filter)
        cf = self.CompileFilter(filter)
        # Slashes and spuhs count, as in GetSpeciesWithPhotos.
        for s in filteredSightingList:
            if "audio" in s and self.TestSightingCompiled(s, cf) is True:
                returnSet.add(s["commonName"])
        return returnSet

    def GetSpeciesWithoutRecordings(self, filter):
        recordedSpeciesSet = self.GetSpeciesWithRecordings(filter)
        return {species for species in self.allSpeciesList if species not in recordedSpeciesSet}

    def refreshMediaFilterSpecies(self, filter):
        """Recompute a filter's baked validPhotoSpecies / validRecordingSpecies
        against the CURRENT catalog.

        These lists are snapshots taken when a report is spawned (see
        GetPhotoFilter / GetRecordingsFilter), so after a media change they are
        stale.  The list must be cleared before recomputing because
        GetSpeciesWith(out)Photos applies the filter (including the stale list)
        while deciding — leaving it in place would make the recompute circular."""
        shp = filter.getSpeciesHasPhoto()
        if shp in ("Photographed", "Not photographed"):
            filter.setValidPhotoSpecies([])
            if shp == "Photographed":
                filter.setValidPhotoSpecies(self.GetSpeciesWithPhotos(filter))
            else:
                filter.setValidPhotoSpecies(self.GetSpeciesWithoutPhotos(filter))

        shr = filter.getSpeciesHasRecording()
        if shr in ("Recorded", "Not recorded"):
            filter.setValidRecordingSpecies([])
            if shr == "Recorded":
                filter.setValidRecordingSpecies(self.GetSpeciesWithRecordings(filter))
            else:
                filter.setValidRecordingSpecies(self.GetSpeciesWithoutRecordings(filter))

    def mediaScopeSignature(self, filter):
        """A hashable fingerprint of the media-bearing catalog data within a
        filter's scope, used to decide whether an open report needs rebuilding
        after a catalog change.  Captures, for every sighting that passes the
        filter, its identity plus the (filename, rating) of each attached photo
        and recording — so deletions, catalog removals, species reassignments,
        and rating edits all change the signature, while a change outside the
        filter's scope leaves it identical.

        Callers that rely on filter media-species membership should call
        refreshMediaFilterSpecies() first so this reflects the current catalog."""
        cf = self.CompileFilter(filter)
        parts = []
        for s in self.GetMinimalFilteredSightingsList(filter):
            if self.TestSightingCompiled(s, cf):
                photos = tuple(sorted(
                    (p.get("fileName", ""), str(p.get("rating", "")))
                    for p in s.get("photos", [])))
                audio = tuple(sorted(
                    (a.get("fileName", ""), str(a.get("rating", "")))
                    for a in s.get("audio", [])))
                parts.append((s.get("checklistID", ""), s.get("commonName", ""),
                              photos, audio))
        parts.sort()
        return hash(tuple(parts))

    def GetSightingsWithPhotos(self, filter, progress_callback=None):
        # A photo belongs to exactly one species, so no photo file is ever
        # shared across sightings and this de-dup can never drop a legitimate
        # sighting (unlike the recordings path, where a file may be tagged to
        # several species — see GetSightingsWithRecordings).
        returnList = []
        photosFound = set()

        filteredSightingList = self.GetMinimalFilteredSightingsList(filter)

        cf = self.CompileFilter(filter)
        total = len(filteredSightingList)
        for i, s in enumerate(filteredSightingList):
            # Report progress periodically so the caller can drive a determinate
            # progress bar while we work through the catalog.
            if progress_callback is not None and i % 200 == 0:
                progress_callback(i, total)
            if self.TestSightingCompiled(s, cf) is True:
                if "photos" in s:
                    if s["photos"][0]["fileName"] not in photosFound:
                        photosFound.add(s["photos"][0]["fileName"])
                        returnList.append(s)
        if progress_callback is not None:
            progress_callback(total, total)

        returnList = sorted(returnList, key=lambda x: (float(x["taxonomicOrder"]), x["date"], x["time"]))

        return(returnList)


    def hasPhotos(self):
        """True if any sighting in the loaded catalog has at least one photo."""
        return any(s.get("photos") for s in self.sightingList)

    def hasRecordings(self):
        """True if any sighting in the loaded catalog has at least one recording."""
        return any(s.get("audio") for s in self.sightingList)

    def GetPhotos(self, filter):
        returnList = []

        filteredSightingList = self.GetMinimalFilteredSightingsList(filter)

        for s in filteredSightingList:
            if "photos" in s:
                for p in s["photos"]:
                    if p["fileName"] not in returnList:
                        returnList.append(p["fileName"])
        
        returnList.sort()
        
        return(returnList)


    def GetSightingsWithRecordings(self, filter):
        # Return EVERY filter-passing sighting that carries audio — one entry
        # per species the recording is tagged to.  A file assigned to several
        # species is intentionally represented once per species so it shows as
        # a card under each (Browse Recordings), is counted per species (audio
        # galleries/maps), and — critically — is fully written back by
        # writePhotoDataToFile.  An earlier de-dup keyed on the first audio
        # filename collapsed a multi-species recording onto whichever species
        # the filter reached first and dropped the rest: they vanished from the
        # browse window and were silently lost on the next catalog save.
        returnList = []
        seen = set()
        filteredSightingList = self.GetMinimalFilteredSightingsList(filter)
        cf = self.CompileFilter(filter)
        for s in filteredSightingList:
            # Dedupe by sighting identity: speciesDict files each sighting under
            # both its common and subspecies name, so a species-filtered list
            # holds the same object twice whenever those names coincide.  Identity
            # (not filename) is the right key — a recording shared across species
            # lives on distinct sighting objects and must still yield a card each.
            if id(s) in seen:
                continue
            seen.add(id(s))
            if self.TestSightingCompiled(s, cf) and "audio" in s:
                returnList.append(s)
        returnList = sorted(returnList, key=lambda x: (float(x["taxonomicOrder"]), x["date"], x["time"]))
        return returnList

    def GetSightingsByRecordingFile(self, filter):
        """Return {filename: [sighting, ...]} for all sightings with audio matching filter.

        Each file maps to every sighting it is associated with, sorted by
        taxonomic order.  Files are ordered by the taxonomic order of their
        first (lowest-ranked) species.
        """
        result = {}
        filteredSightingList = self.GetMinimalFilteredSightingsList(filter)
        cf = self.CompileFilter(filter)
        for s in filteredSightingList:
            if self.TestSightingCompiled(s, cf):
                if "audio" in s:
                    for a in s["audio"]:
                        fn = a["fileName"]
                        if fn not in result:
                            result[fn] = []
                        if s not in result[fn]:
                            result[fn].append(s)
        for fn in result:
            result[fn].sort(key=lambda x: float(x["taxonomicOrder"]))
        return dict(sorted(result.items(),
                           key=lambda kv: float(kv[1][0]["taxonomicOrder"])))

    def GetAudio(self, filter):
        returnList = []
        filteredSightingList = self.GetMinimalFilteredSightingsList(filter)
        for s in filteredSightingList:
            if "audio" in s:
                for a in s["audio"]:
                    if a["fileName"] not in returnList:
                        returnList.append(a["fileName"])
        returnList.sort()
        return returnList

    def GetSpecies(self, filter, filteredSightingList=[]):
        speciesList = []

        # set filteredSightingList to master list if no filteredSightingList specified
        if filteredSightingList == []:
            filteredSightingList = self.GetMinimalFilteredSightingsList(filter)

        # for each sighting, test filter. Append filtered species to return list.
        cf = self.CompileFilter(filter)
        for s in filteredSightingList:
            if self.TestSightingCompiled(s, cf) is True:
                if s["commonName"] not in speciesList:
                    speciesList.append(s["commonName"])

        return(speciesList)


    def GetFullSpeciesNames(self, filter, filteredSightingList=[]):
        """GetSpecies, but each sighting's full name, subspecies group included
        (see fullSpeciesName) — what the media pickers offer, so a Type 4
        crossbill can be told from a Type 2 on the same checklist."""
        names = []
        if filteredSightingList == []:
            filteredSightingList = self.GetMinimalFilteredSightingsList(filter)
        cf = self.CompileFilter(filter)
        for s in filteredSightingList:
            if self.TestSightingCompiled(s, cf) is True:
                name = fullSpeciesName(s)
                if name not in names:
                    names.append(name)
        return names


    def GetMinimalFilteredSightingsList(self, filter):

        returnList = []
        speciesName = filter.getSpeciesName()
        speciesList = filter.getSpeciesList()
        startDate = filter.getStartDate()
        endDate = filter.getEndDate()
        locationType = filter.getLocationType()
        locationName = filter.getLocationName()
        checklistID = filter.getChecklistID()
        order = filter.getOrder()
        family = filter.getFamily()
        commonNameSearch = filter.getCommonNameSearch()

        # if we're dealing with a sp. or slash species,
        # we need to return the whole database since those sightings
        # aren't in dictionaries
        if "sp." in speciesName or "/" in speciesName:
            return(self.sightingList)

        # use narrowest subset possible, according to filter.  A checklist the
        # export doesn't contain narrows to nothing rather than raising: delete a
        # checklist on the eBird web site and every media record pointing at it
        # is orphaned, which is the state Compact Media Catalog exists to clean
        # up.  A bare subscript here raised KeyError instead, which the catalog
        # reader swallowed whole — so Compact could never run on an orphan.
        if checklistID != "":
            returnList = self.checklistDict.get(checklistID, [])
        elif speciesName != "" and speciesName in self.speciesDict:
            returnList = self.speciesDict[speciesName]
        elif speciesList != []:
            for sp in speciesList:
                for s in self.speciesDict.get(sp, []):
                    returnList.append(s)
        elif startDate != "" and startDate == endDate:
            if startDate in self.dateDict:
                returnList = self.dateDict[startDate]
            else:
                returnList = []
        elif startDate != "" and endDate != "":
            startYear = startDate[:4]
            endYear = endDate[:4]
            if startYear == endYear:
                returnList = self.yearDict.get(startYear, [])
            else:
                for y in range(int(startYear), int(endYear) + 1):
                    returnList.extend(self.yearDict.get(str(y), []))
        elif locationType == "Country":
            returnList = self.countryDict[locationName]
        elif locationType == "State":
            returnList = self.stateDict[locationName]
        elif locationType == "County":
            returnList = self.countyDict[locationName]
        elif locationType == "Location" and locationName in self.locationDict:
            returnList = self.locationDict[locationName]
        elif commonNameSearch != "" and _parse_name_search(commonNameSearch)[0] == "common":
            # Name Search (substring on the common/subspecies name): instead of
            # scanning every sighting, scan the far smaller set of species names
            # in speciesDict and gather the sightings of matching species.  A
            # sighting is filed under both its common and subspecies name, so
            # dedupe by object identity.  Placed below the more-specific date /
            # location dimensions (so those still win when set) but above the
            # broad order / family fallbacks and the whole-database else.
            # Scientific-name ("s:") and banding-code ("b:") searches fall
            # through, since speciesDict is keyed by neither; the per-sighting
            # test still validates the full filter in every case.
            needle = commonNameSearch.lower()
            seen = set()
            for speciesName_key, speciesSightings in self.speciesDict.items():
                if needle in speciesName_key.lower():
                    for s in speciesSightings:
                        if id(s) not in seen:
                            seen.add(id(s))
                            returnList.append(s)
        elif order != "" and order in self.orderDict:
            returnList = self.orderDict[order]
        elif family != "" and family in self.familyDict:
            returnList = self.familyDict[family]
        else:
            returnList = self.sightingList

        return(returnList)

    def GetSpeciesWithData(self, filter, filteredSightingList=[], includeSpecies="Species", mediaCounts=False):
        # With mediaCounts, each row adds its number of photo files and of
        # recording files (see _countFilteredMedia for how they are counted).
        filteredDictWithDates = {}
        matchedSightings = {}   # key -> sightings that match the filter
        checklistIDs = {}
        returnList = []
        allChecklists = set()
        
        # if no filteredSightingList is specified, create one.
        # use narrowest subset possible, according to filter            
        if filteredSightingList == []:

            filteredSightingList = self.GetMinimalFilteredSightingsList(filter)
            
        # loop through sightingList and check each sighting for the filtered list criteria
        cf = self.CompileFilter(filter)
        for sighting in filteredSightingList:

            if self.TestSightingCompiled(sighting, cf) is True:
                
                # store the sighting date so we can get first and last later
                # include the taxonomy entry so we can sort the list by taxonomy later
                # include the main species name so we can store it in SpeciesList hidden data
                # include the checklist number so we can count checklists for each species
                thisDateTaxSpecies = [sighting["date"], sighting["taxonomicOrder"], sighting["commonName"], sighting["checklistID"], sighting["count"]]
                
                # decide whether we're returning only species or also subspecies
                if includeSpecies == "Species":
                    key = sighting["commonName"]
                if includeSpecies == "Subspecies":
                    key = sighting["subspeciesName"]
                
                # add the date and taxonomy number to a temp dictionary 
                # we'll use this dictionary later to find the first and last dates
                if key not in filteredDictWithDates:
                    filteredDictWithDates[key] = [thisDateTaxSpecies]
                else:
                    filteredDictWithDates[key].append(thisDateTaxSpecies)

                # add the checklist ID to a temp dictionary
                # we'll use this dictionary later to sum the checklists per species
                if key not in checklistIDs:
                    checklistIDs[key] = [thisDateTaxSpecies[3]]
                else:
                    checklistIDs[key].append(thisDateTaxSpecies[3])       
       
                # add checklistID to allChecklist set so we can count all the checklists later
                allChecklists.add(sighting["checklistID"])

                if mediaCounts:
                    matchedSightings.setdefault(key, []).append(sighting)
    
        # get the total number of checklists so we can compute percentages 
        # of checklists for each species
        allChecklistCount = len(allChecklists)
        
        if len(filteredDictWithDates) > 0:            
            
            # initiate currentSpeciesIndex with data from first element in filteredListWithDates
            for s in filteredDictWithDates.keys():
                tempSpeciesList = filteredDictWithDates[s]
                tempSpeciesList.sort()
                thisCommonName = s
                thisFirstDate = tempSpeciesList[0][0]
                thisLastDate = tempSpeciesList[len(tempSpeciesList) - 1][0]
                thisTaxNumber = float(tempSpeciesList[0][1])
                thisTopLevelSpeciesName = tempSpeciesList[0][2]
                thisChecklistCount = len(checklistIDs[s])
                percentageOfChecklists = round(100 * thisChecklistCount / allChecklistCount, 2)
                
                # count up the number of individuals seen
                count = 0
                for sighting in tempSpeciesList:
                    if sighting[4] == "X" or count == "X":
                        count = "X"
                    else:
                        count = count + int(sighting[4])
                
                row = [
                    thisCommonName,
                    thisFirstDate,
                    thisLastDate,
                    thisTaxNumber,
                    thisTopLevelSpeciesName,
                    thisChecklistCount,
                    percentageOfChecklists,
                    count
                    ]
                if mediaCounts:
                    row += [self._countFilteredMedia(matchedSightings[s], filter, "photos"),
                            self._countFilteredMedia(matchedSightings[s], filter, "audio")]
                returnList.append(row)
                
        returnList = sorted(returnList, key=lambda x: (x[3]))
        
        return(returnList)

    def GetUniqueSpeciesForLocation(self, filter, location, speciesList, filteredSightingList=[],):
        uniqueSpeciesList = []

        # set filteredSightingList to master list if no filteredSightingList specified
        if filteredSightingList == []:
            filteredSightingList = self.GetMinimalFilteredSightings(filter)

        # for each sighting, test date if necessary. Append new dates to return list.
        cf = self.CompileFilter(filter)
        for species in speciesList:
            isSeenNowhereElse = True
            for s in filteredSightingList:
                if self.TestSightingCompiled(s, cf) is True:
                    if s["commonName"] == species and s["location"] != location:
                        isSeenNowhereElse = False
                        break

            if isSeenNowhereElse == True:
                if species not in uniqueSpeciesList:
                    uniqueSpeciesList.append(species)

        return(uniqueSpeciesList)


    def GetUniqueSpeciesForDate(self, filter, date, speciesList, filteredSightingList=[],):
        """Species from speciesList recorded on this date and on no other date
        within the filtered set — the date-tab counterpart of
        GetUniqueSpeciesForLocation.
        """
        uniqueSpeciesList = []

        # set filteredSightingList to master list if no filteredSightingList specified
        if filteredSightingList == []:
            filteredSightingList = self.GetMinimalFilteredSightings(filter)

        # for each species, look for the same bird on any other date in the set
        cf = self.CompileFilter(filter)
        for species in speciesList:
            isSeenOnNoOtherDate = True
            for s in filteredSightingList:
                if self.TestSightingCompiled(s, cf) is True:
                    if s["commonName"] == species and s["date"] != date:
                        isSeenOnNoOtherDate = False
                        break

            if isSeenOnNoOtherDate == True:
                if species not in uniqueSpeciesList:
                    uniqueSpeciesList.append(species)

        return(uniqueSpeciesList)


    def TestIndividualPhoto(self, photoData, filter):

        filterCamera = filter.getCamera()
        filterLens = filter.getLens()
        filterStartShutterSpeed = filter.getStartShutterSpeed()
        filterEndShutterSpeed = filter.getEndShutterSpeed()
        filterStartAperture = filter.getStartAperture()
        filterEndAperture = filter.getEndAperture()
        filterStartFocalLength = filter.getStartFocalLength()
        filterEndFocalLength = filter.getEndFocalLength()
        filterStartIso = filter.getStartIso()
        filterEndIso = filter.getEndIso()
        filterStartRating = filter.getStartRating()
        filterEndRating = filter.getEndRating()

        # Cache photo attribute values once to avoid repeated dict lookups
        photoCamera = photoData["camera"]
        photoLens = photoData["lens"]
        photoShutterSpeed = photoData["shutterSpeed"]
        photoAperture = photoData["aperture"]
        photoISO = photoData["iso"]
        photoFocalLength = photoData["focalLength"]
        photoRating = photoData["rating"]

        # check photo settings
        # note that a sighting can have several attached photos
        # we only reject a sighting here if all attached photos fail

        if filterCamera != "":
            if photoCamera != filterCamera:
                return(False)

        if filterLens != "":
            if photoLens != filterLens:
                return(False)

        if filterStartShutterSpeed != "" and filterEndShutterSpeed != "":
            # strip away the 1/ characters at start of shutter speeds
            filterStartShutterSpeed = int(filterStartShutterSpeed[2:])
            filterEndShutterSpeed = int(filterEndShutterSpeed[2:])
            filterStartShutterSpeed, filterEndShutterSpeed = max(filterStartShutterSpeed, filterEndShutterSpeed), min(filterStartShutterSpeed, filterEndShutterSpeed)
            if photoShutterSpeed != "":
                shutterSpeed = int(photoShutterSpeed[2:])
                if not (shutterSpeed <= filterStartShutterSpeed and shutterSpeed >= filterEndShutterSpeed):
                    return(False)
            else:
                return(False)

        if filterStartShutterSpeed != "" and filterEndShutterSpeed == "":
            # strip away the 1/ characters at start of shutter speeds
            filterStartShutterSpeed = int(filterStartShutterSpeed[2:])
            if photoShutterSpeed != "":
                shutterSpeed = int(photoShutterSpeed[2:])
                if shutterSpeed > filterStartShutterSpeed:
                    return(False)
            else:
                return(False)

        if filterStartShutterSpeed == "" and filterEndShutterSpeed != "":
            # strip away the 1/ characters at start of shutter speeds
            filterEndShutterSpeed = int(filterEndShutterSpeed[2:])
            if photoShutterSpeed != "":
                shutterSpeed = int(photoShutterSpeed[2:])
                if shutterSpeed < filterEndShutterSpeed:
                    return(False)
            else:
                return(False)

        if filterStartAperture != "" and filterEndAperture != "":
            filterStartAperture = float(filterStartAperture)
            filterEndAperture = float(filterEndAperture)
            filterStartAperture, filterEndAperture = min(filterStartAperture, filterEndAperture), max(filterStartAperture, filterEndAperture)
            if photoAperture != "":
                aperture = float(photoAperture)
                if aperture < filterStartAperture or aperture > filterEndAperture:
                    return(False)
            else:
                return(False)

        if filterStartAperture != "" and filterEndAperture == "":
            filterStartAperture = float(filterStartAperture)
            if photoAperture != "":
                aperture = float(photoAperture)
                if aperture < filterStartAperture:
                    return(False)
            else:
                return(False)

        if filterStartAperture == "" and filterEndAperture != "":
            filterEndAperture = float(filterEndAperture)
            if photoAperture != "":
                aperture = float(photoAperture)
                if aperture > filterEndAperture:
                    return(False)
            else:
                return(False)

        if filterStartIso != "" and filterEndIso != "":
            filterStartIso = int(filterStartIso)
            filterEndIso = int(filterEndIso)
            filterStartIso, filterEndIso = min(filterStartIso, filterEndIso), max(filterStartIso, filterEndIso)
            if photoISO != "":
                iso = int(photoISO)
                if iso < filterStartIso or iso > filterEndIso:
                    return(False)
            else:
                return(False)

        if filterStartIso != "" and filterEndIso == "":
            filterStartIso = int(filterStartIso)
            if photoISO != "":
                iso = int(photoISO)
                if iso < filterStartIso:
                    return(False)
            else:
                return(False)

        if filterStartIso == "" and filterEndIso != "":
            filterEndIso = int(filterEndIso)
            if photoISO != "":
                iso = int(photoISO)
                if iso > filterEndIso:
                    return(False)
            else:
                return(False)

        if filterStartFocalLength != "" and filterEndFocalLength != "":
            filterStartFocalLength = int(filterStartFocalLength.split(" mm")[0])
            filterEndFocalLength = int(filterEndFocalLength.split(" mm")[0])
            filterStartFocalLength, filterEndFocalLength = min(filterStartFocalLength, filterEndFocalLength), max(filterStartFocalLength, filterEndFocalLength)
            if photoFocalLength != "":
                focalLength = int(photoFocalLength.split(" mm")[0])
                if focalLength < filterStartFocalLength or focalLength > filterEndFocalLength:
                    return(False)
            else:
                return(False)

        if filterStartFocalLength != "" and filterEndFocalLength == "":
            filterStartFocalLength = int(filterStartFocalLength.split(" mm")[0])
            if photoFocalLength != "":
                focalLength = int(photoFocalLength.split(" mm")[0])
                if focalLength < filterStartFocalLength:
                    return(False)
            else:
                return(False)

        if filterStartFocalLength == "" and filterEndFocalLength != "":
            filterEndFocalLength = int(filterEndFocalLength.split(" mm")[0])
            if photoFocalLength != "":
                focalLength = int(photoFocalLength.split(" mm")[0])
                if focalLength > filterEndFocalLength:
                    return(False)
            else:
                return(False)

        if filterStartRating != "" and filterEndRating != "":
            filterStartRating = _safe_rating(filterStartRating)
            filterEndRating = _safe_rating(filterEndRating)
            filterStartRating, filterEndRating = min(filterStartRating, filterEndRating), max(filterStartRating, filterEndRating)
            if photoRating != "" and photoRating is not None:
                rating = _safe_rating(photoRating)
                if rating < filterStartRating or rating > filterEndRating:
                    return(False)
            else:
                return(False)

        if filterStartRating != "" and filterEndRating == "":
            filterStartRating = _safe_rating(filterStartRating)
            if photoRating != "":
                rating = _safe_rating(photoRating)
                if rating < filterStartRating:
                    return(False)
            else:
                return(False)

        if filterStartRating == "" and filterEndRating != "":
            filterEndRating = _safe_rating(filterEndRating)
            if photoRating != "":
                rating = _safe_rating(photoRating)
                if rating > filterEndRating:
                    return(False)
            else:
                return(False)                    
                                         
        # if we've arrived here, the photo passes the filter.
        return(True)


    def TestIndividualRecording(self, audioData, filter):
        """True when this one recording passes the recording side of the Media
        Filter.

        The recordings counterpart of TestIndividualPhoto.  TestSighting keeps a
        sighting when ANY of its recordings matches, so reports that count
        recordings — rather than list sightings — need this per-file test too,
        or a device or microphone filter would quietly count a sighting's other
        recordings.  Each check mirrors the per-sighting one in
        TestSightingCompiled.
        """
        def _dur_to_sec(dur_str):
            parts = str(dur_str or "").split(":")
            if len(parts) == 2:
                try:
                    return int(parts[0]) * 60 + int(parts[1])
                except ValueError:
                    return None
            return None

        startRating = filter.getStartRecordingRating()
        endRating = filter.getEndRecordingRating()
        if startRating != "" or endRating != "":
            r = _safe_rating(audioData.get("rating", ""))
            lo = _safe_rating(startRating) if startRating != "" else 0
            hi = _safe_rating(endRating) if endRating != "" else 5
            lo, hi = min(lo, hi), max(lo, hi)
            if not lo <= r <= hi:
                return False

        channels = filter.getChannels()
        if channels != "" and audioData.get("channels", "") != channels:
            return False

        startDuration = filter.getStartDuration()
        endDuration = filter.getEndDuration()
        if startDuration != "" or endDuration != "":
            sec = _dur_to_sec(audioData.get("duration", ""))
            if sec is None:
                return False
            lo = int(startDuration.rstrip("s")) if startDuration != "" else None
            hi = int(endDuration.rstrip("s")) if endDuration != "" else None
            if lo is not None and hi is not None and lo > hi:
                lo, hi = hi, lo
            if (lo is not None and sec < lo) or (hi is not None and sec > hi):
                return False

        startSampleRate = filter.getStartSampleRate()
        endSampleRate = filter.getEndSampleRate()
        if startSampleRate != "" or endSampleRate != "":
            lo = _hz_from_rate_str(startSampleRate)
            hi = _hz_from_rate_str(endSampleRate)
            if lo is not None and hi is not None and lo > hi:
                lo, hi = hi, lo
            hz = _hz_from_rate_str(audioData.get("sampleRate", ""))
            if hz is None:
                return False
            if (lo is not None and hz < lo) or (hi is not None and hz > hi):
                return False

        bitDepths = filter.getBitDepths()
        if bitDepths != [] and audioData.get("bitDepth", "") not in bitDepths:
            return False

        # "Unknown" matches recordings with no device / no rig assigned yet.
        device = filter.getDevice()
        if device != "":
            wanted = "" if device == "Unknown" else device
            if audioData.get("device", "") != wanted:
                return False

        microphone = filter.getMicrophone()
        if microphone != "":
            wanted = "" if microphone == "Unknown" else microphone
            if audioData.get("microphone", "") != wanted:
                return False

        return True


    def RecordingHour(self, audioData, sighting):
        """Hour of day (0-23) a recording was made, or None.

        The recordings counterpart of code_PhotoMetrics.hour.  Prefers the time
        the file itself records (BWF bext / RIFF INFO, cached as metaTime), then
        a time set when the file was added, then one in the filename — Rename
        Media writes HHMMSS into every name, and many recorders do too — and
        only then the checklist's start time, which can be hours off for a
        long checklist.
        """
        candidates = (
            audioData.get("metaTime"),
            audioData.get("time"),
            self._parseDateTimeFromFilename(audioData.get("fileName", ""))[1],
            sighting.get("time"),
        )
        for t in candidates:
            t = str(t or "").strip()
            if len(t) >= 2 and t[:2].isdigit():
                h = int(t[:2])
                if 0 <= h <= 23:
                    return h
        return None


    def CompileFilter(self, filter):
        """Extract all filter parameters into a dict for use with TestSightingCompiled."""
        return {
            'locationType':       filter.getLocationType(),
            'locationName':       filter.getLocationName(),
            'startDate':          filter.getStartDate(),
            'endDate':            filter.getEndDate(),
            'startSeasonalMonth': filter.getStartSeasonalMonth(),
            'startSeasonalDay':   filter.getStartSeasonalDay(),
            'endSeasonalMonth':   filter.getEndSeasonalMonth(),
            'endSeasonalDay':     filter.getEndSeasonalDay(),
            'checklistID':        filter.getChecklistID(),
            'speciesName':        filter.getSpeciesName(),
            'speciesList':        filter.getSpeciesList(),
            'scientificName':     filter.getScientificName(),
            'order':              filter.getOrder(),
            'family':             filter.getFamily(),
            'time':               filter.getTime(),
            'commonNameSearch':   filter.getCommonNameSearch(),
            # parsed once here, not per sighting — TestSightingCompiled runs
            # over the whole database
            'nameSearch':         _parse_name_search(filter.getCommonNameSearch()),
            'conservationCodes':  CONSERVATION_FILTER_CHOICES.get(filter.getConservationStatus(), ()),
            # common name -> base IUCN category, filled as sightings are tested
            'conservationCache':  {},
            'sightingHasPhoto':   filter.getSightingHasPhoto(),
            'speciesHasPhoto':    filter.getSpeciesHasPhoto(),
            'validPhotoSpecies':  filter.getValidPhotoSpecies(),
            'camera':             filter.getCamera(),
            'lens':               filter.getLens(),
            'startShutterSpeed':  filter.getStartShutterSpeed(),
            'endShutterSpeed':    filter.getEndShutterSpeed(),
            'startAperture':      filter.getStartAperture(),
            'endAperture':        filter.getEndAperture(),
            'startFocalLength':   filter.getStartFocalLength(),
            'endFocalLength':     filter.getEndFocalLength(),
            'startIso':           filter.getStartIso(),
            'endIso':             filter.getEndIso(),
            'startRating':         filter.getStartRating(),
            'endRating':           filter.getEndRating(),
            'speciesHasRecording': filter.getSpeciesHasRecording(),
            'validRecordingSpecies':   filter.getValidRecordingSpecies(),
            'channels':            filter.getChannels(),
            'startRecordingRating':    filter.getStartRecordingRating(),
            'endRecordingRating':      filter.getEndRecordingRating(),
            'startDuration':       filter.getStartDuration(),
            'endDuration':         filter.getEndDuration(),
            'startSampleRate':     filter.getStartSampleRate(),
            'endSampleRate':       filter.getEndSampleRate(),
            'bitDepths':           filter.getBitDepths(),
            'device':              filter.getDevice(),
            'microphone':          filter.getMicrophone(),
        }

    def TestSightingCompiled(self, sighting, cf):

        locationType = cf['locationType']
        locationName = cf['locationName']
        startDate = cf['startDate']
        endDate = cf['endDate']
        startSeasonalMonth = cf['startSeasonalMonth']
        startSeasonalDay = cf['startSeasonalDay']
        endSeasonalMonth = cf['endSeasonalMonth']
        endSeasonalDay = cf['endSeasonalDay']
        checklistID = cf['checklistID']
        sightingDate = sighting["date"]
        speciesName = cf['speciesName']
        speciesList = cf['speciesList']
        scientificName = cf['scientificName']
        order = cf['order']
        family = cf['family']
        time = cf['time']
        commonNameSearch = cf['commonNameSearch']
        nameSearchMode, nameSearchNeedle = cf['nameSearch']
        conservationCodes = cf['conservationCodes']

        sightingHasPhoto = cf['sightingHasPhoto']
        speciesHasPhoto = cf['speciesHasPhoto']
        validPhotoSpecies = cf['validPhotoSpecies']
        camera = cf['camera']
        lens = cf['lens']
        startShutterSpeed = cf['startShutterSpeed']
        endShutterSpeed = cf['endShutterSpeed']
        startAperture = cf['startAperture']
        endAperture = cf['endAperture']
        startFocalLength = cf['startFocalLength']
        endFocalLength = cf['endFocalLength']
        startIso = cf['startIso']
        endIso = cf['endIso']
        startRating = cf['startRating']
        endRating = cf['endRating']
        speciesHasRecording = cf['speciesHasRecording']
        validRecordingSpecies = cf['validRecordingSpecies']
        channels = cf['channels']
        startRecordingRating = cf['startRecordingRating']
        endRecordingRating = cf['endRecordingRating']
        startDuration = cf['startDuration']
        endDuration = cf['endDuration']
        startSampleRate = cf['startSampleRate']
        endSampleRate = cf['endSampleRate']
        bitDepths = cf['bitDepths']
        device = cf['device']
        microphone = cf['microphone']

        # Check every filter setting. Return False immediately if sighting fails.
        # If sighting survives the filter, return True

        # if any photo settings have been specified, check whether sighting has photos
        # reject sighting if it doesn't have a photo
        if (
            sightingHasPhoto == "Has photo" or
            camera != "" or
            lens != "" or
            startShutterSpeed != "" or
            endShutterSpeed != "" or
            startAperture != "" or
            endAperture != "" or
            startFocalLength != "" or
            endFocalLength != "" or
            startIso != "" or
            endIso != "" or
            speciesHasPhoto == "Photographed" or
            startRating != "" or
            endRating != ""
            ):
            if "photos" not in sighting:
                return(False)

        # reject if "no photo" was specified but sighting has photo
        if sightingHasPhoto == "No photo":
            if "photos" in sighting:
                return(False)

        # if user selected a value for whether a species has a photo,
        # check if commonName is in the supplied set.
        # if we're checking for "Photographed," the supplied set contains photographed species
        # if we're checking for "Not pPhotographed," the supplied set contains UNphotographed species
        if validPhotoSpecies != []:
            if sighting["commonName"] not in validPhotoSpecies:
                return(False)

        # if a commonNameSearch string has been specified, check if sighting matches
        if commonNameSearch != "":
            # "s:" searches the scientific name, "b:" the BBL banding code,
            # anything else the common/subspecies name (see _parse_name_search)
            if nameSearchMode == "scientific":
                if (not nameSearchNeedle
                        or nameSearchNeedle not in sighting["scientificName"].lower()):
                    return(False)

            elif nameSearchMode == "banding":
                # the code is filed by scientific name, and not every species
                # has one — those simply never match a b: search
                bblCode = self.BBLCodeForNames(sighting["scientificName"], sighting["commonName"])
                if not nameSearchNeedle or nameSearchNeedle not in bblCode.lower():
                    return(False)

            else:
                if nameSearchNeedle not in sighting["commonName"].lower():
                    if nameSearchNeedle not in sighting["subspeciesName"].lower():
                        return(False)

        # if a conservation status has been specified, check the species' IUCN
        # category, looked up once per species rather than once per sighting
        if conservationCodes:
            conservationCache = cf['conservationCache']
            commonName = sighting["commonName"]
            status = conservationCache.get(commonName)
            if status is None:
                status = self.GetConservationStatus(commonName)[0].split()[0]
                conservationCache[commonName] = status
            if status not in conservationCodes:
                return(False)

        # if a checklistID has been specified, check if sighting matches
        if checklistID != "":
            if checklistID != sighting["checklistID"]:
                return(False)

        # if speciesName has been specified, check it
        if speciesName != "":
            if speciesName != sighting["commonName"] and speciesName != sighting["subspeciesName"]:
                return(False)

        # if scientificName has been specified, check it
        if scientificName != "":
            if scientificName != sighting["scientificName"]:
                return(False)

        # if order  has been specified, check it
        if order != "":
            if order != sighting["order"]:
                return(False)

        # if family  has been specified, check it
        if family != "":
            if family != sighting["family"]:
                return(False)

        # if speciesList has been specified, check it
        if speciesList != []:
            if sighting["commonName"] not in speciesList:
                return(False)

        # if time has been specified, check it
        # don't try checking if sighting is an historical sighting without a time
        if time != "" and sighting["time"] != "":
            # if time exactly matches sighting start time, it passes the filter test
            # if time doesn't match exactly, check whether time is between start time and end time
            if time != sighting["time"]:

                # now use DateTime functions so we can add duration minutes to find end time efficiently
                # adding duration minutes could take us to a new hour, day, month, or year
                durationMinutes = sighting["duration"]
                if durationMinutes is None or durationMinutes == "":
                    durationMinutes = 0
                else:
                    durationMinutes = int(durationMinutes)

                filterDateTime = datetime.datetime(int(startDate[0:4]), int(startDate[5:7]), int(startDate[8:10]), int(time[0:2]), int(time[3:5]))

                sightingStartDateTime = datetime.datetime(int(sightingDate[0:4]), int(sightingDate[5:7]), int(sightingDate[8:10]), int(sighting["time"][0:2]), int(sighting["time"][3:5]))

                sightingTimeDelta = datetime.timedelta(0, 0, 0, 0, durationMinutes)
                sightingEndDateTime = sightingStartDateTime + sightingTimeDelta

                if not ((sightingStartDateTime <= filterDateTime) and (filterDateTime <= sightingEndDateTime)):

                    return(False)

        # check if location matches for sighting; flag species that fit the location
        # no need to check if locationType is ""
        if not locationType == "":
            if locationType == "Region":
                if not locationName in sighting["regionCodes"]:
                    return(False)
            if locationType == "Country":
                if not locationName == sighting["country"]:
                    return(False)
            if locationType == "State":
                if not locationName == sighting["state"]:
                    return(False)
            if locationType == "County":
                if not locationName == sighting["county"]:
                    return(False)
            if locationType == "Location":
                if not locationName == sighting["location"]:
                    return(False)

        # check date for matches for sighting range or seasonal range; disqualify sighting if date doesn't fit specific date range
        if not ((startDate == "") or (endDate == "")):
            # if sightingDate is before start date
            if sightingDate < startDate:
                return(False)
            # if sightingDate is after end date
            if sightingDate > endDate:
                return(False)

        # check for seasonal range using month and date parts; disqualify sighting if date doesn't fit in seasonal range
        if not ((startSeasonalMonth == "") or (endSeasonalMonth == "")):
            sightingMonth = sightingDate[5:7]
            sightingDay = sightingDate[8:]
            # if startSeasonalMonth is earlier than endSeasonalMonth (e.g., July to October)
            if startSeasonalMonth < endSeasonalMonth:
                if sightingMonth < startSeasonalMonth:
                    return(False)
                if sightingMonth > endSeasonalMonth:
                    return(False)
                if sightingMonth == startSeasonalMonth:
                    if sightingDay < startSeasonalDay:
                        return(False)
                if sightingMonth == endSeasonalMonth:
                    if sightingDay > endSeasonalDay:
                        return(False)
            # if endSeasonalMonth is earlier than startSeasonalMonth (e.g., October to February)
            if startSeasonalMonth > endSeasonalMonth:
                if sightingMonth < startSeasonalMonth:
                    if sightingMonth > endSeasonalMonth:
                        return(False)
                if sightingMonth == startSeasonalMonth:
                    if sightingDay < startSeasonalDay:
                        return(False)
                if sightingMonth == endSeasonalMonth:
                    if sightingDay > endSeasonalDay:
                        return(False)
            # if endSeasonalMonth is same as startSeasonalMonth (e.g., October and October)
            if startSeasonalMonth == endSeasonalMonth:
                if startSeasonalDay < endSeasonalDay:
                    if not sightingMonth == startSeasonalMonth:
                        return(False)
                    if sightingDay < startSeasonalDay:
                        return(False)
                    if sightingDay > endSeasonalDay:
                        return(False)
                if startSeasonalDay > endSeasonalDay:
                    if sightingMonth < startSeasonalMonth:
                        if sightingMonth > endSeasonalMonth:
                            return(False)
                    if sightingMonth == startSeasonalMonth:
                        if sightingDay > startSeasonalDay:
                            if sightingDay < endSeasonalDay:
                                return(False)
                if startSeasonalDay == endSeasonalDay:
                    if not sightingDay == startSeasonalDay:
                        return(False)
                    if not sightingMonth == startSeasonalMonth:
                        return(False)

        # check photo settings
        # note that a sighting can have several attached photos
        # we only reject a sighting here if all attached photos fail
        # For each sighting, test each photo. If any photo passes filter, the sighting passes filter

        if camera != "":
            cameraOK = False
            for p in sighting["photos"]:
                if camera == p["camera"]:
                    cameraOK = True
            if cameraOK is False:
                return(False)

        if lens != "":
            lensOK = False
            for p in sighting["photos"]:
                if lens == p["lens"]:
                    lensOK= True
            if lensOK is False:
                return(False)

        if startShutterSpeed != "" and endShutterSpeed == "":
            shutterSpeedOK = False
            filterStartShutterSpeed = startShutterSpeed[2:]
            filterStartShutterSpeed = float(filterStartShutterSpeed)
            # check each photo and set flag to true if at least one photo passes test
            # reject if all photos fail this test
            for p in sighting["photos"]:
                shutterSpeed = p["shutterSpeed"]
                if shutterSpeed != "":
                    shutterSpeed = shutterSpeed[2:]
                    shutterSpeed = float(shutterSpeed)
                    if shutterSpeed <= filterStartShutterSpeed:
                        shutterSpeedOK= True
            if shutterSpeedOK is False:
                return(False)

        if startShutterSpeed == "" and endShutterSpeed != "":
            shutterSpeedOK = False
            filterEndShutterSpeed = endShutterSpeed[2:]
            filterEndShutterSpeed = float(filterEndShutterSpeed)
            # check each photo and set flag to true if at least one photo passes test
            # reject if all photos fail this test
            for p in sighting["photos"]:
                shutterSpeed = p["shutterSpeed"]
                if shutterSpeed != "":
                    shutterSpeed = shutterSpeed[2:]
                    shutterSpeed = float(shutterSpeed)
                    if shutterSpeed >= filterEndShutterSpeed:
                        shutterSpeedOK= True
            if shutterSpeedOK is False:
                return(False)

        if endShutterSpeed != "" and startShutterSpeed != "":
            shutterSpeedOK= False
            filterStartShutterSpeed = startShutterSpeed[2:]
            filterStartShutterSpeed = float(filterStartShutterSpeed)
            filterEndShutterSpeed = endShutterSpeed[2:]
            filterEndShutterSpeed = float(filterEndShutterSpeed)
            filterStartShutterSpeed, filterEndShutterSpeed = max(filterStartShutterSpeed, filterEndShutterSpeed), min(filterStartShutterSpeed, filterEndShutterSpeed)
            for p in sighting["photos"]:
                # convert the string to an integer
                shutterSpeed = p["shutterSpeed"]
                if shutterSpeed != "":
                    shutterSpeed = shutterSpeed[2:]
                    shutterSpeed = float(shutterSpeed)
                    if shutterSpeed <= filterStartShutterSpeed and shutterSpeed >= filterEndShutterSpeed:
                        shutterSpeedOK = True
            if shutterSpeedOK is False:
                return(False)

        if startAperture != "" and endAperture == "":
            apertureOK = False
            filterStartAperture = float(startAperture)
            # check each photo and set flag to true if at least one photo passes test
            # reject if all photos fail this test
            for p in sighting["photos"]:
                aperture = p["aperture"]
                if aperture != "":
                    aperture = float(aperture)
                    if aperture >= filterStartAperture:
                        apertureOK= True
            if apertureOK is False:
                return(False)

        if startAperture == "" and endAperture != "":
            apertureOK = False
            filterEndAperture = float(endAperture)
            # check each photo and set flag to true if at least one photo passes test
            # reject if all photos fail this test
            for p in sighting["photos"]:
                aperture = p["aperture"]
                if aperture != "":
                    aperture = float(aperture)
                    if aperture >= filterEndAperture:
                        apertureOK= True
            if apertureOK is False:
                return(False)

        if endAperture != "" and startAperture != "":
            apertureOK= False
            filterStartAperture = float(startAperture)
            filterEndAperture = float(endAperture)
            filterStartAperture, filterEndAperture = min(filterStartAperture, filterEndAperture), max(filterStartAperture, filterEndAperture)
            for p in sighting["photos"]:
                # convert the string to an integer
                aperture = p["aperture"]
                if aperture != "":
                    aperture = float(aperture)
                    if aperture >= filterStartAperture and aperture <= filterEndAperture:
                        apertureOK = True
            if apertureOK is False:
                return(False)

        if startIso != "" and endIso == "":
            isoOK = False
            filterStartIso = int(startIso)
            # check each photo and set flag to true if at least one photo passes test
            # reject if all photos fail this test
            for p in sighting["photos"]:
                iso = p["iso"]
                if iso != "":
                    iso = int(iso)
                    if iso >= filterStartIso:
                        isoOK= True
            if isoOK is False:
                return(False)

        if startIso == "" and endIso != "":
            isoOK = False
            filterEndIso = int(endIso)
            # check each photo and set flag to true if at least one photo passes test
            # reject if all photos fail this test
            for p in sighting["photos"]:
                iso = p["iso"]
                if iso != "":
                    iso = int(iso)
                    if iso <= filterEndIso:
                        isoOK= True
            if isoOK is False:
                return(False)

        if endIso != "" and startIso != "":
            isoOK= False
            filterStartIso = int(startIso)
            filterEndIso = int(endIso)
            filterStartIso, filterEndIso = min(filterStartIso, filterEndIso), max(filterStartIso, filterEndIso)
            for p in sighting["photos"]:
                # convert the string to an integer
                iso = p["iso"]
                if iso != "":
                    iso = int(iso)
                    if iso >= filterStartIso and iso <= filterEndIso:
                        isoOK = True
            if isoOK is False:
                return(False)

        if startFocalLength != "" and endFocalLength == "":
            focalLengthOK = False
            filterStartFocalLength = startFocalLength.split(" mm")[0]
            filterStartFocalLength = int(filterStartFocalLength)
            # check each photo and set flag to true if at least one photo passes test
            # reject if all photos fail this test
            for p in sighting["photos"]:
                focalLength = p["focalLength"]
                if focalLength != "":
                    focalLength = focalLength.split(" mm")[0]
                    focalLength = int(focalLength)
                    if focalLength >= filterStartFocalLength:
                        focalLengthOK= True
            if focalLengthOK is False:
                return(False)

        if startFocalLength == "" and endFocalLength != "":
            focalLengthOK = False
            filterEndFocalLength = endFocalLength.split(" mm")[0]
            filterEndFocalLength = int(filterEndFocalLength)
            # check each photo and set flag to true if at least one photo passes test
            # reject if all photos fail this test
            for p in sighting["photos"]:
                focalLength = p["focalLength"]
                if focalLength != "":
                    focalLength = focalLength.split(" mm")[0]
                    focalLength = int(focalLength)
                    if focalLength <= filterEndFocalLength:
                        focalLengthOK= True
            if focalLengthOK is False:
                return(False)

        if endFocalLength != "" and startFocalLength != "":
            focalLengthOK= False
            filterStartFocalLength = startFocalLength.split(" mm")[0]
            filterStartFocalLength = int(filterStartFocalLength)
            filterEndFocalLength = endFocalLength.split(" mm")[0]
            filterEndFocalLength = int(filterEndFocalLength)
            filterStartFocalLength, filterEndFocalLength = min(filterStartFocalLength, filterEndFocalLength), max(filterStartFocalLength, filterEndFocalLength)
            for p in sighting["photos"]:
                # convert the string to an integer
                focalLength = p["focalLength"]
                if focalLength != "":
                    focalLength = focalLength.split(" mm")[0]
                    focalLength = int(focalLength)
                    if focalLength >= filterStartFocalLength and focalLength <= filterEndFocalLength:
                        focalLengthOK = True
            if focalLengthOK is False:
                return(False)

        if startRating != "" and endRating == "":
            ratingOK = False
            filterStartRating = _safe_rating(startRating)
            # check each photo and set flag to true if at least one photo passes test
            # reject if all photos fail this test
            for p in sighting["photos"]:
                rating = p["rating"]
                if rating != "":
                    rating = _safe_rating(rating)
                    if rating >= filterStartRating:
                        ratingOK= True
            if ratingOK is False:
                return(False)

        if startRating == "" and endRating != "":
            ratingOK = False
            filterEndRating = _safe_rating(endRating)
            # check each photo and set flag to true if at least one photo passes test
            # reject if all photos fail this test
            for p in sighting["photos"]:
                rating = p["rating"]
                if rating != "":
                    rating = _safe_rating(rating)
                    if rating >= filterEndRating:
                        ratingOK= True
            if ratingOK is False:
                return(False)

        if endRating != "" and startRating != "":
            ratingOK= False
            filterStartRating = _safe_rating(startRating)
            filterEndRating = _safe_rating(endRating)
            filterStartRating, filterEndRating = min(filterStartRating, filterEndRating), max(filterStartRating, filterEndRating)
            for p in sighting["photos"]:
                rating = p["rating"]
                if rating != "":
                    rating = _safe_rating(rating)
                    if rating >= filterStartRating and rating <= filterEndRating:
                        ratingOK = True
            if ratingOK is False:
                return(False)

        # check audio settings
        if (
            speciesHasRecording == "Recorded" or
            channels != "" or
            startRecordingRating != "" or
            endRecordingRating != "" or
            startDuration != "" or
            endDuration != "" or
            startSampleRate != "" or
            endSampleRate != "" or
            bitDepths != [] or
            device != "" or
            microphone != ""
        ):
            if "audio" not in sighting:
                return False

        if speciesHasRecording == "Not recorded":
            if "audio" in sighting:
                return False

        if validRecordingSpecies != []:
            if sighting["commonName"] not in validRecordingSpecies:
                return False

        if "audio" in sighting:
            if startRecordingRating != "" and endRecordingRating == "":
                ratingOK = False
                filterStart = _safe_rating(startRecordingRating)
                for a in sighting["audio"]:
                    if _safe_rating(a.get("rating", "")) >= filterStart:
                        ratingOK = True
                if not ratingOK:
                    return False

            if startRecordingRating == "" and endRecordingRating != "":
                ratingOK = False
                filterEnd = _safe_rating(endRecordingRating)
                for a in sighting["audio"]:
                    if _safe_rating(a.get("rating", "")) <= filterEnd:
                        ratingOK = True
                if not ratingOK:
                    return False

            if startRecordingRating != "" and endRecordingRating != "":
                ratingOK = False
                lo = min(_safe_rating(startRecordingRating), _safe_rating(endRecordingRating))
                hi = max(_safe_rating(startRecordingRating), _safe_rating(endRecordingRating))
                for a in sighting["audio"]:
                    r = _safe_rating(a.get("rating", ""))
                    if lo <= r <= hi:
                        ratingOK = True
                if not ratingOK:
                    return False

            if channels != "":
                channelsOK = False
                for a in sighting["audio"]:
                    if a.get("channels", "") == channels:
                        channelsOK = True
                if not channelsOK:
                    return False

            def _dur_to_sec(dur_str):
                parts = dur_str.split(":")
                if len(parts) == 2:
                    return int(parts[0]) * 60 + int(parts[1])
                return 0

            if startDuration != "" and endDuration == "":
                durationOK = False
                filterSec = int(startDuration.rstrip("s"))
                for a in sighting["audio"]:
                    if a.get("duration", "") and _dur_to_sec(a["duration"]) >= filterSec:
                        durationOK = True
                if not durationOK:
                    return False

            if startDuration == "" and endDuration != "":
                durationOK = False
                filterSec = int(endDuration.rstrip("s"))
                for a in sighting["audio"]:
                    if a.get("duration", "") and _dur_to_sec(a["duration"]) <= filterSec:
                        durationOK = True
                if not durationOK:
                    return False

            if startDuration != "" and endDuration != "":
                durationOK = False
                sec1 = int(startDuration.rstrip("s"))
                sec2 = int(endDuration.rstrip("s"))
                lo, hi = min(sec1, sec2), max(sec1, sec2)
                for a in sighting["audio"]:
                    if a.get("duration", ""):
                        s = _dur_to_sec(a["duration"])
                        if lo <= s <= hi:
                            durationOK = True
                if not durationOK:
                    return False

            if startSampleRate != "" or endSampleRate != "":
                lo = _hz_from_rate_str(startSampleRate)
                hi = _hz_from_rate_str(endSampleRate)
                if lo is not None and hi is not None and lo > hi:
                    lo, hi = hi, lo
                rateOK = False
                for a in sighting["audio"]:
                    hz = _hz_from_rate_str(a.get("sampleRate", ""))
                    if hz is None:
                        continue
                    if (lo is None or hz >= lo) and (hi is None or hz <= hi):
                        rateOK = True
                if not rateOK:
                    return False

            if bitDepths != []:
                depthOK = False
                for a in sighting["audio"]:
                    if a.get("bitDepth", "") in bitDepths:
                        depthOK = True
                if not depthOK:
                    return False

            if device != "":
                # "Unknown" matches recordings with no device metadata.
                wanted = "" if device == "Unknown" else device
                deviceOK = False
                for a in sighting["audio"]:
                    if a.get("device", "") == wanted:
                        deviceOK = True
                if not deviceOK:
                    return False

            if microphone != "":
                # "Unknown" matches recordings with no rig assigned yet.
                wanted = "" if microphone == "Unknown" else microphone
                micOK = False
                for a in sighting["audio"]:
                    if a.get("microphone", "") == wanted:
                        micOK = True
                if not micOK:
                    return False

        # if we've arrived here, the sighting passes the filter.
        return(True)

    def TestSighting(self, sighting, filter):
        return self.TestSightingCompiled(sighting, self.CompileFilter(filter))


    def GetDates(self, filter, filteredSightingList=[]):
        dateList = set()
        needToCheckFilter = False

        # set filteredSightingList to master list if no filteredSightingList specified
        if filteredSightingList == []:
            filteredSightingList = self.GetMinimalFilteredSightingsList(filter)
            needToCheckFilter = True

        # for each sighting, test date if necessary. Append new dates to return list.
        cf = self.CompileFilter(filter)
        for s in filteredSightingList:
            if needToCheckFilter is True:
                if self.TestSightingCompiled(s, cf) is True:
                    dateList.add(s["date"])
            else:
                dateList.add(s["date"])

        # convert the set to a list and sort it.
        dateList = list(dateList)
        dateList.sort()

        return(dateList)


    def GetStartTimes(self, filter, filteredSightingList=[]):
        timeList = set()
        needToCheckFilter = False

        # set filteredSightingList to master list if no filteredSightingList specified
        if filteredSightingList == []:
            filteredSightingList = self.GetMinimalFilteredSightingsList(filter)
            needToCheckFilter = True

        # for each sighting, test time if necessary. Append new times to return list.
        cf = self.CompileFilter(filter)
        for s in filteredSightingList:
            if needToCheckFilter is True:
                if self.TestSightingCompiled(s, cf) is True:
                    timeList.add(s["time"])
            else:
                timeList.add(s["time"])
        
        # convert the set to a list and sort it. 
        timeList = list(timeList)
        timeList.sort()
        
        return(timeList)
    
    def ClearDatabase(self):

        self.eBirdFileOpenFlag = False
        self.eBirdFilePath = ""
        self.photoDataFileOpenFlag = False
        self.photoDataFile = ""
        self.photoRecordsInCatalog = 0
        self.unmatchedCatalogRecords = []
        self.countryStateCodeFileFound = False
        self.allSpeciesList = []
        self.familyList = []
        self.masterLocationList = []
        self._seenLocations = set()
        self.countryList = []
        self.stateList = []
        self.countyList = []
        self.locationList = []
        self.sightingList = []
        self.speciesDict = {}
        self.yearDict = {}
        self.monthDict = {}
        self.dateDict = {}
        self.regionDict = {}
        self.countryDict = {}
        self.stateDict = {}
        self.countyDict = {}
        self.locationDict = {}
        self.locationIDDict = {}
        self.checklistDict = {}
        self.orderDict = {}
        self.familyDict = {}
        self._regionCache = {}

    def ClearPhotoSettings(self):

        self.jsonlSkippedLines = 0
        self.csvSkippedRows = 0
        # Catalog records that found no sighting on load — see
        # _noteUnmatchedRecord.  Anything that rewrites the catalog would drop
        # these, so they are kept to carry forward and to show the user.
        self.unmatchedCatalogRecords = []
        self.photoRecordsInCatalog = 0
        self.cameraList = []
        self.lensList = []
        self.shutterSpeedList = []
        self.apertureList = []
        self.focalLengthList=[]
        self.isoList = []
        self.durationList = []
        self.sampleRateList = []
        self.bitDepthList = []
        self.deviceList = []
        self.micList = []

        # remove photo AND recording data from sightings — the media catalog
        # holds both, so closing it must clear both.  (Leaving "audio" behind
        # made closed-catalog recordings still count as "already in the catalog"
        # on the next Add Recordings, and kept the Recordings menu visible.)
        for s in self.sightingList:
            if "photos" in s:
                del s["photos"]
            if "audio" in s:
                del s["audio"]

        self.photoDataFileOpenFlag = False
        

    def GetChecklists(self, filter, filteredCounts=False):
        """Checklists with a sighting that matches the filter, as lists of
        (id, state, county, location, date, time, speciesCount, duration).
        speciesCount counts the whole checklist.  With filteredCounts, each
        row adds, for the matching sightings only: their species count; their
        tally (the sum of their counts); True when any of them was counted as
        X; and the number of their photo or recording files that pass the
        Media Filter (0 when the filter has no media settings)."""
        returnList = []
        checklistIDs = set()
        matchedSightings = {}   # checklistID -> sightings that match the filter
        
        # speed retreaval by choosing minimal set of sightings to search
        minimalSightingList = self.GetMinimalFilteredSightingsList(filter)

        # gather the IDs of checklists that match the filter
        cf = self.CompileFilter(filter)
        for s in minimalSightingList:
            if self.TestSightingCompiled(s, cf) is True:
                checklistIDs.add(s["checklistID"])
                if filteredCounts:
                    matchedSightings.setdefault(s["checklistID"], []).append(s)
        
        # get all the sightings that match these checklistIDs
        for c in checklistIDs:
            
            # set up blank list to hold species names
            checklistSpecies = []
            
            # use the checklistDict to return sightings that match checklist ID
            for sighting in self.checklistDict[c]:
                
                # append species common name to list, so we can count the species
                checklistSpecies.append(sighting["commonName"])
                
            # count the species, discarding superfluous subspecies, spuhs and slashes when necessary
            speciesCount = self.CountSpecies(checklistSpecies)
            
            # compile data for checklist (id, state (which includes country prefix), county, location, date, time, speciesCount)
            checklistData = [
                sighting["checklistID"],
                sighting["state"],
                sighting["county"],
                sighting["location"],
                sighting["date"],
                sighting["time"],
                speciesCount,
                sighting["duration"]
                ]

            if filteredCounts:
                matched = matchedSightings[c]
                counts = [m["count"] for m in matched]
                checklistData += [
                    self.CountSpecies([m["commonName"] for m in matched]),
                    sum(int(n) for n in counts if n.isdigit()),
                    any(n.strip().upper() == "X" for n in counts),
                    self._countFilteredMedia(matched, filter),
                    ]
            
            returnList.append(checklistData)    
            
        # sort by country, county, location, date, time
        returnList = sorted(returnList, key=lambda x: (x[1], x[2], x[3], x[4], x[5]))

        return(returnList)

    def _countFilteredMedia(self, sightings, filter, kind=None):
        """Media files on these sightings.  With no kind, the photo and
        recording files that pass the Media Filter (none when it has no media
        settings).  With kind "photos" or "audio", every file of that kind,
        except that when the filter has settings for that kind only the files
        passing them count.  A sighting passes when ANY of its files matches,
        so each file gets the individual test too; a recording tagged to
        several species is counted once."""
        files = set()
        if kind == "photos" or (kind is None and filter.hasPhotoFilter()):
            test = filter.hasPhotoFilter()
            for s in sightings:
                for p in s.get("photos", []):
                    if not test or self.TestIndividualPhoto(p, filter):
                        files.add(p["fileName"])
        if kind == "audio" or (kind is None and filter.hasRecordingFilter()):
            test = filter.hasRecordingFilter()
            for s in sightings:
                for a in s.get("audio", []):
                    if not test or self.TestIndividualRecording(a, filter):
                        files.add(a["fileName"])
        return len(files)

    def GetFindResults(self, searchString, checkedBoxes):
        # Every result is a 6-tuple: (category, checklistID, location, date,
        # foundText, fileName).  fileName is only populated for a Photo/Recording
        # Notes hit — it's how the Find Results grid knows which single media
        # file to open (rather than the whole checklist) when that row is
        # clicked; every other category leaves it "".

        foundSet = set()
        searchLower = searchString.lower()

        for s in self.sightingList:
            for c in checkedBoxes:
                if c == "chkCommonName":
                    if searchLower in s["commonName"].lower():
                        foundSet.add(("Common Name", s["checklistID"], s["location"], s["date"], s["commonName"], ""))
                if c == "chkScientificName":
                    if searchLower in s["scientificName"].lower():
                        foundSet.add(("Scientific Name", s["checklistID"], s["location"], s["date"], s["scientificName"], ""))
                if c == "chkCountryName":
                    countryName = self.GetCountryName(s["country"])
                    if searchLower in countryName.lower():
                        foundSet.add(("Country", s["checklistID"], s["location"], s["date"], countryName, ""))
                if c == "chkStateName":
                    stateName = self.GetStateName(s["state"])
                    if searchLower in stateName.lower():
                        foundSet.add(("State", s["checklistID"], s["location"], s["date"], stateName, ""))
                if c == "chkCountyName":
                    if searchLower in s["county"].lower():
                        foundSet.add(("County", s["checklistID"], s["location"], s["date"], s["county"], ""))
                if c == "chkLocationName":
                    if searchLower in s["location"].lower():
                        foundSet.add(("Location", s["checklistID"], s["location"], s["date"], s["location"], ""))
                if c == "chkSpeciesComments":
                    if searchLower in s["speciesComments"].lower():
                        foundSet.add(("Species Comments", s["checklistID"], s["location"], s["date"], s["speciesComments"], ""))
                if c == "chkChecklistComments":
                    if searchLower in s["checklistComments"].lower():
                        foundSet.add(("Checklist Comments", s["checklistID"], s["location"], s["date"], s["checklistComments"], ""))
                if c == "chkPhotoNotes":
                    for p in s.get("photos", []):
                        notes = p.get("notes", "")
                        if notes and searchLower in notes.lower():
                            foundSet.add(("Photo Notes", s["checklistID"], s["location"], s["date"], notes, p["fileName"]))
                if c == "chkRecordingNotes":
                    for a in s.get("audio", []):
                        notes = a.get("notes", "")
                        if notes and searchLower in notes.lower():
                            foundSet.add(("Recording Notes", s["checklistID"], s["location"], s["date"], notes, a["fileName"]))

        foundList = list(foundSet)
        foundList.sort()

        return(foundList)

    def GetPhotoAndSightingByFileName(self, fileName):
        """Look up the (photoData, sightingData) pair for a specific photo
        file — used to open Browse Photos on exactly one photo, e.g. from a
        Find Results hit on that photo's Notes."""
        for s in self.sightingList:
            for p in s.get("photos", []):
                if p["fileName"] == fileName:
                    return (p, s)
        return (None, None)

    def GetAudioAndSightingByFileName(self, fileName):
        """Look up the (audioData, sightingData) pair for a specific recording
        file — used to open Browse Recordings on exactly one recording, e.g.
        from a Find Results hit on that recording's Notes."""
        for s in self.sightingList:
            for a in s.get("audio", []):
                if a["fileName"] == fileName:
                    return (a, s)
        return (None, None)

    def GetLastDayOfMonth(self, month):
                
        # find last day of the specified month
        if month in ["01", "1", "03", "3", "05", "5", "07", "7", "08", "8", "10", "12"]:
            lastDayOfThisMonth = "31"
        if month in ["04", "4", "06", "6", "09", "9", "11"]:
            lastDayOfThisMonth = "30"
        if month in ["02", "2"]:
            lastDayOfThisMonth = "29"
        return(lastDayOfThisMonth)

    def GetLocationCoordinates(self, location):
        coordinates = []
        s = self.locationDict[location][0]
        coordinates.append(s["latitude"])
        coordinates.append(s["longitude"])

        return(coordinates)

    def GetLocations(self, filter, queryType="OnlyLocations", filteredSightingList=[]):
        # queryType specifies which data fields to return in the returnList
        # "OnlyLocations" returns just the location names
        # "Checklist"returns  locationName, count, checklistID, and time
        # "LocationHierarchy" returns country, county, and location (country includes the state code)
        # "Dates" returns location, first and last date-times, checklist count,
        #   state (which includes the country prefix), county, and the numbers
        #   of photo and recording files (see _countFilteredMedia)
        
        returnList = []
        
        if queryType == "Dates":
            tempDateDict = {}
        
        speciesName = filter.getSpeciesName()
        
        # set filteredSightingList to master list if no filteredSightingList specified
        if filteredSightingList == []:
            filteredSightingList = self.GetMinimalFilteredSightingsList(filter)
            
        sightingFound = False

        # for each sighting, test date if necessary. Append new dates to return list.
        cf = self.CompileFilter(filter)
        for s in filteredSightingList:

            # If a single species is specified:
            # since the file is ordered by species taxonomically, we can stop for loop when we've
            # found a species, processed all its entries, and then moved on to a different species
            # this prevents us from needlessly checking all sightings in the whole database
            if speciesName != "":
                if sightingFound is True:
                    if s["commonName"] != speciesName and speciesName != s["subspeciesName"]:
                        break

            if self.TestSightingCompiled(s, cf) is True:
                
                sightingFound = True
                                    
                if queryType == "OnlyLocations":
                    thisLocationList = s["location"]
                
                if queryType == "Checklist":
                    thisLocationList = [s["location"], s["count"], s["checklistID"], s["latitude"]]

                if queryType == "LocationHierarchy":
                    thisLocationList = [s["state"], s["county"], s["location"]]

                # if we're getting first and last dates, too, we need to 
                # store all dates in a dictionary keyed by location
                # so later we can sort them and return the first and last dates, too
                if queryType == "Dates":

                    keyName = s["location"]

                    if keyName not in tempDateDict:
                        tempDateDict[keyName] = {"dates": [s["date"] + " " + s["time"]], "checklists": {s["checklistID"]},
                                                 "sightings": [s]}
                    else:
                        tempDateDict[keyName]["dates"].append(s["date"] + " " + s["time"])
                        tempDateDict[keyName]["checklists"].add(s["checklistID"])
                        tempDateDict[keyName]["sightings"].append(s)
                
                if queryType != "Dates":
                    # add entry to returnList if it's not a duplicate
                    if thisLocationList not in returnList:
                        returnList.append(thisLocationList)
        
        # if we're returning dates, find the first and last dates from dictionary
        # loop through all keys (location names) and append the name and dates
        # to the return list
        if queryType == "Dates":
            for k in tempDateDict.keys():
                tempDateList = tempDateDict[k]["dates"]
                tempDateList.sort()
                tempFirstDate = tempDateList[0]
                tempLastDate = tempDateList[-1]
                checklistCount = len(tempDateDict[k]["checklists"])
                sightings = tempDateDict[k]["sightings"]
                thisLocationList = [k, tempFirstDate, tempLastDate, checklistCount,
                                    sightings[0]["state"], sightings[0]["county"],
                                    self._countFilteredMedia(sightings, filter, "photos"),
                                    self._countFilteredMedia(sightings, filter, "audio")]
                returnList.append(thisLocationList)
        
        # sort the list and return it
        returnList.sort()
        return(returnList)

    def _buildSpeciesSightingDict(self, sightingList):
        """Build a dict mapping commonName -> sorted list of sightings from sightingList.
        Used as a shared helper by all GetNew*Species methods."""
        tempSpeciesDict = {}
        for s in sightingList:
            commonName = s["commonName"]
            if commonName not in tempSpeciesDict:
                tempSpeciesDict[commonName] = [s]
            else:
                tempSpeciesDict[commonName].append(s)
        # Sort each species' sightings by date once
        for commonName in tempSpeciesDict:
            tempSpeciesDict[commonName].sort(key=lambda x: x["date"])
        return tempSpeciesDict

    def GetNewCountrySpecies(self, filter, filteredSightingList, sightingListForSpeciesSubset, speciesList):

        countries = set()
        countrySpecies = []
        tempFilter = deepcopy(filter)

        # loop through sightingListForSpeciesSubset to gather relevant country names
        cf = self.CompileFilter(tempFilter)
        for s in sightingListForSpeciesSubset:
            if self.TestSightingCompiled(s, cf) is True:
                countries.add(s["country"])
        countries = list(countries)
        countries.sort()
        
        # loop through countries to gather first-time species sightings
        for country in countries:
            
            # get list of species with first/last dates for specific country filter
            tempFilter.setLocationType("Country")
            tempFilter.setLocationName(country)
            
            speciesWithFirstLastDates = self.GetSpeciesWithData(tempFilter, filteredSightingList)
            
            # use dictionary created when data file was first loaded to get all sightings from 
            # the selected country
            thisCountrySightings = self.countryDict[country]
            
            # create temporary dictionary of sightings in selected country
            # keyed by species name
            tempSpeciesDict = self._buildSpeciesSightingDict(thisCountrySightings)

            # loop through species with dates to see if any sightings are the
            # first for the country
            for species in speciesWithFirstLastDates:
                tempSpeciesSightings = tempSpeciesDict[species[0]]
                if species[1] <= tempSpeciesSightings[0]["date"]:
                    countrySpecies.append([country, species[0]])
        
        return(countrySpecies)

    def GetNewCountySpecies(self, filter, filteredSightingList, sightingListForSpeciesSubset, speciesList):

        # find which years are in the filtered sightingsfor the species in question
        counties = set()
        countySpecies = []
        tempFilter = deepcopy(filter)

        # loop through speciesWithFirstLastDates to gather county names for sightings subset
        cf = self.CompileFilter(tempFilter)
        for s in sightingListForSpeciesSubset:
            county = s["county"]
            if self.TestSightingCompiled(s, cf) is True:
                if county != "":
                    counties.add(county)
        counties = list(counties)
        counties.sort()
        
        # loop through counties, keeping species that are new sightings
        for county in counties:
            
            # get list of species with first/last dates for filter in selected county
            tempFilter.setLocationType("County")
            tempFilter.setLocationName(county)
            speciesWithFirstLastDates = self.GetSpeciesWithData(tempFilter, filteredSightingList)
            
            thisCountySightings = self.countyDict[county]
            
            # create temporary dictionary of sightings in selected county
            # keyed by species name
            tempSpeciesDict = self._buildSpeciesSightingDict(thisCountySightings)

            # loop through species with dates to see if any sightings are the
            # first for the county
            for species in speciesWithFirstLastDates:
                tempSpeciesSightings = tempSpeciesDict[species[0]]
                if species[1] <= tempSpeciesSightings[0]["date"]:
                    countySpecies.append([county, species[0]])                    
        
        return(countySpecies)

    def GetNewLifeSpecies(self, filter, filteredSightingList, sightingListForSpeciesSubset):
        
        # find which years are in the filtered sightingsfor the species in question
        # DON'T use a SET here, because we want to keep the species taxonomic order 
        lifeSpecies = []
        
        # get list of species with first/last dates for filter
        speciesWithFirstLastDates = self.GetSpeciesWithData(filter, filteredSightingList)

        for species in speciesWithFirstLastDates:
            tempSpeciesSightings = sorted(self.speciesDict[species[0]], key=lambda x: x["date"])
            if species[1] <= tempSpeciesSightings[0]["date"]:
                lifeSpecies.append(species[0])

        return(lifeSpecies)

    def GetNewLocationSpecies(self, filter, filteredSightingList, sightingListForSpeciesSubset, speciesList):

        # find which years are in the filtered sightingsfor the species in question
        locations = set()
        locationSpecies = []
        tempFilter = deepcopy(filter)

        cf = self.CompileFilter(filter)
        for s in sightingListForSpeciesSubset:
            if self.TestSightingCompiled(s, cf) is True:
                locations.add(s["location"])
        locations = list(locations)
        locations.sort()
        
        # loop through speciesWithFirstLastDates for each state, keeping species that are new
        for location in locations:
            # get list of species with first/last dates for filter                
            tempFilter.setLocationType("Location")
            tempFilter.setLocationName(location)
            
            speciesWithFirstLastDates = self.GetSpeciesWithData(tempFilter, filteredSightingList)
            
            thisLocationSightings = self.locationDict[location]
                        
            tempSpeciesDict = self._buildSpeciesSightingDict(thisLocationSightings)

            for species in speciesWithFirstLastDates:
                tempSpeciesSightings = tempSpeciesDict[species[0]]
                if species[1] <= tempSpeciesSightings[0]["date"]:
                    locationSpecies.append([location, species[0]])         
                        
        return(locationSpecies)            

    def GetNewMonthSpecies(self, filter, filteredSightingList, sightingListForSpeciesSubset):

        # find which months are in the filtered sightingsfor the species in question
        months = set()
        monthSpecies = []

        cf = self.CompileFilter(filter)
        for s in sightingListForSpeciesSubset:
            if self.TestSightingCompiled(s, cf) is True:
                months.add(s["date"][5:7])
        months = list(months)
        months.sort()
        
        # get list of species with first/last dates for filter
        for month in months:
            # set temporary filter with each month in loop in filter
            tempFilter = deepcopy(filter)
            tempFilter.setStartSeasonalMonth(month)
            tempFilter.setStartSeasonalDay("01")
            tempFilter.setEndSeasonalMonth(month)
            
            lastDayOfThisMonth = self.GetLastDayOfMonth(month)
            
            tempFilter.setEndSeasonalDay(lastDayOfThisMonth)
            
            speciesWithFirstLastDates = self.GetSpeciesWithData(tempFilter, filteredSightingList)
            
            thisMonthSightings = self.monthDict[month]
            
            tempSpeciesDict = self._buildSpeciesSightingDict(thisMonthSightings)

            for species in speciesWithFirstLastDates:
                tempSpeciesSightings = tempSpeciesDict[species[0]]
                if species[1] <= tempSpeciesSightings[0]["date"]:
                    monthName = _MONTH_NAMES[int(month) - 1]
                    monthSpecies.append([monthName, species[0]])                       
        
        return(monthSpecies)

    def GetNewStateSpecies(self, filter, filteredSightingList, sightingListForSpeciesSubset, speciesList):

        # find which years are in the filtered sightingsfor the species in question
        states = set()
        stateSpecies = []
        tempFilter = deepcopy(filter)

        cf = self.CompileFilter(tempFilter)
        for s in sightingListForSpeciesSubset:
            if self.TestSightingCompiled(s, cf) is True:
                states.add(s["state"])
        states = list(states)
        states.sort()
        
        # loop through speciesWithFirstLastDates for each state, keeping species that are new
        for state in states:
            # get list of species with first/last dates for filter
            tempFilter.setLocationType("State")
            tempFilter.setLocationName(state)
            
            speciesWithDates = self.GetSpeciesWithData(tempFilter, filteredSightingList)
            thisStateSightings = self.stateDict[state]
            
            tempSpeciesDict = self._buildSpeciesSightingDict(thisStateSightings)

            for species in speciesWithDates:
                tempSpeciesSightings = tempSpeciesDict[species[0]]
                if species[1] <= tempSpeciesSightings[0]["date"]:
                    stateSpecies.append([state, species[0]])            
                        
        return(stateSpecies)

    def GetNewYearSpecies(self, filter, filteredSightingList, sightingListForSpeciesSubset):

        # find which years are in the filtered sightingsfor the species in question
        years = set()
        yearSpecies = []
        thisFilter = deepcopy(filter)

        cf = self.CompileFilter(filter)
        for s in sightingListForSpeciesSubset:
            if self.TestSightingCompiled(s, cf) is True:
                years.add(s["date"][0:4])
        years = list(years)
        years.sort()
        
        for year in years:
            thisYearSightings = self.yearDict[year]

            # get list of species with first/last dates for filter
            startDate = year + "-01-01"
            endDate = year + "-12-31"
            thisFilter.setStartDate(startDate)
            thisFilter.setEndDate(endDate)
            speciesWithDates = self.GetSpeciesWithData(thisFilter, filteredSightingList)

            tempSpeciesDict = self._buildSpeciesSightingDict(thisYearSightings)

            for species in speciesWithDates:
                tempSpeciesSightings = tempSpeciesDict[species[0]]
                if species[1] <= tempSpeciesSightings[0]["date"]:
                    yearSpecies.append([year, species[0]])   
                        
        return(yearSpecies)

    
    def GetQuickEntryCode(self, species):
                
        thisSpecies = deepcopy(species)
        
        if " (" in thisSpecies:
            thisSpecies = thisSpecies.split(" (")[0]
            
        if " x " in thisSpecies:
            return("Not applicable to hybrids")    
            
        cleanedSpeciesName = thisSpecies.replace('-',' ')
        wordList = cleanedSpeciesName.split(" ")
        
        quickEntryCode = ""
        
        if len(wordList) == 1:
            quickEntryCode = wordList[0][0:4]
        
        if len(wordList) == 2:
            quickEntryCode = wordList[0][0:2] + wordList[1][0:2]
            
        if len(wordList) == 3:
            quickEntryCode = wordList[0][0:1] + wordList[1][0:1] + wordList[2][0:2]

        if len(wordList) == 4:
            quickEntryCode = wordList[0][0:1] + wordList[1][0:1] + wordList[2][0:1] + wordList[3][0:1]
                        
        return(quickEntryCode)

    def GetRig(self, name):
        """Return the rig dict with this name, or None."""
        for r in self.rigs:
            if r.get("name", "") == name:
                return r
        return None

    def rigsForRecorder(self, recorder):
        """Rigs whose recorder matches the one detected in a file's metadata.

        Matched case-insensitively and ignoring surrounding space, because the
        string in the file is the manufacturer's ("ZOOM F3") while the one the
        user typed into the Gear tab is whatever reads naturally ("Zoom F3").

        An empty recorder matches nothing: a file with no device metadata gives
        us no evidence, so the user picks the rig by hand.
        """
        key = (recorder or "").strip().lower()
        if not key:
            return []
        return [r for r in self.rigs
                if (r.get("recorder", "") or "").strip().lower() == key]

    def rigForGear(self, recorder, microphone):
        """The rig that describes an already-assigned recorder/mic pair, or None.

        Used to re-label a card reopened from the catalog: the catalog stores
        the gear, not which rig produced it, so without this the rig picker
        would sit blank on recordings that plainly came from a known rig.
        Prefers a rig that matches BOTH fields; falls back to one matching the
        microphone alone, since the recorder may be the file's spelling rather
        than the rig's.
        """
        if not microphone:
            return None
        rec = (recorder or "").strip().lower()
        byMic = [r for r in self.rigs
                 if (r.get("microphone", "") or "").strip().lower()
                 == microphone.strip().lower()]
        for r in byMic:
            if (r.get("recorder", "") or "").strip().lower() == rec:
                return r
        return byMic[0] if len(byMic) == 1 else None

    def inferRigForRecorder(self, recorder):
        """The rig to apply automatically for a detected recorder, or None.

        Only an unambiguous match counts.  When several rigs share a recorder
        (one body used with several mics) we have no evidence for which was
        used, and guessing would write a specific, wrong microphone that looks
        authoritative — so nothing is filled in and the user chooses.  Same rule
        as _quickEntryCodeMatch() applies to species codes.
        """
        matches = self.rigsForRecorder(recorder)
        return matches[0] if len(matches) == 1 else None

    def _matchSpeciesFromFileName(self, possibleNames, fileNameStem):
        """Pick the species from possibleNames whose name best matches a media
        filename.  Shared by the photo (matchPhoto) and recording
        (matchRecording) assignment routines.

        fileNameStem is the basename with its extension removed, in its
        ORIGINAL case — the capitalisation is data here, not noise: it is what
        survives of the spaces that were removed to build the filename.

        Candidates are scored in three tiers, highest first:

          100+  eBird species code ("linspa") or BBL code ("LISP") appearing
                anywhere in the filename.  A code is deliberate, so it outranks
                everything below.
           50+  Whole-word match of the common or scientific name against the
                words recovered from one field of the filename (see
                _filename_fields).  Words are weighted by how well they tell
                this checklist's candidates apart (see _candidateWordWeights),
                so "Lincoln" decides and "Sparrow" barely votes.
            1+  Longest run of characters shared with the name, the original
                behaviour, kept for filenames with no recoverable word
                boundaries ("lincolnsparrow").

        A tie at the top score returns "" rather than a guess.  The previous
        behaviour — keep the first candidate, i.e. lowest taxonomic order —
        silently resolved every shared-group-word tie in favour of whichever
        bird happened to be listed first, which is how a Lincoln's Sparrow came
        back as a House Sparrow.  Half of all checklists hold two species
        sharing a final word, so a wrong answer here is not rare, and a wrong
        answer that looks confident is worse than a blank.

        Returns (commonName, confidence) — one of SPECIES_MATCH_HIGH / _LOW /
        _NONE — with commonName "" when nothing matches, after trying
        _quickEntryCodeMatch() as a last resort (see its docstring).
        """
        fileNameLower = fileNameStem.lower()
        filename_alpha = re.sub(r'[^a-z]', '', fileNameLower)
        filename_alnum = re.sub(r'[^a-z0-9]', '', fileNameLower)
        fields = _filename_fields(fileNameStem)
        codeTokens = _filename_code_tokens(fileNameStem)

        nameWords = {pcn: _species_name_words(pcn) for pcn in possibleNames}
        weights = self._candidateWordWeights(nameWords.values())

        # A code token that is also an ordinary word of some candidate's name is
        # not evidence of a code.  Several band codes ARE English bird words —
        # Wrentit is "WREN", teal sp. is "TEAL" — so "BewickWren" was reading as
        # a Wrentit code and outranking a perfect word match on Bewick's Wren.
        # Let the word tier settle those.
        candidateWordForms = {form
                              for words in nameWords.values()
                              for _, forms in words
                              for form in forms}
        codeTokens -= candidateWordForms

        scores = []
        for pcn in possibleNames:
            score = 0

            ebird = self.GeteBirdCode(pcn).lower()
            if ebird and ebird in codeTokens:
                score = max(score, _CODE_MATCH_BONUS + len(ebird))

            bbl = self.GetBBLCode(pcn).lower()
            if bbl and bbl in codeTokens:
                score = max(score, _CODE_MATCH_BONUS + len(bbl))

            if score == 0:
                coverage = self._wordCoverage(nameWords[pcn], fields, weights)
                sci = self.GetScientificName(pcn)
                if sci:
                    coverage = max(coverage, self._wordCoverage(
                        _species_name_words(sci), fields, weights))
                if coverage >= _WORD_MATCH_MIN_COVERAGE:
                    score = _WORD_MATCH_BONUS + coverage

            if score == 0:
                common_clean = re.sub(r'[^a-z]', '', pcn.lower())
                if common_clean:
                    score = max(score, _longest_substr_in(common_clean, filename_alpha,
                                                          _NAME_FRAGMENT_MIN_LEN))

                sci = self.GetScientificName(pcn)
                if sci:
                    sci_clean = re.sub(r'[^a-z]', '', sci.lower())
                    if sci_clean:
                        score = max(score, _longest_substr_in(sci_clean, filename_alpha,
                                                              _NAME_FRAGMENT_MIN_LEN))

            scores.append((score, pcn))

        best = max((s for s, _ in scores), default=0)
        if best > 0:
            winners = [pcn for s, pcn in scores if s == best]
            if len(winners) == 1:
                if best >= _CODE_MATCH_BONUS:
                    # An official code is only decisive while no OTHER bird on
                    # this checklist would be written the same way.  Eurasian
                    # Jackdaw holds the BBL code EUJA, and EUJA is also what a
                    # person writes for a Eurasian Jay; with both on the list,
                    # a filename saying EUJA does not say which was meant.  The
                    # official code used to win outright and report itself as
                    # certain, so the Jay came back as a Jackdaw with nothing to
                    # suggest checking it.  Ambiguity is judged on the checklist,
                    # so this costs nothing on the lists where only one of the
                    # pair occurs.
                    owners = [pcn for pcn in possibleNames
                              if any(code in filename_alnum
                                     for code in _species_code_variants(pcn))]
                    if len(owners) > 1:
                        return "", SPECIES_MATCH_NONE
                    return winners[0], SPECIES_MATCH_HIGH
                if best >= _WORD_MATCH_BONUS:
                    # Coverage reaches 1.0 only when every word of the name was
                    # matched exactly — a fuzzy word scores _FUZZY_CREDIT and
                    # drops it below, which is exactly the distinction we want
                    # to report: a typo-corrected match is a guess.
                    coverage = best - _WORD_MATCH_BONUS
                    return winners[0], (SPECIES_MATCH_HIGH if coverage >= 0.999
                                        else SPECIES_MATCH_LOW)
                return winners[0], SPECIES_MATCH_LOW      # fragment tier
            return "", SPECIES_MATCH_NONE   # ambiguous — let the user choose

        # an intuitive-but-wrong code is a guess by definition
        guess = self._quickEntryCodeMatch(possibleNames, filename_alnum)
        return (guess, SPECIES_MATCH_LOW) if guess else ("", SPECIES_MATCH_NONE)


    @staticmethod
    def _candidateWordWeights(candidateWordLists):
        """Weight each name word by how well it tells THIS checklist's
        candidates apart: 1/(number of candidates using it).

        On a checklist holding both House Sparrow and Lincoln's Sparrow,
        "sparrow" identifies nothing and scores 0.5, while "lincoln" and
        "house" each identify one bird and score 1.0.  The weights are
        per-checklist, so the same word counts for a lot on a list where only
        one bird carries it and for little on a list full of them.
        """
        counts = Counter()
        for words in candidateWordLists:
            for plain, _ in words:
                counts[plain] += 1
        return {word: 1.0 / count for word, count in counts.items()}


    @staticmethod
    def _wordCoverage(words, fields, weights):
        """Share of a species name's weight matched within a single filename
        field, taking the best field.

        Coverage, not a raw total: a name whose every word is present beats one
        that matched the same words but left others unaccounted for, so
        "YellowWarbler" picks Yellow Warbler over Yellow-rumped Warbler.
        Scoring within one field keeps a species from being assembled out of
        words scattered across the filename.
        """
        if not words:
            return 0.0
        total = sum(weights.get(plain, 1.0) for plain, _ in words)
        if total <= 0:
            return 0.0

        best = 0.0
        for tokens in fields:
            if not tokens:
                continue
            credits = [_word_credit(forms, tokens) for _, forms in words]
            # The last word of a bird's name is its group noun — Sparrow, Jay,
            # Teal.  Without it the "match" is a coincidence somewhere else in
            # the filename: "MashpeePineBarrens" is a place, and matching only
            # the "Pine" of Pine Warbler there is how a Blue Jay photo came
            # back as a warbler.
            if credits[-1] <= 0:
                continue
            matched = sum(weights.get(plain, 1.0) * credit
                          for (plain, _), credit in zip(words, credits))
            best = max(best, matched / total)
        return best


    def _quickEntryCodeMatch(self, possibleNames, filename_alnum):
        """Last-resort filename-matching fallback, tried only once the eBird
        code / BBL code / common name / scientific name pass finds nothing:
        some users type an intuitive 4-letter code rather than the official BBL
        one (e.g. "BASW" for Barn Swallow instead of "BARS").

        Every spelling a birder might plausibly use is accepted, not one
        generated code — see _species_code_variants for why a hyphenated name
        has two defensible readings and why that matters chiefly outside North
        America.  A species with no BBL code at all is reached here too, so
        this tier is what makes European names work.

        Ambiguity is judged against THIS CHECKLIST, which is the whole point of
        scoring candidates rather than the taxonomy: COCH is Common Chaffinch
        and Common Chiffchaff, but only on a list holding both is it actually
        ambiguous.  When two candidates could own the code, neither wins and
        the user chooses.
        """
        matches = [pcn for pcn in possibleNames
                   if any(code in filename_alnum
                          for code in _species_code_variants(pcn))]
        if len(matches) == 1:
            return matches[0]
        return ""

    def GetBBLCode(self, species):

        return self.BBLCodeForNames(self.GetScientificName(species), species)


    def BBLCodeForNames(self, scientificName, commonName):

        # The bundled codes are keyed to the bundled eBird taxonomy.  A user's
        # export from a newer taxonomy can move a species to another genus
        # (Dryobates -> Leuconotopicus) while its common name stays put, so a
        # scientific-name miss falls back to the common name.
        bblCode = self.bblCodeDict.get(scientificName)
        if bblCode is None:
            bblCode = self.bblCodeByCommonName.get(commonName, "")
        return bblCode


    def _loadRedListData(self):

        # Loaded the first time an Individual window or the Conservation
        # Status filter asks, not at startup.
        # A missing file leaves the dict empty, so every species reads as
        # Not Available.
        self.redListDict = {}
        redListFile = resource_path("RedList_data.csv")
        if not os.path.isfile(redListFile):
            return
        with open(redListFile, "r", encoding="utf-8", newline="") as csvfile:
            for row in csv.DictReader(csvfile):
                self.redListDict[row["eBirdCode"]] = (row["Status"], row["SISID"])


    def GetSpeciesTaxonomyCode(self, species):

        # The taxonomy's own scientific name first: a species' first sighting
        # can carry a subspecies scientific name, which has no species code.
        sciName = self.sciNameByCommonName.get(species)
        if sciName and sciName in self.eBirdCodeDict:
            return self.eBirdCodeDict[sciName]
        return self.GeteBirdCode(species)


    def GetConservationStatus(self, species):
        """(IUCN category code, display name) for a species.
        Species BirdLife does not recognize, and slashes, spuhs and hybrids,
        are Not Available."""

        if self.redListDict is None:
            self._loadRedListData()
        status = self.redListDict.get(self.GetSpeciesTaxonomyCode(species), ("", ""))[0]
        if status not in IUCN_CATEGORIES:
            status = "NA"
        return status, IUCN_CATEGORIES[status]


    def GetBirdsOfTheWorldURL(self, species):

        # Birds of the World pages are keyed by the eBird species code.
        code = self.GetSpeciesTaxonomyCode(species)
        if not code:
            return ""
        return "https://birdsoftheworld.org/bow/species/" + code


    def GetIUCNTaxonID(self, species):

        # BirdLife's SIS ID, which is also IUCN's taxon id.
        if self.redListDict is None:
            self._loadRedListData()
        return self.redListDict.get(self.GetSpeciesTaxonomyCode(species), ("", ""))[1]


    def GeteBirdCode(self, species):

        thisScientificName = self.GetScientificName(species)

        return self.eBirdCodeDict.get(thisScientificName, "")
    

    def GetFamilyName(self, species):
                
        speciesDetails = self.speciesDict[species]
                        
        familyName = speciesDetails[0]["family"]
        
        return(familyName)
    
    
    def GetOrderName(self, species):
        
        speciesDetails = self.speciesDict[species]
                
        orderName = speciesDetails[0]["order"]
        
        return(orderName)   
         
    
    def GetScientificName(self, species):

        speciesDetails = self.speciesDict[species]
        
        scientificName = speciesDetails[0]["scientificName"]
        
        return(scientificName)


    def GetRegionCode(self, longName):
        
        if longName == "All Regions":
            return("All Regions")
        
        else:
            return(self.regionCodeDict[longName])


    def GetRegionName(self, code):
        
        return(self.regionNameDict[code])
            

    def GetCountryCode(self, longName):
        
        if longName == "All Countries":
            return("All Countries")
        
        if self.countryStateCodeFileFound is True:
            for l in self.masterLocationList:
                if "countryName" in l:
                    if l["countryName"] == longName:
                        return(l["countryCode"])
        else:
            return(longName) 
                           
                
    def GetStateCode(self, longName):
        
        if longName == "All States":
            return("All States")
            
        if self.countryStateCodeFileFound is True:
            for l in self.masterLocationList:
                if "stateName" in l:
                    if l["stateName"] == longName:
                        return(l["stateCode"])
        else:
            return(longName)
        

    def GetCountryName(self, shortCode):

        if shortCode == "All Countries":
            return("All Countries")

        if self.countryStateCodeFileFound is True:
            return self._countryLookup.get(shortCode, shortCode)
        else:
            return(shortCode)


    def GetMonthName(self, monthNumberString):
        
        monthName = self.monthNameDict[monthNumberString]
        return(monthName)
        
        
    def GetStateName(self, shortCode):

        if shortCode == "All States":
            return("All States")

        # A location that is a whole country (eBird's "Costa Rica") carries
        # just the country prefix, "CR-", which names no state: blank, rather
        # than showing the bare code wherever a state name is displayed.
        if shortCode.endswith("-"):
            return ""

        if self.countryStateCodeFileFound is True:
            return self._stateLookup.get(shortCode, shortCode)
        else:
            return(shortCode)

        
    def countryHasStates(self, countryCode):
        """True when eBird subdivides this country into states or provinces.

        Read from the shipped country/state code file, so it costs nothing and
        needs no network.  Only the 53 countries the file positively shows as
        undivided answer False; an unrecognised code, or a code file that never
        loaded, answers True.  That is the cautious side: the caller uses this
        to decide whether a whole-country request is reasonable, and a country
        we know nothing about might be a large one.
        """
        return bool(countryCode) and countryCode not in self._countriesWithoutStates


    def GetRegionLine(self, sighting):
        """"County, State, Country" for a sighting, as one readable line.

        Each part is dropped when the sighting has no value for it, which is
        the normal case for the county outside the handful of countries eBird
        divides that far — Costa Rica and Czechia have no counties at all, so
        theirs read "Alajuela, Costa Rica".  State and country are expanded
        from their eBird codes via the lookups rather than the sighting's own
        fields, since those carry "US-CO" and "US".
        """
        parts = [
            sighting.get("county", ""),
            self.GetStateName(sighting.get("state", "")),
            self.GetCountryName(sighting.get("country", "")),
        ]
        return ", ".join(p for p in parts if p)


    def dumpDatabaseToFile(self):
        
        # routine used only in debugging
        f = open("yearbirder_Db_Dump.txt", "w+", encoding="utf-8")
        for s in self.sightingList:
            f.write(str(s))
            f.write("\n")
        f.close()
            

    def setStartupFolder(self, startupFolder):
        self.startupFolder = startupFolder


    def getStartupFolder(self):
        return(self.startupFolder)


    def setPhotoDataFile(self, photoDataFile):
        self.photoDataFile = photoDataFile
        

    def getPhotoDataFile(self):
        return(self.photoDataFile)    


    def addPhotoDataToDb(self, photoData):
        # Append new unique values to the photo-attribute lists.
        # Sorting is intentionally deferred: call refreshPhotoLists() after a
        # batch of addPhotoDataToDb() calls to get sorted lists for display.

        if photoData["camera"] not in self.cameraList:
            if photoData["camera"] != "":
                self.cameraList.append(photoData["camera"])

        if photoData["lens"] not in self.lensList:
            if photoData["lens"] != "":
                self.lensList.append(photoData["lens"])

        if photoData["shutterSpeed"] not in self.shutterSpeedList:
            if photoData["shutterSpeed"] != "":
                self.shutterSpeedList.append(photoData["shutterSpeed"])

        if photoData["aperture"] not in self.apertureList:
            if photoData["aperture"] != "":
                self.apertureList.append(photoData["aperture"])

        if photoData["focalLength"] not in self.focalLengthList:
            if photoData["focalLength"] != "":
                self.focalLengthList.append(photoData["focalLength"])

        if photoData["iso"] not in self.isoList:
            if photoData["iso"] != "":
                self.isoList.append(photoData["iso"])



    def readPreferences(self):

        if sys.platform == "darwin":
            prefs_dir = os.path.expanduser("~/Library/Application Support/Yearbirder")
        elif sys.platform == "win32":
            prefs_dir = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Yearbirder")
        else:
            prefs_dir = os.path.expanduser("~/.yearbirder")
        prefs_path = os.path.join(prefs_dir, "yearbirderPreferences.txt")

        if not os.path.isfile(prefs_path):
            return  # No preferences saved yet

        with open(prefs_path, "r", encoding="utf-8") as settingsFile:
            for line in settingsFile:

                if line.startswith("startupFolder="):
                    value = line[len("startupFolder="):].strip()
                    self.startupFolder = value

                elif line.startswith("photoDataFile="):
                    value = line[len("photoDataFile="):].strip()
                    self.photoDataFile = value
                    self.photoDataFileDefault = value

                elif line.startswith("ebirdApiKey="):
                    self.ebirdApiKey = line[len("ebirdApiKey="):].strip()

                elif line.startswith("myCounty="):
                    self.myCounty = line[len("myCounty="):].strip()

                elif line.startswith("myPatch="):
                    self.myPatch = line[len("myPatch="):].strip()

                elif line.startswith("audioLatencyByDevice="):
                    try:
                        self.audioLatencyByDevice = json.loads(
                            line[len("audioLatencyByDevice="):].strip()) or {}
                    except (ValueError, TypeError):
                        self.audioLatencyByDevice = {}

                elif line.startswith("rigs="):
                    try:
                        loaded = json.loads(line[len("rigs="):].strip()) or []
                        # Same completeness rule the Gear tab enforces, applied
                        # again here: a rig is applied as a pair, so a blank
                        # field would erase a recorder or microphone instead of
                        # setting one.  Guards against a hand-edited or
                        # truncated preferences file.
                        self.rigs = [
                            r for r in loaded
                            if isinstance(r, dict)
                            and (r.get("name") or "").strip()
                            and (r.get("recorder") or "").strip()
                            and (r.get("microphone") or "").strip()
                        ]
                    except (ValueError, TypeError):
                        self.rigs = []

                elif line.startswith("explorerRegion="):
                    try:
                        self.explorerRegion = json.loads(
                            line[len("explorerRegion="):].strip()) or {}
                    except (ValueError, TypeError):
                        self.explorerRegion = {}

                elif line.startswith("showBatchOptions="):
                    self.showBatchOptions = (
                        line[len("showBatchOptions="):].strip() == "True")

                elif line.startswith("pdfFolder="):
                    self.pdfFolder = line[len("pdfFolder="):].strip()

                elif line.startswith("explorerBackDays="):
                    try:
                        self.explorerBackDays = int(
                            line[len("explorerBackDays="):].strip())
                    except (ValueError, TypeError):
                        self.explorerBackDays = 0

                elif line.startswith("unattachedMediaNotice="):
                    self.unattachedMediaNotice = (
                        line[len("unattachedMediaNotice="):].strip())

                elif line.startswith("startupWindows="):
                    # Only known windows, and any missing keep their default,
                    # so a hand-edited file or a later window added to the
                    # list does not break startup.
                    try:
                        loaded = json.loads(line[len("startupWindows="):].strip()) or {}
                    except (ValueError, TypeError):
                        loaded = {}
                    if isinstance(loaded, dict):
                        for key in STARTUP_WINDOW_DEFAULTS:
                            if key in loaded:
                                self.startupWindows[key] = bool(loaded[key])
                
    
    def writePreferences(self):
        if sys.platform == "darwin":
            prefs_dir = os.path.expanduser("~/Library/Application Support/Yearbirder")
        elif sys.platform == "win32":
            prefs_dir = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Yearbirder")
        else:
            prefs_dir = os.path.expanduser("~/.yearbirder")
        os.makedirs(prefs_dir, exist_ok=True)

        prefs_path = os.path.join(prefs_dir, "yearbirderPreferences.txt")

        # Read and write must name the same encoding, or a path containing a
        # non-ASCII character would not round-trip.
        with open(prefs_path, "w", encoding="utf-8") as f:
            f.write("startupFolder=" + self.startupFolder + "\n")
            f.write("photoDataFile=" + self.photoDataFileDefault + "\n")
            f.write("ebirdApiKey=" + self.ebirdApiKey + "\n")
            f.write("myCounty=" + self.myCounty + "\n")
            f.write("myPatch=" + self.myPatch + "\n")
            f.write("audioLatencyByDevice="
                    + json.dumps(self.audioLatencyByDevice) + "\n")
            f.write("rigs=" + json.dumps(self.rigs) + "\n")
            f.write("explorerRegion="
                    + json.dumps(self.explorerRegion) + "\n")
            f.write("explorerBackDays=" + str(self.explorerBackDays) + "\n")
            f.write("pdfFolder=" + self.pdfFolder + "\n")
            f.write("showBatchOptions=" + str(bool(self.showBatchOptions)) + "\n")
            f.write("unattachedMediaNotice=" + self.unattachedMediaNotice + "\n")
            f.write("startupWindows=" + json.dumps(self.startupWindows) + "\n")
        
            
