"""合成器全流水线测试（slow）：双跑一致性、包长、审计断言、封包回读。"""

import binascii
import struct
from pathlib import Path

import pytest

from z8aio.base import reproduce_base
from z8aio.compose import compose
from z8aio.identity import DEFAULT_VERSION
from z8aio.writeset import diff_images

VA_BASE = 0x40160000
CHAIN_VA = 0x4032E130
EXPECTED_MAIN_LEN = 81_856_277  # base 81,807,709 + card-wav 追加 48,568
EXPECTED_PACKAGE_LEN = 99_099_685  # 99,051,117 + 48,568（Task 6 实测追加量）


@pytest.fixture(scope="module")
def composed(tmp_path_factory) -> dict:
    out = tmp_path_factory.mktemp("aio-compose")
    r = compose(out_dir=out)
    return {
        "result": r,
        "main": r.main.read_bytes(),
        "package": r.package.read_bytes(),
    }


@pytest.mark.slow
def test_compose_deterministic(tmp_path_factory, composed):
    """双跑逐字节一致（封包器无时间戳内嵌）；MAIN/包长符合 Task 6 实测。"""
    out2 = tmp_path_factory.mktemp("aio-compose-2")
    r2 = compose(out_dir=out2)
    assert r2.main.read_bytes() == composed["main"]
    assert r2.package.read_bytes() == composed["package"]
    assert len(composed["main"]) == EXPECTED_MAIN_LEN
    assert len(composed["package"]) == EXPECTED_PACKAGE_LEN


@pytest.mark.slow
def test_compose_audit_diff_decomposition(composed):
    """合成 main 对底座的 diff 恰等于已登记写入（spaf/cardwav/链/身份）。"""
    from z8aio import fixtures

    main = composed["main"]
    base = reproduce_base().main.read_bytes()
    r = composed["result"]

    # 1) 已登记写入区间（非 fenestra 的落地写入）
    registered: set[int] = set()
    for owner, writes in r.applied.items():
        if owner == "fenestra":
            continue
        for w in writes:
            registered.update(range(w.offset, w.offset + len(w.new)))
    # 2) base 长度内每个差异字节都在登记区间内
    diff = [i for i in range(len(base)) if main[i] != base[i]]
    assert diff, "composed main identical to base (unexpected)"
    outside = [i for i in diff if i not in registered]
    assert outside == [], f"diff bytes outside registered writes: {[hex(i) for i in outside[:5]]}"
    # 3) 登记写入按应用序重放 == 合成镜像（含被裁决覆盖的合法交叠：
    #    card-wav 尾部横幅被 identity 终写覆盖）
    replay = bytearray(base)
    replay.extend(b"\x00" * (len(main) - len(base)))
    owner_order = ("spaf", "z8aio/chain", "z8aio/nraw", "cardwav", "z8aio/identity")
    replayed = 0
    for owner in owner_order:
        for w in r.applied.get(owner, []):
            end = w.offset + len(w.new)
            if end > len(replay):
                replay.extend(b"\x00" * (end - len(replay)))
            replay[w.offset:end] = w.new
            replayed += 1
    assert bytes(replay) == main, "registered-write replay != composed main"
    total = sum(len(v) for v in r.applied.values())
    assert replayed == total
    # 4) 追加区（base 尾之外）结构：非零内容恰在 card-wav 追加写入区间内
    #    （逐值一致性已由上面的重放断言承担——横幅被 identity 覆盖属合法交叠）
    appended = [w for w in r.applied.get("cardwav", []) if w.offset >= len(base)]
    grown = bytearray(main[len(base) :])
    covered = set()
    for w in appended:
        covered.update(range(w.offset - len(base), w.offset - len(base) + len(w.new)))
    for i in range(len(grown)):
        if i not in covered:
            assert grown[i] == 0, f"unexpected byte in appended pad at {hex(len(base) + i)}"


