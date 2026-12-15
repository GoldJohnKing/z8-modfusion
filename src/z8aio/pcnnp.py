"""PCNNP 主体检测模型层：expeed7-models 优化权重的等长 body 覆盖。

独立实现声明：本模块逻辑独立实现，不复用任何第三方工具代码；替换表
常量（偏移、长度、哈希）作为功能数据采用。写入走 WriteSet 等长 Write
与 compose 对账落地；EG CRC、包体 CRC、头部 SHA-1、Build ID 全部由
identity/envelope 流程统一管辖，本模块零手工重算；模型文件取自钉版
子模块；报告并入 report.json 的 pcnnp 段。

权重来源：https://github.com/YCX81/expeed7-models（optimized_models/ipu/）。
9 个 IPU 优化模型各为 64 字节 Z8M1 私有头 + 与原厂记录等长的 body；
替换只覆盖 body，记录头、资源登记表（0x4B1E330 / 0x4B1E258）与一切索引不动。
原厂 C 3.11 记录定位与规格见 docs/superpowers/specs/2026-12-11-pcnnp-models-design.md 与 BASELINE.md（r31 起底座沿用同区，r32 相同）。
"""

from __future__ import annotations

import hashlib
import itertools
import struct
import subprocess
import zlib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from .writeset import Write, WriteSet

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE = "https://github.com/YCX81/expeed7-models"
SUBMODULE_DIR = REPO_ROOT / "refs" / "expeed7-models"
MODELS_DIR = SUBMODULE_DIR / "optimized_models" / "ipu"
SUBMODULE_PIN = "ba7270a658793eb3cb0d1136e5aa2241d54ccb0c"


@dataclass(frozen=True)
class ModelVariant:
    variant: str
    label: str
    file: str | None
    file_sha256: str | None
    body_sha256: str | None


@dataclass(frozen=True)
class ModelCategory:
    key: str
    label: str
    offset: int
    header: int
    body: int
    total: int
    header_sha256: str
    default_variant: str
    variants: dict[str, ModelVariant]


@dataclass(frozen=True)
class ModelSpec:
    key: str
    label: str
    file: str
    offset: int
    header: int
    body: int
    total: int
    header_sha256: str
    file_sha256: str
    body_sha256: str


