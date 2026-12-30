"""合成器全流水线测试（slow）：双跑一致性、包长、审计断言、封包回读。"""

import binascii
import json
import struct
from pathlib import Path

import pytest

from z8aio import tail, z8ext_base
from z8aio.chain import CARDWAV_ID_DELTA, CARDWAV_ID_FIRST, CARDWAV_ID_LAST_EXCL
from z8aio.compose import SPAF_NEW_ID, compose
from z8aio.identity import pub_ver_words
from z8aio.writeset import Write, diff_images

VA_BASE = 0x40160000
CHAIN_VA = 0x4032E130
CHAIN_HANDLER_VA = 0x4136CFB8  # z8-extended 底座在链首挂的处理器（底座字 1440fba2）
# compose() 的落地顺序（按 owner），重放断言按它排
APPLIED_OWNER_ORDER = (
    "spaf",
    "z8aio/chain",
    "z8aio/nraw",
    "z8aio/bird_spaf",
    "z8aio/spaf_defaults",
    "cardwav",
    "z8aio/tail",
    "z8aio/liveguard",
    "z8aio/cwburst",
    "z8aio/identity",
)


def _id_residue(main, writes, value):
    """写入区内 value 的出现：word32 整字，或 cmp 族指令的 imm12。"""
    import capstone

    from z8aio.audit.stringids import _CMP_FAMILY

    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    hits = []
    for w in writes:
        start = -(-w.offset // 4) * 4  # 对齐到 4 字节
        for off in range(start, w.offset + len(w.new) - 3, 4):
            word = struct.unpack_from("<I", main, off)[0]
            if word == value:
                hits.append(("word32", hex(VA_BASE + off), w.tag))
                continue
            if (word >> 10) & 0xFFF != value:
                continue
            ins = next(md.disasm(struct.pack("<I", word), VA_BASE + off), None)
            if ins is not None and ins.mnemonic in _CMP_FAMILY:
                hits.append(("cmp-imm12", hex(VA_BASE + off), w.tag))
    return hits


@pytest.fixture(scope="module")
def composed(shared_compose) -> dict:
    return shared_compose


@pytest.mark.release
def test_compose_deterministic(tmp_path_factory, composed):
    """双跑逐字节一致（封包器无时间戳内嵌）；MAIN 与包都比底座长 tail.GROWTH 字节。"""
    out2 = tmp_path_factory.mktemp("aio-compose-2")
    r2 = compose(out_dir=out2)
    assert r2.main.read_bytes() == composed["main"]
    assert r2.package.read_bytes() == composed["package"]
    base = z8ext_base.reproduce_z8ext_base()
    assert len(composed["main"]) == base.main.stat().st_size + tail.GROWTH
    assert len(composed["package"]) == base.package.stat().st_size + tail.GROWTH


@pytest.mark.release
def test_compose_output_matches_the_release_manifest(composed):
    """收尾更新清单的保险：源码改了而清单没重跑发布脚本更新时，这里失败。

    这是全仓库唯一比对「当前合成」与 release-manifest.json 的检查。
    """
    import hashlib

    from z8aio import release

    m = release.load_manifest(Path(__file__).resolve().parents[1] / "release-manifest.json")
    r = composed["result"]
    assert r.main.stat().st_size == m.target_main.size
    assert hashlib.sha256(r.main.read_bytes()).hexdigest() == m.target_main.sha256
    assert r.package.stat().st_size == m.output.size
    assert hashlib.sha256(r.package.read_bytes()).hexdigest() == m.output.sha256


@pytest.mark.slow
def test_compose_audit_diff_decomposition(composed):
    """合成 main 对底座的 diff 恰等于已登记写入（spaf/cardwav/链/尾部层/身份）。"""
    main = composed["main"]
    base_res = z8ext_base.reproduce_z8ext_base()
    assert base_res.main.parent.name == f"base-z8ext-c471-{z8ext_base.Z8EXT_COMMIT[:7]}"
    base = base_res.main.read_bytes()
    r = composed["result"]
    assert len(main) == len(base) + tail.GROWTH

    # 1) 已登记写入区间（底座差异不在 applied 里；bytearray 标记，不逐字节建 int 集合）
    registered = bytearray(len(main))
    for owner, writes in r.applied.items():
        assert owner != "z8ext" and not owner.startswith("fenestra"), owner
        for w in writes:
            end = min(w.offset + len(w.new), len(registered))
            if w.offset < end:
                registered[w.offset:end] = b"\x01" * (end - w.offset)
    # 2) base 长度内每个差异字节都在登记区间内
    diff = [i for i in range(len(base)) if main[i] != base[i]]
    assert diff, "composed main identical to base (unexpected)"
    outside = [i for i in diff if not registered[i]]
    assert outside == [], f"diff bytes outside registered writes: {[hex(i) for i in outside[:5]]}"
    # 3) 登记写入按应用序重放 == 合成镜像（含被裁决覆盖的合法交叠：
    #    可执行映射记录的终点字段，cardwav 先写、z8aio/tail 后写）
    replay = bytearray(base)
    replay.extend(b"\x00" * (len(main) - len(base)))
    assert set(r.applied) == set(APPLIED_OWNER_ORDER), sorted(r.applied)
    replayed = 0
    for owner in APPLIED_OWNER_ORDER:
        for w in r.applied.get(owner, []):
            end = w.offset + len(w.new)
            assert end <= len(replay), f"{owner} {w.tag} writes past the image end"
            replay[w.offset:end] = w.new
            replayed += 1
    assert bytes(replay) == main, "registered-write replay != composed main"
    total = sum(len(v) for v in r.applied.values())
    assert replayed == total
    # 4) 追加区（base 尾之外）：每个非零字节都在某个 owner 的登记写入区间内。
    #    逐值一致性由上面的重放断言承担；card-wav 追加区之后的零填充（0x44F70708..0x44F71000）
    #    不属于任何写入，必须全零。
    grown = main[len(base) :]
    for i, byte in enumerate(grown):
        if byte:
            assert registered[len(base) + i], f"unexpected byte in appended area at {hex(len(base) + i)}"
    pad_lo, pad_hi = tail.CARDWAV_APPEND_END - VA_BASE, tail.PAGE_A - VA_BASE
    assert tail.padding(pad_lo) == bytes(pad_hi - pad_lo)
    assert not any(main[pad_lo:pad_hi])


@pytest.mark.slow
def test_compose_audit_single_writer_and_coverage(composed):
    """单写者断言（身份 + 链 + R7 白名单）与对账表交点全覆盖。"""
    from z8aio import fixtures
    from z8aio.rules import (
        assert_coverage,
        assert_single_writer,
        conflict_spans,
        identity_whitelist,
        load_rules,
    )

    main = composed["main"]
    base = z8ext_base.reproduce_z8ext_base().main.read_bytes()
    stock = fixtures.ensure_stock_main().read_bytes()
    z8ext_ws = diff_images(stock, base, "z8ext")
    r = composed["result"]

    # 落地写入集 → 逐字节 owner（底座差异的 owner 名是 z8ext）
    owners: dict[int, set[str]] = {}
    for w in z8ext_ws:
        for i in range(w.offset, w.offset + len(w.new)):
            owners.setdefault(i, set()).add("z8ext")
    for owner, writes in r.applied.items():
        for w in writes:
            for i in range(w.offset, min(w.offset + len(w.new), len(main))):
                owners.setdefault(i, set()).add(owner)
    # 白名单：身份（含 Build ID）+ 链位 + R7 交点 + N-RAW 接管位（spaf blob 与 z8aio/nraw 钩的
    # 合法双写者）+ 可执行映射记录的终点字段（cardwav 与 z8aio/tail 的合法双写者，R41）。
    # 尾部横幅不在名单里：只有 identity 写它。
    entries = load_rules(Path("rules/reconciliation.json"))
    wl = identity_whitelist()
    wl.append((CHAIN_VA - VA_BASE, CHAIN_VA - VA_BASE + 4))
    wl.append((0x40F3E78C - VA_BASE, 0x40F3E78C - VA_BASE + 4))
    wl.append((0x40F3D814 - VA_BASE, 0x40F3D814 - VA_BASE + 4))
    wl.append((0x40F411E8 - VA_BASE, 0x40F411E8 - VA_BASE + 4))  # spaf_defaults AF 门控钩
    wl.append((0x40F413B0 - VA_BASE, 0x40F413B0 - VA_BASE + 4))  # spaf_defaults 菜单绘制钩
    wl.append((0x40F41468 - VA_BASE, 0x40F41468 - VA_BASE + 4))  # spaf_defaults 菜单切换钩
    wl.append((0x44F6C330 - VA_BASE, 0x44F6C330 - VA_BASE + 4))  # liveguard 钩（card-wav 单元指令）
    wl.append((0x44F6C3D8 - VA_BASE, 0x44F6C3D8 - VA_BASE + 4))  # cwburst kind 门 1（card-wav 单元指令）
    wl.append((0x44F6C44C - VA_BASE, 0x44F6C44C - VA_BASE + 4))  # cwburst kind 门 2（card-wav 单元指令）
    wl.append((0x44F6C454 - VA_BASE, 0x44F6C454 - VA_BASE + 4))  # cwburst 槽 kind 常量（card-wav 单元指令）
    wl.append((0x40F9D00C - VA_BASE, 0x40F9D00C - VA_BASE + 4))  # cwburst 帘级 stop 钩位还原（card-wav 钩字）
    wl.append((0x44F16060 - VA_BASE, 0x44F16060 - VA_BASE + 4))  # 可执行映射记录的终点字段（cardwav、z8aio/tail）
    assert_single_writer(owners, whitelist=wl)
    # 尾部横幅 13 字节只有 identity 一个写者：不在白名单里，单写者断言照常通过
    assert {tuple(sorted(owners[off])) for off in range(len(main) - 13, len(main))} == {
        ("z8aio/identity",)
    }
    # 上面手写的白名单与 compose() 自己的白名单逐区间相同（身份位、有依据的多写者字节）
    from z8aio.compose import compose_whitelist

    assert sorted(wl) == sorted(set(compose_whitelist()))

    # 交点全覆盖：落地写入集的两两交点（各 owner 的写入都在 applied 里，没有模型层）
    sets = {"z8ext": z8ext_ws}
    for owner in APPLIED_OWNER_ORDER:
        assert owner in r.applied, owner
        sets[owner] = r.applied[owner]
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
            intervals.extend(conflict_spans({(a, b): pairs}))
    assert_coverage(entries, intervals)


@pytest.mark.slow
def test_compose_audit_id3137_residue(composed):
    """旧 id 3137（0xC41）在合成镜像 spaf 归属区零残留。

    编码分类：全部 spaf 落地区查 word32 整字与 cmp 族指令的
    imm12。数据 span（含 AF blob）里的 `add w0,w8,#0xc41`（0x40F3F6C4）是
    32 位常量 0x06001100+0xC41 的低位拼装（AF 资源 id 族，实测
    0x40F3F684..0x40F3F6E4 连续 0xC3F..0xC42），非标题 id 触点，属合法内容，
    所以残留检查只扩到 cmp 族，不把 add/sub 纳入。
    """
    main = composed["main"]
    r = composed["result"]
    spaf_writes = r.applied.get("spaf", [])
    core_w = next(w for w in spaf_writes if w.tag == "unit:core")
    hits = _id_residue(main, spaf_writes, 0xC41)
    assert hits == [], f"id 3137 residue in spaf-owned regions: {hits[:10]}"
    # 已知非触点仍在：AF blob 的 add w0,w8,#0xc41（word 0x11310500）
    assert struct.unpack_from("<I", main, 0x40F3F6C4 - VA_BASE)[0] == 0x11310500
    # 代码单元（core、arena）里 add、sub、subs、adds 的立即数也不得是旧 id
    import capstone

    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    units = [w for w in spaf_writes if w.tag in ("unit:core", "unit:arena")]
    assert len(units) == 2
    for w in units:
        for off in range(w.offset, w.offset + len(w.new) - 3, 4):
            word = struct.unpack_from("<I", main, off)[0]
            if (word >> 10) & 0xFFF != 0xC41:
                continue
            ins = next(md.disasm(struct.pack("<I", word), VA_BASE + off), None)
            assert ins is None or ins.mnemonic not in ("add", "sub", "adds", "subs"), (
                f"id 3137 residue in {w.tag} at {hex(VA_BASE + off)}: {ins.mnemonic} {ins.op_str}"
            )
    # 迁移后的新 id 在 core 分类器在场（cmp imm12）与字面量池在场
    core = main[core_w.offset : core_w.offset + len(core_w.new)]
    found = any(
        (struct.unpack_from("<I", core, i)[0] >> 10) & 0xFFF == SPAF_NEW_ID
        for i in range(0, len(core) - 3, 4)
    )
    assert found, f"migrated id {SPAF_NEW_ID:#x} not present in spaf core"
    assert struct.unpack_from("<I", core, 0x5CC)[0] == SPAF_NEW_ID


@pytest.mark.slow
def test_compose_new_ids(composed):
    """新 id 的构建期审计：spaf 标题 id 与 card-wav 的 21 个标签 id。"""
    from z8aio import fixtures
    from z8aio.audit.stringids import assert_new_ids
    from z8aio.harvest.cardwav import class_table_copy_offset, harvest_cardwav

    main = composed["main"]
    stock = fixtures.ensure_stock_main().read_bytes()
    cw = harvest_cardwav()
    class_off = class_table_copy_offset(cw, stock)
    assert class_off == 0x4E04B40  # VA 0x44F64B40（行表 264 B + 事件表 208 B 之后，实测）
    assert main[class_off : class_off + 0xC40] == stock[0x4320A3CC - VA_BASE : 0x4320A3CC - VA_BASE + 0xC40]
    # card-wav 桩入口两条 cmp 的立即数就是迁移后的区间
    entry = 0x44F6D0F8 - VA_BASE
    lo = (struct.unpack_from("<I", main, entry)[0] >> 10) & 0xFFF
    hi = (struct.unpack_from("<I", main, entry + 8)[0] >> 10) & 0xFFF
    assert (lo, hi) == (CARDWAV_ID_FIRST + CARDWAV_ID_DELTA, CARDWAV_ID_LAST_EXCL + CARDWAV_ID_DELTA)
    assert (lo, hi) == (0xFAE, 0xFC3)
    assert hi - lo == 21
    assert_new_ids(main, SPAF_NEW_ID, range(lo, hi), class_off)
    # 分类表副本（含 41 字节扩展）之后到代码单元之前全零：id ≥ 0xC69 的分类字节都是 0
    assert not any(main[class_off + 0xC40 + 41 : 0x4E0C000])
    # 旧取值零残留：spaf 的 0xCB7；card-wav 的上一版取值 0xEBA 到 0xECE 与上游原值
    # 0xC54 到 0xC68（区间两端、单元内指令与表区）
    applied = composed["result"].applied
    assert _id_residue(main, applied.get("spaf", []), 0xCB7) == []
    cw_all = applied.get("cardwav", []) + applied.get("z8aio/chain", [])
    for old in list(range(0xEBA, 0xECF)) + list(range(0xC54, 0xC69)):
        assert _id_residue(main, cw_all, old) == [], hex(old)


@pytest.mark.slow
def test_compose_identity_and_chain_sites(composed):
    """链首字 = card-wav 桩入口，链尾跳板回 z8-extended 处理器 0x401EE070；身份六处 =
    05.01.p1 + 新 Build ID；横幅在镜像末尾（页 D 末尾 13 字节）；整镜像上游版本字样零残留。"""
    from z8aio import fixtures

    main = composed["main"]
    base = z8ext_base.reproduce_z8ext_base().main.read_bytes()
    stock = fixtures.ensure_stock_main().read_bytes()
    from z8aio.identity import DEFAULT_VERSION

    pub_ver = ".".join(DEFAULT_VERSION.split(".")[:2])
    ver_bytes = f"{DEFAULT_VERSION}\0".encode("ascii")
    banner_bytes = f"Ver.{DEFAULT_VERSION}\0".encode("ascii")

    # 底座链首字：必须是跳往当前 CHAIN_HANDLER_VA 的 b 指令
    base_word = struct.unpack_from("<I", base, CHAIN_VA - VA_BASE)[0]
    assert (base_word >> 26) & 0x3F == 0x05
    base_imm = base_word & 0x03FFFFFF
    if base_imm & 0x02000000:
        base_imm -= 0x04000000  # imm26 有符号
    base_tgt = CHAIN_VA + base_imm * 4
    assert base_tgt == CHAIN_HANDLER_VA
    # 链首（合成后）
    head = struct.unpack_from("<I", main, CHAIN_VA - VA_BASE)[0]
    op = (head >> 26) & 0x3F
    assert op == 0x05, f"chain head is not b: {head:08x}"
    imm = head & 0x03FFFFFF
    tgt = CHAIN_VA + imm * 4
    assert tgt == 0x44F6D0F8  # card-wav 桩入口（实测）
    # 链尾跳板在尾部页 A +0x800，末指令指向 z8-extended 处理器 CHAIN_HANDLER_VA
    import capstone

    shim_w = next(w for w in composed["result"].applied["z8aio/chain"] if w.tag == "chain-shim")
    assert shim_w.offset == tail.UNITS["chain-shim"][0] - VA_BASE == 0x44F71800 - VA_BASE
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    shim_ins = list(md.disasm(main[shim_w.offset : shim_w.offset + len(shim_w.new)], VA_BASE + shim_w.offset))
    assert sum(i.size for i in shim_ins) == len(shim_w.new)
    assert shim_ins and shim_ins[-1].mnemonic == "b" and shim_ins[-1].op_str == f"#{CHAIN_HANDLER_VA:#x}"
    report = json.loads(composed["result"].report.read_text())
    assert report["chain"]["z8ext_handler"] == hex(CHAIN_HANDLER_VA)
    assert "base_handler" not in report["chain"] and "fenestra_handler" not in report["chain"]
    assert report["schema"] == "z8aio-compose/v2"
    # 身份三处：公共版本指令族由 identity 终写（不复用底座的 04.71 编码）；运行时/尾身份 = DEFAULT_VERSION
    assert main[0xEB29FC : 0xEB29FC + 12] == pub_ver_words(pub_ver)
    assert main[0xEB29FC : 0xEB29FC + 12] != base[0xEB29FC : 0xEB29FC + 12]
    assert base[0xEB29FC : 0xEB29FC + 12] == pub_ver_words("04.71")
    assert base[0x14EAA90 : 0x14EAA90 + 9] == b"04.71.p3\x00"
    assert main[0x14EAA90 : 0x14EAA90 + 9] == ver_bytes
    assert main[0x4E04954 : 0x4E04954 + 9] == ver_bytes
    # 尾部横幅：在镜像末尾 13 字节（页 D +0xFF3，VA 0x44F74FF3），前像是零页；
    # card-wav 的 04.23 横幅（原在 0x44F70708）不再进镜像，Write.old 保留零前像
    assert main[-13:] == banner_bytes
    tail_w = next(
        w for w in composed["result"].applied["z8aio/identity"] if w.tag == "identity:tail_banner"
    )
    assert tail_w.offset == tail.BANNER_VA - VA_BASE == len(main) - 13
    assert tail_w.old == bytes(13)
    assert tail_w.new == banner_bytes
    # card-wav 追加区止于 0x44F70708，之后的零填充到页 A 全零
    assert not any(main[tail.CARDWAV_APPEND_END - VA_BASE : tail.PAGE_A - VA_BASE])
    # 0x9C5A6 自 r31 起为运行数据（z8-extended 沿用），身份盖章不得触碰
    assert main[0x9C5A6 : 0x9C5A6 + 16] == base[0x9C5A6 : 0x9C5A6 + 16]
    # 整镜像上游版本字样零残留（5 字节串；终审：原检查只扫三处邻域）
    assert b"04.47" not in main
    assert b"04.23" not in main
    assert b"04.71" not in main  # z8-extended 底座的身份字样（底座里只出现在两处身份位）
    from z8aio.identity import BUILD_ID_OFF, compute_build_id

    bid = struct.unpack_from("<I", main, BUILD_ID_OFF)[0]
    assert bid == compute_build_id(main)
    assert bid != z8ext_base.BASE_BUILD_ID  # 与 z8-extended 底座不同（镜像内容已变）
    # 菜单位点：0x403AF53C 的窗口起点保持原厂字节；0x403DB694 保持底座的页面查找钩子
    # （z8-extended 的 ext_menu_page_lookup，底座字 17f77166）
    off = 0x403AF53C - VA_BASE
    assert main[off : off + 4] == stock[off : off + 4] == base[off : off + 4]
    off = 0x403DB694 - VA_BASE
    assert main[off : off + 4] == base[off : off + 4]
    hook_word = struct.unpack_from("<I", main, off)[0]
    assert (hook_word >> 26) & 0x3F == 0x05
    hook_imm = hook_word & 0x03FFFFFF
    if hook_imm & 0x02000000:
        hook_imm -= 0x04000000
    assert 0x403DB694 + hook_imm * 4 == 0x4136CEF8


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
        fw_dir = fixtures.FIRMWARE_DIR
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
        check=False, capture_output=True, text=True, timeout=300,
    )
    assert proc.returncode == 0, f"decrypt failed:\n{proc.stderr[-2000:]}"
    assert "package CRC verified" in proc.stdout
    from z8aio.identity import DEFAULT_VERSION, module_name

    mod_name = module_name(DEFAULT_VERSION)
    mod_bytes = mod_name if isinstance(mod_name, bytes) else mod_name.encode("ascii")
    mod_str = mod_bytes.decode("ascii")
    assert mod_str in proc.stdout

    body = out_dec.read_bytes()[0x20:]
    assert struct.unpack_from(">4I", body, 0x20) == (5, 208, 0, 0)
    label, start, size, r0, r1 = struct.unpack_from(">16s4I", body, 0x30 + 2 * 32)
    assert label.rstrip(b"\0") == mod_bytes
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
        check=False, capture_output=True, text=True, timeout=300,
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
        from z8cardwav import envelope as z8env
        from z8cardwav import stack as z8stack
    finally:
        sys.path.remove(str(CARDWAV))

    stock_pkg = fixtures.STOCK_PACKAGE.read_bytes()
    package = z8env.Package(stock_pkg)
    pkt = composed["package"]
    main = composed["main"]
    from z8aio.identity import DEFAULT_VERSION, module_name

    mod_name = module_name(DEFAULT_VERSION)
    mod_bytes = mod_name if isinstance(mod_name, bytes) else mod_name.encode("ascii")
    mod_str = mod_bytes.decode("ascii")
    eg_back = z8stack.unpack(package, pkt, mod_str)
    expected_eg = main + binascii.crc_hqx(main, 0).to_bytes(2, "big")
    assert eg_back == expected_eg
    # 包体可回解且模块目录第 3 项（EG）长度 = eg 长度
    body = z8env.transform(pkt[32:], package.tables)
    label, start, size, _r0, _r1 = struct.unpack_from(">16s4I", body, 48 + 2 * 32)
    assert label.rstrip(b"\0") == mod_bytes
    assert (start, size) == (581844, len(expected_eg))
    assert len(pkt) == len(composed["package"])
    # 包头 20 字节 SHA1 与 AUTH_APPEND 校验由 unpack 内部完成
    # stock 包与合成包的前两个模块一致（pack 保留）
    stock_body = package.body
    assert body[:48] == stock_body[:48]
    assert body[208:524498] == stock_body[208:524498]  # 模块 1
    assert body[524498:581844] == stock_body[524498:581844]  # 模块 2 (_tpj01)


