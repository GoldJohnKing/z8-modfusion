"""D 组：生成 docs/review/audit-evidence/registry.d.tsv（7 类模型区间登记 + 相关原厂表与代码）。"""
import hashlib, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from z8aio import models as reg
stock = (ROOT / "build/inputs/stock_main.bi").read_bytes()
aio = (ROOT / "build/aio/main.main").read_bytes()
B = 0x40160000
def h(b): return hashlib.sha256(b).hexdigest()
rows = []
def add(owner, va, kind, orig, new, purpose, dep, conf, ver, src):
    rows.append((owner, f"{va:#x}", f"{va - B:#x}", kind, orig, new, purpose, dep, conf, ver, src))
EV = "docs/review/audit-evidence/"
label = {"700": "人物", "740": "动物", "744": "鸟类", "750": "车辆", "754": "飞机", "qdata_ani": "自动模式动物", "qdata_veh": "自动模式车辆"}
for key in sorted(reg.CATEGORIES):
    c = reg.CATEGORIES[key]; hd = int(getattr(c, "header", 0)); total = int(getattr(c, "total", c.body))
    a, b = c.offset + hd, c.offset + hd + c.body
    vs = "|".join(f"{vk}={v.file or '-'}" for vk, v in c.variants.items())
    v = c.variants[c.default_variant]
    sub = "ipu" if hasattr(v, "body_sha256") else "neupro_s"
    raw = (ROOT / "refs/expeed7-models/optimized_models" / sub / v.file).read_bytes()
    body = raw[0x40:] if sub == "ipu" else raw
    owner = "z8aio/pcnnp" if sub == "ipu" else "z8aio/qdata"
    if sub == "ipu":
        purpose = f"PCNNP {key} {label[key]}主体检测模型 body 等长覆盖（记录头 {hd:#x} 字节与 {total-hd-c.body} 字节零填充尾不写）；默认 {c.default_variant}={v.file}；变体 {vs}"
        dep = f"原厂记录头 [{c.offset:#x},{a:#x}) 不变；.data ID 表 0x44C7E330 与区间表 0x44C7E258 不变；FENESTRA r32 底座未触碰该区（B-02）；ROM 内指向 body 内部的描述符表（0x41C4D138、0x41C9E568 等）假定块布局不变"
        ver = "D-01 文件哈希；D-02 记录头长度字段与 9 条 PCNNP 枚举；D-04 零交叉；D-05 1920 组合；D-07 run_build 实测"
    else:
        purpose = f"QData（XM6NeuPro，NeuPro-S，{'30' if key=='qdata_ani' else '26'} 输出通道）裸载荷等长覆盖；默认 {c.default_variant}={v.file}；变体 {vs}"
        if key == "qdata_veh":
            dep = "loader 0x40C91F3C 第 4 类：memcpy(dst=*0xA02E803E0+0xC70000, src=0x41D10E30, len=0xFE9B0)（指令 0x40C9206C..0x40C92148）；终点 0x41E0F7E0 等于 qdata_ani 起点"
        else:
            dep = "loader 0x40C91F3C 第 5 类：memcpy(dst=*0xA02E803E0+0xDF0000, src=0x41E0F7E0, len=0x108770)（指令 0x40C920DC..0x40C92148）；终点 0x41F17F50 之后是 0xDEADBEEF 与 DSPRMFL 结构"
        ver = "D-01 文件哈希；D-03 loader 指令、自描述头 +0x40/+0x44、通道数；D-04 零交叉；D-05 1920 组合；D-07 run_build 实测"
    add(owner, a + B, "model-body(equal-length overwrite)",
        f"{c.body}B sha256={h(stock[a:b])}", f"{c.body}B sha256={h(body)}",
        purpose, dep, "无：与 writetable.b.tsv 其它 owner 行、base-diff-ranges.c.tsv 775 行零交叉；qdata_veh 终点等于 qdata_ani 起点（相邻不相交）",
        ver, EV + ("enum-1920.d.log; " if True else "") + EV + ("pcnnp-records.d.log" if sub == "ipu" else "disasm.d.loader.txt"))
    if sub == "ipu":
        add("stock(unchanged)", c.offset + B, "pcnnp-record-header", stock[c.offset:c.offset+16].hex(), stock[c.offset:c.offset+16].hex(),
            f"PCNNP 记录头 {hd:#x} 字节：魔数 PCNNP，+0x18 头长 {hd:#x}，+0x20 body 长 {c.body:#x}，+0x28 总长 {total:#x}；sha256={h(stock[c.offset:a])}；合成 MAIN 逐字节不变",
            "IPU loader 按区间起点取整段（.data 区间表 D）", "无", "D-02 记录头解码；D-07 aio==stock", EV + "pcnnp-records.d.log")
        add("stock(unchanged)", a + B + c.body, "pad-tail(zero)", stock[a+c.body:c.offset+total].hex(), stock[a+c.body:c.offset+total].hex(),
            f"记录尾零填充 {total-hd-c.body} 字节，不写入；之后到下一个 64 KiB 边界全零", "", "无", "D-02 全零核对", EV + "pcnnp-records.d.log")
