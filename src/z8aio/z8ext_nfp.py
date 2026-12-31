"""z8-extended 用的 NFP v0.5.2 重定位包（bundle）：构建、固定哈希、核对。

上游 z8-extended 自带重定位脚本 compat/nfp/relocate_nfp.py。它读取上游
NikonFirmwarePatch（NFP）v0.5.2 的源码和原厂 stock MAIN，把 NFP 的代码和数据搬到不与
z8-extended C 4.71 冲突的地址，最后写出 manifest.json 和 v050_bundle.bin。本模块原样调用
这个脚本，不改 refs/ 下的任何文件。

做法：
1. check_repos() 核对两个上游仓库的位置：refs/z8-extended 的 HEAD，
   refs/NikonFirmwarePatch 的 HEAD，以及标签 v0.5.2 和 v0.4.0 各自指向的提交。
2. ensure_toolkit() 先核对 NFP v0.5.2 Release 工具包 zip 的 SHA-256，目录不存在时才解压。
   然后核对 3 个 C 单元的字节，三个来源必须一致：zip 里的条目、目录里的文件、
   resources/compiled.json 里的 bytes 和 sha256。compiled.json 里没有某个 C 单元的条目时
   报错，消息里带单元名。其他 .bin 文件不读。
3. build_nfp_bundle(out_dir) 起一个子进程运行本模块的 main()。子进程先装 C 单元导入钩子
   （z8ext_c_units），再加载并运行重定位脚本。子进程的 stdout 和 stderr 写进
   out_dir/receipt.txt。
4. verify_bundle() 把产物的三个哈希和固定值比对，并返回两个窗口数量。

build_nfp_bundle 永远不覆盖已有目录。out_dir 已存在时它只核对：哈希相符就返回 out_dir，
不相符就报错，目录里的内容一个字节不动。报错的两种情况（已有的目录不是固定哈希的包；子进程
构建失败，它留下 out_dir 和 receipt.txt）都在消息里让用户删掉这个目录再调用一次。
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import os
import subprocess
import sys
import types
import zipfile
import zlib
from pathlib import Path

from . import env, fixtures, z8ext_c_units

# 所有路径都从 REPO_ROOT 算出。子进程的工作目录是 refs/z8-extended，相对路径会指错地方。
REPO_ROOT = Path(__file__).resolve().parents[2]
NFP_REPO = REPO_ROOT / "refs" / "NikonFirmwarePatch"
Z8EXT_REPO = REPO_ROOT / "refs" / "z8-extended"

Z8EXT_COMMIT = "77bf693fc84c079c34fe0a999eeab96267cb268a"
NFP_COMMIT = "b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf"
REVERTED_COMMIT = "67807d51231fef3e24e6b9cf4846e3cb8dd5f402"

LLVM21_BIN = (
    REPO_ROOT / "tools" / "llvm-21.1.8-ubuntu" / "usr" / "lib" / "llvm-21" / "bin"
)

TOOLKIT_ZIP = REPO_ROOT / "build" / "inputs" / "NikonFirmwarePatch-v0.5.2-toolkit.zip"
TOOLKIT_ZIP_SHA256 = "07c3a2b55c22ca03f80ad6d9a8ec183efc35d75c7a7b1207c96cb4bd8b6a89d5"
TOOLKIT_DIR = (
    REPO_ROOT / "build" / "inputs" / "nfp-v0.5.2" / "NikonFirmwarePatch-v0.5.2"
)

BUNDLE_DIR = REPO_ROOT / "build" / "inputs" / "nfp-bundles" / "z8ext-80f3a63-nfp-v0.5.2"
BUNDLE_ZLIB_SHA256 = "792436d1b83aade12d89abcc772a91dc45c50f67625b649923885392c4ea5d26"
# 清单里的编译器名字随发行方不同（Ubuntu、Homebrew），不影响产物，算哈希前清空。
BUNDLE_MANIFEST_SHA256 = (
    "60a6aed54ee4d09fbac8c4c99637bcb5a333d4a14e61f3a1e611eefc813e8520"
)
RELOC_ON_STOCK_MAIN_SHA256 = (
    "5db537822f43dafabb5802619548934ee390cdf61877f6295833c429bba0fca5"
)

_COMPILER_NAME = re.compile(rb'"compiler": "[^"]*"')

BUNDLE_FILE = "v050_bundle.bin"
MANIFEST_FILE = "manifest.json"
RECEIPT_FILE = "receipt.txt"
RELOCATOR = Z8EXT_REPO / "compat" / "nfp" / "relocate_nfp.py"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read(path: Path) -> bytes:
    """读整个文件。文件缺失或读不了时抛 RuntimeError，消息里带 hash。"""
    try:
        return path.read_bytes()
    except OSError as err:
        raise RuntimeError(
            f"{path}: missing or unreadable, cannot check its hash"
        ) from err


def _hash_mismatch(subject: str, expected: str, found: str) -> RuntimeError:
    return RuntimeError(f"{subject}: hash mismatch, expected {expected}, found {found}")


def check_repos() -> None:
    """核对两个上游仓库的提交。任何一处不符都抛 RuntimeError，消息里带仓库名、期望值和实际值。"""
    checks = (
        ("refs/z8-extended", Z8EXT_REPO, "HEAD", Z8EXT_COMMIT),
        ("refs/NikonFirmwarePatch", NFP_REPO, "HEAD", NFP_COMMIT),
        ("refs/NikonFirmwarePatch", NFP_REPO, "v0.5.2^{commit}", NFP_COMMIT),
        ("refs/NikonFirmwarePatch", NFP_REPO, "v0.4.0^{commit}", REVERTED_COMMIT),
    )
    problems = []
    for name, repo, ref, expected in checks:
        proc = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", ref],
            capture_output=True,
            check=False,
            text=True,
        )
        if proc.returncode != 0:
            why = proc.stderr.strip()
            problems.append(
                f"{name} ({repo}): {ref} not found, expected {expected} ({why})"
            )
            continue
        found = proc.stdout.strip()
        if found != expected:
            problems.append(f"{name} ({repo}): {ref} is {found}, expected {expected}")
    if problems:
        raise RuntimeError(
            "upstream checkouts do not match their pins:\n" + "\n".join(problems)
        )


def _extract_toolkit() -> None:
    """把工具包 zip 解压到 TOOLKIT_DIR。zip 的顶层目录名必须等于 TOOLKIT_DIR 的目录名。"""
    prefix = TOOLKIT_DIR.name + "/"
    with zipfile.ZipFile(TOOLKIT_ZIP) as archive:
        if any(not entry.filename.startswith(prefix) for entry in archive.infolist()):
            raise RuntimeError(
                f"{TOOLKIT_ZIP}: an entry does not start with {prefix}; nothing is extracted"
            )
        TOOLKIT_DIR.parent.mkdir(parents=True, exist_ok=True)
        archive.extractall(TOOLKIT_DIR.parent)


def _check_c_unit(archive: zipfile.ZipFile, name: str, units: dict) -> None:
    """核对一个 C 单元在三个来源上的字节：zip 条目、目录里的文件、compiled.json 的条目。"""
    profile = units.get(name)
    if profile is None:
        raise RuntimeError(
            f"{TOOLKIT_DIR / 'resources' / 'compiled.json'}: no entry for {name}, "
            "cannot check its hash"
        )
    resource = profile["resource"]
    expected = (profile["bytes"], profile["sha256"])
    entry = f"{TOOLKIT_DIR.name}/{resource}"
    disk = _read(TOOLKIT_DIR / resource)
    try:
        zipped = archive.read(entry)
    except KeyError as err:
        raise RuntimeError(
            f"{TOOLKIT_ZIP}: no entry {entry}, cannot check the hash of {name}"
        ) from err
    for subject, data in (
        (TOOLKIT_DIR / resource, disk),
        (f"{TOOLKIT_ZIP}:{entry}", zipped),
    ):
        found = (len(data), _sha256(data))
        if found != expected:
            raise RuntimeError(
                f"{subject}: {name} hash mismatch, "
                f"expected {expected[1]} ({expected[0]} bytes), "
                f"found {found[1]} ({found[0]} bytes)"
            )


def ensure_toolkit() -> Path:
    """核对工具包并返回工具包目录。zip 哈希不符时抛 RuntimeError，并且不解压任何文件。"""
    got = _sha256(_read(TOOLKIT_ZIP))
    if got != TOOLKIT_ZIP_SHA256:
        raise RuntimeError(
            f"{TOOLKIT_ZIP}: hash mismatch, expected {TOOLKIT_ZIP_SHA256}, found {got}; "
            "nothing is extracted"
        )
    if not TOOLKIT_DIR.exists():
        _extract_toolkit()
    compiled = json.loads(_read(TOOLKIT_DIR / "resources" / "compiled.json"))["units"]
    with zipfile.ZipFile(TOOLKIT_ZIP) as archive:
        for name in sorted(z8ext_c_units.C_UNITS):
            _check_c_unit(archive, name, compiled)
    return TOOLKIT_DIR


def verify_bundle(bundle_dir: Path = BUNDLE_DIR) -> dict:
    """核对 bundle 的哈希，返回清单里的摘要。任何不符都抛 RuntimeError，消息里带 hash。"""
    bundle_dir = Path(bundle_dir)
    blob_path = bundle_dir / BUNDLE_FILE
    manifest_path = bundle_dir / MANIFEST_FILE
    blob = _read(blob_path)
    manifest_bytes = _read(manifest_path)
    info: dict = {
        "zlib_sha256": _sha256(blob),
        "manifest_sha256": _sha256(_COMPILER_NAME.sub(b'"compiler": ""', manifest_bytes)),
    }
    if info["zlib_sha256"] != BUNDLE_ZLIB_SHA256:
        raise _hash_mismatch(blob_path, BUNDLE_ZLIB_SHA256, info["zlib_sha256"])
    if info["manifest_sha256"] != BUNDLE_MANIFEST_SHA256:
        raise _hash_mismatch(
            manifest_path, BUNDLE_MANIFEST_SHA256, info["manifest_sha256"]
        )
    try:
        manifest = json.loads(manifest_bytes)
        bundle = manifest["bundle"]
        raw_sha256 = _sha256(zlib.decompress(blob))
        if bundle["zlib_sha256"] != info["zlib_sha256"]:
            raise _hash_mismatch(
                f"{blob_path} ({MANIFEST_FILE} says)",
                bundle["zlib_sha256"],
                info["zlib_sha256"],
            )
        if bundle["raw_sha256"] != raw_sha256:
            raise _hash_mismatch(
                f"{blob_path} (decompressed)", bundle["raw_sha256"], raw_sha256
            )
        info.update(
            raw_sha256=raw_sha256,
            reloc_on_stock_main_sha256=manifest["reloc_on_stock_main_sha256"],
            apply_windows=len(manifest["apply_v050"]),
            revert_windows=len(manifest["revert_v040"]),
            chained_hooks=manifest["chained_hooks"],
        )
    except (KeyError, TypeError, ValueError, zlib.error) as err:
        raise RuntimeError(
            f"{manifest_path}: its hash matches the pin, but its content is unusable: {err!r}"
        ) from err
    if info["reloc_on_stock_main_sha256"] != RELOC_ON_STOCK_MAIN_SHA256:
        raise _hash_mismatch(
            f"{manifest_path} (reloc_on_stock_main_sha256)",
            RELOC_ON_STOCK_MAIN_SHA256,
            info["reloc_on_stock_main_sha256"],
        )
    return info


def _build_command(out_dir: Path) -> list[str]:
    return [
        sys.executable,
        "-B",
        "-m",
        "z8aio.z8ext_nfp",
        "--build",
        "--output",
        str(out_dir),
    ]


def build_nfp_bundle(out_dir: Path = BUNDLE_DIR) -> Path:
    """构建重定位包，返回 out_dir 解析过符号链接的绝对路径。

    相对路径按本进程的当前目录解析，不按子进程的。out_dir 已存在时只核对，永不覆盖。
    """
    out_dir = Path(out_dir).resolve()
    check_repos()
    ensure_toolkit()
    if out_dir.exists():
        try:
            verify_bundle(out_dir)
        except RuntimeError as err:
            raise RuntimeError(
                f"{out_dir} exists and is not the pinned bundle, so it is left untouched: {err} "
                f"Remove the directory {out_dir} by hand and call build_nfp_bundle again; "
                f"the receipt of an earlier build is in {out_dir / RECEIPT_FILE}."
            ) from err
        return out_dir
    out_dir.mkdir(parents=True)
    cmd = _build_command(out_dir)
    proc = env.run_tool(cmd, cwd=Z8EXT_REPO, check=False)
    receipt = f"$ {' '.join(cmd)}\n(cwd {Z8EXT_REPO}, exit code {proc.returncode})\n{proc.stdout}"
    if proc.stderr:
        receipt += f"\n--- stderr ---\n{proc.stderr}"
    receipt_path = out_dir / RECEIPT_FILE
    receipt_path.write_text(receipt, encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(
            f"the NFP bundle build failed with exit code {proc.returncode}; "
            f"the full output is in {receipt_path}:\n{receipt[-4000:]}\n"
            f"Read {receipt_path}, then remove the directory {out_dir} by hand and call "
            "build_nfp_bundle again."
        )
    verify_bundle(out_dir)
    return out_dir


def _load_relocator() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("z8ext_relocate_nfp", RELOCATOR)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {RELOCATOR}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(argv: list[str] | None = None) -> int:
    """子进程入口：python -m z8aio.z8ext_nfp --build --output DIR。"""
    parser = argparse.ArgumentParser(
        prog="python -m z8aio.z8ext_nfp",
        description="Build the relocated NFP v0.5.2 bundle for z8-extended.",
    )
    parser.add_argument(
        "--build", action="store_true", help="build the bundle into --output"
    )
    parser.add_argument("--output", type=Path, help="output directory of the bundle")
    args = parser.parse_args(argv)
    if not args.build or args.output is None:
        parser.error("--build and --output DIR are required")
    # 重定位脚本用 PATH 里的 clang 编译 NFP 单元，并把 clang --version 的第一行写进 manifest。
    if not (LLVM21_BIN / "clang").is_file():
        raise RuntimeError(
            f"{LLVM21_BIN / 'clang'}: missing, cannot compile the NFP units"
        )
    os.environ["PATH"] = f"{LLVM21_BIN}{os.pathsep}{os.environ.get('PATH', '')}"
    # 不往 refs/z8-extended 里写字节码文件。父进程已经用 -B 启动，这里管直接启动的情况。
    sys.dont_write_bytecode = True
    toolkit_dir = ensure_toolkit()
    # 必须在第一次导入 patches.z8patch.compiled 之前装钩子。
    z8ext_c_units.install(toolkit_dir)
    relocator = _load_relocator()
    relocator.build_relocated_bundle(
        NFP_REPO, fixtures.ensure_stock_main(), args.output
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
