
import hashlib
dec = open('build/inputs/Z_8_0311.dec','rb').read()
stock = open('build/inputs/stock_main.bi','rb').read()
print('dec len', len(dec))
print('bytes at 0x8E0D4..0x8E0F4:', dec[0x8E0D4:0x8E0F4].hex())
seg = dec[0x8E0F4:0x8E0F4+len(stock)]
print('MAIN at 0x8E0F4 equals stock_main:', seg == stock, hashlib.sha256(seg).hexdigest()[:16])
print('module dir header [32,48):', dec[32:48].hex())
