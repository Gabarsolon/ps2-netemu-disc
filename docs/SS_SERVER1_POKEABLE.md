# ss_server1 is LV1-resident PPC code, poke.lv1-reachable (BREAKTHROUGH 2026-12-20)

The long-standing assumption that the PS2-disc drive-auth (`ss_server1`) is an
isolated SPU module unreachable from PPC was **WRONG**. ss_server1 runs as resident
PPC code in LV1 RAM and is directly peek.lv1/poke.lv1-addressable.

## Proof

- `ss_server1.elf` (`local_only/analysis/p0i/modules/ss_server1.elf`, PPC64 BE,
  "Cell LV2" ELF) code at vaddr `0x8001e760` (the 0x5004 executor) was found
  **byte-exact** in `local_only/lv1_mem_700000_800000.bin`.
- Verified **LIVE** via `peek.lv1?712760` = `F821FF717C0802A6FBE100887C7F1B78`,
  matching the ELF bytes at `0x8001e760` exactly.
- Module load base (ELF vaddr `0x80000000`) = **LV1 phys `0x6f4000`**.
- **Mapping: `phys = vaddr - 0x80000000 + 0x6f4000`.** Checks:
  `0x8001e760 -> 0x712760` (live-matched), `0x800207e8 -> 0x7147e8` (matched).

## Structure found so far

- `0x8001e760` (phys 0x712760) `.opd FUN_8001e760` = the 0x5004 **executor/router**:
  routes on request `+0x38` (sub-op): `0x5a -> FUN_80020bc8` (status-read), else
  `-> FUN_800207e8` (drive handler). Stores handler result to request `+0x18`.
  **No caller gate here.**
- Dispatch table (opcode/id -> handler OPD pointer, plain 8-byte array, no
  per-entry permission field) at vaddr `0x80058720+`; the `0x5004` slot is
  `0x80058760 = 0xc00074d0` (-> executor OPD).

## The gate (next to pin)

Console fact (v13c + ss_server1 decomp): the SAME `0x5004` request returns `0x5A`
(success) for the **GameOS/main-OS partition** but a reject reply (`+0x10=0x18004`,
status@`+0x22`=`0x0005`) for the **emulator (netemu) partition** — a caller-partition
gate that fires BEFORE the executor (even sub-op `0x5A`, which opens no drive, gets
status 5). The gate is in the dispatcher that indexes the table at `0x80058720`, OR in
an upstream SS-manager router. Pin which:
1. Find the dispatcher (function that reads the SS message, checks the caller
   partition/auth-id, indexes table `0x80058720`, builds the reply + status). Refs to
   the table base are computed (base+index*8), so find it by decompiling the SS
   request loop, not a static xref.
2. If the caller check is in ss_server1 (pokeable), NOP/patch it so the emulator
   partition is accepted (or forced to the GameOS path) -> live poke.lv1 at
   `phys = gate_vaddr - 0x80000000 + 0x6f4000`, then launch the netemu probe and check
   READ(10) for CD001.
3. If the gate is upstream (SS manager / HV), find that module's LV1 residence the
   same way (sig-search the lv1_mem_*.bin dumps) and patch there.

CAVEAT: even if the caller gate is passed, the `0x46` handler then runs the real
drive-interface sequence (`FUN_8001ee28`/`FUN_8001f0e4`); it must also succeed. But
the gate is the first, now-pokeable, blocker — this reopens the auth attack.

## Tools
`scratch/gh_ss1.py` (decompile a function + callers), `scratch/gh_ss1_xref.py`,
`scratch/gh_ss1_disp.py`. Base-search: sig from ELF offset of a vaddr, grep the
`lv1_mem_*.bin` dumps.

## Deeper mapping 2026-12-20 (gate is pre-handler)

- 0x5004 service vtable = 0x80058718 (TOC c000e288); vtable+0x48 = 0x80058760 =
  executor FUN_8001e760 (the "process request" method). Base SS-service ctor
  FUN_8000057c sets vtable c000ce40 (0x80059cb0), obj[1]=opcode 0x5004, obj[2]=0x5000;
  FUN_8001c3d4 overrides obj vtable to the 0x5004 one (c000e288). Service-match fn
  FUN_8003d26c matches opcode obj[1]==0x5004 OR 0x18004 (0x18004 is a 2nd accepted
  opcode, NOT an error template — earlier guess wrong).
- 0x46 handler FUN_800207e8 (phys 0x7147e8): FUN_80037b68 (identity) then guards
  FUN_8001eb68 (cache flag *c000e310, value *c000e318) + FUN_8001eb0c (flag *c000e300,
  value *c000e308). If a guard returns non-0 (cache set to a disc-type) it SHORT-
  CIRCUITS; else it runs the drive sequence (FUN_8001ee28 poll + FUN_8001f0e4 cmd,
  retry 0x14 for 0x46). Handler returns: 0 / 0x19 / 3 / 10 / 9 / 0x1e / 0xb / result
  of FUN_8001ea40 — **NEVER 5**.
- Therefore the guest's status 0x0005 is set BEFORE the handler -> it is a framework
  caller-partition gate, not the handler. Poking the disc-type caches (c000e3xx) to
  "authed" is MOOT unless the guest reaches the handler.

## NEXT (empirical, uses the poke breakthrough)

Decide gate-location by a live ss_server1 poke + probe launch:
- Option A (destructive-ish, recoverable): poke handler entry phys 0x7147e8 =
  `38600042 4e800020` (li r3,0x42; blr). Launch guest probe; if 0x46 reply status
  becomes 0x42 -> handler DOES run for the guest (status 5 was from the handler/
  FUN_8001ea40 path -> cache lever viable). If still 5 -> framework gate confirmed,
  handler never runs. RISK: also changes GameOS's 0x46 during the launch (Cobra auths
  the carrier) -> launch may abort/hang (recoverable; reboot clears the poke). Also
  first VERIFY ss_server1 pokes persist across a PS2 launch (LV1 resident module may
  or may not be reconstructed like the A/B LPAR patches) by poking a harmless byte and
  peeking after.
- Then, if framework gate: find it (the fn that calls the service match FUN_8003d26c
  then the process method and sets status 5 on a caller/laid check). Its callers:
  0xc0007758 / 0x8001e7ac region. Or the gate is in the upstream SS manager (sig-
  search lv1_mem_*.bin for its code the same way).

## LIMITATION found 2026-12-20: ss_server1 pokes REVERT on a PS2 launch

Console-tested: (1) stubbing the 0x46 handler entry (phys 0x7147e8 -> li r3,0x42;blr)
ABORTED the launch (probe NO NEW RUN) -> 0x46 is load-bearing on the GameOS launch
path (Cobra auths during the transition). (2) a HARMLESS data poke (log string 'd'->'D'
at phys 0x742005) let the launch SUCCEED (probe ran) but was REVERTED to stock after.
So ss_server1 LV1 pokes do NOT survive the GameOS->PS2 transition: the LV1
reconstruction/reload restores ss_server1 (code AND data) to stock BEFORE the guest's
PS2-mode 0x5004 request runs. A live XMB poke therefore cannot reach the guest.

Consequence: the caller-gate is in pokeable code, but patching it at XMB is reverted
before PS2 mode. Remaining levers:
- (software, untried) find WHERE the reconstruction reloads ss_server1 from. If a
  pristine RAM "gold" copy exists (pokeable), patch it too so the reload installs the
  patched version. Need LV1 dumps beyond 0x800000 (only 0x100000-0x800000 captured;
  live copy base 0x6f4000). Sig-search a wider peek.lv1 range for a 2nd copy of the
  0x8001e760 bytes (f821ff717c0802a6fbe100887c7f1b78).
- (hard boundary) /dev_flash patch of the ss_server1 module so it loads patched -
  BRICK risk, prohibited without explicit owner OK (AGENTS.md).

## Gold-copy ruled out 2026-12-20 -> revert = full LV1 reload from flash

Pulled the full 16 MB LV1 (webMAN dump.ps3?lv1 -> /dev_hdd0/dump_lv1.bin ->
local_only/lv1_full_16m.bin). A UNIQUE 64-192 byte sig of the executor FUN_8001e760
(ELF file off 0x2e760) appears EXACTLY ONCE, at phys 0x712760 (the live copy). No RAM
gold copy exists in LV1. So the PS2-launch revert is a full LV1 reload from flash (not
a RAM-copy restore) -- matching that EVERY live LV1 poke (A/B, record, ss_server1)
reverts on launch.

CONSEQUENCE: the located caller-gate in ss_server1 cannot be made live for the guest
by any XMB poke -- the launch reloads LV1 (gate back to stock) before the guest's
PS2-mode 0x5004 runs, and there is no post-reload RAM source to patch. Note Cobra's
OWN LV1 patches (A/B li r3,0x29) also revert on launch, so there is no proven per-
launch post-reload patch hook to piggyback on either.

Remaining (both out of the live-poke space):
- Verify whether ANY code re-applies LV1 patches AFTER the per-launch reload (Cobra
  patch timing); if such a hook exists in poke.lv2-reachable stage2, inject the gate
  patch there so it lands post-reload. Prior evidence (A/B revert) suggests none.
- /dev_flash lv1 modification to ship the gate patch in the loaded hypervisor (brick
  risk; lv1 is signed -> needs CFW resign; HARD BOUNDARY, explicit owner OK required).

## Gate hunt 2026-12-20 pt2: pre-handler, candidates ruled out

- Console test: patched the 0x5A handler FUN_80020bc8 entry (phys 0x714bc8 -> li r3,0x77;
  blr) -> launch SUCCEEDED (0x5A not used by GameOS transition) but the guest's 0x5004/0x5A
  reply status was UNCHANGED (still 5). So the status-5 reject is set BEFORE ss_server1's
  per-sub-op handler runs -> patching the handler layer does nothing. The gate is the SS
  request-reception / authority (LAID) check.
