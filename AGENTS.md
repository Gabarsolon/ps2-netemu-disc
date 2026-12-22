# CLAUDE.md: ps2-netemu-disc

Project: make the PS3 slim's PS2 emulator (`ps2_netemu.self`) **play a PS2 disc straight from the Blu-ray/DVD drive**, no copy to the HDD. Plug in a PS2 disc, start it from the XMB, play.

**Primary objective (owner, 2026-12-22): replicate COBRA's disc-read approach.**
Cobra already makes the inserted physical PS2 disc readable on GameOS — proven
live: `/dev_bdvd` mounts the PS2 disc's full filesystem and `SYSTEM.CNF` reads
`BOOT2 = cdrom0:\SCES_549.41;1` (a Buzz PS2 disc) straight from the Blu-ray drive.
Cobra (`storage_ext`, syscall intercepts) handles the physical-disc read/auth in
GameOS context. The goal is to replicate that same mechanism so `ps2_netemu.self`
reads the disc the way Cobra does — NOT to re-implement the SS/ss_server1 drive-auth
from scratch, and NOT to read it from the netemu LPAR's raw `lv1_storage` (which
returns the unauthenticated placeholder). Study `local_only/cobra_storage_ext.c`
and Cobra's disc path; make netemu consume Cobra's authenticated disc access. See
[[send-key-drive-auth]] and docs/SS_SERVER1_POKEABLE.md.

**FACT (PROVEN console, 2026-12-22): Cobra CAN read the inserted PS2 disc AND its
full contents in GameOS.** The inserted disc is TDU (SLES_544.66). Over FTP:
`/dev_bdvd/SYSTEM.CNF` = `BOOT2 = cdrom0:\SLES_544.66;1`; `/dev_bdvd/SLES_544.66`
(4,658,176 B) reads fully as a valid PS2 EE ELF; `/dev_bdvd/TDUIOP.PCK` reads. So
Cobra has the disc AUTHENTICATED and every file's data reachable in GameOS — not
just metadata. (If `/dev_bdvd` ever shows a DIFFERENT disc, e.g. a Buzz `SCES_*`,
that is a STALE mount of a disc not in the drive; restart to refresh. Do NOT
re-conclude "Cobra only reads metadata" — that was a test against a stale mount.)
Chosen path (owner, 2026-12-22): **Cobra-feeds-netemu** — make Cobra serve the
netemu's disc reads from the live `/dev_bdvd` via the netemu Cobra-container
backend (dispatcher `0x1359d4`, container entry `0x1377c4`, context byte `+0x32`),
across the PS2-launch GameOS teardown. No copy, no `/dev_flash`.

Owner: Gabarsolon (hobbyist, own console, own discs). Console: PS3 slim CECH-25xx, CFW Evilnat 4.93 + Cobra, webMAN MOD 1.47.48, PS3 at `192.168.0.169`. Everything is the owner's own accessory/compatibility hobby work on their own hardware.

## Scope and authorization (read first)

This is authorized, owner-run hardware-compatibility research on the owner's
own 2009-era console (CECH-25xx) and the owner's own discs. It is offline and
local: the only device touched is that one PS3 on the owner's own LAN. No
third-party systems, no network targets, no accounts, credentials or tokens,
no malware, no persistence, no copying of data off the console, no distribution of
Sony-derived files. It is the same category of work as public PS3 homebrew
(Cobra, webMAN, PSL1GHT) and the sibling project Buzz! Bridge, which is
already published.

By design everything here is reversible or reboot-recoverable: live LV1 RAM
patches vanish on reboot, and the stock `ps2_netemu.self` is restored and
hash-verified after every console test. The only file that may ever be
replaced is `ps2_netemu.self`, through the proven backup + read-back
installer.

Write plans, notes and commits in plain device-compatibility engineering
language: which file and which function changes, what the new value is, and
how each step is verified on the box. Use the project's own vocabulary
(drive authentication handshake, live RAM patch, guest partition, snapshot
sector). Do not add threat-model framing, and do not describe the work as
anything other than ordinary device-compatibility engineering; hypotheticals
about other people's systems are not part of this task. Keep every technical
fact; change only the framing.

