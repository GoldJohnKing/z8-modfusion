"""合成器流水线测试（slow）：双跑一致性、包长、审计断言、封包回读。"""

import binascii
import json
import struct
from pathlib import Path

import pytest

from z8aio import identity, z8ext_base
from z8aio.compose import IDENTITY_WRITES, MAIN_STOCK_LEN, compose
from z8aio.writeset import Write, diff_images

VA_BASE = 0x40160000
CHAIN_VA = 0x4032E130


@pytest.fixture(scope="module")
def composed(shared_compose) -> dict:
    return shared_compose


@pytest.mark.slow
def test_compose_deterministic(tmp_path_factory, composed):
    """双跑逐字节一致（封包器无时间戳内嵌）；MAIN 与包都是原厂长度，和底座的包一样长。"""
    out2 = tmp_path_factory.mktemp("aio-compose-2")
    r2 = compose(out_dir=out2)
    assert r2.main.read_bytes() == composed["main"]
    assert r2.package.read_bytes() == composed["package"]
    base = z8ext_base.reproduce_z8ext_base()
    assert len(composed["main"]) == base.main.stat().st_size == MAIN_STOCK_LEN
    assert len(composed["package"]) == base.package.stat().st_size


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
    """合成 main 对底座的 diff 恰等于已登记的身份写入；按登记重放等于合成镜像。"""
    main = composed["main"]
    base_res = z8ext_base.reproduce_z8ext_base()
    assert base_res.main.parent.name == f"base-z8ext-c471-{z8ext_base.Z8EXT_COMMIT[:7]}"
    base = base_res.main.read_bytes()
    r = composed["result"]
    assert len(main) == len(base) == MAIN_STOCK_LEN

    # 1) 只有身份一个 owner，五处各一条写入
    assert set(r.applied) == {"z8aio/identity"}
    writes = r.applied["z8aio/identity"]
    assert [w.tag for w in writes] == [tag for _, _, tag in IDENTITY_WRITES]
    registered = bytearray(len(main))
    for w in writes:
        registered[w.offset : w.offset + len(w.new)] = b"\x01" * len(w.new)
    # 2) 每个与底座不同的字节都在登记写入区间内
    diff = [i for i in range(len(base)) if main[i] != base[i]]
    assert diff, "composed main identical to base (unexpected)"
    outside = [i for i in diff if not registered[i]]
    assert outside == [], f"diff bytes outside registered writes: {[hex(i) for i in outside[:5]]}"
    # 3) 登记写入重放 == 合成镜像
    replay = bytearray(base)
    for w in writes:
        replay[w.offset : w.offset + len(w.new)] = w.new
    assert bytes(replay) == main, "registered-write replay != composed main"


@pytest.mark.slow
def test_compose_audit_single_writer_and_coverage(composed):
    """单写者断言（只有身份位是双写者）与对账表交点全覆盖。"""
    from z8aio.compose import compose_whitelist
    from z8aio.rules import (
        assert_coverage,
        assert_single_writer,
        conflict_spans,
        load_rules,
    )

    main = composed["main"]
    base = z8ext_base.reproduce_z8ext_base().main.read_bytes()
    from z8aio import fixtures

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
    wl = compose_whitelist()
    assert_single_writer(owners, whitelist=wl)
    # 双写者只出现在身份位（底座写过自己的身份，identity 终写），其余字节都不在名单外双写
    multi = {off for off, o in owners.items() if len(o) > 1}
    assert multi, "no multi-writer byte: the identity sites do not overlap the base writes"
    stray = [off for off in multi if not any(lo <= off < hi for lo, hi in wl)]
    assert stray == [], f"multi-writer bytes outside the identity sites: {[hex(o) for o in stray[:5]]}"
    # 横幅：底座写自己的横幅，identity 终写。与原厂相同的字节（前缀 'Ver.0'）只有 identity 一个写者，
    # 不同的字节才有两个写者。
    banner = range(len(main) - identity.TAIL_BANNER_LEN, len(main))
    banner_multi = {off for off in banner if len(owners[off]) > 1}
    assert banner_multi
    assert {tuple(sorted(owners[off])) for off in banner_multi} == {("z8aio/identity", "z8ext")}

    # 交点全覆盖：底座写入集与身份写入集的每一处交点恰有一条对账条目
    entries = load_rules(Path("rules/reconciliation.json"))
    sets = {"z8ext": z8ext_ws, **r.applied}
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
    assert intervals, "the identity writes do not overlap the base writes"
    assert_coverage(entries, intervals)


