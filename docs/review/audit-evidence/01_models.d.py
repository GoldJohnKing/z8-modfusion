"""D 组核查 1：15 个修改版模型文件逐个核对（只读注册表常量，计算全部独立实现）。
用法：uv run python build/audit-exp-d/01_models.py
输出：build/audit-exp-d/01_models.out.txt
"""
import hashlib, json, struct, sys, zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from z8aio import pcnnp, qdata  # 只取常量表

stock = (ROOT / "build/inputs/stock_main.bi").read_bytes()
SUB = ROOT / "refs/expeed7-models"
out_lines = []
def p(*a):
    s = " ".join(str(x) for x in a)
    out_lines.append(s); print(s)

p("stock_main sha256", hashlib.sha256(stock).hexdigest(), len(stock))
p("submodule HEAD", __import__("subprocess").run(["git","-C",str(SUB),"rev-parse","HEAD"],capture_output=True,text=True).stdout.strip())
p("submodule status --porcelain:", repr(__import__("subprocess").run(["git","-C",str(SUB),"status","--porcelain"],capture_output=True,text=True).stdout))

rows = []
fail = 0
def chk(cond, msg):
    global fail
    if not cond:
        fail += 1
        p("  FAIL:", msg)

for key, cat in pcnnp.CATEGORIES.items():
    rec = stock[cat.offset: cat.offset + cat.header]
    h18, h20, h28 = struct.unpack_from("<QQQ", rec, 0x18)
    chk(rec[:5] == b"PCNNP", f"{key} stock magic")
    chk((h18, h20, h28) == (cat.header, cat.body, cat.total), f"{key} stock len fields {(h18,h20,h28)} vs {(cat.header,cat.body,cat.total)}")
    chk(hashlib.sha256(rec).hexdigest() == cat.header_sha256, f"{key} header sha")
    chk(cat.offset + cat.header + cat.body <= cat.offset + cat.total, f"{key} body beyond total")
    stock_body = stock[cat.offset + cat.header: cat.offset + cat.header + cat.body]
    pad = stock[cat.offset + cat.header + cat.body: cat.offset + cat.total]
    p(f"[PCNNP {key}] {cat.label} offset={cat.offset:#x} header={cat.header:#x} body={cat.body} total={cat.total} "
      f"body_off={cat.offset+cat.header:#x} body_end={cat.offset+cat.header+cat.body:#x} rec_end={cat.offset+cat.total:#x} "
      f"pad_len={len(pad)} pad_allzero={pad == bytes(len(pad))} stock_body_sha256={hashlib.sha256(stock_body).hexdigest()} default={cat.default_variant}")
    for vk, var in cat.variants.items():
        if var.file is None:
            p(f"   variant {vk}: label={var.label!r} (stock, no file)")
            continue
        path = SUB / "optimized_models" / "ipu" / var.file
        raw = path.read_bytes()
        fsha = hashlib.sha256(raw).hexdigest()
        body = raw[0x40:]
        bsha = hashlib.sha256(body).hexdigest()
        hdr_ok = raw[:0x40] == stock[cat.offset: cat.offset + 0x40]
        # Z8M1 header decode
        hdr_body_len = struct.unpack_from("<I", raw, 0x10)[0]
        body_crc = struct.unpack_from("<I", raw, 0x14)[0]
        hdr_crc = struct.unpack_from("<I", raw, 0x3C)[0]
        calc_hdr_crc = zlib.crc32(raw[:0x3C]) & 0xFFFFFFFF
        calc_body_crc = zlib.crc32(body) & 0xFFFFFFFF
        diff = sum(1 for a, b in zip(stock_body, body) if a != b)
        ok = (len(raw) == cat.body + 0x40 and fsha == var.file_sha256 and bsha == var.body_sha256 and hdr_ok
              and raw[:4] == b"Z8M1" and hdr_body_len == cat.body and hdr_crc == calc_hdr_crc and body_crc == calc_body_crc)
        chk(ok, f"{key}:{vk} file check")
        p(f"   variant {vk}: label={var.label!r} file={var.file} exists={path.is_file()} len={len(raw)} (expect {cat.body+0x40})")
        p(f"      file_sha256={fsha} table={var.file_sha256} match={fsha==var.file_sha256}")
        p(f"      body_sha256={bsha} table={var.body_sha256} match={bsha==var.body_sha256}")
        p(f"      first64==stock_rec_header: {hdr_ok}; Z8M1 hdr: magic={raw[:4]!r} +0x10 body_len={hdr_body_len} +0x14 body_crc32={body_crc:#010x} calc={calc_body_crc:#010x} +0x3C hdr_crc32={hdr_crc:#010x} calc={calc_hdr_crc:#010x}")
        p(f"      hdr[0:0x40]={raw[:0x40].hex()}")
        p(f"      diff_bytes_vs_stock_body={diff}")
        rows.append((key, vk, var.file, len(raw), fsha, bsha, "ok" if ok else "FAIL"))
    p(f"      stock header[{cat.header}] = {rec.hex()}")

