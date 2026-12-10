"""spaf v36-lite 层收取：解析上游数据文件为统一写入集。

数据源（只读）：refs/z8-single-point-subject-detection @ v36-lite 的 data/。
应用语义镜像上游 tools/build_v36lite.py：
  1) spans 无条件写入；
  2) core_lite 放 0x40000（上游断言该区 stock 全零）；
  3) hooks 逐条：当前值已等于目标值则跳过（span 先写过的位点），否则前像断言后写入；
  4) arena 放 0x84000（断言 stock 全零）；
  5) patches 逐条幂等（已等于目标值跳过，否则前像断言后写入）。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from .. import fixtures
from ..writeset import PreimageError, Write

REPO_ROOT = Path(__file__).resolve().parents[3]
SPAF_DATA = REPO_ROOT / "refs" / "z8-single-point-subject-detection" / "data"

VA_BASE = 0x40160000
SPAF_TARGET_SHA = "84c9b6f66dcd33dacfe89fe98ca61249df79e88c8d6b01cbdab727ac73df493f"
CORE_FILE_OFF = 0x40000
CORE_VA = 0x401A0000
ARENA_FILE_OFF = 0x84000
ARENA_VA = 0x401E4000

IDENTITY_TAGS = ("public_version", "identity_runtime", "identity_trailer")

# spaf 掩码字（photo/video）。上游文档称它们在 mask carrier gaps 里；实测它们位于 DS
# 组 0x0A 条目 0 的银行 1 存储 [0xA03D49D04,0xA03D49D24)（该条目 32 字节、6 个银行，
# 逐条目默认重填以银行 0 为参数），不是条目之间的空隙。标识符 DS_GAPS/ds_gaps 沿用
# 上游叫法，仅指这两个地址。
DS_GAPS = [0xA03D49D08, 0xA03D49D0C]


@dataclass
class UnitPlacement:
    name: str
    file_offset: int
    va: int
    data: bytes


@dataclass
class SpafLayer:
    units: dict[str, UnitPlacement]
    patches: list[Write]
    spans: list[Write]
    hooks: list[Write]
    ds_gaps: list[int] = field(default_factory=lambda: list(DS_GAPS))
    identity_sites: list[Write] = field(default_factory=list)

    def apply_to(self, img: bytearray) -> None:
        """按上游 build_v36lite.py 的次序与跳过规则应用到镜像。"""
        # 1) spans 无条件
        for w in self.spans:
            img[w.offset : w.offset + len(w.new)] = w.new
        # 2) core（断言目标区全零）
        core = self.units["core"]
        region = bytes(img[core.file_offset : core.file_offset + len(core.data)])
        if any(region):
            raise PreimageError(
                f"core target region not zero at {hex(core.file_offset)}"
            )
        img[core.file_offset : core.file_offset + len(core.data)] = core.data
        # 3) hooks：同值跳过 / 前像断言
        for h in self.hooks:
            cur = bytes(img[h.offset : h.offset + len(h.new)])
            if cur == h.new:
                continue
            if cur != h.old:
                raise PreimageError(
                    f"hook preimage differs @ VA {hex(h.offset + VA_BASE)} "
                    f"({h.tag}): expected {h.old.hex()} got {cur.hex()}"
                )
            img[h.offset : h.offset + len(h.new)] = h.new
        # 4) arena（断言目标区全零）
        arena = self.units["arena"]
        region = bytes(img[arena.file_offset : arena.file_offset + len(arena.data)])
        if any(region):
            raise PreimageError(
                f"arena target region not zero at {hex(arena.file_offset)}"
            )
        img[arena.file_offset : arena.file_offset + len(arena.data)] = arena.data
        # 5) patches：幂等
        for p in self.patches:
            cur = bytes(img[p.offset : p.offset + len(p.new)])
            if cur == p.new:
                continue
            if cur != p.old:
                raise PreimageError(
                    f"patch preimage differs @ VA {hex(p.offset + VA_BASE)} "
                    f"({p.tag}): expected {p.old.hex()} got {cur.hex()}"
                )
            img[p.offset : p.offset + len(p.new)] = p.new


def harvest_spaf(data_dir: Path = SPAF_DATA, stock: bytes | None = None) -> SpafLayer:
    """解析 v36-lite 数据文件。span 的 old 取 stock 同位字节（供后续前像比对）。"""
    if stock is None:
        stock = fixtures.ensure_stock_main().read_bytes()

    patches: list[Write] = []
    for p in json.loads((data_dir / "patches-lite.json").read_text())["patches"]:
        off = int(p["file_offset"], 16)
        patches.append(
            Write(
                offset=off,
                old=bytes.fromhex(p["old_hex"]),
                new=bytes.fromhex(p["new_hex"]),
                owner="spaf",
                tag=p["name"],
            )
        )

    spans: list[Write] = []
    for s in json.loads((data_dir / "af0447-spans-lite.json").read_text())["spans"]:
        off = int(s["file_offset"], 16)
        blob = bytes.fromhex(s["bytes"])
        spans.append(
            Write(
                offset=off,
                old=bytes(stock[off : off + len(blob)]),
                new=blob,
                owner="spaf",
                tag=s.get("purpose", "span"),
            )
        )

    hooks_doc = json.loads((data_dir / "core-lite-hooks.json").read_text())
    core = (data_dir / "core_lite.bin").read_bytes()
    if len(core) != hooks_doc["code_bytes"] or _sha(core) != hooks_doc["code_sha256"]:
        raise RuntimeError("core_lite.bin length/SHA mismatch")
    hooks: list[Write] = []
    for h in hooks_doc["hooks"]:
        off = int(h["va"], 16) - VA_BASE
        hooks.append(
            Write(
                offset=off,
                old=bytes.fromhex(h["before"]),
                new=bytes.fromhex(h["after"]),
                owner="spaf",
                tag=h.get("symbol", h["va"]),
            )
        )

    units = {
        "core": UnitPlacement("core", CORE_FILE_OFF, CORE_VA, core),
        "arena": UnitPlacement("arena", ARENA_FILE_OFF, ARENA_VA, (data_dir / "arena_v35.bin").read_bytes()),
    }

    identity = [w for w in patches if w.tag in IDENTITY_TAGS]
    return SpafLayer(units=units, patches=patches, spans=spans, hooks=hooks, identity_sites=identity)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
