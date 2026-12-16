"""D 组核查 7：用户侧路径。对多种组合实际运行 release.run_build / run_verify，核对产物与组合表。
用法：uv run python build/audit-exp-d/12_run_build.py
"""
from __future__ import annotations
import hashlib, json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from z8aio import release
from z8aio.models import CATEGORIES, DEFAULT_SELECTION, combination_key, normalize_selection
EXP = ROOT / "build/audit-exp-d/runbuild"
stock_pkg_path = ROOT / "z8-qemu/.local/firmware/Z_8_0311.bin"
patch_path = ROOT / "build/aio/Z_8_AIO_0501p1.patch"
manifest_path = ROOT / "release-manifest.json"
combos_path = ROOT / "model-combinations.json"
gui_models = ROOT / "build/gui-data/models"
stock_main = (ROOT / "build/inputs/stock_main.bi").read_bytes()
table = json.loads(combos_path.read_text(encoding="utf-8"))["combinations"]
lines = []
def p(*a):
    s = " ".join(str(x) for x in a); lines.append(s); print(s, flush=True)
def sha(b): return hashlib.sha256(b).hexdigest()
def eg_main_of(pkg_bytes):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from pkgparse import main_of
    return main_of(pkg_bytes)[0]
def region_diffs(main, ref):
    out = []
    for k, c in CATEGORIES.items():
        h = int(getattr(c, "header", 0))
        a, b = c.offset, c.offset + h + c.body
        out.append((k, main[a:b] != ref[a:b]))
    return out
base_main = (ROOT / "build/audit-exp-d/compose-base/main.main").read_bytes()
cases = [
    ("all_stock", {k: "stock" for k in CATEGORIES}, None),
    ("default", None, gui_models),
    ("only_744_v2", {"744": "v2"}, gui_models),
    ("only_qdata_veh_stock", {"qdata_veh": "stock"}, None),
    ("all_non_default", {"700": "stock", "740": "stock", "744": "v3", "750": "opt", "754": "stock", "qdata_ani": "cal", "qdata_veh": "v1"}, gui_models),
    ("last_key_in_table", {"700": "stock", "740": "stock", "744": "v4", "750": "stock", "754": "stock", "qdata_ani": "v2", "qdata_veh": "v2"}, gui_models),
    ("partial_one_key", {"qdata_ani": "v1"}, gui_models),
]
bad_cases = [
    ("bad_variant", {"744": "v9"}),
    ("bad_category", {"999": "opt"}),
    ("empty_dict_means_default", {}),
]
EXP.mkdir(parents=True, exist_ok=True)
results = []
for name, sel, models_dir in cases:
    out_dir = EXP / name
    t0 = time.time()
    code = release.run_build(stock=stock_pkg_path, patch=patch_path, output_dir=out_dir, manifest=manifest_path,
                             model_selection=sel, models_dir=models_dir, combinations_path=combos_path)
    dt = time.time() - t0
    key = combination_key(sel)
    e = table[key]
    rep = json.loads((out_dir / "verification.json").read_text(encoding="utf-8"))
    out_pkg = out_dir / "Z_8_AIO_0501p1.bin"
    pkg = out_pkg.read_bytes()
    main = eg_main_of(pkg)
    import struct
    bid_field = struct.unpack_from("<I", main, 0x9E060)[0]
    checks = rep.get("checks", [])
    n_fail = sum(1 for c in checks if c.get("status") == "FAIL")
    n_notrun = sum(1 for c in checks if c.get("status") == "NOT_RUN")
    applied = [c for c in checks if c.get("id") == "models.apply"]
    p(f"[{name}] exit={code} {dt:.1f}s key={key}")
    p(f"    report result={rep.get('result')} build_id={rep.get('build_id')} combination_key={rep.get('combination_key')} model_selection={rep.get('model_selection')}")
    p(f"    checks: total={len(checks)} FAIL={n_fail} NOT_RUN={n_notrun}; models.apply={[c.get('detail') for c in applied]}")
    p(f"    pkg sha={sha(pkg)} table={e['output_sha256']} same={sha(pkg) == e['output_sha256']} size={len(pkg)}=={e['output_size']}")
    p(f"    main sha={sha(main)} table={e['target_main_sha256']} same={sha(main) == e['target_main_sha256']}; build id field={bid_field:#010x} table={e['build_id']}; input stock={rep['inputs']['stock_package']['sha256'][:16]} patch={rep['inputs']['patch']['sha256'][:16]}")
    rd = region_diffs(main, base_main)
    p(f"    regions differing from base MAIN: {[k for k, d in rd if d]}; regions equal to stock: {[k for k, d in rd if not d]}")
    if name == "all_stock":
        p(f"    all-stock MAIN == base MAIN (bytes): {main == base_main}")
    results.append((name, code, key, sha(pkg) == e['output_sha256'], sha(main) == e['target_main_sha256']))
    # 清理大文件，只留报告
    out_pkg.unlink()
for name, sel in bad_cases:
    out_dir = EXP / name
    code = release.run_build(stock=stock_pkg_path, patch=patch_path, output_dir=out_dir, manifest=manifest_path,
                             model_selection=sel, models_dir=gui_models, combinations_path=combos_path)
    out_pkg = out_dir / "Z_8_AIO_0501p1.bin"
    rep = json.loads((out_dir / "verification.json").read_text(encoding="utf-8")) if (out_dir / "verification.json").is_file() else None
    fails = [c for c in (rep or {}).get("checks", []) if c.get("status") == "FAIL"]
    p(f"[{name}] sel={sel} exit={code} output_exists={out_pkg.exists()} report_result={(rep or {}).get('result')} failed_checks={[(c['id'], c.get('detail', '')[:80]) for c in fails]}")
    if out_pkg.is_file():
        e = table[combination_key(sel)]
        p(f"    (treated as default) pkg sha match={sha(out_pkg.read_bytes()) == e['output_sha256']}")
        out_pkg.unlink()
# run_verify：对 only_744_v2 与 default 重新生成后验证（run_verify 需要包文件）
p("== run_verify ==")
for name, sel, models_dir in cases[1:4]:
    out_dir = EXP / ("verify_" + name)
    code = release.run_build(stock=stock_pkg_path, patch=patch_path, output_dir=out_dir, manifest=manifest_path,
                             model_selection=sel, models_dir=models_dir, combinations_path=combos_path)
    out_pkg = out_dir / "Z_8_AIO_0501p1.bin"
    vdir = EXP / ("verifyreport_" + name)
    vcode = release.run_verify(package=out_pkg, stock=stock_pkg_path, patch=patch_path, manifest=manifest_path,
                               output_dir=vdir, combinations_path=combos_path, models_dir=models_dir)
    rep = json.loads((vdir / "verification.json").read_text(encoding="utf-8"))
    match = [c for c in rep.get("checks", []) if c.get("id") == "combinations.match"]
    p(f"[verify {name}] build exit={code} verify exit={vcode} result={rep.get('result')} combination_key={rep.get('combination_key')} match={[c.get('detail') for c in match]} sel={rep.get('model_selection')}")
    out_pkg.unlink()
(ROOT / "build/audit-exp-d/12_run_build.out.txt").write_text("\n".join(lines) + "\n")
p("done")
