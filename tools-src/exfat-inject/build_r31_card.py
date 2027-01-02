#!/usr/bin/env python3
"""纯 Python 合规 exFAT 虚拟卡制作与校验脚本。

exfat_put_tree 的算法移植自 YCX81 的上游仓库在提交 ee81d180 里的 run_nofenestra_qemu.py
（当时在该仓库的 research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/verify_nf/
下，第 101 到 214 行）。那个上游仓库在 2026-12-22 作为子模块离开本仓库（计划丙，设计 D33），
本脚本不再读它。移植时修补了三项边界条件：
1. 0 字节文件条目：len(val) == 0 时设 first_cluster = 0、Stream Extension
   flags = 0x01 且不分配数据簇（符合 exFAT 规范 7.6.6 节，避免 fsck.exfat 报错）。
2. 目标目录已存在时（例如 blank-card.raw 自带 CUSTOM_SOUND/）：直接合并进既有
   目录簇，不重复追加同名根目录项。
3. 同一次调用收到的目录项里，两个名字 upper() 之后相同（例如 sub 与 SUB）即拒绝
   写入并抛 ValueError，不再静默合并。

每张生成的虚拟卡均经两项硬门禁验收：
- 提取 MBR 首分区执行 fsck.exfat -n -v，必须返回退出码 0；
- 调用 refs/z8-qemu-ycx81/lab/exfat_card.py 核对目录结构、文件大小与逐文件 SHA-256。

目录树的键是顶层目录名。键是空串时，条目直接写进存储卡根目录（预设 root-safe 的 SAFE.FLAG）。
"""

from __future__ import annotations

import argparse
import contextlib
import errno
import hashlib
import importlib.util
import io
import json
import math
import os
import shutil
import stat
import struct
import subprocess
import tempfile
import wave
import zlib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
Z8Q_LAB = REPO_ROOT / "refs" / "z8-qemu-ycx81" / "lab"
DEFAULT_TEMPLATE = REPO_ROOT / "build" / "cards" / "blank-card.raw"
DEFAULT_OUT_DIR = REPO_ROOT / "build" / "cards"
# fen-legacy-r17 预设的六个 r17 文件（R17_LEGACY_FILES）随 2026-12-22 离开本仓库的上游子模块一起来，
# 仓库里不再有它们（计划丙，设计 D33）。预设从调用方指定的目录读这六个文件：命令行的 --r17-legacy-dir，
# 或直接设置本变量。两者都没有时预设报 FileNotFoundError。
R17_LEGACY_DIR: Path | None = None
R17_LEGACY_FILES = (
    "STARTUP-Z8.0",
    "filmsim.wlm",
    "livephoto.wlm",
    "lut.wlm",
    "portrait.wlm",
    "slotcard.wlm",
)

_EXFAT_ILLEGAL_CHARS = frozenset('\\/:*?"<>|')

TreeDict = dict[str, "bytes | bytearray | TreeDict"]


def _check_regular_or_symlink_target(src_resolved: Path, dst: Path) -> os.stat_result | None:
    """检查目标路径类型，拒绝非普通文件/符号链接目标，并防覆盖源模板自身。"""
    try:
        dst_st = dst.lstat()
    except FileNotFoundError:
        return None
    mode = dst_st.st_mode
    if not (stat.S_ISREG(mode) or stat.S_ISLNK(mode)):
        raise ValueError(f"refusing to overwrite non-regular target: {dst}")
    try:
        dst_target = dst.resolve(strict=True)
    except (OSError, RuntimeError):
        dst_target = None
    if dst_target is not None and (
        dst_target == src_resolved or os.path.samefile(src_resolved, dst_target)
    ):
        raise ValueError(f"refusing to copy card onto itself: {src_resolved}")
    return dst_st


