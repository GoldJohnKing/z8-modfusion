"""扩展拍摄菜单库持久化修复：剔除 spaf 对两条原厂 DS 条目的劫持。

根因（2026-12-14 逆向定位，证据链见 docs/analysis/extbank-persistence.md）：

- 原厂「扩展拍摄菜单库」（Extended Menu Banks，照片/视频拍摄菜单共享的
  ON/OFF）是 DS 条目 0x0200054B（DS 组 5 条目 0x4B，条目表 0x4400A5C0 每条
  0x18 字节，条目 197 位于 0x4400B838）。它的持久存储是 0xA03D481C8，落在原厂
  序列化表（0x44DC2E68 起 218 个 {RAM 地址, 大小} 区段）的保存范围内；开关的
  全部读写都经 DS 引擎（0x41012C84 → 0x4101553C）按条目表的 storage 字段解析。
- spaf v36-lite 的 patches-lite.json 里有 4 条「carrier」数据字补丁
  （carrier_photo_storage / carrier_photo_aux / carrier_video_storage /
  carrier_video_aux），把条目 0x0200054B 的 storage 从 0xA03D481C8 改指
  0xA02A60670、默认模板从 0x4402E3F0 改指 0x44ECB670；同手法把条目
  0x02001D76（照片侧）的 storage/模板改指 0xA02A6066C / 0x44ECB66C。
  上游文档把这 4 个字称为「早期尝试的遗留、无害」，这是误判：它们不是孤立
  载体，而是两条真实原厂设置的条目表字段。
- 后果：开关的一切读写落在初始化段的易失影子位上（每次开机被 0x4016138C 的
  模板拷贝覆盖，且不在序列化表保存范围内）。会话内显示 ON，关机保存的是从未
  被写过的真存储（恒 0），再开机后开关回 OFF——与真机症状一致。条目
  0x02001D76 的持久化同样被破坏。

处置（两步，缺一不可）：

1. drop_carrier_repoints()：从 spaf 层剔除上述 4 条补丁，让两个条目的
   storage/模板字段保持原厂值（底座与原厂在此逐字节相同，剔除即恢复）。
2. neutralize_toggle_stub()：spaf 保存桩（arena+0x3E0）会用「借用 id」
   （照片 0x02001D76 / 视频 0x0200054B）把掩码字当设置值记录进原生设置事务
   （acquire 0x41014524 → record 0x4101438C → push 0x41014200）。剔除重定向
   之后若保留该事务，勾选切换就会把掩码值（0x5FF/0x6F1 等）写进真开关的存储。
   本函数把桩内的 acquire 调用替换为 mov x0, xzr：acquire 恒返回 NULL，桩内
   cbz x0 即跳过 record/push，栈帧保持平衡，行刷新与返回路径不动。
   spaf 自身的持久化不受影响：掩码由切换处理直接写入 0xA03D49D08/0C
   （序列化表 0xA03D49D04 区段覆盖），随正常关机的整块保存落盘；上游
   04-test-record.md 的 v29（载体派发）与 v30（设置事务）两次尝试均失败，
   v34 起把掩码挪进设置块空隙才取得持久化——事务从来不是持久化的来源。
"""

from __future__ import annotations

import dataclasses
import struct

from .harvest.spaf import SpafLayer, UnitPlacement
from .writeset import Write

VA_BASE = 0x40160000

# ---- 被劫持的两条原厂 DS 条目（条目表 0x4400A5C0，每条 0x18 字节） ----
# 条目 = {u32 type, u32 len, u64 storage, u64 defaults_template}
EXTBANK_ITEM_ENTRY_VA = 0x4400B838  # DS 0x0200054B（扩展拍摄菜单库开关），组 5 条目 0x4B
PHOTO_ITEM_ENTRY_VA = 0x44013788  # DS 0x02001D76（照片侧条目），组 0x1D 条目 0x76
ITEM_TABLE_VA = 0x4400A5C0
ITEM_ENTRY_LEN = 0x18

# spaf patches-lite.json 里需要剔除的 4 条补丁（tag 即上游 name）
CARRIER_PATCH_TAGS = (
    "carrier_photo_storage",
    "carrier_photo_aux",
    "carrier_video_storage",
    "carrier_video_aux",
)
# 各补丁的写入值（用于上游漂移检测：上游若改写这些字节，剔除逻辑必须报错）
CARRIER_NEW_BYTES = {
    "carrier_photo_storage": bytes.fromhex("6c06a6020a000000"),  # 0xA02A6066C
    "carrier_photo_aux": bytes.fromhex("6cb6ec44"),  # 0x44ECB66C
    "carrier_video_storage": bytes.fromhex("7006a6020a000000"),  # 0xA02A60670
    "carrier_video_aux": bytes.fromhex("70b6ec44"),  # 0x44ECB670
}
# 剔除后必须回归的原厂字段值（照片条目 / 视频条目各两字段）
STOCK_ITEM_FIELDS = {
    PHOTO_ITEM_ENTRY_VA: (
        bytes.fromhex("f402d7030a000000"),  # storage 0xA03D702F4
        bytes.fromhex("c4930344"),  # defaults 0x440393C4
    ),
    EXTBANK_ITEM_ENTRY_VA: (
        bytes.fromhex("c881d4030a000000"),  # storage 0xA03D481C8
        bytes.fromhex("f0e30244"),  # defaults 0x4402E3F0
    ),
}

