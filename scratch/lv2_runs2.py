import urllib.request, re, time
H = 'http://192.168.0.169'
# candidate kernel/scheduler counters (steady at idle, freeze if LV2 suspended)
CS = [0x640030, 0x6400b0, 0x640130, 0x5592e0, 0x48fbe0]

def q(a):
    try:
        h = urllib.request.urlopen('%s/peek.lv2?%x' % (H, a), timeout=8).read().decode('latin1', 'ignore')
        for ad, dt in re.findall(r'([0-9A-Fa-f]{8,16})\s*:?\s*((?:[0-9A-Fa-f]{2}[ \t]*){16})', re.sub(r'<[^>]+>', ' ', h)):
            if int(ad, 16) & 0xffffff == (a & ~0xf) & 0xffffff:
                bs = dt.split(); s = a & 0xf; return int(''.join(bs[s:s+8]), 16)
    except Exception: pass
    return None
def http():
    try: return urllib.request.urlopen(H + '/', timeout=5).getcode()
    except Exception: return 0
def rd(): return [q(c) for c in CS]

print("idle rate measure (14s wall):", flush=True)
a = rd(); ta = time.time(); time.sleep(14); b = rd(); tb = time.time()
W1 = tb - ta
rate = [((b[i]-a[i])/W1 if a[i] is not None and b[i] is not None else None) for i in range(len(CS))]
for i, c in enumerate(CS): print("  0x%x idle %s->%s rate=%s/s" % (c, a[i], b[i], ("%.2f"%rate[i]) if rate[i] is not None else "?"), flush=True)

print("launch probe session:", flush=True)
c0 = rd(); t0 = time.time()
urllib.request.urlopen(H + '/play.ps3/dev_hdd0/PS2ISO/Buzz!%20The%20Schools%20Quiz%20(Europe).iso', timeout=8).read()
offs = offe = None
for i in range(1, 22):
    time.sleep(6); h = http()
    if h != 200 and offs is None: offs = time.time()
    if h == 200 and offs is not None and i >= 3: offe = time.time(); print("  returned t+%ds" % (i*6), flush=True); break
c1 = rd(); t1 = time.time()
W = t1 - t0; S = (offe - offs) if offs and offe else 0
print("window=%.1fs offline(session)=%.1fs" % (W, S), flush=True)
print("=== per counter: observed vs expected(ran)=rate*W vs expected(susp)=rate*(W-S) ===", flush=True)
for i, c in enumerate(CS):
    if c0[i] is None or c1[i] is None or rate[i] is None: print("  0x%x ?" % c); continue
    obs = c1[i] - c0[i]; er = rate[i]*W; es = rate[i]*(W-S)
    verdict = "SUSPENDED" if (abs(obs-es) < abs(obs-er)) else "RAN"
    print("  0x%x obs=%d ran=%.0f susp=%.0f -> %s" % (c, obs, er, es, verdict), flush=True)
