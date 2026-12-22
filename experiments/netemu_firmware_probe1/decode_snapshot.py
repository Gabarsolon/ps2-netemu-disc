"""Offline OWNSEC1 v1 decoder. Probes 7y/7z retain safe VUART headers and the READ(10) first word."""
from pathlib import Path
import argparse, hashlib, json, struct
MASK=(1<<64)-1
MAGIC=0x4f574e3100000000
LEASE=0x4f574e4c45415331
SALT=0xb56d847ace390f21
STATUSES={1:'owned',2:'context declined',3:'heap admission declined',4:'allocator zero',5:'allocator return rejected',6:'post-allocation metadata/context changed'}
LEASE_FIELDS=['magic','cookie','A','N','P','E','allocation LPAR','command EA','command LPAR',
              'data EA','data LPAR','boot TB','startup native result','diagnostic','saved MSR','inside MSR',
              'SPR088','handshake flags (both zero)','admission B','headroom to B4092','command checksum','data checksum']
def decode(data):
    if len(data) not in (512,1024,65536):raise ValueError('Expected 512/1024-byte snapshot or 65536-byte precreated file')
    q=struct.unpack('>64Q',data[:512])
    def need(condition,message):
        if not condition:raise ValueError(message)
    need(q[0]==0x4f574e5345433100 and q[1]==0x1000000000200,'Wrong OWNSEC1 version/size')
    need(q[4:6]==(0xb46100,2),'Wrong shutdown context')
    m=q[8:20]; status=q[2]>>32
    extension=int.from_bytes(data[512:520],'big') if len(data)>=1024 else 0
    need(status in STATUSES and q[2]&0xffffffff==3,'Wrong terminal marker/status')
    need(m[1]==(status<<32)|4,'Mailbox not consumed')
    x=m[2]^m[3]^m[4]^m[5]^m[9]^m[10]^m[11]^status
    x^=x>>33;x=x*0xff51afd7ed558ccd&MASK;x^=x>>33
    need(m[0]==MAGIC|((x^(x>>32))&0xffffffff),'Publication checksum mismatch')
    attempts=m[9]>>56; count=(m[9]>>32)&0xffff; flags=(m[9]>>48)&3
    need(q[7]==m[2],'Allocator return mismatch')
    need(not(m[9]&0x00fc000000000000) and attempts<=1 and count<=4096,'Malformed diagnostics')
    # Timer facts: the stalled self-delivery ran the full 20s window with
    # count==100. v13 (extension ...00000d) also records the clean
    # auto-return flush: the honest partial run (>=1 tick, window not yet
    # closed). Earlier markers keep the full-window requirement.
    stalled=m[7]-m[6]>=20*79800000 and m[8]==100
    fast=extension==0x4f574e375a00000d and not stalled and 1<=m[8]<=100 and m[7]-m[6]<20*79800000
    need(0<m[5]<=m[6]<=m[7]<=q[3] and (stalled or fast),'Invalid boot/timer facts')
    need(q[3]-m[7]<=120*(1<<26),'Stale snapshot')
    need(q[47:53]==(0x30700d0,0x949cb8,3,0,0,0) and q[54]==0x10200,'UI/HDD/reason mismatch')
    need(0<=q[55]<=7 and q[61]==65536,'Invalid fd/stat fields')
    lease={}
    if status==1:
        l=q[20:42];a,p,e,boot=m[2:6];c=(a+0x107f)&~127;d=c+128
        need(p and p%0x100000==0 and p<=MASK-0x100000 and e&~0xf800000==0x80000000,'Pool geometry')
        need(a%64==0 and e+0x20000<=a<=e+0x60000-8192,'Allocation bounds')
        need(attempts==1 and flags==0 and m[9]&0x80000000 and not(m[10]&0x4000) and not(m[11]&0xc000),'Startup context')
        need(c>=a+0x1000 and d+2048<=a+8192 and c%128==d%128==0,'Layout')
        need(l[:12]==(LEASE,a^p^e^boot^SALT,a,8192,p,e,p+a-e,c,p+c-e,d,p+d-e,boot),'Lease tuple mismatch')
        need(l[13:16]==(m[9],m[10],m[11]) and l[16]&0xffffffff==m[9]&0xffffffff and l[17]==0 and 1<=l[18]<=4091 and l[18]==count and l[19]==4092-l[18],'Lease guards')
        def pattern(i,salt):return salt^(0x0101010101010101*i&MASK)
        cs=sum(pattern(i,0x434d445041543031) for i in range(8))&MASK
        ds=sum(pattern(i,0x4441544150415431) for i in range(256))&MASK
        need(l[20:]==(cs,ds) and q[42]==1,'Pattern checksums/verdict')
        need(q[43:47]==(pattern(0,0x434d445041543031),pattern(7,0x434d445041543031),pattern(0,0x4441544150415431),pattern(255,0x4441544150415431)),'Pattern samples')
        lease={k:hex(v) for k,v in zip(LEASE_FIELDS,l)}
    else:
        need((status>4 or m[2]==0) and q[20:47]==(0,)*27,'Declined snapshot contains lease data')
        need(attempts==(0 if status in (2,3) else 1),'Declined attempt count')
    probe7y=probe7z=None
    supported_extensions=(0x4f574e3759000001,0x4f574e375a000001,0x4f574e375a000002,0x4f574e375a000003,0x4f574e375a000004,0x4f574e375a000005,0x4f574e375a000006,0x4f574e375a000007,0x4f574e375a000008,0x4f574e375a000009,0x4f574e375a00000b,0x4f574e375a00000c,0x4f574e375a00000d)
    need(extension==0 or extension in supported_extensions,f'Unsupported snapshot extension: 0x{extension:016x}')
    need(extension!=0 or not any(data[512:1024]),'Missing snapshot extension magic')
    probe_v11=None
    if extension in (0x4f574e375a00000b,0x4f574e375a00000c,0x4f574e375a00000d):
        # v11 layout (owned.c): x[i] = alloc[0xc00+8i]; three vuart records at
        # 0xc20/0xc80/0xce0, region-0 storage record at 0xd40, prerequisites at
        # 0xd80 (PREQ0001, called, port, cret, pret, dma, mret, closed),
        # device identity (of/bus/dev) at 0xdc0; sector-1 q62/q63 hold the
        # probe's data8/read_status (lease L_OPEN/L_CLOSE aliases).
        need(status==1,'v11 needs ownership')
        x=struct.unpack('>64Q',data[512:1024])
        def rc(word):return struct.unpack('>i',struct.pack('>I',word&0xffffffff))[0]
        need(x[2]==m[5],'v11 boot mismatch')
        need(x[1] in (0,2),'v11 request count')
        pathbits=x[3]&0xffffffff
        need(pathbits&~0xf==0,'v11 path bits')  # v15: bit 8 = READ CAPACITY media present
        kinds={1:'write_error',2:'short_write',3:'read_error',4:'timeout',5:'wrong_reply',6:'reply_ok',7:'oversized_read'}
        records=[]
        for slot,(port,op,param) in zip((4,16,28),((10,0x5004,0x29),(10,0x5004,0x5a),(10,0x5004,0x46))):
            r=x[slot:slot+12];header=struct.pack('>8Q',*r[4:12])
            need(r[0]==(port<<48)|(op<<32)|param,'v11 request identity/order mismatch')
            length=r[2]&0xffffffff;kind=r[3]>>56
            need(kind in kinds and length<=(0x38 if op==0x5004 else 0x70),'v11 result/length')
            st=int.from_bytes(header[0x22:0x24],'big') if length>=0x24 else None
            fl=header[0x38] if length>=0x39 else None
            need(r[3]&0xffff==(st or 0) and (r[3]>>16&255)==(fl or 0),'v11 parsed status/flags mismatch')
            if kind==6:
                need(header[:4]==bytes.fromhex('0000face') and int.from_bytes(header[0x10:0x18],'big')==op,'v11 reply identity')
            records.append(dict(port=port,op=hex(op),param=hex(param),result=kinds[kind],
                write_status=rc(r[1]>>32),write_bytes=r[1]&0xffffffff,
                read_status=rc(r[2]>>32),reply_bytes=length,
                status=None if st is None else hex(st),flags=None if fl is None else hex(fl),
                header_00_3f=header.hex()))
        need(x[48]==0x5052455130303031,'v11 prerequisite schema')
        called=x[49]
        need(called&~0x3f==0 and called&1==1,'v11 prerequisite calls')
        dma=x[53];closed=rc(x[55])
        of,bus,dev=x[56],x[57],x[58]
        need(of<=1 and (bus,dev)==((4,2) if of else (0,0)),'v11 device identity values')
        s0,ares,d0=x[40],x[41],x[42]
        need(s0>>32==0 and ares>>32==0,'v11 storage status words')
        probe_v11=dict(requests=x[1],opened=rc(x[3]>>32),path_bits=pathbits,
            read_capacity_media_present=bool(pathbits&8),
            device=dict(repo_enum_5_5_ret=of,bus_id=bus,dev_id=dev,
                event_port=hex(x[50]),irq_connect_status=rc(x[51]),preauth_status=rc(x[52]),
                dma_region=hex(dma),map_status=rc(x[54]),close_status=closed,
                called_mask=hex(called)),
            auth=records,
            region0_read=dict(storage_read_status=rc(s0),async_result=ares&0xffffff,
                async_status=rc(ares>>32),first8=hex(d0),
                delivered='placeholder' if d0==0x058000339b000000 else ('cd001' if (d0>>8)==0x01434430303101 else 'other')),
            atapi_read10=dict(ret_status=rc(q[63]),data8=hex(q[62]),
                signature='inq_stale' if q[62]==0x058000339b000000 else ('cd001' if (q[62]>>8)==0x01434430303101 else 'other')))
    elif extension in supported_extensions:
        version='7y' if extension==0x4f574e3759000001 else '7z'
        polling=extension in (0x4f574e375a000004,0x4f574e375a000005,0x4f574e375a000006,0x4f574e375a000007,0x4f574e375a000008,0x4f574e375a000009)
        subop=0x29 if extension in (0x4f574e375a000008,0x4f574e375a000009) else 0x46
        expected=([(10,0x5004,2),(10,0x5004,0x29),(10,0x5005,0x13),(10,0x5005,0),(2,0x5005,0x13)]
                  if version=='7y' else [(10,0x5004,subop),(10,0x5005,0x13),(10,0x5005,0)] if int.from_bytes(data[520:528],'big')==3 else [])
        x=struct.unpack('>64Q',data[512:1024])
        sequence=([(10,0x5005,0x13),(10,0x5005,0)] if extension==0x4f574e375a000006
                  else [(10,0x5004,subop),(10,0x5005,0x13),(10,0x5005,0)])
        if polling:
            expected=sequence[:x[1]] if x[1]<=len(sequence) else []
        need(status==1 and x[1]==len(expected) and x[2]==m[5],version+' extension count/boot mismatch')
        need(x[3]&0xfffffff8==0,version+' reserved flags')
        if version=='7z':
            gate=bool(x[3]&1) and (extension not in (0x4f574e375a000003,0x4f574e375a000004,0x4f574e375a000005,0x4f574e375a000006) or x[55]==0)
            need(gate==bool(expected),version+' request gate mismatch')
        records=[]
        kinds={1:'write_error',2:'short_write',3:'read_error',4:'timeout' if version=='7y' or polling else 'short_reply',5:'wrong_reply',6:'reply_ok',7:'oversized_read'}
        for i,(port,op,param) in enumerate(expected):
            r=x[4+12*i:16+12*i]; header=struct.pack('>8Q',*r[4:])
            need(r[0]==port<<48|op<<32|param,version+' request identity/order mismatch')
            length=r[2]&0xffffffff; kind=r[3]>>56
            need(kind in kinds and length<=(0x38 if op==0x5004 else 0x70),version+' result/length')
            st=int.from_bytes(header[0x22:0x24],'big') if length>=0x24 else None
            reply_flags=header[0x38] if length>=0x39 else None
            need(r[3]&0xffff==(st or 0) and r[3]>>16&255==(reply_flags or 0),version+' parsed status/flags mismatch')
            if kind==6:
                need(length==(0x38 if op==0x5004 else 0x70),version+' incomplete successful reply')
                need(header[:4]==bytes.fromhex('0000face') and int.from_bytes(header[0x10:0x18],'big')==op,version+' reply identity')
            records.append(dict(port=port,op=hex(op),param=hex(param),result=kinds[kind],
                write_status=struct.unpack('>i',struct.pack('>I',r[1]>>32))[0],write_bytes=r[1]&0xffffffff,
                read_status=struct.unpack('>i',struct.pack('>I',r[2]>>32))[0],reply_bytes=length,
                status=None if st is None else hex(st),flags=None if reply_flags is None else hex(reply_flags),
                header_00_3f=header.hex()))
        if polling and records:
            need(all(r['result']=='reply_ok' for r in records[:-1]),'7z overlapping request sequence')
            need(len(records)==len(sequence) or records[-1]['result']!='reply_ok','7z completed prefix stopped unexpectedly')
        probe=dict(auth_before_open=version=='7y',requests=records,
            open_status=struct.unpack('>i',struct.pack('>I',x[3]>>32))[0],
            dma_mapped=bool(x[3]&1),first_word_changed=bool(x[3]&2),pvd_signature=bool(x[3]&4),
            read_status=hex(q[63]),read_first8=hex(q[62]),
            content_proven=bool(x[3]&4) and q[63]==0 and q[62]>>8==0x01434430303101)
        if extension in (0x4f574e375a000002,0x4f574e375a000003,0x4f574e375a000004,0x4f574e375a000005,0x4f574e375a000006):
            polled=extension in (0x4f574e375a000003,0x4f574e375a000004,0x4f574e375a000005,0x4f574e375a000006)
            masks=(0,35,43,59) if polled else (0,39,47,63)
            need(x[48]==0x5052455130303031 and x[49] in masks,'7z prerequisite schema')
            mask=x[49]
            need(bool(x[3]&1)==bool(mask==masks[-1] and x[54]==0),'7z prerequisite mapping mismatch')
            def rc(word):return struct.unpack('>i',struct.pack('>I',word&0xffffffff))[0]
            probe['prerequisites']=dict(call_mask=hex(mask),
                event_port=hex(x[50]) if mask&1 else None,
                irq_event_status=rc(x[51]) if mask&2 else None,
                irq_plug_status=rc(x[52]) if mask&4 else None,
                dma_address=hex(x[53]) if mask&8 else None,
                map_status=rc(x[54]) if mask&16 else None,
                close_status=rc(x[55]) if mask&32 else None)
            for field,index,bit in [('irq_event',51,2),('irq_plug',52,4),('map',54,16),('close',55,32)]:
                probe['prerequisites'][field+'_raw']=hex(x[index]) if mask&bit else None
            probe['completion_mode']='polled_no_guest_irq_claim' if polled else 'guest_irq_9_attempt'
            if polling:probe['reply_mode']='bounded_poll_single_outstanding'
        if version=='7y':probe7y=probe
        else:probe7z=probe
    legacy_probe=status==1 and probe7y is None and probe7z is None and probe_v11 is None
    return dict(format='OWNSEC1',version=1,status=STATUSES[status],timebase=hex(q[3]),
        delivery='clean_fast_return' if fast else 'stalled_terminal',
        original_shutdown_result=hex(q[6]),mailbox=[hex(v) for v in m],
        attempts=attempts,admission_B=count,primary_h=m[9]>>30&1,initial_handshake_nonzero_flags=flags,
        allocator_return=hex(q[7]),owned_pointer=hex(m[2]) if status==1 else None,
        requested_N=8192 if attempts else 0,
        lease=lease,pattern_pass=q[42]==1,ui_hdd_valid=True,fd=q[55],stat=[hex(v) for v in q[56:62]],
        probe7y=probe7y,probe7z=probe7z,probe_v11=probe_v11,probe_open_ret=hex(q[62]) if legacy_probe else None,probe_close_ret=hex(q[63]) if legacy_probe else None,
        probe_open_signed=struct.unpack('>q',struct.pack('>Q',q[62]))[0] if legacy_probe else None,
        probe_note=('7y: see probe7y for auth and READ(10)' if probe7y else '7z: see probe7z for auth and READ(10)' if probe7z else
                    'v11: see probe_v11 for the three auth records, region-0 read and device identity' if probe_v11 else
                    'SURVIVED open+close; open_ret/close_ret are the live LV1 returns'
                    if status==1 else 'probe did not run (owned block not obtained)'),
        trailing_bytes_zero=not any(data[1024:] if probe7y or probe7z or probe_v11 else data[512:]),file_sha256=hashlib.sha256(data).hexdigest(),
        limits='Hardware access and durable UFS delivery require console evidence. Optical probes require external A+B RAM patches; restore stock SELF after each test. Only VUART header bytes 00..3f are persisted.')
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('input',type=Path);ap.add_argument('--output',type=Path);a=ap.parse_args()
    result=decode(a.input.read_bytes());text=json.dumps(result,indent=2)+'\n'
    if a.output:
        allowed=Path(__file__).resolve().parents[2]/'local_only/owned_control'
        need=a.output.resolve();assert need.is_relative_to(allowed.resolve()),'Generated reports stay under local_only/owned_control'
        a.output.write_text(text)
    else:print(text,end='')
if __name__=='__main__':main()
