"""F 组实验 f05：用主机上的 Edge 无头模式打开两份内嵌 HTML 工具，记录 DOM 与网络日志，核对是否发起网络请求。

从 WSL 调用 Windows 的 msedge.exe。文件放在 Windows 临时目录下。输出 f05_edge.json。
"""
from __future__ import annotations
import json, re, shutil, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EDGE = "/mnt/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
WIN_TMP = Path("/mnt/c/Users/GoldJohnKing/AppData/Local/Temp/z8audit F 组 离线网页测试")
FILES = {"Nikon-Slot-Manager.html": ROOT / "build/gui-data/tools/Nikon-Slot-Manager.html",
         "LUT-to-NP3.html": ROOT / "build/gui-data/tools/LUT-to-NP3.html"}
if WIN_TMP.exists():
    shutil.rmtree(WIN_TMP)
WIN_TMP.mkdir(parents=True)
out = {}
for name, src in FILES.items():
    dst = WIN_TMP / name
    shutil.copy2(src, dst)
    profile = WIN_TMP / ("profile_" + name.split(".")[0])
    netlog = WIN_TMP / ("netlog_" + name.split(".")[0] + ".json")
    wpath = subprocess.run(["wslpath", "-w", str(dst)], capture_output=True, text=True).stdout.strip()
    url = "file:///" + wpath.replace("\\", "/")
    args = [EDGE, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
            "--user-data-dir=" + subprocess.run(["wslpath", "-w", str(profile)], capture_output=True, text=True).stdout.strip(),
            "--log-net-log=" + subprocess.run(["wslpath", "-w", str(netlog)], capture_output=True, text=True).stdout.strip(),
            "--net-log-capture-mode=Default", "--virtual-time-budget=8000", "--dump-dom", url]
    t0 = time.monotonic()
    try:
        p = subprocess.run(args, capture_output=True, timeout=90)
        dom = p.stdout.decode("utf-8", errors="replace")
        rc = p.returncode
        err = p.stderr.decode("utf-8", errors="replace")[-600:]
    except subprocess.TimeoutExpired as exc:
        dom = (exc.stdout or b"").decode("utf-8", errors="replace")
        rc, err = "timeout", ""
    info = {"url": url, "rc": rc, "elapsed_s": round(time.monotonic() - t0, 1), "dom_bytes": len(dom), "stderr_tail": err}
    low = dom.lower()
    info["dom_has_title"] = bool(re.search(r"<title>[^<]+</title>", dom, re.I))
    m = re.search(r"<title>([^<]+)</title>", dom, re.I)
    info["title"] = m.group(1) if m else None
    info["dom_script_tags"] = len(re.findall(r"<script\b", low))
    info["dom_elements_created_by_js_hint"] = len(re.findall(r'class="', dom))
    info["dom_body_len"] = len(dom) - len(dom.split("<body", 1)[0]) if "<body" in low else 0
    info["src_attrs"] = sorted(set(re.findall(r'\bsrc="([^"]{0,120})"', dom)))[:20]
    info["href_attrs_nonempty"] = sorted({h for h in re.findall(r'\bhref="([^"]{0,160})"', dom) if not h.startswith("#") and h})[:30]
    info["error_text_markers"] = len(re.findall(r"uncaught|syntaxerror|referenceerror|failed to load", low))
    # 网络日志
    urls = []
    if netlog.is_file():
        text = netlog.read_text(encoding="utf-8", errors="replace")
        found = re.findall(r'"url":"((?:[^"\\]|\\.)*)"', text)
        for u in found:
            urls.append(u.encode().decode("unicode_escape", errors="replace"))
        kinds = {}
        for u in urls:
            scheme = re.sub(r"^([a-z][a-z0-9+.-]*):.*$", r"\1", u.lower()) if ":" in u else "(relative)"
            kinds[scheme] = kinds.get(scheme, 0) + 1
        info["netlog_bytes"] = netlog.stat().st_size
        info["netlog_url_schemes"] = kinds
        info["netlog_non_file_non_blob_non_data"] = sorted(set(u for u in urls if not re.match(r"^(file|blob|data|about|chrome|devtools|edge|wasm|javascript):", u.lower())))[:30]
        info["netlog_urls_sample"] = sorted(set(urls))[:40]
    out[name] = info
    print(json.dumps(info, ensure_ascii=False, indent=1))
(HERE / "f05_edge.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")