# ---- L3：对账覆盖与单写者断言在构建里执行 ----


def test_audit_applied_rejects_unsanctioned_multi_writer_and_uncovered_conflict():
    from z8aio.compose import audit_applied
    from z8aio.rules import Entry, SingleWriterError, UncoveredConflict

    z8ext = [Write(0x1000, b"\x00" * 4, b"\x11" * 4, "z8ext", "z")]
    spaf = [Write(0x2000, b"\x00" * 4, b"\x22" * 4, "spaf", "a")]
    cardwav = [Write(0x2002, b"\x00\x00", b"\x33\x33", "cardwav", "b")]  # 与 spaf 交叠 2 字节
    applied = {"spaf": spaf, "cardwav": cardwav}
    with pytest.raises(SingleWriterError):
        audit_applied(0x3000, z8ext, applied, [])
    # 放进白名单后单写者断言通过，但交点没有对账条目
    wl = [(0x2000, 0x2004)]
    with pytest.raises(UncoveredConflict):
        audit_applied(0x3000, z8ext, applied, [], whitelist=wl)
    entry = [Entry(site="va:0x40162002", parties=["spaf", "cardwav"], rule="R2", action="t", expected={})]
    audit_applied(0x3000, z8ext, applied, entry, whitelist=wl)
    # 身份位（z8ext 写过、identity 终写）在默认白名单内；交点由对账表的 range: 条目覆盖。
    # audit_applied 给底座写入集的当事方名是 z8ext：条目的当事方写 fenestra 时交点无处置。
    ident = [Write(0x14EAA90, b"04.06.p0\x00", b"04.06.p0\x00", "z8aio/identity", "i")]
    z8ext_id = [Write(0x14EAA90, b"03.11\x00\x00\x00\x00", b"04.06.p0\x00", "z8ext", "zi")]
    id_entry = [Entry(site="range:0x4164AA90-0x4164AA99", parties=["z8ext", "z8aio/identity"], rule="R4", action="t", expected={})]
    audit_applied(0x3000, z8ext_id, {"z8aio/identity": ident}, id_entry)
    with pytest.raises(UncoveredConflict):
        audit_applied(0x3000, z8ext_id, {"z8aio/identity": ident}, [])
    with pytest.raises(UncoveredConflict, match="missing conflict pair"):
        audit_applied(
            0x3000,
            z8ext_id,
            {"z8aio/identity": ident},
            [Entry(site="range:0x4164AA90-0x4164AA99", parties=["fenestra", "z8aio/identity"], rule="R4", action="t", expected={})],
        )

    # 可执行映射记录的终点字段：card-wav 写它的记录，
    # z8aio/tail 再把终点字段（VA 0x44F16060，4 字节）从 0x44F71000 延到 0x44F75000。两个写者都
    # 登记在 applied 里，交点 3 字节由对账表 range:0x44F16050-0x44F16070 条目覆盖，单写者断言靠
    # 默认白名单（compose_whitelist，含 SANCTIONED_MULTI_WRITERS）放行，而且只放行终点字段的 4 字节。
    from z8aio import tail
    from z8aio.compose import REPO_ROOT, compose_whitelist
    from z8aio.rules import assert_single_writer, load_rules

    rec_off = 0x44F16050 - VA_BASE
    end_off = 0x44F16060 - VA_BASE
    pre, post = tail.EXEC_MAP_PREIMAGE, tail.EXEC_MAP_POSTIMAGE
    stock_rec = struct.pack("<IIQQQ", 1, 15, 0xA02AB5000, 0xA02AB5000, 0)
    exec_map = {
        "cardwav": [Write(rec_off + 0x11, stock_rec[0x11:0x15], pre[0x11:0x15], "cardwav", "exec-map-end")],
        "z8aio/tail": [Write(end_off, pre[0x10:0x14], post[0x10:0x14], "z8aio/tail", "exec-map-end-extend")],
    }
    main_len = rec_off + 0x100
    entries = load_rules(REPO_ROOT / "rules" / "reconciliation.json")
    audit_applied(main_len, [], exec_map, entries)  # 默认白名单加真表：通过
    # 只有白名单、没有条目：交点没有处置
    wl = [(end_off, end_off + 4)]
    with pytest.raises(UncoveredConflict):
        audit_applied(main_len, [], exec_map, [], whitelist=wl)
    # 条目缺一方：拒绝
    partial = [Entry(site="range:0x44F16050-0x44F16070", parties=["cardwav"], rule="R3", action="t", expected={})]
    with pytest.raises(UncoveredConflict, match="parties"):
        audit_applied(main_len, [], exec_map, partial, whitelist=wl)
    # 受制裁的只有终点字段的 4 字节
    default_wl = compose_whitelist()
    two = {"cardwav", "z8aio/tail"}
    assert_single_writer({off: two for off in range(end_off, end_off + 4)}, whitelist=default_wl)
    for off in (end_off - 1, end_off + 4, rec_off, end_off + 8):
        with pytest.raises(SingleWriterError):
            assert_single_writer({off: two}, whitelist=default_wl)


