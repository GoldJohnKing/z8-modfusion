"""对焦优化模型文字说明目录。

数据来源于上游仓库 YCX81/expeed7-models（提交 2b7dc26）的 README.zh-CN.md。
供 scripts/build_gui_data.py 生成 model-info.json，并供 GUI 第一步页面的
模型选择器与问号文字说明卡片读取。说明卡片只显示文字，不包含图片。

类别、版本、默认版本和文件事实以 z8aio.catalog 为准（它读 rules/card-assets.json），
这里只写说明文字。TRUNK1 的说明和署名直接取自 z8aio.catalog，不在这里再写一遍。
tests/test_gui_data.py 把这张表与 z8aio.catalog 逐类交叉比对。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from z8aio.catalog import CATEGORIES, Attribution, Variant

MODEL_INFO_SCHEMA = "z8-modfusion-model-info/v3"
MODEL_INFO_FILENAME = "model-info.json"

_UPSTREAM_AUTHOR = Attribution(
    author="YCX81",
    community="GitHub",
    project="expeed7-models",
    url="https://github.com/YCX81/expeed7-models",
)


@dataclass(frozen=True)
class VariantInfo:
    variant: str
    name: str
    summary: str
    scenarios: str
    metrics: tuple[str, ...]
    # 社区作者版本的署名（D18）：z8aio.catalog 的 Attribution，其余版本是 None。
    attribution: object | None = None


@dataclass(frozen=True)
class CategoryInfo:
    key: str
    label: str
    default_variant: str
    variants: dict[str, VariantInfo]


@dataclass(frozen=True)
class CategoryGroup:
    key: str
    title: str
    description: str
    categories: tuple[str, ...]


MODEL_GROUPS: tuple[CategoryGroup, ...] = (
    CategoryGroup(
        key="subject",
        title="主体识别模型",
        description="各类对焦主体的识别模型，替换固件里的原厂权重",
        categories=("700", "740", "744", "74r", "750", "754"),
    ),
    CategoryGroup(
        key="object",
        title="对象分类模型",
        description="自动模式下的对象类型检测模型，替换固件里的原厂权重",
        categories=("qdata_ani", "qdata_veh"),
    ),
    CategoryGroup(
        key="focus",
        title="AI 对焦增强模型",
        description=(
            "副路高清与眼部精修模型，固件里没有原厂对应，功能启停在相机的"
            " Z8 扩展设置 → 对焦策略里（副路高清加速、飞鸟主路模型、Wave2 眼部/防树枝）"
        ),
        categories=("bird_c2", "m1u", "face_c2", "birdnp"),
    ),
    CategoryGroup(
        key="face",
        title="VIP 人脸优先模型",
        description=(
            "指定人脸识别与人体续追模型，功能启停在相机的 Z8 扩展设置 →"
            " 人脸优先与注册里（优先模式，默认关闭）"
        ),
        categories=("facenp", "a1a", "land5", "bodynp"),
    ),
)


def _upstream_variant(variant_key: str) -> VariantInfo:
    """说明和署名取自 z8aio.catalog 的版本（TRUNK1）：文字不再写第二遍。"""
    data: Variant = CATEGORIES["744"].variants[variant_key]
    assert data.description is not None and data.attribution is not None
    assert data.file is not None
    file_stem = data.file.split("/")[-1].rsplit(".", 1)[0]
    tag = variant_key.upper()
    return VariantInfo(
        variant=variant_key,
        name=f"鸟类 {tag} ({file_stem})",
        summary=data.description,
        scenarios="鸟类主体检测，拍鸟时选用。",
        metrics=("上游仓库没有单独列出这个版本的完整测试数据。",),
        attribution=data.attribution,
    )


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
            ),
        },
    ),
    "744": CategoryInfo(
        key="744",
        label="鸟类",
        # 默认版本是 V4（上游选型指引的默认全能档），与 z8aio.catalog 的默认版本一致。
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
            ),
            "v4": VariantInfo(
                variant="v4",
                name="鸟类 V4 姿态均衡 (PCNNP744_V4，推荐)",
                summary="全能均衡版本，兼顾难姿态鸟眼锁焦、小鸟起锁与取景纯净度。",
                scenarios="日常综合拍鸟、正面直视、缩颈停栖、暗羽鸟类与林地混合场景。",
                metrics=(
                    "总眼部 Eye30 全场第一 (0.5934)，正面双目 44.0%、缩颈鸟头 59.1%、暗羽眼部 79.7%",
                    "小鸟 (<64px) AF 起锁 49.0%，暗光 Eye30 0.606，遮挡 Eye30 0.734",
                    "2000 帧五工况负样本待机净帧 96.9%，AF-ON 零框净帧 90.0%，误报较原厂降 11.1 倍",
                ),
            ),
            "v5_1": VariantInfo(
                variant="v5_1",
                name="鸟类 V5_1 硬负样本强化 (PCNNP744_V5_1)",
                summary="硬负样本强化档，负样本净帧与野外召回强。上游新增，未实机验证。",
                scenarios="野外杂乱背景的拍鸟场景，想要更干净的待机画面时试用。",
                metrics=(
                    "Neg800 负样本待机净帧 94.9%，AF-ON 净帧 89.4%",
                    "野外召回 2,510/2,963",
                    "上游新增档位，没有本项目或真机的验证记录",
                ),
            ),
            "v5_384": VariantInfo(
                variant="v5_384",
                name="鸟类 V5_384 高清蒸馏 (PCNNP744_V5_384)",
                summary="高清蒸馏档，林鸟与小鸟召回增强，上游建议配合眼部确认。未实机验证。",
                scenarios="林鸟、小鸟为主的场景，可配合 BIRDNP 眼部精修试用。",
                metrics=(
                    "林鸟子集 B6 召回 80.2%，小鸟 B5 48.11",
                    "RawIpuExecutor 逐位一致 (0-bit 差异)",
                    "上游新增档位，没有本项目或真机的验证记录",
                ),
            ),
            "trunk1": _upstream_variant("trunk1"),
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
            ),
        },
    ),
    "74r": CategoryInfo(
        key="74r",
        label="飞鸟主路雷达",
        default_variant="radar1",
        variants={
            "radar1": VariantInfo(
                variant="radar1",
                name="飞鸟主路雷达 RADAR1 (PCNNP744_RADAR1)",
                summary=(
                    "TRUNK1 的 BA2 安全校准版。文件放在卡上后，相机内可在"
                    "「稳健单路」与「高召回雷达」间切换。"
                ),
                scenarios="飞版小鸟、极小鸟与远距搜索，配合 BIRD_C2 双 NPU 复核。",
                metrics=(
                    "9,749 帧 1.132 亿个 FP16 头输出 0 个危险越界，RawIpuExecutor 逐位一致",
                    "小鸟 Top-1 235/355，极小鸟 (12-32px) Top-1 50/103",
                    "枯枝单眼误报 0",
                ),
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
            ),
        },
    ),
    "qdata_ani": CategoryInfo(
        key="qdata_ani",
        label="自动模式动物",
        default_variant="v2",
        variants={
            "stock": VariantInfo(
                variant="stock",
                name="原厂动物模型",
                summary="保留 Nikon Z8 C 3.11 原厂 QData Animal 权重，不做替换。",
                scenarios="需要与原厂 Auto 模式动物与鸟类检测行为完全一致，或排查优化模型差异时选用。",
                metrics=(
                    "常规 Clean F1 44.7%（检出率 61.0%），小目标 (<64px) F1 12.8%",
                    "暗光 F1 0.7%，INT16 溢出回绕 4,444",
                    "零误报净帧率 87.3%，负样本每帧误报 0.137",
                ),
            ),
            "v1": VariantInfo(
                variant="v1",
                name="动物 V1 (QDATA_ANI)",
                summary="优化自动模式动物与鸟类检测，提升小目标、暗光与遮挡场景检出，并消除 INT16 溢出。",
                scenarios="Auto 模式日常拍摄，需要比原厂更稳的动物与鸟类检测时选用。",
                metrics=(
                    "常规 Clean F1 53.7%（检出率 70.6%），小目标 F1 提升 3.46 倍",
                    "暗光 F1 19.8%（提升 27.9 倍），CUB 鸟眼召回 81.3%",
                    "零误报净帧率 95.0%，INT16 溢出回绕 0",
                ),
            ),
            "cal": VariantInfo(
                variant="cal",
                name="动物 CAL (QDATA_ANI_CAL)",
                summary="基于 V1 按 Auto 950 与 Animal 900/800 机身阈值校准存在性偏置，改善无目标画面误报。",
                scenarios="沿用 V1 且希望减少无动物画面误触发时选用；离线测量，尚未在相机上实测。",
                metrics=(
                    "正常光照检出 42.8% / 纯净帧 95.8%（V1 为 39.7% / 97.0%）",
                    "欠曝 3 档检出 23.5% / 纯净帧 89.2%（V1 为 18.8% / 95.5%）",
                    "相对 V1 提升幅度不大，默认仍推荐 V2",
                ),
            ),
            "v2": VariantInfo(
                variant="v2",
                name="动物 V2 (QDATA_ANI_V2，推荐)",
                summary="默认推荐。降低天空小飞机被误判为鸟，提升非目标纯净度，建议与车辆 V2 成对使用。",
                scenarios="Auto 模式综合拍摄，尤其关注飞机追焦、动物与鸟类检出时选用。",
                metrics=(
                    "常规 Clean F1 55.0%（检出率 71.6%），非目标零误报净帧率 97.3%",
                    "天空小飞机误判鸟框降低 7.75 倍（62 降到 8），INT16 溢出回绕 0",
                    "与 QDATA_VEH_V2 成对使用时 Auto 端到端飞机锁定率由 54.9% 提升到 71.8%",
                ),
            ),
        },
    ),
    "qdata_veh": CategoryInfo(
        key="qdata_veh",
        label="自动模式车辆",
        default_variant="v2",
        variants={
            "stock": VariantInfo(
                variant="stock",
                name="原厂车辆模型",
                summary="保留 Nikon Z8 C 3.11 原厂 QData Vehicle 权重，不做替换。",
                scenarios="需要与原厂 Auto 模式车辆检测行为完全一致，或排查优化模型差异时选用。",
                metrics=(
                    "常规 Clean F1 19.0%（检出率 35.6%），小目标 (<64px) F1 1.7%",
                    "暗光 F1 0.7%，INT16 溢出回绕 2,529",
                    "零误报净帧率 96.7%，负样本每帧误报 0.033",
                ),
            ),
            "v1": VariantInfo(
                variant="v1",
                name="车辆 V1 (QDATA_VEH)",
                summary="优化自动模式车辆检测，提升小目标与暗光检出，并消除 INT16 溢出。",
                scenarios="Auto 模式日常车辆拍摄，需要比原厂更高的车辆检出率时选用。",
                metrics=(
                    "常规 Clean F1 34.6%（检出率 59.9%），小目标 F1 提升 16.1 倍",
                    "暗光 F1 19.3%（提升 40.1 倍），零误报净帧率 95.3%",
                    "INT16 溢出回绕 0",
                ),
            ),
            "cal": VariantInfo(
                variant="cal",
                name="车辆 CAL (QDATA_VEH_CAL)",
                summary="基于 V1 按 Auto 950 机身阈值校准存在性偏置，减少空画面车辆框。",
                scenarios="沿用 V1 且 Auto 模式空画面出现车辆框时选用；离线测量，尚未在相机上实测。",
                metrics=(
                    "正常光照检出 36.1% / 纯净帧 98.8%（V1 为 64.2% / 80.5%）",
                    "欠曝 3 档检出 19.9% / 纯净帧 97.8%（V1 为 51.6% / 82.2%）",
                    "侧重压低空画面误报，日常推荐 V2",
                ),
            ),
            "v2": VariantInfo(
                variant="v2",
                name="车辆 V2 (QDATA_VEH_V2，推荐)",
                summary="默认推荐。增强车辆与飞机检测，减少飞机被误判为汽车，建议与动物 V2 成对使用。",
                scenarios="Auto 模式综合拍摄，尤其关注飞机、远景小目标与暗光车辆时选用。",
                metrics=(
                    "常规 Clean F1 35.0%（检出率 58.1%），小目标 F1 提升 18.0 倍",
                    "飞机 F1 94.7%，天空小飞机 F1 72.2%，汽车误报降低 6 倍",
                    "与 QDATA_ANI_V2 成对使用时 Auto 端到端飞机锁定率由 54.9% 提升到 71.8%",
                ),
            ),
        },
    ),
    "bird_c2": CategoryInfo(
        key="bird_c2",
        label="飞鸟高清",
        default_variant="v5",
        variants={
            "v5": VariantInfo(
                variant="v5",
                name="飞鸟高清 V5 (BIRD_C2_V5_BC2U，推荐)",
                summary="生产主力鸟类 Core 2 复核器与自适应裁切，上游的实机验证生产配对。",
                scenarios="飞鸟双路高清放大与双 NPU 复核，配雷达或稳健主路（仅照片模式）。",
                metrics=(
                    "上游标注为实机验证的生产配对（搭配 RADAR1 / V4）",
                    "384×256 输入，BC2U 头",
                    "功能启停：Z8 扩展设置 → 对焦策略 → 副路高清加速",
                ),
            ),
            "v6": VariantInfo(
                variant="v6",
                name="飞鸟高清 V6 (BIRD_C2_V6_BC2U)",
                summary="更新版本的鸟类 Core 2 复核器。",
                scenarios="同 V5，想要上游更新的复核器时选用（仅照片模式）。",
                metrics=(
                    "上游实机数据：15.5 ms / 每秒 27.9 帧",
                    "负样本净帧 85.1% / 85.0%，五重门禁 0-LSB",
                    "功能启停：Z8 扩展设置 → 对焦策略 → 副路高清加速",
                ),
            ),
            "v4l_576": VariantInfo(
                variant="v4l_576",
                name="飞鸟高清轻量版 (BIRD_V4L_576_V1)",
                summary="1.10 MiB 轻量 576×384 规格，速度与体积的折中。",
                scenarios="在意卡上空间或想要更轻量复核器时选用（仅照片模式）。",
                metrics=(
                    "上游实机数据：27.6 ms / 每秒 22.9 帧，实机 GT 眼部领先 25.7% / 26.0%",
                    "1.10 MiB 文件，五重门禁 0-LSB",
                    "功能启停：Z8 扩展设置 → 对焦策略 → 副路高清加速",
                ),
            ),
        },
    ),
    "m1u": CategoryInfo(
        key="m1u",
        label="自动主体高清",
        default_variant="m1u480_v3",
        variants={
            "m1u480_v3": VariantInfo(
                variant="m1u480_v3",
                name="自动主体高清 M1U480_V3 (M1U480_V3.BIN，推荐)",
                summary="480×320 高清统一自动主体副 NPU，56 通道覆盖动物、车辆与飞机。",
                scenarios="照片模式自动主体侦测的高清副路（自动/动物/车辆）。",
                metrics=(
                    "上游标注实机验证：C 4.71 的 30 Hz 主动流水线，五重门禁 0-LSB",
                    "固件加载器先找 M1U384.BIN，没有它才用 M1U480.BIN",
                    "功能启停：Z8 扩展设置 → 对焦策略 → 副路高清加速",
                ),
            ),
            "m1u384": VariantInfo(
                variant="m1u384",
                name="自动主体高清 M1U384 (M1U384.BIN)",
                summary="384×256 标准规格的统一自动主体副 NPU。固件优先加载这个卡名。",
                scenarios="同 M1U480_V3，想要标准分辨率规格时选用。",
                metrics=(
                    "384×256 输入，56 通道，M1U3 头",
                    "与 M1U480.BIN 是同一功能位的二选一：两个文件都在卡上时只用这个",
                    "功能启停：Z8 扩展设置 → 对焦策略 → 副路高清加速",
                ),
            ),
            "v4l_auto_576": VariantInfo(
                variant="v4l_auto_576",
                name="自动主体高清轻量版 (V4L_AUTO_576_V1)",
                summary="1.10 MiB 轻量 576×384 规格，投放为 M1U480.BIN。",
                scenarios="在意卡上空间的自动主体副路。",
                metrics=(
                    "1.10 MiB 文件，上游标注 0 硬件违规、五重门禁 0-LSB",
                    "BC2U 头，运行期文件名是 M1U480.BIN",
                    "功能启停：Z8 扩展设置 → 对焦策略 → 副路高清加速",
                ),
            ),
        },
    ),
    "face_c2": CategoryInfo(
        key="face_c2",
        label="人物高清",
        default_variant="v2",
        variants={
            "v2": VariantInfo(
                variant="v2",
                name="人物高清 V2 (FACE_C2_384_V2)",
                summary="照片与视频的人物远景、小脸、交错场景高清变焦副 NPU。",
                scenarios="人像模式的远景与小脸高清放大（照片与视频）。",
                metrics=(
                    "3,345 张负样本：待机净帧 99.4%，AF-ON 净帧 98.3%",
                    "退化强化版，五重门禁 0-LSB",
                    "功能启停：Z8 扩展设置 → 对焦策略 → 副路高清加速",
                ),
            ),
        },
    ),
    "birdnp": CategoryInfo(
        key="birdnp",
        label="鸟眼精修",
        default_variant="v2",
        variants={
            "v2": VariantInfo(
                variant="v2",
                name="鸟眼精修 V2 (BIRDNP_V2)",
                summary="Wave 2 鸟眼亚像素精修与树枝误报过滤，96×96 双尺度。",
                scenarios="飞鸟眼部的二级精修与防树枝误报（Wave 2）。",
                metrics=(
                    "全 736/736 通道 pcs≤16，0 回绕",
                    "级联 744 V2 时小鸟眼中位误差 6.50 px 到 2.40 px；级联 V3 时非鸟净帧 94.5% 到 96.0%",
                    "功能启停：Z8 扩展设置 → 对焦策略 → Wave2 眼部/防树枝",
                ),
            ),
        },
    ),
    "facenp": CategoryInfo(
        key="facenp",
        label="VIP 人脸识别",
        default_variant="v4",
        variants={
            "v4": VariantInfo(
                variant="v4",
                name="VIP 人脸识别 V4 (FACENP_V4)",
                summary="96×96 128-D 指定人脸识别加 5 点眼部精定位，退化强化版。",
                scenarios="VIP 人脸优先的注册人脸识别与眼部精定位（照片与视频）。",
                metrics=(
                    "全 736/736 通道 pcs≤16，NEON 0-LSB 一致",
                    "升级时上游建议核验旧人脸库迁移（本项目首次分发，无旧库）",
                    "功能启停：Z8 扩展设置 → 人脸优先与注册 → 优先模式",
                ),
            ),
            "v3_pcs16": VariantInfo(
                variant="v3_pcs16",
                name="VIP 人脸识别 V3_PCS16 (FACENP_V3_PCS16)",
                summary="上游文档的默认档：96×96 128-D 指定人脸识别加 5 点精定位。",
                scenarios="同 V4，偏好上游文档默认档时选用。",
                metrics=(
                    "全 736/736 通道 pcs≤16，Q7 与浮点余弦 0.99965",
                    "Rank-1 100%（上游测试集）",
                    "功能启停：Z8 扩展设置 → 人脸优先与注册 → 优先模式",
                ),
            ),
        },
    ),
    "a1a": CategoryInfo(
        key="a1a",
        label="人脸 CPU 兜底",
        default_variant="v2",
        variants={
            "v2": VariantInfo(
                variant="v2",
                name="人脸 CPU 兜底 V2 (FACEMDL_A1A_V2)",
                summary="全模式 CPU 人脸识别兜底与双模型交叉复核，退化强化版。",
                scenarios="无 NPU 辅路场景的人脸识别兜底，灰区候选二次复核。",
                metrics=(
                    "2,048 个输出 0-LSB，C 与 NEON 一致",
                    "退化强化版",
                    "功能启停：随人脸优先与人物模式启用",
                ),
            ),
        },
    ),
    "land5": CategoryInfo(
        key="land5",
        label="人脸关键点",
        default_variant="v2",
        variants={
            "v2": VariantInfo(
                variant="v2",
                name="人脸关键点 V2 (LAND5MDL_V2)",
                summary="5 点人脸关键点对齐（VIP 人脸注册流程用），退化强化版。",
                scenarios="人脸注册与识别的关键点对齐。",
                metrics=(
                    "15 项退化工况全部获胜，0-LSB",
                    "48×48 输入，超轻量（0.32 MMACs）",
                    "功能启停：随人脸优先与注册启用",
                ),
            ),
        },
    ),
    "bodynp": CategoryInfo(
        key="bodynp",
        label="人体续追",
        default_variant="compact89k",
        variants={
            "compact89k": VariantInfo(
                variant="compact89k",
                name="人体续追 COMPACT89K (BODYMDL_V1_COMPACT89K)",
                summary="Slot 3 常驻人体躯干 Re-ID 续追（实机验证），照片与视频人物模式用。",
                scenarios="人物主体的躯体续追与多人场景的 VIP 提权。",
                metrics=(
                    "89.6 KiB、3.04 MMACs、NEON 约 6.7 ms，实机余弦 0.9954",
                    "固件给这个模型只预留 124 KiB，标准 142 KiB 档装不下",
                    "功能启停：随人脸优先与人物模式启用",
                ),
            ),
        },
    ),
}


# 每个类别在下拉和说明卡片里的显示顺序：默认版本在前，版本新的在前，同一版本的校准版在
# 普通版之前，原厂最后（仅 replacement 类别）。与 z8aio.catalog 里各类别的版本顺序相同，
# tests/test_gui_data.py 比对。
VARIANT_ORDER: dict[str, tuple[str, ...]] = {
    "700": ("opt", "stock"),
    "740": ("opt", "stock"),
    "744": ("v4", "v5_1", "v5_384", "trunk1", "v3_cal", "v3", "v2", "stock"),
    "74r": ("radar1",),
    "750": ("cal", "opt", "stock"),
    "754": ("opt", "stock"),
    "qdata_ani": ("v2", "cal", "v1", "stock"),
    "qdata_veh": ("v2", "cal", "v1", "stock"),
    "bird_c2": ("v5", "v6", "v4l_576"),
    "m1u": ("m1u480_v3", "m1u384", "v4l_auto_576"),
    "face_c2": ("v2",),
    "birdnp": ("v2",),
    "facenp": ("v4", "v3_pcs16"),
    "a1a": ("v2",),
    "land5": ("v2",),
    "bodynp": ("compact89k",),
}


def ordered_variants(category_key: str) -> tuple[str, ...]:
    """返回该类别从上到下的版本键顺序。"""
    return VARIANT_ORDER[category_key]


def _check_variant_order(category_key: str, cat: CategoryInfo) -> tuple[str, ...]:
    """校验顺序表是版本集合的排列且默认版本排在第一项。"""
    order = VARIANT_ORDER.get(category_key, ())
    if set(order) != set(cat.variants) or len(order) != len(cat.variants):
        raise ValueError(
            f"variant order invalid for category {category_key}: "
            "not a permutation of the variants"
        )
    if order[0] != cat.default_variant:
        raise ValueError(
            f"variant order invalid for category {category_key}: "
            "default variant is not first"
        )
    return order


def build_model_info_payload() -> dict:
    """将 CATALOG 序列化为可写入 model-info.json 的字典。"""
    categories_out: dict[str, dict] = {}
    for key in sorted(CATEGORIES):
        cat = CATALOG[key]
        order = _check_variant_order(key, cat)
        variants_out: dict[str, dict] = {}
        for var_key in order:
            info = cat.variants[var_key]
            variants_out[var_key] = {
                "variant": info.variant,
                "name": info.name,
                "summary": info.summary,
                "scenarios": info.scenarios,
                "metrics": list(info.metrics),
                "attribution": (
                    None
                    if info.attribution is None
                    else {
                        "author": info.attribution.author,
                        "community": info.attribution.community,
                        "project": info.attribution.project,
                        "url": info.attribution.url,
                    }
                ),
            }
        categories_out[key] = {
            "key": cat.key,
            "label": cat.label,
            "default_variant": cat.default_variant,
            "variants": variants_out,
        }
    return {
        "schema": MODEL_INFO_SCHEMA,
        "groups": [
            {
                "key": group.key,
                "title": group.title,
                "description": group.description,
                "categories": list(group.categories),
            }
            for group in MODEL_GROUPS
        ],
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
        _check_variant_order(key, cat)
    groups = payload.get("groups")
    if not isinstance(groups, list):
        raise TypeError(f"model-info groups missing in {path}")
    expected = [(g.key, g.title, list(g.categories)) for g in MODEL_GROUPS]
    got = []
    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get("categories"), list):
            raise TypeError(f"model-info groups invalid in {path}")
        got.append((group.get("key"), group.get("title"), group.get("categories")))
    if got != expected:
        raise ValueError(f"model-info groups mismatch in {path}")
    return payload
