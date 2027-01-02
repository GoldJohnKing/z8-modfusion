"""z8-extended C 4.71 + NFP v0.5.2 底座：构建、固定哈希、核对形态、读符号。

上游 z8-extended（refs/z8-extended，提交 80f3a63）的 build.py 从原厂 Z_8_0311.bin 构建内部身份为
04.71.p3 的底座。NFP v0.5.2 不在底座构建时编译。z8ext_nfp 先生成重定位包并固定哈希，底座用上游
参数 --with-nfp-bundle 读这个包。本模块原样调用上游脚本，不改 refs/ 下的任何文件。

做法：
1. build_z8ext_base(out_dir) 先核对输入。任何一项不符都在编译开始前报错，out_dir 不创建：
   out_dir 不存在，并且解析后不在 refs/z8-extended 之下；两个上游仓库在固定提交上；字体文件的
   SHA-256 等于固定值；两个 clang 和 ld.lld 存在；重定位包的哈希等于固定值。然后运行上游
   build.py，把输出写进 out_dir/build.log。上游失败时带着日志路径报错。上游成功后读取
   manifest.json 的 Build ID，核对五个文件的哈希、zone.json 的 card_wav_text 符号与
   CARD_WAV_TEXT_VA 的一致、六项底座形态和 payload.elf 里两个符号的地址。
2. reproduce_z8ext_base(out_dir) 是常用入口。out_dir 不存在时它调用 build_z8ext_base。out_dir
   已存在时它只核对：五个文件的哈希等于固定值，manifest.json 读得出且 build_id 等于
   BASE_BUILD_ID，stage1/payload.elf 是文件，zone.json 的 card_wav_text 符号与
   CARD_WAV_TEXT_VA 一致。都相符就复用，任何一项不符就报错，目录里的内容
   一个字节不动。
3. verify_reproducible(tmp_root) 是复现门禁。它构建两次，比较两次的五个文件，不与固定值比较。
4. assert_base_shape(main) 对底座 MAIN 做六项形态断言。每条 AssertionError 都带位点 VA。

构建的字节与固定值不同时，模块报错，不改固定值。
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import capstone

from . import env, fixtures, z8ext_nfp

# 所有路径都从 z8ext_nfp.REPO_ROOT 算出，都是绝对路径。上游构建器的工作目录是 refs/z8-extended，
# 相对路径会指错地方。
REPO_ROOT = z8ext_nfp.REPO_ROOT

Z8EXT_COMMIT = z8ext_nfp.Z8EXT_COMMIT
Z8EXT_UI_REPO = z8ext_nfp.Z8EXT_REPO / "ui"
Z8EXT_UI_COMMIT = "b5ed10cac05d791d069ce04bd52cee059afd1947"
Z8UI_REPO = REPO_ROOT / "refs" / "Z8UI"
Z8UI_COMMIT = "e26e6f2dcfce53f35c2f4f2202bc35a3e6da09dc"
Z8UI_LVGL_REPO = Z8UI_REPO / "lvgl"
Z8UI_LVGL_COMMIT = "a57f5f6880774798fed780267f0c7f7ed28e4973"

BASE_IDENTITY = "04.71.p3"
BASE_PACKAGE_NAME = "Z_8_0471.bin"
DEFAULT_OUT = REPO_ROOT / "build" / f"base-z8ext-c471-{z8ext_nfp.Z8EXT_COMMIT[:7]}"

FONT = REPO_ROOT / "build" / "inputs" / "fonts" / "NotoSansSC[wght].ttf"
FONT_SHA256 = "a3041811a78c361b1de50f953c805e0244951c21c5bd412f7232ef0d899af0da"

LLVM_BIN = z8ext_nfp.LLVM21_BIN
LIVE_CLANG = LLVM_BIN / "clang-21"
MOVIE_CLANG = LIVE_CLANG

BASE_MAIN_SHA256 = "a74097b223b1d97f5da681379c60b5c216e8be25de0031f9c8cfef1afc0954ca"
BASE_PACKAGE_SHA256 = "375aef0b56eabf94b3f440681535e70c3dff5e0cf4e740d7034634a0e3aa4def"
BASE_BUILD_ID = 0x39E689BC
BASE_STAGE_SHA256 = {
    "stage0/stage0.main": "d1f0121840be0d146d4553188a4d89c72760fd3089da72d71889956eaf381c49",
    "stage1/stage1.main": "acff2284b2b19e66e8ea11e04aee3ec20c9dce3ab191c331ea5fdf5218997d77",
    "stage2/stage2.main": "c8b97e7ca84178bbd7f91a65b0e03a5b90fbbfc92e28c184e01888b27a87f9b7",
}

RUNTIME_VA = 0x4019F020
WANTED_VA = 0x4019F224
CHAIN_HEAD_VA = 0x4032E130
CHAIN_HANDLER_VA = 0x4136D048
LOOKUP_HANDLER_VA = 0x4136CF88
CARD_WAV_TEXT_VA = 0x41377AAC
LIVE_UI_MENU_TEXT_VA = 0x401ED61C
CHAIN_MISS_EXIT_VA = 0x401FDD84
CHAIN_CONT_VA = 0x4032E134
NRAW_SITE_VA = 0x40F3E78C
NRAW_HANDLER_VA = 0x40951510
COPY_END_SITE_VA = 0x41184D8C
COPY_END_EXPECTED = 0x40C00000

VA_BASE = 0x40160000

# 底座的 N-RAW 值重映射处理器形态（NRAW_HANDLER_VA 起 10 条指令，逐指令）。操作数为 None
# 的条目只比对助记符，分支目标随构建变化。
NRAW_HANDLER_SHAPE = [
    ("mov", "w8, w0"),  # +0x00
    ("cmp", "w8, #2"),  # +0x04
    ("b.eq", None),  # +0x08 → +0x1C
    ("cmp", "w8, #3"),  # +0x0C
    ("b.ne", None),  # +0x10 → +0x20
    ("mov", "w8, #0"),  # +0x14
    ("b", None),  # +0x18 → +0x20
    ("mov", "w8, #1"),  # +0x1C
    ("str", "w8, [x19, #0x378]"),  # +0x20
    ("b", None),  # +0x24 → 0x40F3E790
]
# 原厂 QData CRC 比较用的两组 movz/movk 常量字（装出 0x026A94DC 与 0x06A911DE，
# 即原厂车辆与动物 QData CRC32 按位取反的值），在 z8_c2_hd 区间内检索匹配，不锁死单条指令偏移。
QDATA_CRC_SCAN_RANGE = (0x4018E000, 0x40192000)
QDATA_CRC_PAIRS = (
    (0x52929B88, 0x72A04D48),
    (0x52823BC8, 0x72A0D528),
)

# 输出目录里的文件名，相对输出目录。
MAIN_FILE = "main.main"
MANIFEST_FILE = "manifest.json"
ZONE_FILE = "zone.json"
BUILD_LOG_FILE = "build.log"
PAYLOAD_ELF_FILE = "stage1/payload.elf"

_B_OPCODE = 0x05  # AArch64 的 b，字的位 26 到 31
_BL_OPCODE = 0x25  # AArch64 的 bl，字的位 26 到 31
# 启动拷贝终点的两条指令：0x41184D8C 是 movz x8, #0x0，0x41184D90 是 movk x8, #0x40c0, lsl #16。
# 两条一起把 COPY_END_EXPECTED 装进 x8。原厂在这里装的是 0x408BF8F0。
_COPY_END_WORDS = (0xD2800008, 0xF2A81808)
# llvm-nm -an 的一行函数符号：16 位十六进制地址，类型 t 或 T，名字。
_NM_SYMBOL = re.compile(r"^([0-9A-Fa-f]{16}) ([tT]) (\S+)$")


@dataclass
class Z8ExtBaseResult:
    out_dir: Path
    main: Path
    package: Path
    manifest: Path
    payload_elf: Path
    main_sha256: str
    package_sha256: str
    build_id: int


def _base_files() -> tuple[str, ...]:
    """五个固定哈希对应的文件，名字相对输出目录。"""
    return (MAIN_FILE, BASE_PACKAGE_NAME, *BASE_STAGE_SHA256)


def _pinned_hashes() -> dict[str, str]:
    """固定哈希表，键是相对输出目录的文件名。"""
    pins = {MAIN_FILE: BASE_MAIN_SHA256, BASE_PACKAGE_NAME: BASE_PACKAGE_SHA256}
    pins.update(BASE_STAGE_SHA256)
    return pins


def _sha256_file(path: Path) -> str:
    """读文件并算 SHA-256。文件缺失或读不了时抛 RuntimeError，消息里带 hash。"""
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                digest.update(chunk)
    except OSError as err:
        raise RuntimeError(
            f"{path}: missing or unreadable, cannot check its hash"
        ) from err
    return digest.hexdigest()


def _hash_base_files(out_dir: Path) -> dict[str, str]:
    return {name: _sha256_file(out_dir / name) for name in _base_files()}


def _assert_pinned(hashes: dict[str, str]) -> None:
    """把找到的哈希和固定值逐个比较。任何不符都抛 RuntimeError，每行带 hash、期望值和实际值。"""
    pins = _pinned_hashes()
    lines = [
        f"{name}: hash mismatch, expected {pins[name]}, found {hashes.get(name)}"
        for name in pins
        if hashes.get(name) != pins[name]
    ]
    if lines:
        raise RuntimeError(
            "the base files do not match the pinned hashes:\n" + "\n".join(lines)
        )


def _read_build_id(manifest_path: Path) -> int:
    """读 manifest.json 的 build_id（形如 "0xabb06030"），返回整数。"""
    try:
        value = json.loads(manifest_path.read_text(encoding="utf-8"))["build_id"]
        return int(value, 16)
    except (OSError, KeyError, TypeError, ValueError) as err:
        raise RuntimeError(
            f"{manifest_path}: cannot read build_id from it: {err!r}"
        ) from err


def _check_zone_symbols(out_dir: Path) -> None:
    """核对 zone.json 的 card_wav_text 与 CARD_WAV_TEXT_VA 一致。

    zone.json 是上游构建写的特性区回执；底座换提交时特性区符号会平移，常量必须跟着更新。
    回读不了、结构不符或值不一致都抛 RuntimeError，消息带文件、实际值和期望值。
    """
    path = out_dir / ZONE_FILE
    try:
        zone = json.loads(path.read_text(encoding="utf-8"))
        found = zone["modules"]["card-wav"]["symbols"]["card_wav_text"]
        value = int(found, 16)
    except (OSError, ValueError, KeyError, TypeError) as err:
        raise RuntimeError(f"{path}: cannot read card_wav_text from it: {err!r}") from err
    if value != CARD_WAV_TEXT_VA:
        raise RuntimeError(
            f"{path}: card_wav_text is {found}, expected {hex(CARD_WAV_TEXT_VA)} "
            "(z8ext_base.CARD_WAV_TEXT_VA); update the constant to the new base"
        )


def _result(out_dir: Path, hashes: dict[str, str], build_id: int) -> Z8ExtBaseResult:
    return Z8ExtBaseResult(
        out_dir=out_dir,
        main=out_dir / MAIN_FILE,
        package=out_dir / BASE_PACKAGE_NAME,
        manifest=out_dir / MANIFEST_FILE,
        payload_elf=out_dir / PAYLOAD_ELF_FILE,
        main_sha256=hashes[MAIN_FILE],
        package_sha256=hashes[BASE_PACKAGE_NAME],
        build_id=build_id,
    )


def _word_at(main: bytes | bytearray, va: int) -> int:
    """读 MAIN 里 VA 处的 32 位小端字。镜像在 VA 处不足 4 个字节时抛 AssertionError。"""
    offset = va - VA_BASE
    word = bytes(main[offset : offset + 4])
    if len(word) != 4:
        raise AssertionError(
            f"{hex(va)}: the image does not hold a 32-bit word at this VA"
        )
    return int.from_bytes(word, "little")


def branch_target(word: bytes, va: int) -> int:
    """解码 VA 处的 b 或 bl（4 个小端字节），返回目标地址。不是这两条指令时抛 ValueError。"""
    if len(word) != 4:
        raise ValueError(
            f"{hex(va)}: expected a 32-bit instruction, got {len(word)} bytes"
        )
    value = int.from_bytes(word, "little")
    if (value >> 26) & 0x3F not in (_B_OPCODE, _BL_OPCODE):
        raise ValueError(f"{hex(va)}: expected b or bl, found word {value:#010x}")
    immediate = value & 0x03FFFFFF
    if immediate & 0x02000000:
        immediate -= 0x04000000
    return va + immediate * 4


def _assert_b(main: bytes | bytearray, site_va: int, target_va: int) -> None:
    """断言 site_va 处是一条指向 target_va 的 b（不是 bl）。"""
    word = _word_at(main, site_va)
    if (word >> 26) & 0x3F != _B_OPCODE:
        raise AssertionError(
            f"{hex(site_va)}: expected b to {hex(target_va)}, found word {word:#010x}"
        )
    found = branch_target(word.to_bytes(4, "little"), site_va)
    if found != target_va:
        raise AssertionError(
            f"{hex(site_va)}: b goes to {hex(found)}, expected {hex(target_va)}"
        )


def _assert_handler_shape(main: bytes | bytearray) -> None:
    """断言 NRAW_HANDLER_VA 起的指令与 NRAW_HANDLER_SHAPE 逐条一致。"""
    va = NRAW_HANDLER_VA
    shape = NRAW_HANDLER_SHAPE
    length = 4 * len(shape)
    code = bytes(main[va - VA_BASE : va - VA_BASE + length])
    if len(code) != length:
        raise AssertionError(
            f"{hex(va)}: the image does not hold the {length} bytes of the handler"
        )
    disassembler = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    instructions = list(disassembler.disasm(code, va))
    for index, (mnemonic, operands) in enumerate(shape):
        where = f"{hex(va)}+{hex(index * 4)}"
        expected = mnemonic if operands is None else f"{mnemonic} {operands}"
        if index >= len(instructions):
            raise AssertionError(
                f"handler shape mismatch at {where}: the instruction does not decode, "
                f"expected {expected}"
            )
        instruction = instructions[index]
        found = f"{instruction.mnemonic} {instruction.op_str}"
        if instruction.mnemonic != mnemonic or (
            operands is not None and instruction.op_str != operands
        ):
            raise AssertionError(
                f"handler shape mismatch at {where}: expected {expected}, found {found}"
            )


def assert_base_shape(main: bytes | bytearray) -> None:
    """对底座 MAIN 做六项形态断言。任何一项不成立都抛 AssertionError，消息带位点 VA。

    1. CHAIN_HEAD_VA 处是一条指向 CHAIN_HANDLER_VA 的 b。
    2. CHAIN_MISS_EXIT_VA 处是一条指向 CHAIN_CONT_VA 的 b。
    3. NRAW_SITE_VA 处是一条指向 NRAW_HANDLER_VA 的 b。
    4. NRAW_HANDLER_VA 起的 10 条指令与 NRAW_HANDLER_SHAPE 逐条一致。
    5. QDATA_CRC_WORDS 的四个字。
    6. COPY_END_SITE_VA 处的两条指令把 COPY_END_EXPECTED 装进 x8。
    """
    _assert_b(main, CHAIN_HEAD_VA, CHAIN_HANDLER_VA)
    _assert_b(main, CHAIN_MISS_EXIT_VA, CHAIN_CONT_VA)
    _assert_b(main, NRAW_SITE_VA, NRAW_HANDLER_VA)
    _assert_handler_shape(main)
    scan_lo, scan_hi = QDATA_CRC_SCAN_RANGE
    words = [_word_at(main, va) for va in range(scan_lo, scan_hi, 4)]
    for lo_w, hi_w in QDATA_CRC_PAIRS:
        matched = any(
            words[i] == lo_w and hi_w in words[i + 1 : i + 9]
            for i in range(len(words))
        )
        if not matched:
            raise AssertionError(
                f"{hex(scan_lo)}..{hex(scan_hi)}: missing QData CRC movz/movk pair "
                f"({lo_w:#010x}, {hi_w:#010x})"
            )
    found = (
        _word_at(main, COPY_END_SITE_VA),
        _word_at(main, COPY_END_SITE_VA + 4),
    )
    if found != _COPY_END_WORDS:
        raise AssertionError(
            f"copy-end pair at {hex(COPY_END_SITE_VA)} is "
            f"{found[0]:#010x} {found[1]:#010x}, expected {_COPY_END_WORDS[0]:#010x} "
            f"{_COPY_END_WORDS[1]:#010x}, which loads {COPY_END_EXPECTED:#x} into x8"
        )


def payload_symbols(elf: Path) -> dict[str, int]:
    """读 ELF 里已定义的函数符号，返回字典：键是符号名，值是地址。

    符号来自 llvm-nm -an。只保留带 16 位地址、类型是 t 或 T 的行。文件符号（类型 a）和未定义
    符号（类型 U）没有可用地址，不保留。
    """
    proc = env.run_tool([str(LLVM_BIN / "llvm-nm"), "-an", str(elf)])
    symbols: dict[str, int] = {}
    for line in proc.stdout.splitlines():
        match = _NM_SYMBOL.match(line.strip())
        if match:
            symbols[match[3]] = int(match[1], 16)
    return symbols


def assert_live_symbols(symbols: dict[str, int]) -> None:
    """断言 runtime 和 wanted 两个符号都在，地址等于固定值。不符时抛 RuntimeError，消息带两个名字。"""
    expected = {"runtime": RUNTIME_VA, "wanted": WANTED_VA}
    problems = []
    for name, va in expected.items():
        found = symbols.get(name)
        if found is None:
            problems.append(f"{name} is missing")
        elif found != va:
            problems.append(f"{name} is at {hex(found)}, expected {hex(va)}")
    if problems:
        raise RuntimeError(
            "the payload symbols do not match the constant table "
            f"(runtime at {hex(RUNTIME_VA)}, wanted at {hex(WANTED_VA)}): "
            + "; ".join(problems)
        )


def build_command(out_dir: Path) -> list[str]:
    """返回上游 build.py 的固定命令行（设计文档 4.3）。

    out_dir 是输出目录，必须是绝对路径：上游构建器的工作目录是 refs/z8-extended，相对路径会
    指到那里。
    """
    # 身份 04.71.p3 在上游分成 --version 04.71 和 --tag p3 两个参数。
    version, tag = BASE_IDENTITY.rsplit(".", 1)
    return [
        sys.executable,
        "-B",  # 不往 refs/z8-extended 里写字节码文件
        str(z8ext_nfp.Z8EXT_REPO / "build.py"),
        "--stock",
        str(fixtures.STOCK_PACKAGE),
        "--output-dir",
        str(out_dir),
        "--profile",
        "full",
        "--enable",
        "burst-precapture",
        "--enable",
        "gyroflow",
        "--enable",
        "card-wav",
        "--ui-backend",
        "lvgl",
        "--with-z8ui",
        str(Z8UI_REPO),
        "--with-nfp-bundle",
        str(z8ext_nfp.BUNDLE_DIR),
        "--version",
        version,
        "--tag",
        tag,
        "--live-clang",
        str(LIVE_CLANG),
        "--movie-clang",
        str(MOVIE_CLANG),
        "--llvm-bin",
        str(LLVM_BIN),
        "--font",
        str(FONT),
    ]


def _check_font() -> None:
    """核对字体文件存在，SHA-256 等于 FONT_SHA256。报错时带路径、期望哈希和实际哈希。"""
    try:
        data = FONT.read_bytes()
    except OSError as err:
        raise RuntimeError(
            f"{FONT}: missing or unreadable, expected SHA-256 {FONT_SHA256}"
        ) from err
    found = hashlib.sha256(data).hexdigest()
    if found != FONT_SHA256:
        raise RuntimeError(
            f"{FONT}: hash mismatch, expected {FONT_SHA256}, found {found}"
        )


def _check_ui_repos() -> None:
    """核对 Z8UI 及嵌套子模块提交。任何一项不符都抛 RuntimeError。"""
    checks = (
        ("refs/z8-extended/ui", Z8EXT_UI_REPO, Z8EXT_UI_COMMIT),
        ("refs/Z8UI", Z8UI_REPO, Z8UI_COMMIT),
        ("refs/Z8UI/lvgl", Z8UI_LVGL_REPO, Z8UI_LVGL_COMMIT),
    )
    problems = []
    for name, repo, expected in checks:
        proc = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            capture_output=True,
            check=False,
            text=True,
        )
        if proc.returncode != 0:
            why = proc.stderr.strip()
            problems.append(
                f"{name} ({repo}): HEAD not found, expected {expected} ({why})"
            )
            continue
        found = proc.stdout.strip()
        if found != expected:
            problems.append(f"{name} ({repo}): HEAD is {found}, expected {expected}")
    if problems:
        raise RuntimeError(
            "UI checkouts do not match their pins:\n" + "\n".join(problems)
        )


def _preflight() -> None:
    """编译开始前核对输入。任何一项不符都抛 RuntimeError。"""
    z8ext_nfp.check_repos()
    _check_ui_repos()
    _check_font()
    for tool in (LIVE_CLANG, MOVIE_CLANG, LLVM_BIN / "ld.lld"):
        if not tool.is_file():
            raise RuntimeError(f"{tool}: missing, cannot build the z8-extended base")
    z8ext_nfp.verify_bundle(z8ext_nfp.BUNDLE_DIR)


def _refuses_existing(out_dir: Path) -> None:
    """out_dir 已存在时抛 RuntimeError，消息里带 exists、build.log 的路径和删目录再调用的做法。"""
    if out_dir.exists():
        raise RuntimeError(
            f"{out_dir} exists; the z8-extended base build never overwrites an existing "
            "directory. reproduce_z8ext_base reuses it when its five files match the pins. "
            f"To build here, read {out_dir / BUILD_LOG_FILE} if it exists, remove the "
            "directory by hand and call build_z8ext_base again."
        )


def _run_build(out_dir: Path) -> None:
    """运行上游构建器。out_dir 必须不存在，并且解析后不在 refs/z8-extended 之下。写 build.log，上游失败时带着日志路径报错。"""
    out_dir = Path(out_dir).resolve()
    if out_dir.is_relative_to(z8ext_nfp.Z8EXT_REPO):
        raise RuntimeError(
            f"{out_dir} is inside {z8ext_nfp.Z8EXT_REPO}; the z8-extended base build never "
            "writes under refs/. Pass an output directory outside it."
        )
    _refuses_existing(out_dir)
    command = build_command(out_dir)
    out_dir.mkdir(parents=True)
    proc = env.run_tool(command, cwd=z8ext_nfp.Z8EXT_REPO, check=False)
    log = (
        f"$ {' '.join(command)}\n"
        f"(cwd {z8ext_nfp.Z8EXT_REPO}, exit code {proc.returncode})\n{proc.stdout}"
    )
    if proc.stderr:
        log += f"\n--- stderr ---\n{proc.stderr}"
    log_path = out_dir / BUILD_LOG_FILE
    log_path.write_text(log, encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(
            f"the z8-extended build failed with exit code {proc.returncode}; "
            f"the full output is in {log_path}:\n{log[-4000:]}"
        )


def build_z8ext_base(out_dir: Path) -> Z8ExtBaseResult:
    """构建底座到 out_dir 并核对。out_dir 必须不存在，已存在时目录里的内容一个字节不动。"""
    out_dir = Path(out_dir)
    _refuses_existing(out_dir)
    _preflight()
    out_dir = out_dir.resolve()
    _run_build(out_dir)
    build_id = _read_build_id(out_dir / MANIFEST_FILE)
    hashes = _hash_base_files(out_dir)
    _assert_pinned(hashes)
    _check_zone_symbols(out_dir)
    assert_base_shape((out_dir / MAIN_FILE).read_bytes())
    assert_live_symbols(payload_symbols(out_dir / PAYLOAD_ELF_FILE))
    return _result(out_dir, hashes, build_id)


def reproduce_z8ext_base(out_dir: Path = DEFAULT_OUT) -> Z8ExtBaseResult:
    """生成或复用底座并返回结果。

    out_dir 不存在时构建。已存在时只核对：五个文件的哈希、manifest.json 的 build_id 等于
    BASE_BUILD_ID、stage1/payload.elf 是文件。任何一项不符都抛 RuntimeError，目录里的内容一个
    字节不动。
    """
    out_dir = Path(out_dir)
    if not out_dir.exists():
        return build_z8ext_base(out_dir)
    hashes = _hash_base_files(out_dir)
    _assert_pinned(hashes)
    manifest_path = out_dir / MANIFEST_FILE
    build_id = _read_build_id(manifest_path)
    if build_id != BASE_BUILD_ID:
        raise RuntimeError(
            f"{manifest_path}: build_id is {build_id:#010x}, expected {BASE_BUILD_ID:#010x}; "
            "the directory is left untouched"
        )
    payload_elf = out_dir / PAYLOAD_ELF_FILE
    if not payload_elf.is_file():
        raise RuntimeError(
            f"{payload_elf}: missing, so the cached base cannot be used; "
            "the directory is left untouched"
        )
    _check_zone_symbols(out_dir)
    return _result(out_dir, hashes, build_id)


def verify_reproducible(tmp_root: Path) -> dict[str, str]:
    """复现门禁：构建两次，比较五个文件。两次相同返回第一次的哈希，不同抛 RuntimeError。

    两次构建写入 tmp_root/a 和 tmp_root/b。本函数不与固定哈希比较。
    """
    tmp_root = Path(tmp_root).resolve()
    _run_build(tmp_root / "a")
    first = _hash_base_files(tmp_root / "a")
    _run_build(tmp_root / "b")
    second = _hash_base_files(tmp_root / "b")
    if first != second:
        lines = [
            f"{name}: build a {first[name]}, build b {second[name]}"
            for name in first
            if first[name] != second[name]
        ]
        raise RuntimeError(
            "the two builds are not byte-identical:\n" + "\n".join(lines)
        )
    return first