# key -> 类别规格与候选版本。offset 为 MAIN 文件偏移（与 EG 相对偏移同源：EG = MAIN + 2 字节 CRC）。
# header/total 与 body 的差是记录尾的零填充（4/12/2/2/10 字节），不写入。
CATEGORIES: dict[str, ModelCategory] = {
    "700": ModelCategory(
        key="700",
        label="人物",
        offset=0x1ED0000,
        header=0xF0,
        body=1300972,
        total=1301216,
        header_sha256="448b99b1d227bad73e07b46685d3df30282aec9a1c189587de15c78dbb9ada1b",
        default_variant="opt",
        variants={
            "stock": ModelVariant("stock", "原厂", None, None, None),
            "opt": ModelVariant(
                variant="opt",
                label="人 People",
                file="PCNNP700.BIN",
                file_sha256="f5b0800857bbe9aacd9e4ae0ff8da704c2f79c941d11779a7a06bc94450df556",
                body_sha256="719f4b12c3f30d520fb08948566447e43459542eb729e36129f2a32f49bc9061",
            ),
        },
    ),
    "740": ModelCategory(
        key="740",
        label="动物",
        offset=0x2090000,
        header=0xB0,
        body=1165636,
        total=1165824,
        header_sha256="389c45dbc25b2bb129dbf40afde74b7a39916e9883daed6f0a54a892aeee89f2",
        default_variant="opt",
        variants={
            "stock": ModelVariant("stock", "原厂", None, None, None),
            "opt": ModelVariant(
                variant="opt",
                label="动物 Animal",
                file="PCNNP740.BIN",
                file_sha256="7601c2aa6877a81c729c79a21ca12973ab5905f1f440818b9fd9cb29e3d15d1b",
                body_sha256="89c0bd9daf6a9dbbc51547b908f8c7aecd91c09c3271626bf817a9f037e8f286",
            ),
        },
    ),
    "744": ModelCategory(
        key="744",
        label="鸟类",
        offset=0x21B0000,
        header=0xB0,
        body=1543726,
        total=1543904,
        header_sha256="5f380e8579fa7c36bf962ad3c6ab1666aaaea5a7dd4f3f935e14754a8607eb07",
        default_variant="v4",
        variants={
            "stock": ModelVariant("stock", "原厂", None, None, None),
            "v4": ModelVariant(
                variant="v4",
                label="鸟 Bird (V4)",
                file="PCNNP744_V4.BIN",
                file_sha256="e8bdffbbd230db63e8e8d451afa4377cdabfc5ac3d24ea759d97af158d12694a",
                body_sha256="b29bb376d3e93c76f5dea2af9b1917122628eb950225b1d54f41c1504f29cfa8",
            ),
            "v3_cal": ModelVariant(
                variant="v3_cal",
                label="鸟 Bird (V3_CAL)",
                file="PCNNP744_V3_CAL.BIN",
                file_sha256="8b1d904215e7e967e6b18e6097d199f826082a3f5f0309a88f6617147f927205",
                body_sha256="d829bd0ddc0ce7e0e60a9a5ef7d0488ffc7754e2efddfbf2b131a4109bd7c2a1",
            ),
            "v3": ModelVariant(
                variant="v3",
                label="鸟 Bird (V3)",
                file="PCNNP744_V3.BIN",
                file_sha256="76ac843ec014c259cb7078922aa7890ba89bbc3367da5d83ed853858c3ed2543",
                body_sha256="d9eb7e29b9b9de1f10445763a7952a6b8a8953de40c98b374b1eda563db508bd",
            ),
            "v2": ModelVariant(
                variant="v2",
                label="鸟 Bird (V2)",
                file="PCNNP744_V2.BIN",
                file_sha256="608ef3d22fa15d9b7522d21735b3a87d3e41c13ae103de785b6c32a41c6b2196",
                body_sha256="de9703fcc8d1711a9121581140cf376c7fe25dbf46fc493ad38da2d95fb0e838",
            ),
        },
    ),
    "750": ModelCategory(
        key="750",
        label="车辆",
        offset=0x2330000,
        header=0xB0,
        body=1130110,
        total=1130288,
        header_sha256="2ca1da3d55754cb28b5834d352f336b0a3ab28fe1023d43263d8fbb6be39b4e6",
        default_variant="cal",
        variants={
            "stock": ModelVariant("stock", "原厂", None, None, None),
            "cal": ModelVariant(
                variant="cal",
                label="车辆 Vehicle (CAL)",
                file="PCNNP750_CAL.BIN",
                file_sha256="a5f1bb540d83d3dc44338e595feca75d4634e9330ff0986d0fc70d9d7f150d0c",
                body_sha256="aabf107a4917744c5fe6fa87ca6db3ca602e2df6decbc589052a10be12c3c14e",
            ),
            "opt": ModelVariant(
                variant="opt",
                label="车辆 Vehicle",
                file="PCNNP750.BIN",
                file_sha256="943f6f89c3da241546383c5d0e1eefa3d5a7907597cddf041e5b227d3152992d",
                body_sha256="fc282213d349b7cf0c314a02b88b6a47bb4059e42ab42fdd799a445645971b3a",
            ),
        },
    ),
    "754": ModelCategory(
        key="754",
        label="飞机",
        offset=0x2450000,
        header=0xB0,
        body=1540550,
        total=1540736,
        header_sha256="d22684025b36eb43626b2cce08b8cb07e34c19cafb792575d5a398fd4b4dcfae",
        default_variant="opt",
        variants={
            "stock": ModelVariant("stock", "原厂", None, None, None),
            "opt": ModelVariant(
                variant="opt",
                label="飞机 Airplane",
                file="PCNNP754.BIN",
                file_sha256="ebfdf5c2a568799c7ecc74f3bfd0fadc8c0f325c96d1368c0e90c8034b332682",
                body_sha256="cf5ff57d979fd3b377e1b15ed9473df993f207f02b26fc2770cc9a67dec90d3f",
            ),
        },
    ),
}

