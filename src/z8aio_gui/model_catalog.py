"""主体识别模型评测说明目录与上游中文对比图清单。

数据来源于上游仓库 YCX81/expeed7-models（提交 ba7270a）的 README.zh-CN.md
与 benchmarks/ 目录。供 scripts/build_gui_data.py 生成 model-info.json，
并供 GUI 第一步页面的模型选择器与悬浮评测卡片读取。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from z8aio.pcnnp import CATEGORIES

MODEL_INFO_SCHEMA = "z8-modfusion-model-info/v1"
MODEL_INFO_FILENAME = "model-info.json"
OVERVIEW_IMAGE = "ipu_5models_benchmark.png"

# 上游 7 张中文评测图表：(仓库相对路径, 暂存到 benchmarks/ 的文件名)。
BENCHMARK_SOURCES: tuple[tuple[str, str], ...] = (
    (
        "refs/expeed7-models/benchmarks/charts/ipu_5models_benchmark.png",
        "ipu_5models_benchmark.png",
    ),
    (
        "refs/expeed7-models/benchmarks/visuals/cmp_01_bird_744_birdnp.png",
        "cmp_01_bird_744_birdnp.png",
    ),
    (
        "refs/expeed7-models/benchmarks/visuals/cmp_02_airplane_754.png",
        "cmp_02_airplane_754.png",
    ),
    (
        "refs/expeed7-models/benchmarks/visuals/cmp_03_people_700.png",
        "cmp_03_people_700.png",
    ),
    (
        "refs/expeed7-models/benchmarks/visuals/cmp_04_animal_740.png",
        "cmp_04_animal_740.png",
    ),
    (
        "refs/expeed7-models/benchmarks/visuals/cmp_05_vehicle_750.png",
        "cmp_05_vehicle_750.png",
    ),
    (
        "refs/expeed7-models/benchmarks/visuals/cmp_07_bird_pose_v4.png",
        "cmp_07_bird_pose_v4.png",
    ),
)
BENCHMARK_FILES: tuple[str, ...] = tuple(staged for _rel, staged in BENCHMARK_SOURCES)

# 上游 refs/expeed7-models 提交 ba7270a 中 7 张中文 PNG 的 SHA-256。
BENCHMARK_EXPECTED: dict[str, str] = {
    "ipu_5models_benchmark.png": (
        "632e31e2b69ddbe89533a7a554f948842d1c346aa7c03e35938c84261743b880"
    ),
    "cmp_01_bird_744_birdnp.png": (
        "8f446b7365f71921cdb7d9f357f42450fd985643b0f73c9bd31f0a2581b7c73c"
    ),
    "cmp_02_airplane_754.png": (
        "b0c9a6a68d3eb9c4dd5957971b5b51b0be9ebb1bd5f0924bd5e465051981bdbd"
    ),
    "cmp_03_people_700.png": (
        "b84c0542caad52bc64b7e9b763c303fc8e659b20b81e15c495e36c9e9b8eb4f0"
    ),
    "cmp_04_animal_740.png": (
        "dc3db8f13c17a8f30d8b3c2be05c08300951b2634ad9241c9b874d3c78973551"
    ),
    "cmp_05_vehicle_750.png": (
        "e086186c36806f485c3a030ca5db8a88d10b83edfd9852a38c35eb27b35fd3b8"
    ),
    "cmp_07_bird_pose_v4.png": (
        "1654be078716cc2714cd126e41676d2fad56a1d2cb75c86264c2d5afac15718e"
    ),
}

# 9 个优化版 IPU 模型文件名与期望 SHA-256（来自 z8aio.pcnnp.CATEGORIES）。
MODEL_FILES: tuple[str, ...] = tuple(
    var.file
    for key in sorted(CATEGORIES)
    for var in CATEGORIES[key].variants.values()
    if var.file is not None
)
MODEL_EXPECTED: dict[str, str] = {
    var.file: var.file_sha256
    for key in sorted(CATEGORIES)
    for var in CATEGORIES[key].variants.values()
    if var.file is not None and var.file_sha256 is not None
}


@dataclass(frozen=True)
class VariantInfo:
    variant: str
    name: str
    summary: str
    scenarios: str
    metrics: tuple[str, ...]
    image: str | None


@dataclass(frozen=True)
class CategoryInfo:
    key: str
    label: str
    default_variant: str
    variants: dict[str, VariantInfo]


CATALOG: dict[str, CategoryInfo] = {
    "700": CategoryInfo(
        key="700",
        label="人物",
        default_variant="opt",
        variants={
            "stock": VariantInfo(
                variant="stock",
                name="原厂人物模型",
                summary="保留 Nikon Z8 C 3.11 原厂人物检测权重，不做替换。",
                scenarios="需要与原厂人像对焦行为完全一致，或排查优化模型差异时选用。",
                metrics=(
                    "常规 Clean mAP 0.288，高难四项均值 0.128",
                    "小目标 (<64px) mAP 0.007，暗光高 ISO mAP 0.080",
                    "零误报净帧率 92.3%，负样本每帧误报 0.105",
                ),
                image=None,
            ),
            "opt": VariantInfo(
                variant="opt",
                name="人物优化版 (PCNNP700，推荐)",
                summary="零额外推理延迟，重点提升暗光人脸、远景小人物检出并压低误报。",
                scenarios="日常人像、暗光高感、中远景全身或小脸抓拍。",
                metrics=(
                    "暗光高 ISO mAP 提升 +6.0 pp (0.080 到 0.140)，暗光人脸 AP 0.053 到 0.111",
                    "小目标 (<64px) 提升 2.6 倍 (0.007 到 0.019)，虚焦模糊 0.185 到 0.205",
                    "零误报净帧率 93.6%，负样本误报降低 17.3%，推理延迟增加 0.0 ms",
                ),
                image="cmp_03_people_700.png",
            ),
        },
    ),
    "740": CategoryInfo(
        key="740",
        label="动物",
        default_variant="opt",
        variants={
            "stock": VariantInfo(
                variant="stock",
                name="原厂动物模型",
                summary="保留 Nikon Z8 C 3.11 原厂动物检测权重，不做替换。",
                scenarios="需要与原厂动物侦测行为完全一致时选用。",
                metrics=(
                    "常规 Clean mAP 0.489，高难四项均值 0.145",
                    "小目标 (<64px) mAP 0.010，暗光高 ISO mAP 0.023",
                    "零误报净帧率 90.0%，负样本每帧误报 0.114",
                ),
                image=None,
            ),
            "opt": VariantInfo(
                variant="opt",
                name="动物优化版 (PCNNP740，推荐)",
                summary="零额外推理延迟，大幅增强暗光与远景小动物检出，并减少误报。",
                scenarios="宠物、野生动物、暗光林地与中远距离追焦。",
                metrics=(
                    "常规 Clean mAP 提升 +8.4 pp (0.489 到 0.574)，动物身体 AP 0.175 到 0.411",
                    "暗光高 ISO 提升 +15.5 pp (0.023 到 0.177)，小目标 (<64px) 提升 9.2 倍",
                    "零误报净帧率 95.5%，负样本误报降低 2.1 倍，推理延迟增加 0.0 ms",
                ),
                image="cmp_04_animal_740.png",
            ),
        },
    ),
    "744": CategoryInfo(
        key="744",
        label="鸟类",
        default_variant="v4",
        variants={
            "stock": VariantInfo(
                variant="stock",
                name="原厂鸟类模型",
                summary="保留 Nikon Z8 C 3.11 原厂鸟类检测权重，不做替换。",
                scenarios="需要与原厂鸟类侦测行为完全一致时选用。",
                metrics=(
                    "常规 CUB Body AP 0.076，Head AP 0.453，Eye30 0.378",
                    "小鸟 (<64px) AF 起锁 20.0%，暗光高 ISO Eye30 0.253",
                    "非鸟零误报净帧率 59.0%，负样本每帧误报 0.940",
                ),
                image=None,
            ),
            "v4": VariantInfo(
                variant="v4",
                name="鸟类 V4 姿态均衡 (PCNNP744_V4，推荐)",
                summary="默认全能首选，兼顾难姿态鸟眼锁焦、小鸟起锁与取景纯净度。",
                scenarios="日常综合拍鸟、正面直视、缩颈停栖、暗羽鸟类与林地混合场景。",
                metrics=(
                    "总眼部 Eye30 全场第一 (0.5934)，正面双目 44.0%、缩颈鸟头 59.1%、暗羽眼部 79.7%",
                    "小鸟 (<64px) AF 起锁 49.0%，暗光 Eye30 0.606，遮挡 Eye30 0.734",
                    "2000 帧五工况负样本待机净帧 96.9%，AF-ON 零框净帧 90.0%，误报较原厂降 11.1 倍",
                ),
                image="cmp_07_bird_pose_v4.png",
            ),
            "v3_cal": VariantInfo(
                variant="v3_cal",
                name="鸟类 V3_CAL 极限锁眼 (PCNNP744_V3_CAL)",
                summary="基于 V3 按机身待机与 AF 阈值校准偏置，偏重单帧鸟眼吸附率。",
                scenarios="中近景特写、暗光或轻微运动模糊抓眼，希望入框后尽量锁住鸟眼。",
                metrics=(
                    "单帧 Eye30 最高：CUB 88.3%，暗光 69.6%，虚焦 64.7%，正面 47.2%",
                    "AF-ON 起锁门控净帧率 94.3%，AF-ON 零框净帧率 88.4%",
                    "待机净帧 94.2%，小鸟 (<64px) AF 起锁 42.5% (低于 V4 的 49.0%)",
                ),
                image="cmp_01_bird_744_birdnp.png",
            ),
            "v3": VariantInfo(
                variant="v3",
                name="鸟类 V3 极低误报 (PCNNP744_V3)",
                summary="极低误报专精版本，最大限度避免枯枝、芦苇与水波反光触发误框。",
                scenarios="极密林枯枝、杂乱前景，对误抓树枝零容忍的拍摄环境。",
                metrics=(
                    "非鸟纯净帧率 94.5%，负样本误报较原厂降低 14.5 倍 (0.940 到 0.065)",
                    "2000 帧五工况负样本待机净帧 98.3%，AF-ON 零框净帧 93.5%",
                    "对远距 (<64px) 小鸟 (起锁 41.5%) 与正面缩颈姿态偏保守",
                ),
                image="cmp_01_bird_744_birdnp.png",
            ),
            "v2": VariantInfo(
                variant="v2",
                name="鸟类 V2 远距高召回 (PCNNP744_V2)",
                summary="高召回版本，追求最远起追距离与极远小鸟检出能力。",
                scenarios="开阔天空飞版、极远距离猛禽或水鸟、背景干净的场景。",
                metrics=(
                    "极远小鸟 (<64px) AF 起锁 63.0%，远景难姿态起锁 54.7%，暗光鸟体 97.0%",
                    "常规 CUB Body AP 0.869，Head AP 0.640，Eye30 0.593",
                    "枯枝杂乱环境下误报较多 (AF-ON 零框净帧 74.5%，低于 V4 的 90.0%)",
                ),
                image="cmp_01_bird_744_birdnp.png",
            ),
        },
    ),
    "750": CategoryInfo(
        key="750",
        label="车辆",
        default_variant="cal",
        variants={
            "stock": VariantInfo(
                variant="stock",
                name="原厂车辆模型",
                summary="保留 Nikon Z8 C 3.11 原厂车辆检测权重，不做替换。",
                scenarios="需要与原厂车辆侦测行为完全一致时选用。",
                metrics=(
                    "常规 Clean mAP 0.161，高难四项均值 0.057",
                    "小目标 (<64px) mAP 0.006，暗光驾驶舱 AP 0.056",
                    "机身 950 阈值正常光照检出率 27.2%，空画面无误报率 99.2%",
                ),
                image=None,
            ),
            "cal": VariantInfo(
                variant="cal",
                name="车辆校准版 (PCNNP750_CAL，推荐)",
                summary="在优化版基础上按机身 950 阈值校准偏置，提升大中尺寸车辆检出。",
                scenarios="常规汽车、摩托、赛车跟拍以及视频 Auto 模式下的车辆侦测。",
                metrics=(
                    "机身 950 阈值正常光照检出率 47.6% (优化版 42.2%，原厂 27.2%)",
                    "欠曝 3 档检出率 23.7% (优化版 16.9%，原厂 0.5%)，无误报率 97.5%",
                    "五种条件平均检出约 +4.5 pp，误报仅增约 0.5 pp，推理延迟增加 0.0 ms",
                ),
                image="cmp_05_vehicle_750.png",
            ),
            "opt": VariantInfo(
                variant="opt",
                name="车辆优化版 (PCNNP750)",
                summary="未做机身偏置平移的原始优化版，略微偏向远景小车辆与更低误报。",
                scenarios="以远景小车为主，或希望保持极低空画面误报率时选用。",
                metrics=(
                    "暗光驾驶舱 AP 提升 +12.1 pp (0.056 到 0.176)，小目标提升 2.9 倍",
                    "虚焦与遮挡头盔 AP 从 0 提升至 0.071 / 0.056",
                    "机身 950 阈值正常光照检出率 42.2%，空画面无误报率 99.0%",
                ),
                image="cmp_05_vehicle_750.png",
            ),
        },
    ),
    "754": CategoryInfo(
        key="754",
        label="飞机",
        default_variant="opt",
        variants={
            "stock": VariantInfo(
                variant="stock",
                name="原厂飞机模型",
                summary="保留 Nikon Z8 C 3.11 原厂飞机检测权重，不做替换。",
                scenarios="需要与原厂飞机侦测行为完全一致时选用。",
                metrics=(
                    "常规 Clean mAP 0.441，高难四项均值 0.168",
                    "小目标 (<64px) mAP 0.002，暗光高 ISO mAP 0.116",
                    "常规座舱 AP 0.513，暗光座舱 AP 0.000",
                ),
                image=None,
            ),
            "opt": VariantInfo(
                variant="opt",
                name="飞机优化版 (PCNNP754，推荐)",
                summary="零额外推理延迟，显著增强暗光、远景小飞机与座舱锁定能力。",
                scenarios="航展、民航起降、傍晚暗光拍机与远距离天空追焦。",
                metrics=(
                    "常规 Clean mAP 提升 +9.4 pp (0.441 到 0.535)，座舱 AP 0.513 到 0.649",
                    "暗光高 ISO 提升 +21.8 pp (0.116 到 0.334)，暗光座舱 0.000 到 0.235",
                    "小目标 (<64px) 提升 27 倍 (0.002 到 0.049)，零误报净帧率 99.1%",
                ),
                image="cmp_02_airplane_754.png",
            ),
        },
    ),
}


def build_model_info_payload() -> dict:
    """将 CATALOG 序列化为可写入 model-info.json 的字典。"""
    categories_out: dict[str, dict] = {}
    for key in sorted(CATEGORIES):
        cat = CATALOG[key]
        variants_out: dict[str, dict] = {}
        for var_key in CATEGORIES[key].variants:
            info = cat.variants[var_key]
            variants_out[var_key] = {
                "variant": info.variant,
                "name": info.name,
                "summary": info.summary,
                "scenarios": info.scenarios,
                "metrics": list(info.metrics),
                "image": info.image,
            }
        categories_out[key] = {
            "key": cat.key,
            "label": cat.label,
            "default_variant": cat.default_variant,
            "variants": variants_out,
        }
    return {
        "schema": MODEL_INFO_SCHEMA,
        "overview_image": OVERVIEW_IMAGE,
        "categories": categories_out,
    }


def render_model_info_json() -> str:
    """生成规范化的 model-info.json 文本。"""
    return json.dumps(build_model_info_payload(), ensure_ascii=False, indent=2) + "\n"


def load_model_info(path: Path) -> dict:
    """读取并校验 model-info.json。"""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema") != MODEL_INFO_SCHEMA:
        raise ValueError(f"unsupported model-info schema in {path}")
    cats = payload.get("categories")
    if not isinstance(cats, dict) or set(cats.keys()) != set(CATEGORIES.keys()):
        raise ValueError(f"model-info categories mismatch in {path}")
    for key, cat in CATEGORIES.items():
        cat_info = cats[key]
        variants = cat_info.get("variants") if isinstance(cat_info, dict) else None
        if not isinstance(variants, dict) or set(variants.keys()) != set(cat.variants.keys()):
            raise ValueError(f"model-info variants mismatch for category {key} in {path}")
        if variants["stock"].get("image") is not None:
            raise ValueError(f"stock variant for category {key} must have image=None")
    return payload