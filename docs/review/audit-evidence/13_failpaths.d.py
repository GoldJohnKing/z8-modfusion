"""D 组核查 9：失败路径。模型文件缺失、损坏、长度错误、被换成别的模型、子模块提交不符时，
compose / build_release_patch / release build 是否拒绝并且不产出半成品。全部在 build/audit-exp-d/fail/ 内用副本做实验。
用法：uv run python build/audit-exp-d/13_failpaths.py
"""
from __future__ import annotations
import hashlib, json, os, runpy, shutil, subprocess, sys, traceback
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
FAIL = ROOT / "build/audit-exp-d/fail"
lines = []
def p(*a):
    s = " ".join(str(x) for x in a); lines.append(s); print(s, flush=True)
import z8aio.pcnnp as pcnnp
import z8aio.qdata as qdata
from z8aio import models as reg, release
from z8aio.compose import compose
SUB = ROOT / "refs/expeed7-models/optimized_models"
files = {}
for key, cat in reg.CATEGORIES.items():
    for vk, var in cat.variants.items():
        if var.file:
            files[var.file] = SUB / ("ipu" if hasattr(var, "body_sha256") else "neupro_s") / var.file
def make_case(name, mutate):
    d = FAIL / "models" / name
    if d.exists(): shutil.rmtree(d)
    d.mkdir(parents=True)
    for fn, src in files.items():
        shutil.copy2(src, d / fn)
    mutate(d)
    return d
def corrupt(d):
    f = d / "PCNNP744_V4.BIN"; b = bytearray(f.read_bytes()); b[0x40 + 100] ^= 0xFF; f.write_bytes(b)
def toolong(d):
    f = d / "QDATA_ANI_V2.BIN"; f.write_bytes(f.read_bytes() + b"\0" * 16)
def tooshort(d):
    f = d / "PCNNP700.BIN"; f.write_bytes(f.read_bytes()[:-1])
def swap(d):
    # 用 740 的文件冒充 744_V4（长度不同）
    shutil.copy2(d / "PCNNP740.BIN", d / "PCNNP744_V4.BIN")
def samesize_swap(d):
    # 用 V3 文件冒充 V4（长度相同、Z8M1 头合法、哈希不同）
    shutil.copy2(d / "PCNNP744_V3.BIN", d / "PCNNP744_V4.BIN")
def magic(d):
    f = d / "PCNNP754.BIN"; b = bytearray(f.read_bytes()); b[0:4] = b"Z8M2"; f.write_bytes(b)
def hdrlen(d):
    # Z8M1 头里 +0x10 的 body 长度改掉，并修正头 CRC（模拟“头部长度字段与表不符但 CRC 自洽”）
    import struct, zlib
    f = d / "PCNNP750.BIN"; b = bytearray(f.read_bytes())
    struct.pack_into("<I", b, 0x10, 1130100)
    struct.pack_into("<I", b, 0x3C, zlib.crc32(bytes(b[:0x3C])) & 0xFFFFFFFF)
    f.write_bytes(b)
def qdata_hdr16(d):
    f = d / "QDATA_VEH_V2.BIN"; b = bytearray(f.read_bytes()); b[0] ^= 0x01; f.write_bytes(b)
cases = [("missing", lambda d: (d / "PCNNP740.BIN").unlink()), ("corrupt", corrupt), ("toolong", toolong),
         ("tooshort", tooshort), ("swap_diff_len", swap), ("swap_same_len", samesize_swap), ("bad_magic", magic),
         ("hdr_body_len", hdrlen), ("qdata_first16", qdata_hdr16)]
stock = (ROOT / "build/inputs/stock_main.bi").read_bytes()
base_main = (ROOT / "build/audit-exp-d/compose-base/main.main").read_bytes()
p("== 1) derive_models 直接调用（models_dir 指向损坏副本；默认选择）==")
dirs = {}
for name, mut in cases:
    d = make_case(name, mut); dirs[name] = d
    try:
        w = reg.derive_models(stock, base_main, models_dir=d)
        p(f"  [{name}] NO ERROR (writes={len(w)})")
    except (RuntimeError, ValueError) as e:
        p(f"  [{name}] {type(e).__name__}: {str(e)[:150]}")
# 只选 stock 时不读任何模型文件：missing 副本也应成功且 0 写入
w = reg.derive_models(stock, base_main, models_dir=dirs["missing"], selection={k: "stock" for k in reg.CATEGORIES})
p(f"  [missing, all stock] writes={len(w)}")
p("== 2) compose(include_models=True) 在进程内改 MODELS_DIR 指向损坏副本 ==")
for name, mut in cases[:6] + cases[6:]:
    out_dir = FAIL / "compose" / name
    if out_dir.exists(): shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    (out_dir / "KEEP.marker").write_text("pre-existing")
    pcnnp.MODELS_DIR = dirs[name]; qdata.MODELS_DIR = dirs[name]
    try:
        compose(out_dir=out_dir, version="05.01.p1", include_models=True)
        p(f"  [{name}] NO ERROR")
    except Exception as e:
        p(f"  [{name}] {type(e).__name__}: {str(e)[:120]}")
    finally:
        pcnnp.MODELS_DIR = ROOT / "refs/expeed7-models/optimized_models/ipu"
        qdata.MODELS_DIR = ROOT / "refs/expeed7-models/optimized_models/neupro_s"
    entries = sorted(x.name for x in out_dir.iterdir())
    p(f"        out_dir after failure: {entries}")