DEFAULT_SELECTION: dict[str, str] = {
    key: cat.default_variant for key, cat in CATEGORIES.items()
}


def _spec_from_category(cat: ModelCategory, variant_key: str) -> ModelSpec:
    var = cat.variants[variant_key]
    assert var.file is not None
    assert var.file_sha256 is not None
    assert var.body_sha256 is not None
    return ModelSpec(
        key=cat.key,
        label=var.label,
        file=var.file,
        offset=cat.offset,
        header=cat.header,
        body=cat.body,
        total=cat.total,
        header_sha256=cat.header_sha256,
        file_sha256=var.file_sha256,
        body_sha256=var.body_sha256,
    )


MODELS: dict[str, ModelSpec] = {
    key: _spec_from_category(cat, cat.default_variant)
    for key, cat in CATEGORIES.items()
}
_DEFAULT_MODELS = MODELS


def normalize_selection(selection: dict[str, str] | None = None) -> dict[str, str]:
    """校验并补全模型选择字典，返回覆盖全部 CATEGORIES 键的规范字典。"""
    normalized = {key: cat.default_variant for key, cat in CATEGORIES.items()}
    if selection is None:
        return normalized
    for key, variant in selection.items():
        if key not in CATEGORIES:
            raise ValueError(f"unknown PCNNP model category: {key!r}")
        if variant not in CATEGORIES[key].variants:
            raise ValueError(
                f"unknown variant {variant!r} for PCNNP category {key!r}; "
                f"expected one of {sorted(CATEGORIES[key].variants)}"
            )
        normalized[key] = variant
    return normalized


def combination_key(selection: dict[str, str] | None = None) -> str:
    """将模型选择规范化为确定性组合键（例如 700:opt|740:opt|744:v4|750:cal|754:opt）。"""
    norm = normalize_selection(selection)
    return "|".join(f"{key}:{norm[key]}" for key in sorted(CATEGORIES))


def iter_all_selections() -> Iterator[dict[str, str]]:
    """按类别键升序枚举全部模型组合（默认 5 类共 120 项）。"""
    keys = sorted(CATEGORIES)
    variant_lists = [list(CATEGORIES[k].variants.keys()) for k in keys]
    for combo in itertools.product(*variant_lists):
        yield dict(zip(keys, combo, strict=True))


def _submodule_head() -> str:
    proc = subprocess.run(
        ["git", "-C", str(SUBMODULE_DIR), "rev-parse", "HEAD"],
        check=False, capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            "cannot read refs/expeed7-models HEAD "
            "(run git submodule update --init refs/expeed7-models): "
            + proc.stderr.strip()
        )
    return proc.stdout.strip()


def _submodule_ready() -> bool:
    return (SUBMODULE_DIR / ".git").exists()


def assert_submodule_pin() -> None:
    """构建前钉版断言：子模块 HEAD 必须等于表所验证的提交。"""
    if not _submodule_ready():
        raise RuntimeError(
            "refs/expeed7-models is not initialized; run "
            "git submodule update --init refs/expeed7-models"
        )
    head = _submodule_head()
    if head != SUBMODULE_PIN:
        raise RuntimeError(
            f"refs/expeed7-models HEAD {head} != pinned {SUBMODULE_PIN}; "
            "update CATEGORIES and SUBMODULE_PIN together (see docs/superpowers/specs/2026-12-14-custom-pcnnp-models-design.md)"
        )


