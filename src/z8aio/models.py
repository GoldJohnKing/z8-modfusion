"""主体模型统一注册表：5 类 PCNNP 与 2 类 QData 自动模式模型。

供 compose、release、GUI 与数据打包共同使用；选择键采用
`700:opt|740:opt|744:v4|750:cal|754:opt|qdata_ani:v2|qdata_veh:v2` 形式。
"""

from __future__ import annotations

import itertools
from collections.abc import Iterator
from pathlib import Path

from . import pcnnp, qdata
from .writeset import Write, WriteSet

CATEGORIES: dict[str, object] = {**pcnnp.CATEGORIES, **qdata.CATEGORIES}

DEFAULT_SELECTION: dict[str, str] = {
    key: cat.default_variant for key, cat in CATEGORIES.items()
}


def normalize_selection(selection: dict[str, str] | None = None) -> dict[str, str]:
    """校验并补全模型选择字典，返回覆盖全部 7 类模型的规范字典。"""
    normalized = {key: cat.default_variant for key, cat in CATEGORIES.items()}
    if selection is None:
        return normalized
    for key, variant in selection.items():
        if key not in CATEGORIES:
            raise ValueError(f"unknown subject model category: {key!r}")
        if variant not in CATEGORIES[key].variants:
            raise ValueError(
                f"unknown variant {variant!r} for subject model category {key!r}; "
                f"expected one of {sorted(CATEGORIES[key].variants)}"
            )
        normalized[key] = variant
    return normalized


def combination_key(selection: dict[str, str] | None = None) -> str:
    """将模型选择规范化为确定性组合键（7 类模型按类别键升序）。"""
    norm = normalize_selection(selection)
    return "|".join(f"{key}:{norm[key]}" for key in sorted(CATEGORIES))


def iter_all_selections() -> Iterator[dict[str, str]]:
    """按类别键升序枚举全部模型组合（7 类共 1920 项）。"""
    keys = sorted(CATEGORIES)
    variant_lists = [list(CATEGORIES[k].variants.keys()) for k in keys]
    for combo in itertools.product(*variant_lists):
        yield dict(zip(keys, combo, strict=True))


def body_offset(category: object) -> int:
    """返回类别载荷的 MAIN 文件写入起点。"""
    return int(category.offset) + int(getattr(category, "header", 0))


def derive_models(
    stock: bytes,
    image: bytes | bytearray,
    models_dir: Path | None = None,
    selection: dict[str, str] | None = None,
) -> list[Write]:
    """校验并生成全部选中模型的等长覆盖 Write（选 stock 的类别跳过）。

    models_dir 为 None 时按类型使用子模块内的 ipu 与 neupro_s 目录；
    显式传入时从同一个平面目录读取所有模型文件（GUI 数据目录布局）。
    """
    norm = normalize_selection(selection)
    pcnnp_sel = {key: norm[key] for key in pcnnp.CATEGORIES}
    qdata_sel = {key: norm[key] for key in qdata.CATEGORIES}
    pcnnp_dir = Path(models_dir) if models_dir is not None else pcnnp.MODELS_DIR
    qdata_dir = Path(models_dir) if models_dir is not None else qdata.MODELS_DIR
    writes = pcnnp.derive_pcnnp(
        stock, image, models_dir=pcnnp_dir, selection=pcnnp_sel
    )
    writes += qdata.derive_qdata(
        stock, image, models_dir=qdata_dir, selection=qdata_sel
    )
    writes.sort(key=lambda w: w.offset)
    if writes:
        WriteSet(writes)
    return writes


def assert_models_applied(
    applied: dict, idempotent: dict, skipped: dict, writes: list[Write]
) -> None:
    """模型层落地不变式：按 owner 分组，全部写入必须落地，不得 skip。"""
    for owner in sorted({w.owner for w in writes}):
        expected = sum(1 for w in writes if w.owner == owner)
        landed = len(applied.get(owner, [])) + len(idempotent.get(owner, []))
        if landed != expected or skipped.get(owner):
            raise RuntimeError(
                f"{owner} layer must land all {expected} model writes, got "
                f"{landed} applied/idempotent with skipped entries"
            )


def pcnnp_report(writes: list[Write]) -> dict:
    return pcnnp.pcnnp_report(writes)


def qdata_report(writes: list[Write]) -> dict:
    return qdata.qdata_report(writes)
