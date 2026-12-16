"""D 组核查 1c：替换版 body 与原厂 body 的结构保持程度（零字节分布、差异分布、段头保持）。
用法：uv run python build/audit-exp-d/10_layout.py"""
import struct, sys, re
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from z8aio import models as reg
stock = (ROOT / "build/inputs/stock_main.bi").read_bytes()
out = []
def p(*a):
    s = " ".join(str(x) for x in a); out.append(s); print(s)
for key in sorted(reg.CATEGORIES):
    c = reg.CATEGORIES[key]; h = int(getattr(c, "header", 0))
    sb = np.frombuffer(stock[c.offset + h: c.offset + h + c.body], dtype=np.uint8)
    for vk, var in sorted(c.variants.items()):
        if var.file is None: continue
        sub = "ipu" if hasattr(var, "body_sha256") else "neupro_s"
        raw = (ROOT / "refs/expeed7-models/optimized_models" / sub / var.file).read_bytes()
        rb = np.frombuffer(raw[0x40:] if sub == "ipu" else raw, dtype=np.uint8)
        d = sb != rb
        z0 = (sb == 0); z1 = (rb == 0)
        zdis = (z0 != z1).sum()
        # 最长公共前缀与最长公共后缀
        pre = 0
        while pre < len(sb) and sb[pre] == rb[pre]: pre += 1
        suf = 0
        while suf < len(sb) and sb[-1 - suf] == rb[-1 - suf]: suf += 1
        # 未改动的连续段：把差异位置按 64 字节块统计，全同块比例
        n64 = len(sb) // 64
        same_blocks = int((~d[: n64 * 64].reshape(n64, 64).any(axis=1)).sum())
        # 零游程布局：两侧各自的最长零游程数量（>=16 字节）
        def runs(z):
            zz = np.concatenate([[False], z, [False]]).astype(np.int8)
            st = np.nonzero(np.diff(zz) == 1)[0]; en = np.nonzero(np.diff(zz) == -1)[0]
            return [(int(a), int(b - a)) for a, b in zip(st, en) if b - a >= 16]
        r0 = runs(z0); r1 = runs(z1)
        set0 = set(r0); set1 = set(r1)
        p(f"{key}:{vk} {var.file}: len={len(sb)} diff_bytes={int(d.sum())} ({d.mean()*100:.2f}%) first_diff=+{pre:#x} last_diff_at=+{len(sb)-suf:#x} identical_64B_blocks={same_blocks}/{n64} ({same_blocks/n64*100:.1f}%) zero_bytes stock={int(z0.sum())} repl={int(z1.sum())} zero_pattern_mismatch={int(zdis)} zero_runs>=16: stock={len(r0)} repl={len(r1)} same(start,len)={len(set0 & set1)}")
        if sub == "neupro_s":
            g0, d0 = struct.unpack_from("<II", sb, 0x40); g1, d1 = struct.unpack_from("<II", rb, 0x40)
            p(f"    header 0x40 gsize/dsize stock=({g0:#x},{d0:#x}) repl=({g1:#x},{d1:#x}); first 0x40 identical={bytes(sb[:0x40]) == bytes(rb[:0x40])}; graph section identical={bytes(sb[:0x40+g0]) == bytes(rb[:0x40+g1])}; 0x40+g+d={0x40+g1+d1:#x} len={len(rb):#x}")
            names0 = [(m.start(), m.group()) for m in re.finditer(rb'(layer\d+-(conv|maxpool|route|upsample)|data)\x00', bytes(sb[:0x40+g0]))]
            names1 = [(m.start(), m.group()) for m in re.finditer(rb'(layer\d+-(conv|maxpool|route|upsample)|data)\x00', bytes(rb[:0x40+g1]))]
            p(f"    layer names stock={[n for _, n in names0]} identical_to_repl={names0 == names1}")
            marks0 = [m.start() for m in re.finditer(rb'\x5a\xa5\xa5\x5a', bytes(sb))]; marks1 = [m.start() for m in re.finditer(rb'\x5a\xa5\xa5\x5a', bytes(rb))]
            p(f"    marker 5aa5a55a positions stock={marks0} repl={marks1} same={marks0 == marks1}")
            # 每个子表：base+8 u32 层数，base+0x50+44*i 的 11 个 u32 偏移是否一致
            for mp in marks0:
                bs = mp - 0x3c; nl = struct.unpack_from("<I", sb, bs + 8)[0]
                off0 = [struct.unpack_from("<11I", sb, bs + 0x50 + 44 * i) for i in range(nl)]
                off1 = [struct.unpack_from("<11I", rb, bs + 0x50 + 44 * i) for i in range(nl)]
                p(f"      sub-table @{bs:#x}: layers={nl} per-layer 11 u32 offsets identical={off0 == off1}")
(ROOT / "build/audit-exp-d/10_layout.out.txt").write_text("\n".join(out) + "\n")
