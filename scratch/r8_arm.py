import sys, time, urllib.request
sys.path.insert(0, r"C:\Users\remus\ps2-netemu-disc\scratch")
from peek_parse import peek  # noqa

HOST = "http://192.168.0.169"

def poke(space, addr, val):
    url = "%s/poke.%s?%s=%s" % (HOST, space, addr, val)
    r = urllib.request.urlopen(url, timeout=10)
    code = r.status
    r.read()
    return code

# order: trampoline first, then hook word; record repoint before all (independent LV1)
RECORD = [  # poke.lv1
    ("12b24b", "7073325f6e657465"),
    ("12b253", "6d752e73656c6600"),
]
TRAMP = [  # poke.lv2, 8-byte words
    ("53bd00", "480000057d8802a6"),
    ("53bd08", "3d8cffad398ced58"),
    ("53bd10", "3800000060008204"),
    ("53bd18", "7f9f0000409e0020"),
    ("53bd20", "3800000060008202"),
    ("53bd28", "7c1f03787c0060ac"),
    ("53bd30", "4c00012c7c0067ac"),
    ("53bd38", "4e00012c2fbe0000"),
    ("53bd40", "4baced2000000000"),
]
HOOK = ("aa5c", "485312a4")

print("== 1. record repoint (poke.lv1) ==")
for a, v in RECORD:
    print(" lv1", a, "=", v, "->", poke("lv1", a, v))
    time.sleep(0.2)

print("== 2. trampoline (poke.lv2, before hook) ==")
for a, v in TRAMP:
    print(" lv2", a, "=", v, "->", poke("lv2", a, v))
    time.sleep(0.2)

print("== 3. hook word (poke.lv2) ==")
print(" lv2", HOOK[0], "=", HOOK[1], "->", poke("lv2", HOOK[0], HOOK[1]))
time.sleep(0.3)

print("== 4. readback (lv2) ==")
fail = 0
# hook + trampoline words: peek each word (4 bytes) and compare
exp_words = {0xaa5c: "485312a4"}
for a, v in TRAMP:
    base = int(a, 16)
    exp_words[base] = v[:8]
    exp_words[base + 4] = v[8:]
for a in sorted(exp_words):
    got = peek(a)
    ok = got == exp_words[a]
    fail |= (not ok)
    print(" %06x got=%s exp=%s %s" % (a, got, exp_words[a], "OK" if ok else "MISMATCH"))

print("LV2 READBACK FAIL=%d" % (1 if fail else 0))
sys.exit(1 if fail else 0)
