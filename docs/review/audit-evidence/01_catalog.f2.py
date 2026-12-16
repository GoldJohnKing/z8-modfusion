"""F2 核查 2：模型目录与注册表的一致性（第二轮，47ae8cc）。

比较对象：
  - src/z8aio/models.py 的 CATEGORIES（pcnnp.CATEGORIES + qdata.CATEGORIES），权威来源
  - src/z8aio_gui/model_catalog.py 的 VARIANT_ORDER、CATALOG、build_model_info_payload()
  - build/gui-data/model-info.json（第一轮，bb910332 构建）
  - build/audit-r2-gui-data/model-info.json 或 build/audit-exp-f2/gui-data-f2/model-info.json（47ae8cc 构建）
  - build/.../model-combinations.json、release-manifest.json
用法：uv run python build/audit-exp-f2/f2_01_catalog.py <repo> <r1-data> <r2-data> <out-json> <out-tsv>
"""
import hashlib
import json
import sys
from pathlib import Path

repo = Path(sys.argv[1]).resolve()
r1_data = Path(sys.argv[2]).resolve()
r2_data = Path(sys.argv[3]).resolve()
out_json = Path(sys.argv[4])
out_tsv = Path(sys.argv[5])
sys.path.insert(0, str(repo / "src"))

from z8aio.models import CATEGORIES, DEFAULT_SELECTION, combination_key, iter_all_selections, normalize_selection  # noqa: E402
import z8aio_gui.model_catalog as catalog  # noqa: E402


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


rows = []
problems = []

r1_info = json.loads((r1_data / "model-info.json").read_text(encoding="utf-8"))
r2_info = json.loads((r2_data / "model-info.json").read_text(encoding="utf-8"))
payload = catalog.build_model_info_payload()
rendered = catalog.render_model_info_json()
combinations = json.loads((r2_data / "model-combinations.json").read_text(encoding="utf-8"))["combinations"]
manifest = json.loads((r2_data / "release-manifest.json").read_text(encoding="utf-8"))

