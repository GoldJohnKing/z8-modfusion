#!/usr/bin/env python3
"""H2 组第二轮：exe 构建记录核对表。只读主检出 build/gui，不运行 exe。
输出 docs/review/audit-evidence/exe-records.h2.tsv。"""
import hashlib, re, subprocess
from pathlib import Path

ROOT = Path.cwd()
MAIN = Path("/home/gjk/git-repos/Nikon_Z8_AIO_Firmware")
OUT = ROOT / "docs/review/audit-evidence/exe-records.h2.tsv"
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
git = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True).stdout

lines = (ROOT / "docs/analysis/gui-exe-build.md").read_text().splitlines()
head = lines[3:7]   # 第 4 到 7 行：本次构建、前一版 x2、r31 时期的许可弹窗调整
rows = []
for i, l in enumerate(head):
    m = re.search(r"(本次构建|前一版构建)（([^）]*)）：`([^`]+)`，([\d,]+) 字节，SHA-256 `([0-9a-f]+)`", l)
    if not m:
        continue
    kind, label, name, size, h = m.groups()
    size = int(size.replace(",", ""))
    nf = re.search(r"数据目录 (\d+) 个白名单文件", l)
    nuck = re.search(r"Nuitka 核验 (\d+) 个数据文件", l)
    ff = re.search(r"`ffmpeg.exe` ([\d,]+) 字节，SHA-256 `([0-9a-f]+)`", l)
    sc = re.search(r"退出码 (\d+)，耗时 ([\d.]+) 秒", l)
    gen = re.search(r"生成哈希等于 `([0-9a-f]+)`", l)
    bid = re.search(r"Build ID `(0x[0-9A-F]+)`", l)
    rec_commit = git("log", "--reverse", "--format=%h", "-S" + h[:16], "--", "docs/analysis/gui-exe-build.md").split()
    rec_commit = [c for c in rec_commit]
    actual = MAIN / "build/gui" / name
    a_size = actual.stat().st_size if actual.exists() else ""
    a_sha = sha(actual) if actual.exists() else ""
    rows.append((rec_commit[0] if rec_commit else "", "gui-exe-build.md 第 %d 行" % (i + 4), kind, label,
                 bid.group(1) if bid else "", name, size, h,
                 nf.group(1) if nf else "", nuck.group(1) if nuck else "",
                 (ff.group(1), ff.group(2)) if ff else ("", ""),
                 (sc.group(1), sc.group(2)) if sc else ("", ""),
                 gen.group(1) if gen else "",
                 a_size, a_sha,
                 "一致" if a_size == size else "不一致" if kind == "本次构建" else "无法核对（同名文件已被新构建覆盖）",
                 "一致" if a_sha == h else "不一致" if kind == "本次构建" else "无法核对（同名文件已被新构建覆盖）"))

ff_real = MAIN / "build/ffmpeg-slim/win64/ffmpeg.exe"
selfcheck = (MAIN / "build/gui/selfcheck-report.txt").read_text(errors="replace")
dev_true = "device_verified: True" in selfcheck
gen_ok = "1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e" in selfcheck
passes = selfcheck.count("PASS")
print("selfcheck-report.txt: PASS 行数", passes, "device_verified: True =", dev_true, "生成哈希等于 1abff5b6 =", gen_ok)
print("ffmpeg.exe:", ff_real.stat().st_size, sha(ff_real))
sums = (MAIN / "build/gui/SHA256SUMS.txt").read_text()
print("build/gui/SHA256SUMS.txt:", sums.strip(), " mtime", subprocess.run(["date", "-r", str(MAIN / "build/gui/SHA256SUMS.txt"), "+%F %T"], capture_output=True, text=True).stdout.strip())

with OUT.open("w") as f:
    f.write("record_commit\tlocation\tkind\tlabel\tbuild_id\texe_name\tdoc_size\tdoc_sha256\tdoc_data_files\tdoc_nuitka_check\tdoc_ffmpeg\tdoc_selfcheck_exit_seconds\tdoc_generated_hash\tactual_size\tactual_sha256\tsize_result\tsha256_result\n")
    for r in rows:
        f.write("\t".join(str(x) for x in r) + "\n")
    others = [
        (MAIN / "build/gui-verify/z8-modfusion-gui-v1.1.0-win64.exe", "主检出 build/gui-verify/，PE 时间戳 2026-12-15T11:29:40Z，自检报告 device_verified: False", "0xF9CAEA98"),
        (MAIN / "build/gui/prev/z8-modfusion-gui-v1.1.0-win64.158ffdd3.exe", "主检出 build/gui/prev/，PE 时间戳 2026-12-14T02:39:09Z", ""),
    ]
    for p, loc, bid in others:
        if p.exists():
            f.write("\t".join(str(x) for x in ["（无）", "其它 exe（文档未记录）：" + loc, "未记录", "", bid, p.name, "", "", "", "", "", "", "", p.stat().st_size, sha(p), "无记录", "无记录"]) + "\n")
print("rows:", len(rows))
for r in rows:
    print("  ", r[0], r[2], r[4], r[5], r[6], r[7][:12], "actual", r[13], r[14][:12], r[15], r[16])
