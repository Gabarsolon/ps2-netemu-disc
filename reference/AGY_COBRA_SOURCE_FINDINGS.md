# Cobra & Public CFW / LV1 Source Findings: GameOS PS2 Disc Recognition & Authentication

> **Scope & Sourcing Rule:** All code excerpts, struct definitions, and behavioral conclusions in this report are extracted exclusively from public open-source PS3 CFW, homebrew, and Linux repositories inspected directly, plus public web search references. No local private files or reverse-engineered proprietary binaries are cited.

---

## Executive Corrections to Prior Assumptions

Inspecting the actual public C source trees resolves four critical discrepancies against common assumptions:

1. **`emu_disc_auth` (syscall `864` hook) does NOT build or send a VUART packet itself.** In Cobra (`Cobra-PS3`), Mamba, and PS3HEN, `emu_disc_auth` is a conditional post-call hook (`LV2_HOOKED_FUNCTION_COND_POSTCALL_2`) on Sony's `SYS_SS_SEC_HW_FRAMEWORK` (`864`). It selectively short-circuits PSX/control calls, wraps `(0x5004, 0x29)` with `fake_reinsert()` if `could_not_read_disc != 0`, and otherwise returns `DO_POSTCALL` so Sony's LV2 handler builds and sends the Storage Manager packet.
2. **SS `0x5004` targets VUART port `10` (Dispatcher Manager / `dispmgr`), NOT VUART port `2` (`sysmgr`).** Public `ps3vuart-tools`, `ps3dm-utils`, and `ps3linux-patches` (`0070-ps3dispmgr.patch`) show `SS_FID_SM = 0x5000` / `SS_PID_SM_DRIVE_AUTH = 0x5004` is framed with a `0x10`-byte DM header + `0x28`-byte SS header + `0x08`-byte `param` (`64` / `0x40` bytes total) and transmitted over **VUART port `10`** (`PS3_MATCH_ID_DISP_MANAGER` / `VUART_PORT_DISPMGR`), not port `2` (`VUART_PORT_SYSMGGR`).
3. **Genuine pressed PS2 discs (`0xFF60` / `0xFF61`) do NOT rely on `is_psx()`, and `0x46` zeroes the entire response buffer without hitting the drive.** The BD drive's insert event (`event == 3`) already reports `0xFF60` (`DEVICE_TYPE_PS2_CD`) or `0xFF61` (`DEVICE_TYPE_PS2_DVD`); `is_psx()` is only invoked for raw recordable discs (`DEVICE_TYPE_CD = 0x08` or `DEVICE_TYPE_DVD = 0x10`). For `SCSI_CMD_GET_CONFIGURATION` (`0x46`), Cobra intercepts `STORAGE_COMMAND_NATIVE`, executes `memset(outdata, 0, outlen); return 1;`, and skips `DO_POSTCALL` completely.
4. **Cobra `stage2` does NOT issue `0x1B`, `0xBB`, `0x43`, or `0xAD` on physical disc insert, and `0x4b` does not exist in public CFW/SS code.** Those SCSI CDBs are issued by GameOS/VSH or homebrew (or emulated in ISO mode), while public `0x5004` sub-operations are only `0x01`, `0x29`, and `0x46` (zero hits for a `0x4b` auth sub-op across all inspected public repos).

---

## 1. `emu_disc_auth` (Syscall `864`) & the Underlying `0x5004` VUART Message

### 1.1 Cobra's `emu_disc_auth` Syscall `864` Hook

Cobra registers `emu_disc_auth` as a conditional LV2 syscall hook in `storage_ext_patches()`:

