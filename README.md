# iTunes Library Diagnostics

Diagnosing why an iPod re-copied the same files on every sync — a data-quality
investigation over a 12,605-track music library.

## Summary

An iPod Classic re-copied a fixed set of files on every single sync, indefinitely,
despite no change to those files. Two independent causes were identified and
confirmed by controlled intervention:

1. **A metadata field populated on 0.2% of the library** (`Work`) forced every
   affected track to re-copy on every sync, permanently.
2. **Albums with inconsistent artwork** — some tracks carrying embedded cover art,
   others not — caused the tracks *with* art to re-copy.

Clearing the first and correcting the second reduced the re-copy set from
**123 tracks to 78**, with each fix verified independently before the next was applied.

The headline is the first one: a defect present on roughly two tracks in every
thousand produced a systematic, self-perpetuating failure across the entire
sync pipeline.

## Where to look

- **This page** — the investigation itself: what failed, how it was measured,
  what the data showed, and what it does not establish.
- [`docs/decisions/`](docs/decisions/) — **decision records.** A short note for
  each choice that had a real alternative: the context, what was chosen, and
  what it cost. Written at the point the decision was made rather than
  reconstructed afterwards, so they record the reasoning as it actually stood,
  including the conclusions that were later replaced.
- [`docs/measures.md`](docs/measures.md) — the Power BI measure set behind the
  library profile. Each measure carries the value it should return on the full
  library, so the model can be verified rather than trusted.
