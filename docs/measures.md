# Power BI measures

Reference set for the library-profile report, written against the three CSV
exports. Each base measure lists the value it should return on the full library,
so a wrong model shows up immediately rather than silently.

Table names assume the default import names: `tracks`, `playlists`,
`playlist_tracks`.

## About the committed CSVs

`itunes_export/` holds the exact data these measures were written against, so
every figure below can be checked rather than taken on trust.

Two differences from what `itunes_export.py` produces on an unmodified library,
both deliberate:

- **Playlist names are generic.** `SmartPlaylist0001`, `Playlist0001`,
  `PlaylistFolder0001`. iTunes' own playlists keep their names. Run the exporter
  with `-showpln` to get real names in your own output.
- **Ten columns are absent** — `Location` and `File Path`, which carry absolute
  paths, and `Kind`, `Size`, `Bit Rate`, `Sample Rate`, `Purchased`,
  `Protected`, `Content Rating` and `Comments`, which describe how files were
  acquired and encoded rather than what is in the library. None is used by any
  measure here.

`fields.csv` reflects the committed columns. Its counts are fill rates from the
source library, so they are unchanged by the column removals.

---

## Building the report

Order matters: each step gets harder to change once the next one depends on it.

1. **Shape the data** — Home → Transform data. Set column types and add
   `Album Key` (next section). These steps are recorded and re-run on every refresh.
2. **Relate the tables** — Model view. Two relationships, both one-to-many from the
   dimension into the bridge: `playlists[Playlist Persistent ID]` →
   `playlist_tracks[Playlist Persistent ID]`, and `tracks[Persistent ID]` →
   `playlist_tracks[Track Persistent ID]`. Power BI usually detects both on import;
   double-click each to confirm cardinality and cross-filter direction.
3. **Write the measures** — Home → New measure, one at a time, checking each against
   the value given with it below.
4. **Build the visuals last**, from measures that already return the right number.

### Write measures; don't drag fields into Values

Dropping `Play Count` onto a visual creates an *implicit* measure — Power BI
aggregates it on the fly. That works, and it is a dead end: an implicit measure
can't be referenced by another measure, can't be formatted centrally, and produces
visual titles like "Sum of Play Count by Genre".

`Skip Rate` is built from `[Total Skips]` and `[Total Plays]`, and can only reach
them if they were written explicitly. Composition is the reason to write them.

The working rule: **dimensions get dragged, measures get written.** `Genre`,
`Album Key` and `Year` belong on a visual's axis or rows. Anything in the Values
well should be a measure.

### Reading DAX references

| Form | Means |
|---|---|
| `[Total Plays]` | square brackets, no table name — a **measure** |
| `tracks[Play Count]` | table prefix — a **column** |

The convention carries real information: it says whether a value is computed per
visual or stored per row.

### Format on the measure, not the visual

With a measure selected, the **Measure tools** ribbon tab sets its format — whole
number with a thousands separator for counts, percentage with one decimal for
rates. Set there, the format follows the measure into every visual that uses it.
Set on a visual, it has to be set again every time.

### Verify before building

Put `[Total Plays]` in a card. It should read 172,626. If it doesn't, `Play Count`
imported as text — fix the type in Power Query before going any further. Every
measure below carries its expected value for the same reason.

## Prerequisite: one Power Query column

`Album Artist` is blank on 9,369 of 18,595 tracks (50.4%), so it cannot identify
an album on its own. Add a custom column in Power Query **before** any of the
album measures below will work:

```
Album Key  =  if [Album Artist] = null or [Album Artist] = ""
              then [Artist]
              else [Album Artist]
```

This belongs in Power Query rather than DAX because it is row shaping, not
aggregation — it should be fixed at import and reused everywhere, not recomputed
per visual.

**Known limitation.** A various-artists compilation with no `Album Artist` will
split into one pseudo-album per contributing artist. The album counts below are
therefore slightly inflated. Fixing it properly means setting `Album Artist` in
iTunes, which is library maintenance rather than a modelling problem.

