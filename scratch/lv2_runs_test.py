import urllib.request, re, time, sys
H = 'http://192.168.0.169'
TB = 0x553c40
TICKS = [0x5592e0, 0x48fbe0, 0x640030, 0x48fbd0]

def q(a):
    h = urllib.request.urlopen('%s/peek.lv2?%x' % (H, a), timeout=8).read().decode('latin1', 'ignore')
    for ad, dt in re.findall(r'([0-9A-Fa-f]{8,16})\s*:?\s*((?:[0-9A-Fa-f]{2}[ \t]*){16})', re.sub(r'<[^>]+>', ' ', h)):
        if int(ad, 16) & 0xffffff == (a & ~0xf) & 0xffffff:
            bs = dt.split(); s = a & 0xf
            return int(''.join(bs[s:s+8]), 16)
    return None

def http():
    try: return urllib.request.urlopen(H + '/', timeout=5).getcode()
    except Exception: return 0

def snap():
    return q(TB), [q(t) for t in TICKS]

print("=== idle rate (10s) ===")
tb0, c0 = snap(); time.sleep(10); tb1, c1 = snap()
dtb = tb1 - tb0
ridle = [(c1[i]-c0[i])/dtb for i in range(len(TICKS))]
print("dTB=%d (%.1fs)  idle ratios:" % (dtb, dtb/79800000), ["%.4g"%r for r in ridle])

print("=== launch session ===")
tb_c, c_c = snap()
urllib.request.urlopen(H + '/play.ps3/dev_hdd0/PS2ISO/Buzz!%20The%20Schools%20Quiz%20(Europe).iso', timeout=8).read()
off_start = off_end = None
for i in range(1, 22):
    time.sleep(6); h = http()
    if h != 200 and off_start is None: off_start = time.time()
    if h == 200 and off_start is not None and off_end is None and i >= 3: off_end = time.time(); print("returned t+%ds" % (i*6)); break
tb_d, c_d = snap()
dtb2 = tb_d - tb_c
rsess = [(c_d[i]-c_c[i])/dtb2 for i in range(len(TICKS))]
print("dTB=%d (%.1fs real)  session-window ratios:" % (dtb2, dtb2/79800000), ["%.4g"%r for r in rsess])
print("offline ~%.0fs" % ((off_end-off_start) if off_start and off_end else -1))
print("=== VERDICT per tick counter (ratio drop => LV2 suspended during session) ===")
for i, t in enumerate(TICKS):
    drop = 1 - (rsess[i]/ridle[i]) if ridle[i] else 0
    print("  0x%x: idle=%.4g session=%.4g  drop=%.0f%% -> %s" %
          (t, ridle[i], rsess[i], drop*100, "SUSPENDED" if drop > 0.3 else "RAN"))
