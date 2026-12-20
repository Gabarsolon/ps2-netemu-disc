import sys, time, urllib.request
sys.path.insert(0, r"C:\Users\remus\ps2-netemu-disc\scratch")
from peek_parse import peek  # noqa

HOST = "http://192.168.0.169"

def poke(space, addr, val):
    urllib.request.urlopen("%s/poke.%s?%s=%s" % (HOST, space, addr, val), timeout=10).read()

TRAMP = 0x53bd00
WORDS = [
    (0x53bd00, "48000005"), (0x53bd04, "7d8802a6"), (0x53bd08, "398c00fc"),
    (0x53bd0c, "e81b0000"), (0x53bd10, "f80c0000"), (0x53bd14, "fbcc0008"),
    (0x53bd18, "881b0002"), (0x53bd1c, "2c000004"), (0x53bd20, "4082000c"),
    (0x53bd24, "38000002"), (0x53bd28, "981b0002"), (0x53bd2c, "7fc6f378"),
    (0x53bd30, "4bacedac"),
]
HOOK = ("aad8", "48531228")
RECORD = [("12b24b", "7073325f6e657465"), ("12b253", "6d752e73656c6600")]

mode = sys.argv[1] if len(sys.argv) > 1 else "arm"

if mode == "preflight":
    exp = {0xaad8: "7fc6f378", 0xaadc: "7fa3eb78"}
    for off in range(0, 0x34, 4):
        exp[TRAMP+off] = "00000000"
    exp[0x53be00] = "00000000"; exp[0x53be08] = "00000000"
    fail = 0
    for a in sorted(exp):
        g = peek(a); ok = g == exp[a]; fail |= (not ok)
        print("%06x got=%s exp=%s %s" % (a, g, exp[a], "OK" if ok else "MISMATCH"))
    print("PREFLIGHT FAIL=%d" % (1 if fail else 0)); sys.exit(1 if fail else 0)

if mode == "arm":
    for a, v in WORDS:
        poke("lv2", "%x" % a, v); time.sleep(0.15)
    poke("lv2", HOOK[0], HOOK[1]); time.sleep(0.2)
    for a, v in RECORD:
        poke("lv1", a, v); time.sleep(0.15)
    # readback
    fail = 0
    for a, v in WORDS:
        g = peek(a); ok = g == v; fail |= (not ok)
        print("%06x got=%s exp=%s %s" % (a, g, v, "OK" if ok else "X"))
    g = peek(0xaad8); ok = g == HOOK[1]; fail |= (not ok)
    print("aad8   got=%s exp=%s %s" % (g, HOOK[1], "OK" if ok else "X"))
    print("ARM FAIL=%d" % (1 if fail else 0)); sys.exit(1 if fail else 0)

if mode == "read":
    print("scratch block[0..7] (53be00):", peek(0x53be00), peek(0x53be04))
    print("scratch size     (53be08):", peek(0x53be08), peek(0x53be0c))
    sys.exit(0)

if mode == "revert":
    poke("lv2", "aad8", "7fc6f378")
    for a, _ in WORDS:
        poke("lv2", "%x" % a, "00000000")
    poke("lv1", "12b24b", "7073325f736f6674")
    poke("lv1", "12b253", "656d752e73656c66")
    print("reverted")
    sys.exit(0)
