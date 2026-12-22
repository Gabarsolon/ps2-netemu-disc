#include "owned.h"

static void fence(void) { __atomic_thread_fence(__ATOMIC_SEQ_CST); }
static int empty(void) {
    for (u32 i=0;i<12;++i) if (MQ[i]) return 0;
    return 1;
}
/* Publication checksum, not an authentication/SMP primitive. Includes both
 * halves of every immutable mailbox field; checked before any heap read. */
static u64 seal(void) {
    u64 x=M->a ^ M->p ^ M->e ^ M->boot ^ M->diag ^ M->saved ^ M->inside ^ (M->control>>32);
    x^=x>>33; x*=0xff51afd7ed558ccdULL; x^=x>>33;
    return MAGIC | (u32)(x^(x>>32));
}
static int pool(u64 p,u64 e) {
    return p && !(p&0xfffff) && p<=~0ULL-0x100000 &&
        (e&~0x0f800000ULL)==0x80000000ULL && !(e&0x7fffff) &&
        Q(0x934960)==0x60000 && Q(0x934968)==1 &&
        Q(0x934970)==p && Q(0x934980)==e && Q(0x24565b8)==e &&
        Q(H)==0x40000 && Q(H+0x28)==e+0x20000 && Q(H+0x10040)==e+0x20000;
}
/* Fixed-address inspection. Never follow any pointer read from this bank. */
static __attribute__((noinline)) int admit(u64 p,u64 e,u64 *count,u64 *fresh,u64 limit) {
    if (!pool(p,e) || Q(H+8)!=T || Q(T)) return 0;
    u64 b=Q(H+0x18), off=0;
    *count=b;
    if (b<1 || b>limit) return 0;
    for (u32 i=0;i<4096;++i) {
        u64 a=H+0x40+16ULL*i;
        u64 next=Q(a), attr=Q(a+8), size=(attr>>32)&0x7fff;
        if (next!=(i==4095?0:a+16) || (attr&0x00008000ffffffffULL)) return 0;
        if (i<b) {
            if (!size || ((attr>>48)&0x7fff)!=off || size>4096-off) return 0;
            if (!*fresh && !(attr>>63) && size>=128) *fresh=e+0x20000+off*64;
            off+=size;
        } else if (attr) return 0;
    }
    return off==4096;
}
static int range(u64 a,u64 n,u64 e) {
    return !(a&63) && a>=e+0x20000 && a-(e+0x20000)<0x40000 &&
        n && n<=0x40000-(a-(e+0x20000));
}
static u64 command(u64 a) { return (a+0x107f)&~127ULL; }
static int layout(u64 a,u64 p,u64 e) {
    if (!range(a,N,e)) return 0;
    u64 c=command(a), d=c+128;
    return c>=a+0x1000 && c-a<=N-64 && d-a<=N-2048 &&
        !(c&127) && !(d&127) &&
        c>=e && d>=e && c-e<=0x100000-64 && d-e<=0x100000-2048 &&
        !((p+(c-e))&127) && !((p+(d-e))&127);
}
static u64 pattern(u32 i,u64 salt) { return salt ^ (0x0101010101010101ULL*i); }
/* These are the only dynamic persistent store sites. Called solely following
 * successful fresh native allocation + range/layout/pool guards under EE0. */
static __attribute__((noinline)) void initialize(u64 a,u64 p,u64 e,u64 boot,
        u64 result,u64 diag,u64 saved,u64 inside,u64 pir,u64 b) {
    volatile u64 *l=(volatile u64 *)a;
    u64 c=command(a), d=c+128, cs=0, ds=0;
    for (u32 i=0;i<0x1000/8;++i) l[i]=0;
    for (u32 i=0;i<8;++i) {
        u64 v=pattern(i,0x434d445041543031ULL);
        ((volatile u64 *)c)[i]=v; cs+=v;
    }
    for (u32 i=0;i<256;++i) {
        u64 v=pattern(i,0x4441544150415431ULL);
        ((volatile u64 *)d)[i]=v; ds+=v;
    }
    l[L_COOKIE]=a^p^e^boot^SALT; l[L_A]=a; l[L_N]=N; l[L_P]=p; l[L_E]=e;
    l[L_ALPAR]=p+(a-e); l[L_C]=c; l[L_CLPAR]=p+(c-e);
    l[L_DATA]=d; l[L_DLPAR]=p+(d-e); l[L_BOOT]=boot; l[L_RESULT]=result;
    l[L_DIAG]=diag; l[L_SAVED]=saved; l[L_INSIDE]=inside; l[L_PIR]=pir;
    l[L_FLAGS]=0; l[L_COUNT]=b; l[L_HEADROOM]=4092-b;
    l[L_CMDSUM]=cs; l[L_DATASUM]=ds;
    fence(); l[L_MAGIC]=LEASE; fence();
}

