"""Read-only scan: which MP3s carry the old Grouping tag that iTunes 12.5+ reads as Work?

Usage (on the PC):
    python scan_tit1.py                          # uses the default iTunes library location
    python scan_tit1.py "path\\to\\iTunes Library.xml" out.csv

The default report name gets the run's local time appended (tit1_scan_20261221180512.csv).
An output path given on the command line is used exactly as typed.

For every MP3 in the library it reads only the tag frames' headers, plus the bodies of the
two frames we care about. Artwork and audio are skipped, so each file costs a few KB of reading.
Nothing is written except the CSV report.

SCOPE: MP3 (ID3v2) only. M4A, WAV and AIFF tracks are skipped, not checked. Before reusing this
for general metadata extraction, add readers for those formats (M4A uses MP4 atoms such as
©grp and ©wrk, not ID3 frames).

ID3 frame names:
    TIT1 (TT1 in old ID3v2.2 tags) = "content group". iTunes < 12.5 stored Grouping here;
                                     iTunes 12.5+ reads it as Work.
    GRP1 (GP1 in ID3v2.2)          = where iTunes 12.5+ stores Grouping.
"""
import csv
import plistlib
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

# Default install location. Pass a path as the first argument if your library is elsewhere.
DEFAULT_XML = Path.home() / "Music" / "iTunes" / "iTunes Library.xml"
DEFAULT_OUT = "tit1_scan_{stamp}.csv"
WORK_FRAMES = {"TIT1", "TT1"}
GROUPING_FRAMES = {"GRP1", "GP1"}
ENCODINGS = {0: "latin-1", 1: "utf-16", 2: "utf-16-be", 3: "utf-8"}


def syncsafe(b):
    """ID3 stores some sizes in 'syncsafe' form: 7 usable bits per byte."""
    n = 0
    for byte in b:
        n = (n << 7) | (byte & 0x7F)
    return n


def read_frames(path, wanted):
    """Return (id3_version, {frame_id: text}) for the wanted frames. Seeks past everything else."""
    found = {}
    with open(path, "rb") as f:
        head = f.read(10)
        if len(head) < 10 or head[:3] != b"ID3":
            return "none", found
        major, flags = head[3], head[5]
        end = 10 + syncsafe(head[6:10])
        pos = 10
        if flags & 0x40 and major in (3, 4):  # optional extended header: skip it
            f.seek(pos)
            ext = f.read(4)
            pos += (syncsafe(ext) if major == 4 else int.from_bytes(ext, "big") + 4)
        id_len, hdr_len = (3, 6) if major == 2 else (4, 10)
        while pos + hdr_len <= end:
            f.seek(pos)
            hdr = f.read(hdr_len)
            fid = hdr[:id_len]
            if not fid.strip(b"\0") or not fid.isalnum():
                break  # reached padding (or a damaged tag)
            raw = hdr[id_len:id_len + (3 if major == 2 else 4)]
            size = syncsafe(raw) if major == 4 else int.from_bytes(raw, "big")
            name = fid.decode("latin-1")
            if name in wanted:
                body = f.read(size)
                enc = ENCODINGS.get(body[0], "latin-1") if body else "latin-1"
                found[name] = body[1:].decode(enc, "replace").replace("\0", " ").strip()
            pos += hdr_len + size
    return f"2.{major}", found


def location_to_path(url):
    """iTunes 'file://localhost/X:/a%20b.mp3' -> Path('X:/a b.mp3'). Windows accepts forward slashes."""
    p = unquote(url.removeprefix("file://localhost/"))
    return Path(p if re.match(r"^[A-Za-z]:", p) else "/" + p)


def classify(db_work, db_grouping, file_work, file_grouping):
    if db_work:
        return "active Work"            # in the re-sync loop now
    if file_work:
        return "latent Work"            # iTunes may surface it as Work on its next tag re-read
    if db_grouping and not file_grouping:
        return "Grouping only in .itl"  # not stored in the file at all
    return "ok"


def main():
    xml_path = Path(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_XML)
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")  # local time, 24-hour
    out_path = Path(sys.argv[2] if len(sys.argv) > 2 else DEFAULT_OUT.format(stamp=stamp))
    with open(xml_path, "rb") as f:
        lib = plistlib.load(f)

    mp3s = [t for t in lib["Tracks"].values()
            if t.get("Track Type") == "File" and t.get("Location", "").lower().endswith(".mp3")]
    print(f"Scanning {len(mp3s)} MP3s listed in {xml_path} ...")

    rows, tally = [], Counter()
    for n, t in enumerate(mp3s, 1):
        path = location_to_path(t["Location"])
        try:
            version, fr = read_frames(path, WORK_FRAMES | GROUPING_FRAMES)
            error = ""
        except OSError as e:
            version, fr, error = "", {}, f"{type(e).__name__}: {e}"
        file_work = next((fr[k] for k in WORK_FRAMES if k in fr), "")
        file_grouping = next((fr[k] for k in GROUPING_FRAMES if k in fr), "")
        status = "unreadable" if error else classify(t.get("Work", ""), t.get("Grouping", ""),
                                                     file_work, file_grouping)
        tally[status] += 1
        rows.append({
            "Status": status,
            "Persistent ID": t.get("Persistent ID", ""),
            "Artist": t.get("Artist", ""), "Album": t.get("Album", ""), "Name": t.get("Name", ""),
            "DB Work": t.get("Work", ""), "DB Grouping": t.get("Grouping", ""),
            "File TIT1": file_work, "File GRP1": file_grouping,
            "Grouping Matches TIT1": (t.get("Grouping", "") == file_work) if file_work else "",
            "ID3 Version": version, "File Path": str(path), "Error": error,
        })
        if n % 2000 == 0:
            print(f"  {n} done")

    rows.sort(key=lambda r: (r["Status"] == "ok", r["Status"], r["Artist"], r["Album"]))
    with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    print(f"\nWrote {out_path.resolve()}")
    for status, count in tally.most_common():
        print(f"  {count:6}  {status}")


if __name__ == "__main__":
    main()