- [The scripts](#the-scripts) — the instruments, listed below with what each
  one does and what it requires.

## The dataset

| | |
|---|---|
| Library | ~18,600 tracks (music, podcasts, video) |
| Synced subset | 12,605 tracks |
| Fields profiled | 60 |
| Device database | `iPod_Control/iTunes/iTunesDB`, parsed read-only |

Field coverage across the library is uneven, which matters for any analysis built
on it — `Album Artist` is populated on 49.6% of tracks, `Grouping` on 4.3%,
`Work` on 0.2%. A completeness profile was generated before any other work.

## Method

The core measurement problem: **the device records no re-copy timestamp.** File
modification dates on the iPod are inherited from the source file, so they cannot
show when a file was last transferred.

The workaround exploits an implementation detail. Each track on the device is
stored under a randomly generated filename (`F07/ABCD.mp3`). When a file is
re-copied, it is written to a *new* random name. So:

1. Snapshot the device database before a sync.
2. Snapshot it again after.
3. Any track whose stored filename changed was re-copied.

Device records were joined to library records on persistent ID — **12,605 of
12,605 matched**, so the join is total and no track is unaccounted for.

**Validation.** The method was checked against iTunes' own reported "Copying"
totals on four separate syncs (153, 88, 91, 78). All four matched exactly.

**Known confounder.** Editing a track rewrites its file, so the first sync after
any edit legitimately re-copies it. Testing whether a fix worked therefore
requires a *second* sync with no edits in between. Several early readings were
inflated by this before it was accounted for.

Eleven snapshots were taken over four days.

## Finding 1 — the `Work` field

**Observation.** Of the tracks that re-copied between the first two snapshots,
all 30 tracks carrying a `Work` value were present. Of the 12,477 tracks that
did *not* re-copy, none carried `Work`. A perfect split on a field populated on
0.2% of the library.

**Controlled test.** `Work` was cleared on two tracks only. Both re-copied once —
expected, since clearing the field rewrites the file — and then dropped out of
the set on the following sync, while the rest of the group continued to loop.

**Confirmation.** Clearing all remaining `Work` values held across several
subsequent syncs with none returning.

**Mechanism.** `Work` is read from the ID3 frame `TIT1` — the frame iTunes used
for *Grouping* prior to version 12.5, before it moved to `GRP1`. Tracks tagged by
older software therefore surface a `Work` value that was never deliberately set,
and only when iTunes happens to re-read the file's tags.

One consequence worth recording: clearing `Work` removes `TIT1`, after which
`Grouping` for those tracks exists only in the library database and not in the
files themselves. That count rose from 420 to 458 tracks. The database should be
backed up before any such edit.

## Finding 2 — mixed artwork within an album

90 of the 93 remaining tracks sat in albums with *inconsistent* artwork, and
within those albums it was specifically the tracks **carrying** embedded art
that looped.

| Album type | Albums | Albums containing looping tracks | Tracks with art | Looping tracks |
|---|---|---|---|---|
| Mixed artwork | 51 | 27 | 157 | 90 |
| All tracks have art | 883 | 3 | 6,029 | 3 |
| No artwork | 1,224 | 0 | 0 | 0 |

The gradient is the argument. Albums where artwork is uniform — in either
direction — essentially do not loop: 3 looping tracks out of 6,029 where all
tracks have art, and zero out of 1,224 albums with none. Inconsistency within an
album is the predictor, not the presence or absence of artwork itself.

**Why inconsistency arises.** Tracks without embedded art display images from
iTunes' separate artwork store instead. Those stored images are sometimes wrong
(one album displayed a different artist's cover entirely) and sometimes *better*
than the embedded copy (one album's stored image was 97 KB against a washed-out,
misaligned 10 KB embedded version).

**Two albums corrected as controlled tests.** Each was fixed by making artwork
uniform across the album, then verified over two reconnects before the next was
attempted:

| Fix | Looping set after |
|---|---|
| Baseline | 93 |
| Album A — embedded cover applied to all tracks | 88 |
| Album B — stored image applied to all tracks | 78 |

A caveat found in the process: applying artwork at album level *adds* the new
image as a second picture rather than replacing the first, leaving two images of
the same type in each file — a non-standard state. The redundant image has to be
removed explicitly in the same operation.

## What this does not establish

- **Mechanism is inferred, not proven.** The correlation and the interventions are
  solid; *why* these two conditions trigger a re-copy is not directly observable.
  The device database format is undocumented and was read by inspection.
- **Single device, single library.** n = 1 on configuration. Nothing here
  generalises to other iPod models or library sizes without retesting.
- **78 tracks remain unexplained-but-consistent.** They fit the mixed-artwork
  pattern and are expected to resolve the same way, but that is a prediction, not
  a result, until the albums are corrected.
- **One group has a separate, unconfirmed cause.** 29 tracks from a single
  purchased album re-copy only when an undocumented 8-byte value in their device
  record changes. This correlated with a store outage and has not been retested
  since the service recovered.
- **Three albums contradict the pattern** — uniform artwork, yet looping. Not yet
  investigated.

## The scripts

| File | Purpose | Requires |
|---|---|---|
| `ipoddb.py` | Read-only parser for the device track database | stdlib |
| `itunes_export.py` | Library export to CSV, plus the field-completeness profile | stdlib |
| `scan_tit1.py` | `TIT1`/`GRP1` frame scan across MP3 files | stdlib |
| `id3frames.py` | Lists ID3 frames for a single file | stdlib |
| `extract_art.py` | Saves embedded artwork for inspection | stdlib |
| `save_itunes_art.py` | Saves artwork held by iTunes, labelled embedded or stored | pywin32 |
| `com_check_work.py` | Reads `Work` values via the iTunes COM interface | pywin32 |

Five of the seven use the Python standard library only. The two that talk to
iTunes directly need `pywin32` for its COM interface, which is unavoidable —
there is no other way to read what iTunes holds rather than what the files hold.

**Nothing here writes to a music file or to iTunes.** The five scanning scripts
open audio files in read-only mode; the two artwork scripts write only image
files, to a separate folder. Every correction described above was applied by
hand in iTunes after reviewing the evidence. Diagnosis and remediation are
deliberately separated, so a wrong diagnosis cannot damage a library.

Generated outputs are excluded from version control: they contain track titles,
absolute file paths, and play history.

## Running these

Python 3.9 or later, Windows, iTunes desktop installed.

No path to a music library is hardcoded. The two scripts that read the library
XML default to the standard install location and accept an explicit path as the
first argument:

```
python itunes_export.py                                  # default location
python itunes_export.py "D:\Music\iTunes Library.xml" out\
python scan_tit1.py     "D:\Music\iTunes Library.xml"
```

The rest take file paths as arguments, or act on the current iTunes selection.

## Licence and warranty

**No licence is granted.** This repository is published as the record of an
investigation, not as software for reuse. All rights reserved. Terms for reuse
can be granted on request.

**No warranty.** Everything here, scripts and findings alike, is provided as-is
with no guarantee of correctness, completeness or fitness for any purpose, and
no liability for any consequence of its use. It was written against one library
on one configuration; the limits of what it establishes are set out above.

## Status

Complete as an investigation; the remaining album corrections are routine
application of a settled finding. Issues are welcome but may not receive a
response, and pull requests are not being accepted.
