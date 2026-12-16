"""F 组实验 f23：进程在写升级包途中被强杀后的残留文件；帮助窗口功能抽查。

运行：QT_QPA_PLATFORM=offscreen uv run --with PySide6-Essentials==6.12.1 python f23_crash_leftover_and_help.py
"""
from __future__ import annotations
import json, os, re, shutil, signal, subprocess, sys, time
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
OUT = HERE / "crash_out"
rep: dict = {"kill_during_write": []}
for delay in (3.3, 3.7, 3.85, 3.95, 4.05):
    if OUT.exists():
        shutil.rmtree(OUT)
    p = subprocess.Popen([sys.executable, str(HERE / "f21_worker.py"), "default", str(OUT)], cwd=ROOT,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(delay)
    alive = p.poll() is None
    if alive:
        p.kill()
    p.wait()
    listing = {}
    for q in sorted(OUT.rglob("*")) if OUT.exists() else []:
        listing[str(q.relative_to(OUT))] = "dir" if q.is_dir() else q.stat().st_size
    rep["kill_during_write"].append({"kill_at_s": delay, "was_alive": alive, "listing": listing})

from PySide6.QtCore import QEvent, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QPushButton  # noqa: E402
from z8aio_gui import help_window as hw  # noqa: E402
from z8aio_gui.resources import load_resources  # noqa: E402
from z8aio_gui.theme import DARK, LIGHT  # noqa: E402

app = QApplication.instance() or QApplication([])
res = load_resources(ROOT / "build/gui-data")


def pump(ms):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        app.processEvents(); time.sleep(0.005)


help_info: dict = {}
w = hw.HelpWindow(res, LIGHT, None)
w.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
w.show(); pump(50)
help_info["nav_titles"] = list(w.nav_titles())
help_info["feature_count_all"] = len(w.visible_feature_titles())
help_info["features_subtitles"] = [x.text() for x in w.findChildren(QLabel) if "功能" in x.text() and len(x.text()) < 60][:6]
help_info["filter_nfp"] = w.filter_features(category="nfp")
help_info["filter_fenestra"] = w.filter_features(category="fenestra")
w.filter_features(category="all")
help_info["search_lut"] = w.filter_features(query="LUT")
help_info["search_none"] = w.filter_features(query="zzzzqqq")
help_info["search_none_visible"] = w.visible_feature_titles()
w.filter_features(category="all", query="")
help_info["external_urls"] = sorted(w.external_urls())
help_info["non_https_urls"] = [u for u in w.external_urls() if not u.startswith("https://")]
for page in ("features", "usage", "flash", "licenses"):
    w.show_page(page)
    pump(20)
    help_info[f"page_{page}_title_present"] = w.PAGE_KEYS.index(page) == w._stack.currentIndex()
help_info["flash_page_mentions"] = {k: (k in w.page_text("flash")) for k in ("FENESTRA", "Z_8_AIO_0501p1.bin", "Z_8_0311.bin", "SAFE.FLAG", "Nikon 售后")}
help_info["usage_page_mentions"] = {k: (k in w.page_text("usage")) for k in ("Z_8_0311.bin", "out", "SHA-256", "FENESTRA")}
help_info["features_page_device_verified_words"] = [m for m in re.findall(r"[^。；\n]{0,30}真机[^。；\n]{0,30}", w.page_text("features"))][:12]
help_info["device_verified_label_anywhere_in_help"] = "真机验证状态" in "\n".join(x.text() for x in w.findChildren(QLabel))
help_info["device_verified_label_rail"] = any("真机验证" in x.text() for x in w.findChildren(QLabel) if x.parent() is not None and x.parent().objectName() == "helpRail")
help_info["license_page_component_names"] = [x.text() for x in w.findChildren(QLabel) if x.property("role") in ("group_title", "card_title") and w._stack.currentIndex() == 3]
# 许可弹窗
dl = w.open_license("qt")
pump(30)
help_info["license_dialog_qt"] = {"visible": dl.isVisible(), "doc_label": dl.current_doc_label, "body_len": len(dl.body_text()), "header": dl.header_texts()[:80]}
dl.select_doc(1); pump(20)
help_info["license_dialog_qt_doc2"] = {"doc_label": dl.current_doc_label, "body_head": dl.body_text()[:60]}
help_info["license_search"] = {"found": dl.search_text("Lesser"), "status": dl.search_status_text(), "not_found": dl.search_text("qqqqzzzz"), "status2": dl.search_status_text()}
dl.close(); pump(30)
help_info["license_dialog_closed"] = w.license_dialog() is None
for key in ("models", "lut_to_np3", "spaf", "cardwav", "ffmpeg", "fenestra", "z8modfusion"):
    d = w.open_license(key)
    pump(20)
    help_info[f"license_{key}"] = {"docs": [x.label for x in next(c for c in hw.COMPONENTS if c.key == key).licenses], "body_len": len(d.body_text()), "body_head": d.body_text()[:50].replace("\n", " ")}
    d.close(); pump(20)
try:
    w.open_license("nope")
    help_info["license_unknown"] = "opened"
except ValueError as exc:
    help_info["license_unknown"] = f"ValueError: {exc}"
w.set_palette(DARK); pump(20)
help_info["palette_switch_ok"] = w.palette is DARK
w.close(); pump(50)
help_info["help_closed"] = w.isNull() if hasattr(w, "isNull") else True
rep["help_window"] = help_info
(HERE / "f23.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print(json.dumps(rep, ensure_ascii=False, indent=1, default=str))