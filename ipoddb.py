"""Read-only parser for the iPod Classic iTunesDB: one record per track (mhit) with its strings (mhod)."""
import struct
MAC_EPOCH = 2082844800  # seconds between 1904-01-01 and 1970-01-01

def tracks(path):
    data = open(path, "rb").read()
    i = data.find(b"mhit")
    while i != -1:
        hlen, tlen, nmhod = struct.unpack_from("<III", data, i + 4)
        u = lambda off: struct.unpack_from("<I", data, i + off)[0]
        t = {"ipod_id": u(16), "time_modified": u(32), "size": u(36), "length_ms": u(40),
             "time_added": u(104), "dbid": data[i+112:i+120][::-1].hex().upper()}
        j = i + hlen
        for _ in range(nmhod):
            mtype = struct.unpack_from("<I", data, j + 12)[0]
            mtot = struct.unpack_from("<I", data, j + 8)[0]
            if mtype in (1, 2, 3, 4):
                slen = struct.unpack_from("<I", data, j + 28)[0]
                t[{1: "title", 2: "location", 3: "album", 4: "artist"}[mtype]] = \
                    data[j + 40:j + 40 + slen].decode("utf-16-le", "replace")
            j += mtot
        yield t
        i = data.find(b"mhit", i + tlen)
