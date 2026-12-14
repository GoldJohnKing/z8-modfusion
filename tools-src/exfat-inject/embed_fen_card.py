"""B13 卡部署：把注入后的分区镜像嵌回完整虚拟卡并三重验证。

仅作 r17 历史归档，r31 请使用 tools-src/exfat-inject/build_r31_card.py。
"""

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

PART = Path("build/cards/fen-card-initial.raw")  # 已注入 FENESTRA 的分区镜像
CARD = Path("build/cards/fen-card.raw")  # 完整 MBR 虚拟卡（输出）
TEMPLATE = Path("z8-qemu/.local/blank-card.raw")
OFFSET = 1024 * 1024


def extents(path: Path, limit: int):
    with path.open("rb", buffering=0) as f:
        position = 0
        while position < limit:
            try:
                start = os.lseek(f.fileno(), position, os.SEEK_DATA)
            except OSError:
                return
            end = min(limit, os.lseek(f.fileno(), start, os.SEEK_HOLE))
            yield start, end
            position = end


def main() -> None:
    sys.path.insert(0, "z8-qemu/tools")
    from inspect_virtual_exfat import catalog
    from virtual_exfat_file import VirtualExfatFile

    # 1) 稀疏拷贝模板卡（保留 MBR 与分区骨架）
    if CARD.exists():
        CARD.unlink()
    shutil.copyfile(TEMPLATE, CARD)

    # 2) 把分区的已写入数据区间覆盖到卡的分区位置
    part_size = PART.stat().st_size
    copied = 0
    with PART.open("rb") as src, CARD.open("r+b") as dst:
        for start, end in extents(PART, part_size):
            src.seek(start)
            dst.seek(OFFSET + start)
            left = end - start
            while left:
                block = src.read(min(left, 1 << 20))
                if not block:
                    raise RuntimeError("short read")
                dst.write(block)
                left -= len(block)
            copied += end - start
    print(f"embedded {copied} bytes of partition extents into {CARD}")

    # 3) 验证一：fsck.exfat 对分区镜像
    r = subprocess.run(
        ["fsck.exfat", "-v", str(PART)],
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    print("fsck exit:", r.returncode)
    print(r.stdout[-600:])
    assert r.returncode == 0, "fsck.exfat rejected the volume"

    # 4) 验证二：z8-qemu 读卡器对完整卡做目录清单
    cat = catalog(CARD)
    names = {row["path"] for row in cat["files"]}
    print("catalog files:", sorted(n for n in names if "FENESTRA" in n))
    fen = [row for row in cat["files"] if row["path"].startswith("FENESTRA/")]
    assert {row["path"].split("/")[1] for row in fen} == {
        "STARTUP-Z8.0",
        "filmsim.wlm",
        "livephoto.wlm",
        "lut.wlm",
        "portrait.wlm",
        "slotcard.wlm",
    }

    # 5) 验证三：逐文件哈希回读（另一套解码路径）
    src_dir = Path("build/aio/FENESTRA")
    for row in fen:
        name = row["path"]
        vf = VirtualExfatFile(CARD, name)
        try:
            data = bytearray()
            while len(data) < vf.size:
                block = vf.read_at(len(data), min(1 << 20, vf.size - len(data)))
                if not block:
                    break
                data.extend(block)
        finally:
            vf.close()
        want = hashlib.sha256((src_dir / name.split("/")[1]).read_bytes()).hexdigest()
        got = hashlib.sha256(bytes(data)).hexdigest()
        print(f"{name}: {row['bytes']}B {got[:16]}… match={got == want}")
        assert got == want, f"hash mismatch for {name}"

    print("CARD DEPLOYMENT VERIFIED:", CARD)


if __name__ == "__main__":
    main()
