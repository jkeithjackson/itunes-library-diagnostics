"""Read-only: list the ID3v2 frames in an MP3 file (standard library only)."""
import struct, sys

def frames(path):
    with open(path, "rb") as f:
        head = f.read(10)
        if head[:3] != b"ID3":
            return None, []
        ver = head[3]
        size = sum(b << (7 * (3 - i)) for i, b in enumerate(head[6:10]))  # "syncsafe" 7-bit bytes
        data = f.read(size)
    out, i = [], 0
    while i + 10 <= len(data) and data[i:i+4].strip(b"\0"):
        fid = data[i:i+4].decode("latin-1")
        raw = data[i+4:i+8]
        fsize = (sum(b << (7 * (3 - n)) for n, b in enumerate(raw)) if ver == 4
                 else struct.unpack(">I", raw)[0])
        body = data[i+10:i+10+fsize]
        text = ""
        if fid.startswith("T") or fid == "GRP1":
            enc = {0: "latin-1", 1: "utf-16", 2: "utf-16-be", 3: "utf-8"}.get(body[:1][0] if body else 0, "latin-1")
            text = body[1:].decode(enc, "replace").strip("\0")
        out.append((fid, fsize, text))
        i += 10 + fsize
    return f"2.{ver}", out

if __name__ == "__main__":
    for p in sys.argv[1:]:
        ver, fr = frames(p)
        print(f"== {p.rsplit('/',1)[-1]}  (ID3v{ver})")
        for fid, size, text in fr:
            print(f"   {fid} {size:>8}  {text[:50]}")