@pytest.mark.slow
def test_compose_audit_single_writer_and_coverage(composed):
    """单写者断言（身份 + 链 + R7 白名单）与对账表交点全覆盖。"""
    from z8aio import fixtures
    from z8aio.rules import (
        assert_coverage,
        assert_single_writer,
        conflict_intervals,
        identity_whitelist,
        load_rules,
    )

    main = composed["main"]
    base = reproduce_base().main.read_bytes()
    stock = fixtures.ensure_stock_main().read_bytes()
    fen_ws = diff_images(stock, base, "fenestra")
    r = composed["result"]

    # 落地写入集 → 逐字节 owner
    owners: dict[int, set[str]] = {}
    for w in fen_ws:
        for i in range(w.offset, w.offset + len(w.new)):
            owners.setdefault(i, set()).add("fenestra")
    for owner, writes in r.applied.items():
        for w in writes:
            for i in range(w.offset, min(w.offset + len(w.new), len(main))):
                owners.setdefault(i, set()).add(owner)
    # 白名单：身份（含 Build ID）+ 链位 + R7 交点 + 尾部横幅（card-wav 单元
    # 携带、identity 终写覆盖的合法双写者）+ N-RAW 接管位（spaf blob 与
    # z8aio/nraw 钩的合法双写者）
    entries = load_rules(Path("rules/reconciliation.json"))
    wl = identity_whitelist()
    wl.append((CHAIN_VA - VA_BASE, CHAIN_VA - VA_BASE + 4))
    wl.append((0x40F3E78C - VA_BASE, 0x40F3E78C - VA_BASE + 4))
    wl.append((0x40F3D814 - VA_BASE, 0x40F3D814 - VA_BASE + 4))
    wl.append((len(composed["main"]) - 13, len(composed["main"])))
    assert_single_writer(owners, whitelist=wl)

    # 交点全覆盖：落地写入集的两两交点
    sets = {
        "fenestra": fen_ws,
        "spaf": r.applied.get("spaf", []),
        "cardwav": r.applied.get("cardwav", []),
        "z8aio/chain": r.applied.get("z8aio/chain", []),
        "z8aio/nraw": r.applied.get("z8aio/nraw", []),
        "z8aio/identity": r.applied.get("z8aio/identity", []),
    }
    names = sorted(sets)
    intervals = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            pairs = [
                (x, y)
                for x in sets[a]
                for y in sets[b]
                if x.start < y.end and y.start < x.end
            ]
            intervals.extend(conflict_intervals({(a, b): pairs}))
    assert_coverage(entries, intervals)


@pytest.mark.slow
def test_compose_audit_id3137_residue(composed):
    """旧 id 3137（0xC41）在合成镜像 spaf 归属区零残留。

    编码分类（Task 9 方法论）：core 代码单元查 word32 与 cmp/add 的
    imm12；数据 span（含 AF blob）只查 word32 整字——blob 内
    `add w0,w8,#0xc41` 是 32 位常量 0x06001100+0xC41 的低位拼装
    （AF 资源 id 族，实测 0x40F3F684..0x40F3F6E4 连续 0xC3F..0xC42），
    非标题 id 触点，属合法内容。
    """
    main = composed["main"]
    r = composed["result"]
    spaf_writes = r.applied.get("spaf", [])
    core_w = next(w for w in spaf_writes if w.tag == "unit:core")
    hits = []
    for w in spaf_writes:
        for off in range(w.offset, w.offset + len(w.new) - 3, 4):
            word = struct.unpack_from("<I", main, off)[0]
            if word == 0xC41:
                hits.append(("word32", hex(VA_BASE + off), w.tag))
            elif w.tag == "unit:core" and (word >> 10) & 0xFFF == 0xC41:
                hits.append(("imm12", hex(VA_BASE + off), w.tag))
    assert hits == [], f"id 3137 residue in spaf-owned regions: {hits[:10]}"
    # 迁移后的新 id 0xCB7 在 core 分类器在场（cmp imm12）
    core = main[core_w.offset : core_w.offset + len(core_w.new)]
    found_cb7 = any(
        (struct.unpack_from("<I", core, i)[0] >> 10) & 0xFFF == 0xCB7
        for i in range(0, len(core) - 3, 4)
    )
    assert found_cb7, "migrated id 0xCB7 not present in spaf core"


@pytest.mark.slow
def test_compose_identity_and_chain_sites(composed):
    """链首字 = card-wav 桩入口；身份六处 = fenestra 形态 + 新 Build ID；
    尾部横幅 = 04.06.p0；整镜像上游版本字样零残留（终审 C2）。"""
    main = composed["main"]
    base = reproduce_base().main.read_bytes()
    # 链首
    head = struct.unpack_from("<I", main, CHAIN_VA - VA_BASE)[0]
    op = (head >> 26) & 0x3F
    assert op == 0x05, f"chain head is not b: {head:08x}"
    imm = head & 0x03FFFFFF
    tgt = CHAIN_VA + imm * 4
    assert tgt == 0x44F6D0F8  # card-wav 桩入口（Task 12 实测）
    # 身份三处 = base 值（04.06.p0 终写幂等）
    for off, n in ((0xEB29FC, 12), (0x14EAA90, 9), (0x4E04954, 9)):
        assert main[off : off + n] == base[off : off + n]
    # 尾部横幅（终审 C2：card-wav 的 04.23 横幅被 identity 终写覆盖）
    assert main[-13:] == b"Ver.04.06.p0\x00"
    # 整镜像上游版本字样零残留（5 字节串；终审：原检查只扫三处邻域）
    assert b"04.47" not in main
    assert b"04.23" not in main
    from z8aio.identity import BUILD_ID_OFF, compute_build_id

    bid = struct.unpack_from("<I", main, BUILD_ID_OFF)[0]
    assert bid == compute_build_id(main)
    assert bid != 0x03492697  # 与底座不同（镜像内容已变）
    # 菜单两位点 = fenestra 钩（Task 13 处置落地；b 的 imm26 带符号）
    for site, want in ((0x403DB694, 0x401EC564), (0x403AF53C, 0x401CC7CC)):
        w = struct.unpack_from("<I", main, site - VA_BASE)[0]
        op = (w >> 26) & 0x3F
        assert op == 0x05
        imm = w & 0x03FFFFFF
        if imm & 0x02000000:
            imm -= 0x04000000
        assert site + imm * 4 == want


