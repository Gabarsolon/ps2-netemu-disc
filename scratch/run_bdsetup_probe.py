"""One-shot console experiment: sysmgr_ss bd-drive-setup pokes + region-0 read probe.

Phases (restore always runs in finally):
  1. XMB liveness (HTTP 200).
  2. Peek+verify the target stubs are stock.
  3. Install firmware_probe1 self (audited build a61b927e).
  4. FTP-reset /dev_hdd0/tmp/netemu_log.bin to 64 KiB zeros.
  5. Poke the bd-setup stub(s) to branch into T3 real impl; peek-verify.
  6. webMAN play carrier ISO (probe auto-returns, reads physical-disc region-0).
  7. Poll HTTP: offline (PS2 mode) then back (probe returned). Hang -> HUNG marker.
  8. FTP-pull snapshot, decode.
  finally: poke stubs back to stock, restore stock netemu self.

Usage: python -I scratch/run_bdsetup_probe.py [--four]
  default = 2 pokes (bd-setup A/B only); --four = all 4 (adds power on/off).
"""
import sys, os, io, time, ftplib, subprocess, urllib.request
sys.path.insert(0, r'C:\Users\remus\ps2-netemu-disc\tools')
from dump_lv1_window import peek_lv1, parse_view

HOST = "192.168.0.169"
ROOT = r'C:\Users\remus\ps2-netemu-disc'
PROBE = os.path.join(ROOT, 'local_only', 'firmware_probe1', 'ps2_netemu_firmware_probe1.self')
STOCK = os.path.join(ROOT, 'local_only', 'stock_ps2_netemu.self')
ISO = "Buzz! The Schools Quiz (Europe).iso"
OUT = os.path.join(ROOT, 'local_only', 'snap_bdsetup.bin')

# stub phys -> (branch word, stock first-word)
POKES_4 = [
    (0x118ad8, 0x480003f4, 0x38600001, "+0x30 power-on"),
    (0x118ae0, 0x48000384, 0x38600001, "+0x38 power-off"),
    (0x118ae8, 0x4800032c, 0x38600000, "+0x40 bd-setup A"),
    (0x118af0, 0x480002c4, 0x38600000, "+0x48 bd-setup B"),
]
POKES = [] if "--none" in sys.argv else (POKES_4 if "--four" in sys.argv else POKES_4[2:])


def http(path="/", t=8):
    try:
        with urllib.request.urlopen(f"http://{HOST}{path}", timeout=t) as r:
            return r.status
    except Exception:
        return None


def rd4(a):
    base = a & ~0xF
    c = parse_view(peek_lv1(base), base)
    s = a - base
    return int.from_bytes(c[s:s+4], 'big')


def poke(a, w):
    with urllib.request.urlopen(f"http://{HOST}/poke.lv1?{a:x}={w:08x}", timeout=15) as r:
        return r.status


def set_words(words_label):
    for a, w, label in words_label:
        poke(a, w)
        got = rd4(a)
        tag = "OK" if got == w else "!! MISMATCH"
        print(f"    poke 0x{a:x} <= {w:08x}  readback {got:08x}  {tag}", flush=True)
        if got != w:
            raise RuntimeError(f"poke verify failed at 0x{a:x}")


def restore():
    print("\n[finally] restoring pokes to stock, then stock netemu...", flush=True)
    ok = http("/")
    if ok != 200:
        print(f"    HTTP={ok}: console not responding; CANNOT restore pokes now. Needs recovery+reboot (pokes vanish on reboot).", flush=True)
    else:
        try:
            set_words([(a, stock, f"{label} -> stock") for (a, _b, stock, label) in POKES])
        except Exception as e:
            print(f"    poke-restore error: {e}", flush=True)
    # restore stock netemu self
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
           os.path.join(ROOT, 'tools', 'install_netemu.ps1'), "-File", STOCK, "-Force"]
    rc = subprocess.call(cmd, cwd=ROOT)
    print(f"    stock netemu install rc={rc}", flush=True)