# 原厂表与代码（不改动）
add("stock(unchanged)", 0x44C7E330, "resource-id-table", stock[0x4B1E330:0x4B1E340].hex(), "same",
    "资源 ID 表：9 条 20 字节记录 {u64 id; u32 3; u32 idx; u32 0}，700→0、710→1、720→2、740→3、750→4、760→5、744→6、754→7、770→8；其后 8 条 id 910/900 记录；RAM 初值别名 0xA02813330",
    "代码 0x40C9AB9C/0x40C9AEEC/0x40C9B330/0x40C9B434 以 movz/movk 取其 RAM 地址", "无", "D-02 06b 解码；代码 movz 扫描", EV + "tables.d.log; " + EV + "movz-refs.d.log")
add("stock(unchanged)", 0x44C7E258, "region-table(D)", stock[0x4B1E258:0x4B1E268].hex(), "same",
    "区间表 D：9 条 24 字节记录 {u64 start; u64 end; u32 0; u32 0}，按 ID 表顺序列出 9 个 PCNNP 的 64 KiB 对齐区间：700 [0x42030000,0x42170000)、710、720、740、750、760、744、754、770 [0x42830000,0x42A00000)；RAM 别名 0xA02813258",
    "loader 0x40C9A8CC 按 0x41F20080 的装载计划取 D[idx].start 与 +0x10 大小 memcpy 到 IPU RAM", "无", "D-02 06b 解码", EV + "tables.d.log")
add("stock(unchanged)", 0x44C7E168, "region-tables(A/B/C)", stock[0x4B1E168:0x4B1E178].hex(), "same",
    "区间表 A（[0x41FB0000,0x41FF0000) 四段）、B（[0x41FF0000,0x42030000)）、C（20 字节记录，C[1..9] 与 D 同为 9 个 PCNNP 区间）", "同上", "无", "D-02 06b 解码", EV + "tables.d.log")
add("stock(unchanged)", 0x40C91F3C, "code(loader)", stock[0x40C91F3C-B:0x40C91F3C-B+8].hex(), "same",
    "load(kind, force) 0x40C91F3C：跳转表 0x4167CA68；第 0..2 类装 3 个 CEVA DSP ELF（0x4167CAA0/0x41725BD0/0x41795120），第 3 类 0 长度拷贝 0x41D10E30→base+0xAF0000，第 4 类拷贝 QData 26 通道载荷，第 5 类拷贝 QData 30 通道载荷；界限 [0xA01800000,0xA02800000)",
    "调用方 0x40CC71F8/0x40CC721C/0x40CC7248/0x40CC7308（NN 子系统启动状态机）", "无（底座与合成 MAIN 均未改动）", "D-03 反汇编；16 字节级比对", EV + "disasm.d.loader.txt")
add("stock(unchanged)", 0x41F20080, "load-plan", stock[0x5C0080:0x5C0090].hex(), "same",
    "装载计划：14 条 {u32 type; u32 idx} 记录 (3,0)(0,0)(0,1)(0,2)(0,3)(1,0)(3,2)(3,1)(3,3)(3,4)(3,5)(3,6)(3,7)(3,8)，类型 3 的 9 条按 700、720、710、740、750、760、744、754、770 的顺序装载区间表 D 的 9 段，由 0x40C9A8CC 顺序执行", "区间表 A/B/C/D", "无", "D-02 dump64", EV + "tables.d.log")
add("stock(unchanged)", 0x41C4D138, "descriptor-table(read-only)", stock[0x1AED138:0x1AED148].hex(), "same",
    "ROM 描述符表簇（0x41C4D138..、0x41C9E568.. 共约 5200 条 64 位指针），指向 PCNNP 700 body 内部固定偏移（+0x190..+0xF435C）；替换模型必须保持块布局", "PCNNP 700 body", "见 AUDIT-D-04", "D-02 08/09 指针普查", EV + "interior-refs.d.log; " + EV + "ptr-tables.d.log")
add("stock(unchanged)", 0x41795280, "descriptor-table(read-only)", stock[0x1635280:0x1635290].hex(), "same",
    "DSP ELF#2 段表里的 740 子块地址（0x421F0000+0x4F9B8、0x4223FA80 等）与 ROM 内 234 个指向 740 body 内部的 64 位字；替换模型必须保持块布局", "PCNNP 740 body", "见 AUDIT-D-04", "D-02 08/09", EV + "interior-refs.d.log")
add("stock(unchanged)", 0x41C3C3F8, "descriptor-table(read-only)", stock[0x1A7C3F8:0x1A7C408].hex(), "same",
    "ROM 内约 6551 个指向 qdata_ani 载荷内部（+0x60..+0x1085A0）与 10207 个指向 qdata_veh 载荷内部的 64 位字（含 DSP 符号表与描述符，也含浮点巧合）；替换载荷必须保持子表布局", "QData 两段载荷", "见 AUDIT-D-04", "D-03 08/09", EV + "interior-refs.d.log")
import csv
with open(ROOT / "docs/review/audit-evidence/registry.d.tsv", "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, delimiter="\t", lineterminator="\n")
    w.writerow(["owner", "va", "file_off", "kind", "orig_bytes", "new_bytes", "purpose", "depends_on", "conflicts", "verified_by", "source_ref"])
    for r in rows: w.writerow(r)
print(len(rows), "rows")