/* PROBE 7j/7q: build an lv1_atapi_cmnd_block (0x40 bytes) in an owned-block
 * scratch slot (arg0). Layout matches LV1 / ps2_emu fn_00022138: pkt[0x20],
 * pktlen@0x20, blocks@0x24, block_size@0x28, proto@0x2c, in_out@0x30, buffer@0x38.
 * Returns packed ((sstat&0xffff)<<48)|(((rc&0xffffff)<<24)|(async&0xffffff))
 * with ZERO out-pointers so audit_ir stays unchanged. */
static __attribute__((noinline,unused)) void build_atapi(
        u64 a,u64 w0,u64 w1,u64 w4,u64 w5,u64 lpar,u64 io) {
    volatile u64 *s=(volatile u64 *)a;
    s[0]=w0; s[1]=w1; s[2]=0; s[3]=0;
    /* s[6] = in_out: 0x100000000 = PIO data-in (INQUIRY/READ10/spin-up);
     * 0 = PIO data-out (SEND KEY 0xA3 auth handshake). */
    s[4]=w4; s[5]=w5; s[6]=io; s[7]=lpar;
    fence();
}
/* v16: SEND KEY (0xA3) data-out payload = 0x14 bytes, [1]=0x14, rest 0.
 * Pointer passed as a parameter so the store-bounds audit sees the param, not
 * the native_alloc provenance (same pattern as build_vuart/build_atapi). */
static __attribute__((noinline,unused)) void fill_sendkey(u64 a) {
    volatile u64 *s=(volatile u64 *)a;
    s[0]=0x0014000000000000ULL; s[1]=0; s[2]=0;
    fence();
}
static __attribute__((noinline)) u64 run_atapi(
        u64 dev,u64 cb,u64 cb_lpar,u64 buf_ea,u64 buf_lpar,
        u64 len,u64 lines,u64 w0,u64 w1,u64 w4,u64 w5,u64 io) {
    build_atapi(cb,w0,w1,w4,w5,buf_lpar,io);
    u64 scmd=lv1_send_device_command(dev,1,cb_lpar,0x40,buf_lpar,len);
    u64 sstat=(scmd>>32)&0xffffffffULL;
    u64 tag=scmd&0xffffffffULL;
    u64 res=0xffffffff00000000ULL;
    if (sstat==0) {
        for (u32 i=0;i<200000;++i) {
            res=lv1_check_async_status(dev,tag);
            if ((res>>32)==0) break;
        }
    }
    dcache_flush(buf_ea,lines);
    u64 hi=sstat ? (0x80000000ULL | (sstat & 0x7fffffffULL)) : ((res>>32)&0xffffffffULL);
    return (hi<<32)|(res&0xffffffffULL);
}

/* PROBE 7z: bounded VUART reply collection AFTER optical close. All request/reply/
 * diagnostic storage is inside the admitted 8192-byte allocation. The CPU
 * copies only reply [0,0x40); key regions [0x40,0x70) are never loaded. */
static __attribute__((noinline)) void build_vuart(u64 a,u64 op,u64 a38,u64 a40) {
    volatile u64 *s=(volatile u64 *)a;
    u64 body=op==0x5004?0x30:0x60;
    /* ps3dm_sm_drive_auth (glevand ps3dm_msg.h): dm_hdr[tag,fid,plen,rlen] 0x10,
     * ss_hdr[pid@0x10,fid@0x18,status@0x20,laid@0x28,paid@0x30] 0x28, arg@0x38.
     * laid/paid are the Storage-Manager caller ids Cobra uses for DRIVE_AUTH. */
    s[0]=0x0000FACE00005000ULL; s[1]=(body<<32)|body;
    s[2]=op; s[3]=0x0000000000005000ULL;
    /* v20: zero laid/paid for the 0x5005 auth (softemu sent 0 at +0x28/+0x30) to
     * test whether status 5 is set by the message caller ids (tractable) or the
     * HV-known partition id (wall). 0x5004 keeps Cobra's ids. */
    s[4]=0; s[5]=op==0x5005?0ULL:0x1070000002000001ULL; s[6]=op==0x5005?0ULL:0x10700003FF000001ULL;
    s[7]=a38; s[8]=a40;
    s[9]=0; s[10]=0; s[11]=0; s[12]=0; s[13]=0;
    /* req=alloc+140; reply=alloc+200, first 64 bytes cleared per request. */
    for (u32 i=0;i<8;++i) s[24+i]=0;
    fence();
}
/* arg0 is a fixed record inside alloc+[c20,e00), 96 bytes per request.
 * Result: kind in bits 56..63, full flags byte in 16..23, status u16 in 0..15.
 * Missing flags (a 0x38-byte response) stay zero; length disambiguates absence. */
