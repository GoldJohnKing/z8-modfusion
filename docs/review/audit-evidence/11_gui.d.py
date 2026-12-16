"""D 组核查 8：GUI 一致性。
比较 model_catalog.CATALOG 与 z8aio.models.CATEGORIES（变体键、标签、默认值、文件名），
比较 GUI 数据目录 build/gui-data 的模型文件、组合表、model-info.json 与仓库源。
用法：uv run python build/audit-exp-d/11_gui.py"""
import hashlib, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from z8aio import models as reg, pcnnp, qdata
from z8aio_gui import model_catalog as mc
out = []
def p(*a):
    s = " ".join(str(x) for x in a); out.append(s); print(s)
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
fails = 0
def chk(cond, msg):
    global fails
    if not cond:
        fails += 1; p("  FAIL:", msg)
p("== 类别与变体键 ==")
p(f"  CATALOG keys {sorted(mc.CATALOG)} == CATEGORIES keys {sorted(reg.CATEGORIES)}: {set(mc.CATALOG) == set(reg.CATEGORIES)}")
for key in sorted(reg.CATEGORIES):
    cat = reg.CATEGORIES[key]; info = mc.CATALOG.get(key)
    if info is None:
        chk(False, f"{key} missing in CATALOG"); continue
    p(f"  [{key}] label CATALOG={info.label!r} models={cat.label!r} same={info.label == cat.label}; default CATALOG={info.default_variant!r} models={cat.default_variant!r} same={info.default_variant == cat.default_variant}")
    chk(info.default_variant == cat.default_variant, f"{key} default_variant differs")
    chk(set(info.variants) == set(cat.variants), f"{key} variant keys differ: {set(info.variants) ^ set(cat.variants)}")
    for vk, var in cat.variants.items():
        vi = info.variants.get(vk)
        if vi is None:
            chk(False, f"{key}:{vk} missing in CATALOG"); continue
        chk(vi.variant == vk, f"{key}:{vk} VariantInfo.variant {vi.variant!r}")
        recom = "推荐" in vi.name
        p(f"      {vk}: models.label={var.label!r} | gui.name={vi.name!r} | file={var.file} | name mentions file={bool(var.file and var.file.rsplit('.',1)[0] in vi.name)} | name says 推荐={recom} is_default={vk == cat.default_variant}")
        chk(recom == (vk == cat.default_variant), f"{key}:{vk} 推荐 marker vs default")
        if var.file is not None:
            chk(var.file.rsplit(".", 1)[0] in vi.name, f"{key}:{vk} gui name does not mention {var.file}")
            m = re.search(r"\(([A-Z0-9_]+)", vi.name)
            if m:
                chk(m.group(1) == var.file.rsplit(".", 1)[0], f"{key}:{vk} gui name mentions {m.group(1)} but file is {var.file}")
p("== 分组 ==")
p(f"  MODEL_GROUPS: {[(g.key, g.title, g.categories) for g in mc.MODEL_GROUPS]}")
covered = [k for g in mc.MODEL_GROUPS for k in g.categories]
p(f"  groups cover all categories exactly once: {sorted(covered) == sorted(reg.CATEGORIES)}")
p("== MODEL_FILES / MODEL_EXPECTED（由 CATEGORIES 派生）==")
exp_files = sorted(var.file for cat in reg.CATEGORIES.values() for var in cat.variants.values() if var.file)
p(f"  MODEL_FILES count {len(mc.MODEL_FILES)} == {len(exp_files)}: {sorted(mc.MODEL_FILES) == exp_files}; unique={len(set(mc.MODEL_FILES)) == len(mc.MODEL_FILES)}")
p(f"  MODEL_EXPECTED entries {len(mc.MODEL_EXPECTED)}; all equal table: {all(mc.MODEL_EXPECTED[var.file] == var.file_sha256 for cat in reg.CATEGORIES.values() for var in cat.variants.values() if var.file)}")
p("== GUI 数据目录 build/gui-data ==")
gd = ROOT / "build/gui-data"
info_json = json.loads((gd / mc.MODEL_INFO_FILENAME).read_text(encoding="utf-8"))
p(f"  model-info.json == render_model_info_json(): {(gd / mc.MODEL_INFO_FILENAME).read_bytes() == mc.render_model_info_json().encode('utf-8')}")
p(f"  load_model_info OK: {mc.load_model_info(gd / mc.MODEL_INFO_FILENAME) is not None}")
p(f"  release-manifest.json == repo: {(gd / 'release-manifest.json').read_bytes() == (ROOT / 'release-manifest.json').read_bytes()}")
p(f"  model-combinations.json == repo: {(gd / 'model-combinations.json').read_bytes() == (ROOT / 'model-combinations.json').read_bytes()}")
p(f"  patch == build/aio patch: {sha(gd / 'Z_8_AIO_0501p1.patch') == sha(ROOT / 'build/aio/Z_8_AIO_0501p1.patch')}")
gmodels = sorted(x.name for x in (gd / "models").iterdir())
p(f"  models dir files {len(gmodels)}: {gmodels == exp_files}")
for name in exp_files:
    sub = "ipu" if name.startswith("PCNNP") else "neupro_s"
    src = ROOT / "refs/expeed7-models/optimized_models" / sub / name
    dst = gd / "models" / name
    same = dst.read_bytes() == src.read_bytes()
    chk(same, f"gui-data model {name} differs from submodule")
    p(f"      {name}: bytes identical to submodule={same} sha={sha(dst)}")
# model-info.json 里的 default 与 metrics 条目数
for key in sorted(reg.CATEGORIES):
    c = info_json["categories"][key]
    p(f"  model-info [{key}]: default_variant={c['default_variant']} variants={sorted(c['variants'])} metrics counts={[len(v['metrics']) for v in c['variants'].values()]}")
p(f"TOTAL failures: {fails}")
(ROOT / "build/audit-exp-d/11_gui.out.txt").write_text("\n".join(out) + "\n")