def sparse_copy_card(src: Path, dst: Path, *, overwrite: bool = True) -> Path:
    """稀疏复制 8 GiB 虚拟卡镜像，保留空洞不膨胀磁盘占用。"""
    src = Path(src)
    dst = Path(dst)
    if not src.is_file():
        raise FileNotFoundError(f"missing template card: {src}")
    src_resolved = src.resolve()
    dst_st = _check_regular_or_symlink_target(src_resolved, dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if overwrite and dst_st is not None:
        dst.unlink()
    with src.open("rb", buffering=0) as fsrc, dst.open("xb") as fdst:
        size = src.stat().st_size
        fdst.truncate(size)
        if hasattr(os, "SEEK_DATA"):
            pos = 0
            try:
                while pos < size:
                    try:
                        start = os.lseek(fsrc.fileno(), pos, os.SEEK_DATA)
                    except OSError as exc:
                        if exc.errno == errno.ENXIO:
                            return dst
                        raise
                    end = min(size, os.lseek(fsrc.fileno(), start, os.SEEK_HOLE))
                    fsrc.seek(start)
                    fdst.seek(start)
                    left = end - start
                    while left:
                        chunk = fsrc.read(min(left, 1 << 20))
                        if not chunk:
                            raise EOFError(f"short read copying template card: {src}")
                        fdst.write(chunk)
                        left -= len(chunk)
                    pos = end
                return dst
            except OSError as exc:
                if exc.errno not in (errno.EINVAL, errno.ENOTSUP):
                    raise
        fsrc.seek(0)
        fdst.seek(0)
        shutil.copyfileobj(fsrc, fdst, 1 << 20)
    return dst


def _validate_exfat_name(name: str) -> bytes:
    """校验 exFAT 目录项文件名并返回其 UTF-16LE 编码字节。"""
    if not isinstance(name, str) or not name or name in (".", ".."):
        raise ValueError(f"invalid exFAT entry name: {name!r}")
    for ch in name:
        if ord(ch) < 0x20 or ch in _EXFAT_ILLEGAL_CHARS:
            raise ValueError(f"illegal character {ch!r} in exFAT entry name: {name!r}")
    utf16 = name.encode("utf-16le")
    code_units = len(utf16) // 2
    if not (1 <= code_units <= 255):
        raise ValueError(
            f"exFAT entry name UTF-16 length must be 1..255 code units "
            f"(got {code_units}): {name!r}"
        )
    return utf16


def _join(prefix: str, name: str) -> str:
    """目录树里的路径：prefix 是空串（存储卡根目录）时就是 name 本身。"""
    return f"{prefix}/{name}" if prefix else name


def _exfat_name_hash(name: str) -> int:
    h = 0
    for b in name.upper().encode("utf-16le"):
        h = ((h << 15) | (h >> 1)) & 0xFFFF
        h = (h + b) & 0xFFFF
    return h


def _exfat_entry_set(
    name: str,
    attr: int,
    cluster: int,
    size: int,
    *,
    flags: int | None = None,
) -> bytes:
    """构造合规 exFAT 目录项集（0x85 + 0xC0 + 0xC1*）并计算 16 位校验和。

    当写入 0 字节普通文件（attr 无 0x10 且 size == 0）时，自动强制
    cluster = 0、Stream Extension flags = 0x01（AllocationPossible=1, NoFatChain=0）。
    """
    utf16 = _validate_exfat_name(name)
    code_units = len(utf16) // 2
    is_dir = bool(attr & 0x10)
    if not is_dir and size == 0:
        if flags is not None and flags != 0x01:
            raise ValueError(
                f"zero-byte exFAT file {name!r} requires flags=0x01, got {flags:#x}"
            )
        cluster = 0
        eff_flags = 0x01
    else:
        eff_flags = 0x03 if flags is None else flags

    chunks = [utf16[i : i + 30] for i in range(0, len(utf16), 30)]
    e0 = bytearray(32)
    e0[0] = 0x85
    e0[1] = 1 + len(chunks)
    struct.pack_into("<H", e0, 4, attr)
    ts = struct.pack("<I", (46 << 25) | (11 << 21) | (24 << 16) | (12 << 11))
    e0[8:12] = ts
    e0[12:16] = ts
    e0[16:20] = ts

    e1 = bytearray(32)
    e1[0] = 0xC0
    e1[1] = eff_flags
    e1[3] = code_units
    struct.pack_into("<H", e1, 4, _exfat_name_hash(name))
    struct.pack_into("<QIIQ", e1, 8, size, 0, cluster, size)

    rows = [e0, e1]
    for enc in chunks:
        r = bytearray(32)
        r[0] = 0xC1
        r[2 : 2 + len(enc)] = enc
        rows.append(r)

    blob = bytearray(b"".join(bytes(r) for r in rows))
    chk = 0
    for idx, b in enumerate(blob):
        if idx in (2, 3):
            continue
        chk = ((chk << 15) | (chk >> 1)) & 0xFFFF
        chk = (chk + b) & 0xFFFF
    struct.pack_into("<H", blob, 2, chk)
    return bytes(blob)


def _scan_dir_entries(buf: bytes) -> tuple[dict[str, dict], int]:
    """扫描单簇目录表，返回 (大写名 -> 元数据字典, 首个 0x00 空闲槽偏移)。"""
    entries: dict[str, dict] = {}
    i = 0
    n = len(buf)
    while i + 32 <= n:
        kind = buf[i]
        if kind == 0x00:
            return entries, i
        if kind == 0x85:
            sec = buf[i + 1]
            end = i + 32 * (sec + 1)
            if sec < 2 or end > n or buf[i + 32] != 0xC0:
                raise ValueError(f"corrupt exFAT file entry set at offset {i}")
            name_len = buf[i + 35]
            name_bytes = b"".join(
                buf[o + 2 : o + 32]
                for o in range(i + 64, end, 32)
                if buf[o] == 0xC1
            )
            name = name_bytes[: name_len * 2].decode("utf-16le")
            entries[name.upper()] = {
                "name": name,
                "offset": i,
                "attr": struct.unpack_from("<H", buf, i + 4)[0],
                "flags": buf[i + 33],
                "first_cluster": struct.unpack_from("<I", buf, i + 52)[0],
                "size": struct.unpack_from("<Q", buf, i + 56)[0],
            }
            i = end
        else:
            i += 32
    return entries, i


def exfat_put_tree(card_path: Path, top_dirname: str, tree: TreeDict) -> dict:
    """向整盘 MBR+exFAT 虚拟卡写入目录树。

    支持空目录、0 字节文件与既有目录合并；同一次调用内名字 upper() 之后相同的目录项
    视为重复，抛 ValueError。全树校验、分配和目录项构造全部无错完成后才一次性落盘，
    中途抛异常时不改写原卡任何字节。
    """
    # top_dirname 是空串时，tree 里的条目直接写进存储卡根目录。
    if top_dirname:
        _validate_exfat_name(top_dirname)
    card_path = Path(card_path)
    file_size = card_path.stat().st_size
    with card_path.open("r+b") as f:
        f.seek(0)
        mbr = f.read(512)
        if len(mbr) != 512 or mbr[510:512] != b"\x55\xaa":
            raise ValueError(f"not an MBR virtual card: {card_path}")
        if mbr[0x1C2] != 0x07:
            raise ValueError(
                f"invalid MBR partition 1 type ({mbr[0x1C2]:#x}, expected 0x07): {card_path}"
            )
        start_lba, part_secs = struct.unpack_from("<II", mbr, 0x1C6)
        if start_lba < 1 or part_secs == 0:
            raise ValueError(
                f"invalid MBR partition 1 ({start_lba}, {part_secs}): {card_path}"
            )
        part = start_lba * 512
        part_end = (start_lba + part_secs) * 512
        if part_end > file_size:
            raise ValueError(
                f"MBR partition 1 exceeds file size ({part_end} > {file_size}): {card_path}"
            )

        f.seek(part)
        vbr = f.read(512)
        if (
            len(vbr) != 512
            or vbr[3:11] != b"EXFAT   "
            or vbr[510:512] != b"\x55\xaa"
        ):
            raise ValueError(f"partition 1 is not exFAT: {card_path}")
        if not (9 <= vbr[108] <= 12) or (vbr[108] + vbr[109] > 25):
            raise ValueError(
                f"unsupported exFAT shift geometry ({vbr[108]}, {vbr[109]}): {card_path}"
            )
        _, _, heap, cluster_count, root = struct.unpack_from("<IIIII", vbr, 80)
        ss = 1 << vbr[108]
        sc = ss << vbr[109]
        if cluster_count == 0 or not (2 <= root < cluster_count + 2):
            raise ValueError(f"invalid exFAT cluster geometry: {card_path}")
        if part + heap * ss + cluster_count * sc > part_end:
            raise ValueError(f"exFAT cluster heap exceeds partition: {card_path}")

        def co(cluster: int) -> int:
            return part + heap * ss + (cluster - 2) * sc

        pending_writes: list[tuple[int, bytes]] = []
        staged_clusters: dict[int, bytes] = {}

        def stage_write(offset: int, payload: bytes) -> None:
            pending_writes.append((offset, payload))
            staged_clusters[offset] = payload

        def read_cluster(cluster: int) -> bytearray:
            off = co(cluster)
            if off in staged_clusters:
                return bytearray(staged_clusters[off])
            f.seek(off)
            buf = f.read(sc)
            if len(buf) != sc:
                raise EOFError(f"short read at cluster {cluster} of {card_path}")
            return bytearray(buf)

        rd_buf = read_cluster(root)
        bm = None
        i = 0
        while i < sc and rd_buf[i] != 0:
            if rd_buf[i] == 0x81:
                bm = struct.unpack_from("<IQ", rd_buf, i + 20)
            i += 32
        if bm is None:
            raise ValueError(f"no exFAT allocation bitmap found in {card_path}")
        fc, blen = bm
        if not (2 <= fc < cluster_count + 2):
            raise ValueError(f"invalid exFAT allocation bitmap cluster {fc}: {card_path}")
        if blen == 0 or blen > sc or blen * 8 < cluster_count:
            raise ValueError(
                f"unsupported exFAT allocation bitmap length {blen} (cluster_size={sc}): {card_path}"
            )
        f.seek(co(fc))
        bitmap = bytearray(f.read(blen))
        if len(bitmap) != blen:
            raise EOFError(f"short read reading exFAT allocation bitmap in {card_path}")
        nxt = 2

        def _is_free(start: int, n: int) -> bool:
            return all(
                not (bitmap[(start + k - 2) // 8] & (1 << ((start + k - 2) % 8)))
                for k in range(n)
            )

        def _claim(start: int, n: int) -> int:
            nonlocal nxt
            for k in range(n):
                bitmap[(start + k - 2) // 8] |= 1 << ((start + k - 2) % 8)
            nxt = start + n
            return start

        def alloc(n: int) -> int:
            if n <= 0:
                raise ValueError("alloc cluster count must be >= 1")
            max_start = cluster_count + 2 - n
            if max_start < 2:
                raise RuntimeError(f"exFAT volume out of {n} contiguous free clusters")
            for c in range(nxt, max_start + 1):
                if _is_free(c, n):
                    return _claim(c, n)
            wrap_limit = min(nxt + n - 1, cluster_count + 2)
            for c in range(2, wrap_limit - n + 1):
                if _is_free(c, n):
                    return _claim(c, n)
            raise RuntimeError(f"exFAT volume out of {n} contiguous free clusters")

        summary: dict[str, int] = {}

        def write_children(
            dc: int,
            db: bytearray,
            existing: dict[str, dict],
            pos: int,
            entries: TreeDict,
            prefix: str,
        ) -> None:
            # exFAT 目录名不区分大小写。同一次调用收到的 entries 里，两个名字 upper()
            # 之后相同就是重复。盘上已有的目录（例如 CUSTOM_SOUND）记在 existing 里，
            # 不算重复，合并进既有目录仍然允许。
            seen_in_batch: set[str] = set()
            for name, val in entries.items():
                _validate_exfat_name(name)
                key = name.upper()
                if key in seen_in_batch:
                    raise ValueError(
                        f"duplicate entry {prefix}/{name}: another entry in the same batch "
                        f"has the same name after upper()"
                    )
                seen_in_batch.add(key)
                if isinstance(val, dict):
                    if key in existing:
                        info = existing[key]
                        if not (info["attr"] & 0x10) or info["size"] != sc:
                            raise ValueError(
                                f"cannot merge directory over existing entry {prefix}/{name}"
                            )
                        sub_dc = info["first_cluster"]
                        sub_buf = read_cluster(sub_dc)
                        sub_existing, sub_pos = _scan_dir_entries(sub_buf)
                        write_children(
                            sub_dc, sub_buf, sub_existing, sub_pos, val, _join(prefix, name)
                        )
                        continue
                    sub_dc = alloc(1)
                    sub_buf = bytearray(sc)
                    write_children(sub_dc, sub_buf, {}, 0, val, _join(prefix, name))
                    es = _exfat_entry_set(name, 0x10, sub_dc, sc)
                    new_info = {
                        "name": name,
                        "offset": pos,
                        "attr": 0x10,
                        "flags": 0x03,
                        "first_cluster": sub_dc,
                        "size": sc,
                    }
                else:
                    if not isinstance(val, (bytes, bytearray)):
                        raise TypeError(f"expected bytes for {prefix}/{name}")
                    if key in existing:
                        raise ValueError(f"duplicate file entry {prefix}/{name}")
                    if len(val) == 0:
                        # 修补 0 字节文件条目缺陷：不分配簇，cluster=0，flags=0x01
                        es = _exfat_entry_set(name, 0x20, 0, 0, flags=0x01)
                        first_c, eff_flags = 0, 0x01
                    else:
                        ncl = (len(val) + sc - 1) // sc
                        c = alloc(ncl)
                        payload = bytes(val)
                        pad = ncl * sc - len(payload)
                        if pad:
                            payload += b"\x00" * pad
                        pending_writes.append((co(c), payload))
                        es = _exfat_entry_set(name, 0x20, c, len(val), flags=0x03)
                        first_c, eff_flags = c, 0x03
                    new_info = {
                        "name": name,
                        "offset": pos,
                        "attr": 0x20,
                        "flags": eff_flags,
                        "first_cluster": first_c,
                        "size": len(val),
                    }
                    summary[_join(prefix, name)] = len(val)
                if pos + len(es) > sc:
                    raise RuntimeError(f"directory cluster full in {prefix}")
                db[pos : pos + len(es)] = es
                existing[key] = new_info
                pos += len(es)
            stage_write(co(dc), bytes(db))

        root_entries, root_end = _scan_dir_entries(rd_buf)
        if not top_dirname:
            # 存储卡根目录：条目接在根目录已有的条目集之后，不建新的顶层目录
            write_children(root, rd_buf, root_entries, root_end, tree, "")
            stage_write(co(root), bytes(rd_buf))
            top_dc = root
        else:
            top_key = top_dirname.upper()
            if top_key in root_entries:
                info = root_entries[top_key]
                if not (info["attr"] & 0x10) or info["size"] != sc:
                    raise ValueError(
                        f"root entry {top_dirname!r} already exists and is not a single-cluster dir"
                    )
                top_dc = info["first_cluster"]
                top_buf = read_cluster(top_dc)
                top_existing, top_pos = _scan_dir_entries(top_buf)
                write_children(top_dc, top_buf, top_existing, top_pos, tree, top_dirname)
            else:
                top_dc = alloc(1)
                top_buf = bytearray(sc)
                write_children(top_dc, top_buf, {}, 0, tree, top_dirname)
                es_top = _exfat_entry_set(top_dirname, 0x10, top_dc, sc)
                if root_end + len(es_top) > sc:
                    raise RuntimeError("root directory cluster full")
                rd_buf[root_end : root_end + len(es_top)] = es_top
                stage_write(co(root), bytes(rd_buf))

        pending_writes.append((co(fc), bytes(bitmap)))

        # 全树校验与构造全部通过后再一次性落盘
        for off, payload in pending_writes:
            f.seek(off)
            f.write(payload)

    return {
        "directory": top_dirname,
        "first_cluster": top_dc,
        "cluster_size": sc,
        "cluster_offset": co(top_dc),
        "files": summary,
    }


def _find_fsck_exfat() -> str:
    for candidate in ("/usr/sbin/fsck.exfat", "fsck.exfat"):
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
    raise RuntimeError("fsck.exfat not found (install exfatprogs)")


def verify_card_fsck(card_path: Path) -> str:
    """稀疏提取 MBR 首分区并执行 fsck.exfat -n -v，要求退出码 0。"""
    card_path = Path(card_path)
    file_size = card_path.stat().st_size
    with card_path.open("rb") as f:
        mbr = f.read(512)
        if len(mbr) != 512 or mbr[510:512] != b"\x55\xaa":
            raise ValueError(f"missing MBR signature: {card_path}")
        start_lba, part_secs = struct.unpack_from("<II", mbr, 0x1C6)
        if start_lba < 1 or part_secs == 0:
            raise ValueError(f"invalid MBR partition 1 ({start_lba}, {part_secs})")
        part_off = start_lba * 512
        part_len = part_secs * 512
    if part_off + part_len > file_size:
        raise ValueError(
            f"MBR partition 1 exceeds file size ({part_off + part_len} > {file_size}): {card_path}"
        )

    with tempfile.TemporaryDirectory(prefix="fsck-r31-") as td:
        vol_path = Path(td) / "part1.exfat"
        with card_path.open("rb", buffering=0) as fsrc, vol_path.open("xb") as fdst:
            fdst.truncate(part_len)
            end_limit = part_off + part_len
            copied_sparse = False
            if hasattr(os, "SEEK_DATA") and hasattr(os, "SEEK_HOLE"):
                pos = part_off
                try:
                    while pos < end_limit:
                        try:
                            start = os.lseek(fsrc.fileno(), pos, os.SEEK_DATA)
                        except OSError as exc:
                            if exc.errno == errno.ENXIO:
                                break
                            raise
                        if start >= end_limit:
                            break
                        end = min(end_limit, os.lseek(fsrc.fileno(), start, os.SEEK_HOLE))
                        fsrc.seek(start)
                        fdst.seek(start - part_off)
                        left = end - start
                        while left:
                            chunk = fsrc.read(min(left, 1 << 20))
                            if not chunk:
                                raise EOFError(
                                    f"short read extracting partition 1 from {card_path}"
                                )
                            fdst.write(chunk)
                            left -= len(chunk)
                        pos = end
                    copied_sparse = True
                except (AttributeError, OSError) as exc:
                    if isinstance(exc, OSError) and exc.errno not in (
                        errno.EINVAL,
                        errno.ENOTSUP,
                    ):
                        raise
            if not copied_sparse:
                fsrc.seek(part_off)
                fdst.seek(0)
                left = part_len
                while left:
                    chunk = fsrc.read(min(left, 1 << 20))
                    if not chunk:
                        raise EOFError(
                            f"short read extracting partition 1 from {card_path}"
                        )
                    fdst.write(chunk)
                    left -= len(chunk)

        fsck_bin = _find_fsck_exfat()
        proc = subprocess.run(
            [fsck_bin, "-n", "-v", str(vol_path)],
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"fsck.exfat -n -v failed (exit {proc.returncode}) for {card_path}:\n"
                f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
            )
        return proc.stdout.strip()


def verify_card_catalog(
    card_path: Path,
    expected_dirs: set[str],
    expected_files: dict[str, bytes],
) -> list[dict]:
    """用 refs/z8-qemu-ycx81/lab/exfat_card.py 的 catalog 与 extract_file 核对目录与逐文件哈希。"""
    reader = Z8Q_LAB / "exfat_card.py"
    if not reader.is_file():
        raise RuntimeError(
            f"missing {reader}: the refs/z8-qemu-ycx81 submodule is not checked out, "
            f"run `git submodule update --init` first"
        )
    card_path = Path(card_path)
    # lab 的 catalog 对不存在的卡返回空表，先要求卡是普通文件，核对才不会静默通过。
    if not card_path.is_file():
        raise ValueError(f"regular card file required: {card_path}")
    # reader 上面已确认是存在的 .py 文件，spec_from_file_location 对它总能给出 loader
    spec = importlib.util.spec_from_file_location("exfat_card", reader)
    exfat_card = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exfat_card)

    rows = exfat_card.catalog(card_path)
    by_path = {r["path"].upper(): r for r in rows}

    for d in sorted(expected_dirs):
        key = d.upper()
        if key not in by_path or not by_path[key]["directory"]:
            raise RuntimeError(f"missing expected directory {d!r} in {card_path}")
    for rel, want_bytes in sorted(expected_files.items()):
        key = rel.upper()
        if key not in by_path or by_path[key]["directory"]:
            raise RuntimeError(f"missing expected file {rel!r} in {card_path}")
        row = by_path[key]
        if row["size"] != len(want_bytes):
            raise RuntimeError(
                f"size mismatch for {rel!r}: got {row['size']}, want {len(want_bytes)}"
            )
        if len(want_bytes) == 0:
            # 0 字节文件不分配簇：cluster 为 0 且 NoFatChain 没有置位
            if row["cluster"] != 0 or row["no_fat_chain"]:
                raise RuntimeError(
                    f"zero-byte file {rel!r} has invalid cluster/flags: {row}"
                )
            continue
        # extract_file 每次调用都重新打开卡并重走一遍目录表，再把整个文件读进内存；本仓库的
        # 卡文件很小（毫秒级），文件数很大时才会慢。
        got = exfat_card.extract_file(card_path, row["path"])
        if hashlib.sha256(got).hexdigest() != hashlib.sha256(want_bytes).hexdigest():
            raise RuntimeError(f"SHA-256 mismatch reading back {rel!r} from {card_path}")

    injected_tops = {d.split("/", 1)[0].upper() for d in expected_dirs if d}
    expected_upper = {p.upper() for p in expected_dirs} | {
        p.upper() for p in expected_files
    }
    unexpected = [
        r["path"]
        for r in rows
        if r["path"].split("/", 1)[0].upper() in injected_tops
        and r["path"].upper() not in expected_upper
    ]
    if unexpected:
        raise RuntimeError(
            f"unexpected entries under injected directories {sorted(injected_tops)} "
            f"in {card_path}: {sorted(unexpected)}"
        )
    return rows


# ---- 样本文件生成（LUT / 测试 WAV / r17 既有 CFG）----


def make_warmfilm_3d_cube(grid: int = 9) -> bytes:
    """生成符合 r31 photo_catalog 2 MiB 上限与命名规则的 3D .cube 测试文件。"""
    if isinstance(grid, bool) or not isinstance(grid, int) or not (2 <= grid <= 33):
        raise ValueError(f"grid must be an integer in 2..33 (got {grid!r})")
    lines = [
        'TITLE "WarmFilm 3D Test"',
        f"LUT_3D_SIZE {grid}",
        "DOMAIN_MIN 0.0 0.0 0.0",
        "DOMAIN_MAX 1.0 1.0 1.0",
    ]
    denom = float(grid - 1)
    for bi in range(grid):
        b = bi / denom
        for gi in range(grid):
            g = gi / denom
            for ri in range(grid):
                r = ri / denom
                ro = min(1.0, max(0.0, r * 1.12 + g * 0.10 + 0.06))
                go = min(1.0, max(0.0, g * 0.96 + r * 0.05 + 0.02))
                bo = min(1.0, max(0.0, b * 0.72 - r * 0.06))
                lines.append(f"{ro:.6f} {go:.6f} {bo:.6f}")
    return ("\n".join(lines) + "\n").encode("ascii")


def make_test_wav(duration_s: float = 0.25, freq_hz: float = 1000.0) -> bytes:
    """生成符合 z8-card-wav 规格的测试 WAV（48 kHz、立体声、16-bit LE PCM、192 B 对齐）。"""
    if (
        isinstance(duration_s, bool)
        or not isinstance(duration_s, (int, float))
        or not math.isfinite(duration_s)
        or not (0.0 < duration_s <= 1.5)
    ):
        raise ValueError(
            f"duration_s must be finite and in (0, 1.5] (got {duration_s!r})"
        )
    if (
        isinstance(freq_hz, bool)
        or not isinstance(freq_hz, (int, float))
        or not math.isfinite(freq_hz)
        or not (0.0 < freq_hz < 24000.0)
    ):
        raise ValueError(
            f"freq_hz must be finite and in (0, 24000) (got {freq_hz!r})"
        )
    sample_rate = 48000
    # 1 帧 = 4 B（2 ch * 2 B）；48 帧 = 192 B，确保 PCM 字节数是 192 的整数倍且 <= 288,000 B
    frames = round(sample_rate * duration_s)
    frames = max(48, (frames // 48) * 48)
    pcm = bytearray(frames * 4)
    if len(pcm) > 288_000:
        raise ValueError(f"WAV PCM payload exceeds 288,000 B limit: {len(pcm)}")
    for i in range(frames):
        env = min(1.0, i / 240.0, (frames - 1 - i) / 240.0)
        val = round(12000.0 * env * math.sin(2.0 * math.pi * freq_hz * i / sample_rate))
        struct.pack_into("<hh", pcm, i * 4, val, val)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(pcm))
    return buf.getvalue()


def make_legacy_cfgs() -> dict[str, bytes]:
    """生成与 r17/r31 双槽 CRC32 编解码完全兼容的既有 *.CFG 样本。"""
    # 1. live-z8.0 (64 B, 'FLP1', live capture off)
    lp = bytearray(64)
    struct.pack_into("<4IQ4I", lp, 0, 0x31504C46, 1, 0x00080311, 64, 1, 0, 0, 0, 0)
    struct.pack_into("<I", lp, 60, zlib.crc32(lp[:60]) & 0xFFFFFFFF)

    # 2. FLMSIM0.CFG (64 B, 'ZFS1', default off)
    fs = bytearray(64)
    struct.pack_into("<IHHII", fs, 0, 0x3153465A, 1, 64, 1, 0)
    fs[18] = 2  # Z8_ZF_SIZE_DEFAULT = Medium
    fs[19] = 1  # Z8_ZF_BLUR_DEFAULT = Sharp
    fs[23] = 100  # Z8_FUJI_LUT_STRENGTH_DEFAULT
    struct.pack_into("<I", fs, 12, zlib.crc32(fs) & 0xFFFFFFFF)

    # 3. FXLUT0.CFG (32 B, 'ZLT1', default off)
    lt = bytearray(32)
    struct.pack_into("<IHHII", lt, 0, 0x31544C5A, 1, 32, 1, 0)
    struct.pack_into("<I", lt, 12, zlib.crc32(lt) & 0xFFFFFFFF)

    return {
        "live-z8.0": bytes(lp),
        "FLMSIM0.CFG": bytes(fs),
        "FXLUT0.CFG": bytes(lt),
    }


def _collect_expected(trees: dict[str, TreeDict]) -> tuple[set[str], dict[str, bytes]]:
    dirs: set[str] = set()
    files: dict[str, bytes] = {}

    def walk(prefix: str, node: TreeDict) -> None:
        if prefix:
            dirs.add(prefix)  # 空串是存储卡根目录，存储卡根目录本来就在，不列入要核对的目录
        for name, val in node.items():
            path = _join(prefix, name)
            if isinstance(val, dict):
                walk(path, val)
            else:
                files[path] = bytes(val)

    for top, subtree in trees.items():
        walk(top, subtree)
    return dirs, files


def build_card(
    output: Path,
    trees: dict[str, TreeDict],
    *,
    template: Path = DEFAULT_TEMPLATE,
    verify: bool = True,
) -> dict:
    """从空白模板卡稀疏复制到同目录临时文件，注入并验收通过后原子替换到 output。"""
    output = Path(output)
    template = Path(template)
    if not template.is_file():
        raise FileNotFoundError(f"missing template card: {template}")
    _check_regular_or_symlink_target(template.resolve(), output)

    output.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output.with_name(f".{output.name}.tmp.{os.getpid()}.{os.urandom(4).hex()}")
    try:
        sparse_copy_card(template, tmp_path, overwrite=False)
        injected = {}
        for top_dir, subtree in trees.items():
            injected[top_dir] = exfat_put_tree(tmp_path, top_dir, subtree)

        info: dict = {
            "card": str(output),
            "bytes": tmp_path.stat().st_size,
            "injected": injected,
        }
        if verify:
            info["fsck_stdout"] = verify_card_fsck(tmp_path)
            exp_dirs, exp_files = _collect_expected(trees)
            rows = verify_card_catalog(tmp_path, exp_dirs, exp_files)
            info["catalog_paths"] = [r["path"] for r in rows]
        with tmp_path.open("rb") as fh:
            info["sha256"] = hashlib.file_digest(fh, "sha256").hexdigest()
        os.replace(tmp_path, output)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            tmp_path.unlink()
        raise
    return info


def preset_trees(name: str) -> tuple[str, dict[str, TreeDict]]:
    """返回预设虚拟卡的默认文件名与注入目录树。"""
    if name == "fen-empty":
        return "fen-empty-r31.raw", {"FENESTRA": {}}
    if name == "fwext-empty":
        return "fwext-empty.raw", {"FWEXT": {}}
    if name == "fen-safe":
        return "fen-safe-r31.raw", {"FENESTRA": {"SAFE.FLAG": b"SAFE\n"}}
    if name == "fwext-safe":
        return "fwext-safe.raw", {"FWEXT": {"SAFE.FLAG": b"SAFE\n"}}
    if name == "root-safe":
        # 空串键：SAFE.FLAG 在存储卡根目录（设计 D32 的三个位置之一）
        return "root-safe.raw", {"": {"SAFE.FLAG": b"SAFE\n"}}
    if name == "fen-legacy-r17":
        fen: TreeDict = {}
        if R17_LEGACY_DIR is None:
            raise FileNotFoundError(
                "the fen-legacy-r17 preset needs the six r17 files "
                f"{R17_LEGACY_FILES}; they left this repository with their upstream "
                "submodule on 2026-12-22, so pass --r17-legacy-dir DIR with a directory "
                "that holds them"
            )
        for fname in R17_LEGACY_FILES:
            src = R17_LEGACY_DIR / fname
            if not src.is_file():
                raise FileNotFoundError(f"missing r17 legacy file: {src}")
            fen[fname] = src.read_bytes()
        fen.update(make_legacy_cfgs())
        return "fen-legacy-r17.raw", {"FENESTRA": fen}
    if name == "v5-lut":
        return "v5-lut-r31.raw", {"FENESTRA": {"WarmFilm.cube": make_warmfilm_3d_cube(9)}}
    if name == "v7-wav":
        return "v7-wav-r31.raw", {
            "FENESTRA": {},
            "CUSTOM_SOUND": {"test_shutter.wav": make_test_wav()},
        }
    raise ValueError(f"unknown preset: {name}")


ALL_PRESETS = (
    "fen-empty",
    "fwext-empty",
    "fen-safe",
    "fwext-safe",
    "root-safe",
    "fen-legacy-r17",
    "v5-lut",
    "v7-wav",
)


def _insert_rel_path(trees: dict[str, TreeDict], dest_rel: str, data: bytes) -> None:
    parts = [p for p in dest_rel.replace("\\", "/").split("/") if p]
    if len(parts) < 2:
        raise ValueError(f"destination path must include top directory and filename: {dest_rel!r}")
    top = parts[0]
    cur = trees.setdefault(top, {})
    for part in parts[1:-1]:
        nxt = cur.get(part)
        if nxt is None:
            nxt = {}
            cur[part] = nxt
        elif not isinstance(nxt, dict):
            raise ValueError(f"path conflict at {part!r} in {dest_rel!r}")
        cur = nxt
    cur[parts[-1]] = data


def main(argv: list[str] | None = None) -> int:
    global R17_LEGACY_DIR
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--preset",
        choices=(*ALL_PRESETS, "all"),
        help=f"生成预置基准模板卡（all 一次生成全部 {len(ALL_PRESETS)} 张）",
    )
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--output", type=Path, help="单卡输出路径（自定义模式或覆写单个预设路径）")
    ap.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    ap.add_argument(
        "--r17-legacy-dir",
        type=Path,
        help="fen-legacy-r17 预设读六个 r17 文件的目录（STARTUP-Z8.0 与五个 .wlm）",
    )
    ap.add_argument("--empty-fenestra", action="store_true", help="自定义模式：创建空 FENESTRA/ 目录")
    ap.add_argument("--safe-flag", action="store_true", help="自定义模式：写入 FENESTRA/SAFE.FLAG")
    ap.add_argument(
        "--add-file",
        action="append",
        default=[],
        metavar="DEST_PATH=SRC_PATH",
        help="自定义模式：注入文件，例如 FENESTRA/WarmFilm.cube=path/to/WarmFilm.cube",
    )
    ap.add_argument("--no-verify", action="store_true", help="跳过 fsck.exfat 与 catalog 验收")
    args = ap.parse_args(argv)
    if args.r17_legacy_dir is not None:
        R17_LEGACY_DIR = args.r17_legacy_dir

    if args.preset is not None and (
        args.empty_fenestra or args.safe_flag or args.add_file
    ):
        ap.error(
            "--preset cannot be combined with --empty-fenestra, --safe-flag, or --add-file"
        )

    results = []
    if args.preset == "all":
        if args.output is not None:
            ap.error("--output cannot be combined with --preset all")
        # 先取出全部预设的目录树，再开始写卡：任何一个预设缺输入（例如 fen-legacy-r17 的
        # 六个 r17 文件）时一张卡都不写
        plans = [(pname, *preset_trees(pname)) for pname in ALL_PRESETS]
        for _pname, fname, trees in plans:
            results.append(
                build_card(
                    args.out_dir / fname,
                    trees,
                    template=args.template,
                    verify=not args.no_verify,
                )
            )
    elif args.preset is not None:
        fname, trees = preset_trees(args.preset)
        out_path = args.output if args.output is not None else (args.out_dir / fname)
        results.append(
            build_card(out_path, trees, template=args.template, verify=not args.no_verify)
        )
    else:
        if args.output is None:
            ap.error("specify --preset or --output")
        trees: dict[str, TreeDict] = {}
        if args.empty_fenestra or args.safe_flag:
            trees.setdefault("FENESTRA", {})
        if args.safe_flag:
            trees["FENESTRA"]["SAFE.FLAG"] = b"SAFE\n"
        for spec in args.add_file:
            if "=" not in spec:
                ap.error(f"--add-file requires DEST=SRC, got: {spec!r}")
            dest_rel, src_str = spec.split("=", 1)
            _insert_rel_path(trees, dest_rel, Path(src_str).read_bytes())
        if not trees:
            trees["FENESTRA"] = {}
        results.append(
            build_card(args.output, trees, template=args.template, verify=not args.no_verify)
        )

    print(json.dumps(results if len(results) > 1 else results[0], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