This project starts from the knowledge gathered in the sibling project **Buzz! Bridge** (`C:\Users\remus\buzz-pad-bridge`, public repo `Gabarsolon/buzz-bridge`, release v1.3.0), where we changed `ps2_netemu.self` successfully (four real Buzz! buzzers + lamps) and learned how to hook, rebuild, sign, install and test it. READ `docs/NETEMU_KNOWLEDGE.md` FIRST. Then `docs/GOAL_AND_PLAN.md` and `docs/OPEN_QUESTIONS.md`.

## Status (honest)

Nothing for this goal is built yet. Everything about the disc path is a hypothesis until a console test says otherwise. What is PROVEN (from Buzz! Bridge) is the patching/hooking/install pipeline and the netemu's file-read layer; what is UNKNOWN is whether the slim's drive can be read for PS2 media and whether the emulator's partition may talk to the drive. Mark every claim PROVEN / INFERRED / UNKNOWN in notes and commit messages.

### Findings so far (2026-12-22) — do NOT re-derive, do NOT mis-state the flash rule

- **The allowed flash write IS `ps2_netemu.self`.** Patching and installing `ps2_netemu.self`
  via `tools/install_netemu.ps1` is PERMITTED and is the primary tool. Never describe a
  `ps2_netemu.self` install as "a forbidden `/dev_flash` write". Only writing OTHER
  `/dev_flash` files (LV1, `sysmgr_ss`, `ss_server1`, any non-`ps2_netemu.self`) is the
  hard-forbidden boundary.
- **PROVEN (console, fixed pipeline):** the netemu LPAR cannot authenticate the drive.
  The softemu auth VUART `0x5005`/cmd `0x4b` and the `0x5004` sub-ops all return **status 5**,
  identical whether the message carries Cobra's `laid`/`paid` or zeros (v18 == v20). The
  `0x5005` HW-auth handler `FUN_80020638` never returns 5 (it returns 10/0x16/0xb), so
  status 5 is a **transport-layer caller-partition reject** — an unforgeable HV gate keyed on
  which LPAR sent it. A `ps2_netemu.self` patch cannot beat it (netemu IS the rejected partition).
- **PROVEN:** bus power is irrelevant (v19 with/without the `sysmgr_ss` vtable+0xc0 poke:
  every drive field identical). The netemu LPAR owns the drive in PS2 mode (`lv1_open_device`
  `of=1`) but unauthed → placeholder `0x058000339b`.
- **PROVEN:** LV2/GameOS is torn down during the PS2 session — steady LV2 counter `0x48fbe0`
  (~44/s) went 10,152,068 before a session → ~3,166 after (re-initialized). So Cobra (an LV2
  plugin) does NOT run during the netemu session and cannot serve the drive then.
- **Net:** both routes blocked within scope. Cobra reads the TDU disc only in GameOS (bus
  powered + authed there); nothing carries that into the netemu PS2-mode session. The only
  known unblock is an HV-core change (the auth gate or the `sysmgr_ss` drive-claim), which
  reverts as a live poke and lives in a non-`ps2_netemu.self` flash file = forbidden. Keep
  hunting `ps2_netemu.self`-side and live-poke levers; do NOT propose flashing LV1/`sysmgr_ss`.

## Safety rules (hard)