def _selected_specs(selection: dict[str, str] | None) -> list[ModelSpec]:
    if selection is None and MODELS is not _DEFAULT_MODELS:
        return [MODELS[key] for key in sorted(MODELS)]
    norm = normalize_selection(selection)
    specs: list[ModelSpec] = []
    for key in sorted(CATEGORIES):
        variant_key = norm[key]
        if variant_key == "stock":
            continue
        specs.append(_spec_from_category(CATEGORIES[key], variant_key))
    return specs


def derive_pcnnp(
    stock: bytes,
    image: bytes | bytearray,
    models_dir: Path = MODELS_DIR,
    selection: dict[str, str] | None = None,
) -> list[Write]:
    """校验并生成选中模型的等长 body 覆盖 Write（选 stock 的类别跳过）。

    校验链（任一不符即抛 RuntimeError，构建不产出半成品）：
    1. 模型文件存在、长度等于 body+0x40（64 字节 Z8M1 头 + body）、整文件
       SHA-256 等于表值、64 字节 Z8M1 头合法（魔数 Z8M1、+0x10 长度等于 body、
       +0x3C 头 CRC-32 与 +0x14 body CRC-32 匹配）、body SHA-256 等于表值
       （防表内部失配）；
    2. 记录区间不越界（stock 与 image 两侧按 offset + total 校验；image 侧越界
       会退化成追加型写入或缺少记录尾零填充）；
    3. stock 记录头：魔数 PCNNP、+0x18/+0x20/+0x28 三个 LE64 长度字段、
       记录头 SHA-256（防基底被换）；
    4. 当前镜像同位置记录头与 stock 逐字节一致（防先序层漂移）；
    5. WriteSet 构造校验：等长与集合内互斥。
    compose 侧落地后另有 assert_all_applied 不变式：全部 Write 必须落地、不得 skip。

    Write 前像取 stock body（等于当前镜像内容时 decide 裁决 applied；
    被其它层改动过则构建期对账拦截）。
    """
    writes: list[Write] = []
    for spec in _selected_specs(selection):
        key = spec.key
        path = Path(models_dir) / spec.file
        if not path.is_file():
            raise RuntimeError(f"missing model file: {path} (source {SOURCE})")
        raw = path.read_bytes()
        if len(raw) != spec.body + 0x40:
            raise RuntimeError(
                f"model file {spec.file} is {len(raw)} bytes, "
                f"expected {spec.body + 0x40} (Z8M1 header + body)"
            )
        if hashlib.sha256(raw).hexdigest() != spec.file_sha256:
            raise RuntimeError(
                f"model file {spec.file} sha256 mismatch "
                f"(expected {spec.file_sha256}); re-sync from {SOURCE}"
            )
        if raw[:4] != b"Z8M1":
            raise RuntimeError(
                f"model file {spec.file} invalid Z8M1 magic: got {raw[:4]!r}"
            )
        hdr_body_len = struct.unpack_from("<I", raw, 0x10)[0]
        if hdr_body_len != spec.body:
            raise RuntimeError(
                f"model file {spec.file} Z8M1 body length {hdr_body_len} != expected {spec.body}"
            )
        hdr_crc = struct.unpack_from("<I", raw, 0x3C)[0]
        calc_hdr_crc = zlib.crc32(memoryview(raw)[:0x3C]) & 0xFFFFFFFF
        if hdr_crc != calc_hdr_crc:
            raise RuntimeError(
                f"model file {spec.file} Z8M1 header crc32 mismatch: "
                f"header {hdr_crc:#010x} != actual {calc_hdr_crc:#010x}"
            )
        body_crc = struct.unpack_from("<I", raw, 0x14)[0]
        calc_body_crc = zlib.crc32(memoryview(raw)[0x40:]) & 0xFFFFFFFF
        if body_crc != calc_body_crc:
            raise RuntimeError(
                f"model file {spec.file} Z8M1 body crc32 mismatch: "
                f"header {body_crc:#010x} != actual {calc_body_crc:#010x}"
            )
        if spec.offset + spec.total > len(stock) or spec.offset + spec.total > len(image):
            raise RuntimeError(
                f"model {key} record [{hex(spec.offset)}, {hex(spec.offset + spec.total)}) "
                "exceeds image bounds"
            )
        hdr = bytes(stock[spec.offset : spec.offset + spec.header])
        if hdr[:5] != b"PCNNP":
            raise RuntimeError(
                f"no PCNNP record at {hex(spec.offset)} (model {key})"
            )
        got = (
            struct.unpack_from("<Q", hdr, 0x18)[0],
            struct.unpack_from("<Q", hdr, 0x20)[0],
            struct.unpack_from("<Q", hdr, 0x28)[0],
        )
        if got != (spec.header, spec.body, spec.total):
            raise RuntimeError(
                f"record length fields at {hex(spec.offset)} do not match table "
                f"for model {key}: got {got}"
            )
        if hashlib.sha256(hdr).hexdigest() != spec.header_sha256:
            raise RuntimeError(
                f"record header at {hex(spec.offset)} differs from stock C 3.11 "
                f"layout (model {key}); base image was modified there"
            )
        img_hdr = bytes(image[spec.offset : spec.offset + spec.header])
        if img_hdr != hdr:
            raise RuntimeError(
                f"record header at {hex(spec.offset)} drifted from stock in "
                f"current image (model {key}); an earlier layer wrote the model region"
            )
        new = raw[0x40:]
        if hashlib.sha256(new).hexdigest() != spec.body_sha256:
            raise RuntimeError(
                f"model file {spec.file} body sha256 mismatch "
                f"(expected {spec.body_sha256}); MODELS entries are internally "
                "inconsistent, re-sync the table from upstream"
            )
        old = bytes(stock[spec.offset + spec.header : spec.offset + spec.header + spec.body])
        writes.append(
            Write(spec.offset + spec.header, old, new, "z8aio/pcnnp", f"pcnnp:{key}")
        )
    if writes:
        WriteSet(writes)  # 构造期强制：等长与集合内互斥（规格 3.2 的唯一写入通道）
    return writes