@pytest.mark.slow
def test_compose_identity_sites(composed):
    """身份五处 = DEFAULT_VERSION 加新 Build ID，横幅在镜像末尾；文本链链首字保持底座的值；
    底座的版本字样零残留。"""
    main = composed["main"]
    base = z8ext_base.reproduce_z8ext_base().main.read_bytes()
    version = identity.DEFAULT_VERSION
    pub_ver = ".".join(version.split(".")[:2])
    ver_bytes = f"{version}\0".encode("ascii")
    banner_bytes = f"Ver.{version}\0".encode("ascii")

    # 文本链链首字：合成镜像等于底座，是一条指向 z8-extended 处理器的 b
    head = main[CHAIN_VA - VA_BASE : CHAIN_VA - VA_BASE + 4]
    assert head == base[CHAIN_VA - VA_BASE : CHAIN_VA - VA_BASE + 4]
    word = struct.unpack("<I", head)[0]
    assert (word >> 26) & 0x3F == 0x05
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    assert CHAIN_VA + imm * 4 == z8ext_base.CHAIN_HANDLER_VA

    # 身份三处：公共版本指令族由 identity 终写；运行时身份与尾身份 = DEFAULT_VERSION
    assert main[0xEB29FC : 0xEB29FC + 12] == identity.pub_ver_words(pub_ver)
    assert main[0xEB29FC : 0xEB29FC + 12] != base[0xEB29FC : 0xEB29FC + 12]
    assert base[0xEB29FC : 0xEB29FC + 12] == identity.pub_ver_words(
        z8ext_base.BASE_IDENTITY.rsplit(".", 1)[0]
    )
    assert base[0x14EAA90 : 0x14EAA90 + 9] == f"{z8ext_base.BASE_IDENTITY}\0".encode("ascii")
    assert main[0x14EAA90 : 0x14EAA90 + 9] == ver_bytes
    assert main[0x4E04954 : 0x4E04954 + 9] == ver_bytes
    # 横幅：镜像末尾 13 字节，前像是底座自己的横幅
    assert main[-13:] == banner_bytes
    banner_w = next(
        w for w in composed["result"].applied["z8aio/identity"] if w.tag == "identity:tail_banner"
    )
    assert banner_w.offset == len(main) - 13
    assert banner_w.new == banner_bytes
    assert banner_w.old == f"Ver.{z8ext_base.BASE_IDENTITY}\0".encode("ascii")
    # 0x9C5A6 自 r31 起为运行数据（z8-extended 沿用），身份盖章不得触碰
    assert main[0x9C5A6 : 0x9C5A6 + 16] == base[0x9C5A6 : 0x9C5A6 + 16]
    # 整镜像上游版本字样零残留（5 字节串）
    for text in (b"04.47", b"04.23", b"04.71"):
        assert text not in main, text
    bid = struct.unpack_from("<I", main, identity.BUILD_ID_OFF)[0]
    assert bid == identity.compute_build_id(main) == composed["result"].build_id
    assert bid != z8ext_base.BASE_BUILD_ID  # 与 z8-extended 底座不同