def test_default_out_dir_is_aio_z8ext():
    """默认输出目录按名字固定为 build/aio-z8ext。

    它同时是发布产物目录：scripts/build_release_patch.py 把补丁 Z_8_AIO_0501p1.patch 写在这里，
    tests/test_release_tool.py 与 tests/test_gui_controller.py 从这里读补丁。compose() 每次构建
    先删掉输出目录，所以单独调用 compose() 之后要重新运行 scripts/build_release_patch.py。
    build/aio 是 r32 底座时期的合成产物，没有测试读它。"""
    import z8aio.compose as compose_module

    assert compose_module.DEFAULT_OUT.name == "aio-z8ext"
    assert compose_module.DEFAULT_OUT == compose_module.REPO_ROOT / "build" / "aio-z8ext"
    assert compose_module.DEFAULT_OUT != compose_module.REPO_ROOT / "build" / "aio"


def test_compose_whitelist_leaves_the_banner_to_identity():
    """compose_whitelist 不放行横幅区间：只有 identity 写横幅，第二个写者被拒绝。

    可执行映射记录的终点字段（VA 0x44F16060 起 4 字节）仍在名单里：card-wav 与 z8aio/tail 都写它。"""
    from z8aio.compose import compose_whitelist
    from z8aio.rules import SingleWriterError, assert_single_writer

    wl = compose_whitelist()
    banner = range(tail.BANNER_VA - VA_BASE, tail.IMAGE_LEN)
    assert len(banner) == tail.BANNER_LEN and tail.BANNER_VA - VA_BASE + len(banner) == tail.IMAGE_LEN
    assert not any(lo <= off < hi for off in banner for lo, hi in wl)
    two = {"z8aio/identity", "cardwav"}
    with pytest.raises(SingleWriterError):
        assert_single_writer({off: two for off in banner}, whitelist=wl)
    assert_single_writer({off: {"z8aio/identity"} for off in banner}, whitelist=wl)
    end = 0x44F16060 - VA_BASE
    assert (end, end + 4) in wl
    assert_single_writer({off: {"cardwav", "z8aio/tail"} for off in range(end, end + 4)}, whitelist=wl)