**Second limitation.** The album measures below exclude podcasts via
`Podcast <> TRUE()`, but media type in this export is spread across several
partly-independent fields — `Track Type` (File 13,917 / URL 4,675 / Remote 3)
and `Podcast` (4,738) — and they do not partition the library cleanly. The
video flags are internally consistent, but the podcast/URL boundary is not
exact, and iTunes' own grouping appears to depend on a preference setting.
Treat the podcast filter as approximate.

---

## Base measures

```dax
Total Tracks = COUNTROWS ( tracks )
```
→ **18,595**

```dax
Total Plays = SUM ( tracks[Play Count] )
```
→ **172,626**

```dax
Total Skips = SUM ( tracks[Skip Count] )
```
→ **6,448**

```dax
Tracks With Artwork =
CALCULATE ( COUNTROWS ( tracks ), tracks[Artwork Count] > 0 )
```
→ **6,901**

```dax
Artwork Coverage = DIVIDE ( [Tracks With Artwork], [Total Tracks] )
```
→ **37.1%** — format as percentage.

---

## Rate measures

```dax
Skip Rate = DIVIDE ( [Total Skips], [Total Plays] + [Total Skips] )
```
→ **3.6%**

**The definition is a choice, and should be stated wherever this appears.** This
treats a play and a skip as mutually exclusive outcomes of starting a track, so
the denominator is every time a track began. The alternative — skips ÷ plays —
answers a different question and gives a different number. Neither is wrong;
leaving the reader to guess which one you used is.

Always `DIVIDE`, never `/`. `DIVIDE` returns blank on a zero denominator;
the operator throws an error that propagates into the visual.

---

## Play state: three states, not two

`Unplayed` and `Play Count` are not complements, and treating them as such
produces a wrong answer. They record different events:

- **`Play Count`** increments on *completion* — a track that was started and
  abandoned never increments it.
- **`Unplayed`** marks *no interaction at all*, not "play count is zero."

So a track that was begun and left unfinished has neither: no play count,
because it never finished, and no `Unplayed` flag, because it was touched. That
is a legitimate third state rather than a defect.

### The evidence

```dax
Never Touched =
COUNTROWS (
    FILTER (
        tracks,
        ISBLANK ( tracks[Play Count] )
            && ISBLANK ( tracks[Play Date UTC] )
            && NOT ( tracks[Skip Count] > 0 )
    )
)
```
→ **4,163**

```dax
Started Not Finished =
COUNTROWS (
    FILTER ( tracks, ISBLANK ( tracks[Play Count] ) && tracks[Skip Count] > 0 )
)
```
→ **104**

```dax
Unexplained No-Play =
COUNTROWS (
    FILTER (
        tracks,
        ISBLANK ( tracks[Play Count] )
            && tracks[Unplayed] <> TRUE ()
            && NOT ( tracks[Skip Count] > 0 )
    )
)
```
→ **322**

Two checks support the three-state reading:

| Cohort | Count | Play Date present | Skip Count > 0 |
|---|---|---|---|
| Flagged `Unplayed` | 3,841 | 0 | 0 |
| No play count, not flagged | 426 | 0 | 104 |

The flag is **never** set on a track showing any evidence of interaction — all
3,841 are clean on both counters. And 104 of the 426 carry a skip count and a
skip date, which is positive evidence they were started and abandoned. For those
104, the absent flag is correct rather than missing.

### What remains open

322 tracks have no play count, no play date, no skip count, and no `Unplayed`
flag — no evidence of interaction, and no flag saying so. Candidate
explanations, none yet tested: abandonment that fell below iTunes' own
skip-counting threshold, tracks added by an import path that does not write the
flag, or residue from a library migration.

### The consequence for analysis

Do not derive "unplayed" from `Play Count` alone. It conflates *never started*
with *started and abandoned*, and those are different behaviours — the second is
arguably the more interesting one, since a track repeatedly begun and dropped
says something a never-touched track does not.

This also constrains any future play logger. iTunes defines a play as a
completion; most streaming services define it as a threshold of elapsed seconds.
A logger built on one definition cannot be compared against history recorded
under the other without saying which is which.

