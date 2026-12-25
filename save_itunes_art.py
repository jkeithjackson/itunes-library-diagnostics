"""Save the artwork iTunes itself holds for the selected track(s) — including images that
live only in iTunes' artwork store, not inside the file.

Usage (on the PC):
    1. In iTunes, select one or more tracks.
    2. python save_itunes_art.py

Each image is saved to the artwork_extracts folder next to this script, named
"<Artist> - <Album> - <Track> [embedded|stored] <n>.<ext>". Nothing in iTunes or the
music files is changed; the only files written are those images.

"stored" means iTunes reports the image as downloaded artwork (kept in its Album Artwork
folder rather than in the file). If your iTunes doesn't report that flag, the label is "unknown".
"""
import re
from pathlib import Path

from win32com.client import gencache

OUT_DIR = Path(__file__).resolve().parent / "artwork_extracts"
EXT = {1: ".jpg", 2: ".png", 3: ".bmp"}  # iTunes' ITArtworkFormat values; 0 = unknown


def safe(name):
    """Replace characters Windows doesn't allow in file names."""
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip(" .") or "untitled"


def main():
    itunes = gencache.EnsureDispatch("iTunes.Application")
    selection = itunes.SelectedTracks
    if selection is None or selection.Count == 0:
        raise SystemExit("Select one or more tracks in iTunes first.")
    OUT_DIR.mkdir(exist_ok=True)

    for i in range(1, selection.Count + 1):
        track = selection.Item(i)
        label = f"{track.Artist} - {track.Album} - {track.Name}"
        art = track.Artwork
        if art.Count == 0:
            print(f"no artwork: {label}")
            continue
        for n in range(1, art.Count + 1):
            a = art.Item(n)
            downloaded = getattr(a, "IsDownloadedArtwork", None)
            source = {True: "stored", False: "embedded"}.get(downloaded, "unknown")
            out = OUT_DIR / f"{safe(label)} [{source}] {n}{EXT.get(a.Format, '.img')}"
            a.SaveArtworkToFile(str(out))
            print(f"saved [{source}] {out.name}  ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