# 子模块提交不符：改 SUBMODULE_PIN 后调用 compose（真实 assert_submodule_pin 路径）
out_dir = FAIL / "compose" / "wrong_pin"
if out_dir.exists(): shutil.rmtree(out_dir)
out_dir.mkdir(parents=True); (out_dir / "KEEP.marker").write_text("pre-existing")
old_pin = pcnnp.SUBMODULE_PIN
pcnnp.SUBMODULE_PIN = "0" * 40
try:
    compose(out_dir=out_dir, version="05.01.p1", include_models=True)
    p("  [wrong_pin] NO ERROR")
except Exception as e:
    p(f"  [wrong_pin] {type(e).__name__}: {str(e)[:120]}")
finally:
    pcnnp.SUBMODULE_PIN = old_pin
p(f"        out_dir after failure: {sorted(x.name for x in out_dir.iterdir())}")
p("== 3) release.run_build 用损坏的 models_dir（GUI 数据目录布局）==")
stock_pkg_path = ROOT / "z8-qemu/.local/firmware/Z_8_0311.bin"
patch_path = ROOT / "build/aio/Z_8_AIO_0501p1.patch"
for name, mut in cases:
    out_dir = FAIL / "runbuild" / name
    if out_dir.exists(): shutil.rmtree(out_dir)
    code = release.run_build(stock=stock_pkg_path, patch=patch_path, output_dir=out_dir, manifest=ROOT / "release-manifest.json",
                             models_dir=dirs[name], combinations_path=ROOT / "model-combinations.json")
    rep_path = out_dir / "verification.json"
    rep = json.loads(rep_path.read_text(encoding="utf-8")) if rep_path.is_file() else None
    fails = [c for c in (rep or {}).get("checks", []) if c.get("status") == "FAIL"]
    out_pkg = out_dir / "Z_8_AIO_0501p1.bin"
    p(f"  [{name}] exit={code} output_exists={out_pkg.exists()} dir={sorted(x.name for x in out_dir.iterdir()) if out_dir.exists() else None} result={(rep or {}).get('result')} fails={[(c['id'], c.get('detail','')[:90]) for c in fails]}")
# 选 stock 的类别对应文件缺失时不应失败
sel = {k: "stock" for k in reg.CATEGORIES}
out_dir = FAIL / "runbuild" / "missing_but_stock"
if out_dir.exists(): shutil.rmtree(out_dir)
code = release.run_build(stock=stock_pkg_path, patch=patch_path, output_dir=out_dir, manifest=ROOT / "release-manifest.json",
                         model_selection=sel, models_dir=dirs["missing"], combinations_path=ROOT / "model-combinations.json")
p(f"  [missing_but_stock] exit={code} output_exists={(out_dir / 'Z_8_AIO_0501p1.bin').exists()}")
p("== 4) scripts/build_release_patch.py：子模块提交不符 / 模型损坏（进程内改常量后用 runpy 执行原脚本）==")
def run_script(mutate, tag):
    out_root = FAIL / "script" / tag
    if out_root.exists(): shutil.rmtree(out_root)
    out_root.mkdir(parents=True)
    outs = dict(out=out_root / "base.patch", combos=out_root / "model-combinations.json", manifest=out_root / "release-manifest.json")
    shutil.copy2(ROOT / "release-manifest.json", outs["manifest"])
    argv = ["build_release_patch.py", "--out", str(outs["out"]), "--combinations", str(outs["combos"]), "--manifest", str(outs["manifest"]), "--jobs", "2"]
    code = 0
    old = (pcnnp.SUBMODULE_PIN, pcnnp.MODELS_DIR, qdata.MODELS_DIR)
    try:
        mutate()
        sys.argv = argv
        try:
            g = runpy.run_path(str(ROOT / "scripts/build_release_patch.py"), run_name="__main__")
            rc = g["main"](argv[1:])
            code = rc if rc is not None else 0
        except SystemExit as e:
            code = e.code
    except Exception as e:
        code = f"exc:{type(e).__name__}"
        p(f"  [{tag}] exception: {type(e).__name__}: {str(e)[:140]}")
    finally:
        (pcnnp.SUBMODULE_PIN, pcnnp.MODELS_DIR, qdata.MODELS_DIR) = old
    produced = {k: (v.exists(), v.stat().st_size if v.exists() else None) for k, v in outs.items()}
    p(f"  [{tag}] exit={code}; files: {produced}")
run_script(lambda: setattr(pcnnp, "SUBMODULE_PIN", "0" * 40), "wrong_pin")
run_script(lambda: (setattr(pcnnp, "MODELS_DIR", dirs["corrupt"]), setattr(qdata, "MODELS_DIR", dirs["corrupt"])), "corrupt_model")
run_script(lambda: (setattr(pcnnp, "MODELS_DIR", dirs["missing"]), setattr(qdata, "MODELS_DIR", dirs["missing"])), "missing_model")
(ROOT / "build/audit-exp-d/13_failpaths.out.txt").write_text("\n".join(lines) + "\n")
p("done")