@pytest.mark.slow
def test_compose_passes_real_write_sets_to_reconciliation(tmp_path, monkeypatch):
    """compose() 以当次构建的真实写入集执行对账审计。

    只验证 assert_coverage 与 assert_single_writer「被调用」不够：把
    audit_applied 的入参换成空集也能让那种断言通过。这里拦截
    audit_applied 本体，核对它收到的 z8ext 写入集、各层写入集与对账表
    条目都是真实内容。
    """
    import z8aio.compose as c
    from z8aio.rules import load_rules

    captured = []
    noted_tags: list[str] = []
    noted_ranges: list[tuple[str, int, int]] = []
    real = c.audit_applied
    real_note = c._Reconciler.note_applied

    def spy(main_len, z8ext_ws, applied, entries, whitelist=None):
        captured.append(
            {"main_len": main_len, "z8ext_ws": z8ext_ws, "applied": applied, "entries": entries}
        )
        return real(main_len, z8ext_ws, applied, entries, whitelist=whitelist)

    def spy_note(self, w):
        noted_tags.append(w.tag)
        noted_ranges.append((w.tag, w.offset, w.offset + len(w.new)))
        return real_note(self, w)

    monkeypatch.setattr(c, "audit_applied", spy)
    monkeypatch.setattr(c._Reconciler, "note_applied", spy_note)
    c.compose(out_dir=tmp_path / "aio")

    assert len(captured) == 1, f"audit_applied called {len(captured)} times"
    got = captured[0]
    owners = set(got["applied"])
    assert owners == set(APPLIED_OWNER_ORDER), f"unexpected owner set passed to audit: {sorted(owners)}"
    total = sum(len(v) for v in got["applied"].values())
    assert total >= 90, f"only {total} writes passed to audit_applied"
    assert len(got["z8ext_ws"]) >= 1000, f"only {len(got['z8ext_ws'])} z8ext writes passed"
    assert all(w.owner == "z8ext" for w in got["z8ext_ws"])
    assert got["entries"] == load_rules(c.REPO_ROOT / "rules" / "reconciliation.json")
    assert got["main_len"] == tail.IMAGE_LEN
    assert "nraw-shim" in noted_tags
    assert "nraw-hook" in noted_tags
    assert "unit:core" in noted_tags and "unit:arena" in noted_tags
    assert ("nraw-shim", 0x44F71840 - VA_BASE, 0x44F71868 - VA_BASE) in noted_ranges
    assert ("unit:core", tail.PAGE_A - VA_BASE, tail.PAGE_A - VA_BASE + tail.UNITS["spaf-core"][1]) in noted_ranges
    assert ("unit:arena", tail.PAGE_BC - VA_BASE, tail.PAGE_BC - VA_BASE + tail.UNITS["spaf-arena"][1]) in noted_ranges
    assert ("exec-map-end", 0x44F16060 - VA_BASE, 0x44F16064 - VA_BASE) in noted_ranges


# ---- L12：启动拷贝终点 ----


@pytest.mark.slow
def test_decode_copy_end_matches_stock_and_base():
    from z8aio import fixtures
    from z8aio.compose import decode_copy_end

    stock = fixtures.ensure_stock_main().read_bytes()
    base = z8ext_base.reproduce_z8ext_base().main.read_bytes()
    assert decode_copy_end(stock) == 0x408BF8F0
    assert decode_copy_end(base) == 0x40C00000 == z8ext_base.COPY_END_EXPECTED


@pytest.mark.slow
def test_copy_end_site_must_survive_overlays():
    from z8aio.compose import COPY_END_SITE, VA_BASE, copy_end_unchanged

    base = z8ext_base.reproduce_z8ext_base().main.read_bytes()
    assert copy_end_unchanged(base, base) == 0x40C00000
    img = bytearray(base)
    struct.pack_into("<I", img, COPY_END_SITE - VA_BASE + 4, 0xF2A00000 | (0x408B << 5) | 8)  # 某层把终点改小
    with pytest.raises(RuntimeError, match="copy end"):
        copy_end_unchanged(base, bytes(img))


def test_copy_end_assertion_accepts_only_the_base_value():
    """自有单元都在拷贝终点以上原地执行，断言只要求拷贝终点等于底座值 0x40C00000。

    原厂值 0x408BF8F0（任何叠加层把终点改小）与高于自有单元的值都拒绝：终点只能等于底座。"""
    from z8aio.compose import assert_copy_end

    assert assert_copy_end(0x40C00000) is None
    with pytest.raises(RuntimeError, match="copy end"):
        assert_copy_end(0x408BF8F0)
    with pytest.raises(RuntimeError, match="copy end"):
        assert_copy_end(0x44F75000)


