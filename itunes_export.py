"""Export the iTunes library XML to flat CSV files for Power BI (standard library only).

Usage:
    python itunes_export.py
    python itunes_export.py "path\\to\\iTunes Library.xml" "path\\to\\output folder"
    python itunes_export.py -showpln          # keep real playlist names

Playlist names are personal, so by default they are replaced in the output with
generic labels: SmartPlaylist0001, Playlist0001, PlaylistFolder0001. iTunes' own
playlists (Library, Music, Podcasts, Genius, Purchased and so on) keep their
names, since those reveal nothing and renaming them would destroy meaning.
Pass -showpln to export the real names instead.

Writes (each name gets the run's local time appended, e.g. tracks_20261221180512.csv,
so earlier runs are never overwritten):
    tracks.csv           one row per track, one column per XML field, plus a derived File Path
    playlists.csv        one row per playlist or playlist folder
    playlist_tracks.csv  one row per track-in-playlist, linked by persistent IDs
    fields.csv           every track field found, its type(s), and how many tracks have it
    plnkeys.csv          label -> real playlist name (omitted when -showpln is used)

plnkeys.csv is the key that reverses the substitution. Keep it out of anywhere
the other CSVs might be shared; on its own it re-identifies every playlist.
"""
import csv
import plistlib
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

# iTunes 12 writes "iTunes Library.xml"; "iTunes Music Library.xml" is the older name and may be stale
# Default install location. Pass a path as the first argument if your library is elsewhere.
DEFAULT_XML = Path.home() / "Music" / "iTunes" / "iTunes Library.xml"
DEFAULT_OUT = "itunes_export"


def to_cell(value):
    """Convert one plist value into CSV text. Dates stay in UTC, as iTunes stores them."""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%dT%H:%M:%S")
    if isinstance(value, bytes):
        return ""  # binary blobs aren't useful in a CSV
    return value


def location_to_path(url):
    """'file://localhost/X:/Music/Some%20Album/01.mp3' -> 'X:\\Music\\Some Album\\01.mp3'"""
    prefix = "file://localhost/"
    if not url or not url.startswith(prefix):
        return ""
    return unquote(url[len(prefix):]).replace("/", "\\")


def write_csv(path, columns, rows):
    # utf-8-sig adds a byte-order mark so Power BI and Excel read accented titles correctly
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def playlist_kind(p):
    """Which generic label a playlist gets, or None if it is one of iTunes' own.

    Smart playlists are identified by the presence of "Smart Info" - iTunes stores
    each playlist's criteria there as a binary blob, and only smart playlists have it.
    """
    if p.get("Master") or "Distinguished Kind" in p:
        return None                      # Library, Music, Podcasts, Genius, Purchased...
    if p.get("Folder"):
        return "PlaylistFolder"
    if "Smart Info" in p:
        return "SmartPlaylist"
    return "Playlist"


def main():
    # Flags may appear in any position; everything else is positional.
    flags = {a.lower() for a in sys.argv[1:] if a.startswith("-")}
    positional = [a for a in sys.argv[1:] if not a.startswith("-")]
    showpln = "-showpln" in flags

    xml_path = Path(positional[0] if len(positional) > 0 else DEFAULT_XML)
    out_dir = Path(positional[1] if len(positional) > 1 else DEFAULT_OUT)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")  # local time, 24-hour
    out = lambda name: out_dir / f"{name}_{stamp}.csv"

    print(f"Reading {xml_path} ...")
    with open(xml_path, "rb") as f:
        lib = plistlib.load(f)
    print(f"Library music folder: {location_to_path(lib.get('Music Folder', ''))}")

    tracks = list(lib.get("Tracks", {}).values())

    # --- Survey: which fields appear, with what types, on how many tracks ---
    order, types, filled = [], {}, Counter()
    for t in tracks:
        for key, value in t.items():
            if key not in types:
                types[key] = set()
                order.append(key)  # first-seen order keeps related fields together
            types[key].add(type(value).__name__)
            filled[key] += 1

    # iTunes writes true/false flags only when true; make "false" explicit for analysis
    bool_fields = [k for k in order if types[k] == {"bool"}]

    # --- tracks.csv ---
    track_rows = []
    for t in tracks:
        row = {k: to_cell(v) for k, v in t.items()}
        for k in bool_fields:
            row.setdefault(k, False)
        row["File Path"] = location_to_path(t.get("Location", ""))
        track_rows.append(row)
    write_csv(out("tracks"), order + ["File Path"], track_rows)

    # --- playlists.csv and playlist_tracks.csv ---
    # Track IDs in the XML can change between exports; persistent IDs don't, so links use those.
    pid_by_track_id = {t.get("Track ID"): t.get("Persistent ID", "") for t in tracks}
    pl_cols, pl_rows, link_rows, key_rows = [], [], [], []
    label_counts = Counter()
    for p in lib.get("Playlists", []):
        items = p.get("Playlist Items", [])
        row = {k: to_cell(v) for k, v in p.items()
               if k != "Playlist Items" and not isinstance(v, bytes)}
        row["Track Count"] = len(items)
        if not showpln:
            kind = playlist_kind(p)
            if kind:                      # None means an iTunes playlist: leave its name alone
                label_counts[kind] += 1
                label = f"{kind}{label_counts[kind]:04d}"
                key_rows.append({"PLNID": label,
                                 "OriginalPLN": row.get("Name", ""),
                                 "Playlist Persistent ID": p.get("Playlist Persistent ID", "")})
                row["Name"] = label
        for k in row:
            if k not in pl_cols:
                pl_cols.append(k)
        pl_rows.append(row)
        for position, item in enumerate(items, start=1):
            link_rows.append({
                "Playlist Persistent ID": p.get("Playlist Persistent ID", ""),
                "Position": position,
                "Track Persistent ID": pid_by_track_id.get(item.get("Track ID"), ""),
            })
    write_csv(out("playlists"), pl_cols, pl_rows)
    write_csv(out("playlist_tracks"),
              ["Playlist Persistent ID", "Position", "Track Persistent ID"], link_rows)
    if not showpln:
        write_csv(out("plnkeys"),
                  ["PLNID", "OriginalPLN", "Playlist Persistent ID"], key_rows)

    # --- fields.csv: the start of the field catalog ---
    n = len(tracks) or 1
    field_rows = [{
        "Field": k,
        "Type": "/".join(sorted(types[k])),
        "Tracks With Value": filled[k],  # for true/false fields, this counts "true"
        "Percent": round(100 * filled[k] / n, 1),
    } for k in order]
    write_csv(out("fields"), ["Field", "Type", "Tracks With Value", "Percent"], field_rows)

    print(f"Wrote {len(track_rows)} tracks, {len(pl_rows)} playlists, "
          f"{len(link_rows)} playlist entries, {len(field_rows)} fields to {out_dir.resolve()}")
    if showpln:
        print("-showpln: real playlist names exported.")
    else:
        print(f"Renamed {len(key_rows)} user playlists; {len(pl_rows) - len(key_rows)} iTunes "
              f"playlists kept their names.")
        print(f"  {out('plnkeys').name} reverses this. Do not share it with the other CSVs.")
    print("\nField fill rates:")
    for r in sorted(field_rows, key=lambda r: -r["Tracks With Value"]):
        print(f"  {r['Percent']:5.1f}%  {r['Field']}  ({r['Type']})")


if __name__ == "__main__":
    main()
