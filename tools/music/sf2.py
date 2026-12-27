"""Samples out of a SoundFont 2 file: sf2.py FILE [words] lists; pick(FILE, name part) -> samples"""
import struct, sys, numpy as np
def chunks(b, a, z):
    while a < z - 8: k = b[a:a + 4]; n = struct.unpack("<I", b[a + 4:a + 8])[0]; yield k, a + 8, n; a += 8 + n + (n & 1)
def load(path):
    b = memoryview(open(path, "rb").read()); smpl = None; hdr = None; ph = None
    for k, a, n in chunks(b, 12, len(b)):
        if bytes(k) == b"LIST":
            for k2, a2, n2 in chunks(b, a + 4, a + n):
                if bytes(k2) == b"smpl": smpl = np.frombuffer(b[a2:a2 + n2], "<i2")
                if bytes(k2) == b"shdr": hdr = [struct.unpack("<20sIIIIIBbHH", b[a2 + 46 * i:a2 + 46 * i + 46]) for i in range(n2 // 46)]
                if bytes(k2) == b"phdr": ph = [struct.unpack("<20sHHHIII", b[a2 + 38 * i:a2 + 38 * i + 38]) for i in range(n2 // 38)]
    return smpl, hdr, ph
if __name__ == "__main__":
    s, h, p = load(sys.argv[1]); w = [x.lower() for x in sys.argv[2:]]
    for x in p:
        n = x[0].split(b"\0")[0].decode("latin1")
        if any(a in n.lower() for a in w): print("preset", n, x[1], x[2])
    for x in h:
        n = x[0].split(b"\0")[0].decode("latin1")
        if any(a in n.lower() for a in w): print("sample", n, "len %.2f s" % ((x[2] - x[1]) / x[5]), "loop %.3f-%.3f" % ((x[3] - x[1]) / x[5], (x[4] - x[1]) / x[5]), "rate", x[5], "key", x[6], x[7], "type", x[9])
