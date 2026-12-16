"""F 组实验 f20：主窗口生命周期实验（offscreen，真实数据目录 build/gui-data，真实原厂包）。

覆盖：生成中关窗（确认/取消）、重复点击与生成期间的其它操作、进度 100% 但失败、各步骤失败的界面状态、
文件被删或被换、数据目录文件损坏、特殊路径、主题切换、输出目录的各种状态、启动失败时的弹窗。

运行：QT_QPA_PLATFORM=offscreen uv run --with PySide6-Essentials==6.12.1 --with numpy python f20_app_lifecycle.py [case...]
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QEvent, QMimeData, QTimer, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QCloseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QWidget  # noqa: E402

from z8aio import release as zrelease  # noqa: E402
from z8aio.models import CATEGORIES, DEFAULT_SELECTION  # noqa: E402
from z8aio_gui import app as gui_app  # noqa: E402
from z8aio_gui import companion_tools as ct  # noqa: E402
from z8aio_gui import controller, theme  # noqa: E402
from z8aio_gui import __main__ as gui_main  # noqa: E402
from z8aio_gui import resources as gui_resources  # noqa: E402
from z8aio_gui.resources import ResourceError, load_resources  # noqa: E402

DATA = ROOT / "build" / "gui-data"
STOCK = ROOT / "z8-qemu/.local/firmware/Z_8_0311.bin"
WORK = HERE / "app"
REPORT: dict = {}


def pump(ms: int) -> None:
    end = time.monotonic() + ms / 1000.0
    app = QApplication.instance()
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)


def wait_until(pred, timeout: float) -> bool:
    end = time.monotonic() + timeout
    app = QApplication.instance()
    while time.monotonic() < end:
        app.processEvents()
        if pred():
            return True
        time.sleep(0.01)
    return pred()


def listing(d: Path) -> dict:
    if not d.exists():
        return {"<absent>": None}
    out = {}
    for p in sorted(d.rglob("*")):
        out[str(p.relative_to(d))] = "dir" if p.is_dir() else p.stat().st_size
    return out


def fresh(name: str) -> Path:
    p = WORK / name
    if p.is_symlink() or p.is_file():
        p.unlink()
    elif p.exists():
        shutil.rmtree(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.mkdir(parents=True, exist_ok=True)
    return p


class Boxes:
    def __init__(self) -> None:
        self.messages: list[tuple[str, str, str]] = []
        self.answer = QMessageBox.StandardButton.No

    def __enter__(self):
        self._old = (QMessageBox.information, QMessageBox.warning, QMessageBox.critical, QMessageBox.question)
        def rec(kind):
            def inner(_parent, title, text, *a, **k):
                self.messages.append((kind, title, text))
                return self.answer if kind == "question" else QMessageBox.StandardButton.Ok
            return inner
        QMessageBox.information = rec("information")
        QMessageBox.warning = rec("warning")
        QMessageBox.critical = rec("critical")
        QMessageBox.question = rec("question")
        return self

    def __exit__(self, *a):
        QMessageBox.information, QMessageBox.warning, QMessageBox.critical, QMessageBox.question = self._old


class Dialogs:
    """替换 QFileDialog.getOpenFileName 与 QDesktopServices.openUrl。"""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.opened: list[str] = []

    def __enter__(self):
        self._old = (QFileDialog.getOpenFileName, gui_app.QDesktopServices.openUrl, QApplication.quit)
        path = self.path
        QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (str(path), "") if path else ("", ""))
        opened = self.opened
        gui_app.QDesktopServices.openUrl = staticmethod(lambda url: (opened.append(url.toString()) or True))
        self.quit_calls = []
        self._old_quit = QApplication.quit
        quit_calls = self.quit_calls
        QApplication.quit = lambda _app: quit_calls.append(time.monotonic())
        return self

    def __exit__(self, *a):
        QFileDialog.getOpenFileName, gui_app.QDesktopServices.openUrl = self._old[0], self._old[1]
        QApplication.quit = self._old_quit


def select(window, stock: Path) -> str:
    with Dialogs(stock):
        window.select_firmware()
    ok = wait_until(lambda: not window.is_checking, 60)
    return window.status_text()


def new_window(out: Path, resources=None, **kw) -> gui_app.App:
    window = gui_app.App(resources or load_resources(DATA), out, **kw)
    window.show()
    pump(30)
    return window


def done(window) -> bool:
    return not window.is_generating and not window._workers


def snapshot(window) -> dict:
    return {
        "generating": window.is_generating, "checking": window.is_checking, "workers": len(window._workers),
        "visible": window.isVisible(), "closing": window._closing, "step": window.current_step,
        "progress": window.progress_fraction, "step_text": window.step_text(), "status": window.status_text(),
        "result_text": window.result_text(), "generate_enabled": window._generate_button.isEnabled(),
        "open_enabled": window._open_button.isEnabled(), "copy_enabled": window._copy_button.isEnabled(),
        "reselect_visible": window._reselect_button.isVisible(),
        "quit_on_last": QApplication.instance().quitOnLastWindowClosed(),
    }


# ------------------------------------------------------------------ cases
def case_close_yes() -> None:
    out = WORK / "close_yes" / "out"; fresh("close_yes")
    stock = STOCK
    rec: dict = {}
    with Boxes() as boxes, Dialogs() as dialogs:
        boxes.answer = QMessageBox.StandardButton.Yes
        window = new_window(out, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
        rec["select"] = select(window, stock)
        window.generate()
        pump(150)
        rec["during"] = snapshot(window)
        rec["listing_during"] = listing(out)
        t0 = time.monotonic()
        window.close()
        pump(50)
        rec["after_close"] = snapshot(window)
        rec["dialogs_after_close"] = list(boxes.messages)
        samples = []
        while not done(window) and time.monotonic() - t0 < 60:
            pump(200)
            samples.append({"t": round(time.monotonic() - t0, 2), "files": listing(out)})
        pump(300)
        rec["samples_while_closed"] = samples
        rec["final"] = snapshot(window)
        rec["listing_final"] = listing(out)
        rec["quit_calls"] = len(dialogs.quit_calls)
        rec["dialogs_all"] = [(k, t) for k, t, _ in boxes.messages]
        rec["app_exit_side_effect"] = QApplication.instance().quitOnLastWindowClosed()
    vj = out / "verification.json"
    if vj.is_file():
        d = json.loads(vj.read_text(encoding="utf-8"))
        rec["report_result"] = d.get("result")
    REPORT["close_yes_during_generation"] = rec


def case_close_no() -> None:
    out = WORK / "close_no" / "out"; fresh("close_no")
    rec: dict = {}
    with Boxes() as boxes, Dialogs() as dialogs:
        boxes.answer = QMessageBox.StandardButton.No
        window = new_window(out, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
        select(window, STOCK)
        window.generate()
        pump(150)
        window.close()
        pump(50)
        rec["after_close_no"] = snapshot(window)
        rec["dialogs_so_far"] = [(k, t) for k, t, _ in boxes.messages]
        wait_until(lambda: done(window), 60)
        pump(200)
        rec["final"] = snapshot(window)
        rec["dialogs_all"] = [(k, t) for k, t, _ in boxes.messages]
        rec["information_text"] = next((x[2] for x in boxes.messages if x[0] == "information"), None)
        rec["quit_calls"] = len(dialogs.quit_calls)
        rec["listing"] = listing(out)
    REPORT["close_no_during_generation"] = rec


def case_double_click() -> None:
    out = WORK / "double" / "out"; fresh("double")
    rec: dict = {}
    with Boxes() as boxes, Dialogs(STOCK) as dialogs:
        window = new_window(out, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
        select(window, STOCK)
        window.generate()
        window.generate()
        window.generate()
        pump(5)
        rec["workers_after_triple_click"] = len(window._workers)
        # 生成期间的其它入口
        window.reselect()
        window.select_firmware()
        rec["drop_during"] = window.handle_drop([QUrl.fromLocalFile(str(STOCK))])
        window._start_check(STOCK)
        rec["during"] = snapshot(window)
        window.set_mode(gui_app.MODE_TOOLS)
        rec["mode_after_switch"] = window.current_mode
        wait_until(lambda: done(window), 60)
        pump(200)
        rec["final"] = snapshot(window)
        rec["mode_after_done"] = window.current_mode
        rec["dialogs"] = [(k, t) for k, t, _ in boxes.messages]
        rec["listing"] = listing(out)
    # 不选文件直接点生成（按钮禁用，这里直接调用槽）
    with Boxes() as boxes:
        window2 = new_window(WORK / "double" / "out2", tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
        window2.generate()
        pump(50)
        REPORT["generate_without_selection"] = {"workers": len(window2._workers), "dialogs": list(boxes.messages), **snapshot(window2)}
        window2.close()
    REPORT["double_click"] = rec


def case_progress_full_but_failed() -> None:
    # 真实失败路径：构建过程中在 out 里放一个名为 FENESTRA 的普通文件
    out = WORK / "fenestra_file" / "out"; fresh("fenestra_file")
    rec: dict = {}
    with Boxes() as boxes, Dialogs() as dialogs:
        window = new_window(out, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
        select(window, STOCK)
        window.generate()
        wait_until(lambda: out.is_dir(), 10)
        (out / "FENESTRA").write_bytes(b"x")
        wait_until(lambda: done(window), 60)
        pump(200)
        rec["real_fenestra_file"] = {"state": snapshot(window), "listing": listing(out), "dialogs": [(k, t, x) for k, t, x in boxes.messages]}
    out = WORK / "fenestra_error" / "out"; fresh("fenestra_error")
    with Boxes() as boxes, Dialogs() as dialogs:
        window = new_window(out, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
        select(window, STOCK)
        orig = controller.write_fenestra

        def boom(dest):
            raise OSError(13, "Permission denied")
        controller.write_fenestra = boom
        try:
            window.generate()
            wait_until(lambda: done(window), 60)
        finally:
            controller.write_fenestra = orig
        pump(200)
        rec["patched_write_fenestra_error"] = {"state": snapshot(window), "listing": listing(out), "dialogs": [(k, t, x) for k, t, x in boxes.messages]}
    REPORT["progress_full_but_failed"] = rec


def case_failures() -> None:
    rec: dict = {}
    # 1. 选中后原厂包被删除
    work = WORK / "fail"; fresh("fail")
    stock_copy = work / "Z_8_0311 copy.bin"
    shutil.copy2(STOCK, stock_copy)
    out = WORK / "fail" / "out_deleted"
    with Boxes() as boxes, Dialogs() as dialogs:
        window = new_window(out, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
        rec["select"] = select(window, stock_copy)
        stock_copy.unlink()
        window.generate()
        wait_until(lambda: done(window), 60)
        pump(200)
        rec["stock_deleted"] = {"state": snapshot(window), "listing": listing(out), "dialogs": [(k, t, x) for k, t, x in boxes.messages]}
    # 2. 选中后被同大小的错误内容替换
    stock_copy = work / "Z_8_0311 copy.bin"
    shutil.copy2(STOCK, stock_copy)
    out = WORK / "fail" / "out_replaced"
    with Boxes() as boxes, Dialogs() as dialogs:
        window = new_window(out, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
        select(window, stock_copy)
        raw = bytearray(stock_copy.read_bytes())
        raw[1000:1100] = b"\x00" * 100
        stock_copy.write_bytes(raw)
        window.generate()
        wait_until(lambda: done(window), 60)
        pump(200)
        rec["stock_replaced_same_size"] = {"state": snapshot(window), "listing": listing(out), "dialogs": [(k, t, x) for k, t, x in boxes.messages]}
    # 3. 校验期间原厂包被删除（check_input 的 OSError 路径）
    out = WORK / "fail" / "out_check_unreadable"
    with Boxes() as boxes, Dialogs() as dialogs:
        window = new_window(out, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
        with Dialogs(stock_copy):
            window.select_firmware()
        stock_copy.unlink()
        wait_until(lambda: not window.is_checking, 60)
        pump(100)
        rec["stock_deleted_during_check"] = {"state": snapshot(window), "dialogs": [(k, t, x) for k, t, x in boxes.messages]}
    # 4. controller.generate 抛出非 ReleaseError 的异常
    out = WORK / "fail" / "out_exception"
    with Boxes() as boxes, Dialogs() as dialogs:
        window = new_window(out, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
        select(window, STOCK)
        orig = controller.generate

        def boom(**kw):
            raise FileNotFoundError(2, "No such file or directory", "/internal/path/x.bin")
        controller.generate = boom
        try:
            window.generate()
            wait_until(lambda: done(window), 60)
        finally:
            controller.generate = orig
        pump(200)
        rec["unexpected_exception"] = {"state": snapshot(window), "listing": listing(out), "dialogs": [(k, t, x) for k, t, x in boxes.messages]}
    REPORT["failures"] = rec


def case_bad_data_dir() -> None:
    rec: dict = {}
    base = WORK / "baddata"; fresh("baddata")

    def corrupted(name: str, mutate) -> Path:
        d = base / name
        shutil.copytree(DATA, d)
        mutate(d)
        return d

    def flip_byte(p: Path) -> None:
        raw = bytearray(p.read_bytes())
        raw[len(raw) // 2] ^= 0xFF
        p.write_bytes(raw)

    cases = {
        "model_byte_flipped": lambda d: flip_byte(d / "models" / "PCNNP700.BIN"),
        "patch_byte_flipped": lambda d: flip_byte(d / "Z_8_AIO_0501p1.patch"),
        "combinations_byte_flipped": lambda d: flip_byte(d / "model-combinations.json"),
        "manifest_deleted_after_start": None,
        "manifest_output_sha_changed": None,
        "model_info_garbage": lambda d: (d / "model-info.json").write_text("{not json", encoding="utf-8"),
        "font_truncated": lambda d: (d / "fonts" / "SarasaUiSC-Regular.ttf").write_bytes(b"\x00" * 10),
        "tool_html_truncated": lambda d: (d / "tools" / "Nikon-Slot-Manager.html").write_bytes(b"<html>"),
        "license_empty": lambda d: (d / "licenses" / "LICENSE").write_bytes(b""),
        "icon_missing": lambda d: (d / "help.svg").unlink(),
        "svg_corrupt": lambda d: (d / "help.svg").write_bytes(b"not svg"),
    }
    for name, mutate in cases.items():
        entry: dict = {}
        try:
            d = base / name
            if name == "manifest_deleted_after_start":
                d = corrupted(name, lambda x: None)
                res = load_resources(d)
                with Boxes() as boxes, Dialogs() as dialogs:
                    window = new_window(WORK / "baddata_out" / name, res, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
                    select(window, STOCK)
                    (d / "release-manifest.json").unlink()
                    window.generate()
                    wait_until(lambda: done(window), 60)
                    pump(200)
                    entry.update(state=snapshot(window), listing=listing(WORK / "baddata_out" / name), dialogs=[(k, t, x) for k, t, x in boxes.messages])
            elif name == "manifest_output_sha_changed":
                d = corrupted(name, lambda x: None)
                res = load_resources(d)
                with Boxes() as boxes, Dialogs() as dialogs:
                    window = new_window(WORK / "baddata_out" / name, res, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
                    select(window, STOCK)
                    # 启动后改清单里的输出哈希（模拟磁盘上的清单与启动时读到的不同）
                    text = (d / "release-manifest.json").read_text(encoding="utf-8")
                    text = text.replace('"sha256": "1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e"', '"sha256": "' + "0" * 64 + '"')
                    (d / "release-manifest.json").write_text(text, encoding="utf-8")
                    window.generate()
                    wait_until(lambda: done(window), 60)
                    pump(200)
                    entry.update(state=snapshot(window), listing=listing(WORK / "baddata_out" / name), dialogs=[(k, t, x) for k, t, x in boxes.messages])
            else:
                d = corrupted(name, mutate)
                try:
                    res = load_resources(d)
                except ResourceError as exc:
                    entry["load_resources"] = f"ResourceError: {exc}"
                    continue
                entry["load_resources"] = "OK"
                try:
                    with Boxes() as boxes, Dialogs() as dialogs:
                        window = new_window(WORK / "baddata_out" / name, res, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
                        entry["started"] = True
                        entry["github_icon_null"] = window.github_button_icon().isNull()
                        entry["help_icon_null"] = window.help_button_icon().isNull()
                        if name in ("model_byte_flipped", "patch_byte_flipped", "combinations_byte_flipped"):
                            select(window, STOCK)
                            window.generate()
                            wait_until(lambda: done(window), 60)
                            pump(200)
                            entry.update(state=snapshot(window), listing=listing(WORK / "baddata_out" / name), dialogs=[(k, t, x) for k, t, x in boxes.messages])
                        else:
                            hw = window.show_help()
                            pump(50)
                            entry["help_opened"] = hw.isVisible()
                            entry["model_selector_ok"] = window.model_selection() == dict(DEFAULT_SELECTION)
                            hw.close()
                except Exception as exc:  # noqa: BLE001
                    entry["start_exception"] = f"{type(exc).__name__}: {exc}"
        except Exception as exc:  # noqa: BLE001
            entry["harness_exception"] = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()[-800:]}"
        rec[name] = entry
    # 缺文件的数据目录
    d = corrupted("missing_file", lambda x: None)
    (d / "models" / "PCNNP744_V4.BIN").unlink()
    try:
        load_resources(d)
    except ResourceError as exc:
        rec["missing_model_file"] = f"ResourceError: {exc}"
    # main()：资源缺失时的弹窗与返回码（用环境变量把数据目录指到缺文件的那份副本）
    old_env = os.environ.get("Z8AIO_GUI_DATA")
    os.environ["Z8AIO_GUI_DATA"] = str(d)
    try:
        with Boxes() as boxes:
            code = gui_main.main(["--bogus"])
            rec["main_missing_data"] = {"exit_code": code, "dialogs": [(k, t, x) for k, t, x in boxes.messages]}
            boxes.messages.clear()
            # main() 正常启动会进入事件循环；这里只验证它在数据完好时能走到 exec（用定时器把它拉出来）
            os.environ["Z8AIO_GUI_DATA"] = str(DATA)
            QTimer.singleShot(300, lambda: QApplication.instance().quit())
            code2 = gui_main.main([])
            rec["main_normal_boot_exit_code"] = code2
            rec["main_normal_boot_dialogs"] = [(k, t) for k, t, _ in boxes.messages]
            rec["data_root_with_env"] = str(gui_resources.data_root())
            rec["exe_dir_in_source_mode"] = str(gui_resources.exe_dir())
            rec["exe_dir_custom_argv0"] = [str(gui_resources.exe_dir(r)) for r in ("C:/Users/me/Downloads Z8/x.exe", "/opt/app/bin/tool", "", "/a/b/")]
    finally:
        if old_env is None:
            os.environ.pop("Z8AIO_GUI_DATA", None)
        else:
            os.environ["Z8AIO_GUI_DATA"] = old_env
    REPORT["bad_data_dir"] = rec


def case_out_states() -> None:
    rec: dict = {}
    root = WORK / "outstates"; fresh("outstates")
    with Boxes() as boxes, Dialogs(STOCK) as dialogs:
        # out 已存在且有文件：拒绝删除
        out = root / "a" / "out"
        out.mkdir(parents=True)
        (out / "keep.txt").write_text("x", encoding="utf-8")
        (out / "sub").mkdir()
        (out / "sub" / "y.bin").write_bytes(b"yy")
        boxes.answer = QMessageBox.StandardButton.No
        window = new_window(out, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
        select(window, STOCK)
        window.generate()
        pump(100)
        rec["existing_out_answer_no"] = {"listing": listing(out), "state": snapshot(window), "dialogs": [(k, t, x) for k, t, x in boxes.messages]}
        boxes.messages.clear()
        boxes.answer = QMessageBox.StandardButton.Yes
        window.generate()
        wait_until(lambda: done(window), 60)
        pump(200)
        rec["existing_out_answer_yes"] = {"listing": listing(out), "dialogs": [(k, t) for k, t, _ in boxes.messages], "state": snapshot(window)}
        # out 是普通文件
        boxes.messages.clear()
        f = root / "b" / "out"
        f.parent.mkdir(parents=True)
        f.write_bytes(b"x")
        window2 = new_window(f, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
        select(window2, STOCK)
        window2.generate()
        pump(100)
        rec["out_is_file"] = {"listing": listing(f.parent), "dialogs": [(k, t, x) for k, t, x in boxes.messages], "state": snapshot(window2)}
        # out 是指向别处的符号链接
        boxes.messages.clear()
        victim = root / "victim"
        victim.mkdir()
        (victim / "important.txt").write_text("do not delete", encoding="utf-8")
        link = root / "c" / "out"
        link.parent.mkdir(parents=True)
        link.symlink_to(victim, target_is_directory=True)
        window3 = new_window(link, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
        select(window3, STOCK)
        window3.generate()
        pump(100)
        rec["out_is_symlink"] = {"victim_listing": listing(victim), "dialogs": [(k, t, x) for k, t, x in boxes.messages], "state": snapshot(window3)}
        # 原厂包在 out 里面
        boxes.messages.clear()
        out4 = root / "d" / "out"
        out4.mkdir(parents=True)
        inside = out4 / "Z_8_0311.bin"
        shutil.copy2(STOCK, inside)
        window4 = new_window(out4, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
        select(window4, inside)
        window4.generate()
        pump(100)
        rec["stock_inside_out"] = {"listing": listing(out4), "dialogs": [(k, t, x) for k, t, x in boxes.messages], "state": snapshot(window4)}
        # 拖放：多个文件、文件夹
        boxes.messages.clear()
        window5 = new_window(root / "e" / "out", tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
        r = window5.handle_drop([QUrl.fromLocalFile(str(STOCK)), QUrl.fromLocalFile(str(STOCK)), QUrl.fromLocalFile(str(STOCK))])
        wait_until(lambda: not window5.is_checking, 60)
        rec["drop_three_files"] = {"accepted": r, "status": window5.status_text(), "generate_enabled": window5._generate_button.isEnabled()}
        r = window5.handle_drop([QUrl.fromLocalFile(str(WORK)), QUrl("https://example.com/a.bin")])
        wait_until(lambda: not window5.is_checking, 60)
        rec["drop_directory"] = {"accepted": r, "status": window5.status_text(), "generate_enabled": window5._generate_button.isEnabled()}
        r = window5.handle_drop([QUrl("https://example.com/a.bin")])
        rec["drop_remote_only"] = {"accepted": r, "status": window5.status_text()}
        # 进度条在第二步时切到工具页再回来
    REPORT["out_states"] = rec


def case_theme_and_selection() -> None:
    rec: dict = {}
    out = WORK / "theme" / "out"; fresh("theme")
    with Boxes() as boxes, Dialogs() as dialogs:
        window = new_window(out, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
        select(window, STOCK)
        window.generate()
        pump(100)
        mid = snapshot(window)
        window.on_color_scheme_changed(Qt.ColorScheme.Dark)
        pump(50)
        rec["dark_mid"] = {"palette": window.palette is theme.DARK, "generating": window.is_generating, "step_text": window.step_text()}
        wait_until(lambda: done(window), 60)
        rec["dark_done"] = {"title": window._result_title.text(), "title_color": window._result_title.styleSheet(), "status_color": window.status_message_color()}
        window.on_color_scheme_changed(Qt.ColorScheme.Light)
        pump(50)
        rec["light_done"] = {"palette": window.palette is theme.LIGHT, "title_color": window._result_title.styleSheet()}
        # 自定义模型组合：744 改成 v2
        window.reselect()
        pump(50)
        ms = window.model_selector
        ms.set_expanded(True)
        pump(50)
        for key in CATEGORIES:
            ms.set_variant(key, "v2" if "v2" in CATEGORIES[key].variants else ("opt" if "opt" in CATEGORIES[key].variants else CATEGORIES[key].default_variant))
        custom = window.model_selection()
        rec["custom_selection"] = custom
        rec["badge_visible"] = ms.badge_label.isVisible()
        select(window, STOCK)
        window.generate()
        wait_until(lambda: done(window), 60)
        pump(200)
        rec["custom_done"] = {"result_text": window.result_text(), "listing": listing(out)}
        vj = json.loads((out / "verification.json").read_text(encoding="utf-8"))
        rec["custom_report"] = {"combination_key": vj.get("combination_key"), "model_selection": vj.get("model_selection"), "build_id": vj.get("build_id")}
        ms.reset_defaults()
        rec["after_reset"] = {"selection": window.model_selection(), "badge_visible": ms.badge_label.isVisible()}
    REPORT["theme_and_selection"] = rec


def case_paths() -> None:
    rec: dict = {}
    root = WORK / "paths"; fresh("paths")
    odd = root / "中文 目录 (测试) & it's [ok]" / "  nested space  "
    odd.mkdir(parents=True)
    stock = odd / "Z_8 0311 - 原厂 & copy's.bin"
    shutil.copy2(STOCK, stock)
    out = odd / "输出 out 目录" / "deep"
    with Boxes() as boxes, Dialogs() as dialogs:
        window = new_window(out, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
        rec["select"] = select(window, stock)
        window.generate()
        wait_until(lambda: done(window), 60)
        pump(200)
        rec["state"] = snapshot(window)
        rec["listing"] = listing(out)
        rec["dialogs"] = [(k, t) for k, t, _ in boxes.messages]
        rec["open_folder_url"] = None
        window.open_out_dir()
        rec["open_folder_url"] = dialogs.opened[-1] if dialogs.opened else None
        window.copy_hash()
        rec["clipboard_hash"] = QApplication.clipboard().text()
    # 超长路径（约 300 字符）
    long_dir = root
    for i in range(14):
        long_dir = long_dir / ("segment_%02d_abcdefghijklmnopqrstuvwxyz" % i)
    long_dir.mkdir(parents=True)
    rec["long_path_len"] = len(str(long_dir))
    with Boxes() as boxes, Dialogs() as dialogs:
        st = gui_app.App(load_resources(DATA), long_dir / "out", tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
        rec["long_path_select"] = select(st, STOCK)
        st.generate()
        wait_until(lambda: done(st), 60)
        pump(200)
        rec["long_path_result"] = st.result_text()[:80]
        rec["long_path_listing"] = listing(long_dir / "out")
    REPORT["paths"] = rec


def case_startup_failure() -> None:
    rec: dict = {}
    with Boxes() as boxes:
        orig = gui_app.App.__init__

        def boom(self, *a, **k):
            raise RuntimeError("simulated init failure")
        gui_app.App.__init__ = boom
        try:
            try:
                gui_main.main([])
            except BaseException as exc:  # noqa: BLE001
                gui_main._startup_failed(exc)
        finally:
            gui_app.App.__init__ = orig
        rec["startup_dialog"] = [(k, t, x) for k, t, x in boxes.messages]
    REPORT["startup_failure"] = rec


def case_companion() -> None:
    rec: dict = {}
    root = WORK / "companion"; fresh("companion")
    cache = root / "cache"
    with Boxes() as boxes, Dialogs() as dialogs:
        window = new_window(root / "out", tools_cache_dir=cache, tools_cache_root=root, tool_busy_min_ms=0)
        rec["cache_dir_default"] = str(ct.default_tools_cache_dir())
        for key in ("slot_manager", "lut_to_np3", "nfp_f_lut", "chroma_atlas"):
            window.open_companion_tool(key)
            wait_until(lambda: not window._workers, 60)
            pump(80)
        rec["opened"] = list(dialogs.opened)
        rec["dialogs"] = [(k, t, x) for k, t, x in boxes.messages]
        rec["cache_listing"] = listing(cache)
        # 再次点击：哈希一致直接返回
        window.open_companion_tool("slot_manager")
        wait_until(lambda: not window._workers, 60)
        pump(80)
        rec["opened_second"] = dialogs.opened[-1]
        # 缓存文件被改动：应重新同步
        target = cache / "Nikon-Slot-Manager.html"
        target.write_bytes(b"<html>tampered</html>")
        window.open_companion_tool("slot_manager")
        wait_until(lambda: not window._workers, 60)
        pump(80)
        rec["resync_after_tamper"] = {"size": target.stat().st_size, "sha": zrelease.sha256_file(target)}
        # busy 期间连点
        window._tool_busy_min_ms = 20000
        window.open_companion_tool("lut_to_np3")
        window.open_companion_tool("lut_to_np3")
        pump(20)
        rec["busy_state"] = {"workers": len(window._workers), "busy": window._companion_view.is_tool_busy("lut_to_np3"),
                             "button_text": window._companion_view.button_for("lut_to_np3").text()}
        window._restore_tool("lut_to_np3")
        rec["after_restore"] = {"busy": window._companion_view.is_tool_busy("lut_to_np3"), "text": window._companion_view.button_for("lut_to_np3").text()}
        # 同步失败：源文件缺失
        spec = ct.get_tool_spec("slot_manager")
        src = window._resources.tools_dir / spec.staged_name
        try:
            res = ct.sync_tool_file(root / "nonexistent.html", cache, spec.staged_name, boundary_root=root)
        except ct.CompanionToolError as exc:
            rec["missing_source"] = f"CompanionToolError: {exc}"
        # 关键：运行时不核对固定哈希
        import dataclasses
        tampered_src = root / "evil" / spec.staged_name
        tampered_src.parent.mkdir()
        tampered_src.write_bytes(b"<html>evil</html>")
        synced = ct.sync_tool_file(tampered_src, cache / "x", spec.staged_name, boundary_root=root)
        rec["sync_tampered_source_accepted"] = {"returned": str(synced.relative_to(root)), "size": synced.stat().st_size}
    # 路径穿越与符号链接
    src_ok = DATA / "tools" / "Nikon-Slot-Manager.html"
    root = WORK / "companion2"; fresh("companion2")
    cache = root / "cache"
    outside = root / "outside"
    outside.mkdir()
    trials = {}
    for label, kwargs in {
        "staged_with_slash": dict(staged_name="../outside/evil.html"),
        "staged_dotdot": dict(staged_name=".."),
        "staged_backslash": dict(staged_name="..\\evil.html"),
        "staged_empty": dict(staged_name=""),
        "cache_dotted": dict(staged_name="ok.html", cache_dir=root / "cache" / ".." / "outside"),
        "cache_outside_boundary": dict(staged_name="ok.html", cache_dir=outside),
        "cache_without_boundary": dict(staged_name="ok.html", cache_dir=outside, boundary_root=None),
    }.items():
        try:
            p = ct.sync_tool_file(src_ok, kwargs.pop("cache_dir", cache), kwargs.pop("staged_name"), **kwargs)
            trials[label] = f"OK -> {p.relative_to(root)}"
        except ct.CompanionToolError as exc:
            trials[label] = f"CompanionToolError: {exc}"
    # 缓存目录层级里有符号链接
    real = root / "real_target"
    real.mkdir()
    link_root = root / "linkroot"
    link_root.mkdir()
    (link_root / "Z8ModFusion").symlink_to(real, target_is_directory=True)
    try:
        p = ct.sync_tool_file(src_ok, link_root / "Z8ModFusion" / "tools", "Nikon-Slot-Manager.html", boundary_root=link_root)
        trials["symlink_in_cache_chain"] = f"OK -> {p}"
    except ct.CompanionToolError as exc:
        trials["symlink_in_cache_chain"] = f"CompanionToolError: {exc}"
    # 目标缓存文件是符号链接
    cache.mkdir(parents=True, exist_ok=True)
    victim = root / "victim.html"
    victim.write_bytes(b"victim")
    (cache / "Nikon-Slot-Manager.html").symlink_to(victim)
    try:
        p = ct.sync_tool_file(src_ok, cache, "Nikon-Slot-Manager.html", boundary_root=root)
        trials["dst_is_symlink"] = f"OK -> {p}"
    except ct.CompanionToolError as exc:
        trials["dst_is_symlink"] = f"CompanionToolError: {exc}"
    trials["victim_after"] = victim.read_text()
    (cache / "Nikon-Slot-Manager.html").unlink()
    # 目标是目录
    (cache / "Nikon-Slot-Manager.html").mkdir()
    try:
        p = ct.sync_tool_file(src_ok, cache, "Nikon-Slot-Manager.html", boundary_root=root)
        trials["dst_is_dir"] = f"OK -> {p}"
    except ct.CompanionToolError as exc:
        trials["dst_is_dir"] = f"CompanionToolError: {exc}"
    (cache / "Nikon-Slot-Manager.html").rmdir()
    # 目标只读
    ro = cache / "Nikon-Slot-Manager.html"
    ro.write_bytes(b"old")
    ro.chmod(0o444)
    try:
        p = ct.sync_tool_file(src_ok, cache, "Nikon-Slot-Manager.html", boundary_root=root)
        trials["dst_readonly"] = f"OK size={p.stat().st_size}"
    except ct.CompanionToolError as exc:
        trials["dst_readonly"] = f"CompanionToolError: {exc}"
    rec["trials"] = trials
    rec["outside_listing"] = listing(outside)
    rec["tmp_leftovers"] = [str(p) for p in root.rglob("*.tmp")]
    REPORT["companion"] = rec


def main() -> int:
    app = QApplication.instance() or QApplication([])
    if "--keep" not in sys.argv and WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    wanted = set(a for a in sys.argv[1:] if not a.startswith("--")) or {"close_yes", "close_no", "double", "progress", "failures", "bad", "out", "theme", "paths", "startup", "companion"}
    t0 = time.monotonic()
    try:
        if "close_yes" in wanted: case_close_yes()
        if "close_no" in wanted: case_close_no()
        if "double" in wanted: case_double_click()
        if "progress" in wanted: case_progress_full_but_failed()
        if "failures" in wanted: case_failures()
        if "bad" in wanted: case_bad_data_dir()
        if "out" in wanted: case_out_states()
        if "theme" in wanted: case_theme_and_selection()
        if "paths" in wanted: case_paths()
        if "startup" in wanted: case_startup_failure()
        if "companion" in wanted: case_companion()
    except Exception as exc:  # noqa: BLE001
        REPORT["harness_exception"] = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()[-2000:]}"
    REPORT["_elapsed_s"] = round(time.monotonic() - t0, 1)
    for w in list(app.topLevelWidgets()):
        try:
            w.close()
            w.deleteLater()
        except RuntimeError:
            pass
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    out_path = HERE / ("f20_" + "_".join(sorted(wanted)) + ".json" if len(wanted) < 11 else "f20.json")
    out_path.write_text(json.dumps(REPORT, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(REPORT, ensure_ascii=False, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())