def test_decode_copy_end_rejects_wrong_shape():
    from z8aio.compose import COPY_END_SITE, VA_BASE, decode_copy_end

    def image(words):
        img = bytearray(COPY_END_SITE - VA_BASE + 32)
        struct.pack_into(f"<{len(words)}I", img, COPY_END_SITE - VA_BASE, *words)
        return img

    movz = 0xD2800000 | (0x0000 << 5) | 8
    movk16 = 0xF2A00000 | (0x40C0 << 5) | 8
    movk32 = 0xF2C00000 | (0 << 5) | 8
    movk48 = 0xF2E00000 | (0 << 5) | 8
    with pytest.raises(RuntimeError):
        decode_copy_end(bytearray(COPY_END_SITE - VA_BASE + 32))  # 全零：一个 movz 都没有
    with pytest.raises(RuntimeError):
        decode_copy_end(image([movz, movk16]))  # 只填了两个半字
    with pytest.raises(RuntimeError):
        decode_copy_end(image([movk16, movz, movk32, movk48]))  # movk 在 movz 之前
    assert decode_copy_end(image([movz, movk16, movk32, movk48])) == 0x40C00000


# ---- M5：RAM 别名普查 ----


@pytest.mark.slow
def test_compose_ram_alias_census(composed):
    """终版镜像的别名普查：自有代码不落窗口，没有跨层交叉引用。

    可执行映射记录（文件 VA 0x44F16050）落在别名窗口里。写它的 card-wav 记录
    与 z8aio/tail 的终点字段都在对账条目 range:0x44F16050-0x44F16070 的区间内，按放行规则
    单列为放行写入，不计入窗口字节，也不产生交叉引用。"""
    import json

    ra = json.loads(composed["result"].report.read_text())["ram_alias"]
    assert ra["window"] == ["0x4b13000", "0x4dc0000", "0xa02808000"]
    own = [o for o in ra["window_bytes"] if o.startswith("z8aio/")]
    assert set(own) == {o for o in APPLIED_OWNER_ORDER if o.startswith("z8aio/")}
    assert all(ra["window_bytes"][o] == 0 and ra["references"][o] == 0 for o in own)
    assert "fenestra" not in ra["window_bytes"]
    assert ra["window_bytes"]["cardwav"] == 16  # 行表/事件表指针、刷新钩子（不含放行的记录写入）
    assert ra["window_bytes"]["spaf"] == 11632 and ra["window_bytes"]["z8ext"] > 0
    assert ra["cross_refs"] == []
    assert ra["references"]["cardwav"] == 2  # HOLDER 0xA028CB030 与行表指针 0xA028CB040
    # 放行写入：可执行映射记录（VA 0x44F16050，文件偏移 0x4DB6050）里 card-wav 改动的 12 个字节
    # （四段）和 z8aio/tail 的终点字段 4 字节，都在条目 range:0x44F16050-0x44F16070 内
    assert ra["sanctioned"] == {
        "cardwav": [["0x4db6050", "0x4db6051"], ["0x4db6059", "0x4db605d"], ["0x4db6061", "0x4db6065"], ["0x4db6069", "0x4db606c"]],
        "z8aio/tail": [["0x4db6060", "0x4db6064"]],
    }
    record_lo, record_hi = 0x44F16050 - VA_BASE, 0x44F16070 - VA_BASE
    assert all(record_lo <= int(s, 16) and int(e, 16) <= record_hi for spans in ra["sanctioned"].values() for s, e in spans)


# ---- R6（第三方裁决 2026-12-10）：幂等写入单列一类 ----


@pytest.mark.slow
def test_applied_contains_no_idempotent_writes(composed):
    """幂等写入（后像已等于底座字节）不得登记进 applied。"""
    base = z8ext_base.reproduce_z8ext_base().main.read_bytes()
    r = composed["result"]
    for owner in ("spaf", "cardwav"):
        for w in r.applied.get(owner, []):
            if w.offset + len(w.new) <= len(base):
                cur = base[w.offset : w.offset + len(w.new)]
                assert cur != w.new, (
                    f"idempotent write registered in applied[{owner}] "
                    f"at {hex(w.offset)} (tag {w.tag})"
                )


@pytest.mark.slow
def test_idempotent_bucket_contents(composed):
    """幂等单列一桶：spaf 6 条 + card-wav 4 条，共 10 条。

    - spaf 0x3B87B0/0x3B87BC：no-op span，字节等于原厂（上游为逐字节复现保留）。
    - spaf 0xDE1208/0xDE14DC/0xDE14F8：AF blob 内的补丁，blob span 已先写同值。
    - spaf 0xE7BC7C：与同偏移 span（type-consumer filter）重复的补丁。
    - cardwav 0x1CE130：链首字，z8aio/chain 已先写同值（b 0x44F6D0F8）。
    - cardwav 0xEB29FD（公共版本指令族里装「04」的一个字节）、0x14EAA91/0x4E04955（身份串里的「4」）：
      底座 04.71.p3 与 card-wav 04.23.w0 在这三处同值，底座已写同值。

    这些偏移和总数写死：输入都按哈希固定（原厂、底座、card-wav v0.1.1、
    spaf v36-lite），重新钉版之前不会变；换钉上游时需同步更新本测试。
    """
    import json

    r = composed["result"]
    idem = r.idempotent
    spaf_offs = sorted(w.offset for w in idem.get("spaf", []))
    cw_offs = sorted(w.offset for w in idem.get("cardwav", []))
    assert spaf_offs == [0x3B87B0, 0x3B87BC, 0xDE1208, 0xDE14DC, 0xDE14F8, 0xE7BC7C], [
        hex(x) for x in spaf_offs
    ]
    assert cw_offs == [0x1CE130, 0xEB29FD, 0x14EAA91, 0x4E04955], [hex(x) for x in cw_offs]
    assert set(idem) == {"spaf", "cardwav"}
    # 分桶与总量断言（z8-extended 底座上计数不变）：spaf 跳过 45（32 直通桩剔钩 + 4 条 carrier 重定向剔除
    # （z8aio/extbank.py，原入 applied，现为桶转移）+ 9 其它）；cardwav 落地 29
    # （in_main 27 + appended 2）、跳过 6（身份字节里与底座 04.71.p3 不同的那些，含 0xEB2A01）、幂等 4，合计 39；
    # 总登记数 163（spaf 100 + cardwav 39 + 自有 24：链 2、N-RAW 2、默认全开 4、尾部层 1、
    # Live 录音保护 2、连拍修复 8、身份 5）。合成不写模型，没有 pcnnp 与 qdata 的登记。
    base_res = z8ext_base.reproduce_z8ext_base()
    base = base_res.main.read_bytes()
    assert base_res.main.parent.name == f"base-z8ext-c471-{z8ext_base.Z8EXT_COMMIT[:7]}" and base_res.main.name == "main.main"
    assert len(r.skipped.get("spaf", [])) == 45
    cw_applied = r.applied.get("cardwav", [])
    cw_in_main = [w for w in cw_applied if w.offset < len(base)]
    cw_appended = [w for w in cw_applied if w.offset >= len(base)]
    assert len(cw_applied) == 29
    assert len(cw_in_main) == 27
    assert len(cw_appended) == 2
    assert len(r.skipped.get("cardwav", [])) == 6
    assert 0xEB2A01 in {w.offset for w in r.skipped.get("cardwav", [])}
    assert len(idem.get("cardwav", [])) == 4
    # applied["cardwav"] 与 IDENTITY_SITES 零交叠（R4 身份区拦截生效）
    from z8aio.rules import identity_whitelist

    for w in cw_applied:
        for lo, hi in identity_whitelist():
            assert not (w.start < hi and lo < w.end), (
                f"cardwav applied write {hex(w.offset)} ({w.tag}) overlaps identity site "
                f"[{hex(lo)}, {hex(hi)})"
            )
    total = sum(
        sum(len(v) for v in d.values())
        for d in (r.applied, r.idempotent, r.skipped)
    )
    assert total == 163
    assert {o: len(v) for o, v in r.applied.items()} == {
        "spaf": 49,
        "cardwav": 29,
        "z8aio/chain": 2,
        "z8aio/nraw": 2,
        "z8aio/spaf_defaults": 4,
        "z8aio/tail": 1,
        "z8aio/liveguard": 2,
        "z8aio/cwburst": 8,
        "z8aio/identity": 5,
    }
    report = json.loads(r.report.read_text())
    assert set(report["idempotent"]) == {"spaf", "cardwav"}
    assert {o: len(v) for o, v in report["idempotent"].items()} == {"spaf": 6, "cardwav": 4}


# ---- _Reconciler.decide 对 R4 身份区非 identity 写者的跳过顺序防线 ----


def _table_entries():
    """对账表真表（rules/reconciliation.json）。合成镜像的对账测试从它取条目。"""
    from z8aio.compose import REPO_ROOT
    from z8aio.rules import load_rules

    return load_rules(REPO_ROOT / "rules" / "reconciliation.json")