def main():
    print("=== bd-setup probe experiment (%d pokes) ===" % len(POKES), flush=True)
    if http("/") != 200:
        print("console not at XMB (HTTP != 200). abort.", flush=True)
        return 1
    print("[1] XMB online.", flush=True)

    print("[2] verify target stubs stock:", flush=True)
    for a, _b, stock, label in POKES:
        got = rd4(a)
        tag = "stock" if got == stock else "NOT STOCK"
        print(f"    0x{a:x} {label}: {got:08x}  {tag}", flush=True)
        if got != stock:
            print("    abort: target not stock (clear pokes / reboot first).", flush=True)
            return 1

    print("[3] install probe self...", flush=True)
    rc = subprocess.call(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                          os.path.join(ROOT, 'tools', 'install_netemu.ps1'), "-File", PROBE, "-Force"], cwd=ROOT)
    if rc != 0:
        print(f"    install failed rc={rc}; abort.", flush=True)
        return 2

    try:
        print("[4] reset HDD log to 64 KiB zeros...", flush=True)
        with ftplib.FTP(HOST, timeout=10, encoding="latin-1") as ftp:
            ftp.login()
            try:
                disc = ftp.nlst("/dev_bdvd")
                print("    /dev_bdvd:", disc[:6], flush=True)
            except Exception as e:
                print("    /dev_bdvd list:", e, flush=True)
            ftp.storbinary("STOR /dev_hdd0/tmp/netemu_log.bin", io.BytesIO(b"\x00" * 65536))
        print("    log reset.", flush=True)

        print("[5] apply bd-setup poke(s):", flush=True)
        set_words([(a, b, label) for (a, b, _s, label) in POKES])

        print("[6] launch carrier ISO...", flush=True)
        import urllib.parse
        play = f"http://{HOST}/play.ps3/dev_hdd0/PS2ISO/" + urllib.parse.quote(ISO, safe="!()")
        print("    play:", http_raw(play), flush=True)

        print("[6b] wait 45s (boot ~18s + ~27s into PS2), PS to open menu, hold 6s, then CROSS/LEFT/CROSS exit...", flush=True)
        time.sleep(45)
        sys.path.insert(0, os.path.join(ROOT, 'tools'))
        from ps3_bt_pad import PS3BtPad
        ctl = PS3BtPad(seconds=300)
        try:
            print("    pad PS", ctl.press("ps", 150), flush=True)
            time.sleep(6.0)   # hold the in-game menu open so ui()+hdd() flush fires
            for b in ("CROSS", "LEFT", "CROSS"):
                print("    pad", b, ctl.press(b.lower(), 150), flush=True)
                time.sleep(1.4)
        finally:
            ctl.close()

        print("[7] waiting for PS2 mode (HTTP offline) then return...", flush=True)
        t0 = time.time()
        went_off = False
        while time.time() - t0 < 30:
            if http("/", 4) is None:
                went_off = True
                print(f"    HTTP offline at {int(time.time()-t0)}s (PS2 mode).", flush=True)
                break
            time.sleep(3)
        if not went_off:
            print("    note: HTTP still up (probe may have already returned).", flush=True)
        back = False
        t1 = time.time()
        while time.time() - t1 < 220:
            time.sleep(6)
            if http("/", 5) == 200:
                back = True
                print(f"    HTTP back at {int(time.time()-t1)}s after offline -> probe returned.", flush=True)
                break
        if not back:
            print("    *** HUNG: HTTP did not return in 220s. Console may be frozen. ***", flush=True)
            print("    *** Confirm OFF (HTTP down + low watts) then run tools/ps3_auto.py recover. ***", flush=True)
            return 4

        print("[8] pull + decode snapshot...", flush=True)
        with ftplib.FTP(HOST, timeout=10, encoding="latin-1") as ftp:
            ftp.login()
            with open(OUT, "wb") as f:
                ftp.retrbinary("RETR /dev_hdd0/tmp/netemu_log.bin", f.write)
        print(f"    pulled {os.path.getsize(OUT)} bytes -> {OUT}", flush=True)
        subprocess.call([sys.executable, "-I",
                         os.path.join(ROOT, 'experiments', 'netemu_firmware_probe1', 'decode_snapshot.py'),
                         OUT], cwd=ROOT)
        return 0
    finally:
        restore()


def http_raw(url, t=15):
    try:
        with urllib.request.urlopen(url, timeout=t) as r:
            return r.status
    except Exception as e:
        return f"(transition: {e})"


if __name__ == "__main__":
    sys.exit(main())