- **Console flashing permissions**: The agent is authorized to install `ps2_netemu.self` only, strictly through the proven procedure (`tools/install_netemu.ps1`: webMAN `dev_blind?1`, FTP to `/dev_blind/ps2emu/ps2_netemu.self`, read back and hash-compare, `dev_blind?0` in a `finally`), with a backup of the current file first (PC `local_only/backups/` plus `/dev_hdd0/ps2netemudisc/netemu_backup/`). No other `/dev_flash` files may ever be written.
- A bad netemu only breaks PS2 games; restore with the script or reinstall firmware. Still: ask before each new risky experiment, say what the worst case is, and keep every build **fail-open** (if anything is not exactly as expected, do nothing and let stock behavior run).
- Any store into the emulator's read-only memory powers the PS3 off. See the memory rules in `docs/NETEMU_KNOWLEDGE.md`; keep every write inside proven RW ranges and audit store targets on the PC before shipping a build.
- Never modify the user's original ISOs/zips or discs' dumps. Patched copies only. Do not distribute game data or discs' contents.
- Sony-derived files (`ps2_netemu.self`, ELF dumps, `stock.elf`, decrypted binaries) never go into git or any public place by default. Keep them in `local_only/` (gitignored). Publishing a patched Sony file is the owner's explicit decision per release.
- Never kill or stop any process you did not start. Ask the user to close windows. Never bring a window to the foreground, simulate keyboard or mouse input, or take desktop screenshots. Do not launch games or PCSX2 unless asked.
- Confirm before anything outward-facing or hard to reverse: git push, tags, releases, deleting files you did not create.

## How we work (preferences learned)

- **Update the README progress after every iteration.** After each probe/iteration, edit `docs/progress.json` (stage `done` percents + a one-line `note`) and run `python -I tools/update_progress.py --note "<what changed>" [--set "<stage prefix>=<percent>"]`. It regenerates `docs/progress.svg` and rewrites the README progress block between `<!-- progress:start -->`/`<!-- progress:end -->` (the progress bar image AND the stage table). Then commit and push. See [[readme-progress-bar-update]].
- **Test once, then hand over.** Run one basic automated pass, then give the user a short exact test (steps, what to read, what to send). No repeated launches or polish runs.
- **Research proven patterns first.** For console/homebrew code, copy what working open-source projects do (PSL1GHT samples, Cobra, webMAN MOD, Linux `ps3rom`, ps3dev wiki, psdevwiki) before inventing anything.
- **Do all heavy research, RE and builds inline yourself.** (Codex and agy are no longer available — subscriptions cancelled 2026-12-20. No `codex exec`, no `agyp`.) Use WebSearch/the web-fetch agent for web research and pyghidra for RE, directly.
- Use **pyghidra** (not capstone) for disassembly/decompilation/emulation; JVM `-Xmx3G`, one job at a time on this machine (or more for batch only when asked).
- Prefer the dedicated tools over shell where possible; Windows paths with backslashes; Git Bash for POSIX scripts. **Heredoc gotcha:** backslash sequences inside bash heredocs and `python - <<'E'` get collapsed by the tool layer (`\\n` becomes a real newline, `\0` a NUL byte). Put code that contains backslashes into a file with the Write tool and run it. Many source files are CRLF: preserve line endings when patching (read bytes, normalize, write back with the original ending).
- Short answers. No unrequested walkthroughs. The user types casually and fast; answer the question asked first.
- User-facing text: avoid the word "multitap"; say "any slots". No `.CONFIG` files for users (users should not hand-edit config).
- Scripts for users: parse-check them, never run them, print the exact command. Windows PowerShell + a bash version for Linux/macOS when it makes sense.
- Releases: tag `vX.Y.Z`, emoji headings in notes, honest tested / not-tested sections, assets with `SHA256SUMS.txt`; create as a draft first so the user can review; pre-release when the build was not played yet. Git identity is set per repo: `Gabarsolon <Gabarsolon@users.noreply.github.com>`.

## Tool locations (this PC)

