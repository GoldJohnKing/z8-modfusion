"""D 组核查 9 补充：把默认选择会用到的文件 PCNNP750_CAL.BIN 的 Z8M1 头 +0x10 长度字段改掉并修正头 CRC；另测不可读文件与目录冒充文件。"""
from __future__ import annotations
import json, shutil, struct, sys, zlib
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
import z8aio.pcnnp as pcnnp
import z8aio.qdata as qdata
from z8aio import models as reg, release
from z8aio.compose import compose
FAIL = ROOT / "build/audit-exp-d/fail"
lines = []
def p(*a):
    s = " ".join(str(x) for x in a); lines.append(s); print(s, flush=True)
good = FAIL / "models" / "swap_same_len"  # 已有一份完整副本，但 PCNNP744_V4 被换了；重建一份干净副本
src_all = ROOT / "refs/expeed7-models/optimized_models"
def fresh(name):
    d = FAIL / "models" / name
    if d.exists(): shutil.rmtree(d)
    d.mkdir(parents=True)
    for key, cat in reg.CATEGORIES.items():
        for vk, var in cat.variants.items():
            if var.file:
                shutil.copy2(src_all / ("ipu" if hasattr(var, "body_sha256") else "neupro_s") / var.file, d / var.file)
    return d
stock = (ROOT / "build/inputs/stock_main.bi").read_bytes()
base_main = (ROOT / "build/audit-exp-d/compose-base/main.main").read_bytes()
# A) PCNNP750_CAL.BIN Z8M1 头 +0x10 改为 1130100，头 CRC 修正
d = fresh("hdr_len_used")
f = d / "PCNNP750_CAL.BIN"; b = bytearray(f.read_bytes())
struct.pack_into("<I", b, 0x10, 1130100)
struct.pack_into("<I", b, 0x3C, zlib.crc32(bytes(b[:0x3C])) & 0xFFFFFFFF)
f.write_bytes(b)
try:
    reg.derive_models(stock, base_main, models_dir=d); p("[A hdr_len_used] NO ERROR")
except (RuntimeError, ValueError) as e:
    p(f"[A hdr_len_used] {type(e).__name__}: {str(e)[:160]}")
# B) PCNNP750_CAL.BIN 只有 body 改 1 字节（头不动）
d = fresh("body_flip")
f = d / "PCNNP750_CAL.BIN"; b = bytearray(f.read_bytes()); b[0x40 + 1000] ^= 1; f.write_bytes(b)
try:
    reg.derive_models(stock, base_main, models_dir=d); p("[B body_flip] NO ERROR")
except (RuntimeError, ValueError) as e:
    p(f"[B body_flip] {type(e).__name__}: {str(e)[:160]}")
# C) 不可读文件
d = fresh("unreadable"); (d / "QDATA_ANI_V2.BIN").chmod(0o000)
try:
    reg.derive_models(stock, base_main, models_dir=d); p("[C unreadable] NO ERROR")
except Exception as e:
    p(f"[C unreadable] {type(e).__name__}: {str(e)[:160]}")
# D) 目录冒充文件
d = fresh("dir_as_file"); (d / "QDATA_ANI_V2.BIN").unlink(); (d / "QDATA_ANI_V2.BIN").mkdir()
try:
    reg.derive_models(stock, base_main, models_dir=d); p("[D dir_as_file] NO ERROR")
except Exception as e:
    p(f"[D dir_as_file] {type(e).__name__}: {str(e)[:160]}")
# E) release.run_build 对 A、C
for name, dd in (("A hdr_len_used", FAIL / "models/hdr_len_used"), ("C unreadable", FAIL / "models/unreadable")):
    if name.startswith("C"):
        (dd / "QDATA_ANI_V2.BIN").chmod(0o000)
    out_dir = FAIL / "runbuild" / ("x_" + name.split()[0])
    if out_dir.exists(): shutil.rmtree(out_dir)
    code = release.run_build(stock=ROOT / "z8-qemu/.local/firmware/Z_8_0311.bin", patch=ROOT / "build/aio/Z_8_AIO_0501p1.patch",
                             output_dir=out_dir, manifest=ROOT / "release-manifest.json", models_dir=dd,
                             combinations_path=ROOT / "model-combinations.json")
    rep = json.loads((out_dir / "verification.json").read_text(encoding="utf-8"))
    fails = [c for c in rep.get("checks", []) if c.get("status") == "FAIL"]
    p(f"[E run_build {name}] exit={code} output_exists={(out_dir / 'Z_8_AIO_0501p1.bin').exists()} result={rep.get('result')} fails={[(c['id'], c.get('detail','')[:90]) for c in fails]}")
# F) compose 对 C（不可读）
out_dir = FAIL / "compose" / "x_unreadable"
if out_dir.exists(): shutil.rmtree(out_dir)
out_dir.mkdir(parents=True); (out_dir / "KEEP.marker").write_text("pre-existing")
dd = FAIL / "models/unreadable"; (dd / "QDATA_ANI_V2.BIN").chmod(0o000)
pcnnp.MODELS_DIR = dd; qdata.MODELS_DIR = dd
try:
    compose(out_dir=out_dir, version="05.01.p1", include_models=True); p("[F compose unreadable] NO ERROR")
except Exception as e:
    p(f"[F compose unreadable] {type(e).__name__}: {str(e)[:160]}")
finally:
    pcnnp.MODELS_DIR = ROOT / "refs/expeed7-models/optimized_models/ipu"
    qdata.MODELS_DIR = ROOT / "refs/expeed7-models/optimized_models/neupro_s"
p(f"    out_dir after: {sorted(x.name for x in out_dir.iterdir())}")
(FAIL / "models/unreadable/QDATA_ANI_V2.BIN").chmod(0o644)
(ROOT / "build/audit-exp-d/13b_failpaths_extra.out.txt").write_text("\n".join(lines) + "\n")