for key, cat in qdata.CATEGORIES.items():
    end = cat.offset + cat.body
    stock_payload = stock[cat.offset:end]
    ssha = hashlib.sha256(stock_payload).hexdigest()
    chk(ssha == cat.stock_sha256, f"{key} stock sha")
    p(f"[QDATA {key}] {cat.label} offset={cat.offset:#x} body={cat.body} end={end:#x} stock_sha256={ssha} table={cat.stock_sha256} match={ssha==cat.stock_sha256} default={cat.default_variant}")
    p(f"      stock first 64 = {stock_payload[:64].hex()}")
    p(f"      stock last  64 = {stock_payload[-64:].hex()}")
    for vk, var in cat.variants.items():
        if var.file is None:
            p(f"   variant {vk}: label={var.label!r} (stock, no file)")
            continue
        path = SUB / "optimized_models" / "neupro_s" / var.file
        raw = path.read_bytes()
        fsha = hashlib.sha256(raw).hexdigest()
        h16 = raw[:16] == stock_payload[:16]
        diff = sum(1 for a, b in zip(stock_payload, raw) if a != b)
        ok = (len(raw) == cat.body and fsha == var.file_sha256 and h16)
        chk(ok, f"{key}:{vk} file check")
        p(f"   variant {vk}: label={var.label!r} file={var.file} exists={path.is_file()} len={len(raw)} (expect {cat.body})")
        p(f"      file_sha256={fsha} table={var.file_sha256} match={fsha==var.file_sha256}")
        p(f"      first16={raw[:16].hex()} stock_first16={stock_payload[:16].hex()} match={h16}; diff_bytes_vs_stock={diff}")
        p(f"      first 64 = {raw[:64].hex()}")
        p(f"      last  64 = {raw[-64:].hex()}")
        rows.append((key, vk, var.file, len(raw), fsha, fsha, "ok" if ok else "FAIL"))

# 上游 e7_weights 与 stock 区间比较（交叉证据）
p("")
p("== upstream e7_weights vs stock MAIN regions ==")
for key, cat in pcnnp.CATEGORIES.items():
    up = (SUB / "e7_weights/ipu" / {"700":"pcnnp_700_people.bin","740":"pcnnp_740_animal.bin","744":"pcnnp_744_bird.bin","750":"pcnnp_750_vehicle.bin","754":"pcnnp_754_airplane.bin"}[key]).read_bytes()
    reg = stock[cat.offset: cat.offset + cat.total]
    p(f"PCNNP {key}: upstream len={len(up)} region len={len(reg)} identical={up == reg} up_sha={hashlib.sha256(up).hexdigest()}")
for key, name in (("qdata_ani","qdata_animal.bin"),("qdata_veh","qdata_vehicle.bin")):
    up = (SUB / "e7_weights/neupro_s" / name).read_bytes()
    reg = stock[qdata.CATEGORIES[key].offset: qdata.CATEGORIES[key].offset + qdata.CATEGORIES[key].body]
    p(f"QDATA {key}: upstream len={len(up)} region len={len(reg)} identical={up == reg}")

p("")
p(f"TOTAL model files checked: {len(rows)}; failures: {fail}")
(ROOT / "build/audit-exp-d/01_models.out.txt").write_text("\n".join(out_lines) + "\n")