def test_reconciler_decide_r4_identity_skip_preserves_idempotent_order():
    """R4 身份区拦截位于 cur == w.old 分支内（cur == w.new 之后）。

    三条身份条目取自对账表真表（D23）：当事方列全 z8ext、spaf、cardwav 与 z8aio/identity。
    少了 spaf 或 cardwav，该方的身份写入在 decide 里会报错。

    - 0xEB2A01（r31 与原厂同为 0x25，cardwav 写 0x25 -> 0x45）：整写入落入 R4 身份区返回 skip；
    - 0xEB29FD / 0x14EAA91 / 0x4E04955（cur == w.new，cardwav）：先命中幂等返回 idempotent；
    - owner == z8aio/identity（cur == w.old）：不受拦截，返回 applied；
    - 非 R4 身份区的普通写入（cur == w.old）：照常返回 applied；
    - 跨 R4 身份区边界的部分交叠（cur == w.old）：抛 UncoveredConflict，不得静默写入；
    - cur != w.old 的 R4 身份区冲突仍须走归因与 parties 核验。
    """
    from z8aio.compose import _Reconciler
    from z8aio.rules import UncoveredConflict

    by_site = {e.site: e for e in _table_entries()}
    entries = [
        by_site["range:0x410129FC-0x41012A08"],
        by_site["range:0x4164AA90-0x4164AA99"],
        by_site["range:0x44F64954-0x44F6495D"],
    ]
    for e in entries:
        assert e.rule == "R4", e.site
        assert set(e.parties) == {"z8ext", "spaf", "cardwav", "z8aio/identity"}, e.site
    rec = _Reconciler(entries, base_ws=[])
    img = bytearray(0x4E04960)

    # 1) 模拟底座在 0xEB2A01 处与原厂同为 0x25，cardwav 写 0x25 -> 0x45：必须返回 skip
    img[0xEB2A01] = 0x25
    w_eb2a01 = Write(0xEB2A01, b"\x25", b"\x45", "cardwav", "pub_ver_byte")
    assert rec.decide(img, w_eb2a01, "cardwav") == "skip"

    # 2) 模拟 CardWAV 的 3 个幂等身份字节（cur == w.new）：必须维持 idempotent
    for off, val in ((0xEB29FD, b"\x80"), (0x14EAA91, b"4"), (0x4E04955, b"4")):
        img[off : off + 1] = val
        w_idem = Write(off, b"\x00", val, "cardwav", f"idem_{hex(off)}")
        assert rec.decide(img, w_idem, "cardwav") == "idempotent"

    # 3) z8aio/identity 写同区且 cur == w.old：允许 applied
    w_ident = Write(0xEB2A01, b"\x25", b"\x65", "z8aio/identity", "identity:pub_ver")
    assert rec.decide(img, w_ident, "z8aio/identity") == "applied"

    # 4) 非身份区普通写入且 cur == w.old：正常返回 applied
    img[0x1000:0x1004] = b"\x11\x22\x33\x44"
    w_other = Write(0x1000, b"\x11\x22\x33\x44", b"\x55\x66\x77\x88", "cardwav", "normal")
    assert rec.decide(img, w_other, "cardwav") == "applied"

    # 5) 跨 R4 身份区边界部分交叠（[0xEB29FB, 0xEB29FD) 仅末字节落入身份区）且 cur == w.old：必须报错
    img[0xEB29FB:0xEB29FD] = b"\xAA\xBB"
    w_partial = Write(0xEB29FB, b"\xAA\xBB", b"\xCC\xDD", "cardwav", "partial_id")
    with pytest.raises(UncoveredConflict, match="partially overlaps R4 identity"):
        rec.decide(img, w_partial, "cardwav")

    # 6) cur != w.old 落入 R4 身份区时，无归因或非 parties 写者必须抛 UncoveredConflict
    img[0xEB2A02] = 0x99
    w_unattr = Write(0xEB2A02, b"\x11", b"\x22", "cardwav", "unattributed_id")
    with pytest.raises(UncoveredConflict, match="not attributable"):
        rec.decide(img, w_unattr, "cardwav")

    rec_attr = _Reconciler(
        entries,
        base_ws=[Write(0xEB2A02, b"\x11", b"\x99", "z8ext", "z8ext_id")],
    )
    assert rec_attr.decide(img, w_unattr, "cardwav") == "skip"
    w_intruder = Write(0xEB2A02, b"\x11", b"\x22", "z8aio/other", "intruder_id")
    with pytest.raises(UncoveredConflict, match="parties"):
        rec_attr.decide(img, w_intruder, "z8aio/other")


def test_reconciler_decide_r4_identity_probes_abc():
    """AUD-07 Probe A/B/C：非 party 写 R4 身份区与跨界 R7+R4 身份区必须抛 UncoveredConflict。"""
    from z8aio.compose import _Reconciler
    from z8aio.rules import Entry, UncoveredConflict

    entries = [
        Entry(
            site="va:0x410129D0",
            parties=["z8aio/identity"],
            rule="R4",
            action="CRC16 hood",
        ),
        Entry(
            site="range:0x410129FC-0x41012A08",
            parties=["z8ext", "spaf", "cardwav", "z8aio/identity"],
            rule="R4",
            action="public version",
        ),
        Entry(
            site="va:0x40161000",
            parties=["z8ext", "spaf"],
            rule="R7",
            action="r7 test site",
        ),
        Entry(
            site="va:0x40161004",
            parties=["fenestra", "spaf", "z8aio/identity"],
            rule="R4",
            action="adjacent r4 identity",
        ),
    ]
    rec = _Reconciler(
        entries,
        base_ws=[Write(0x1000, b"\x00" * 4, b"\x99" * 4, "z8ext", "z8ext_r7")],
    )
    img = bytearray(0xEB2A10)

    # Probe A: 非 party（cardwav）写 CRC16 邻域 0xEB29D0 且 cur == w.old
    img[0xEB29D0:0xEB29D4] = b"\xd2\xff\xff\x17"
    w_probe_a = Write(0xEB29D0, b"\xd2\xff\xff\x17", b"\x00\x00\x00\x00", "cardwav", "probe_a")
    with pytest.raises(UncoveredConflict, match="parties"):
        rec.decide(img, w_probe_a, "cardwav")

    # Probe B: 非 party（z8aio/other）写 0xEB2A01 且 cur == w.old
    img[0xEB2A01] = 0x25
    w_probe_b = Write(0xEB2A01, b"\x25", b"\x45", "z8aio/other", "probe_b")
    with pytest.raises(UncoveredConflict, match="parties"):
        rec.decide(img, w_probe_b, "z8aio/other")

    # Probe C: 跨界 R7（0x1000..0x1004 冲突）+ R4 身份区（0x1004..0x1008 cur == w.old）
    img[0x1000:0x1004] = b"\x99" * 4
    img[0x1004:0x1008] = b"\x11" * 4
    w_probe_c = Write(
        0x1000,
        b"\x00" * 4 + b"\x11" * 4,
        b"\xAA" * 8,
        "spaf",
        "probe_c",
    )
    with pytest.raises(UncoveredConflict, match="R4 identity"):
        rec.decide(img, w_probe_c, "spaf")


def test_reconciler_nraw_shim_attribution():
    """nraw-shim 经 note_applied 登记后，其区间内的后续冲突可正确归因。

    合成条目用 R4 展示归因机制本身。对账表真表里管尾部四页的条目是 R6，它不让任何字节冲突通过：
    当事方在尾部页里的失配重写即使可以归因，也以 mixed rulings 停止构建。
    """
    from z8aio.compose import _Reconciler
    from z8aio.rules import Entry, UncoveredConflict

    shim_off = 0x44F71840 - VA_BASE  # nraw-shim：尾部页 A +0x840
    tail_entry = next(e for e in _table_entries() if e.site == "range:0x44F71000-0x44F74FF3")
    assert tail_entry.rule == "R6"
    assert {"spaf", "z8aio/nraw", "z8aio/cwburst"} <= set(tail_entry.parties)
    entry = [
        Entry(
            site=tail_entry.site,
            parties=["spaf", "z8aio/nraw", "cardwav"],
            rule="R4",
            action="synthetic tail window",
        )
    ]
    rec = _Reconciler(entry, base_ws=[])
    img = bytearray(shim_off + 0x40)
    img[shim_off : shim_off + 0x28] = b"\xAB" * 0x28
    later = Write(shim_off, b"\x00" * 4, b"\xCD" * 4, "cardwav", "overlap_nraw_shim")

    with pytest.raises(UncoveredConflict, match="not attributable"):
        rec.decide(img, later, "cardwav")

    rec.note_applied(Write(shim_off, b"\x00" * 0x28, b"\xAB" * 0x28, "z8aio/nraw", "nraw-shim"))
    assert rec.decide(img, later, "cardwav") == "skip"

    # 真表：同一个跳板区间由 R6 条目管辖，当事方自己的失配重写也停止构建
    real = _Reconciler([tail_entry], base_ws=[])
    real.note_applied(Write(shim_off, b"\x00" * 0x28, b"\xAB" * 0x28, "z8aio/nraw", "nraw-shim"))
    with pytest.raises(UncoveredConflict, match="mixed rulings"):
        real.decide(
            img,
            Write(shim_off, b"\x00" * 4, b"\xCD" * 4, "z8aio/nraw", "rewrite"),
            "z8aio/nraw",
        )