static __attribute__((noinline)) void vuart_record(
        u64 a,u64 identity,u64 wr,u64 rd,u64 result,u64 reply) {
    volatile u64 *s=(volatile u64 *)a;
    s[0]=identity; s[1]=wr; s[2]=rd; s[3]=result;
    for (u32 i=0;i<8;++i) s[4+i]=Q(reply+8ULL*i);
    fence();
}
static __attribute__((noinline)) u64 vuart_auth(
        u64 a,u64 ob_lpar,u64 port,u64 op,u64 param,u64 record) {
    u64 req=a+0x140, rep=a+0x200;
    /* ss_server1 8001cd54 reads the 5004 u64 at body+28 = wire+38.
     * 5005 instead treats wire+38 as the start of its structured payload. */
    /* v18: 0x5005 is the softemu ps2_disc_auth message (FUN_0008b2bc): +0x38=0,
     * +0x39=arg(0), +0x40 word = cmd (param, 0x4b). laid/paid at +0x28/+0x30 kept
     * (4.93 SS transport checks the caller id). 0x5004 unchanged (param at +0x38). */
    build_vuart(req,op,op==0x5005?0ULL:param,
        op==0x5005?((param&0xffULL)<<32):0);
    u64 request_size=op==0x5004?0x40:0x70;
    u64 wr=lv1_write_virtual_uart(port,ob_lpar+0x140,request_size);
    u64 tot=0, last=0, kind=1;
    if ((wr>>32)==0 && (u32)wr==request_size) {
        u64 wanted=op==0x5004?0x38:0x70;
        u64 t0=__builtin_readcyclecounter();
        kind=4;
        for (u32 i=0;i<200000;++i) {
            last=lv1_read_virtual_uart(port,ob_lpar+0x200+tot,wanted-tot);
            if ((last>>32)!=0) { kind=3; break; }
            u64 count=(u32)last;
            if (count>wanted-tot) { kind=7; break; }
            tot+=count;
            if (tot==wanted) { kind=6; break; }
            if (__builtin_readcyclecounter()-t0>=2ULL*79800000ULL) break;
        }
    } else if ((wr>>32)==0) kind=2;
    dcache_flush(rep,1);
    /* Only fully received status/flags are interpreted. No key-region reads. */
    u64 st=tot>=0x24?((Q(rep+0x20)>>32)&0xffffULL):0;
    u64 flags=tot>=0x39?Y(rep+0x38):0;
    if (kind==6 && ((Q(rep)>>32)!=0xFACE || Q(rep+0x10)!=op)) kind=5;
    u64 result=(kind<<56)|(flags<<16)|st;
    vuart_record(record,(port<<48)|(op<<32)|param,wr,
        (last&0xffffffff00000000ULL)|tot,result,rep);
    return result;
}

/* Firmware-route probe store. Block base arrives as an arg (same bounded pattern
 * as initialize): stores land only in free owned-block slots past the lease. */
static __attribute__((noinline)) void probe_store(u64 a,u64 oret,u64 cret,u64 boot,u64 path,u64 requests) {
    volatile u64 *l=(volatile u64 *)a;
    l[L_OPEN]=oret; l[L_CLOSE]=cret; l[L_PMARK]=PROBE_MARK;
    l[0xc00/8]=0x4f574e375a00000dULL; /* OWN7Z v13: v11 records + TERMINAL self-delivery + clean-return flush */
    l[0xc08/8]=requests; l[0xc10/8]=boot; l[0xc18/8]=path; fence();
}

/* v9: three lv1_storage_read(245) return codes (regions 0/1/2) into a fixed
 * record at alloc+[d40,d58). Base arrives as an arg (bounded param pattern). */
static __attribute__((noinline)) void probe_storage(u64 a,u64 r0,u64 r1,u64 r2) {
    volatile u64 *s=(volatile u64 *)a;
    s[0]=r0; s[1]=r1; s[2]=r2; fence();
}

/* Fixed 64-byte prerequisite record in alloc+[d80,dc0). No new device calls. */
static __attribute__((noinline)) void probe_prerequisites(
        u64 a,u64 called,u64 port,u64 cret,u64 pret,u64 dma,u64 mret,u64 closed) {
    volatile u64 *s=(volatile u64 *)a;
    s[0]=0x5052455130303031ULL; /* PREQ0001 */
    s[1]=called; s[2]=port; s[3]=cret; s[4]=pret;
    s[5]=dma; s[6]=mret; s[7]=closed; fence();
}