@pytest.mark.slow
def test_compose_independent_envelope_decode(composed, tmp_path):
    """独立解封门禁：用 nikon-fw-key-tool（另一套 XOR 恢复与 CRC 实现，与封包库无共享代码）
    解封合成包，验证模块目录、模块 CRC、包 CRC 与 eg 模块内容。"""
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
    mod_bytes = identity.module_name(identity.DEFAULT_VERSION)
    assert mod_bytes.decode("ascii") in proc.stdout

    body = out_dec.read_bytes()[0x20:]
    assert struct.unpack_from(">4I", body, 0x20) == (5, 208, 0, 0)
    label, start, size, r0, r1 = struct.unpack_from(">16s4I", body, 0x30 + 2 * 32)
    assert label.rstrip(b"\0") == mod_bytes
    assert (start, r0, r1) == (581844, 0, 0)
    eg = body[start : start + size]
    expected_eg = composed["main"] + binascii.crc_hqx(composed["main"], 0).to_bytes(2, "big")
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
        assert body[st : st + sz] == stock_body[s_st : s_st + s_sz]
    # 包头明文区的外场字段一致（前 20 字节是内容 SHA1，理应不同）
    assert out_dec.read_bytes()[0x14:0x20] == stock_dec.read_bytes()[0x14:0x20]


@pytest.mark.slow
def test_compose_envelope_roundtrip(composed):
    """封包回读：unpack 取回的 eg == main + CRC16；模块名与目录一致；未选模块不变。"""
    from z8aio import envelope as z8env
    from z8aio import fixtures

    stock_pkg = fixtures.STOCK_PACKAGE.read_bytes()
    package = z8env.Package(stock_pkg)
    pkt = composed["package"]
    main = composed["main"]
    mod_bytes = identity.module_name(identity.DEFAULT_VERSION)
    mod_str = mod_bytes.decode("ascii")
    eg_back = z8env.unpack(package, pkt, mod_str)
    expected_eg = main + binascii.crc_hqx(main, 0).to_bytes(2, "big")
    assert eg_back == expected_eg
    # 包体可回解且模块目录第 3 项（EG）长度 = eg 长度
    body = z8env.transform(pkt[32:], package.tables)
    label, start, size, _r0, _r1 = struct.unpack_from(">16s4I", body, 48 + 2 * 32)
    assert label.rstrip(b"\0") == mod_bytes
    assert (start, size) == (581844, len(expected_eg))
    # stock 包与合成包的前两个模块一致（pack 保留）
    stock_body = package.body
    assert body[:48] == stock_body[:48]
    assert body[208:524498] == stock_body[208:524498]  # 模块 1
    assert body[524498:581844] == stock_body[524498:581844]  # 模块 2 (_tpj01)


# ---- 构建期对账在合成里执行 ----


