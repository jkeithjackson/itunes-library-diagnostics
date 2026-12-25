"""Read-only check: does this iTunes build's COM interface expose the Work field?

Run on the PC with iTunes:  python com_check_work.py
Changes nothing in iTunes. Lists every track property COM offers, marks which can be written,
then reads Work-related values from the tracks in the "Worked" smart playlist.
"""
import win32com.client
from win32com.client import gencache

PLAYLIST = "Worked"

# EnsureDispatch builds Python wrappers from iTunes' installed type library (cached in gen_py),
# which is what lets us list properties by name instead of guessing.
itunes = gencache.EnsureDispatch("iTunes.Application")
print(f"iTunes {itunes.Version}")

playlist = itunes.LibrarySource.Playlists.ItemByName(PLAYLIST)
if playlist is None:
    raise SystemExit(f'No playlist named "{PLAYLIST}"')
tracks = playlist.Tracks
print(f'"{PLAYLIST}" has {tracks.Count} tracks\n')

# File-based tracks expose extra properties through the IITFileOrCDTrack interface.
first = win32com.client.CastTo(tracks.Item(1), "IITFileOrCDTrack")
readable = sorted(first._prop_map_get_)
writable = set(first._prop_map_put_)

print(f"{len(readable)} track properties ({len(writable)} writable):")
for name in readable:
    print(f"  {'W' if name in writable else ' '}  {name}")

work_props = [n for n in readable if "work" in n.lower() or "movement" in n.lower()]
print(f"\nWork/movement properties: {work_props or 'NONE - COM does not expose them'}")

if work_props:
    print("\nValues in the playlist:")
    for i in range(1, tracks.Count + 1):
        t = win32com.client.CastTo(tracks.Item(i), "IITFileOrCDTrack")
        values = ", ".join(f"{p}={getattr(t, p)!r}" for p in work_props)
        print(f"  {t.Artist} - {t.Name}: {values}")
