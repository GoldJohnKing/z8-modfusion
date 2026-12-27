"""固件夹具：原厂包路径、期望哈希、懒解密产出的 stock MAIN。

原厂包与三机型辅助包位于 build/inputs/firmware/（用户自备，不入 git）。
解密经 nikon-fw-key-tool 子模块（只调用，不修改）。
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

from . import env

REPO_ROOT = Path(__file__).resolve().parents[2]

BUILD_INPUTS = REPO_ROOT / "build" / "inputs"
FIRMWARE_DIR = BUILD_INPUTS / "firmware"

STOCK_PACKAGE: Path = FIRMWARE_DIR / "Z_8_0311.bin"
EXPECTED_STOCK_PACKAGE_SHA = (
    "d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96"
)
EXPECTED_STOCK_MAIN_SHA = (
    "2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853"
)

VA_BASE = 0x40160000
MAIN_LEN = 81_807_709
# MAIN（eg 模块）载荷在解密包内的偏移：模块表 off=0x8E0D4，其载荷起于 off+0x20。
# 以内容搜索定位并以 SHA256 2b43a31c… 验证（spaf 的 --stock-main 同源）。
MAIN_OFF = 0x8E0F4

KEY_TOOL = REPO_ROOT / "nikon-fw-key-tool"

# 密钥恢复需要的四机型原厂包（已知充分集）
KEY_AUX_IMAGES = ("Z_8_0311.bin", "Z7_2_0170.bin", "Z_6_0380.bin", "Z_50_0260.bin")

STOCK_DEC: Path = BUILD_INPUTS / "Z_8_0311.dec"
STOCK_MAIN: Path = BUILD_INPUTS / "stock_main.bi"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_key() -> Path:
    """恢复 XOR 密钥表（幂等）。返回 key.json 路径。"""
    key_json = BUILD_INPUTS / "key.json"
    if key_json.is_file():
        return key_json
    key_dir = BUILD_INPUTS / "key-firmware"
    key_dir.mkdir(parents=True, exist_ok=True)
    for name in KEY_AUX_IMAGES:
        link = key_dir / name
        if link.is_symlink():
            # exists() 对悬空链接返回 False，随后的 symlink_to 会抛 FileExistsError：链接先删再建，
            # 指向旧位置的链接也顺带改指现在的原厂包目录。普通文件不是链接，不动。
            link.unlink()
        if not link.exists():
            link.symlink_to(FIRMWARE_DIR / name)
    env.run_tool(
        [
            sys.executable,
            str(KEY_TOOL / "extract_key.py"),
            "--firmware-dir",
            str(key_dir),
            "--out",
            str(key_json),
        ]
    )
    return key_json


def ensure_stock_dec() -> Path:
    """解密原厂包（幂等）。返回 Z_8_0311.dec 的路径。

    解密经 nikon-fw-key-tool 的 decrypt_firmware.py，它核对解密后的模块目录和两级 CRC；
    密钥表由 ensure_key() 恢复。文件已在时不重新解密。
    """
    if STOCK_DEC.is_file():
        return STOCK_DEC
    BUILD_INPUTS.mkdir(parents=True, exist_ok=True)
    key_json = ensure_key()
    env.run_tool(
        [
            sys.executable,
            str(KEY_TOOL / "decrypt_firmware.py"),
            "--key",
            str(key_json),
            "--firmware",
            str(STOCK_PACKAGE),
            "--out",
            str(STOCK_DEC),
        ]
    )
    return STOCK_DEC


def ensure_stock_main() -> Path:
    """解密原厂包并截取 stock MAIN（幂等）。返回 stock_main.bi 路径。

    权威校验是 stock MAIN 的 SHA256（2b43a31c…）；.dec 由工具自身校验结构。
    MAIN 哈希不符时删除缓存产物并报错，下次调用重新生成。
    """
    if STOCK_MAIN.is_file() and _sha256(STOCK_MAIN) == EXPECTED_STOCK_MAIN_SHA:
        return STOCK_MAIN
    BUILD_INPUTS.mkdir(parents=True, exist_ok=True)
    stock_dec = ensure_stock_dec()
    with open(stock_dec, "rb") as src, open(STOCK_MAIN, "wb") as dst:
        src.seek(MAIN_OFF)
        dst.write(src.read(MAIN_LEN))
    got = _sha256(STOCK_MAIN)
    if got != EXPECTED_STOCK_MAIN_SHA:
        STOCK_MAIN.unlink(missing_ok=True)
        raise RuntimeError(f"stock MAIN hash mismatch: {got}")
    return STOCK_MAIN