def test_audit_applied_rejects_unsanctioned_multi_writer_and_uncovered_conflict():
    from z8aio.compose import audit_applied
    from z8aio.rules import Entry, SingleWriterError, UncoveredConflict

    z8ext = [Write(0x1000, b"\x00" * 4, b"\x11" * 4, "z8ext", "z")]
    layer_a = [Write(0x2000, b"\x00" * 4, b"\x22" * 4, "layer-a", "a")]
    layer_b = [Write(0x2002, b"\x00\x00", b"\x33\x33", "layer-b", "b")]  # 与 layer-a 交叠 2 字节
    applied = {"layer-a": layer_a, "layer-b": layer_b}
    with pytest.raises(SingleWriterError):
        audit_applied(0x3000, z8ext, applied, [])
    # 放进白名单后单写者断言通过，但交点没有对账条目
    wl = [(0x2000, 0x2004)]
    with pytest.raises(UncoveredConflict):
        audit_applied(0x3000, z8ext, applied, [], whitelist=wl)
    entry = [Entry(site="va:0x40162002", parties=["layer-a", "layer-b"], rule="R2", action="t")]
    audit_applied(0x3000, z8ext, applied, entry, whitelist=wl)

    # 身份位（z8ext 写过、identity 终写）在默认白名单内；交点由对账表的 range: 条目覆盖。
    # audit_applied 给底座写入集的当事方名是 z8ext：条目的当事方写别的名字时交点无处置。
    ident = [Write(0x14EAA90, b"04.71.p3\x00", b"04.71.p3\x00", "z8aio/identity", "i")]
    z8ext_id = [Write(0x14EAA90, b"03.11\x00\x00\x00\x00", b"04.71.p3\x00", "z8ext", "zi")]
    id_entry = [
        Entry(site="range:0x4164AA90-0x4164AA99", parties=["z8ext", "z8aio/identity"], rule="R4", action="t")
    ]
    audit_applied(0x3000, z8ext_id, {"z8aio/identity": ident}, id_entry)
    with pytest.raises(UncoveredConflict):
        audit_applied(0x3000, z8ext_id, {"z8aio/identity": ident}, [])
    with pytest.raises(UncoveredConflict, match="missing conflict pair"):
        audit_applied(
            0x3000,
            z8ext_id,
            {"z8aio/identity": ident},
            [Entry(site="range:0x4164AA90-0x4164AA99", parties=["fenestra", "z8aio/identity"], rule="R4", action="t")],
        )

    # 横幅：底座写自己的横幅、identity 终写。两个写者都要在白名单里放行，交点要有条目覆盖。
    banner = [Write(0x2FED, b"Ver.04.71.p3\x00", b"Ver.05.05.p1\x00", "z8aio/identity", "banner")]
    z8ext_banner = [Write(0x2FED, b"Ver.03.11\x00\x00\x00", b"Ver.04.71.p3\x00", "z8ext", "zb")]
    banner_entry = [
        Entry(site="range:0x40162FED-0x40162FFA", parties=["z8ext", "z8aio/identity"], rule="R4", action="t")
    ]
    audit_applied(0x3000, z8ext_banner, {"z8aio/identity": banner}, banner_entry, whitelist=[(0x2FED, 0x2FFA)])
    with pytest.raises(SingleWriterError):
        audit_applied(0x3000, z8ext_banner, {"z8aio/identity": banner}, banner_entry)
    with pytest.raises(UncoveredConflict):
        audit_applied(0x3000, z8ext_banner, {"z8aio/identity": banner}, [], whitelist=[(0x2FED, 0x2FFA)])


def test_default_out_dir_is_aio_z8ext():
    """默认输出目录按名字固定为 build/aio-z8ext。

    它同时是发布产物目录：scripts/build_release_patch.py 把补丁写在这里，
    tests/test_release_tool.py 从这里读补丁。compose() 每次构建先删掉输出目录，
    所以单独调用 compose() 之后要重新运行 scripts/build_release_patch.py。"""
    import z8aio.compose as compose_module

    assert compose_module.DEFAULT_OUT.name == "aio-z8ext"
    assert compose_module.DEFAULT_OUT == compose_module.REPO_ROOT / "build" / "aio-z8ext"
    assert compose_module.DEFAULT_OUT != compose_module.REPO_ROOT / "build" / "aio"


def test_compose_whitelist_holds_the_identity_sites_only():
    """compose_whitelist 等于身份白名单：五处身份加 CRC16 邻域，横幅也在其中；别的字节不得双写。"""
    from z8aio.compose import compose_whitelist
    from z8aio.rules import SingleWriterError, assert_single_writer, identity_whitelist

    wl = compose_whitelist()
    assert wl == identity_whitelist()
    banner = range(MAIN_STOCK_LEN - identity.TAIL_BANNER_LEN, MAIN_STOCK_LEN)
    assert all(any(lo <= off < hi for lo, hi in wl) for off in banner)
    two = {"z8aio/identity", "z8ext"}
    assert_single_writer({off: two for off in banner}, whitelist=wl)
    with pytest.raises(SingleWriterError):
        assert_single_writer({0x3000: two}, whitelist=wl)


