"""NFP v0.5.1 层收取与底座等价审计。

上游构建（只调用，不修改）：GitHub Release v0.5.1 的 toolkit
`python patch.py <stock 包> --features 四组 --version 04.08 --tag p0 --output …`
（README 记载该形态的整包 SHA256 73a151f7…）。
位归因取自 toolkit 的 resources/combinations.json（冻结配方，purpose 前缀）。
"""

from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .. import env, fixtures
from ..writeset import Write, WriteSet, diff_images

REPO_ROOT = Path(__file__).resolve().parents[3]
TOOLKIT = REPO_ROOT / "build" / "inputs" / "nfp-v0.5.1" / "NikonFirmwarePatch-v0.5.1"
DEFAULT_OUT = REPO_ROOT / "build" / "nfp-ref"
NFP_PARITY_DOC = REPO_ROOT / "docs" / "analysis" / "nfp-parity-r32.md"

NFP_REF_PACKAGE_SHA = "73a151f7ce1f033a5eaadb44cfcf5e37c74bc250addc7841061a3a606fc4bab5"
FOUR_GROUPS = "video-recording+log-colour+still-photo-tools+raw-precapture"
FEATURES_ARG = ["video-recording", "log-colour", "still-photo-tools", "raw-precapture"]

VA_BASE = 0x40160000
MAIN_LEN = 81_807_709
MAIN_OFF = 0x8E0F4

# purpose 前缀 → 功能组（依据 toolkit features.py 的 compose 归组）
PREFIX_GROUPS = {
    "video-recording": (
        "h265", "prores", "opengate-nraw", "anamorphic", "framing-fixes",
        "shared video menu", "shared final video menu", "joint condition",
        "joint E4",
    ),
    "log-colour": ("log",),
    "still-photo-tools": (
        "photo-areas", "stars", "sdr-heif", "pixelshift", "show selected menu item",
    ),
    "raw-precapture": ("pre-capture",),
}


