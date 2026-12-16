"""F 组实验 f40：资源与许可证文件对照（assets/、LICENSE_SOURCES、build/gui-data、帮助窗口的组件许可映射、字体哈希）。只读。"""
from __future__ import annotations
import hashlib, json, re, sys
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from z8aio_gui import FONT_FILES, ICON_FILES, LICENSE_SOURCES, LICENSE_NAMES
from z8aio_gui import help_window as hw
from z8aio_gui import model_catalog
DATA = ROOT / "build" / "gui-data"
sys.path.insert(0, str(ROOT / "scripts"))

def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _is_utf8(p: Path) -> bool:
    try:
        p.read_bytes().decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False

out: dict = {}
# 1. LICENSE_SOURCES 的源文件存在、暂存名唯一、数据目录里的副本一致
rows = []
staged = Counter()
for rel, name in LICENSE_SOURCES:
    src = ROOT / rel
    dst = DATA / "licenses" / name
    staged[name] += 1
    rows.append({"rel": rel, "staged": name, "src_exists": src.is_file(), "dst_exists": dst.is_file(),
                 "same": (src.is_file() and dst.is_file() and src.read_bytes() == dst.read_bytes()),
                 "bytes": src.stat().st_size if src.is_file() else None,
                 "utf8": _ok if (_ok := (src.is_file() and _is_utf8(src))) else False})
out["licenses"] = rows
out["duplicate_staged_names"] = [k for k, v in staged.items() if v > 1]
out["license_dir_extra"] = sorted(p.name for p in (DATA / "licenses").iterdir() if p.name not in staged)
# 2. assets/ 下每个文件是否被引用
assets = sorted(p.name for p in (ROOT / "assets").iterdir())
referenced = {Path(rel).name for rel, _ in LICENSE_SOURCES if rel.startswith("assets/")} | set(ICON_FILES) | {"app.ico"}
out["assets"] = {a: {"referenced": a in referenced, "bytes": (ROOT / "assets" / a).stat().st_size, "sha256": sha(ROOT / "assets" / a)} for a in assets}
out["referenced_but_missing_in_assets"] = sorted(n for n in referenced if not (ROOT / "assets" / n).is_file())
# 哪些源码/脚本引用了 assets/ 下哪个文件
refs = Counter()
for py in list((ROOT / "src").rglob("*.py")) + list((ROOT / "scripts").rglob("*.py")) + [ROOT / "scripts" / "build_gui_exe.ps1"]:
    text = py.read_text(encoding="utf-8", errors="replace")
    for a in assets:
        if a in text:
            refs[a] += 1
out["asset_reference_counts_in_code"] = dict(refs)
out["assets_unreferenced_in_code"] = [a for a in assets if a not in refs and not a.startswith("LICENSE-") and not a.startswith("README")]
# 3. 帮助窗口组件的许可映射
comps = []
for c in hw.COMPONENTS:
    comps.append({"key": c.key, "name": c.name, "licenses": [(d.label, d.resource_key, d.resource_key in LICENSE_NAMES) for d in c.licenses],
                  "links": [u for _, u in c.links]})
out["components"] = comps
out["license_names_not_used_by_any_component"] = sorted(set(LICENSE_NAMES) - {d.resource_key for c in hw.COMPONENTS for d in c.licenses})
# 4. 字体
import importlib.util
spec = importlib.util.spec_from_file_location("bgd", ROOT / "scripts" / "build_gui_data.py")
bgd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bgd)
out["fonts"] = {n: {"data_exists": (DATA / "fonts" / n).is_file(), "data_sha": sha(DATA / "fonts" / n) if (DATA / "fonts" / n).is_file() else None,
                    "expected": bgd.FONT_EXPECTED.get(n), "match": (DATA / "fonts" / n).is_file() and sha(DATA / "fonts" / n) == bgd.FONT_EXPECTED.get(n)}
                for n in FONT_FILES}
out["icons"] = {n: {"data": sha(DATA / n) == sha(ROOT / "assets" / n)} for n in ICON_FILES}
# 5. 数据目录文件清单与白名单数量
files = sorted(str(p.relative_to(DATA)) for p in DATA.rglob("*") if p.is_file())
out["data_file_count"] = len(files)
out["data_files"] = files
# 6. SVG 图标内容
for n in ICON_FILES:
    t = (ROOT / "assets" / n).read_text(encoding="utf-8")
    out.setdefault("svg", {})[n] = {"len": len(t), "has_fill": "fill=" in t, "head": t[:160].replace("\n", " ")}
# 7. app.ico 结构粗查
ico = (ROOT / "assets" / "app.ico").read_bytes()
n = int.from_bytes(ico[4:6], "little")
out["app.ico"] = {"bytes": len(ico), "images": n, "sizes": sorted({(int.from_bytes(ico[6 + 16 * i: 8 + 16 * i], "little") or 256, int.from_bytes(ico[8 + 16 * i: 10 + 16 * i], "little") or 256) for i in range(n)})}
# 8. assets/README.md 里提到的文件
readme = (ROOT / "assets" / "README.md").read_text(encoding="utf-8")
out["assets_readme_mentions_missing"] = sorted({m for m in re.findall(r"[A-Za-z0-9_.-]+\.(?:txt|md|svg|ico|ttf)", readme) if not (ROOT / "assets" / m).is_file()})
out["assets_readme"] = readme
(Path(__file__).resolve().parent / "f40.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(out, ensure_ascii=False, indent=1))