# 1. 逐类逐变体比较
keys = sorted(CATEGORIES)
assert keys == sorted(catalog.CATALOG) == sorted(catalog.VARIANT_ORDER), (keys, sorted(catalog.CATALOG), sorted(catalog.VARIANT_ORDER))
total_variants = 0
for key in keys:
    cat = CATEGORIES[key]
    order = catalog.VARIANT_ORDER[key]
    ccat = catalog.CATALOG[key]
    if set(order) != set(cat.variants) or len(order) != len(cat.variants):
        problems.append(f"{key}: VARIANT_ORDER 不是注册表变体集合的排列")
    if order[0] != cat.default_variant:
        problems.append(f"{key}: VARIANT_ORDER 首项 {order[0]} 不是注册表默认版本 {cat.default_variant}")
    if ccat.default_variant != cat.default_variant:
        problems.append(f"{key}: CATALOG 默认版本 {ccat.default_variant} != 注册表 {cat.default_variant}")
    if set(ccat.variants) != set(cat.variants):
        problems.append(f"{key}: CATALOG 变体集合与注册表不同")
    if r2_info["categories"][key]["default_variant"] != cat.default_variant:
        problems.append(f"{key}: model-info default_variant 与注册表不同")
    if r2_info["categories"][key]["label"] != ccat.label:
        problems.append(f"{key}: model-info label 与 CATALOG 不同")
    if list(r2_info["categories"][key]["variants"]) != list(order):
        problems.append(f"{key}: model-info 的变体键顺序不等于 VARIANT_ORDER")
    for idx, var_key in enumerate(order):
        var = cat.variants[var_key]
        cvar = ccat.variants[var_key]
        jvar = r2_info["categories"][key]["variants"][var_key]
        pvar = payload["categories"][key]["variants"][var_key]
        if cvar.variant != var_key or jvar["variant"] != var_key or pvar["variant"] != var_key:
            problems.append(f"{key}/{var_key}: variant 字段与键不同")
        if jvar["name"] != cvar.name or pvar["name"] != cvar.name:
            problems.append(f"{key}/{var_key}: name 与 CATALOG 不同")
        if jvar["summary"] != cvar.summary or list(jvar["metrics"]) != list(cvar.metrics) or jvar["scenarios"] != cvar.scenarios:
            problems.append(f"{key}/{var_key}: summary/scenarios/metrics 与 CATALOG 不同")
        # 非原厂：名称包含模型文件主名；原厂：file 为 None 且名称以「原厂」开头
        if var.file is None:
            if not cvar.name.startswith("原厂"):
                problems.append(f"{key}/{var_key}: 注册表没有文件但名称不以「原厂」开头")
            if "推荐" in cvar.name:
                problems.append(f"{key}/{var_key}: 原厂项带「推荐」")
        else:
            stem = var.file.rsplit(".", 1)[0]
            if stem not in cvar.name:
                problems.append(f"{key}/{var_key}: 名称 {cvar.name!r} 不含模型文件主名 {stem}")
            disk = r2_data / "models" / var.file
            if not disk.is_file():
                problems.append(f"{key}/{var_key}: 数据目录缺少 {var.file}")
            elif sha256(disk) != var.file_sha256:
                problems.append(f"{key}/{var_key}: 数据目录模型文件哈希与注册表不同")
            if catalog.MODEL_EXPECTED.get(var.file) != var.file_sha256:
                problems.append(f"{key}/{var_key}: MODEL_EXPECTED 与注册表不同")
        if ("推荐" in cvar.name) != (var_key == cat.default_variant):
            problems.append(f"{key}/{var_key}: 「推荐」标记与默认版本不一致")
        # 第一轮与第二轮的 summary/scenarios/metrics 文字是否不变
        r1j = r1_info["categories"][key]["variants"][var_key]
        same_text = (
            r1j["summary"] == jvar["summary"]
            and r1j["scenarios"] == jvar["scenarios"]
            and r1j["metrics"] == jvar["metrics"]
        )
        rows.append(
            [
                key, str(idx), var_key, var.label, var.file or "", var.file_sha256 or "",
                "yes" if var_key == cat.default_variant else "no", cvar.name, jvar["name"],
                "same" if r1j["name"] == jvar["name"] else "renamed", "same" if same_text else "CHANGED",
            ]
        )
        total_variants += 1

# 2. 规范渲染与磁盘文件逐字节比较
rendered_bytes = rendered.encode("utf-8")
rendered_matches_r2 = rendered_bytes == (r2_data / "model-info.json").read_bytes()
rendered_matches_r1 = rendered_bytes == (r1_data / "model-info.json").read_bytes()
if not rendered_matches_r2:
    problems.append("47ae8cc 的 render_model_info_json() 与 r2 数据目录的 model-info.json 不逐字节相同")

# 3. 两个 model-info.json 的差异分解：只允许键顺序、分组副标题、qdata 的 label 与 name
def sorted_obj(o):
    if isinstance(o, dict):
        return {k: sorted_obj(v) for k, v in sorted(o.items())}
    if isinstance(o, list):
        return [sorted_obj(v) for v in o]
    return o


diff_fields = []


