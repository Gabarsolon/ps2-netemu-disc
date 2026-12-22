from pathlib import Path

ROOT = Path(r'C:\Users\remus\ps2-netemu-disc')
d37 = (ROOT / 'local_only' / 'lv1_mem_300000_700000.bin').read_bytes()
d78 = (ROOT / 'local_only' / 'lv1_mem_700000_800000.bin').read_bytes()

print('=== around 0x6aa5b8 in dump37 ===')
off = 0x6aa000 - 0x300000
chunk = d37[off:off+0x1000]
print(repr(chunk[:2048].decode('latin1', errors='replace')))

print('=== around 0x781b80 in dump78 ===')
off2 = 0x781b80 - 0x700000
print('0x781b80 bytes:', d78[off2:off2+64].hex())
# Check if 0x781b80..+0x200 has blr/strings nearby
chunk2 = d78[off2:off2+0x400]
import re
for m in re.finditer(b'[ -~]{5,}', chunk2):
    print('  str', hex(0x781b80 + m.start()), m.group())