u64 owned_startup(u64 a,u64 b,u64 c,u64 d,u64 e0,u64 f,u64 g,u64 h,u64 caller) {
#ifdef PANIC_BEACON
    /* Diagnostic discriminator (PANIC_BEACON build only): an unmapped load at
     * the top of the hooked callsite raises a guest data-storage interrupt;
     * the guest-kernel panic path then powers the console off (the same class
     * of event as the P1b shutdown). Firing = this callsite executed, i.e. the
     * netemu ran under the current launch path. No store, no device access. */
    (void)*(volatile u64 *)0xdeadbeef00000000ULL;
#endif
    u64 result=native_startup(a,b,c,d,e0,f,g,h);
    /* Exact patched callsite is the epoch boundary, not a generic warm API. */
    if (!empty()) return result;
    u64 pir=read_pir(), msr=read_msr(), status=CONTEXT, saved=msr, inside=msr;
    u64 flags=(W(0x930f80)!=0)|((u64)(W(0x930f84)!=0)<<1);
    u64 p=0,e=0,alloc=0,attempts=0,count=0;
    u64 boot=__builtin_readcyclecounter();
    if (!boot) return result;
    if (caller==0x18cb8 && (s32)(u32)pir<0 && !(msr&0x4000) &&
        !flags && W(0x930f80)==0 && W(0x930f84)==0) {
        saved=irq_save();
        inside=read_msr();
        /* Saved PR and live EE/PR, stable PIR and acknowledged flags. */
        if (!(saved&0x4000) && !(inside&0xc000) && read_pir()==pir &&
            W(0x930f80)==0 && W(0x930f84)==0 && empty()) {
            p=Q(0x934970); e=Q(0x934980); status=HEAP;
            u64 expected=0;
            if (admit(p,e,&count,&expected,4091)) {
                attempts=1;
                u64 candidate=native_alloc(N,3,0);
                alloc=candidate; /* opaque diagnostic unless status becomes OWNED */
                status=candidate?BAD_RETURN:ZERO;
                if (candidate && candidate==expected && layout(candidate,p,e)) {
                    status=CHANGED;
                    if (pool(p,e) && Q(H+8)==T && !Q(T) &&
                        Q(H+0x18)>=count && Q(H+0x18)<=count+1 &&
                        read_pir()==pir && !(read_msr()&0xc000) &&
                        W(0x930f80)==0 && W(0x930f84)==0 && empty()) {
                        u64 diag=(attempts<<56)|(count<<32)|(u32)pir;
                        initialize(candidate,p,e,boot,result,diag,saved,inside,pir,count);
                        alloc=candidate; status=OWNED;
                    }
                }
            }
        }
        /* Exactly one outer restore, including every normal decline. */
        (void)irq_restore(saved);
        /* Optical probe is entered only after fresh ownership. Any failed
         * prerequisite skips device commands and preserves the stock return. */
        if (status==OWNED && alloc) {
            u64 ob_lpar=p+(alloc-e);
            u64 o1=0,o2=0;
            u64 of=(u64)(native_repo_enum(5,5,0,&o1,&o2)&0xff);
            u64 bus=of?native_repo_busid(o1):0;
            u64 dev=of?native_repo_devid(o1,o2):0;
            u64 data8=0, read_status=~0ULL, path=0;
            u64 called=0,port=0,cret=~0ULL,pret=~0ULL,dma=0,mret=~0ULL,closed=~0ULL;
            u64 opened=of?lv1_open_device(bus,dev,0):~0ULL;
            if (opened==0) {
                port=lv1_event_rx_port(); called|=1;
                cret=lv1_connect_irq_event(bus,dev,port,0); called|=2;
                /* v2 measured duplicate entry for IRQ 9. Leave all guest IRQ
                 * mappings intact: completion is polled through HV 254. */
                /* Map two pages around the owned buffer, but all DMA output
                 * is strictly alloc+[400,c00), clear of lease and patterns.
                 * Unlike 7x, no output is directed into unowned free pool RAM. */
                u64 ea2=alloc+0x400, lpar2=ob_lpar+0x400;
                u64 page_lpar=ob_lpar&~0xfffULL;
                if (port && cret==0) {
                    dma=lv1_alloc_dma(bus,dev,0x2000,0xC,0); called|=8;
                    if (dma) {
                        mret=lv1_map_dma(bus,dev,page_lpar,dma,0x2000,
                            0xe000000000000800ULL); called|=16;
                    }
                    if (dma && mret==0) {
                        path=1;
                        u64 cb=alloc+0x100, cb_lpar=ob_lpar+0x100;
                        (void)run_atapi(dev,cb,cb_lpar,ea2,lpar2,36,1,
                            0x1200000024000000ULL,0,
                            0x0000000C00000024ULL,0x0000000100000001ULL,
                            0x0000000100000000ULL);
                        u64 inq0=Q(ea2);
                        /* v9: replicate softemu's order in the 0x8204 partition --
                         * send the disc identification VUART (0x5004/0x29 then
                         * 0x5005/0x13) BEFORE the storage commands, then test BOTH
                         * storage_read(245) regions 0/1/2 and send_device_command
                         * (248) READ(10). Captures every return to settle whether
                         * the -6 is a missing setup step or a partition device
                         * grant. sr[] lands in the snapshot-captured 0xd40 slot. */
                        (void)vuart_auth(alloc,ob_lpar,10,0x5004,0x29,alloc+0xc20);
                        /* v13c: was 0x5005/0x13 (always 0x16). Now 0x5004/0x5A --
                         * the status-read sub-op (ss_server1 FUN_80020bc8) that
                         * reads the CACHED drive/auth disc-type state. If GameOS's
                         * auth filled the cache and it persists into this LPAR, 0x5A
                         * returns an authed status (not 0x16/5) and 0x46 below may
                         * short-circuit to 0. Recorded at 0xc80. */
                        /* v14: 0x5005/0x13 reaches ss_server1 func_0x80020638 (the
                         * disc-type/key handler; returns 0x16 for a non-PS2 disc-
                         * type) -- unlike 0x5004 which the HV transport rejects with
                         * status 5. With the live ss_server1 poke phys 0x714710 =
                         * 4800001c (force the disc-type check to always build the
                         * key), this should return a key (status != 0x16) for TDU.
                         * Reply is 0x70 bytes; captured at 0xc80. */
                        /* v15: 0x5005/0x13 CRASHES the netemu LPAR (console v14:
                         * no snapshot written, http restored). Revert to the
                         * non-crashing 0x5004/0x5A cache status-read so the probe
                         * completes and the drive interrogation below runs. */
                        /* v18 Route A': the REAL PS2 disc-auth. softemu ps2_disc_auth
                         * sends 0x5005-type cmd 0x4b over VUART port 10 to the system
                         * manager (keys in ss_server3); reply status byte @+0x38, bit 4
                         * => 16-byte disc key @+0x40, and the drive becomes readable.
                         * Replay it here, then READ(10) below checks for CD001. The
                         * reply +0x38 is captured as this record's flags field. */
                        (void)vuart_auth(alloc,ob_lpar,10,0x5005,0x4b,alloc+0xc80);
                        /* v11: 0x29 (reset+cleankey) left region 0 a placeholder
                         * and 0x5004/0x29 returned status 5. Now issue the real
                         * drive AUTHENTICATE param 0x46 (Authenticate BD Drive)
                         * BEFORE the region-0 read, so the read below becomes the
                         * post-authenticate read. If 0x46 is accepted (not status
                         * 5) and the read then yields CD001, the guest can trigger
                         * auth; if 0x46 also returns status 5, the secure SS
                         * manager (ss_server1) wall is confirmed. Record 0x46 at
                         * 0xce0. Also record device identity (of/bus/dev) at 0xdc0
                         * to prove the opened (5,5) node is the optical. */
                        (void)vuart_auth(alloc,ob_lpar,10,0x5004,0x46,alloc+0xce0);
                        probe_storage(alloc+0xdc0,of,bus,dev);
                        /* v10: region 0 accepted the read in v9; now poll it to
                         * completion and read the DMA buffer -- does region 0
                         * deliver sector data or complete empty? s0=accept status,
                         * ares=async result (&0xffffff==0 = done), d0=first 8 bytes. */
                        /* v19: replicate COBRA's exact disc read (cobrausb/stor.c
                         * lv1_stor_wrapper_read): region 0, FLAGS 0x2 (was 4), the
                         * same lv1_storage_read(245) Cobra uses to read the physical
                         * PS2 disc in GameOS. The flag is the concrete Cobra difference. */
                        u64 s0=lv1_storage_read(dev,0,16,1,2,ob_lpar+0x400);
                        u64 ares=~0ULL;
                        for (u32 i=0;i<256;++i){ ares=lv1_get_async_status(dev);
                            if ((ares&0xffffffULL)==0) break; }
                        dcache_flush(ea2,1);
                        u64 d0=Q(ea2);
                        probe_storage(alloc+0xd40,s0,ares,d0);
                        /* v13b: drive bring-up before READ(10). START STOP UNIT
                         * start=1, immed=0 (byte1 bit0 clear) blocks until the
                         * drive is spun up and ready. Tests whether the stale
                         * INQUIRY placeholder from READ(10) is a drive-not-ready
                         * artifact vs the ss_server1 auth wall. CDB 1B 00 00 00 01
                         * 00; non-data (proto 0). Result discarded; the READ(10)
                         * data8 below is the signal (CD001 => readiness was it). */
                        (void)run_atapi(dev,cb,cb_lpar,ea2,lpar2,1,1,
                            0x1B00000001000000ULL,0,0x0000000C00000000ULL,0,
                            0x0000000100000000ULL);
                        /* v16: replicate the HW drive-auth's SEND KEY (0xA3) directly
                         * on the drive from the netemu LPAR, bypassing the status-5
                         * SS/LAID wall. CDB A3 00 00 00 00 00 00 E0 00 14 00 00; proto
                         * 2 (PIO data-OUT, io=0); 0x14-byte payload [1]=0x14 rest 0
                         * (the exact bytes ss_server1 FUN_8001f0e4 sends). If this
                         * auths the drive, READ(10) below yields CD001 not placeholder.
                         * sk_status recorded via path bit 8 (SEND KEY accepted). */
                        /* v17: SEND KEY removed to isolate the bus-power poke. Only
                         * tolerated commands (INQUIRY/spin-up/READ10) so the probe
                         * completes and writes a snapshot. With the PS2_NE_LPAR
                         * vtable+0xc0 bus-power poke live, does READ(10) return CD001
                         * (real PVD) instead of the placeholder? That isolates whether
                         * powering the optical bus alone unblocks the read. */
                        read_status=run_atapi(dev,cb,cb_lpar,ea2,lpar2,2048,16,
                            0x2800000000100000ULL,0x0100000000000000ULL,
                            0x0000000C00000001ULL,0x0000080000000003ULL,
                            0x0000000100000000ULL);
                        data8=Q(ea2);
                        if (data8!=inq0) path|=2;
                        if ((data8>>8)==0x01434430303101ULL && read_status==0) path|=4;
                    }
                }
                closed=lv1_close_device(bus,dev); called|=32;
            }
            u64 requests=(path&1)?2:0;
            probe_prerequisites(alloc+0xd80,called,port,cret,pret,dma,mret,closed);
            probe_store(alloc,data8,read_status,boot,((u64)(u32)opened<<32)|path,requests);
        }
    }
    if (!empty()) return result;
    M->control=(status<<32)|READY; M->a=alloc; M->p=p; M->e=e;
    M->boot=boot; M->start=0; M->last=0; M->count=0;
    M->diag=(attempts<<56)|(flags<<48)|((count>4096?4096:count)<<32)|(u32)pir;
    M->saved=saved; M->inside=inside;
    fence(); M->magic=seal(); fence();
    return result;
}