def walk(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                diff_fields.append((path + "/" + k, "only-one-side"))
            else:
                walk(a[k], b[k], path + "/" + k)
        if list(a) != list(b):
            diff_fields.append((path, f"key-order {list(a)} -> {list(b)}"))
    elif a != b:
        diff_fields.append((path, f"{a!r} -> {b!r}"))


walk(r1_info, r2_info)
for gi, (ga, gb) in enumerate(zip(r1_info["groups"], r2_info["groups"])):
    for field in ("key", "title", "description", "categories"):
        if ga.get(field) != gb.get(field):
            diff_fields.append((f"/groups/{gi}/{field}", f"{ga.get(field)!r} -> {gb.get(field)!r}"))
allowed_paths = {
    "/groups/0/description", "/groups/1/description",
    "/categories/qdata_ani/label", "/categories/qdata_veh/label",
}
unexpected = []
for path, what in diff_fields:
    if path.startswith("/categories/") and path.count("/") == 3 and what.startswith("key-order"):
        continue  # /categories/<key>/variants 的键顺序
    if path == "/groups":
        continue  # 整个列表的比较结果由下面的逐字段条目代替
    if path in allowed_paths:
        continue
    parts = path.split("/")  # ['', 'categories', key, 'variants', var, 'name']
    if len(parts) == 6 and parts[1] == "categories" and parts[2] in ("qdata_ani", "qdata_veh") and parts[3] == "variants" and parts[5] == "name":
        continue
    unexpected.append((path, what))
if unexpected:
    problems.append(f"两个 model-info.json 之间有意改动之外的差异：{unexpected}")

# 4. load_model_info 对两个目录的校验
load_ok = {}
for tag, d in (("r1", r1_data), ("r2", r2_data)):
    try:
        catalog.load_model_info(d / "model-info.json")
        load_ok[tag] = "ok"
    except Exception as exc:  # noqa: BLE001
        load_ok[tag] = f"{type(exc).__name__}: {exc}"

# 5. 全部 1920 个组合键都在组合表里；默认组合等于清单 combinations.default 与 output.sha256
enum_keys = {combination_key(s) for s in iter_all_selections()}
table_keys = set(combinations)
default_key = combination_key(DEFAULT_SELECTION)
if enum_keys != table_keys:
    problems.append(f"组合表键集合与枚举不同：多出 {len(table_keys - enum_keys)}，缺少 {len(enum_keys - table_keys)}")
if manifest["combinations"]["default"] != default_key:
    problems.append(f"清单默认组合 {manifest['combinations']['default']} != {default_key}")

result = {
    "repo": str(repo),
    "r1_data": str(r1_data),
    "r2_data": str(r2_data),
    "category_count": len(keys),
    "variant_count": total_variants,
    "model_file_count": len(catalog.MODEL_FILES),
    "rendered_equals_r2_file": rendered_matches_r2,
    "rendered_equals_r1_file": rendered_matches_r1,
    "model_info_sha256": {"r1": sha256(r1_data / "model-info.json"), "r2": sha256(r2_data / "model-info.json"), "rendered_at_47ae8cc": hashlib.sha256(rendered_bytes).hexdigest()},
    "load_model_info": load_ok,
    "variant_order": {k: list(catalog.VARIANT_ORDER[k]) for k in keys},
    "registry_variant_order": {k: list(CATEGORIES[k].variants) for k in keys},
    "default_selection": dict(DEFAULT_SELECTION),
    "combination_keys_enumerated": len(enum_keys),
    "combination_table_entries": len(table_keys),
    "default_key": default_key,
    "default_in_table": default_key in table_keys,
    "default_table_output_sha256": combinations.get(default_key, {}).get("output_sha256"),
    "manifest_output_sha256": manifest["output"]["sha256"],
    "manifest_device_verified": manifest["device_verified"],
    "model_info_diff_r1_r2": diff_fields,
    "problems": problems,
}
out_json.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
with out_tsv.open("w", encoding="utf-8") as fh:
    fh.write("category\tindex\tvariant_key\tregistry_label\tfile\tfile_sha256\tis_default\tname_at_47ae8cc\tname_in_r2_json\tname_vs_round1\ttext_vs_round1\n")
    for row in rows:
        fh.write("\t".join(row) + "\n")
print(json.dumps({k: v for k, v in result.items() if k not in ("model_info_diff_r1_r2", "variant_order", "registry_variant_order")}, ensure_ascii=False, indent=1))
print("diff entries:", len(diff_fields))
for d in diff_fields:
    if not d[1].startswith("key-order"):
        print("  ", d)