@pytest.mark.slow
def test_compose_independent_envelope_decode(composed, tmp_path):
    """独立解封门禁（终审 #8）：用 nikon-fw-key-tool（另一套 XOR 恢复/CRC
    实现，与封包库无共享代码）解封合成包，验证模块目录、模块 CRC、
    包 CRC 与 eg 模块内容。"""
    import subprocess
    import sys

    from z8aio import fixtures

    repo = Path(__file__).resolve().parents[1]
    key = repo / "build" / "inputs" / "key.json"
    if not key.is_file():
        fw_dir = repo / "z8-qemu" / ".local" / "firmware"
        subprocess.run(
            [sys.executable, str(repo / "nikon-fw-key-tool" / "extract_key.py"),
             "--firmware-dir", str(fw_dir), "--out", str(key)],
            check=True, capture_output=True,
        )
    out_dec = tmp_path / "aio-independent.dec"
    proc = subprocess.run(
        [sys.executable, str(repo / "nikon-fw-key-tool" / "decrypt_firmware.py"),
         "--key", str(key), "--firmware", str(composed["result"].package),
         "--out", str(out_dec), "--force"],
        capture_output=True, text=True, timeout=300,
    )
    assert proc.returncode == 0, f"decrypt failed:\n{proc.stderr[-2000:]}"
    assert "package CRC verified" in proc.stdout
    assert "eg2070_0406p0.bi" in proc.stdout

    body = out_dec.read_bytes()[0x20:]
    assert struct.unpack_from(">4I", body, 0x20) == (5, 208, 0, 0)
    label, start, size, r0, r1 = struct.unpack_from(">16s4I", body, 0x30 + 2 * 32)
    assert label.rstrip(b"\0") == b"eg2070_0406p0.bi"
    assert (start, r0, r1) == (581844, 0, 0)
    eg = body[start : start + size]
    expected_eg = composed["main"] + binascii.crc_hqx(composed["main"], 0).to_bytes(
        2, "big"
    )
    assert eg == expected_eg
    assert binascii.crc_hqx(eg, 0) == 0
    # 未选模块与原厂包逐字节一致（独立解出的两边比对）
    stock_dec = tmp_path / "stock-independent.dec"
    proc2 = subprocess.run(
        [sys.executable, str(repo / "nikon-fw-key-tool" / "decrypt_firmware.py"),
         "--key", str(key), "--firmware", str(fixtures.STOCK_PACKAGE),
         "--out", str(stock_dec), "--force"],
        capture_output=True, text=True, timeout=300,
    )
    assert proc2.returncode == 0
    stock_body = stock_dec.read_bytes()[0x20:]
    for i in (0, 1, 3, 4):
        lbl, st, sz, _, _ = struct.unpack_from(">16s4I", body, 0x30 + i * 32)
        s_lbl, s_st, s_sz, _, _ = struct.unpack_from(">16s4I", stock_body, 0x30 + i * 32)
        assert (lbl, sz) == (s_lbl, s_sz)
        assert body[st : st + sz] == stock_body[s_st : s_st + sz]
    # 包头明文区的外场字段一致（前 20 字节是内容 SHA1，理应不同）
    assert out_dec.read_bytes()[0x14:0x20] == stock_dec.read_bytes()[0x14:0x20]


@pytest.mark.slow
def test_compose_envelope_roundtrip(composed):
    """封包回读：unpack 取回的 eg == main + CRC16；模块名与目录一致；未选模块不变。"""
    import sys

    from z8aio import fixtures

    CARDWAV = Path(__file__).resolve().parents[1] / "refs" / "z8-card-wav"
    sys.path.insert(0, str(CARDWAV))
    try:
        from z8cardwav import envelope as z8env, stack as z8stack
    finally:
        sys.path.remove(str(CARDWAV))

    stock_pkg = fixtures.STOCK_PACKAGE.read_bytes()
    package = z8env.Package(stock_pkg)
    pkt = composed["package"]
    main = composed["main"]
    eg_back = z8stack.unpack(package, pkt, "eg2070_0406p0.bi")
    expected_eg = main + binascii.crc_hqx(main, 0).to_bytes(2, "big")
    assert eg_back == expected_eg
    # 包体可回解且模块目录第 3 项（EG）长度 = eg 长度
    body = z8env.transform(pkt[32:], package.tables)
    label, start, size, r0, r1 = struct.unpack_from(">16s4I", body, 48 + 2 * 32)
    assert label.rstrip(b"\0") == b"eg2070_0406p0.bi"
    assert (start, size) == (581844, len(expected_eg))
    # 包头 20 字节 SHA1 与 AUTH_APPEND 校验由 unpack 内部完成
    # stock 包与合成包的前两个模块一致（pack 保留）
    stock_body = package.body
    assert body[:48] == stock_body[:48]
    assert body[208:524498] == stock_body[208:524498]  # 模块 1
    assert body[524498:581844] == stock_body[524498:581844]  # 模块 2 (_tpj01)