# ---- spaf 保存桩（arena 单元内，上游坐标 +0x3E0，116 B） ----
TOGGLE_STUB_ARENA_OFF = 0x3E0
ACQUIRE_BL_STUB_OFF = 0x44  # 桩内 bl 0x41014524（acquire）相对桩首的偏移
SETTINGS_ACQUIRE_VA = 0x41014524  # 原厂设置事务 acquire
MOV_X0_XZR = 0xAA1F03E0  # mov x0, xzr（acquire 恒失败 → cbz x0 跳过 record/push）


def drop_carrier_repoints(spaf: SpafLayer) -> tuple[SpafLayer, list[Write]]:
    """剔除 spaf 层的 4 条 carrier 重定向补丁，返回 (新层, 被剔除的 4 条 Write)。

    剔除数必须恰为 4、tag 必须恰为 CARRIER_PATCH_TAGS、且各条 new 值必须与
    CARRIER_NEW_BYTES 一致（上游漂移即报错，不静默放行）。
    """
    dropped: list[Write] = []
    kept: list[Write] = []
    for w in spaf.patches:
        if w.tag in CARRIER_PATCH_TAGS:
            if w.new != CARRIER_NEW_BYTES[w.tag]:
                raise RuntimeError(
                    f"carrier patch {w.tag} bytes drifted from the documented "
                    f"repoint: expected {CARRIER_NEW_BYTES[w.tag].hex()} got {w.new.hex()}"
                )
            dropped.append(w)
        else:
            kept.append(w)
    got_tags = {w.tag for w in dropped}
    if len(dropped) != len(CARRIER_PATCH_TAGS) or got_tags != set(CARRIER_PATCH_TAGS):
        missing = sorted(set(CARRIER_PATCH_TAGS) - got_tags)
        raise RuntimeError(
            f"expected exactly the {len(CARRIER_PATCH_TAGS)} carrier patches "
            f"{CARRIER_PATCH_TAGS}, missing {missing}"
        )
    return dataclasses.replace(spaf, patches=kept), dropped


def _decode_bl(word: int, va: int) -> int | None:
    if (word & 0xFC000000) != 0x94000000:
        return None
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return va + imm * 4


def neutralize_toggle_stub(spaf: SpafLayer) -> tuple[SpafLayer, dict]:
    """把保存桩的 acquire 调用替换为 mov x0, xzr，返回 (新层, 记录信息)。

    仅当该字确为「bl → 原厂设置事务 acquire 0x41014524」时替换；换窗重编码
    后目标不变（acquire 是未搬移的原厂代码），故对重定位前后同样成立。
    """
    arena = spaf.units["arena"]
    off = TOGGLE_STUB_ARENA_OFF + ACQUIRE_BL_STUB_OFF
    if off + 4 > len(arena.data):
        raise RuntimeError(f"arena unit too small for stub site at +{off:#x}")
    word = struct.unpack_from("<I", arena.data, off)[0]
    target = _decode_bl(word, arena.va + off)
    if target != SETTINGS_ACQUIRE_VA:
        raise RuntimeError(
            f"toggle stub acquire site at arena+{off:#x} does not bl "
            f"{hex(SETTINGS_ACQUIRE_VA)}: word {word:08x} -> {hex(target) if target else None}"
        )
    new_data = bytearray(arena.data)
    struct.pack_into("<I", new_data, off, MOV_X0_XZR)
    units = dict(spaf.units)
    units["arena"] = UnitPlacement(arena.name, arena.file_offset, arena.va, bytes(new_data))
    info = {
        "arena_off": hex(off),
        "va": hex(arena.va + off),
        "old_word": hex(word),
        "new_word": hex(MOV_X0_XZR),
    }
    return dataclasses.replace(spaf, units=units), info


def assert_extbank_integrity(image: bytes, stock: bytes, spaf: SpafLayer) -> None:
    """终检：两个条目表字段与原厂一致；保存桩的 acquire 位已是 mov x0, xzr。"""
    for entry_va, (storage_bytes, defaults_bytes) in STOCK_ITEM_FIELDS.items():
        off = entry_va - VA_BASE
        fields = (
            bytes(image[off + 8 : off + 16]),
            bytes(image[off + 16 : off + 20]),
        )
        if fields != (storage_bytes, defaults_bytes):
            raise RuntimeError(
                f"DS item entry at {hex(entry_va)} diverges from stock: "
                f"storage/defaults {tuple(f.hex() for f in fields)} != "
                f"({storage_bytes.hex()}, {defaults_bytes.hex()})"
            )
        if bytes(stock[off : off + 0x18]) != bytes(image[off : off + 0x18]):
            raise RuntimeError(
                f"DS item entry at {hex(entry_va)} differs from stock in unexpected bytes"
            )
    arena = spaf.units["arena"]
    off = TOGGLE_STUB_ARENA_OFF + ACQUIRE_BL_STUB_OFF
    word = struct.unpack_from("<I", image, arena.file_offset + off)[0]
    if word != MOV_X0_XZR:
        raise RuntimeError(
            f"toggle stub acquire site at arena+{off:#x} is not mov x0, xzr: {word:08x}"
        )
