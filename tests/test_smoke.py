"""z8-qemu 引导冒烟测试（slow）：最终变长合成 MAIN 的格式与引导门禁。"""

import pytest


@pytest.mark.slow
def test_boot_smoke_final_package(tmp_path):
    """最终变长包整体引导：检查全过（≥200，参照 208）、零 panic、
    零 Z8_UNKNOWN（由 no-unmodeled-MMIO 检查项承担）、干净退出、
    拍摄就绪（liveview 管线在跑）。"""
    from z8aio.compose import compose
    from z8aio.smoke import boot_smoke

    r = compose(out_dir=tmp_path / "aio")
    smoke = boot_smoke(r.main, out_dir=tmp_path / "smoke", seconds=120)
    res = smoke.result

    checks = res["checks"]
    assert checks, "no checks recorded"
    failed = [c["name"] for c in checks if not c["passed"]]
    assert failed == [], f"failed checks: {failed}"
    assert len(checks) >= 200, f"check count dropped: {len(checks)} (reference 208)"

    # 干净退出
    assert res["error"] is None, f"run error: {res['error']}"
    assert res["owned_qemu_stopped"] is True
    assert not res.get("unexpected_native_stop", False)

    # 零 panic（stderr 与 EX 串口日志）
    assert "panic" not in smoke.stderr.lower()
    for log in smoke.out_dir.glob("ex-usart*-tx.log"):
        assert "panic" not in log.read_text(errors="replace").lower()

    # 拍摄就绪：末样本 liveview/扫描输出/开关都有活动且未掉电
    samples = res["native_samples"]
    assert samples, "no native samples recorded"
    last = samples[-1]
    assert last["raw-pipeline-state"]["frames"] >= 8
    assert last["engine1548-scanout-state"]["frames"] >= 8
    assert last["native-mcu-switch-state"]["frames"] > 0
    assert last["powered_down"] is False


@pytest.mark.slow
def test_execution_probe_chain_sites(tmp_path):
    """执行证据门禁（终审 #4）：链上五级在整机引导/菜单流中真实执行。"""
    from z8aio.compose import compose
    from z8aio.smoke import EVENT_DRIVEN, execution_probe

    r = compose(out_dir=tmp_path / "aio")
    result = execution_probe(r.main, out_dir=tmp_path / "probe")
    # 链上五级全部命中（execution_probe 内部已门禁，此处复核载荷）
    for name in (
        "spaf-textquery-stub",
        "chain-head",
        "chain-cardwav-stub",
        "chain-spaf-entry",
        "chain-shim",
    ):
        assert result["names_hit"].get(name, 0) >= 1
    # 事件驱动位如实记录（nraw 跳板需 N-RAW 更新、arena 需 AF 活动）
    assert set(result["names_unhit"]) <= EVENT_DRIVEN