@pytest.mark.slow
def test_compose_passes_real_write_sets_to_reconciliation(tmp_path, monkeypatch):
    """compose() 以当次构建的真实写入集执行对账审计。

    只验证 assert_coverage 与 assert_single_writer「被调用」不够：把 audit_applied 的入参
    换成空集也能让那种断言通过。这里拦截 audit_applied 本体，核对它收到的 z8ext 写入集、
    身份写入集与对账表条目都是真实内容。
    """
    import z8aio.compose as c
    from z8aio.rules import load_rules

    captured = []
    real = c.audit_applied

    def spy(main_len, z8ext_ws, applied, entries, whitelist=None):
        captured.append(
            {"main_len": main_len, "z8ext_ws": z8ext_ws, "applied": applied, "entries": entries}
        )
        return real(main_len, z8ext_ws, applied, entries, whitelist=whitelist)

    monkeypatch.setattr(c, "audit_applied", spy)
    c.compose(out_dir=tmp_path / "aio")

    assert len(captured) == 1, f"audit_applied called {len(captured)} times"
    got = captured[0]
    assert set(got["applied"]) == {"z8aio/identity"}
    writes = got["applied"]["z8aio/identity"]
    assert [w.tag for w in writes] == [tag for _, _, tag in IDENTITY_WRITES]
    assert len(got["z8ext_ws"]) >= 1000, f"only {len(got['z8ext_ws'])} z8ext writes passed"
    assert all(w.owner == "z8ext" for w in got["z8ext_ws"])
    assert got["entries"] == load_rules(c.REPO_ROOT / "rules" / "reconciliation.json")
    assert got["main_len"] == MAIN_STOCK_LEN


# ---- 启动拷贝终点 ----


@pytest.mark.slow
def test_decode_copy_end_matches_stock_and_base():
    from z8aio import fixtures
    from z8aio.compose import decode_copy_end

    stock = fixtures.ensure_stock_main().read_bytes()
    base = z8ext_base.reproduce_z8ext_base().main.read_bytes()
    assert decode_copy_end(stock) == 0x408BF8F0
    assert decode_copy_end(base) == 0x40C00000 == z8ext_base.COPY_END_EXPECTED


@pytest.mark.slow
def test_copy_end_site_must_survive_compose():
    from z8aio.compose import COPY_END_SITE, VA_BASE, copy_end_unchanged

    base = z8ext_base.reproduce_z8ext_base().main.read_bytes()
    assert copy_end_unchanged(base, base) == 0x40C00000
    img = bytearray(base)
    struct.pack_into("<I", img, COPY_END_SITE - VA_BASE + 4, 0xF2A00000 | (0x408B << 5) | 8)  # 把终点改小
    with pytest.raises(RuntimeError, match="copy end"):
        copy_end_unchanged(base, bytes(img))


def test_copy_end_assertion_accepts_only_the_base_value():
    """断言只要求拷贝终点等于底座值 0x40C00000。原厂值 0x408BF8F0 和别的值都拒绝。"""
    from z8aio.compose import assert_copy_end

    assert assert_copy_end(0x40C00000) is None
    with pytest.raises(RuntimeError, match="copy end"):
        assert_copy_end(0x408BF8F0)
    with pytest.raises(RuntimeError, match="copy end"):
        assert_copy_end(0x44F69000)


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
    """合成不写模型（卡上文件方案）：QData 与 PCNNP 的区域和描述表等于原厂
    （z8ext_facts.REGIONS），report.json 记下方案。"""
    from z8aio import fixtures, z8ext_facts

    main = composed["main"]
    stock = fixtures.ensure_stock_main().read_bytes()
    r = composed["result"]

    assert len(main) == len(stock)
    assert not {"z8aio/pcnnp", "z8aio/qdata"} & set(r.applied)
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

    actual_bid = struct.unpack_from("<I", main, identity.BUILD_ID_OFF)[0]
    assert r.build_id == identity.compute_build_id(main) == actual_bid