- **File:** `8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c` ([GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c#L3854-L3855))
- **Syscall constant:** `8.5/4.93/EVILNAT/PEX/SRC/lv2/include/lv2/syscall.h` ([GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/lv2/include/lv2/syscall.h#L600-L601))

```c
// stage2/storage_ext.c:3854-3855
	// SS function
	hook_function_with_cond_postcall(get_syscall_address(SYS_SS_SEC_HW_FRAMEWORK), emu_disc_auth, 2);

// lv2/include/lv2/syscall.h:600-601
#define SYS_SS_SEC_HW_FRAMEWORK										864	// storage_manager_if (Interface) auth psx disc: 0x5004, 1. auth ps3 disc: 0x5007, in/out buffer of 0x18 bytes
																		// return to normal : 0x5004, 0x29
```

**Exact `emu_disc_auth` function body** (`8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c:2584-2640`, [GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c#L2584-L2640)):

```c
LV2_HOOKED_FUNCTION_COND_POSTCALL_2(int, emu_disc_auth, (uint64_t func, uint64_t param))
{
	DPRINTF("Disc auth: %lx %lx (process: %s)\n", func, param, get_process_name(get_current_process_critical()));

	if (func == 0x5004)
	{
		uint32_t param5004 = param;

		if (param5004 == 1) /* Auth psx disc */
		{
			if (vsh_process && get_current_process_critical() == vsh_process && effective_disctype == DEVICE_TYPE_PSX_CD)
			{
				// Just bypass auth and leave current 0x29 profile
				return SUCCEEDED;
			}
		}
		else if (param5004 == 0x29)
		{
			if (vsh_process && get_current_process_critical() == vsh_process)
			{
				if (could_not_read_disc)
				{
					could_not_read_disc = 0;
					mutex_lock(mutex, 0);

					int ret = call_hooked_function_2(emu_disc_auth, func, param); // Recursive!
					if (ret == 0)
						fake_reinsert(get_disc_type());

					mutex_unlock(mutex);
					return ret;
				}
			}
		}
	}
	else if (func == 0x5007)
	{
		if (param == 0x43)
			return SUCCEEDED;

		if (( (emu_ps3_rec && disc_emulation == EMU_OFF) || disc_emulation == EMU_PS3) && real_disctype != DEVICE_TYPE_PS3_BD)
		{
			static int inloop = 0;

			if (!inloop)
			{
				inloop = 1;
				call_hooked_function_2(emu_disc_auth, func, param); // Recursive!
				return SUCCEEDED; /* return 0 regardless of result */
			}
			else
				inloop = 0;
		}
	}

	return DO_POSTCALL;
}
```

**Matching implementations in sibling CFW repos:**
- `aldostools/Mamba` `stage2/storage_ext.c:2668-2735` ([GitHub](https://github.com/aldostools/Mamba/blob/master/stage2/storage_ext.c#L2668-L2735)): identical logic, except adding `if (!vsh_process) vsh_process = get_vsh_process(); //NzV` before each `vsh_process` check (`:2680`, `:2689`).
- `PS3Xploit/PS3HEN` `payload/storage_ext.c:2922-2987` ([GitHub](https://github.com/PS3Xploit/PS3HEN/blob/master/payload/storage_ext.c#L2922-L2987)): identical logic (`return 0` in place of `return SUCCEEDED`).
- `Joonie86/CobraUSB` `USB/stage2/storage_ext.c:2192-2257` ([GitHub](https://github.com/Joonie86/CobraUSB/blob/master/USB/stage2/storage_ext.c#L2192-L2257)): identical `0x5004` handling.

### 1.2 Userland / Homebrew Callers (`webMAN-MOD` and `IRISMAN`)

- `aldostools/webMAN-MOD` — `cobra/storage_ext.h:107-111` ([GitHub](https://github.com/aldostools/webMAN-MOD/blob/master/cobra/storage_ext.h#L107-L111)) & `cobra/cobra.c:725-749` ([GitHub](https://github.com/aldostools/webMAN-MOD/blob/master/cobra/cobra.c#L725-L749)):

```c
// cobra/storage_ext.h:107-111
static int sys_ss_disc_auth(u64 func, u64 param)
{
	system_call_2(864, func, param);
	return (int)p1;
}

// cobra/cobra.c:725-749
int cobra_disc_auth(void)
{
	unsigned int real_disctype;
	int ret;

	ret = sys_storage_ext_get_disc_type(&real_disctype, NULL, NULL);
	if (ret)
		return ret;

	if (real_disctype == 0)
		return ENODEV;

	if (real_disctype == DEVICE_TYPE_PS3_BD || real_disctype == DEVICE_TYPE_PS3_DVD)
	{
		static u8 buf[1024]; _memset(buf, sizeof(buf));

		sys_ss_disc_auth(0x5007, (u64)(u32)buf);
	}
	else
	{
		sys_ss_disc_auth(0x5004, 0x29);
	}

	return 0;
}
```

- `aldostools/IRISMAN` — `include/storage.h:199-226` ([GitHub](https://github.com/aldostools/IRISMAN/blob/master/include/storage.h#L199-L226)):

```c
static inline int sys_storage_reset_bd(void)
{
    lv2syscall2(864, 0x5004, 0x29);
    return_to_user_prog(int);
}

static inline int sys_storage_authenticate_bd(void)
{
    lv2syscall2(864, 0x5004, 0x46);
    return_to_user_prog(int);
}

static inline int sys_storage_ctrl_bd(int _func)
{
    uint64_t func[0x18/8];
    func[0]= (uint64_t) _func;

    lv2syscall2(864, 0x5007, (uint64_t) &func[0]);
```

### 1.3 Underlying VUART Service, Port, Packet Structs, and Field Offsets (`0x5004`, `0x5005`, `0x5007`)

Because `emu_disc_auth` returns `DO_POSTCALL` to let Sony's LV2 `sys_ss_sec_hw_framework` execute natively, the actual VUART wire format sent to the Security Subsystem (`ss`) is documented in Cobra's own `lv1/include/lv1/ss.h`, Linux's `ps3-disp-manager` patch (`0070-ps3dispmgr.patch`), Mamba's `ps2emu/vuart.h`, and the open-source `ps3dm` tools (`ps3linux-ps3vuart-tools`, `ps3dm-utils`):

- **VUART Port Number:** **Port `10` (`VUART_PORT_DISPMGR` / `/dev/ps3dispmngr`)**, NOT `sysmgr` port `2`.
  - `aldostools/Mamba` `PS2_EMU/ps2emu/include/ps2emu/vuart.h:6-8` ([GitHub](https://github.com/aldostools/Mamba/blob/master/PS2_EMU/ps2emu/include/ps2emu/vuart.h#L6-L8)):
    ```c
    #define VUART_PORT_AV		0
    #define VUART_PORT_SYSMGGR	2
    #define VUART_PORT_DISPMGR	10
    ```
  - `CheezeCake/ps3linux-patches` `0070-ps3dispmgr.patch:20-24, 95-110, 232, 313-319` ([GitHub](https://github.com/CheezeCake/ps3linux-patches/blob/master/0070-ps3dispmgr.patch#L95-L110)):
    ```c
     * vuart - An inter-partition data link service.
     *  port 0: PS3 AV Settings.
     *  port 2: PS3 System Manager.
     *  port 10: PS3 Dispatcher Manager.
    ...
    	if (laid == 0x1070000002000001ul) {
    		port_number = 10;
    		result = ps3_setup_vuart_device(PS3_MATCH_ID_DISP_MANAGER,
    			port_number);
    	}
    ```
    (`ps3_disp_manager_write` calls `ps3_vuart_write(ps3dm->dev, buf, count)` on port 10.)
  - `sguerrini97/ps3linux-ps3vuart-tools` `ps3dm/ps3dm.c:47-51` ([GitHub](https://github.com/sguerrini97/ps3linux-ps3vuart-tools/blob/master/ps3dm/ps3dm.c#L47-L51)): `.device = "/dev/ps3dispmngr"`.

- **Cobra `ss.h` IDs & SS structs** (`Cobra-PS3` `lv1/include/lv1/ss.h:28-35, 77-85, 121-140`, [GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/lv1/include/lv1/ss.h#L28-L140)):

```c
#define SS_FID_SM								0x5000
#define SS_PID_SM_SET_ENCDEC_KEY				0x5001
#define SS_PID_SM_SET_DEL_ENCDEC_KEY			0x5002
#define SS_PID_SM_GET_RND_NUMBER				0x5003
#define SS_PID_SM_DRIVE_AUTH					0x5004
#define SS_PID_SM_PS2_DISC_AUTH					0x5005
#define SS_PID_SM_GET_VERSION					0x5006
#define SS_PID_SM_DRIVE_CTRL					0x5007
...
struct ss_header
{
	u64 packet_id;
	u64 function_id;
	u32 retval;
	u8 res[4];
	u64 laid;
	u64 paid;
};
...
struct ss_sm_drive_auth 
{
	u64 param;
};

struct ss_sm_ps2_disc_auth 
{
	u8 field0[56];
};

struct ss_sm_get_version 
{
	u8 field0[8];
};

struct ss_sm_drive_ctrl 
{
	u64 param;
	u8 field8[16];
};
```

- **Full Dispatcher Manager + SS `0x5004` Packet Construction** (`sguerrini97/ps3linux-ps3vuart-tools` `ps3dm/ps3dm_msg.h:82-98, 164-169, 241-259`, [GitHub](https://github.com/sguerrini97/ps3linux-ps3vuart-tools/blob/master/ps3dm/ps3dm_msg.h#L82-L169); `ps3dm/sm/cmd_sm_drive_auth.c:37-74`, [GitHub](https://github.com/sguerrini97/ps3linux-ps3vuart-tools/blob/master/ps3dm/sm/cmd_sm_drive_auth.c#L37-L74)):

```c
// ps3dm/ps3dm_msg.h
struct ps3dm_header {
	uint32_t tag;
	uint32_t fid;			/* enum ps3dm_function_packet */
	uint32_t payload_length;
	uint32_t reply_length;
};

struct ps3dm_ss_header {
	uint64_t pid;			/* enum ps3dm_function_packet */
	uint64_t fid;			/* enum ps3dm_function_packet */
	uint32_t status;
	uint8_t res[4];
	uint64_t laid;
	uint64_t paid;
};

struct ps3dm_sm_drive_auth {
	struct ps3dm_header dm_hdr;
	struct ps3dm_ss_header ss_hdr;
	/* in */
	uint64_t arg;
};

static inline void
ps3dm_init_header(struct ps3dm_header *hdr, uint32_t tag, uint32_t fid,
    uint32_t payload_length, uint32_t reply_length)
{
	hdr->tag = tag;
	hdr->fid = fid;
	hdr->payload_length = payload_length;
	hdr->reply_length = reply_length;
}

static inline void
ps3dm_init_ss_header( struct ps3dm_ss_header *hdr, uint64_t pid,
    uint64_t laid, uint64_t paid)
{
	hdr->pid = pid;
	hdr->fid = PS3DM_FID(pid);
	hdr->laid = laid;
	hdr->paid = paid;
}

// ps3dm/sm/cmd_sm_drive_auth.c:37-74
int
cmd_sm_drive_auth_exec(int cmdc, struct cmd **cmdv, int argc, char **argv)
{
	struct ps3dm_sm_drive_auth drive_auth;
	uint64_t arg, laid, paid;
	char *endptr;
	int ret;

	arg = strtoull(argv[0], &endptr, 0);
	if (*endptr != '\0')
		return (CMD_EINVAL);

	laid = opts.laid_valid ? opts.laid : 0x1070000002000001ull;
	paid = opts.paid_valid ? opts.paid : 0x10700003ff000001ull;

	ps3dm_init_header(&drive_auth.dm_hdr, 1, PS3DM_FID_SM,
	    sizeof(drive_auth) - sizeof(struct ps3dm_header),
	    sizeof(drive_auth) - sizeof(struct ps3dm_header));
	ps3dm_init_ss_header(&drive_auth.ss_hdr, PS3DM_PID_SM_DRIVE_AUTH,
	    laid, paid);
	drive_auth.arg = arg;

	ret = dev_write(&drive_auth, sizeof(drive_auth));
...
```

Matching `cmd_drive_auth` & `cmd_ps2_disc_auth` in `nevik-xx/ps3dm-utils` (`ps3dm-utils/ps3dm_sm.c:29-31, 68-73, 333-428`, [GitHub](https://github.com/nevik-xx/ps3dm-utils/blob/master/ps3dm-utils/ps3dm_sm.c#L333-L428)):

```c
#define PS3DM_SM_LAID				0x1070000002000001ull
#define PS3DM_SM_PAID				0x10700003ff000001ull
...
		"	drive_auth PARAM			Authenticates BD drive\n"
		"		PARAM:\n"
		"			0x29			Authenticates BD drive\n"
		"			0x46			Resets BD drive\n"
		"	ps2_disc_auth PARAM			Authenticates PS2 disc\n"
```

#### Exact Wire Layout of `ps3dm_sm_drive_auth` (`0x5004`, `64` / `0x40` bytes, big-endian)

| Wire Offset | Size | Struct Field (`ps3dm_msg.h` / `ss.h`) | Value Sent for `(0x5004, 0x29)` |
|---|---:|---|---|
| `0x00` | 4 | `dm_hdr.tag` (`request_id`) | `1` (or caller sequence tag) |
| `0x04` | 4 | `dm_hdr.fid` (`function_id`) | `0x00005000` (`PS3DM_FID_SM` / `SS_FID_SM`) |
| `0x08` | 4 | `dm_hdr.payload_length` (`request_size`) | `0x00000030` (`48` bytes = `0x28 + 0x08`) |
| `0x0C` | 4 | `dm_hdr.reply_length` (`response_size`) | `0x00000030` (`48` bytes = `0x28 + 0x08`) |
| `0x10` | 8 | `ss_hdr.pid` (`packet_id`) | `0x0000000000005004` (`SS_PID_SM_DRIVE_AUTH`) |
| `0x18` | 8 | `ss_hdr.fid` (`function_id`) | `0x0000000000005000` (`SS_FID_SM`) |
| `0x20` | 4 | `ss_hdr.status` (`retval`) | `0` on send; SS status code on reply |
| `0x24` | 4 | `ss_hdr.res[4]` | `0x00000000` |
| `0x28` | 8 | `ss_hdr.laid` | `0x1070000002000001` (GameOS / permitted LPAR LAID) |
| `0x30` | 8 | `ss_hdr.paid` | `0x10700003ff000001` |
| `0x38` | 8 | `arg` (`ss_sm_drive_auth.param`) | `0x0000000000000029` (`0x29` auth/normal profile; `0x46` reset; `1` PSX) |

*(Note: For `0x5005` `SS_PID_SM_PS2_DISC_AUTH`, `dm_hdr` lengths become `0x28 + 0x38 = 0x60` (`96` bytes) and the trailing body at `0x38` is `u8 field0[56]`, total `112` / `0x70` bytes; for `0x5007` `SS_PID_SM_DRIVE_CTRL`, the trailing body is `u64 param` + `u8 field8[16]` = `0x18` bytes (`dm_hdr` lengths `0x28 + 0x18 = 0x40`, total `80` / `0x50` bytes), matching `lv2/syscall.h:600`.)*

**Confidence Note (Item 1):** **High (Directly verified in public source code).** Every line of Cobra's `emu_disc_auth`, syscall `864`, Mamba/PS3HEN/CobraUSB variants, webMAN-MOD/IRISMAN callers, `ss.h`, `vuart.h` (`VUART_PORT_DISPMGR = 10`), `0070-ps3dispmgr.patch`, and `ps3vuart-tools`/`ps3dm-utils` was read verbatim. Only note: Sony's closed-source LV2 `sys_ss_sec_hw_framework` implementation itself is not public source; the wire packet construction comes from public `ps3vuart-tools` / `ps3dm-utils` matching Cobra's `lv1/include/lv1/ss.h` headers byte-for-byte.

---

## 2. `is_psx()`, `process_disc_insert()`, and LV1 Sector Reads (`0xFF60` / `0xFF61` Path)

### 2.1 How Cobra Distinguishes Genuine PS2 Discs vs Burned Discs

In `Cobra-PS3` `stage2/storage_ext.c:1410-1498` ([GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c#L1410-L1498)) and `lv2/include/lv2/storage.h:32-42` ([GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/lv2/include/lv2/storage.h#L32-L42)):

```c
// lv2/include/lv2/storage.h:34-42
#define DEVICE_TYPE_PS2_CD				0xFF60
#define DEVICE_TYPE_PS2_DVD				0xFF61
#define DEVICE_TYPE_PSX_CD				0xFF50
...
#define DEVICE_TYPE_DVD					0x10 /* DVD-ROM, DVD+-R, DVD+-RW etc */
#define DEVICE_TYPE_CD					0x08 /* CD-ROM, CD-DA, CD-R, CD-RW, etc */
```

```c
// stage2/storage_ext.c:1410-1498
void process_disc_insert(uint32_t disctype)
{
	could_not_read_disc = 0;
	real_disctype = disctype;
	effective_disctype = real_disctype;
	fake_disctype = 0;
	emu_ps3_rec = 0;

	DPRINTF("real disc type = %x\n", real_disctype);

	switch (disc_emulation)
	{
...
		case EMU_OFF:
			if (real_disctype == DEVICE_TYPE_CD)
			{
				int psx_type = is_psx(1);

				if (psx_type == 1)
				{
					// PSX CD-R support
					fake_disctype = effective_disctype = DEVICE_TYPE_PSX_CD;
				}
				else if (psx_type == 2)
				{
					// PS2 CD-R support
					fake_disctype = effective_disctype = DEVICE_TYPE_PS2_CD;
				}
			}
			else if (real_disctype == DEVICE_TYPE_DVD)
			{
				if (is_psx(0))
				{
					/*if(color_disc)
						fake_disctype = effective_disctype = DEVICE_TYPE_PS2_CD;						
					else*/
						fake_disctype = effective_disctype = DEVICE_TYPE_PS2_DVD;
				}
			}

			// PS3 DVD-R/BD-R support
			if(real_disctype && real_disctype != DEVICE_TYPE_PS3_BD && fake_disctype == 0 && is_psx(3))
			{
				fake_disctype = effective_disctype = DEVICE_TYPE_PS3_BD;
				emu_ps3_rec = 1;
			}

		break;
	}

	DPRINTF("effective disc type = %x, fake disc type = %x\n", effective_disctype, fake_disctype);
}
```

**Key behavior on `0xFF60` / `0xFF61` vs `0x08` / `0x10`:**
- When a **genuine pressed PS2 disc** is inserted, LV2 storage event `3` delivers `disctype == DEVICE_TYPE_PS2_CD` (`0xFF60`) or `DEVICE_TYPE_PS2_DVD` (`0xFF61`) directly from the BD drive / storage event.
- `process_disc_insert()` therefore **does NOT call `is_psx(1)` or `is_psx(0)`** for `0xFF60`/`0xFF61`. It keeps `effective_disctype = real_disctype` (`0xFF60`/`0xFF61`), `fake_disctype = 0`, and only runs `is_psx(3)` (to check for burned `PS3VOLUME`/`PlayStation3`/`PS3_GAME` media, which fails and leaves `fake_disctype == 0`).
- `is_psx(1)` / `is_psx(0)` are ONLY used to promote raw `DEVICE_TYPE_CD` (`0x08`) or `DEVICE_TYPE_DVD` (`0x10`) burned backups into `0xFF50`, `0xFF60`, or `0xFF61`.

### 2.2 Exact `is_psx()` Implementation and ISO9660 Checks

`8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c:1334-1408` ([GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c#L1334-L1408)):

```c
int is_psx(int check_ps2)
{
	uint8_t *buf;
	int result;
	int ret = 0;

	if (page_allocate_auto(NULL, 2048, 0x2F, (void **)&buf) == 0)
	{
		result = read_real_disc_sector(buf, 0x10, 1, 3);

		if (result == 0)
		{
			// Check if it is a burned PS3 disk (deank)
			if(check_ps2 == 3)
			{
				ret = (memcmp(buf + 1, "CD001", 5) == 0 && memcmp(buf + 0x28, "PS3VOLUME", 9) == 0);
				if(!ret)
				{
					result = read_real_disc_sector(buf, 0x01, 1, 3);
					ret = (memcmp(buf, "PlayStation3", 12) == 0);
					if(!ret)
					{
						// AV: check for PS3_GAME folder if disc was burned with a generic tool
						result = read_real_disc_sector(buf, 0x14, 1, 3); // 0xA000
						for(uint8_t i = 0x12; i < 0x40; i++)
						{
							ret = (memcmp(buf + i, "PS3_GAME", 8) == SUCCEEDED);
							if(ret)
								break;
						}
					}
				}

				page_free(NULL, buf, 0x2F);
				return ret;
			}

			// Probably not the best way to say if a disc is psx...
			ret = (memcmp(buf + 1, "CD001", 5) == 0 && memcmp(buf+8, "PLAYSTATION ", 12) == 0);
			if (ret && check_ps2)
			{
				// Check for ps2, we need to read SYSTEM.CNF
				if (read_real_disc_sector(buf, *(uint32_t *)&buf[0x9C + 6], 1, 2) == 0)
				{
					uint8_t *p = buf;

					while (((p + p[0]) < (buf+2048)) && (p[0] != 0))
					{
						if (p[0x20] == 12 && memcmp(p + 0x21, "SYSTEM.CNF;1", 12) == 0)
						{
							if (read_real_disc_sector(buf, *(uint32_t *)&p[6], 1, 2) == 0)
							{
								if (memcmp(buf, "BOOT2", 5) == 0)
								{
									// It is ps2
									ret = 2;
								}
							}

							break;
						}

						p += p[0];
					}
				}
			}
		}
		else
			could_not_read_disc = 1;

		page_free(NULL, buf, 0x2F);
	}

	return ret;
}
```

**What `is_psx()` reads from the disc:**
1. **LBA `0x10` (sector 16, ISO9660 PVD, 1 sector = 2048 bytes, 3 retries):** verifies `buf + 1 == "CD001"` (5 bytes) and `buf + 8 == "PLAYSTATION "` (12 bytes). If LBA `0x10` read fails, sets `could_not_read_disc = 1`.
2. **When `check_ps2 == 1` (CD `0x08`) and PVD matches:** reads the big-endian root directory extent LBA from PVD offset `0x9C + 6` (`*(uint32_t *)&buf[0x9C + 6]`, 1 sector, 2 retries), iterates ISO9660 directory records (`p += p[0]`) for `p[0x20] == 12 && memcmp(p + 0x21, "SYSTEM.CNF;1", 12) == 0`, reads its extent LBA (`*(uint32_t *)&p[6]`, 1 sector, 2 retries), and checks `memcmp(buf, "BOOT2", 5) == 0` -> returns `2` (PS2 CD `0xFF60`) instead of `1` (PSX CD `0xFF50`).
3. **When `check_ps2 == 0` (DVD `0x10`):** only checks `"CD001"` + `"PLAYSTATION "` at LBA `0x10` -> if nonzero, `process_disc_insert()` sets `DEVICE_TYPE_PS2_DVD` (`0xFF61`).

### 2.3 Exact LV1 Storage Calls Used (No Direct ATAPI CDB in `is_psx`)

`is_psx()` does **not** issue raw ATAPI CDBs directly; it calls `read_real_disc_sector()` -> `CMD_READ_DISC` -> `process_read_disc_cmd()` -> `lv1_stor_wrapper_*`, which uses LV1 hypercalls `245` (`lv1_storage_read`), `254` (`lv1_storage_check_async_status`), `91` (`lv1_get_repository_node_value`), and `174..177` (`lv1_*_device_dma_region`):

- `stage2/storage_ext.c:766-803` ([GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c#L766-L803)) & `:1299-1332` ([GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c#L1299-L1332)):

```c
int process_read_disc_cmd(ReadDiscCmd *cmd)
{
	lv1_stor_wrapper_var var;
	u64 dma_lpar;
	void *dma;
	int ret;

	// reasons to use lv1 calls here over lv2 storage functions
	// 1: this function may be called when lv2 storage functions haven't yet received the bdvd ready event, and thus, they don't work.
	// 2: this will read the real disc even with iso mounted, it may be useful in the future.

	ret = page_allocate_auto(NULL, 4096, 0x2F, &dma);
	memset(dma, 0x5B, 4096);

	if (ret == 0)
	{
		ret = kernel_ea_to_lpar_addr(dma, &dma_lpar);
		if (ret == 0)
		{
			suspend_intr();
			uint64_t state = spin_lock_irqsave();

			ret =  lv1_stor_wrapper_open(LV1_BDVD_DEV_ID, dma, dma_lpar, 12, &var);
			if (ret == 0)
			{
				ret = lv1_stor_wrapper_read(&var, 0, cmd->start_sector, cmd->sector_count, 0x2, cmd->buf);
				lv1_stor_wrapper_close(&var);
			}

			spin_unlock_irqrestore(state);
			resume_intr();
		}

		page_free(NULL, dma, 0x2F);
	}

	return ret;
}
```

```c
static int read_real_disc_sector (void *buf, uint64_t lba, uint32_t size, int retries)
{
	ReadDiscCmd cmd;
	int ret = -1;

	cmd.buf = buf;
	cmd.start_sector = lba;
	cmd.sector_count = size;

	for (int i = 0; i < retries && ret != 0; i++)
	{
		if (0/*!loop*/)
		{
			event_t event;

			event_port_send(command_port, CMD_READ_DISC, (uint64_t)&cmd, 0);
			if (event_queue_receive(result_queue, &event, 0) == 0)
				ret = (int)(int64_t)event.data1;
		}
		else
			ret = process_read_disc_cmd(&cmd);

		if (ret == 0)
		{
			// Even when we cannot really read the disc, we are reported success, do a lame check here:
			if (*(uint32_t *)buf == 0x5B5B5B5B)
				ret = -1;
		}
	}

	return ret;
}
```

- `lv1/include/lv1/stor.h:6-7` ([GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/lv1/include/lv1/stor.h#L6-L7)) & `lv1/src/stor.c:12-68` ([GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/lv1/src/stor.c#L12-L68)):

```c
// lv1/include/lv1/stor.h:6-7
#define LV1_FLASH_DEV_ID	1
#define LV1_BDVD_DEV_ID		2

// lv1/src/stor.c:12-68
#define STOR_BUS_ID 	4

int lv1_stor_wrapper_open(u64 dev_id, void *dma_buf, u64 dma_buf_lpar_addr, u64 dma_size_log, lv1_stor_wrapper_var *stor_var)
{
	u64 dma_bus_addr, v2;
	int result;

	result = map_dma_mem(STOR_BUS_ID, dev_id, (void *)dma_buf_lpar_addr, (1 << dma_size_log), &dma_bus_addr);	
	if (result != 0)
		return result;	
	
	result = lv1_get_repository_node_value(PS3_LPAR_ID_PME, FIELD_FIRST("bus", STOR_BUS_ID), FIELD("dev", dev_id), FIELD("blk_size", 0), 0, &stor_var->block_size, &v2);
	if (result != 0)
	{
		unmap_dma_mem(STOR_BUS_ID, dev_id, dma_bus_addr, dma_size_log);		
		return result;
	}
	
	stor_var->dev_id = dev_id;
	stor_var->dma = dma_buf;
	stor_var->dma_lpar_addr = dma_buf_lpar_addr;
	stor_var->dma_size_log = dma_size_log;
	stor_var->dma_bus_addr = dma_bus_addr;
	
	return 0;
}

int lv1_stor_wrapper_read(lv1_stor_wrapper_var *stor_var, u64 region_id, u64 start_sector, u64 num_sectors, u64 flags, void *data)
{
	u64 tag, status;
	int result;

	result = lv1_storage_read(stor_var->dev_id, region_id, start_sector, num_sectors,
		flags, stor_var->dma_lpar_addr, &tag);
	if (result != 0)
		return result;

	for (;;)
	{
		result = lv1_storage_check_async_status(stor_var->dev_id, tag, &status);
		if (result != 0)
			continue;

		if (status == 0)
			break;
	}

	memcpy(data, stor_var->dma, stor_var->block_size * num_sectors);	

	return 0;
}
```

### 2.4 Note on ATAPI `0xFF60` / `0xFF61` Translation Inside `ps2_gxemu` / `ps2_hwemu`

Unlike GameOS `storage_ext.c`, Cobra's PS2 emulator payloads for optical-capable consoles (`ps2_gxemu` and `ps2_hwemu`, NOT `ps2_netemu`) DO intercept raw ATAPI `GET CONFIGURATION` (`0x46`) inside `post_process_scsi_cmd_optical()` (`ps2emu_stage2/common/common.c:706-722`, [GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/ps2emu_stage2/common/common.c#L706-L722)) to rewrite `0x08` -> `0xFF60` and `0x10` -> `0xFF61` for optical backups:

```c
static INLINE int post_process_scsi_cmd_optical(uint8_t *cmd, uint8_t *out, uint64_t outlen)
{
	switch (cmd[0])
	{
		case SCSI_CMD_GET_CONFIGURATION:
		{
			device_type = *(uint16_t *)&out[6]; // Real device type

			DPRINTF("Device type %x\n", device_type);

			if (device_type == DEVICE_TYPE_CD)			
				*(uint16_t *)&out[6] = DEVICE_TYPE_PS2_CD;			
			else if (device_type == DEVICE_TYPE_DVD)			
				*(uint16_t *)&out[6] = DEVICE_TYPE_PS2_DVD;			

			break;
		}
```

**Confidence Note (Item 2):** **High (Directly verified in public source code).** All `is_psx()`, `process_disc_insert()`, `process_read_disc_cmd()`, `lv1_stor_wrapper_*`, and `post_process_scsi_cmd_optical()` code bodies were read verbatim.

---

## 3. GET CONFIGURATION (SCSI `0x46`) Region Bypass ("Region Zeroing")

### 3.1 Exact Cobra Code (`process_cmd` + Command Hooks)

In `Cobra-PS3` `stage2/storage_ext.c:2418-2476` ([GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c#L2418-L2476)) and `:2479-2524` ([GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c#L2479-L2524)):

```c
		case STORAGE_COMMAND_NATIVE:
		{
			uint8_t cmd = *(uint8_t *)indata;

			if ((effective_disctype == DEVICE_TYPE_PSX_CD || effective_disctype == DEVICE_TYPE_PS2_CD
				|| effective_disctype == DEVICE_TYPE_PS2_DVD) && cmd == SCSI_CMD_GET_CONFIGURATION)
			{
				// Region bypass on original psx/ps2 disc
				memset(outdata, 0, outlen);
				return 1;
			}
```

Called from both `emu_storage_send_device_command` and `emu_sys_storage_async_send_device_command`:

```c
LV2_HOOKED_FUNCTION_COND_POSTCALL_7(int, emu_storage_send_device_command, (device_handle_t device_handle, unsigned int command, void *indata, uint64_t inlen, void *outdata, uint64_t outlen, uint64_t *unkret))
{
	uint64_t device;
	int ret = DO_POSTCALL;

	if (get_handle_device(device_handle, &device) == 0)
	{
		if (device == BDVD_DRIVE)
		{
			mutex_lock(mutex, 0);

			int tri = process_cmd(command, indata, inlen, outdata, outlen);

			if (tri > 0)
				ret = 0;
			else if (tri < 0)
				ret = tri;

			mutex_unlock(mutex);
		}
	}

	return ret;
}
```

(`emu_sys_storage_async_send_device_command` similarly converts `tri > 0` into `ret = 0; event_port_send(async_port, param, 0, 0);` without returning `DO_POSTCALL`.)

**How it works and why:**
- **No `0x46` CDB is sent to the BD drive.** Because `process_cmd()` returns `1` (`tri > 0`), both LV2 device-command hooks return `0` immediately and **never execute `DO_POSTCALL`** (`storage_send_device_command` / `sys_storage_async_send_device_command`).
- **What it modifies:** Rather than reading bytes back from the drive and patching specific offsets, Cobra calls `memset(outdata, 0, outlen)`, returning an all-zero response buffer of length `outlen`.
- **What CDB GameOS/VSH sends (from `IRISMAN` `ps3_discless.c`):** Cobra defines the standard MMC-4 GET CONFIGURATION layout in `stage2/scsi.h:162-170` ([GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/stage2/scsi.h#L162-L170)), and `aldostools/IRISMAN` `source/ps3_discless.c:104-135` ([GitHub](https://github.com/aldostools/IRISMAN/blob/master/source/ps3_discless.c#L104-L135)) captures the two `0x46` CDBs VSH sends (plus typical BDVD responses):

```c
// IRISMAN source/ps3_discless.c:104-135
u8 in_46[8]= {
    0x46, 0x01, 0xff, 0x40, 0x00, 0x00, 0x00, 0x00
};

u8 out_46[]= {
    0x00, 0x00, 0x00, 0x04, 0x00, 0x00, 0x00, 0x08, ...
};

u8 in_46b[8]= {
    0x46, 0x01, 0x00, 0x80, 0x00, 0x00, 0x00, 0x00
};

u8 out_46b[]= {
    0x00, 0x00, 0x00, 0x3c, 0x00, 0x00, 0x00, 0x08, 0x01, 0x00, 0x03, 0x00, 0x01, 0x05, 0x07, 0x04,
    0x00, 0x00, 0x00, 0x00, 0x01, 0x07, 0x0d, 0x04, 0x0c, 0x00, 0x00, 0x00, 0x01, 0x08, 0x03, 0x14,
    0x46, 0x46, 0x46, 0x46, 0x46, 0x46, 0x46, 0x46, 0x46, 0x46, 0x46, 0x46, 0x46, 0x46, 0x46, 0x46,
    0x46, 0x46, 0x46, 0x46, 0xff, 0x00, 0x03, 0x08, ...
};
```

- **Why:** Feature `0x0108` (`in_46b`, byte `2..3 = 0x00, 0x80`) returns the PlayStation disc media serial / region descriptor (`FF...FF` / region bytes), while `0xFF40` (`in_46`) returns current profile (`bytes 6..7`). Returning all-zeros suppresses the drive's PlayStation region feature descriptor in GameOS so out-of-region original PS1/PS2 discs are not rejected by VSH/GameOS checks (paired with `modulespatch.c` `ps_region_error_offset` NOP and `dvd_video_region_check_offset` `LI(R3, 1)`).

**Confidence Note (Item 3):** **High (Directly verified in public source code).** Cobra's `process_cmd` (`0x46`), `emu_storage_send_device_command`, `emu_sys_storage_async_send_device_command`, `scsi.h`, and `IRISMAN` `ps3_discless.c` were read verbatim.

---

## 4. Full Ordered Sequence in GameOS + Accounting for `0x1B`, `0xBB`, `0x43`, `0xAD`, `0x4b`

### 4.1 Explicit Negative Findings vs Prompt Expectations

Before listing the sequence Cobra actually executes, three negative findings from the public repositories must be stated explicitly:

1. **`0x4b` auth sub-operation:** **Zero occurrences** across `xXEvilnatXx/Cobra-PS3`, `Joonie86/CobraUSB`, `aldostools/Mamba`, `PS3Xploit/PS3HEN`, `aldostools/webMAN-MOD`, `aldostools/IRISMAN`, `sguerrini97/ps3linux-ps3vuart-tools`, and `nevik-xx/ps3dm-utils` (`rg -i 0x4b` matched only PowerPC branch instructions `0x4Bxxxxxx`, ASCII `'K'`, `mulli 0x4B`, and crypto byte tables). The only public `0x5004` parameter values documented in CFW / `ps3dm` sources are `0x01` (PSX auth), `0x29` (authenticate / return BD drive to normal profile), and `0x46` (reset BD drive).
2. **`SCSI_CMD_START_STOP_UNIT` (`0x1B`):** Defined in `stage2/scsi.h:8`, **never issued by Cobra `stage2`**. Userland homebrew (`webMAN-MOD` `include/mount/eject_insert.h:79-114`, [GitHub](https://github.com/aldostools/webMAN-MOD/blob/master/include/mount/eject_insert.h#L79-L114)) issues `0x1b` with `atapi_cmnd[4] = 0x02` (eject) or `0x03` (load/start) via `SC_STORAGE_INSERT_EJECT` (`616`, command `1`):
   ```c
   atapi_cmnd[0x00] = 0x1b; // OPERATION CODE (1Bh)
   atapi_cmnd[0x01] = 0x01; // IMMED (Immediate) bit
   atapi_cmnd[0x04] = 0x03; // LOEJ (2) + START (1) = Load Disc
   atapi_cmnd[0x23] = 0x0c;
   {system_call_7(SC_STORAGE_INSERT_EJECT, dev_id, 1, (u64)(u32) atapi_cmnd, 56, NULL, 0, NULL);}
   ```
3. **`SCSI_CMD_SET_CD_SPEED` (`0xBB`), `SCSI_CMD_READ_TOC_PMA_ATIP` (`0x43`), and `SCSI_CMD_READ_DISC_STRUCTURE` (`0xAD`):** Defined in `stage2/scsi.h:20, 44, 48`, **never issued by Cobra `stage2` when a physical PS2 disc is inserted** (`EMU_OFF`). When `EMU_OFF`, Cobra passes non-`0x46` native commands through to Sony's BDVD driver (`DO_POSTCALL`). In public sources, those CDBs appear only in:
   - `aldostools/IRISMAN/blob/master/source/ps3_discless.c:39-102` (Sony VSH/GameOS ATAPI probe sequence: `0x51` Read Disc Info, `0xBB` `{0xbb,0x00,0xff,0xff,0,0,0,0}`, `0xA4` Report Key, `0xAD` `{0xad,0x01,0,0,0,0,0,0}`, `0x43` `{0x43,0,0,0,0,0,0,0}`, `0x46` `{0x46,0x01,0xff,0x40,...}` & `{0x46,0x01,0x00,0x80,...}`), and
   - ISO emulation handlers (`storage_ext.c:1913`, `ps2emu_stage2/common/common.c:470-615`, [GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/ps2emu_stage2/common/common.c#L470-L615)).

### 4.2 Ordered Sequence in GameOS + Cobra (Boot / Disc Insert -> Readable -> Launch Attempt)

1. **Cobra Stage2 Initialization (`stage2/main.c:1128-1150`, `stage2/storage_ext.c:3804-3869`):**
   - `storage_ext_init()` ([GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c#L3804-L3817)) calls `get_ps2emu_type()` (`:2706-2719`), querying LV1 repository `"sys"/"hw"/"config"` via `lv1_get_repository_node_value` (HV call `91`); sets `ps2emu_type = PS2EMU_SW` on non-BC Slims. Creates `dispatch_thread_entry`.
   - `storage_ext_patches()` ([GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c#L3834-L3869)) installs:
     - `patch_ps2emu_entry(ps2emu_type)` (`:3757-3763`: sets `condition_ps2softemu = 1` and returns early on `PS2EMU_SW`);
     - `device_event` jump patch (`:3837`), `emu_storage_send_device_command` / `emu_sys_storage_async_send_device_command` hooks (`:3851-3852`), `emu_disc_auth` hook on syscall `864` (`:3855`), `shutdown_copy_params_patched` call patch (`:3858`), `post_cellFsUtilMount` hook (`:3861`).
2. **Pre-inserted Disc Check on `/dev_hdd0` Mount (`post_cellFsUtilMount`, `storage_ext.c:2642-2671`):**
   - On `/dev_hdd0` mount, if `real_disctype == 0`, calls `get_disc_type()` (`:2526-2555`, opens `BDVD_DRIVE` via `storage_open` and sends `STORAGE_COMMAND_GET_DEVICE_TYPE`).
   - If `0x08` (`CD`) or `0x10` (`DVD`), triggers `fake_reinsert(disctype)` (synthesizing events `4 -> 8 -> 7 -> 3`); if already `0xFF60`/`0xFF61`, calls `process_disc_insert(disctype)` directly.
3. **Physical BDVD Disc-Insert Event (`device_event`, `storage_ext.c:1500-1543`):**
   - When Sony's BDVD driver emits storage `event == 3` (`param >> 32` = drive-reported `disctype`) on `BDVD_DRIVE` (`0x101000000000006`), Cobra intercepts `event_port_send` in `device_event()`:
     ```c
     if (event == 3)
     {
         if (lock) mutex_lock(mutex, 0);
         process_disc_insert(param >> 32);
         param = (uint64_t)(effective_disctype) << 32;
         if (lock) mutex_unlock(mutex);
     }
     ```
   - Calls `process_disc_insert(disctype)`:
     - **Genuine pressed PS2 disc (`0xFF60` or `0xFF61`):** `effective_disctype` stays `0xFF60`/`0xFF61`; `is_psx(3)` reads LBA `0x10`, `0x01`, `0x14` via LV1 DMA (`lv1_storage_read`) to rule out a burned PS3 disc (`fake_disctype = 0`).
     - **Burned PS2 CD-R (`0x08`) / DVD±R (`0x10`):** calls `is_psx(1)` / `is_psx(0)` via `lv1_storage_read`; if LBA `0x10` fails (unauthenticated burned media), sets `could_not_read_disc = 1`; otherwise promotes `effective_disctype` / `fake_disctype` to `0xFF60` or `0xFF61`.
   - Forwards modified `param = ((uint64_t)effective_disctype << 32)` to GameOS/VSH via `event_port_send()`.
4. **GameOS/VSH Device Enumeration, Spin-up/Speed/Structure Queries, & `0x46` Region Bypass:**
   - VSH / GameOS opens `BDVD_DRIVE` (`SYS_STORAGE_OPEN` `600`) and executes Sony's normal optical disc identification via `SYS_STORAGE_SEND_DEVICE_COMMAND` (`604`) / `SYS_STORAGE_ASYNC_SEND_DEVICE_COMMAND` (`619`) / `SYS_STORAGE_GET_DEVICE_INFO` (`609`) (captured in `IRISMAN` `ps3_discless.c`: `STORAGE_COMMAND_GET_DEVICE_TYPE`, `0x51`, `0xBB`, `0xA4`, `0xAD`, `0x43`, `0x46`, and `0x28` reads).
   - Cobra intercepts `STORAGE_COMMAND_GET_DEVICE_TYPE` only if `fake_disctype != 0` (`:2409-2416`), and intercepts `STORAGE_COMMAND_NATIVE` `0x46` (`SCSI_CMD_GET_CONFIGURATION`) for `0xFF50`/`0xFF60`/`0xFF61`, zeroing `outdata` and returning `1` without touching the drive (`:2422-2428`). All other ATAPI commands pass through to Sony's BDVD driver when `disc_emulation == EMU_OFF`.
5. **Drive Authentication via Syscall `864` (`emu_disc_auth`, `0x5004, 0x29`):**
   - VSH (or homebrew calling `cobra_disc_auth()` / `sys_storage_reset_bd()`) invokes syscall `864(0x5004, 0x29)`.
   - Inside `emu_disc_auth()`:
     - If `could_not_read_disc == 0` (normal case on a readable genuine PS2 disc): returns `DO_POSTCALL`, so Sony's LV2 handler sends `(pid=0x5004, fid=0x5000, arg=0x29)` over Dispatcher Manager VUART port `10`.
     - If `could_not_read_disc != 0` and caller is `vsh_process`: clears `could_not_read_disc`, recursively executes Sony's `(0x5004, 0x29)`, and on `ret == 0` calls `fake_reinsert(get_disc_type())` (`4 -> 8 -> 7 -> 3`) so `process_disc_insert()` and `is_psx()` run again after authentication unlocks sector reads (`:2599-2615`).
   - Once `(0x5004, 0x29)` completes and region check is bypassed, sector reads (`SYS_STORAGE_READ` `602` / `SYS_STORAGE_ASYNC_READ` `606` / `lv1_storage_read` `245`) succeed and XMB mounts/displays the PS2 disc icon (`modulespatch.c` `ps2_nonbw_offset*` with `condition_ps2softemu`, `ps_region_error_offset` NOP).
   - *Note:* In GameOS on a non-BC Slim, Cobra's `modulespatch.c` (`cex_ps2tonet_patch` / `dex_ps2tonet_patch`, `:140-160`) routes PS2 launch to LPAR reboot param `0x8204` (`ps2_netemu`), where `shutdown_copy_params_patched()` (`storage_ext.c:2842-2848`) aborts with `fatal("Sorry, no optical disc support in ps2_netemu\n")` if `disc_emulation == EMU_OFF`.

**Confidence Note (Item 4):** **High on Cobra's code; Moderate on Sony closed-source VSH order.** Every Cobra step (`main.c`, `storage_ext.c`, `modulespatch.c`) and negative result (`0x4b`, absence of `0x1B`/`0xBB`/`0x43`/`0xAD` in Cobra `EMU_OFF`) is directly verified in code. The exact Sony VSH ATAPI sequence between `event == 3` and `(0x5004, 0x29)` is inferred from public `IRISMAN` captures (`ps3_discless.c`) because `vsh.self` source is closed.

---

## 5. Reachability Classification: GameOS LV2-only vs LV1 / `dispmgr` / `sysmgr`

From inside a PS2 emulator LPAR (such as `ps2_netemu`), GameOS (LV2 kernel + VSH + Cobra `stage2`) has already shut down. Reachability depends on whether a step lives in **LV2**, **LV1 hypercalls**, **VUART port `10` (`dispmgr`)**, or **VUART port `2` (`sysmgr`)**:

| Step / Mechanism | Scope Classification | Evidence from Public Sources |
|---|---|---|
| Cobra hooks (`device_event`, `emu_disc_auth`, `process_cmd` `0x46` zeroing, `post_cellFsUtilMount`, `modulespatch`, `shutdown_copy_params_patched`) | **LV2-only** (unavailable once PS2 emu LPAR starts) | All installed inside GameOS LV2 memory (`MKA(...)`, `lv2/include/lv2/syscall.h`); torn down when `shutdown_copy_params` reboots into `0x8202` / `0x8204` (`storage_ext.c:2824-2848`, `:3834-3869`). |
| LV2 Storage Syscalls `600..619` (`SYS_STORAGE_OPEN`, `CLOSE`, `READ`, `SEND_DEVICE_COMMAND`, `EXECUTE_DEVICE_COMMAND`, `ASYNC_SEND_DEVICE_COMMAND`) | **LV2-only** | Defined as GameOS LV2 syscalls (`lv2/syscall.h:461-480`, `webMAN-MOD/include/mount/eject_insert.h:85-113`); non-existent outside LV2. |
| Syscall `864` (`SYS_SS_SEC_HW_FRAMEWORK`) & Cobra Syscall `8` | **LV2-only** | `lv2/syscall.h:600-601`, `stage2/main.c:950-1105`; LV2 kernel entry points unavailable in PS2 emu LPAR. |
| Raw disc sector reads & DMA setup (`lv1_storage_read` `245`, `lv1_storage_write` `246`, `lv1_storage_check_async_status` `254`, `lv1_allocate_device_dma_region` `174`, `lv1_map_device_dma_region` `176`, `lv1_get_repository_node_value` `91`) | **LV1-reachable** (subject to hypervisor bus/device ACLs & emulator LPAR open state) | `lv1/include/lv1/lv1call.h:272, 295-298, 329-333`, `lv1/src/stor.c:15-68`, `lv1/src/device.c:19-45`. Note: `ps2emu_stage2/gxemu` & `hwemu` hook `cdvd_send_atapi_command_symbol`, proving HV storage/ATAPI access exists in those optical emu LPARs, whereas `ps2emu_stage2/netemu/main.c` contains no ATAPI/storage driver. |
| Direct SCSI/ATAPI commands (`0x1B`, `0x43`, `0x46`, `0xAD`, `0xBB`) via `lv1_storage_send_device_command` (`248`) | **LV1-reachable** (subject to hypervisor ACLs) | `lv1/include/lv1/lv1call.h:331` (`LV1_CALL(storage_send_device_command, 6, 1, 248)`). Public Linux/PS2emu wrappers show ATAPI pass-through runs via LV1 storage hvcall `248`, not LV2. |
| SS Storage Manager `0x5004` (`0x29`/`0x46`/`0x01`), `0x5005` (`ps2_disc_auth`), `0x5007` (`drive_ctrl`) via `lv1_write_virtual_uart` (`163`) / `lv1_read_virtual_uart` (`162`) | **LV1 / `dispmgr` VUART port `10` reachable** *(with LPAR LAID/ACL caveat)* | `lv1/include/lv1/lv1call.h:286-289`, `Mamba` `ps2emu/include/ps2emu/vuart.h:6-8` (`VUART_PORT_DISPMGR = 10`, exported to `ps2emu` stage2!), `ps3vuart-tools` (`ps3dm.c:48`, `cmd_sm_drive_auth.c:49-56`), `0070-ps3dispmgr.patch:95-110`. **Important caveat:** `0070-ps3dispmgr.patch:99-106` shows port `10` availability is gated by the LPAR's `"ss"/"laid"` repository value (`0x1070000002000001`), and `ss_header` carries `laid`/`paid` (`0x1070000002000001` / `0x10700003ff000001`), so HV/SS policy determines whether a given LPAR is allowed to call `0x5004`/`0x5005`. |
| System Manager operations (e.g. LPAR reboot `0x8202`/`0x8204`, fan/power via `sm_set_fan_policy`) | **`sysmgr` VUART port `2` reachable** (NOT used for `0x5004`) | `Mamba` `ps2emu/include/ps2emu/vuart.h:7` (`VUART_PORT_SYSMGGR = 2`), `0070-ps3dispmgr.patch:22`. `0x5004` is Dispatcher Manager (`port 10`), NOT `sysmgr` (`port 2`). |

**Confidence Note (Item 5):** **High (Directly verified in public source code).** Every HV call number, LV2 syscall number, and VUART port constant was read directly from Cobra, Mamba, Linux, and `ps3vuart-tools` headers/patches. Exact HV/SS ACL acceptance of `0x5004`/`0x5005` from an unmodified `ps2_netemu` LPAR is **not** tested or documented in those public repos (noted explicitly).

---

## 6. Disc Auth Persistence Across GameOS -> PS2 Emulator Teardown / Drive Re-init

### 6.1 What Public CFW Code Actually Shows

1. **`patch_ps2emu_entry` in Cobra (`stage2/storage_ext.c:3753-3802`, [GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c#L3753-L3802)):**
   ```c
   static INLINE void patch_ps2emu_entry(int ps2emu_type)
   {
   	int patch_count = 0;

   	if (ps2emu_type == PS2EMU_SW)
   	{
   		condition_ps2softemu = 1;

   		// No need to do the optical disc auth patch for ps2_netemu since there is no optical disc support
   		return;
   	}

   	// Patch needed to support PS2 CD-R(W) and DVD+-R(W). Not necessary for isos.
   ...
   	for (u64 search_addr = 0x160000; search_addr < 0x300000; search_addr += 4)
   	{
   		if (lv1_peekd(search_addr) == 0x409E00702FBE0001)
   		{
   			//DPRINTF("PS2 auth patch at HV:%lx\n", search_addr + 0x10);
   			lv1_pokew(search_addr + 0x10, LI(R3, 0x29));

   			patch_count++;
   		}
   		else if (lv1_peekd(search_addr) == 0x38800002409C0014)
   		{
   			//DPRINTF("PS2 unauth patch at HV: %lx\n", search_addr + 0x10);
   			lv1_pokew(search_addr + 0x10, LI(R3, 0x29));

   			patch_count++;
   		}

   		if (patch_count == 2)
   			break;
   	}
   }
   ```
   - This directly implies LV1 ordinarily changes BD drive auth state (including an `"unauth"` path) around PS2-emulator LPAR transitions on optical-capable consoles (`ps2_emu` / `ps2_gxemu`), and Cobra replaces the auth/unauth parameter in LV1 with `LI(R3, 0x29)` **only** for `PS2EMU_HW` / `PS2EMU_GX`, explicitly skipping `PS2EMU_SW` (`ps2_netemu`) on the ground that `ps2_netemu` has no optical disc support.

2. **`ps2emu_stage2` comparison (`gxemu`/`hwemu` vs `netemu`):**
   - `ps2emu_stage2/gxemu/main.c:30-34, 154-193` ([GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/ps2emu_stage2/gxemu/main.c#L30-L193)) and `ps2emu_stage2/hwemu/main.c:34-39, 140-175` ([GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/ps2emu_stage2/hwemu/main.c#L34-L175)):
     - Unconditionally patch `ps2_disc_auth_caller_symbol` to `LI(3, 0); BLR` (disabling the emulator's own internal PS2 disc-auth caller), and in `condition_optical` hook `cdvd_send_atapi_command_symbol` -> `optical_cdvd_send_atapi_command` (translating `0x08`/`0x10` -> `0xFF60`/`0xFF61`).
   - `ps2emu_stage2/netemu/main.c:1-268` ([GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/ps2emu_stage2/netemu/main.c#L1-L268)):
     - Contains **only** UFS config and `cdvd_read_patched` hooks (reading `/dev_hdd0` ISO/encrypted containers); has **no** `ps2_disc_auth_caller_symbol`, **no** `cdvd_send_atapi_command_symbol`, and **no** VUART drive auth / re-init calls.

3. **Explicit `ps2_netemu` abort in `shutdown_copy_params_patched` (`storage_ext.c:2842-2848`, [GitHub](https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c#L2842-L2848)):**
   ```c
			if (disc_emulation == EMU_OFF)
			{
				// If optical disc, let's just panic
				if (effective_disctype == DEVICE_TYPE_PS2_CD || effective_disctype == DEVICE_TYPE_PS2_DVD)
				{
					fatal("Sorry, no optical disc support in ps2_netemu\n");
				}
   ```

4. **Community / Homebrew Workarounds (`PSX-Place`, `Calyps0man/PS2-on-NON-BC-PS3s`):**
   - `Calyps0man/PS2-on-NON-BC-PS3s/src/plugin.c:292-320` ([GitHub](https://github.com/Calyps0man/PS2-on-NON-BC-PS3s/blob/main/src/plugin.c#L292-L320)) runs inside VSH (`0xff61` detected via Cobra syscall `8` opcode `0x7020`), opens `/dev_bdvd` via LV2 syscall `600`, rips the physical PS2 DVD to `/dev_hdd0/PS2ISO`, and mounts the ISO via webMAN before launching `ps2_netemu`.
   - Public PSX-Place threads on `ps2_netemu` consistently state that `ps2_netemu` has no optical CD/DVD drive reading or authentication support and runs only HDD images.

### 6.2 Negative Finding Summary (What Was NOT Found)

**None found:** No public CFW source (`Cobra-PS3`, `CobraUSB`, `Mamba`, `PS3HEN`, `webMAN-MOD`, `IRISMAN`), public PS2-on-non-BC plugin (`PS2-on-NON-BC-PS3s`), or public forum post indexed via `search_web` (`psdevwiki.com`, `psx-place.com`) documents:
- keeping a physical PS2 disc authenticated across the GameOS -> `ps2_netemu` LPAR teardown/transition, OR
- re-initializing / re-authenticating the BD drive from inside the `ps2_netemu` LPAR after `ps2_netemu` starts.

The closest related mechanism in public CFW source is Cobra's LV1 `patch_ps2emu_entry()` (`0x160000..0x300000` scan for `"PS2 auth patch"` / `"PS2 unauth patch"` rewriting both to `LI(R3, 0x29)`), which exists specifically to prevent LV1 from switching/unauthenticating optical media state away from `0x29` on `ps2_emu`/`ps2_gxemu` entry — and Cobra explicitly disables that patch for `PS2EMU_SW` (`ps2_netemu`).

**Confidence Note (Item 6):** **High on public CFW code (`patch_ps2emu_entry`, `ps2emu_stage2/*`, `shutdown_copy_params_patched`); High on absence in inspected repos; Moderate on broader web forums** (direct `psdevwiki.com` HTTP requests hit Cloudflare bot protection and were not bypassed; relied on `search_web` index results and direct GitHub source inspection).

---

## Verified Public Source Index

| Repository | File Path | Verified GitHub URL |
|---|---|---|
| `xXEvilnatXx/Cobra-PS3` | `8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c` | https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c |
| `xXEvilnatXx/Cobra-PS3` | `8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.h` | https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.h |
| `xXEvilnatXx/Cobra-PS3` | `8.5/4.93/EVILNAT/PEX/SRC/stage2/scsi.h` | https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/stage2/scsi.h |
| `xXEvilnatXx/Cobra-PS3` | `8.5/4.93/EVILNAT/PEX/SRC/stage2/main.c` | https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/stage2/main.c |
| `xXEvilnatXx/Cobra-PS3` | `8.5/4.93/EVILNAT/PEX/SRC/stage2/modulespatch.c` | https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/stage2/modulespatch.c |
| `xXEvilnatXx/Cobra-PS3` | `8.5/4.93/EVILNAT/PEX/SRC/stage2/modulespatch.h` | https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/stage2/modulespatch.h |
| `xXEvilnatXx/Cobra-PS3` | `8.5/4.93/EVILNAT/PEX/SRC/lv1/include/lv1/ss.h` | https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/lv1/include/lv1/ss.h |
| `xXEvilnatXx/Cobra-PS3` | `8.5/4.93/EVILNAT/PEX/SRC/lv1/include/lv1/stor.h` | https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/lv1/include/lv1/stor.h |
| `xXEvilnatXx/Cobra-PS3` | `8.5/4.93/EVILNAT/PEX/SRC/lv1/src/stor.c` | https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/lv1/src/stor.c |
| `xXEvilnatXx/Cobra-PS3` | `8.5/4.93/EVILNAT/PEX/SRC/lv1/src/device.c` | https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/lv1/src/device.c |
| `xXEvilnatXx/Cobra-PS3` | `8.5/4.93/EVILNAT/PEX/SRC/lv1/include/lv1/vuart.h` | https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/lv1/include/lv1/vuart.h |
| `xXEvilnatXx/Cobra-PS3` | `8.5/4.93/EVILNAT/PEX/SRC/lv1/include/lv1/lv1call.h` | https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/lv1/include/lv1/lv1call.h |
| `xXEvilnatXx/Cobra-PS3` | `8.5/4.93/EVILNAT/PEX/SRC/lv2/include/lv2/syscall.h` | https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/lv2/include/lv2/syscall.h |
| `xXEvilnatXx/Cobra-PS3` | `8.5/4.93/EVILNAT/PEX/SRC/lv2/include/lv2/storage.h` | https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/lv2/include/lv2/storage.h |
| `xXEvilnatXx/Cobra-PS3` | `8.5/4.93/EVILNAT/PEX/SRC/ps2emu_stage2/common/common.c` | https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/ps2emu_stage2/common/common.c |
| `xXEvilnatXx/Cobra-PS3` | `8.5/4.93/EVILNAT/PEX/SRC/ps2emu_stage2/gxemu/main.c` | https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/ps2emu_stage2/gxemu/main.c |
| `xXEvilnatXx/Cobra-PS3` | `8.5/4.93/EVILNAT/PEX/SRC/ps2emu_stage2/hwemu/main.c` | https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/ps2emu_stage2/hwemu/main.c |
| `xXEvilnatXx/Cobra-PS3` | `8.5/4.93/EVILNAT/PEX/SRC/ps2emu_stage2/netemu/main.c` | https://github.com/xXEvilnatXx/Cobra-PS3/blob/main/8.5/4.93/EVILNAT/PEX/SRC/ps2emu_stage2/netemu/main.c |
| `Joonie86/CobraUSB` | `USB/stage2/storage_ext.c` | https://github.com/Joonie86/CobraUSB/blob/master/USB/stage2/storage_ext.c |
| `Joonie86/CobraUSB` | `USB/ps2emu_stage2/softemu/main.c` | https://github.com/Joonie86/CobraUSB/blob/master/USB/ps2emu_stage2/softemu/main.c |
| `aldostools/Mamba` | `stage2/storage_ext.c` | https://github.com/aldostools/Mamba/blob/master/stage2/storage_ext.c |
| `aldostools/Mamba` | `PS2_EMU/ps2emu/include/ps2emu/vuart.h` | https://github.com/aldostools/Mamba/blob/master/PS2_EMU/ps2emu/include/ps2emu/vuart.h |
| `PS3Xploit/PS3HEN` | `payload/storage_ext.c` | https://github.com/PS3Xploit/PS3HEN/blob/master/payload/storage_ext.c |
| `aldostools/webMAN-MOD` | `cobra/cobra.c` | https://github.com/aldostools/webMAN-MOD/blob/master/cobra/cobra.c |
| `aldostools/webMAN-MOD` | `cobra/storage_ext.h` | https://github.com/aldostools/webMAN-MOD/blob/master/cobra/storage_ext.h |
| `aldostools/webMAN-MOD` | `include/mount/eject_insert.h` | https://github.com/aldostools/webMAN-MOD/blob/master/include/mount/eject_insert.h |
| `aldostools/IRISMAN` | `include/storage.h` | https://github.com/aldostools/IRISMAN/blob/master/include/storage.h |
| `aldostools/IRISMAN` | `source/ps3_discless.c` | https://github.com/aldostools/IRISMAN/blob/master/source/ps3_discless.c |
| `sguerrini97/ps3linux-ps3vuart-tools` | `ps3dm/ps3dm.c` | https://github.com/sguerrini97/ps3linux-ps3vuart-tools/blob/master/ps3dm/ps3dm.c |
| `sguerrini97/ps3linux-ps3vuart-tools` | `ps3dm/ps3dm_msg.h` | https://github.com/sguerrini97/ps3linux-ps3vuart-tools/blob/master/ps3dm/ps3dm_msg.h |
| `sguerrini97/ps3linux-ps3vuart-tools` | `ps3dm/sm/cmd_sm_drive_auth.c` | https://github.com/sguerrini97/ps3linux-ps3vuart-tools/blob/master/ps3dm/sm/cmd_sm_drive_auth.c |
| `nevik-xx/ps3dm-utils` | `ps3dm-utils/ps3dm_sm.c` | https://github.com/nevik-xx/ps3dm-utils/blob/master/ps3dm-utils/ps3dm_sm.c |
| `nevik-xx/ps3dm-utils` | `ps3dm-utils/ps3dm.h` | https://github.com/nevik-xx/ps3dm-utils/blob/master/ps3dm-utils/ps3dm.h |
| `nevik-xx/ps3dm-utils` | `ps3dm-utils/ps3ss.h` | https://github.com/nevik-xx/ps3dm-utils/blob/master/ps3dm-utils/ps3ss.h |
| `CheezeCake/ps3linux-patches` | `0070-ps3dispmgr.patch` | https://github.com/CheezeCake/ps3linux-patches/blob/master/0070-ps3dispmgr.patch |
| `Calyps0man/PS2-on-NON-BC-PS3s` | `src/plugin.c` | https://github.com/Calyps0man/PS2-on-NON-BC-PS3s/blob/main/src/plugin.c |