/* Pointer validation precedes ANY lease dereference. A mailbox alone cannot
 * mint ownership: lease/cookie/tuple must match the fully published startup. */
static __attribute__((noinline)) u64 valid(void) {
    if ((M->magic&0xffffffff00000000ULL)!=MAGIC || !M->boot || M->magic!=seal()) return 0;
    u64 ctl=M->control, status=ctl>>32, phase=(u32)ctl;
    if (status<OWNED || status>CHANGED || phase<READY || phase>PUBLISHING) return 0;
    if (M->diag & 0x00fc000000000000ULL) return 0;
    u64 tries=M->diag>>56, b=(M->diag>>32)&0xffff;
    if (tries>1 || b>4096) return 0;
    if (status!=OWNED) {
        if (status<=ZERO && M->a) return 0;
        if ((status==CONTEXT && tries) || (status==HEAP && tries) ||
            (status>=ZERO && tries!=1)) return 0;
        return 1;
    }
    u64 a=M->a,p=M->p,e=M->e,boot=M->boot;
    if (tries!=1 || b<1 || b>4091 || (M->diag&0x0003000000000000ULL) || (s32)(u32)M->diag>=0 ||
        (M->saved&0x4000) || (M->inside&0xc000) || !pool(p,e) || !layout(a,p,e)) return 0;
    const volatile u64 *l=(const volatile u64 *)a;
    u64 c=command(a), data=c+128;
    return l[L_MAGIC]==LEASE && l[L_COOKIE]==(a^p^e^boot^SALT) &&
        l[L_A]==a && l[L_N]==N && l[L_P]==p && l[L_E]==e &&
        l[L_ALPAR]==p+(a-e) && l[L_C]==c && l[L_CLPAR]==p+(c-e) &&
        l[L_DATA]==data && l[L_DLPAR]==p+(data-e) && l[L_BOOT]==boot &&
        l[L_DIAG]==M->diag && l[L_SAVED]==M->saved && l[L_INSIDE]==M->inside &&
        (u32)l[L_PIR]==(u32)M->diag && l[L_FLAGS]==0 &&
        l[L_COUNT]==b && l[L_HEADROOM]==4092-b ? a:0;
}
static __attribute__((noinline)) int patterns(u64 a) {
    /* valid() is mandatory at each callsite; addresses recomputed, not loaded. */
    u64 c=command(a),d=c+128,cs=0,ds=0;
    for (u32 i=0;i<8;++i) { u64 v=Q(c+8ULL*i); if(v!=pattern(i,0x434d445041543031ULL)) return 0; cs+=v; }
    for (u32 i=0;i<256;++i) { u64 v=Q(d+8ULL*i); if(v!=pattern(i,0x4441544150415431ULL)) return 0; ds+=v; }
    return Q(a+8*L_CMDSUM)==cs && Q(a+8*L_DATASUM)==ds;
}
static int ui(u8 reason) {
    return Y(0x934161)==reason && Q(0x306fc68)==0x30700d0 && Q(0x30700d0)==0x949cb8;
}
static int hdd(void) {
    return Y(0x241c8d5)==1 && Y(0x241c8c8)==0 && Q(0x241c860)==3 &&
        Q(0x241c888)==0 && Q(0x241c890)==0 && Q(0x241c898)==0 && W(0x3055180)==0;
}
static void phase(u32 p) { M->control=(M->control&0xffffffff00000000ULL)|p; fence(); }
/* v12/v13: the sector build + HDD write, shared by the TERMINAL tick and the
 * shutdown hook. Every gate is re-verified inside; publishing moves the
 * mailbox to CONSUMED so exactly one write lands per ownership. v13 adds the
 * `fast` delivery: the stalled path keeps the full 20s/count==100 facts, the
 * clean auto-return path flushes the honest partial timer instead. */