- Non-contiguous load: ss_server1's 0x8000xxxx text loads at LV1 phys base ~0xf4000
  (is_valid_access vaddr 0x80007a30 -> phys 0xfba30), while 0x8001xxxx/0x8002xxxx loads at
  base 0x6f4000 (executor 0x8001e760 -> 0x712760). Mapping is piecewise; resolve each
  vaddr's phys by sig-searching local_only/lv1_full_16m.bin, not a single linear base.
- RULED OUT: FUN_80007a30 "update_manager is_valid_access" (returns 0/5/9). Patched its
  li r3,5 (phys 0xfbb88 -> li r3,0 always-allow); guest 0x5004 status UNCHANGED (still 5),
  launch fine. It is the firmware-update authority check, not the 0x5004 disc-auth gate.

NEXT: trace the SS message-reception path in ss_server1 (parse VUART ss_hdr, read caller
LAID at msg+0x28 / PAID +0x30, authority decision -> status 5) and patch THAT check to
accept the guest LAID. Also still open: definitively whether an ss_server1 poke survives
into the guest's PS2-mode session (handler-stub broke the GameOS transition, implying the
poke is live at least through the transition; the pre-handler gate meant the 0x5A/
is_valid_access tests could not isolate revert-vs-wrong-gate).

## Gate hunt pt3: not in ss_server1 service layer -> SS manager dispatch

Exhausted ss_server1's 0x5004 service code without finding the status-5 authority gate:
- 0x5004 vtable (0x80058718) methods +0x00..+0x30 (FUN_8001cdb8/c690/cd54/cce8/c66c) are
  request/reply MARSHALLING helpers (copy fields, match opcode via FUN_8003d26c) - no LAID
  authority decision.
- shared base slots +0x38/+0x40 (FUN_8003d14c/d180) just forward to vtable method +0x30.
- +0x48 = executor (router), 0x46 handler returns never 5.
- No SS-specific authority string exists (only update_manager::is_valid_access, ruled out).

Conclusion: the caller-LAID authority check that emits status 5 is in the SS MANAGER /
dispatch that looks up the service by opcode and calls it (the manager register method is
ss_server1 0x80000348; the services are globals c000ccd8..c000ce38). The manager's PROCESS
method (sibling vtable slot) does the authority check before calling the service. Next:
find the manager's process/dispatch method + its LAID check, patch to accept the guest
LAID. The manager is still in pokeable ss_server1 (0x80000348 is ss_server1 code).

## Gate hunt pt4: exhausted ss_server1 service+init paths

Traced entry 0x8000002c -> FUN_80040abc -> FUN_800000fc (ss_init notify_ready) ->
FUN_8000007c (registers service groups FUN_8000b234/b168/b078/ae1c/95c4, FUN_8002e9a8/
e110). The message-receive loop + caller-LAID authority check run in an SS-framework
thread (0x8003xxxx/0x8004xxxx generic framework) not yet pinned. The 0x5004 service code
(handler, vtable methods, marshalling, manager register) contains NO status-5 authority
gate.

Prior RE (docs/SPU_AUTH_WALL.md:351) flags guest 0x5004/0x46 status 5 as the result of
the guest's LAID being REWRITTEN to its (unauthorized) partition id. Two possibilities,
unresolved:
1. Simple LAID gate in the framework thread/transport -> patchable (if the poke survives
   into the guest PS2 session, still unresolved) -> find it, NOP/accept guest LAID.
2. The auth is cryptographically bound to the LAID (drive key per-partition) -> status 5
   is a genuine crypto reject, no comparison-patch forges it. (The 0x46 HANDLER returns
   0x19/3/10 never 5, so the 5 is pre-handler, favoring (1) -- but the handler's own
   drive-auth FUN_8001f0e4 (0x4b cmd) may still fail on the guest LAID downstream.)

NEXT (one focused dive each): (a) pin the SS-framework thread receive loop + LAID check
(decompile the 0x8003e2xx notify/dispatch + the thread that reads the VUART mailbox);
(b) resolve revert by patching an LV1 hvcall handler the guest's PS2-session read-path
uses (245/248/170) to a marker and checking the guest snapshot -- the ONLY way to test
whether an LV1 poke survives into the PS2 session, since every ss_server1 service-code
poke is post-gate (guest never reaches it). Heavy multi-function trace -> candidate for
Codex per the project workflow.

## Gate hunt pt5 (final for ss_server1): gate is NOT in ss_server1 -> HV VUART/SS transport

Decompiled ~18 ss_server1 functions covering every 0x5004 path and the whole init:
entry 0x8000002c -> 80040abc -> 800000fc -> 8000007c -> service-group registrars
(FUN_8000b234=update_manager init, FUN_8002e110=virtual_trm_manager, etc). None contains
the status-5 authority gate for the 0x5004 storage/disc-auth service. The 0x5004 service
code (executor router, 0x46 handler returns never 5, marshalling vtable methods, manager
register) has no caller-LAID reject.

CONCLUSION: the guest's 0x5004 status-5 reject is set by the HV VUART->SS TRANSPORT (LV1
core) that validates the caller's LAID/partition authority and delivers the message to the
ss_server1 storage service ONLY for the authorized (GameOS/sysmgr_ss, HV-proc-9) caller.
ss_server1 likely never receives the guest's (unauthorized) message. This matches the
prior "SPU/HV-enforced, no LV1-pokable lever" conclusion -- the transport authority is the
real boundary, and it validates the HV-assigned LAID (unforgeable from the guest).

The ss_server1-pokeable breakthrough stays TRUE and useful (the auth HANDLER and disc-type
caches are now reachable IF a caller ever gets past the transport), but it does NOT by
itself bypass the transport caller-authority gate.

NEXT (hard, LV1-core RE on local_only/lv1_full_16m.bin, no clean ELF): locate the HV
VUART/SS message-delivery authority check that maps caller LAID -> allowed SS services and
emits status 5 for the netemu partition's 0x5004. If it is a pokeable comparison (and the
poke survives the launch into the PS2 session, still unproven), patch it to admit the
netemu LAID. If it is HV-structural/crypto (validates the real partition identity), it is
the terminal wall and only /dev_flash (hard boundary) could change it.

## Gate hunt pt6 (DEFINITIVE): gate is HV-core, not any SS module

