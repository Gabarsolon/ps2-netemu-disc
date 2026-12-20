import sys, re, urllib.request

HOST = "http://192.168.0.169"

def peek(addr):
    # addr: int. returns 4-byte big-endian word at addr as 8-hex lowercase
    url = "%s/peek.lv2?%x" % (HOST, addr)
    html = urllib.request.urlopen(url, timeout=10).read().decode("latin1")
    rowaddr = addr & ~0xF
    off = addr & 0xF
    # rows look like: 0053BD00  00 00 00 00 ...
    want = "%08X" % rowaddr
    for line in re.split(r"<br>|\n", html):
        line = line.strip()
        m = re.search(r"([0-9A-Fa-f]{8})\s+((?:[0-9A-Fa-f]{2}\s+){16})", line)
        if not m:
            continue
        if m.group(1).upper() != want:
            continue
        bts = m.group(2).split()
        w = "".join(bts[off:off+4]).lower()
        return w
    raise RuntimeError("row %s not found for addr %x" % (want, addr))

if __name__ == "__main__":
    checks = {
        0xaa5c: "2fbe0000", 0xaa28: "60008202", 0xaa38: "60008204",
        0xaa60: "eba28290", 0xaa6c: "7fa3eb78", 0xaad8: "7fc6f378",
    }
    slots = [0x53bd00, 0x53bd04, 0x53bd08, 0x53bd0c, 0x53bd10, 0x53bd14,
             0x53bd18, 0x53bd1c, 0x53bd20, 0x53bd24, 0x53bd28, 0x53bd2c,
             0x53bd30, 0x53bd34, 0x53bd38, 0x53bd3c, 0x53bd40]
    fail = 0
    print("== anchors ==")
    for a, exp in checks.items():
        got = peek(a)
        ok = got == exp
        fail |= (not ok)
        print("%06x got=%s exp=%s %s" % (a, got, exp, "OK" if ok else "MISMATCH"))
    print("== trampoline slots (expect 00000000) ==")
    for a in slots:
        got = peek(a)
        ok = got == "00000000"
        fail |= (not ok)
        print("%06x %s %s" % (a, got, "free" if ok else "USED"))
    print("FAIL=%d" % (1 if fail else 0))
    sys.exit(1 if fail else 0)