## Album artwork — the tie back to the sync investigation

### For a table visual, let the visual do the grouping

Put `Album Key` and `Album` on the rows of a table visual and drop in
`[Total Tracks]`, `[Tracks With Artwork]` and `[Artwork Coverage]`. No special
DAX is needed — the visual establishes the grouping and the existing measures
evaluate inside it.

Sorting that table by `Artwork Coverage` ascending, filtered to exclude 0% and
100%, lists exactly the albums implicated in the re-copy loop.

**Write grouping DAX only when you need a single number across groups**, as
below. Reaching for `GROUPBY` when a table visual would do is the most common way
to make a beginner model harder than it needs to be.

### The scalar version

```dax
Mixed Artwork Albums =
VAR MusicTracks =
    FILTER (
        ALL ( tracks ),
        tracks[Podcast] <> TRUE () && NOT ISBLANK ( tracks[Album] )
    )
VAR AlbumStats =
    GROUPBY (
        MusicTracks,
        tracks[Album Key],
        tracks[Album],
        "@Tracks",  SUMX ( CURRENTGROUP (), 1 ),
        "@WithArt", SUMX ( CURRENTGROUP (), IF ( tracks[Artwork Count] > 0, 1, 0 ) )
    )
RETURN
    COUNTROWS ( FILTER ( AlbumStats, [@WithArt] > 0 && [@WithArt] < [@Tracks] ) )
```
→ **55**

Swap the final `FILTER` condition for the other two states:

| Condition | Meaning | Expected |
|---|---|---|
| `[@WithArt] = [@Tracks]` | Every track has artwork | **866** |
| `[@WithArt] > 0 && [@WithArt] < [@Tracks]` | Mixed | **55** |
| `[@WithArt] = 0` | No artwork | **1,247** |
| — | Total named non-podcast albums | **2,168** |

`GROUPBY` is used rather than `SUMMARIZE` here deliberately: its
`CURRENTGROUP()` aggregators avoid the context-transition surprises that
`SUMMARIZE` with `CALCULATE` extension columns is known for.

### Cross-check against the device

The investigation counted albums on the iPod, which holds 12,605 of the 18,595
tracks. The library figures should therefore be slightly *higher* than the
device figures, and they are:

| | Device (12,605 tracks) | Library (18,595 tracks) |
|---|---|---|
| Mixed artwork | 51 | 55 |
| All tracks have artwork | 883 | 866 |
| No artwork | 1,224 | 1,247 |

Two independent tools — a Python parse of the device database and a DAX model
over an XML export — agreeing to within a few percent is a reasonable validity
check on both.

---

## Where a calculation should live

| Place | Runs | Use for |
|---|---|---|
| Power Query (M) | At refresh, before load | Removing columns, filtering rows, `Album Key` |
| Calculated column (DAX) | At refresh, stored per row | Only when you must slice or group *by* the result |
| Measure (DAX) | At query time, per visual | Everything aggregated |

Default to a measure. A calculated column occupies memory on all 18,595 rows
whether or not anything uses it; a measure costs nothing until a visual asks for
it. Every measure in this file is a measure for that reason.

---

## Date handling

Time analysis needs a dedicated date table, not the raw datetime columns:

```dax
Dates = CALENDAR ( MIN ( tracks[Date Added] ), TODAY () )
```

Mark it as a date table, then relate it to **one** date column.

`tracks` carries five date columns — `Date Added`, `Play Date UTC`,
`Date Modified`, `Release Date`, `Skip Date` — and only one relationship to
`Dates` can be active at a time. For the others, either activate the
relationship inside a measure:

```dax
Plays by Play Date =
CALCULATE ( [Total Plays], USERELATIONSHIP ( tracks[Play Date UTC], Dates[Date] ) )
```

...or add a second date table for the role. The symptom of getting this wrong is
a chart that reports against the wrong date without erroring, so verify it
against a known value rather than assuming.

Ignore the `Play Date` integer column; it is a legacy epoch value. `Play Date
UTC` is the same information as a parseable timestamp.
