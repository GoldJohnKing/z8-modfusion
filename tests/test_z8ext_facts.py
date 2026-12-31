import json

import pytest

from z8aio import fixtures, z8ext_base, z8ext_nfp
from z8aio import z8ext_facts as zf
from z8aio.audit.stringids import Z8EXT_ID_CLAIMS

VA = zf.VA_BASE


def test_site_status_and_region_identical():
    stock = bytearray(64)
    base = bytearray(64)
    base[8:12] = b"\x01\x02\x03\x04"
    assert zf.site_status(stock, base, VA + 8) == ("CHANGED", "01020304", "00000000")
    assert zf.site_status(stock, base, VA + 16) == ("STOCK", "00000000", "00000000")
    assert zf.region_identical(stock, base, VA, 8)
    assert not zf.region_identical(stock, base, VA, 12)


def test_zero_runs_returns_clipped_runs_of_the_requested_length():
    img = bytearray(0x3000)
    img[0x1000:0x1080] = b"\x01" * 0x80
    assert zf.zero_runs(img, VA + 0x800, VA + 0x2800, 0x400) == [
        (VA + 0x800, VA + 0x1000),
        (VA + 0x1080, VA + 0x2800),
    ]
    assert zf.zero_runs(img, VA + 0x800, VA + 0x2800, 0x1000) == [(VA + 0x1080, VA + 0x2800)]
    assert zf.zero_runs(img, VA + 0xC00, VA + 0x2000, 0x400) == [
        (VA + 0xC00, VA + 0x1000),
        (VA + 0x1080, VA + 0x2000),
    ]


def test_nfp_windows_reads_both_groups(tmp_path):
    (tmp_path / "manifest.json").write_text(
        json.dumps(
            {
                "apply_v050": [{"va": "0x402ce18c", "size": 4, "purpose": "a"}],
                "revert_v040": [{"va": "0x402ce190", "size": 8, "purpose": "r"}],
            }
        )
    )
    assert zf.nfp_windows(tmp_path) == [
        {"va": 0x402CE18C, "size": 4, "purpose": "a", "group": "apply"},
        {"va": 0x402CE190, "size": 8, "purpose": "r", "group": "revert"},
    ]


def test_text_handler_ranges_decode_the_prologue():
    handler_va = 0x401ED61C
    img = bytearray(0x9F000)

    def put(va, word):
        img[va - VA : va - VA + 4] = word.to_bytes(4, "little")

    put(handler_va + 0x1C, 0x12800008 | (0x1F3F << 5))  # movn w8, #-0x1f40: the base is imm16 + 1
    put(handler_va + 0x28, 0x7100011F | (0xA << 10))  # cmp w8, #0xa
    put(handler_va + 0x40, 0x12800008 | (0x1F4F << 5))  # movn w8, #-0x1f50
    put(handler_va + 0x48, 0x7100011F | (0x1F << 10))  # cmp w8, #0x1f
    assert zf.text_handler_ranges(img, handler_va=handler_va) == [(0x1F40, 0x1F4A), (0x1F50, 0x1F6F)]
    put(handler_va + 0x28, 0x7100011F | (0xFFF << 10) | (1 << 22))  # cmp w8, #0xfff, lsl #12
    with pytest.raises(ValueError, match=hex(handler_va + 0x28)):
        zf.text_handler_ranges(img, handler_va=handler_va)


def test_ext_menu_id_literals_collects_single_ids_and_ranges():
    img = bytearray(0x81000)
    off = 0x401B0000 - VA
    img[off : off + 4] = (0x52800008 | (0x1F55 << 5)).to_bytes(4, "little")  # mov w8, #0x1f55
    img[off + 4 : off + 8] = (0x12800008 | (0x1F5F << 5)).to_bytes(4, "little")  # movn w8, #-0x1f60
    img[off + 8 : off + 12] = (0x0B080028).to_bytes(4, "little")  # add w8, w1, w8
    img[off + 12 : off + 16] = (0x7100011F | (0xB << 10)).to_bytes(4, "little")  # cmp w8, #0xb
    img[off + 16 : off + 20] = (0x52800009 | (0x0A << 5)).to_bytes(4, "little")  # mov w9, #0xa
    assert zf.ext_menu_id_literals(img) == {"single": [0x1F55], "ranges": [(0x401B0004, 0x1F60, 0xB)]}
    img[off + 8 : off + 12] = (0xD503201F).to_bytes(4, "little")  # nop in place of add
    with pytest.raises(ValueError, match="0x401b0004"):
        zf.ext_menu_id_literals(img)
    img[off + 8 : off + 12] = (0x0B000108).to_bytes(4, "little")  # add w8, w8, w0: Rm is not 8
    with pytest.raises(ValueError, match="0x401b0004"):
        zf.ext_menu_id_literals(img)