static __attribute__((noinline)) void write_snapshot(u64 result,u64 fast);
static void tick(void) {
    u64 lease=valid();
    if (!lease) return;
    u32 p=(u32)M->control;
    if (p==READY) {
        if (!ui(0) || !hdd()) return;
        u64 now=native_clock();
        if (!now || valid()!=lease || !ui(0) || !hdd()) return;
        if (M->start || M->last || M->count || now<M->boot) return;
        M->start=now; M->last=now; M->count=0; fence(); phase(TIMER); return;
    }
    if (p!=TIMER) return;
    if (!ui(0)) { phase(ABORTED); return; }
    u64 now=native_clock();
    if (valid()!=lease) return;
    if (!now || !ui(0)) { phase(ABORTED); return; }
    u64 start=M->start,last=M->last,count=M->count;
    if (!start || start<M->boot || last<start || now<last || count>100) { phase(ABORTED); return; }
    if (count<100) ++count;
    M->last=now; M->count=count;
    if (now-start<DELAY || count<100) return;
    if (valid()!=lease || !ui(0)) { phase(ABORTED); return; }
    if (!hdd()) return;
    if (lease>1 && !patterns(lease)) { phase(ABORTED); return; }
    phase(PUBLISHING);
    if (valid()!=lease || !ui(0)) { phase(ABORTED); return; }
    if (!hdd()) { phase(TIMER); return; }
    phase(TERMINAL);
    if (valid()!=lease || !ui(0)) { phase(ABORTED); return; }
    if (!hdd()) { phase(TIMER); return; }
    *(volatile u8 *)0x934161ULL=2; fence();
    /* v12: self-delivery. A physical-disc launch that sticks in the emulator's
     * disc-init never reaches a clean shutdown, so the shutdown-hook snapshot
     * would never fire. Publish at TERMINAL instead; write_snapshot re-verifies
     * lease/ui(2)/hdd/timing/patterns and is idempotent (after it runs,
     * control is CONSUMED). v13: a launch that returns cleanly before the
     * window closes never reaches this tick; that case is flushed from the
     * shutdown hook (write_snapshot_fast, partial-timer facts). */
    write_snapshot(0,0);
}
u64 owned_refresh(u64 a,u64 b,u64 c,u64 d,u64 e,u64 f,u64 g,u64 h) {
    u64 result=native_refresh(a,b,c,d,e,f,g,h); tick(); return result;
}
static __attribute__((noinline)) void write_snapshot(u64 result,u64 fast) {
    u64 lease=valid();
    if (!lease || (u32)M->control!=TERMINAL || !ui(2) || !hdd()) return;
    u64 now=__builtin_readcyclecounter(), last=M->last, count=M->count;
    if (!M->start || M->start<M->boot || last<M->start || now<last ||
        now-last>120ULL*(1ULL<<26)) return;
    /* v13: fast=1 is the clean auto-return flush. Its timer facts are the
     * honest partial run (at least one tick, window not yet closed); every
     * other gate stays identical to the stalled self-delivery. */
    if (fast ? (count<1 || count>100 || last-M->start>=DELAY)
            : (last-M->start<DELAY || count!=100)) return;
    if (lease>1 && !patterns(lease)) return;
    u64 marker=M->control;
    if (valid()!=lease || M->control!=marker || !ui(2) || !hdd()) return;
    phase(CONSUMED);
    volatile u64 sec[64]; volatile u64 statbuf[6];
    for (u32 i=0;i<64;++i) sec[i]=0;
    for (u32 i=0;i<6;++i) statbuf[i]=0;
    sec[0]=0x4f574e5345433100ULL; /* OWNSEC1 + NUL */
    sec[1]=0x0001000000000200ULL; sec[2]=marker; sec[3]=now;
    sec[4]=0xb46100; sec[5]=2; sec[6]=result;
    sec[7]=M->a; /* exact allocator return; never a lease on a decline */
    for (u32 i=0;i<12;++i) sec[8+i]=MQ[i];
    if (lease>1) {
        const volatile u64 *l=(const volatile u64 *)lease;
        for (u32 i=0;i<L_END;++i) sec[20+i]=l[i];
        sec[62]=l[L_OPEN]; sec[63]=l[L_CLOSE]; /* firmware-route probe results */
        sec[42]=1; sec[43]=Q(command(lease)); sec[44]=Q(command(lease)+56);
        sec[45]=Q(command(lease)+128); sec[46]=Q(command(lease)+128+2040);
    }
    sec[47]=Q(0x306fc68); sec[48]=Q(0x30700d0);
    sec[49]=Q(0x241c860); sec[50]=Q(0x241c888); sec[51]=Q(0x241c890); sec[52]=Q(0x241c898);
    sec[53]=((u64)W(0x241c850)<<32)|W(0x241c8a8);
    sec[54]=((u64)W(0x3055180)<<32)|((u64)Y(0x241c8c8)<<24)|((u64)Y(0x241c8d5)<<16)|((u64)Y(0x934161)<<8);
    if (valid()!=lease || M->control!=((marker&0xffffffff00000000ULL)|CONSUMED) || !ui(2) || !hdd()) return;
    s32 fd=stock_ufs_open(0,"/tmp/netemu_owned_snapshot.bin");
    if (fd<0 || fd>7) return;
    if (!stock_ufs_stat(fd,(void *)statbuf) && statbuf[5]==65536) {
        sec[55]=(u32)fd;
        for (u32 i=0;i<6;++i) sec[56+i]=statbuf[i];
        s64 written=stock_raw_write(fd,0,(const void *)sec,512);
        if (written==512 && lease>1) {
            /* Reuse the existing bounded stack sector; copy only safe records. */
            for (u32 i=0;i<64;++i) sec[i]=Q(lease+0xc00+8ULL*i);
            (void)stock_raw_write(fd,512,(const void *)sec,512);
        }
    }
    (void)stock_ufs_close(fd);
}
/* v13: clean auto-return flush. A physical-disc launch that returns to the
 * XMB before the DELAY window closes never reaches the TERMINAL tick, so
 * v12 wrote nothing on that path (test 4: stale snapshot, no fresh records).
 * Enter only from the disc-init shutdown hook, promote through the same
 * guarded ladder as the tick, and deliver with the partial-timer facts.
 * Fail-open: any unexpected state leaves the mailbox and the stock path
 * untouched. */
