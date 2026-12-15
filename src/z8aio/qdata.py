"""QData 自动模式对象分类模型层：expeed7-models 优化权重的等长裸载荷覆盖。

独立实现声明：本模块逻辑独立实现，不复用任何第三方工具代码；替换表
常量（偏移、长度、哈希）作为功能数据采用。模型文件为 384x256 YUV INT16
裸载荷（无 Z8M1 包装头），与固件原厂载荷等长；替换只覆盖对应偏移的完整
载荷，资源登记表与一切索引不动。

权重来源：https://github.com/YCX81/expeed7-models（optimized_models/neupro_s/）。
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from .pcnnp import SOURCE, SUBMODULE_PIN
from .writeset import Write, WriteSet

REPO_ROOT = Path(__file__).resolve().parents[2]
MODELS_DIR = REPO_ROOT / "refs" / "expeed7-models" / "optimized_models" / "neupro_s"


@dataclass(frozen=True)
class ModelVariant:
    variant: str
    label: str
    file: str | None
    file_sha256: str | None


@dataclass(frozen=True)
class ModelCategory:
    key: str
    label: str
    offset: int
    body: int
    stock_sha256: str
    default_variant: str
    variants: dict[str, ModelVariant]

    @property
    def header(self) -> int:
        return 0

    @property
    def total(self) -> int:
        return self.body


# offset 为 MAIN 文件偏移；裸载荷直接覆盖 offset 开始的 body 字节。
CATEGORIES: dict[str, ModelCategory] = {
    "qdata_ani": ModelCategory(
        key="qdata_ani",
        label="自动模式动物",
        offset=0x1CAF7E0,
        body=1083248,
        stock_sha256="418f21fae72c525a7d9b598f0375b520464daeabda8018696e1db69405bb2541",
        default_variant="v2",
        variants={
            "stock": ModelVariant("stock", "原厂", None, None),
            "v1": ModelVariant(
                "v1",
                "自动模式动物 Animal (V1)",
                "QDATA_ANI.BIN",
                "a897c6798e7d9dbca3f23fb683c7c35a25c324baec45c4b67c53ab25525aade2",
            ),
            "cal": ModelVariant(
                "cal",
                "自动模式动物 Animal (CAL)",
                "QDATA_ANI_CAL.BIN",
                "45e9faaf433bed01e663691e1951ea7b65ad7c86b44629d6da04247623545bbd",
            ),
            "v2": ModelVariant(
                "v2",
                "自动模式动物 Animal (V2)",
                "QDATA_ANI_V2.BIN",
                "1be1ce6e46203a1cbd9b422a4f4c695a121553b01034874aa1ba5b5b9431e82d",
            ),
        },
    ),
    "qdata_veh": ModelCategory(
        key="qdata_veh",
        label="自动模式车辆",
        offset=0x1BB0E30,
        body=1042864,
        stock_sha256="1a14b38f7905898d4de87f477d7ec945f4cbcbdcd28482640f16cffc3e156a76",
        default_variant="v2",
        variants={
            "stock": ModelVariant("stock", "原厂", None, None),
            "v1": ModelVariant(
                "v1",
                "自动模式车辆 Vehicle (V1)",
                "QDATA_VEH.BIN",
                "b8a6e29584106e06206bd24bda07dc279cb5e8eb9ef9da29965cb10f7119a018",
            ),
            "cal": ModelVariant(
                "cal",
                "自动模式车辆 Vehicle (CAL)",
                "QDATA_VEH_CAL.BIN",
                "ce48782809f706c3c978b9372a647d8d799be5959b291dfd3e58a86a6e455498",
            ),
            "v2": ModelVariant(
                "v2",
                "自动模式车辆 Vehicle (V2)",
                "QDATA_VEH_V2.BIN",
                "70e33d0ffe4d7abf89d7da9423f60b15fd84b1ad54a0674fcb9145ac267f9f0e",
            ),
        },
    ),
}
_DEFAULT_CATEGORIES = CATEGORIES

DEFAULT_SELECTION: dict[str, str] = {
    key: cat.default_variant for key, cat in CATEGORIES.items()
}


def normalize_selection(selection: dict[str, str] | None = None) -> dict[str, str]:
    """校验并补全 QData 模型选择字典，返回覆盖全部 QData 类别的规范字典。"""
    normalized = {key: cat.default_variant for key, cat in CATEGORIES.items()}
    if selection is None:
        return normalized
    for key, variant in selection.items():
        if key not in CATEGORIES:
            raise ValueError(f"unknown QData model category: {key!r}")
        if variant not in CATEGORIES[key].variants:
            raise ValueError(
                f"unknown variant {variant!r} for QData category {key!r}; "
                f"expected one of {sorted(CATEGORIES[key].variants)}"
            )
        normalized[key] = variant
    return normalized


def derive_qdata(
    stock: bytes,
    image: bytes | bytearray,
    models_dir: Path = MODELS_DIR,
    selection: dict[str, str] | None = None,
) -> list[Write]:
    """校验并生成选中 QData 模型的等长裸载荷覆盖 Write（选 stock 的类别跳过）。

    校验链（任一不符即抛 RuntimeError，构建不产出半成品）：
    1. 模型文件存在、长度等于 body、SHA-256 等于表值；
    2. 区间不越界；
    3. stock 原厂载荷 SHA-256 等于表值（防基底被换）；
    4. 模型文件前 16 字节头部与原厂载荷一致；
    5. 当前镜像同位置载荷与 stock 一致（防先序层漂移）；
    6. WriteSet 构造校验：等长与集合内互斥。
    """
    norm = normalize_selection(selection)
    writes: list[Write] = []
    for key in sorted(CATEGORIES):
        cat = CATEGORIES[key]
        variant_key = norm[key]
        if variant_key == "stock":
            continue
        var = cat.variants[variant_key]
        assert var.file is not None and var.file_sha256 is not None
        path = Path(models_dir) / var.file
        if not path.is_file():
            raise RuntimeError(f"missing model file: {path} (source {SOURCE})")
        raw = path.read_bytes()
        if len(raw) != cat.body:
            raise RuntimeError(
                f"model file {var.file} is {len(raw)} bytes, expected {cat.body} "
                "(bare NeuPro-S payload)"
            )
        if hashlib.sha256(raw).hexdigest() != var.file_sha256:
            raise RuntimeError(
                f"model file {var.file} sha256 mismatch "
                f"(expected {var.file_sha256}); re-sync from {SOURCE}"
            )
        end = cat.offset + cat.body
        if end > len(stock) or end > len(image):
            raise RuntimeError(
                f"model {key} payload [{hex(cat.offset)}, {hex(end)}) exceeds image bounds"
            )
        stock_payload = bytes(stock[cat.offset:end])
        if hashlib.sha256(stock_payload).hexdigest() != cat.stock_sha256:
            raise RuntimeError(
                f"stock model payload at {hex(cat.offset)} differs from stock C 3.11 "
                f"layout (model {key}); base image was modified there"
            )
        if raw[:16] != stock_payload[:16]:
            raise RuntimeError(
                f"model file {var.file} header does not match stock payload header"
            )
        img_payload = bytes(image[cat.offset:end])
        if img_payload != stock_payload:
            raise RuntimeError(
                f"model payload at {hex(cat.offset)} drifted from stock in current "
                f"image (model {key}); an earlier layer wrote the model region"
            )
        writes.append(
            Write(cat.offset, stock_payload, raw, "z8aio/qdata", f"qdata:{key}")
        )
    if writes:
        WriteSet(writes)
    return writes


def qdata_report(
    writes: list[Write], selection: dict[str, str] | None = None
) -> dict:
    """report.json 的 qdata 段：来源、固定提交、逐模型载荷哈希与差异字节数。"""
    norm = normalize_selection(selection)
    entries = []
    for w in sorted(writes, key=lambda w: w.tag):
        key = w.tag.split(":", 1)[1]
        cat = CATEGORIES[key]
        var = cat.variants[norm[key]]
        diff = sum(1 for a, b in zip(w.old, w.new) if a != b)
        entries.append(
            {
                "key": key,
                "label": var.label,
                "file": var.file,
                "offset": hex(cat.offset),
                "body_bytes": cat.body,
                "payload_sha256": hashlib.sha256(w.new).hexdigest(),
                "diff_bytes": diff,
            }
        )
    return {
        "source": SOURCE,
        "pinned_commit": SUBMODULE_PIN,
        "applied": bool(writes),
        "models": entries,
    }