def test_reconciler_chain_entry_names_the_z8ext_handler():
    """链首条目（va:0x4032E130）按 z8-extended 底座书写，并管住三方在链首的写入。

    - expected.z8ext_word 是底座在链首的字，解出 b 0x401EE070，与 action 和 expected.z8ext_handler 一致；
    - spaf 在链首的两段写入（前像是原厂字）与底座冲突，按 R2 跳过；
    - card-wav 的钩字在链落地之前与底座冲突，按 R2 跳过；链落地之后与链首字同值，登记为幂等；
    - 链首字由 z8aio/chain 写入，前像等于底座字，落地；
    - 不在当事方名单里的层写链首，拒绝。
    """
    from z8aio.chain import _branch_target
    from z8aio.compose import _Reconciler
    from z8aio.rules import UncoveredConflict

    entry = next(e for e in _table_entries() if e.site == "va:0x4032E130")
    assert set(entry.parties) == {"z8ext", "cardwav", "spaf", "z8aio/chain"}
    assert entry.rule == "R2"
    handler = int(entry.expected["z8ext_handler"], 16)
    assert handler == 0x4136CFB8
    assert "0x4136CFB8" in entry.action
    assert entry.expected["miss_exit"] == "0x401FDD84"
    base_bytes = bytes.fromhex(entry.expected["z8ext_bytes"])
    base_word = struct.unpack("<I", base_bytes)[0]
    assert entry.expected["z8ext_word"] == f"{base_word:08x}"
    assert _branch_target(base_word, CHAIN_VA) == handler

    chain_off = CHAIN_VA - VA_BASE
    stock_word = bytes.fromhex(entry.expected["spaf_preimage"])
    cw_word = bytes.fromhex(entry.expected["cardwav_word"])
    spaf_word = bytes.fromhex("c4c7f917")  # spaf 的 fx_z8_menu_text 钩字：b 0x401A0040（换窗之前的入口）
    cw_hook = Write(chain_off, stock_word, cw_word, "cardwav", "diff[0x1ce130..0x1ce134)#0")
    rec = _Reconciler([entry], base_ws=[Write(chain_off, stock_word, base_bytes, "z8ext", "text-hook")])
    img = bytearray(chain_off + 4)
    img[chain_off : chain_off + 4] = base_bytes

    for tag in ("UI message3137 extended title lookup", "fx_z8_menu_text"):
        spaf_w = Write(chain_off, stock_word, spaf_word, "spaf", tag)
        assert rec.decide(img, spaf_w, "spaf") == "skip"
    assert rec.decide(img, cw_hook, "cardwav") == "skip"
    with pytest.raises(UncoveredConflict, match="parties"):
        stray = Write(chain_off, stock_word, cw_word, "z8aio/other", "stray")
        rec.decide(img, stray, "z8aio/other")

    head = Write(chain_off, base_bytes, cw_word, "z8aio/chain", "chain-head")
    assert rec.decide(img, head, "z8aio/chain") == "applied"
    img[chain_off : chain_off + 4] = cw_word
    rec.note_applied(head)
    assert rec.decide(img, cw_hook, "cardwav") == "idempotent"


def test_reconciler_exec_map_end_field_takes_the_cardwav_record_as_preimage():
    """尾部层延长可执行映射的终点（range:0x44F16050-0x44F16070）。

    - 前像是 card-wav 的记录（tail.EXEC_MAP_PREIMAGE）时，z8aio/tail 对终点字段的写入落地；
    - 前像不符时不自动合成：条目是 R3，规则引擎没有合成路径，可归因的冲突以 mixed rulings 停止构建；
    - 前像不符且无法归因（没有先序写者写过这条记录）也停止构建；
    - 当事方只有 cardwav 与 z8aio/tail，别的层写这条记录会被拒绝。
    """
    from z8aio import tail
    from z8aio.compose import _Reconciler
    from z8aio.rules import UncoveredConflict

    entry = next(e for e in _table_entries() if e.site == "range:0x44F16050-0x44F16070")
    assert set(entry.parties) == {"cardwav", "z8aio/tail"}
    assert entry.rule == "R3"
    rec_off = tail.EXEC_MAP_VA - VA_BASE
    end_off = rec_off + 0x10
    pre, post = tail.EXEC_MAP_PREIMAGE, tail.EXEC_MAP_POSTIMAGE
    # 两个记录只有终点字段（+0x10 起 4 字节）不同
    assert pre[:0x10] == post[:0x10] and pre[0x14:] == post[0x14:]
    extend = Write(end_off, pre[0x10:0x14], post[0x10:0x14], "z8aio/tail", "exec-map-end")

    rec = _Reconciler([entry], base_ws=[])
    img = bytearray(rec_off + 32)
    img[rec_off : rec_off + 32] = pre
    assert rec.decide(img, extend, "z8aio/tail") == "applied"
    img[end_off : end_off + 4] = post[0x10:0x14]
    assert rec.decide(img, extend, "z8aio/tail") == "idempotent"

    # 原厂记录：card-wav 没有写过它的记录，前像不符
    stock_rec = struct.pack("<IIQQQ", 1, 15, 0xA02AB5000, 0xA02AB5000, 0)
    img[rec_off : rec_off + 32] = stock_rec
    with pytest.raises(UncoveredConflict, match="not attributable"):
        _Reconciler([entry], base_ws=[]).decide(img, extend, "z8aio/tail")
    rec.note_applied(Write(rec_off, b"\x00" * 32, stock_rec, "cardwav", "stock-record"))
    with pytest.raises(UncoveredConflict, match="mixed rulings"):
        rec.decide(img, extend, "z8aio/tail")
    with pytest.raises(UncoveredConflict, match="parties"):
        stray = Write(end_off, pre[0x10:0x14], post[0x10:0x14], "z8aio/chain", "stray")
        rec.decide(img, stray, "z8aio/chain")


def test_compose_failure_preserves_existing_out_dir(tmp_path, monkeypatch):
    """compose() 中途校验或读取失败时，不得先删除既有 out_dir。"""
    import z8aio.compose as c

    out_dir = tmp_path / "existing-aio"
    out_dir.mkdir()
    sentinel = out_dir / "keep.txt"
    sentinel.write_text("do not delete")

    def boom():
        raise RuntimeError("simulated early failure")

    monkeypatch.setattr(c.fixtures, "ensure_stock_main", boom)
    with pytest.raises(RuntimeError, match="simulated early failure"):
        c.compose(out_dir=out_dir)

    assert out_dir.is_dir()
    assert sentinel.read_text() == "do not delete"

@pytest.mark.slow
def test_compose_writes_no_model(composed):
    """合成不写模型（卡上文件方案）：QData 与 PCNNP 的七个区域和描述表
    等于原厂（z8ext_facts.REGIONS），report.json 记下方案。"""
    from z8aio import fixtures, z8ext_facts
    from z8aio.identity import BUILD_ID_OFF, compute_build_id

    main = composed["main"]
    stock = fixtures.ensure_stock_main().read_bytes()
    r = composed["result"]

    assert len(main) == len(stock) + tail.GROWTH
    model_owners = {"z8aio/pcnnp", "z8aio/qdata"}
    assert not model_owners & (set(r.applied) | set(r.skipped) | set(r.idempotent))
    model_regions = {
        name: span for name, span in z8ext_facts.REGIONS.items() if name.startswith(("qdata-", "pcnnp-"))
    }
    assert len(model_regions) == 8  # 两条 QData、五条 PCNNP 记录、PCNNP 描述表
    for name, (va, length) in model_regions.items():
        lo = va - VA_BASE
        assert main[lo : lo + length] == stock[lo : lo + length], f"model region {name} differs from stock"
    report = json.loads(r.report.read_text())
    assert report["models"] == "card-file scheme"
    assert "pcnnp" not in report and "qdata" not in report

    expected_bid = compute_build_id(main)
    actual_bid = struct.unpack_from("<I", main, BUILD_ID_OFF)[0]
    assert r.build_id == expected_bid
    assert actual_bid == expected_bid


# ---- extbank 修复：扩展拍摄菜单库开关持久化（见 src/z8aio/extbank.py） ----