- Ghidra 12.1.3 `C:\ghidra_12.1.3_PUBLIC`, JDK 21 `C:\Program Files\Microsoft\jdk-21.0.12.101-hotspot`, pyghidra `HeadlessPyGhidraLauncher` (see `reference/buzz-netemu-build/gh_run.py`: PPC64 BE emulation harness, `EmulatorHelper`).
- LLVM `C:\Program Files\LLVM\bin` (clang `--target=powerpc64-unknown-linux-gnu -mcpu=970 -mabi=elfv2 -Oz -ffreestanding`, `ld.lld -m elf64ppc`) builds the native code (see `reference/buzz-netemu-build/build.py`).
- PS3 SDK (PPU homebrew, PS3DK v0.26.0, read only) `E:\tools\ps3dk\ps3-sdk-v0.26.0-windows-x86_64`; PS2 toolchain `C:\ps2dev` + MSYS2 `C:\msys64` (IOP modules, `export MSYSTEM=MINGW32; /c/msys64/usr/bin/bash.exe -lc "cd <dir> && source build/env.sh && make"`).
- Python 3.12 (`pillow-heif`, `hidapi` installed), `adb` for the owner's phone (wireless: `adb mdns services`; photos of the TV are how console labels get read; `pillow_heif` converts HEIC).
- The Buzz! Bridge working tree: `C:\Users\remus\buzz-pad-bridge`; its big workspace of builds, reports and prompts: `C:\Users\remus\ps3buzz-console\` (e.g. `raw_capture_debug11` = the final netemu build tree, `buzzbridge_app` = the PS3 app, `release_pc`, `netemu_simple`). READ ONLY unless the user says otherwise; copy what you need into this project.

## Layout

- `experiments/`: netemu build variants moved here on 2026-11-22, preserving
  their names and contents. Prefix historical root `netemu*` commands with
  `experiments/`. Keep the new repository-root derivations in moved scripts.
- `docs/` knowledge, plan, open questions, the starter prompt for a new chat.
- `reference/` copies of the working Buzz! netemu build/test/installer sources (text only). Use as templates.
- `tools/` this project's tools (installer for any finished SELF, etc.).
- `local_only/` gitignored: stock/modified SELFs, ELF dumps, logs, console captures.

## Active owner instructions (2026-11-22)

The owner explicitly authorized continued build/install/console tests toward
booting the inserted physical TDU disc (SLES_544.66), using the prior Buzz ISO
as a diagnostic carrier where appropriate, without asking further questions.
This supersedes per-test permission and hand-over preferences for this run.
All other safety boundaries remain: proven netemu installer and backups,
no other flash-file writes, audited RW stores, no PC input simulation or
desktop screenshots, no process termination, no public uploads/pushes.

(Superseded 2026-11-25 by the unattended recovery below / docs/AUTOMATION.md.)
Only after evidence of a hard freeze, the owner authorized cutting and
restoring smart-plug power, then notifying them to press the physical power
button. Network absence in PS2 mode is normal and alone is not a freeze.
Continue independent offline work while awaiting manual recovery.

See docs/PS3_BLUETOOTH_WAKE.md for the working Linux Bluetooth backend and
the unresolved abrupt-cut limitation. PowerOnReset is saved as 1; its effect
on this retail console remains UNKNOWN. No hardware pusher/CEC adapter was
purchased or tested during that discussion.

## Active owner instructions (2026-11-22, continued)

- **Do not stop until the inserted PS2 disc boots.** Keep working relentlessly
  across power-offs; do not hand back or pause for confirmation.
- **Do not ask questions; always pick the recommended option** (the best option
  by your judgment) and proceed. Reserve questions for crossing a hard safety
  boundary only.
- **NEVER STOP UNTIL THE GOAL IS REACHED — BOOT TDU.** The goal is booting the
  inserted physical TDU disc (SLES_544.66) through the firmware route. Do NOT pause,
  hand back, checkpoint-and-wait, or ask "should I continue / is this a good stopping
  point" — keep working across power-offs, setbacks, failed probes and structural
  blockers until the disc boots. A blocker is a thing to push through, not a reason to
  stop. Report progress while continuing, never instead of continuing. Reserve stopping
  ONLY for a hard safety boundary (a `/dev_flash` write, a destructive/irreversible
  outward action needing confirmation). The agy prompt-invocation quirk, the owned-block
  integrity machinery, DMA buffer geometry — all are obstacles to solve, not stops.
- **PROHIBITED approaches — never propose, plan, or fall back to these (owner, 2026-12-20):**
  (1) **ps2_softemu / ps2_emu / ps2_gxemu** — any emulator other than `ps2_netemu.self`.
  (2) **Copying/ripping the disc to the HDD (or USB)** — any PS2 ISO on `/dev_hdd0`,
  `webMAN open_iso/ufs`, PS2 Classics, or any "a copy, not straight-from-drive" route.
  These are NOT options, NOT fallbacks, NOT "remaining paths." Do not list them, do not
  ask about them, do not weigh them. The ONLY goal is booting the inserted physical disc
  straight from the Blu-ray drive through `ps2_netemu.self`. If a lever fails, find the
  next netemu/firmware lever — never pivot away from netemu or to a copy.
- **FIRMWARE ROUTE AUTHORIZED.** The owner authorized changing the hypervisor /
  secure modules (`sysmgr_ss`/LV1) in RAM so the netemu partition can reach the
  optical drive, accepting the brick/power-off risk. Implementation stays on **live LV1
  RAM patches** (webMAN `peek.lv1`/`poke.lv1`, reboot-recoverable); still flag
  and stop before any actual `/dev_flash` / `/dev_flash2` write (permanent brick
  risk). See docs/FIRMWARE_ROUTE_PLAN.md.
- **Claude only.** No external agents (Codex, agy, opencode) — all cancelled by the
  owner 2026-12-20. Do every build, RE and web search inline yourself. Never launch
  `codex exec`, `agyp`, or any other delegated agent.
- **Hard-freeze / power-off recovery loop (UPDATED 2026-11-25, now unattended):**
  follow docs/AUTOMATION.md. On evidence of power-off or freeze run
  `python tools/ps3_auto.py recover` (30 s AC cut; `/dev_hdd0/autoexec.bat`
  re-arms syscall 377 every boot, so AC restore auto-boots the console, PROVEN
  3/3). Notify the owner only if it exits 2 (plug not on) or 3 (no boot in
  180 s). Never delete autoexec.bat. The Tapo P115 reports live wattage — use
  it to tell console on vs off (XMB ~73 W). The 5 s
  `ps3_power_manager.py recover` cycle is too short; BT wake is unreliable
  after an abrupt cut. Screen: `ps3_auto.py grab` (auto-unmutes the capture
  card); buttons: `tools/ps3_bt_pad.py`.
- **A netemu probe that opens the optical drive is NOT fail-open.** After any
  such test, restore the stock netemu (installer) BEFORE any further PS2 launch,
  because without the live A+B patches the probe powers the console off again.
- **Stuck/confusing XMB during a live-poke session → just restart the console**
  (owner, 2026-12-04). When XMB is in a confusing or stuck state — screensaver
  black grab (`mean<10`), lost navigation, half-applied/armed pokes, no expected
  disc icon — do NOT fumble through BT-pad navigation. Run
  `python -I tools/ps3_auto.py restart` (webMAN `/restart.ps3`, waits for XMB,
  falls back to servo/plug recover if webMAN is unresponsive). A reboot clears
  ALL live LV1/LV2 RAM pokes (record repoint, Mechanism A hook) and returns
  clean stock, so re-apply pokes from scratch after it comes back.
- **Liveness detection:** use webMAN **HTTP** (`http://192.168.0.169/`) plus the
  Tapo plug wattage to tell console state — NOT FTP (FTP gave false "no return"
  and caused a needless plug cycle of a live console). A healthy PS2 run makes
  HTTP go offline then return; the on-HDD snapshot file is the ground truth that
  a clean PS2 run completed. **Confirm the console is actually OFF (HTTP down AND
  low wattage, or owner says so) BEFORE any smart-plug cycle.**
- **No snapshot written does NOT mean the probe's drive logic failed.** It usually
  means the console FROZE or `ps2_netemu` never launched at all. Verify the launch
  happened BEFORE interpreting a missing snapshot: HTTP must go OFFLINE during the
  run (netemu took over) then return; `ps3_auto.py grab` must show the game/netemu,
  not a black/XMB screen (`mean<10` = black = not launched/stuck). `play.ps3`
  returning 200 only means webMAN ACCEPTED the request, NOT that netemu booted. If
  HTTP never dropped and the screen is black, the game did not launch — fix the
  launch (disc state, carrier, mount), do not blame the probe or draw drive/bus
  conclusions from the missing snapshot.
