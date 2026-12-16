#!/usr/bin/env python3
"""H 组：对 facts_raw.tsv 做二次核对。
1) 7 位提交缩写先查提交池；2) 8 位十六进制「指令字」到三份镜像的同行地址处核对；
3) diff[0x..0x..) 文件偏移与同行虚拟地址核对；4) 未登记地址在合成 MAIN 与原厂 MAIN 里找分支引用与字面量。"""
import csv, json, re, hashlib
from pathlib import Path
from collections import defaultdict
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "build/audit-exp-h"
BASE = 0x40160000
def rd(p): return open(ROOT / p, "rb").read()
IMGS = {"stock": rd("build/inputs/stock_main.bi"), "base32": rd("build/base-r32/main.main"),
        "base31": rd("z8-qemu/.local/firmware/MAIN_vanilla31.bi"), "aio": rd("build/aio/main.main")}
h31 = hashlib.sha256(IMGS["base31"]).hexdigest()
assert h31.startswith("34ab1a4d"), h31
P = json.load(open(OUT / "pools.json"))
commit_full = P["commit_full"]
commit_prefix = defaultdict(set)
for hh, repo in commit_full.items():
    for L in range(7, 41):
        commit_prefix[hh[:L]].add(repo)
rows = list(csv.DictReader(open(OUT / "facts_raw.tsv", encoding="utf-8"), delimiter="\t"))
line_cache = {}
def line_text(doc, ln):
    k = (doc, ln)
    if k not in line_cache:
        try:
            line_cache[k] = (ROOT / doc).read_text(encoding="utf-8").splitlines()[int(ln) - 1]
        except Exception:
            line_cache[k] = ""
    return line_cache[k]
def word_at(img, va, n):
    off = va - BASE
    if 0 <= off and off + n <= len(img):
        return img[off:off + n]
    return None
# ---- 批量 xref：收集全部未登记地址 ----
unreg = sorted({int(r["token"], 16) for r in rows if r["category"] == "addr" and r["verdict"] == "未登记"})
xref_info = {}
def scan(imgname):
    img = IMGS[imgname]
    arr = np.frombuffer(img[: len(img) - (len(img) % 4)], dtype="<u4")
    idx = np.arange(len(arr), dtype=np.int64)
    w = arr.astype(np.int64); pc = BASE + idx * 4
    tset = np.array(unreg, dtype=np.int64)
    out = defaultdict(list)
    def addbranch(mask, tgt, kind):
        hit = mask & np.isin(tgt, tset)
        for i in np.nonzero(hit)[0]:
            out[int(tgt[i])].append((kind, BASE + int(i) * 4))
    is_b = ((w >> 26) & 0x1F) == 0b00101
    imm26 = w & 0x3FFFFFF; imm26 = np.where(imm26 >= (1 << 25), imm26 - (1 << 26), imm26)
    addbranch(is_b, pc + imm26 * 4, "B/BL")
    is_bc = (((w >> 25) & 0x3F) == 0b010101) & ((w >> 31) == 0)
    imm19 = (w >> 5) & 0x7FFFF; imm19 = np.where(imm19 >= (1 << 18), imm19 - (1 << 19), imm19)
    addbranch(is_bc, pc + imm19 * 4, "B.cond")
    is_cb = (((w >> 25) & 0x3F) == 0b011010) | (((w >> 25) & 0x3F) == 0b011011)
    addbranch(is_cb, pc + imm19 * 4, "CBZ/TBZ")
    # 64-bit literal
    a8 = np.frombuffer(img[: len(img) - (len(img) % 8)], dtype="<u8").astype(np.int64)
    hit8 = np.isin(a8, tset)
    for i in np.nonzero(hit8)[0]:
        out[int(a8[i])].append(("LIT64", BASE + int(i) * 8))
    return out
xr_aio = scan("aio"); xr_stock = scan("stock")
json.dump({"aio": {hex(k): v[:12] for k, v in xr_aio.items()}, "stock": {hex(k): v[:12] for k, v in xr_stock.items()}},
          open(OUT / "xref_unregistered.json", "w"))
RE_VA = re.compile(r"\b0x(4[0-9A-Fa-f]{7}|A0[0-9A-Fa-f]{7})\b")
RE_DIFF = re.compile(r"diff\[0x([0-9a-f]+)\.\.0x([0-9a-f]+)\)#")
def fmt_refs(refs):
    if not refs: return ""
    kinds = defaultdict(int)
    for k, a in refs: kinds[k] += 1
    return ",".join(f"{k}x{n}@{hex(refs[0][1]) if False else hex(next(a for kk,a in refs if kk==k))}" for k, n in kinds.items())