@pytest.mark.slow
def test_compose_extbank_item_entries_restored(composed):
    """两条被 spaf carrier 补丁劫持的 DS 条目表字段逐字节回归原厂；保存桩事务已作废。"""
    import json

    from z8aio import extbank, fixtures

    main = composed["main"]
    stock = fixtures.ensure_stock_main().read_bytes()
    for entry_va in (extbank.PHOTO_ITEM_ENTRY_VA, extbank.EXTBANK_ITEM_ENTRY_VA):
        off = entry_va - VA_BASE
        assert bytes(main[off : off + extbank.ITEM_ENTRY_LEN]) == bytes(
            stock[off : off + extbank.ITEM_ENTRY_LEN]
        ), f"DS item entry at {hex(entry_va)} diverges from stock"
    # 具体到关键字段：开关（DS 0x0200054B）storage 应回到 0xA03D481C8
    ext_off = extbank.EXTBANK_ITEM_ENTRY_VA - VA_BASE
    assert struct.unpack_from("<Q", main, ext_off + 8)[0] == 0xA03D481C8
    assert struct.unpack_from("<Q", main, ext_off + 16)[0] == 0x4402E3F0
    # 照片侧条目（DS 0x02001D76）同样回归
    photo_off = extbank.PHOTO_ITEM_ENTRY_VA - VA_BASE
    assert struct.unpack_from("<Q", main, photo_off + 8)[0] == 0xA03D702F4
    assert struct.unpack_from("<Q", main, photo_off + 16)[0] == 0x440393C4
    # 报告登记：4 条 carrier 补丁入 skipped、保存桩 acquire 位已替换
    report = json.loads(composed["result"].report.read_text())
    eb = report["extbank"]
    assert {w["tag"] for w in eb["dropped_carriers"]} == set(extbank.CARRIER_PATCH_TAGS)
    stub = eb["toggle_stub_neutralized"]
    assert stub["new_word"] == hex(extbank.MOV_X0_XZR)
    va = int(stub["va"], 16)
    assert struct.unpack_from("<I", main, va - VA_BASE)[0] == extbank.MOV_X0_XZR
    # skipped 桶里能看到 4 条剔除登记
    skipped_spaf = report["skipped"]["spaf"]
    assert {w["tag"] for w in skipped_spaf if w["tag"] in extbank.CARRIER_PATCH_TAGS} == set(
        extbank.CARRIER_PATCH_TAGS
    )


# ---- cwburst 修复：card-wav 连拍 kind 集合 + 尾段释放点（见 src/z8aio/cwburst.py） ----

@pytest.mark.slow
def test_compose_cwburst_patches(composed):
    """五处补丁字与三段跳板在合成镜像中就位；帘级 stop 位点已还原原厂。"""
    import json

    from z8aio import cwburst, fixtures

    main = composed["main"]
    stock = fixtures.ensure_stock_main().read_bytes()
    cwburst.assert_cwburst(main, stock)
    report = json.loads(composed["result"].report.read_text())
    cb = report["cwburst"]
    assert cb["cxx_kinds"] == [hex(k) for k in cwburst.CXX_KINDS]
    assert cb["cxx_kind_mask"] == hex(cwburst.CXX_KIND_MASK)
    assert {k for k in cb if k.startswith("shim_")} == {"shim_a", "shim_b", "shim_c"}
    # 结构性抽查：帘级 stop 位点等于原厂、序列收尾位点是跳进 shim_c 的 b
    assert struct.unpack_from("<I", main, cwburst.FRAME_STOP_HOOK_VA - VA_BASE)[0] == (
        struct.unpack_from("<I", stock, cwburst.FRAME_STOP_HOOK_VA - VA_BASE)[0]
    )
    w = struct.unpack_from("<I", main, cwburst.SEQ_END_VA - VA_BASE)[0]
    assert (w & 0xFC000000) == 0x14000000
    # 跳板区之前的零区仍为零（未越界写入）
    gap = main[cwburst.SHIM_BASE - VA_BASE - 0x20 : cwburst.SHIM_BASE - VA_BASE]
    assert not any(gap)


# ---- 步骤 5a：延长 card-wav 的可执行映射终点 ----


def test_extend_exec_map_refuses_a_wrong_preimage():
    """前像不是 card-wav 写入的记录时不写，报错带记录地址 0x44f16050；前像相符时写入后像并核对结果。

    这条记录决定尾部四页能否执行（D22）。card-wav 没有写过它的记录（原厂记录）或者记录被
    别的层改过时，合成必须停下，不能把一条不认识的记录改成后像。"""
    from z8aio import compose as compose_module

    rec = tail.EXEC_MAP_VA - VA_BASE
    assert rec == 0x44F16050 - VA_BASE
    # 全零：不是 card-wav 的记录
    img = bytearray(rec + 32)
    with pytest.raises(RuntimeError, match="0x44f16050"):
        compose_module.extend_exec_map(img)
    assert img == bytearray(rec + 32)  # 拒绝时一个字节都不写
    # 原厂记录（计数 1，起点和终点都是 0xA02AB5000）：也不是 card-wav 的记录
    stock_rec = struct.pack("<IIQQQ", 1, 15, 0xA02AB5000, 0xA02AB5000, 0)
    img[rec : rec + 32] = stock_rec
    with pytest.raises(RuntimeError, match="0x44f16050"):
        compose_module.extend_exec_map(img)
    assert img[rec : rec + 32] == stock_rec
    # 镜像比记录短：同样拒绝，不是 IndexError
    with pytest.raises(RuntimeError, match="0x44f16050"):
        compose_module.extend_exec_map(bytearray(rec + 8))
    # 后像当输入（重跑）：前像已不是 card-wav 的记录，同样拒绝
    img[rec : rec + 32] = tail.EXEC_MAP_POSTIMAGE
    with pytest.raises(RuntimeError, match="0x44f16050"):
        compose_module.extend_exec_map(img)
    assert img[rec : rec + 32] == tail.EXEC_MAP_POSTIMAGE
    # 前像相符：写入后像，记录之外不动
    img[rec : rec + 32] = tail.EXEC_MAP_PREIMAGE
    compose_module.extend_exec_map(img)
    assert img[rec : rec + 32] == tail.EXEC_MAP_POSTIMAGE
    assert img[:rec] == bytes(rec) and len(img) == rec + 32
    assert tail.EXEC_MAP_POSTIMAGE[0x10:0x18] == struct.pack("<Q", tail.TAIL_END)


def test_assert_branches_in_range_rejects_a_far_branch():
    """分支距离断言：挂钩字必须是一条 b 或 bl，挂钩点到目标、自有单元里每条 b、bl 到
    目标的距离都要小于 128 MiB。距离正好 128 MiB 的字能编码，但在断言之外。"""
    from z8aio.compose import assert_branches_in_range
    from z8aio.relocate import reencode_branch

    chain_va, shim_va = 0x4032E130, tail.UNITS["chain-shim"][0]
    head = reencode_branch(0x14000000, chain_va, 0x44F6D0F8)
    miss = reencode_branch(0x14000000, 0x44F71068, shim_va)
    back = reencode_branch(0x14000000, shim_va + 0x1C, CHAIN_HANDLER_VA)
    call = reencode_branch(0x94000000, shim_va, 0x4019F020)
    # 挂钩点两条 b、跳板体一条 b 一条 bl：都不抛
    assert assert_branches_in_range([(chain_va, head), (0x44F71068, miss)], [(shim_va, struct.pack("<II", call, back))]) is None
    # 挂钩字不是分支：报错
    with pytest.raises(RuntimeError, match="not a b or bl"):
        assert_branches_in_range([(chain_va, 0xD2958909)], [])
    # 最远的可编码正距离（0x7FFFFFC 字节）在断言之内；负方向正好 128 MiB 的字能编码，断言拒绝
    near = 0x14000000 | 0x1FFFFFC  # b pc+0x7FFFFFC，目标 0x4832E12C
    exact = 0x14000000 | 0x2000000  # b pc-0x8000000，目标 0x3832E130
    assert chain_va + 0x7FFFFFC == 0x4832E12C and chain_va - tail.BRANCH_REACH == 0x3832E130
    assert assert_branches_in_range([(chain_va, near)], []) is None
    with pytest.raises(ValueError, match="spans 0x8000000 bytes"):
        assert_branches_in_range([(chain_va, exact)], [])
    with pytest.raises(ValueError, match="spans 0x8000000 bytes"):
        assert_branches_in_range([], [(chain_va, struct.pack("<I", exact))])
    # 单元里不对齐到 4 字节的字不当作指令；非分支的字（movz、b.cond、cbz）不查
    mixed = struct.pack("<III", 0xD2958909, 0x54000069, 0x34000008) + b"\x00\x00\x00\x00"
    assert assert_branches_in_range([], [(chain_va, mixed)]) is None
    # liveguard 跳板（页 A +0x880）里 +0x04 的 bl 调 runtime()（0x4019F020）：自有单元里最远的一条
    # 分支，0x4DD2864 字节（约 78 MiB），在断言之内；+0x08 的 bl 调 wanted() 是第二远
    lg_va = tail.UNITS["liveguard-shim"][0]
    longest = reencode_branch(0x94000000, lg_va + 4, 0x4019F020)
    second = reencode_branch(0x94000000, lg_va + 8, 0x4019FB0C)
    assert lg_va == 0x44F71880 and lg_va + 4 - 0x4019F020 == 0x4DD2864
    assert lg_va + 8 - 0x4019FB0C == 0x4DD1D7C
    assert assert_branches_in_range([], [(lg_va, bytes(4) + struct.pack("<II", longest, second))]) is None
