# 0001 - Derive play state from three fields, not the Unplayed flag

Date: 2026-12-23
Status: accepted

## Context

An initial pass treated `Play Count` and `Unplayed` as complements and read the
disagreement between them as a defect in the flag.

The counts:

| Cohort | Count | Play Date present | Skip Count > 0 |
|---|---|---|---|
| Flagged `Unplayed` | 3,841 | 0 | 0 |
| No play count, not flagged | 426 | 0 | 104 |
| Has a play count | 14,328 | — | — |

When Claude inferred the conflict, I suspected that the discrepancy was rooted in the particularities of how iTunes uses `Play Count` to display the number of times a track has been played by incrementing the value if and ONLY if the end of the track is played. However, I had never seen `Unplayed` among the user-facing properties in the iTunes application; I looked up its purpose.

By definition, as one would expect, `Unplayed` refers to whether a track has ever been played. By internal operation, iTunes uses the field to resume play from where it left off, across synced devices and application restarts, but it ignores this feature for music tracks. Taking media type into account, remeasurement largely supported this correlation, but shone a light on other newly discovered inconsistencies for which I already had some additional context.

I had recently noticed:
-- Unexpected behaviors in Smart Playlists when trying to build rules with the Media Kind property
-- Separate iTunes subfolders titled after the different Media Kinds in the file system alongside the Artist subfolders
-- A setting in the application that determines the extent that media type affects the file organization.


## Decision

Play state is derived from `Play Count`, `Play Date UTC` and `Skip Count`
together. `Unplayed` is not used as the definition of an unplayed track.

Three states, implemented as measures in `../measures.md`:

| State | Definition | Count |
|---|---|---|
| Never touched | no play count, no play date, no skips | 4,163 |
| Started, not finished | no play count, skip count > 0 | 104 |
| Completed at least once | play count present | 14,328 |

## Consequences

As it concerns accurate reporting, any measurement of iTunes play counts requires additional considerations that may or may not be satisfied by querying additional fields from its native architecture. The only viable improvements must be implemented by externally processing the PLAY and STOP events concurrently with the application.

**Left open:** 322 tracks have no play count, no play date, no skip count and no
flag — no evidence of interaction and no flag recording that. Untested
candidates: abandonment below iTunes' skip-counting threshold, an import path
that does not write the flag, migration residue.

The true nature of these discrepancies and an appropriate remedy will likely emerge through further development of the toolset which has thus far simplified both detection and correction. Their operational impact is minor enough to leave as fodder for later testing.

**Bearing on the play logger:** iTunes defines a play as a completion; most
streaming services define it as a threshold of elapsed seconds.

Currently, my strategy is to include a configurable threshold in the logger that defaults to the same 100% that iTunes uses. The biggest challenge I foresee is working out how to SAFELY enforce a consensus between iTunes and the logger play counts according to the customizable preference. I'll need to confirm the true limitations of the event data that COM exposes before settling on where the wall is.
