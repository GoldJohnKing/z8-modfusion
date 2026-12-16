"""D 组核查 3c：按 XM6NeuPro 图段里的层记录读出每层 cout，区分两个 QData 载荷（动物 30 通道 / 车辆 26 通道）。
用法：uv run python build/audit-exp-d/15_qdata_layers.py"""
import re, struct
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
stock = (ROOT / "build/inputs/stock_main.bi").read_bytes()
out = []
def p(*a):
    s = " ".join(str(x) for x in a); out.append(s); print(s)
for name, off, ln in (("0x1CAF7E0", 0x1CAF7E0, 1083248), ("0x1BB0E30", 0x1BB0E30, 1042864)):
    d = stock[off:off + ln]
    g, ds = struct.unpack_from("<II", d, 0x40)
    gsec = d[:0x40 + g]
    start = gsec.find(b'\x05\x00\x00\x00data\x00\x01\x01')
    names = [(m.start(), m.group()) for m in re.finditer(rb'(layer\d+-(conv|maxpool|route|upsample)|data)\x00', gsec) if m.start() >= start]
    p(f"[{name}] gsize={g:#x} dsize={ds:#x} records={len(names)}")
    couts = []
    for i, (pos, n) in enumerate(names):
        end = names[i + 1][0] if i + 1 < len(names) else len(gsec)
        body = gsec[pos + len(n):end]
        label = n[:-1].decode()
        if label.endswith("-conv"):
            flag = body[31]; cout = struct.unpack_from("<I", body, 34)[0]
            q = 58
            if flag:
                q = body.find(struct.pack("<I", cout) + b"\x00", q + 4 * cout)
            act = body[q + 5]; k = body[q + 7]
            cw = struct.unpack_from("<20I", body, q + 9)
            couts.append((label, cout, "out" if flag else "", f"act{act}", f"k{k}", f"s{cw[2]}"))
        elif label == "data":
            in_w, in_h = struct.unpack_from("<II", body, 65) if len(body) >= 73 else (0, 0)
            couts.append((label, f"{in_w}x{in_h}", "", "", "", ""))
        else:
            couts.append((label, "", "", "", "", ""))
    p("   " + "; ".join("/".join(str(x) for x in c if x != "") for c in couts))
    # 数据段子表
    for mp in [m.start() for m in re.finditer(rb'\x5a\xa5\xa5\x5a', d)]:
        bs = mp - 0x3c; nl = struct.unpack_from("<I", d, bs + 8)[0]
        p(f"   sub-table @{bs:#x} layers={nl} first-layer 11 u32={[hex(x) for x in struct.unpack_from('<11I', d, bs + 0x50)]}")
(ROOT / "build/audit-exp-d/15_qdata_layers.out.txt").write_text("\n".join(out) + "\n")