@dataclass
class ParityReport:
    total: int
    covered: list[dict] = field(default_factory=list)
    nfp_noop: list[dict] = field(default_factory=list)  # NFP 自身产物即原厂字节（配方未落地条目）
    uncovered: list[dict] = field(default_factory=list)  # 真缺口：NFP 落地而底座仍原厂
    covered_count: int = 0
    diverging_count: int = 0  # covered 中底座字节 ≠ NFP v0.5.1 参考字节（终审补：位覆盖≠字节等价）
    diverging: list[dict] = field(default_factory=list)

    def write_doc(self, path: Path = NFP_PARITY_DOC) -> Path:
        lines = [
            "# NFP v0.5.1 × fenestra r32 底座等价审计",
            "",
            (
                f"配方位点总数：{self.total}；已覆盖：{self.covered_count}；"
                f"NFP 自身未落地：{len(self.nfp_noop)}；真缺口：{len(self.uncovered)}。"
            ),
            (
                f"覆盖内字节分歧：{self.diverging_count} 处（底座内嵌 NFP 与 v0.5.1 参考字节不同，"
                "位覆盖≠字节等价，见下）。"
            ),
            "",
            (
                "判定规则：位点的 NFP 参考产物字节 ≠ 原厂字节且底座字节 ≠ 原厂字节 → 已覆盖；"
                "NFP 参考产物字节 = 原厂字节 → 配方未落地条目（无功能内容，不构成缺口）；"
                "NFP 落地而底座仍原厂 → 真缺口。"
            ),
            "",
            "## 覆盖内的字节分歧",
            "",
            (
                f"已覆盖的 {self.covered_count} 处中有 {self.diverging_count} 处底座字节与 NFP v0.5.1 "
                "参考字节不同。底座内嵌的就是 NFP v0.5.1（25fefa1）的重定位补丁包"
                "（from-stock-v71r7/README.md 对 assets/nfp_v050/ 的说明），不是另一个版本。"
                "差异来自重定位（fenestra 把 NFP 的单元放到不同地址，分支目标、取地址的高半部"
                "与指向单元的指针随之不同），另有 fenestra 自己加的两个包装函数。"
                "本审计只证明位点级覆盖（底座在这些位点有非原厂实现），不证明字节级或功能级等价。"
                "将来升级 NFP 时须先恢复底座内嵌 NFP 位点为原厂字节后再叠加新版。"
            ),
            "",
            "## NFP 自身未落地条目（误报类，判定为无需覆盖）",
            "",
            (
                f"以下 {len(self.nfp_noop)} 条均为 opengate-nraw 的 i-menu reader 指向 active table 的候选改写，"
                "在 v0.5.1 四组全选的参考构建里未落地（产物与原厂逐字节相同），"
                "NFP 自身即无此内容，底座保持原厂字节为正确状态。"
            ),
            "",
        ]
        for e in self.nfp_noop:
            lines.append(f"- `{e['offset']}` ({e['purpose']})")
        lines += ["", "## 真缺口与判定", ""]
        if not self.uncovered:
            lines.append(
                "无。全部落地的 NFP v0.5.1 配方位点在底座中均为非原厂字节"
                "（位点级覆盖；字节级差异见上节分歧说明）。"
            )
        for e in self.uncovered:
            lines.append(f"- `{e['offset']}` ({e['purpose']}): {e.get('judgment', '待判定')}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path


@dataclass
class NfpLayer:
    writes: list[Write]
    recipe_patches: list[dict]
    feature_groups: dict[str, list[str]]
    output_package: Path
    output_package_sha: str
    nfp_main: bytes = field(repr=False, default=b"")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _ensure_build(out_dir: Path) -> Path:
    pkg = out_dir / "Z_8_0408.bin"
    if pkg.is_file() and _sha256(pkg) == NFP_REF_PACKAGE_SHA:
        return pkg
    if out_dir.exists():
        import shutil

        shutil.rmtree(out_dir)
    env.run_tool(
        [
            sys.executable,
            "patch.py",
            str(fixtures.STOCK_PACKAGE),
            "--features",
            *FEATURES_ARG,
            "--version",
            "04.08",
            "--tag",
            "p0",
            "--output",
            str(out_dir.resolve()),
        ],
        cwd=TOOLKIT,
    )
    if not pkg.is_file():
        raise RuntimeError(f"nfp build did not produce {pkg}")
    got = _sha256(pkg)
    if got != NFP_REF_PACKAGE_SHA:
        raise RuntimeError(f"nfp reference sha mismatch: {got}")
    return pkg


def _extract_main(pkg: Path) -> bytes:
    """解密产物包并截取 MAIN（key-tool 只调用）。"""
    dec = pkg.with_suffix(".dec")
    if not dec.is_file():
        key = fixtures.ensure_key()
        env.run_tool(
            [
                sys.executable,
                str(fixtures.KEY_TOOL / "decrypt_firmware.py"),
                "--key",
                str(key),
                "--firmware",
                str(pkg),
                "--out",
                str(dec),
            ]
        )
    with open(dec, "rb") as f:
        f.seek(MAIN_OFF)
        return f.read(MAIN_LEN)


def _prefix_group(purpose: str) -> str:
    pre = purpose.split(":")[0].strip()
    for group, prefixes in PREFIX_GROUPS.items():
        if any(pre.startswith(p) for p in prefixes):
            return group
    return "shared/other"


def harvest_nfp(out_dir: Path = DEFAULT_OUT) -> NfpLayer:
    """收取 NFP v0.5.1 写入集与配方归因。"""
    pkg = _ensure_build(out_dir)
    nfp_main = _extract_main(pkg)
    stock_main = fixtures.ensure_stock_main().read_bytes()
    writes = list(diff_images(stock_main, nfp_main, owner="nfp"))

    recipes = json.loads((TOOLKIT / "resources" / "combinations.json").read_text())
    profile = recipes["profiles"][FOUR_GROUPS]
    recipe_patches = [recipes["patches"][i] for i in profile["patches"]]

    groups: dict[str, list[str]] = {}
    for p in recipe_patches:
        pre = p["purpose"].split(":")[0].strip()
        groups.setdefault(_prefix_group(p["purpose"]), []).append(pre)

    return NfpLayer(
        writes=writes,
        recipe_patches=recipe_patches,
        feature_groups=groups,
        output_package=pkg,
        output_package_sha=NFP_REF_PACKAGE_SHA,
        nfp_main=nfp_main,
    )


def parity_audit(nfp: NfpLayer, base_main: bytes, base_ws: WriteSet | None = None) -> ParityReport:
    """配方位点在底座中的覆盖审计（三类分拣）。

    - covered：NFP 落地且底座非原厂（功能经内嵌层进入）；
    - nfp_noop：NFP 参考产物即原厂字节（配方未落地条目，无功能内容）；
    - uncovered：NFP 落地而底座仍原厂（真缺口，需人工判定与补层）。

    base_ws 保留在签名里以兼容计划接口；分类以 base_main 字节为准。
    """
    stock_main = fixtures.ensure_stock_main().read_bytes()
    report = ParityReport(total=len(nfp.recipe_patches))
    for p in nfp.recipe_patches:
        off = int(p["offset"], 16)
        n = p["bytes"]
        stock_bytes = stock_main[off : off + n]
        base_bytes = base_main[off : off + n]
        nfp_bytes = nfp.nfp_main[off : off + n]
        entry = {
            "offset": p["offset"],
            "purpose": p["purpose"],
        }
        if nfp_bytes == stock_bytes:
            report.nfp_noop.append(entry)
        elif base_bytes != stock_bytes:
            report.covered.append(entry)
            if base_bytes != nfp_bytes:
                report.diverging.append(entry)
        else:
            report.uncovered.append(entry)
    report.covered_count = len(report.covered)
    report.diverging_count = len(report.diverging)
    return report