out = []
for r in rows:
    doc, ln, cat, tok, verdict, matched, note = r["doc"], r["line"], r["category"], r["token"], r["verdict"], r["matched"], r["note"]
    text = line_text(doc, ln)
    if cat == "hash" and verdict == "无法核对" and note.startswith("前缀短于"):
        t = tok.rstrip("…").lower()
        if t in commit_prefix:
            cat, verdict, matched, note = "commit", "提交SHA", ";".join(sorted(commit_prefix[t])), "缩写 " + str(len(t)) + " 位"
    if cat == "commit" and verdict != "提交SHA":
        t = tok.rstrip("…").lower()
        if t in commit_prefix:
            verdict, matched, note = "提交SHA", ";".join(sorted(commit_prefix[t])), ""
    if cat == "hash" and verdict == "不一致":
        t = tok.rstrip("…").lower()
        vas = [int(x, 16) for x in RE_VA.findall(text)]
        # 指令字 / 字节串核对：在同行的虚拟地址处找
        found = []
        if len(t) % 2 == 0 and 2 <= len(t) <= 64 and not tok.endswith("…"):
            b = bytes.fromhex(t)
            cands = [b] + ([b[::-1]] if len(b) == 4 else [])
            # 同行 diff 范围起点换算的虚拟地址也作为候选位置
            vlist = list(vas) + [int(o, 16) + BASE for o, _ in RE_DIFF.findall(text)]
            for va in vlist:
                for name in ("aio", "base32", "base31", "stock"):
                    wb = word_at(IMGS[name], va, len(b))
                    if wb is None:
                        continue
                    if wb == b:
                        found.append(f"{name}@{va:#x}")
                    elif len(cands) > 1 and wb == cands[1]:
                        found.append(f"{name}@{va:#x}(字值记法)")
        if found:
            cat, verdict, matched, note = "bytes", "一致", ";".join(found), "同行地址处的字节与陈述相同"
        else:
            note = (note + "；" if note else "") + "不在事实来源里，也不是同行地址处的字节"
    if cat == "addr" and verdict == "未登记":
        v = int(tok, 16)
        # diff[...] 里的文件偏移
        offs = [(int(a, 16), int(b, 16)) for a, b in RE_DIFF.findall(text)]
        vas = [int(x, 16) for x in RE_VA.findall(text)]
        pairs = [(int(m.group(1), 16), int(m.group(2), 16)) for m in re.finditer(r"0x(4[0-9A-Fa-f]{7})\W{1,4}diff\[0x([0-9a-f]+)\.\.", text)]
        if v < BASE and offs and any(o == v for o, _ in offs):
            ok = any(va - BASE == v for va, _ in pairs)
            cat, verdict, matched, note = "fileoff", ("一致" if ok else "不一致"), ";".join(hex(x) for x in vas), "文件偏移与同行虚拟地址" + ("对应" if ok else "不对应")
        elif v < BASE:
            cat, verdict, matched, note = "fileoff", "无法核对", "", "低于 MAIN 基址，不是虚拟地址，无法在镜像里核对"
        elif v >= 0xA0000000:
            # RAM 地址：用 ROM 别名核对（原厂初始化数据段 RAM 0xA02808000 对应 ROM 0x44C73000；启动拷贝 RAM = 0xA0F80000 + ROM - 0x40200000）
            cat, verdict, matched, note = "ramaddr", "无法核对", "", "RAM 地址，本组没有做运行时核对"
        else:
            off = v - BASE
            inimg = 0 <= off < len(IMGS["aio"])
            s = word_at(IMGS["stock"], v, 4); a = word_at(IMGS["aio"], v, 4)
            ra = xr_aio.get(v, []); rs = xr_stock.get(v, [])
            desc = []
            if inimg:
                desc.append("aio字=" + (a.hex() if a else "越界"))
                desc.append("与原厂" + ("相同" if s == a else "不同"))
            desc.append("aio引用:" + (fmt_refs(ra) if ra else "无"))
            desc.append("原厂引用:" + (fmt_refs(rs) if rs else "无"))
            # 在原厂代码区且被分支引用 → 真实代码位置
            if ra or rs:
                verdict, note = "已核对", "镜像里存在指向它的分支或字面量（" + "；".join(desc) + "）"
            elif inimg and a and any(a):
                verdict, note = "部分核对", "地址在镜像内且非零，但找不到分支或字面量引用（" + "；".join(desc) + "）"
            else:
                verdict, note = "无法核对", "；".join(desc) or "地址越界"
            matched = ""
    if cat == "size" and verdict == "未登记":
        # 字节数：在磁盘文件大小池、模型 body 长度、追加区等之外
        pass
    if cat == "hash" and verdict == "无法核对" and doc.endswith("gui-exe-build.md"):
        note = "Windows EXE 历史产物的哈希，工作区没有该文件"
    out.append([doc, ln, cat, tok, r["context"], verdict, matched, note])
with open(OUT / "facts_v2.tsv", "w", encoding="utf-8") as f:
    f.write("doc\tline\tcategory\ttoken\tcontext\tverdict\tmatched\tnote\n")
    for r in out:
        f.write("\t".join(str(x).replace("\t", " ") for x in r) + "\n")
from collections import Counter
c = Counter((r[2], r[5]) for r in out)
for k in sorted(c): print(k, c[k])
print("unregistered unique addrs", len(unreg))