Checked ss_init (the other SS module): its message-header validator FUN_800000c0 (magic
SCE\0, version 2, category 1, sh version 3) is called by FUN_800003d8 = the SS-server
EXECUTABLE LOADER (reads/validates each .fself header at boot: "reading executable
failure", "read %d bytes"). ss_init is the SS loader, NOT a runtime VUART message router.

So after exhaustive RE of BOTH pokeable SS modules (ss_server1 service+framework+init,
ss_init loader), the runtime 0x5004 caller-authority gate (status 5 for the netemu
partition, success for GameOS/sysmgr_ss) is in NEITHER. It is the HV VUART->SS
message-delivery authority in LV1 core (lv1_full_16m.bin, no clean ELF), which admits the
storage SS service only to the authorized LPAR's HV-assigned LAID. This is the genuine
SPU/HV enforcement boundary prior sessions concluded; now proven by elimination.

The ss_server1-pokeable breakthrough stays true and useful IF a caller ever gets past the
HV gate, but it does not bypass it.

REMAINING LEVERS (both hard, Claude-only budget):
1. HV-core RE of lv1_full_16m.bin: find the VUART/SS message-delivery authority check
   (maps sender LPAR LAID -> allowed SS categories/services, emits status 5). If a
   pokeable comparison AND the poke survives the launch into the PS2 session (UNPROVEN;
   every ss_server1 poke is post-gate so revert was never isolatable), patch to admit the
   netemu LAID. Risk: it may be HV-structural (validates the real partition identity) ->
   terminal. Load the dump raw (PowerPC:BE:64, base 0) via scratch/gh_lv1.py; search near
   the VUART handler / the ss-storage region (0x167xxx).
2. /dev_flash lv1 modification to ship the patched gate -- HARD SAFETY BOUNDARY (brick,
   lv1 is signed -> CFW resign), explicit owner OK required.

## HV drive-auth code LOCATED in LV1 dump 2026-12-20 (strongest lever)

Searched the full 16MB LV1 dump for authority strings -> found the HV **SLL (secure
loader)** region with PS2 drive-auth. Key strings (phys = dump offset):
- 0x80688 "SLL:try drive auth .."
- 0x806a0 " drive setup for ps2 failed"
- 0x80670 " lpar auth id error"
- 0x80a20 "SLL: setting lpar_auth_id" / 0x809d8 "deleting lpar_auth_id"
- 0x80810 "SLL: construct vuart in lpar:%d for service" (VUART service-port authority)
- 0x808a0 "gsboot: load_lv2: lpar_id: %d laid: %d"

Code referencing these clusters DENSELY at **phys 0xf01df4..0xf02128** (try_drive_auth
0xf01e14, drive_setup_ps2_failed 0xf02128, lpar_auth_id_error 0xf01df4/f01fb4) -- the SLL
function that assigns the LPAR auth-id, constructs the service VUART, and does the PS2
drive auth during LPAR setup. Also a cluster at 0xcf65xx. LV1 core is identity-mapped here
(vaddr=phys; code at 0xf01e00 forms string addr 0x80688 as base+0x688).

WHY THIS IS THE LEVER: this is the ACTUAL HV PS2 drive-auth (not the downstream VUART
0x5004 symptom), and it runs DURING the GameOS->PS2 transition -- when live LV1 pokes are
proven active (the 0x46 handler stub aborted the launch from here). So a poke here does
NOT face the revert-into-session problem. If the SLL auths the drive for GameOS/HW/GX but
SKIPS/FAILS it for the netemu SW LPAR (cf Cobra patch_ps2emu_entry skipping SW), patching
that decision to auth for SW = the drive stays authed -> guest reads real sectors.

NEXT: full pyghidra auto-analysis of the LV1 dump (raw PowerPC:BE:64, heavy) to decompile
the 0xf01e00 SLL drive-auth function properly (window-disasm gives garbage without
analysis), find the per-LPAR-type auth decision, and the pokeable instruction. Then poke
it live at XMB + launch (poke is transition-live) and check the guest READ(10) for CD001.

## HV SLL drive-auth subsystem MAPPED (phys ~0xf13000), 2026-12-20

LV1 core is identity-mapped; string base for the SLL log strings is vaddr 0x670000
(phys 0x80000 copy also present). Traced the SLL (secure loader) drive-auth chain from
the 16MB dump (manual bl/prologue search; decompiles are interpretable with string base
0x670000):
- FUN_00f146d4 (entry f146d4): SLL init-once; reads device props via FUN_00f132f4, sets
  DAT_007177f0=3, spawns the SLL dispatcher thread (func_0x0140ce48, entry DAT_006d6e18,
  prio 0x32, stack 0x4000). Guard DAT in_r11+0x7878.
- FUN_00f132f4 (entry f132f4): reads repo device-properties (FUN_00f71c84 with name
  strings 0x672220/72278/72280/72290/722a0), dispatches each to a handler:
  FUN_00f00848, FUN_00f01dd8, FUN_00f03cf4, FUN_00f035b4.
- FUN_00f01dd8: logs 0x670670 "lpar auth id error" + 0x670688 "SLL:try drive auth".
- 3 callers of FUN_00f132f4: f13584, f13694, f146d4 (per device type).

The per-LPAR-type PS2 drive-auth DECISION (auth for GameOS/HW/GX, skip/fail for netemu SW
-- analogous to Cobra patch_ps2emu_entry) is in one of the property handlers (FUN_00f00848
/ f03cf4 / f035b4) or the dispatcher thread (entry DAT_006d6e18). NOT yet pinned.

NEXT (heavy, needs full pyghidra auto-analysis of the 16MB dump for xrefs + clean
decompile): trace FUN_00f00848/f03cf4/f035b4 + the dispatcher (DAT_006d6e18) to the branch
that checks the PS2 emu type / LPAR and auths-or-skips the drive; find the pokeable
instruction; poke it live at XMB (transition-live, no revert) + launch + check READ(10)
for CD001. Tools: scratch/gh_lv1.py (raw PowerPC:BE:64 base 0). bl-caller search:
python scan for (w>>26)==18 & link.

## HV RE tooling note + data memory map (2026-12-20)

Full pyghidra auto-analysis of lv1_full_16m.bin (raw PowerPC:BE:64, base 0, -Xmx8G) =
6971 functions in 89s. CODE is identity-mapped (vaddr=phys=dump offset; bl targets and
prologue scans resolve). DATA is NOT: the SLL log/property strings live at phys 0x80000+
in the dump but the code references them at vaddr 0x670000+ -> **data vaddr = phys +
0x5F0000** (verified: DAT_00670670->phys 0x80670 string "lpar auth id error";
DAT_006d6e18->phys 0xe6e18; DAT_007177xx->phys 0x1277xx). So in a base-0 load, data refs
(e.g. the "drive setup for ps2 failed" string at vaddr 0x6706a0) point to garbage and
pyghidra creates NO xref -> can't auto-trace the config-driven SLL auth decision.

NEXT (enabling step): build a vaddr-correct Ghidra image with two blocks -- data at vaddr
0x670000 from dump bytes [0x80000:0x130000], code at vaddr 0xcf0000 from [0xcf0000:
0xf80000] (non-overlapping). Analyze -> xrefs to 0x6706a0 resolve -> decompile the PS2-
drive-auth orchestrator (the fn logging "drive setup for ps2 failed" after "SLL:try drive
auth") -> find the per-emu-type (HW/GX vs SW) auth branch -> the pokeable instruction.
Then poke live at XMB (transition-live, no revert) + launch + check READ(10) for CD001.

Dispatcher thread entries (category orchestrators f13584/f13694/f146d4 set DAT_007177f0=
0xb/0xa/3 and spawn via func_0x0140ce48): entry OPD DAT_006d6e18@phys 0xe6e18 -> func
0x35f040. Determine which category is the storage/disc-auth one.

## HV drive-auth = config/profile-driven (traced 2026-12-20), routes to Mechanism A

Traced the HV SLL/PME drive-auth ~30 functions deep (entry 0xf132f4 chain + the PME
serialization layer 0xf02aa0/0xf020c8/0xf03a30 + 0xf15f08-0xf160c8 per-field serializers).
Findings:
- The "SLL:try drive auth" / "drive setup for ps2 failed" strings (vaddr 0x670670/6706a0 =
  phys 0x80670/806a0) are LOG/FORMAT strings; FUN_00f71ac4/f71c84 are logging/marshal
  helpers, not repo readers. The code is PME-client ("pme_client::connect") + config
  serialization, heavily abstracted.
- The DRIVE-SETUP is gated on a CONFIG STRUCT field: FUN_00f02aa0 serializes the ps2
  drive-setup (via FUN_00f020c8) ONLY when config `param_4+0x2c != 0`. That struct is
  built from the LPAR profile; for the HW/GX PS2 emu it is set, for the SW netemu LPAR it
  is 0 (no drive setup). So the HV only does "drive setup for ps2" for a HW/GX PS2
  emulator LPAR -- NOT for the SW netemu LPAR (consistent with netemu having no drive
  support by design, and with Cobra patch_ps2emu_entry skipping SW).
- There is NO simple pokeable per-emu-type code branch in the SLL to flip; the decision
  is the LPAR profile/config (set at construction). Forcing the serializer branch is
  useless (no drive-setup DATA exists for the SW LPAR).

CONCLUSION: the drive-auth is tied to the LPAR being a HW/GX PS2-hardware emulator. On
this non-BC slim the LPAR is hardwired to SW (netemu) -- the closed round-8 Mechanism A
(get_ps2emu_type returns PS2EMU_SW, no stage2, profile unchangeable). So the HV drive-auth
lever routes back to the closed Mechanism A. The ss_server1-pokeable breakthrough stays
valid but cannot bypass the profile-fixed, HV-config-driven drive-auth.

REMAINING LEVER (hard safety boundary, explicit owner OK required): a /dev_flash
modification of the HV/LPAR-profile config so the SW netemu LPAR's drive-setup config
field is populated (drive-auth granted) -- the only persistent way to change what the SW
profile's config carries. Brick risk; lv1 signed -> CFW resign. This is the reserved
stop-and-ask boundary per AGENTS.md.

## v14 console + HV pme_client map (2026-12-22)

CONSOLE (stock restored after each; bad3e45c):
- v14 probe (0x5004/0x29, 0x5005/0x13, 0x5004/0x46) with live ss_server1 poke
  phys 0x714710=4800001C (force disc-type check -> always build key): NO snapshot
  written (neither TERMINAL tick nor shutdown-hook fired); http restored (LPAR
  died, XMB back, not a hard freeze). Repeated WITHOUT the poke: also NO snapshot.
  => The guest-LPAR 0x5005 VUART call CRASHES the netemu LPAR mid-setup,
  independent of the ss_server1 poke. 0x5005 is not deliverable from the netemu
  guest; the disc-type poke is unreachable via the guest route.
- Prior v13c snapshot (stale, re-read this session) confirms 0x5004 sub-ops
  0x29/0x5A/0x46 all DELIVER but return status 5 (header+0x22 = 0x0005).
- CONCLUSION: guest netemu LPAR cannot complete disc-auth by ANY ss sub-op
  (0x5004 => status 5 authority reject; 0x5005 => LPAR crash). Guest-vuart route
  to ss_server1 is exhausted. Lever = HV-side status-5 LAID/authority gate.

HV DATA MAP NAILED (ground truth): code uses lis/addi of data VADDR = phys +
0x5F0000 (e.g. 0xf0211c computes vaddr 0x6706a0 backed by dump-offset 0x806a0 =
" drive setup for ps2 failed\n"). Decompile data refs are now trustworthy.

HV PME DRIVE-AUTH CHAIN (all logging-wrapped; strings = pme_client::connect
diagnostics): FUN_00f146d4 (one-time PME init, guard +0x7878) -> FUN_00f132f4
(pme_client::connect sequence: reads repo config nodes, logs "try drive auth"
via FUN_00f01dd8, each step gated by FUN_00edde10 char-return) -> step parsers
FUN_00f00848/f03cf4/f035b4. No emu-type branch found in 6 levels; emu-type is
hardware-determined (no EE/GS) per round-8, and netemu would not consume HW
drive-setup anyway. The productive HV target is the status-5 authority gate on
the 0x5004 storage-auth service, not the HW drive-setup path.

## Lever audit complete (2026-12-22) — every allowed path traced to the same root

Corrected: ss_server1 0x8003e220 (the PS2_SW_LPAR wiring) is a PME EVENT-NOTIFY
callback (param_2==0xffff gate -> FUN_8003dd30/FUN_8003e21c), NOT drive-auth. The
SW/NE config asymmetry is a red herring.

netemu disc path (from stock.elf + the probe's own disc-init hook): stock netemu
reads the physical optical node via lv1_storage_read(245) + lv1_send_device_command
(248) READ(10) -- the SAME path the probe tested, which returns the stale INQUIRY
placeholder 0x058000339b. The placeholder is NOT a netemu constant (0 occurrences
in stock.elf) -- it is genuine drive data. So netemu already HAS a physical-drive
read path; it gets the placeholder because the drive is unauthenticated in the
netemu LPAR.

ALL allowed levers now converge on ONE root, each independently confirmed:
 1. Guest VUART drive-auth: 0x5004 sub-ops -> status 5; 0x5005 -> LPAR crash. [console]
 2. HV HW drive-auth (ss_server1 FUN_800207e8): platform-gated OFF on non-BC slim. [RE]
 3. ss_server1 disc-type poke (0x714710): unreachable from guest, reverts on transition. [console]
 4. LPAR config SW/NE asymmetry: event-notify wiring, not drive-auth. [RE]
 5. netemu physical-drive read: gets placeholder (drive unauth'd). [console + RE]

ROOT (PROVEN from 5 sides): on this non-BC slim the physical PS2 disc is never
drive-authenticated for the netemu LPAR. The HW drive-auth a BC console uses is
platform-disabled; netemu/guest cannot invoke a working auth (0x5004=status5,
0x5005=crash); and the HV-core authority gate reverts on the per-launch LV1
reload. GameOS DOES recognize the disc (XMB PS2 icon) but that auth does not
carry into the netemu LPAR across the transition.

Within the authorized boundaries (netemu SELF patch + live LV1/LV2 pokes only;
no softemu, no HDD/USB copy, no /dev_flash write) the analyzable levers are
exhausted. The only persistence for an HV-core auth-gate patch would be a
/dev_flash LV1 modification, which is outside scope and not pursued.

## v15 drive-interrogation (2026-12-22) — media-presence answered by command pattern

v15 = v13c (vuart middle reverted 0x5005->0x5004/0x5a, non-crashing) + a READ
CAPACITY(10) (CDB 25, byte-granular PIO encoded exactly like the working INQUIRY)
issued to the physical optical node (bus 4,2) before READ(10). Build PASS, 220/220
validator PASS. Console: NO snapshot written (http restored, not a hard freeze);
READ CAPACITY disrupts the probe before publish, same as 0x5005.

Command-class pattern on the physical drive from the netemu LPAR (TDU inserted,
Buzz carrier booting netemu; probe opens the real drive independently):
 - TOLERATED (complete, return data): INQUIRY (0x12), START STOP UNIT (0x1B),
   READ(10) (0x28, returns 0 sectors / stale INQUIRY placeholder).
 - DISRUPT/crash (no snapshot): READ CAPACITY (0x25), VUART 0x5005.
INFERRED: the drive answers identify/status commands but NOT data/geometry reads
-> it does not present the inserted PS2 disc as readable media to the netemu
LPAR. This is the drive-auth wall observed directly from the drive side, closing
the "wrong read command / media readiness" hypothesis.

Net: every in-scope lever (guest VUART, HV HW drive-auth, ss_server1 disc-type,
LPAR config, netemu read path, direct drive interrogation) confirms the single
root -- no firmware path PS2-authenticates the physical drive for the netemu LPAR
on this non-BC slim. Persistence of an HV-core auth-gate patch would need a
/dev_flash LV1 write (out of scope, not pursued).

## BREAKTHROUGH: the HW drive-auth is a direct /dev/rbd0 ATAPI 0xA3 handshake (2026-12-22)

CORRECTION: the HW drive-auth is NOT platform-gated off. The capability flags
(ss_server1 va 0xc0010a11/0xc0010a13; live phys 0x75ea11/0x75ea13) are BOTH 0
(ENABLED), guards 0x75ea12/0x75ea14 = 1 (already initialized). Live-verified in
GameOS context. So FUN_800207e8's handler RUNS; the guest's only block is the
status-5 CALLER-LAID (GameOS LAID is authorized; the netemu guest is not).

FUN_8001f0e4 (the auth core) decompiled:
 1. Opens "/dev/rbd0" (PTR c000e688) -- the RAW BD drive. Slim HAS this device;
    the auth needs NO EE/GS hardware.
 2. INQUIRY (CDB 0x12, 0x3c) -> compares drive id against two hardcoded strings
    "PS-SYSTEM" (phys 0x742270) and "PS-SPECIAL" (phys 0x742280). No match ->
    "HW:FW not supported" -> returns 0x16.
 3. SECURITY command CDB 0xA3 (SECURITY PROTOCOL, bytes a3 .. e0 .. 14, proto
    0x0c, dir 2, 0x14-byte payload), retried param_2 times -> "Success" (0) or
    "failed" (0x10). THIS is the PS2 disc-auth handshake to the drive.

LEVER (in-scope, bypasses the status-5 wall): the probe already sends ATAPI CDBs
DIRECTLY to the drive via lv1_send_device_command (INQUIRY + READ(10) proven).
So the probe can issue the SAME 0xA3 SECURITY handshake the auth handler sends,
DIRECTLY from the netemu LPAR -- no SS service, no LAID check. If that auths the
drive, the subsequent READ(10) returns real PS2 sectors (CD001) instead of the
placeholder. NEXT: RE the exact 0xA3 CDB + 0x14-byte payload (FUN_8001f0e4
locals) and the INQUIRY FW-match, then build a probe that runs INQUIRY -> 0xA3 ->
READ(10) and reports whether sectors appear.

## 0xA3 = MMC SEND KEY (DVD-auth), send path mapped

FUN_80024f40(cmd_block, 0x3c, data_buf, data_len, out): command descriptor is
0x3c bytes; byte+0x30 = direction (0=in / 1=out->0x80000000); dispatches to the
device-send vtable (*param_1+0x18). The SAME wrapper sends the INQUIRY the probe
already replicated, so the probe's build_atapi/lv1_send_device_command path is
equivalent.

0xA3 handshake (FUN_8001f0e4): CDB byte0=0xA3 (MMC SEND KEY -- the DVD CSS auth
command, repurposed for PS2 disc-auth), with fields 0xe0 and 0x14 set, proto 0x0c,
dir out, 0x14-byte data-out payload (length-prefixed, mostly zero), retried
param_2 times until (ret==0 && status==0)=="Success".

IMMEDIATE NEXT STEP: extract the exact 12-byte SEND KEY CDB + 0x14-byte payload
byte-for-byte (resolve FUN_8001f0e4 stack-local offsets precisely, or read the
built command bytes), then build a probe variant: INQUIRY -> SEND KEY(0xA3) ->
READ(10), issued directly to the drive from the netemu LPAR, and report whether
READ(10) then returns CD001 real sectors (auth succeeded) vs placeholder. This
bypasses the status-5 SS/LAID wall because the probe talks ATAPI to the drive
directly, not through the ss_server1 service.

## EXACT SEND KEY command extracted (FUN_8001f0e4 raw stores, 2026-12-22)

From the store sequence at va 0x8001f280-0x8001f2e8 (cmd block = r31, data = r1+0xc8):
 - SEND KEY CDB (12 bytes): A3 00 00 00 00 00 00 E0 00 14 00 00
     stb 0xa3 -> CDB[0]; stb 0xe0 -> CDB[7]; stb 0x14 -> CDB[9]; CDB[8]=CDB[10]=0.
 - cmd-block params: +0x20 proto=0x0c, +0x24=1, +0x28 len=0x14, +0x2c=2, +0x30 dir=0.
 - data-out payload (0x14 bytes): [0]=0x00, [1]=0x14, [2..0x13]=0x00.
 - retried param_2 times until (ret==0 && result==0) => "Success"; else 0x10.
The ENTIRE HW drive-auth = INQUIRY (0x12, FW-match PS-SYSTEM/PS-SPECIAL) + this
one SEND KEY (0xA3). Near-zero key -> looks like a PS2 "enable read mode" assert,
not a CSS challenge-response. Simple to replicate.

build_atapi mapping for the probe: w0=0xA3000000000000E0, w1=0x0014000000000000
(CDB[8:12]=00 14 00 00), proto 0x0c, transfer len 0x14. REMAINING UNKNOWN: the
data-OUT direction encoding in the HV ATAPI descriptor (build_atapi s[6], currently
0x0000000100000000 for the proven data-IN INQUIRY/READ10). Determine the data-out
value (try s[6]=2<<32 or 0, or RE lv1_storage_send_device_command descriptor), then
build the probe: INQUIRY -> SEND KEY(0xA3 data-out 0x14) -> READ(10), issued direct
to the drive from the netemu LPAR, report CD001 vs placeholder.

## v16 console: direct SEND KEY from netemu LPAR disrupts (2026-12-22)

v16 probe: INQUIRY -> SEND KEY (0xA3, CDB A3 00 00 00 00 00 00 E0 00 14 00 00,
proto 2 PIO data-out via build_atapi io=0, 0x14-byte payload in a separate DMA
buffer alloc+0x600) -> READ(10). Build PASS, 220/220 validator PASS (sha
e2040d4c). Console: NO snapshot written (http restored, drive/disc-init disrupted),
same as v14 (0x5005) and v15 (READ CAPACITY 0x25).

Command-class pattern now firm (physical drive, netemu LPAR):
 - TOLERATED: INQUIRY 0x12, START STOP UNIT 0x1B, READ(10) 0x28 (-> placeholder).
 - DISRUPT (no snapshot): READ CAPACITY 0x25, SEND KEY 0xA3, VUART 0x5005.
v15 READ CAPACITY used the PROVEN data-in encoding, so disruption is the OPCODE
CLASS, not direction/encoding. The guest forwards lv1_send_device_command (248)
for every CDB alike, so the guest kernel is not filtering -- the DRIVE rejects
geometry/security commands in the netemu-LPAR context and that breaks disc-init.

CONCLUSION: the drive accepts the SEND KEY auth only in the GameOS/ss_server1
context, not from the running netemu emulator LPAR. Direct replication from the
guest is out. REFINED LEVER: trigger ss_server1's drive-auth (SEND KEY) in GameOS
context (authorized LAID, drive accepts it) with the PS2 disc inserted, BEFORE the
netemu launch, and preserve the drive's authenticated state across the GameOS->
netemu transition. Open questions: (a) does GameOS already run the SEND KEY auth on
PS2-disc insert (XMB shows the PS2 icon) or only read it as DVD? (b) does the drive
firmware's auth state survive the LPAR transition, or is it reset? Next: trace the
GameOS path that calls ss_server1 0x5004 on disc insert, and whether a live poke can
invoke it / keep its result live into the netemu session.

## RECONCILIATION: Cobra reads the disc; netemu LPAR bus is UNPOWERED (2026-12-22)

Owner objective: replicate COBRA's disc-read. Cobra (storage_ext, GameOS/lv2)
reads the REAL physical PS2 disc via lv1_stor_wrapper_open(LV1_BDVD_DEV_ID,...,12)
+ lv1_stor_wrapper_read(&var, 0, start, count, 0x2, buf), and fakes the disc type
(real_disctype/fake_disctype). PROVEN live: /dev_bdvd mounts the inserted PS2 disc
(SYSTEM.CNF -> BOOT2=cdrom0:\SCES_549.41;1, PAL). It also has a proxy path
(process_proxy_cmd -> proxy_command_port -> VSH) for cross-context reads.

Why Cobra succeeds and the netemu-LPAR probe fails -- TWO blockers, reconciled:
 1. BUS POWER (primary; docs P0I_LV1_493_ANALYSIS): PS2_NE_LPAR (netemu) leaves the
    optical PCI bus UNPOWERED; PS2_SW_LPAR (softemu) powers it. So in the netemu
    LPAR the drive cannot transfer sector data -> stale INQUIRY placeholder,
    regardless of auth. GameOS/Cobra runs with the bus powered.
 2. DRIVE-AUTH (secondary): the SEND KEY 0xA3 handshake (see send-key-drive-auth).
    The drive INQUIRY is "SONY    PS-SYSTEM   308R" -- "PS-SYSTEM" MATCHES Cobra/
    ss_server1's FW whitelist (phys 0x742270), so the FW check passes; auth is a
    real step but not the gating hardware limit.

This explains why SEND KEY / READ CAPACITY from the netemu LPAR DISRUPT: the
optical bus is unpowered, so those commands fault. Cobra's approach works because
GameOS powers the bus and auths the drive.

REPLICATION OPTIONS (Cobra-faithful, in scope):
 A. Power the optical PCI bus for the netemu LPAR (what PS2_SW_LPAR does), then run
    Cobra's exact read (lv1_stor flag 0x2) + SEND KEY auth. Needs the HV bus-power
    step the SW profile performs -- prior "bus-99+A" probe work is relevant.
 B. Proxy netemu's disc reads through GameOS/Cobra (process_proxy_cmd style), which
    already reads the authed+powered drive and returns sectors. No per-LPAR bus
    power needed; the heavy part is a netemu->GameOS read channel.
NEXT: pin the bus-power step PS2_SW_LPAR performs that PS2_NE_LPAR skips (docs P0I),
and whether a live poke / netemu patch can power the optical bus in the netemu LPAR.

## BUS-POWER POKE PINNED: PS2_NE_LPAR vtable+0xc0 (2026-12-22)

The primary blocker (netemu LPAR optical bus unpowered) is a ONE-WORD live poke.
sysmgr_ss PS2_NE_LPAR vtable (va 0x8003e220) method +0xc0 is the PCI-bus power-on;
NE stubs it (OPD 0xc0005c18 -> code 0x8001dad8 = li r3,1; blr), SW calls the real
power-on (code 0x8001decc, OPD 0xc0005f18).

Live location (sysmgr_ss in LV1 dump; dump-offset == poke.lv1 phys addr):
 - NE vtable 0x8003e220 uniquely at dump-off 0x791220 (anchored by first 5 OPDs).
 - vtable+0xc0 at phys 0x7912e0, u64 = 0x00000000C0005C18 (low word 0x7912e4 = C0005C18).
POKE: poke.lv1?7912e4=C0005F18  (stub OPD -> power-on OPD 0xc0005f18 -> 0x8001decc).
This makes PS2_NE_LPAR power the optical PCI bus like PS2_SW_LPAR, so the drive can
transfer sector data in the netemu LPAR. Reboot-recoverable. Must be live when
sysmgr_ss runs the LPAR setup (transition time); open question whether LV1 reloads
before +0xc0 is called (as ss_server1 pokes reverted) -- the console test decides.

## v17 bus-power console test: poke PERSISTS, but probe won't publish (2026-12-22)

Applied the bus-power poke (phys 0x7912e4 C0005C18->C0005F18) and launched.
KEY: the poke HELD after the launch (read back C0005F18) -- unlike ss_server1
pokes, the sysmgr_ss PS2_NE_LPAR vtable patch PERSISTS across the transition.

But: no snapshot written, WITH or WITHOUT the poke (v17 = tolerated commands only,
no SEND KEY). v14-v17 all fail to publish. The common factor is the probe opening
the PHYSICAL optical drive (lv1_open_device bus 4,2) while the PS2 disc (SCES_549.41)
is inserted in the unpowered-bus netemu LPAR -> drive-access fault (P0I Southbridge)
before the snapshot timer/publish. So the bus-power read effect is UNTESTED: the
probe cannot report a result with a real disc in the drive. (The stale v13c snapshot
that DID publish was from an earlier session / drive state.)

NEXT: make the probe publish despite the drive-access fault -- flush the snapshot
BEFORE the drive open (capture vuart/early facts), or guard the drive open so a
fault still reaches write_snapshot. Then re-test: bus-power poke + probe, read
whether READ(10) returns CD001 once the bus is powered. The bus-power poke is the
pinned primary lever and it persists; the blocker now is probe publish reliability
with a physical disc inserted.

## PROBE PIPELINE FIXED + bus-power poke reverts (2026-12-22)

ROOT of the "no snapshot" confusion (two bugs, both procedural):
 1. The console was STUCK/black from running tests without restarting between them,
    so netemu never launched (http never dropped). Fix: restart to clean XMB first;
    never launch STOCK netemu (can't auto-return -> stuck).
 2. write_snapshot (owned.c ~512) opens /tmp/netemu_owned_snapshot.bin WITHOUT
    create and only writes if it is already 65536 bytes (stock_ufs_stat statbuf[5]).
    I was DELETING it before each run -> no file -> no write. Fix: SEED a 65536-byte
    file, never delete; detect freshness by content (OWNSEC1 magic), as run_test does.

With both fixed, v17 (INQUIRY+READ10, no SEND KEY) writes a valid snapshot:
bus 4 dev 2 opened, READ(10) read_status 0, data8 = 0x058000339b placeholder
(baseline, bus unpowered). CONSOLE-VALID at last.

Bus-power poke tested correctly: seed + poke.lv1?7912e4=C0005F18 + launch. Result:
data8 still placeholder AND the byte read back C0005C18 (REVERTED). So the live XMB
bus-power poke does NOT survive the transition -- LV1 reloads sysmgr_ss before it
calls vtable+0xc0. (The earlier "poke persists" was a no-launch stuck-console run.)
The bus-power effect is untestable by live poke; persistence needs /dev_flash
(forbidden) or a reload intercept. Pivot to the Cobra objective: make netemu consume
Cobra's GameOS disc read (bus powered + authed there) rather than powering the bus
in the netemu LPAR.

## REFRAME (2026-12-22): blocker is AUTH VUART cmd 0x4b, not bus power; session VUART results invalid

Read docs/COBRA_FEEDS_NETEMU_SCOPE.md (should have earlier). Key corrections:
 - Metadata ATAPI (INQUIRY/GET CONFIG/READ CAPACITY) WORK from the netemu partition
   (7r-7u) -> the optical bus DOES transfer data. So the unpowered-bus theory is
   likely NOT the content blocker. READ(10) returns SUCCESS + 0 bytes (buffer keeps
   the stale INQUIRY placeholder) because the PS2 disc-AUTH never ran.
 - The auth is a VUART message, not raw ATAPI. softemu ps2_disc_auth (0x8b2bc)
   builds a 0x70-byte block and sends it via FUN_00042c74(10, block, 0x70) =
   lv1_write_virtual_uart (163), port 10. The system manager (keys in ss_server3)
   does the auth and replies. The emulator only asks -> REPLAYABLE from netemu.
 - EXACT auth block (softemu, PROVEN disasm): +0x00=0x0000face00005000,
   +0x08=0x0000006000000060, +0x10=0x5005, +0x18=0x5000, +0x38=0 (param_2),
   +0x39=arg (param_3, =0 for the base call), +0x40(word)=0x4b (param_4=cmd).
   softemu leaves +0x28/+0x30 = 0/uVar1 (my build_vuart set laid/paid there --
   4.93 may or may not need them). Reply: status byte @+0x38; if bit 4, 16-byte
   disc key @+0x40.
 - COBRA-PROXY DURING PS2 MODE IS BLOCKED: at PS2 launch GameOS/LV2 is torn down
   for PS2_NE_LPAR, so Cobra is not running to serve reads; only HDD + network are
   reachable in PS2 mode (DISC_READ_WALL.md).

CRITICAL: my THIS-SESSION VUART results (0x5005 "crash", 0x5004 status 5, SEND KEY
"disrupt") are SUSPECT -- they hit the snapshot-seed + stuck-console bugs, now
fixed. They must be RE-TESTED. My 0x5005/0x13 message was also MALFORMED vs the
softemu auth (+0x38=0x13 instead of 0; needed +0x39=arg, +0x40(word)=0x4b).

NEXT BUILD (v18, Route A'): send the softemu auth VUART (0x5005-type, +0x38=0,
+0x39=0, +0x40=0x4b, port 10, 0x70 bytes) before READ(10), capture the reply
(status +0x38, key +0x40), then READ(10) LBA 16 -> CD001? Test with the FIXED
pipeline (seed file, clean XMB, verify http drops).

## v18 VALID console result (fixed pipeline): auth 0x5005/0x4b -> status 5

First VALID auth-replay test (seed file + clean XMB + http-drop verified). v18 sends
the softemu ps2_disc_auth message (0x5005-type, +0x38=0, +0x40 word=0x4b, laid/paid
kept) as the middle VUART, then READ(10). Snapshot WRITTEN (OWNSEC1), decoded:
 - 0x5004/0x29 -> status 0x5
 - 0x5005/0x4b (THE AUTH) -> status 0x5, result "timeout" (got a 0x38 error reply
   with status 5, not the 0x70 auth reply)
 - 0x5004/0x46 -> status 0x5
 - READ(10) -> placeholder 0x058000339b (no content, consistent with auth rejected)

CONFIRMED (not a seed/stuck artifact): the netemu guest LPAR (PS2_NE_LPAR) gets
status 5 on the disc-auth service for BOTH 0x5004 sub-ops AND the real 0x5005/0x4b
auth. The caller-authority gate rejects the netemu LPAR; softemu's PS2_SW_LPAR is
authorized (it replays the same auth and reads discs). This is the real wall.

Open discriminator (one probe): is status 5 set from the HV-known caller LPAR id
(unforgeable -> wall) or from the message laid/paid (s[5]/s[6], tractable)? Try the
auth with laid/paid = 0 or the SW LPAR's ids; if status stays 5 regardless, the gate
uses the real caller partition and only a PS2_SW_LPAR context (or an HV-core gate
patch) can pass it.

## DECISIVE (2026-12-22): Cobra does NOT read PS2 disc CONTENT on the slim

v19 replicated Cobra's exact lv1_storage_read (region 0, FLAGS 0x2, cobrausb/stor.c)
from the netemu LPAR -> STILL placeholder (status 0, async 0, d0=0x058000339b). The
flag was not the difference.

Then tested Cobra's GameOS read directly via FTP on /dev_bdvd (the inserted PS2 disc
SCES_549.41):
 - SYSTEM.CNF (54 bytes): reads OK.
 - PRLTEXT.PAK (27KB): FAILS exit 78 (EIO). LOADTEXS.PAK (67KB): FAILS. SCES_549.41
   (3.8MB ELF): FAILS.
 - Control: 65536-byte file from /dev_hdd0 reads OK via the same FTP -> FTP is fine.
 - Directory listing + stat of /dev_bdvd work (metadata region readable).

CONCLUSION: Cobra serves /dev_bdvd METADATA (directory, sizes, SYSTEM.CNF) but the
real CONTENT is withheld (EIO) for all but the tiniest/earliest files. The drive
delivers the ISO9660 metadata/early sectors without auth but gates the bulk content
behind the PS2 disc-auth -- which Cobra ALSO cannot perform on the slim (agy_research:
sys_storage_read ENXIO even after multiMAN "standard CFW mode"). So there is NO
working Cobra PS2-content read to replicate: Cobra hits the same drive-auth content
wall. The slim has no path that performs the HW PS2 disc-auth (PHAT ps2_emu/gxemu do;
netemu is status-5-rejected for the VUART 0x4b auth; Cobra reads only metadata).

NEEDS OWNER REALITY-CHECK: can the disc content actually be read/dumped/played via
multiMAN/Cobra's own interface (not FTP), or does it also fail? That settles whether
any working Cobra content-read exists to replicate.

## CORRECTION (2026-12-22): Cobra DOES read the TDU content; I tested a stale mount

My "Cobra reads only metadata" conclusion was WRONG. /dev_bdvd had shown a STALE
Buzz mount (SCES_549.41) whose disc was not actually in the drive, so those file
reads failed. After the reboots the mount refreshed to the real inserted disc, TDU
(SLES_544.66), and Cobra reads its CONTENT fully in GameOS:
 - /dev_bdvd/SYSTEM.CNF -> BOOT2 = cdrom0:\SLES_544.66;1
 - /dev_bdvd/SLES_544.66 (4,658,176 B): reads OK, valid PS2 EE ELF (\x7fELF).
 - /dev_bdvd/TDUIOP.PCK first 1 MB: reads OK.
Matches docs/DISC_READ_WALL.md: GameOS/Cobra has the disc AUTHENTICATED and its file
data reachable; the ENXIO/EIO came from a raw UNAUTHENTICATED probe.

So the disc IS authed+readable in GameOS; the netemu LPAR gets the placeholder
because it is unauthenticated there (status-5 for the VUART 0x4b auth, and/or the
auth is lost at the LPAR transition). The documented recommended path is
"Cobra-feeds-netemu": make Cobra present the live /dev_bdvd as the netemu's disc
source so optical reads stay in GameOS/Cobra. Next: read DISC_READ_WALL.md +
P0_CDVD_NOTES.md fully and pursue that path (no copy, no flash).

## Cobra-feeds-netemu mechanism mapped (2026-12-22, owner chose this path)

From local_only/cobra_storage_ext.c, how Cobra reads the disc + serves the emulator:
 - read_real_disc (lv1_stor_wrapper_open/read on bus 4, LV1_BDVD_DEV_ID=2, region 0,
   flag 0x2) and read_real_disc_sector (line 1050): read the LIVE physical disc.
 - Disc-type detection (line 1098-1224): read_real_disc_sector(0x10=PVD) + follow
   pointers -> set effective_disctype / fake_disctype (PS2_DVD/PS2_CD/...). This is
   how Cobra makes the PS2 disc recognized; get-device-type returns fake_disctype.
 - emu_sys_storage_async_read (line 1439): HOOKS sys_storage_async_read to intercept
   and serve LV2/GameOS storage reads -> this is how /dev_bdvd reads work in GameOS.
 - For the EMULATOR: Cobra serves the netemu's ReadIsoCmd reads via
   process_read_iso_cmd (from HDD ISO files discfile->files[], cellFsRead) or
   process_proxy_cmd (proxy to a VSH-side server via proxy_command_port /
   proxy_result_queue). PS2EMU_STAGE2_FILE=/dev_hdd0/vm/pm0; ps2emu_type in
   PS2EMU_HW/GX/SW.

TO READ THE LIVE DISC INTO NETEMU (Cobra-feeds-netemu, copy-free): serve the
netemu's ReadIsoCmd from read_real_disc_sector (live drive) instead of an HDD ISO.
OPEN QUESTION (the documented frontier): can Cobra's storage_ext serve context
read the physical drive DURING PS2 mode (after GameOS teardown), or is read_real_disc
only reachable in GameOS? The prior /play.ps3 physical run "left sector buffers
unchanged" = sectors not delivered across the boundary. NEXT: trace the storage_ext
/ proxy-server lifecycle across the PS2-launch teardown and whether read_real_disc_sector
(or the proxy) can serve the netemu's reads in PS2 mode. This is LV2/Cobra live-RAM
work (authorized), no copy, no /dev_flash.

## PRECISE Cobra netemu disc logic (2026-12-22, exact code read, no inference)

cobra_storage_ext.c shutdown_copy_params_patched (line 2552), param 0x8204 (netemu
LPAR), ps2emu_type==PS2EMU_SW, argp[12]==0 (vsh prepared for ps2_softemu):
 - disc_emulation==EMU_OFF AND effective_disctype==PS2_CD/PS2_DVD (REAL optical disc)
   -> fatal("Sorry, no optical disc support in ps2_netemu") (line 2576). This is why
   launching the physical disc straight panics.
 - disc_emulation==EMU_PS2_CD/EMU_PS2_DVD (a disc MOUNTED as emulated) -> prepare,
   build_netemu_params(argp_user, argp) (2587). netemu then reads the MOUNT.
mount_ps2_discfile (2884) -> disc_emulation = EMU_PS2_DVD (2947), with
discfile->files[] = HDD/USB ISO FILES (not the live drive).
dispatch_thread_entry (988): serves netemu ReadIsoCmd via process_read_iso_cmd
(HDD ISO) / _proxy (VSH proxy) / CD; and CMD_READ_DISC -> process_read_disc_cmd ->
read_real_disc (the LIVE drive). But the netemu's disc mount is NEVER wired to the
real disc -- only to HDD files.

So Cobra-feeds-netemu with the LIVE disc needs BOTH:
 (1) a Cobra modification (LV2 live-RAM) to serve the netemu's reads from
     read_real_disc (live /dev_bdvd) instead of discfile->files[] HDD ISO, and
 (2) the BD drive REACHABLE during PS2 mode. Per DISC_READ_WALL + P0I the BD-bridge
     is left UNPOWERED for PS2_NE_LPAR (sysmgr_ss vtable+0xc0 stub 0x8001dad8), so
     the drive is unreachable in PS2 mode by any context -- the same bus-power
     barrier, which reverts as a live poke (LV1 reloads sysmgr_ss from flash).
(2) is PROVEN-reverting (console) + INFERRED-blocking (docs); it is the gate.

Decisive still-untested discriminator: does read_real_disc actually work during PS2
mode (is the drive reachable by the serving context then)? If NO, copy-free needs
the persistent bus-power patch (/dev_flash, forbidden, owner's call) or a reload
intercept. If YES (drive stays reachable), only the Cobra mod (1) is needed.

## CAREFUL CORRECTION (2026-12-22): bus-power poke changes NOTHING; gate is AUTH

Before investing in the reload-intercept for bus-power, disambiguated it with the
FIXED pipeline: ran v19 WITH the bus-power poke (0x7912e4=C0005F18) and compared
the snapshot field-by-field to v19 WITHOUT the poke (run_v19.bin vs run_v19_poke.bin).
Result: the ONLY 11 differing 8-byte fields are timestamps/cycle-counters
(OWN1 markers, 0x676exxxx clocks). EVERY drive field is IDENTICAL:
storage_read_status=0, async_result=0, async_status=0, data8=0x058000339b
placeholder, first8 identical. So the bus-power poke has NO observable effect on
the drive read -- whether it is live during the session or reverts, bus power is
NOT what gates the content.

Therefore the reload-intercept for bus-power (sysmgr_ss vtable+0xc0) would be WASTED
effort. The content gate is the PS2 disc-AUTH: metadata ATAPI (INQUIRY) works, but
READ(10) content is withheld because the netemu LPAR is not authenticated -- v18
proved the auth VUART (0x5005/0x4b) returns status 5 (caller-authority reject) from
the netemu LPAR. Cobra reads the disc in GameOS because GameOS authed it; the netemu
LPAR needs that auth and the status-5 gate blocks it.

REAL LEVER: the status-5 caller-authority gate on the disc-auth service (or making
the GameOS auth state persist/apply to the netemu LPAR). NOT bus power.

## Auth-preservation path investigated (2026-12-22, owner-chosen "first")

How Cobra auths + reads the disc (cobra_storage_ext.c):
 - emu_disc_auth (line 2316): HOOKS the disc-auth syscall (func 0x5004, in VSH
   context). The actual auth runs as the original call (DO_POSTCALL). VSH is the
   authorized caller. Special cases: PSX bypass, re-auth + fake_reinsert on
   could_not_read_disc.
 - read_real_disc_sector (1050): does NOT auth -- it only reads (process_read_disc_cmd
   -> lv1_storage_read bus 4). It RELIES on the drive being already authed by the
   VSH 0x5004 auth. Lame check: unread sectors come back as 0x5B5B5B5B.

So the VSH 0x5004 auth is what unlocks content; Cobra's reads depend on it.
Why it does NOT carry to the netemu LPAR (console-proven v19 placeholder): the
PS2_NE_LPAR setup CLAIMS the optical drive (sysmgr_ss vtable +0x68 0x8001dd00 polls
/dev/rbd0), which resets the drive to an unauthed state for that LPAR; and the
netemu LPAR cannot re-auth (its own 0x5004/0x5005 auth returns status 5, v18).

So auth-preservation converges on the SAME sysmgr_ss PS2_NE_LPAR barrier (the setup
claims + re-inits the drive) PLUS the status-5 caller-authority gate -- both HV-core,
both revert as live pokes. A VSH-side proxy reading the drive during PS2 mode is also
blocked because PS2_NE_LPAR owns the drive then (not VSH). Within scope (no /dev_flash,
sysmgr_ss pokes revert), keeping the drive authed+readable during the netemu session
has no found lever. The reload-intercept could address sysmgr_ss claim/bus but NOT
the status-5 auth (a separate secure module). HONEST: this is the architectural wall
the project's own docs (DISC_READ_WALL) name; copy-free straight-from-drive needs the
declined firmware changes.

## v20 DECISIVE (2026-12-22): status 5 is the HV partition-id gate, not the message

Tested the discriminator: v18 (0x5005/0x4b auth with Cobra laid/paid) vs v20 (same
auth with laid/paid=0 at +0x28/+0x30). Both console runs (fixed pipeline), middle
record IDENTICAL: id 000a50050000004b, len 0x38, kind 4 (timeout), status 0x5,
flags 0. So the message laid/paid does NOT affect the reject -- status 5 is set by
the HV-known (unforgeable) caller PARTITION id. The netemu guest LPAR cannot auth
the drive by ANY message content.

Combined PROVEN walls (all console, fixed pipeline):
 - netemu LPAR disc-auth (0x5004 sub-ops AND 0x5005/0x4b) -> status 5, independent
   of message laid/paid. HV partition-authority gate (unforgeable).
 - bus-power poke (sysmgr_ss vtable+0xc0) -> changes NOTHING in the drive read.
 - netemu LPAR drive read -> placeholder; the GameOS/VSH auth does not carry.
=> The netemu-reads-drive-directly path is PROVEN blocked (cannot auth).

STILL UNTESTED (the owner's Cobra-feeds-netemu path): can VSH/Cobra SERVE the
authed drive to the netemu during PS2 mode (proxy / dispatch read_real_disc while
the netemu session runs)? This hinges on whether VSH retains drive access during
PS2 mode (drive may be owned by PS2_NE_LPAR then). Testing it needs Cobra/LV2
instrumentation (attempt read_real_disc during a PS2 session, log the result).
That is the remaining concrete step for the chosen path; the netemu-side is closed.

## CORRECTION: drive IS reachable in PS2 mode; gate is auth; LV2 can auth (2026-12-22)

The DISC_READ_WALL "only HDD+network reachable in PS2 mode" is imprecise. The netemu
probe (in PS2 mode) opens the optical node (of=1) and INQUIRY/metadata succeed -- so
the optical drive IS reachable during PS2 mode. What is withheld is CONTENT, gated by
the PS2 disc-AUTH. The netemu LPAR cannot auth (status 5, HV partition gate, proven
v18/v20). But LV2/Cobra CAN auth (emu_disc_auth func 0x5004 runs in authorized VSH
context) and LV2 is alive during PS2 mode (it serves netiso/proxy reads). v19 proved
the netemu LPAR's own read stays placeholder even replicating Cobra's exact
lv1_storage_read -- the GameOS auth does not apply to the netemu LPAR's reads.

VIABLE PATH (LV2 auths + serves): have the authorized LV2/Cobra context read the
authed drive (read_real_disc) during the PS2 session and serve the sectors to the
netemu via Cobra's proxy/command-port (process_read_disc_cmd / discfile_proxy). The
netemu reads the "ISO" via the proxy; the authed LV2 server reads the live drive.
DECISIVE UNTESTED FACT: does read_real_disc (lv1_storage bus 4) work from the LV2
context DURING a PS2 session (drive reachable+authed there)? Needs LV2 instrumentation
(hook Cobra's dispatch to attempt read_real_disc during a session + log). Building it.

## LV2 instrumentation foundation (2026-12-22)

Obtained the live LV2 dump (dump.ps3?lv2 -> /dev_hdd0/dump_lv2.bin, 8 MiB, base
0x8000000000000000). Cobra's storage_ext is present: is_psx strings "PLAYSTATION "
@0x536370 / "SYSTEM.CNF;1" @0x5363f0, TOC ptr @0x539e60, "/dev_bdvd" ptr @0x3493e8.
This makes the Cobra-feeds-netemu instrumentation feasible: RE read_real_disc_sector /
process_read_disc_cmd / the dispatch thread / emu_disc_auth in the live LV2, then
inject a test that calls read_real_disc during a PS2 session and logs whether the
authed LV2 context delivers content (decisive feasibility test). Remaining work is a
multi-step LV2 live-patch build (find the functions + a hook point + inject + log,
then if viable wire the serve-to-netemu via the proxy/command-port).

## LV2 Cobra located; code is TOC-relative (RE challenge) (2026-12-22)

Live LV2 analyzed (base 0, 2305 funcs, scratch/gh_lv2_proj). Cobra payload fully
present:
 - String table at LV2 dump-off 0x536xxx: "--COBRA--", "ps2hwemu_stage2.bin",
   "ps2gxemu_stage2.bin", "/dev_hdd0/vm/pm0", "/dev_flash/ps2emu/%s", "PLAYSTATION ",
   "CD001", "SYSTEM.CNF;1", "BOOT2", etc. (the cobra_storage_ext.c strings).
 - LV1_BDVD_DEV_ID (0x0101000000000006) data constants at 0x460130, 0x49bc68,
   0x4cbe08, 0x4ce808, 0x4f1808 ... (read_real_disc / lv1_stor_wrapper_open uses it).

CHALLENGE: Cobra's code references these via the plugin TOC (r2); the base-0 Ghidra
analysis left those unresolved (no string xrefs; dev-id offsets are data =
halt_baddata). Need the Cobra plugin TOC base (r2) to decompile read_real_disc /
dispatch_thread_entry / emu_disc_auth cleanly -- same class of problem solved on
LV1 by finding the image base. NEXT: find the Cobra plugin's r2 (its init/entry
that sets r2, or a TOC entry whose value = a known string addr), re-resolve, then
decompile the three target functions and design the instrumentation (test
read_real_disc during a PS2 session; then wire serve-to-netemu via the proxy).
This is the remaining multi-step LV2 live-patch build.

## Cobra drive-read code LOCATED in live LV2 (2026-12-22) -- instrumentation anchor

Found via the 0x5B5B5B5B unread-marker (unique lis r30,0x5b5b at dump-off 0x52d804).
Live LV2 addresses (= dump-off + 0x8000000000000000):
 - read_real_disc_sector = 0x80000000052d800 (loops retries, calls process_read_disc_cmd,
   rejects *buf==0x5B5B5B5B).
 - process_read_disc_cmd = 0x80000000052d654: page_allocate_auto(0,0x1000,0x2f,0x100,&dma)
   -> memset(dma,0x5b,0x1000) -> suspend_intr + spin_lock_irqsave ->
   lv1_stor_wrapper_open(dev_id=2, dma, dma_lpar, 12, &var) [FUN 0x80000000053531c] ->
   lv1_stor_wrapper_read(&var, region 0, start, count, FLAGS 2, buf) [FUN 0x8000000005351f8] ->
   lv1_stor_wrapper_close [0x80000000053520d... ~0x5352d0] -> spin_unlock/resume/page_free.
   Uses r2(TOC) fn-ptr tables (r2-0x7588=page_allocate_auto, -0x7580=memset, -0x73f0=
   kernel_ea_to_lpar_addr, -0x7650=page_free).
This is Cobra's authed live-disc read. INSTRUMENTATION: inject a call to
read_real_disc_sector(buf,0x10,1,3) during a PS2 session + log the result (CD001 or
0x5B marker) to HDD -> decides if the LV2 context can read the authed drive during PS2
mode. OPEN: which LV2 fn runs during PS2 mode to hook (LV2 scheduling during PS2 mode
unclear -- the proxy dispatch runs for netiso, so LV2 is at least partly alive). Next:
find a PS2-mode-live hook point + build the live LV2 logging patch.

## LV2-serves test design + STRONG INFERENCE it is also blocked (2026-12-22)

Foundation ready: Cobra read code at live 0x52d800 (read_real_disc_sector) / 0x52d654
(process_read_disc_cmd, lv1_stor_wrapper_open dev 2 + read region 0 flag 2). Free LV2
memory for a trampoline at dump-off 0x53bc5f (len 0x43a9) and others.

STRONG INFERENCE (not yet directly tested) that the LV2-serves path is ALSO blocked:
during PS2 mode the netemu probe lv1_open_device(4,2) SUCCEEDS (of=1) -- a storage
device opens for one LPAR, so the netemu LPAR OWNS the optical drive during PS2 mode,
meaning LV2/GameOS has RELEASED it. Cobra's dispatch serving reads during PS2 mode is
for HDD/network (netiso), not the drive. So Cobra's read_real_disc (lv1_storage bus 4)
would fail from LV2 during a PS2 session -> LV2 cannot serve the live drive to netemu.
Combined with the PROVEN netemu-cannot-auth, copy-free straight-from-drive appears
architecturally blocked within scope (no /dev_flash).

DIRECT CONFIRMATION = a LIVE LV2 KERNEL CODE INJECTION (new risk class): a trampoline
(correct Cobra r2 + safe thread context) that calls read_real_disc_sector(buf,0x10,1,3)
during a PS2 session and logs CD001 vs 0x5B to a scratch LV2 addr. WORST CASE: a bad
injection or wrong-context call (process_read_disc_cmd takes spin_lock/suspend_intr)
crashes/freezes the console (recoverable via AC-cut/servo; LV2 patch clears on reboot).
Per AGENTS safety rules this new risky class is flagged before doing it. The strong
inference is that it would confirm the block.

## DEFINITIVE: LV2/GameOS is TORN DOWN during the PS2 session (2026-12-22)

The owner-approved LV2-runs test gave a decisive signal via a steady LV2 counter at
0x48fbe0 (idle rate ~44/s): it was 10,152,068 BEFORE a probe session and ~3,166 AFTER
(now climbing 14989->15121). A monotonic LV2 counter dropping to ~0 = LV2/GameOS was
TORN DOWN and RE-INITIALIZED across the PS2 session. So Cobra (an LV2 plugin) does NOT
run during the netemu PS2 session -> it cannot serve the drive. Inference #4/#5 is now
PROVEN.

## FINAL CONCLUSION: copy-free straight-from-drive via netemu is blocked (no-flash scope)

All angles converge, PROVEN on console with the fixed pipeline:
 1. netemu LPAR CANNOT AUTH the drive: 0x5004 sub-ops + the real softemu auth 0x5005/0x4b
    -> status 5, message-laid/paid-independent (v18=v20). Unforgeable HV partition gate.
 2. BUS POWER IS IRRELEVANT: v19 with/without the sysmgr_ss vtable+0xc0 poke -> every
    drive field identical (only timestamps differ).
 3. netemu LPAR drive read -> placeholder; the GameOS auth does not apply to it; and the
    netemu LPAR OWNS the drive in PS2 mode (lv1_open_device of=1).
 4. LV2/GameOS is TORN DOWN during the PS2 session (0x48fbe0 reset) -> Cobra cannot serve.

So BOTH routes are blocked: netemu-reads-drive (can't auth) and Cobra-serves-netemu
(Cobra torn down + drive owned by PS2_NE_LPAR). Cobra reads the TDU disc only in GameOS
(bus powered + authed there); nothing carries that into the netemu PS2-mode session.
The only ways past are the HV disc-auth gate or the sysmgr_ss drive-claim/bus -- both
HV-core, both revert as live pokes, both need a /dev_flash write (the project's hard-
forbidden boundary). Within the authorized scope (netemu patch + live LV1/LV2 pokes,
no flash, no copy), copy-free straight-from-drive playback is architecturally blocked.

## Auth-first test: drive auth does NOT persist across the LPAR handoff (2026-12-22)

Test: authed the TDU disc in GameOS immediately before launch (FTP-read the full 4,658,176-byte
SLES_544.66, first4=7f454c46 ELF = drive authed + readable in GameOS NOW), then launched the
v20 optical-read probe. Result: netemu optical READ(10) data8 = 0x058000339b (placeholder),
auth status still 0x5. So the drive re-locks on the GameOS->netemu LPAR handoff; the auth is
per-LPAR and must be re-done, which the netemu LPAR cannot (status 5 transport reject). The
"auth in GameOS first, inherit in netemu" lever is DEAD. run_authfirst.bin.

## DEFINITIVE: ss_server1 CODE image is reloaded on the transition (live code pokes revert)

Test: poked a cold ss_server1 code byte phys 0x714710 (disc-type check, 0x5005 handler, not
run during a netemu session since 0x5005 is status-5-rejected before it) 40 9D 00 1C -> 40 9D
00 1D, verified live, launched a netemu probe session (offline t+18-36s, returned t+42s), read
back: 40 9D 00 1C = REVERTED. So the module CODE image (not just writable data) is reloaded on
the GameOS->netemu transition. Live code pokes to the status-5 caller-partition gate do NOT
survive into the netemu session. The "reload-intercept" premise (code resident, patch survives)
is FALSE; the reload re-decrypts from flash, whose pristine source is not pokeable live. So the
gate is unpatchable within scope -- only a /dev_flash write (a non-ps2_netemu.self file =
forbidden) would persist it. Confirms the in-scope block from the reload angle too.

## Status-5 disc-auth gate is NOT in ss_server1 (all li r3,5 sites eliminated, 2026-12-22)

Checked every ss_server1 `li r3,5` reject site:
- 0x8002c010 / 0x8002c4c8 = virtual_trm_manager encrypt/decrypt; the 5 is a MODE arg, not a status.
- 0x80007b88 FUN_80007a30 update_manager_is_valid_access returns 5 on authority mismatch, BUT its
  only callers are FUN_80007bd8/80007d74/80007f10 = update_manager inspect/extract/update PACKAGE
  (firmware update), NOT the disc path.
The 0x5005 disc-auth handler FUN_80020638 returns only 10/0x16/0xb/auth-result, never 5. So the
status-5 the netemu LPAR gets on its disc-auth request is emitted by the HV VUART->SS transport
authority, OUTSIDE ss_server1 (LV1 HV core). LV1 ss dispatcher 0x167d50 is a thin storage-event
wrapper, not it. The exact HV-transport instruction is NOT pinned; locating it is deep LV1 HV RE.
Payoff is flash-only regardless (ss_server1/HV code image reloads on transition -> live pokes
revert; netemu cannot self-poke HV; only a non-ps2_netemu.self /dev_flash write persists = forbidden).

## Bedrock: HV drive-auth gate is CONFIG/PME-policy-driven, not a code branch (2026-12-22)

Traced the HV SLL drive-auth entry: FUN_015046d4 -> FUN_015032f4 use the HV PME client
(__pme_client__connect / __pme_client__send; mode 3; packet ctx 0x32; FUN_01503... = pme
connect/socket/read chain FUN_014f0848/014f1dd8/014f3cf4/014f35b4 reading config nodes at
param_2+8/+0x54/+0x5c/+0x2c). So whether the HV runs "drive setup for ps2" for an LPAR is a
CONFIG/POLICY lookup via PME against the LPAR repository, NOT a hardcoded emu-type (SW vs HW)
branch. The "SW netemu LPAR: no drive-auth" decision is DATA in the HV product/LPAR config in
secure storage -- there is no single pokeable or cleanly-flashable code instruction to flip.
This is the architectural bedrock: the drive-auth asymmetry is platform config, enforced by the
HV PME policy manager. No in-scope lever and no clean flash-byte target exist.

## ROOT CAUSE (definitive): physical-disc drive-auth is a HARDWARE function the slim lacks

All findings reduce to one hardware fact:
- PS2 physical-disc authentication = MMC SEND KEY 0xA3 handshake, performed by the PS2-compat
  hardware (EE/GS-era chipset) on BC models, or granted by the HV only to a HW/GX-emulator LPAR
  that drives that chipset.
- A non-BC slim (CECH-25xx) physically has NO EE/GS. So the HV cannot instantiate a HW/GX PS2
  LPAR on it (Round-8 Mechanism A proved: forcing netemu toward a HW profile black-screens --
  no hardware to run as).
- The HV drive-auth config (PME policy) therefore correctly gates "drive setup for ps2" to
  HW/GX emu-types only. It is not an arbitrary software lock; it reflects real hardware absence.
- netemu is a pure-software PS2 emulator with no access to a hardware drive-auth path. There is
  no software substitute for the hardware SEND KEY auth within the firmware security model, and
  the SW LPAR is categorically refused that auth (status 5 / config gate).

Hence: booting a physical PS2 disc straight from the drive via ps2_netemu on a non-BC slim is
NOT reachable -- not by a ps2_netemu.self patch, not by live LV1/LV2 pokes, and not even by a
single flash-byte change (the gate is hardware-tied HV config). This matches the public record
(psdevwiki: ps2_netemu is the only PS3 PS2-emulator that cannot run physical media). The project's
in-scope goal is architecturally blocked by missing PS2-compatibility hardware. Everything that
remains (Cobra reads TDU in GameOS) depends on the GameOS LPAR's HV-granted auth, which does not
and cannot transfer to the netemu LPAR.

## CORRECTION (2026-12-22): root cause is NOT missing hardware; auth is hardware-independent

The prior "ROOT CAUSE: missing EE/GS hardware" section OVERSTATED it. Cobra/ss_server1 performs
the PS2 disc SEND KEY auth IN GAMEOS on THIS non-BC slim (proven: /dev_bdvd reads the authed TDU
content, 4.6MB SLES_544.66 ELF, with no EE/GS). So the drive-auth is HARDWARE-INDEPENDENT -- the
BD drive + HV/ss_server1 do it; EE/GS is not required for the AUTH.

Two SEPARATE things were conflated:
 1. Running as a HARDWARE PS2 emulator (ps2_emu/gxemu) needs EE/GS -> slim lacks -> Round-8
    profile-flip black-screens. (Emulation, not auth.)
 2. The physical-disc drive-AUTH (SEND KEY) -> hardware-independent, done by ss_server1 in the
    GameOS LPAR context.

The real block: the HV grants the drive-auth to the GameOS LPAR (and HW/GX LPARs), NOT to the SW
netemu LPAR (status 5), AND the drive re-locks on the GameOS->netemu LPAR handoff (auth-first test).
These are HV per-LPAR authority/config + the sysmgr_ss drive-claim -- enforced in secure HV
code/config that reloads on the transition (live pokes revert). So the goal is blocked WITHIN
SCOPE (ps2_netemu.self patch + live pokes, no other-flash, no copy), but it is NOT physically
impossible: an HV change that (a) grants the netemu LPAR the same drive-auth GameOS gets and
(b) stops the re-lock on handoff could in principle boot the disc. That lives past the
non-ps2_netemu.self /dev_flash boundary (forbidden) and is not yet pinned to exact targets.