def test_bank_diff_and_changed_bytes():
    stock = bytearray(0x2000)
    base = bytearray(0x2000)
    base[0x100:0x102] = b"\x01\x02"
    banks = [
        {"owner": "a", "name": "one", "lo": hex(VA), "hi": hex(VA + 0x1000), "bytes": 0x1000},
        {"owner": "b", "name": "two", "lo": hex(VA + 0x1000), "hi": hex(VA + 0x2000), "bytes": 0x1000},
    ]
    rows = zf.bank_diff(stock, base, banks)
    assert [(r["name"], r["zero"], r["changed"]) for r in rows] == [("one", False, 2), ("two", True, 0)]
    assert zf.changed_bytes(stock, base) == 2


def test_nfp_string_range_reads_the_upstream_constant(tmp_path):
    f = tmp_path / "compat" / "nfp" / "apply_nfp.py"
    f.parent.mkdir(parents=True)
    f.write_text("X = 1\nSTRING_ENTRIES = 3264  # native 0..3135 + spacer 3136 + NFP v0.5.2 (no About) 3137..3262 + end sentinel\n")
    assert zf.nfp_string_range(tmp_path) == (3137, 3262)
    f.write_text("STRING_ENTRIES = 3264\n")
    with pytest.raises(ValueError, match="STRING_ENTRIES"):
        zf.nfp_string_range(tmp_path)


def test_dropped_hook_owner_comes_from_the_bank_list():
    stock = bytearray(64)
    base = bytearray(64)
    base[8:12] = b"\x01\x02\x03\x04"
    banks = [{"owner": "core", "name": "x", "lo": hex(VA + 4), "hi": hex(VA + 16), "bytes": 12}]
    assert zf.dropped_hook_status(stock, base, VA + 8, banks) == {
        "va": VA + 8,
        "status": "CHANGED",
        "stock_hex": "00000000",
        "base_hex": "01020304",
        "owner": "z8ext/core/x",
    }
    assert zf.dropped_hook_status(stock, base, VA + 32, banks)["owner"] is None
    base[40:44] = b"\x09"
    assert zf.dropped_hook_status(stock, base, VA + 40, banks)["owner"] == "z8ext"


@pytest.mark.slow
def test_pinned_facts_hold_on_the_real_base():
    stock = fixtures.ensure_stock_main().read_bytes()
    base = (z8ext_base.DEFAULT_OUT / "main.main").read_bytes()
    base_manifest = json.loads((z8ext_base.DEFAULT_OUT / "manifest.json").read_text())
    banks = base_manifest["plan"]["banks"]
    report = zf.assert_pinned_facts(stock, base)
    assert report["sites"] == {name: expected for name, (_, _, expected) in zf.SITES.items()}
    assert all(report["regions"].values())
    hooks = zf.spaf_dropped_hooks_status(stock, base, banks)
    assert len(hooks) == 32
    changed = {h["va"]: h["owner"] for h in hooks if h["status"] == "CHANGED"}
    assert sorted(changed) == [0x403DB694, 0x40618B84, 0x40618BE0, 0x40D60EC8]
    assert all(owner.startswith("z8ext") for owner in changed.values())
    windows = zf.nfp_windows(z8ext_nfp.BUNDLE_DIR)
    assert sum(w["group"] == "apply" for w in windows) == 1576
    assert sum(w["group"] == "revert" for w in windows) == 451
    assert [tuple((lo, hi + 1)) for lo, hi in zf.text_handler_ranges(base)] == list(
        Z8EXT_ID_CLAIMS
    )
    literals = zf.ext_menu_id_literals(base)
    assert literals["single"] and all(0x1F00 <= v <= 0x1FFF for v in literals["single"])
    assert literals["ranges"] and all(
        zf.EXT_MENU_BANK[0] <= va < zf.EXT_MENU_BANK[1]
        and 0x1F00 <= first <= 0x1FFF
        and length > 0
        for va, first, length in literals["ranges"]
    )
    assert zf.nfp_string_range() == (3137, 3262)
    changed = zf.changed_bytes(stock, base)
    assert changed > 0
    rows = zf.bank_diff(stock, base, banks)
    assert len(rows) == len(banks)
    assert sum(r["changed"] for r in rows) <= changed
    receipts = zf.receipt_hooks(z8ext_base.DEFAULT_OUT, stock)
    assert len(receipts) > 0
    assert all(VA <= h["va"] < VA + len(base) for h in receipts)
    runs = zf.zero_runs(base, 0x408BF8F0, 0x40C00000, 4096)
    assert len(runs) > 0
    assert all((end - start) >= 4096 for start, end in runs)
