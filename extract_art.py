"""Save the artwork embedded in MP3 files as image files (read-only on the MP3s; standard library only).

Usage:
    python extract_art.py "X:\\Music\\Some Artist\\Some Album\\01 Track.mp3" [more.mp3 ...]

Images go to an artwork_extracts folder next to this script, named after the source file
(e.g. "01 Track.jpg"; a second picture in the same file gets "_2", and so on).
Use the saved image with Get Info > Artwork > Add Artwork.

SCOPE: MP3 (ID3v2 APIC frames) only. M4A stores artwork in a "covr" atom, not handled here.
"""
import sys
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent / "artwork_extracts"
EXT = {"image/jpeg": ".jpg", "image/jpg": ".jpg", "image/png": ".png"}


def syncsafe(b):
    n = 0
    for byte in b:
        n = (n << 7) | (byte & 0x7F)
    return n


def pictures(path):
    """Yield (mime, picture_type, image_bytes) for each embedded picture."""
    with open(path, "rb") as f:
        head = f.read(10)
        if head[:3] != b"ID3":
            return
        major = head[3]
        tag = f.read(syncsafe(head[6:10]))
    id_len, hdr_len = (3, 6) if major == 2 else (4, 10)
    pos = 0
    while pos + hdr_len <= len(tag):
        fid = tag[pos:pos + id_len]
        if not fid.strip(b"\0") or not fid.isalnum():
            break
        raw = tag[pos + id_len:pos + id_len + (3 if major == 2 else 4)]
        size = syncsafe(raw) if major == 4 else int.from_bytes(raw, "big")
        body = tag[pos + hdr_len:pos + hdr_len + size]
        pos += hdr_len + size
        if fid not in (b"APIC", b"PIC"):
            continue
        enc = body[0]
        if fid == b"PIC":                      # ID3v2.2: 3-letter format code instead of a MIME type
            mime = {b"JPG": "image/jpeg", b"PNG": "image/png"}.get(body[1:4].upper(), "image/jpeg")
            i = 4
        else:
            i = body.index(b"\0", 1)
            mime = body[1:i].decode("latin-1").lower()
            i += 1
        ptype = body[i]
        i += 1
        # Skip the description text, whose terminator depends on the text encoding.
        if enc in (1, 2):
            while body[i:i + 2] != b"\0\0":
                i += 2
            i += 2
        else:
            i = body.index(b"\0", i) + 1
        yield mime, ptype, body[i:]


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    OUT_DIR.mkdir(exist_ok=True)
    for arg in sys.argv[1:]:
        src = Path(arg)
        found = list(pictures(src))
        if not found:
            print(f"no embedded artwork: {src.name}")
        for n, (mime, ptype, img) in enumerate(found, 1):
            out = OUT_DIR / f"{src.stem}{'' if n == 1 else f'_{n}'}{EXT.get(mime, '.img')}"
            out.write_bytes(img)
            print(f"saved {out}  ({mime}, picture type {ptype}, {len(img) // 1024} KB)")


if __name__ == "__main__":
    main()
