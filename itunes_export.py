"""Export the iTunes library XML to flat CSV files for Power BI (standard library only).

Usage:
    python itunes_export.py
    python itunes_export.py "path\\to\\iTunes Library.xml" "path\\to\\output folder"

Writes (each name gets the run's local time appended, e.g. tracks_20261221180512.csv,
so earlier runs are never overwritten):
    tracks.csv           one row per track, one column per XML field, plus a derived File Path
    playlists.csv        one row per playlist or playlist folder
    playlist_tracks.csv  one row per track-in-playlist, linked by persistent IDs
    fields.csv           every track field found, its type(s), and how many tracks have it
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


def main():
    xml_path = Path(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_XML)
    out_dir = Path(sys.argv[2] if len(sys.argv) > 2 else DEFAULT_OUT)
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
    pl_cols, pl_rows, link_rows = [], [], []
    for p in lib.get("Playlists", []):
        items = p.get("Playlist Items", [])
        row = {k: to_cell(v) for k, v in p.items()
               if k != "Playlist Items" and not isinstance(v, bytes)}
        row["Track Count"] = len(items)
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
    print("\nField fill rates:")
    for r in sorted(field_rows, key=lambda r: -r["Tracks With Value"]):
        print(f"  {r['Percent']:5.1f}%  {r['Field']}  ({r['Type']})")


if __name__ == "__main__":
    main()