static __attribute__((noinline)) void write_snapshot_fast(u64 result) {
    u64 lease=valid();
    if (!lease) return;
    if ((u32)M->control!=TIMER) return;
    u64 last=M->last,count=M->count;
    if (!M->start || M->start<M->boot || last<M->start ||
        count<1 || count>100 || last-M->start>=DELAY) return;
    if (!ui(0) || !hdd()) return;
    if (lease>1 && !patterns(lease)) return;
    phase(PUBLISHING);
    if (valid()!=lease || !ui(0)) { phase(ABORTED); return; }
    if (!hdd()) { phase(TIMER); return; }
    phase(TERMINAL);
    if (valid()!=lease || !ui(0)) { phase(ABORTED); return; }
    if (!hdd()) { phase(TIMER); return; }
    *(volatile u8 *)0x934161ULL=2; fence();
    write_snapshot(result,1);
}
u64 owned_shutdown(u64 a,u64 b,u64 c,u64 d,u64 e,u64 f,u64 g,u64 h) {
    u64 result=native_shutdown(a,b,c,d,e,f,g,h);
    /* v13: two deliveries from the same hooked disc-init shutdown. reason==2
     * is the stalled-exit retry: the tick already marked TERMINAL but the
     * delivery was gated (control is CONSUMED after a landed write, so this
     * cannot double-write). Otherwise the return was clean and fast: flush
     * the partial-timer snapshot now, or nothing is ever recorded. */
    if (a==0xb46100 && b==2) {
        if (Y(0x934161)==2) write_snapshot(result,0);
        else write_snapshot_fast(result);
    }
    return result;
}