def assert_all_applied(
    applied: dict, idempotent: dict, skipped: dict, writes: list[Write]
) -> None:
    """5d 落地不变式：模型写入必须全部落地（applied 或 idempotent），不得 skip。"""
    landed = len(applied.get("z8aio/pcnnp", [])) + len(idempotent.get("z8aio/pcnnp", []))
    if landed != len(writes) or skipped.get("z8aio/pcnnp"):
        raise RuntimeError(
            f"pcnnp layer must land all {len(writes)} model writes, got {landed} "
            "applied/idempotent with skipped entries (unconditional layer)"
        )


def pcnnp_report(
    writes: list[Write], selection: dict[str, str] | None = None
) -> dict:
    """report.json 的 pcnnp 段：来源、钉版、逐模型 body 哈希与差异字节数。"""
    use_legacy_models = selection is None and MODELS is not _DEFAULT_MODELS
    norm = None if use_legacy_models else normalize_selection(selection)
    entries = []
    for w in sorted(writes, key=lambda w: w.tag):
        key = w.tag.split(":", 1)[1]
        if use_legacy_models:
            spec = MODELS[key]
        else:
            assert norm is not None
            spec = _spec_from_category(CATEGORIES[key], norm[key])
        diff = sum(1 for a, b in zip(w.old, w.new) if a != b)
        entries.append(
            {
                "key": key,
                "label": spec.label,
                "file": spec.file,
                "record_offset": hex(spec.offset),
                "body_offset": hex(spec.offset + spec.header),
                "body_bytes": spec.body,
                "body_sha256": hashlib.sha256(w.new).hexdigest(),
                "diff_bytes": diff,
            }
        )
    return {
        "source": SOURCE,
        "pinned_commit": SUBMODULE_PIN,
        "applied": bool(writes),
        "models": entries,
    }