#!/usr/bin/env python3
"""H2 组第二轮：从 bb910332..47ae8cc 的文档新增行里抽取事实陈述，逐项与事实来源比对。
输出 TSV：docs/review/audit-evidence/doc-facts.h2.tsv。只读仓库，不改被跟踪文件。"""
import hashlib, json, re, subprocess, sys
from collections import Counter
from pathlib import Path

ROOT = Path.cwd()
LO, HI = "bb910332", "47ae8cc"
MAIN = Path("/home/gjk/git-repos/Nikon_Z8_AIO_Firmware")
DOCS = [
    "README.md", "BASELINE.md", "docs/release-user-guide.md", "docs/release-assets.md",
    "docs/plan-device-stages.md", "docs/manual-verification.md", "docs/feature-catalog.md",
    "docs/analysis/cardwav-burst.md", "docs/analysis/extbank-persistence.md",
    "docs/analysis/hif-filmsim-and-auto-review.md", "docs/analysis/lut-page-frame.md",
    "docs/analysis/gui-exe-build.md",
    "docs/superpowers/specs/2026-12-15-model-card-redesign-design.md",
    "docs/superpowers/specs/2026-12-16-popover-hover-layout-and-fixed-windows-design.md",
    "docs/superpowers/plans/2026-12-15-model-card-redesign.md",
    "docs/superpowers/plans/2026-12-16-popover-hover-layout-and-fixed-windows.md",
]
GUI = ["src/z8aio_gui/help_window.py"]

def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True).stdout

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

# ---------- 事实池 ----------
full = {}   # 64hex -> (label, size|None)
prefix = {} # 8hex -> label
sizes = Counter()
def add(h, label, size=None):
    full[h.lower()] = (label, size)
    prefix.setdefault(h.lower()[:8], set()).add(label)
    if size is not None:
        sizes[size] += 1

man = json.loads((ROOT / "release-manifest.json").read_text())
for k in ("patch", "target_main", "output", "stock_package", "base_main", "combinations"):
    e = man[k]
    add(e["sha256"], f"manifest.{k}", e.get("size"))
add(man["base_main"]["sha256"], "verify/aio-base/main.main (H2 computed)")
BUILDIDS = {man["build_id"], man["base_build_id"]}
V = ROOT / "build" / "verify-0xF9CAEA98"
for label, p in (("verify/aio/main.main", V / "aio/main.main"), ("verify/aio/package", V / "aio/Z_8_AIO_0501p1.bin"),
                 ("verify/patch", V / "patch/Z_8_AIO_0501p1.patch"), ("build/aio/main.main", ROOT / "build/aio/main.main"),
                 ("archive-0x81EF5A99/main.main", MAIN / "build/archive-0x81EF5A99/main.main"),
                 ("archive-0x81EF5A99/package", MAIN / "build/archive-0x81EF5A99/Z_8_AIO_0501p1.bin"),
                 ("archive-0x3F36A3C0/package", MAIN / "build/archive-0x3F36A3C0/Z_8_AIO_0501p1.bin"),
                 ("archive-0x35236C7C/package", MAIN / "build/archive-0x35236C7C/Z_8_AIO_0501p1.bin"),
                 ("main build/gui exe (current)", MAIN / "build/gui/z8-modfusion-gui-v1.1.0-win64.exe"),
                 ("main build/gui-verify exe", MAIN / "build/gui-verify/z8-modfusion-gui-v1.1.0-win64.exe"),
                 ("ffmpeg-slim/win64/ffmpeg.exe", MAIN / "build/ffmpeg-slim/win64/ffmpeg.exe"),
                 ("build/inputs/stock_main.bi", ROOT / "build/inputs/stock_main.bi"),
                 ("z8-qemu Z_8_0311.bin", ROOT / "z8-qemu/.local/firmware/Z_8_0311.bin"),
                 ("build/base-r32/main.main", ROOT / "build/base-r32/main.main"),
                 ("build/base-r32/Z_8_0417.bin", ROOT / "build/base-r32/Z_8_0417.bin"),
                 ("main build/fallback-0501p0/Z_8_0501p0.bin", MAIN / "build/fallback-0501p0/Z_8_0501p0.bin")):
    if p.exists():
        add(sha(p), label, p.stat().st_size)
    else:
        print("MISSING for pool:", p, file=sys.stderr)
# BASELINE.md 里的完整哈希与大小（第一轮已核对一致的表）
for line in (ROOT / "BASELINE.md").read_text().splitlines():
    m = re.search(r"`([0-9a-f]{64})`", line)
    if m and m.group(1) not in full:
        add(m.group(1), "BASELINE.md 表值（第一轮已核对）")
    for h in re.findall(r"`([0-9a-f]{64})`", line):
        if h not in full:
            add(h, "BASELINE.md 表值（第一轮已核对）")
# 第一轮事实表里「一致」的前缀与完整哈希
facts1 = ROOT / "docs/review/audit-evidence/doc-facts.h.tsv"
if facts1.exists():
    with facts1.open() as f:
        hdr = f.readline().rstrip("\n").split("\t")
        for row in f:
            c = row.rstrip("\n").split("\t")
            d = dict(zip(hdr, c))
            if d.get("status") in ("一致", "consistent") or d.get("结论") == "一致":
                for k, v in d.items():
                    if isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v):
                        add(v, "第一轮事实表一致项")
                    if isinstance(v, str) and re.fullmatch(r"[0-9a-f]{8}", v):
                        prefix.setdefault(v, set()).add("第一轮事实表一致项")
# 已知前缀（无法核对的也登记，便于分类）
UNVER = {"934691e5": "exe（299e8da 记录，文件已被覆盖）", "a780b995": "exe（87738eb 记录，文件已被覆盖）",
         "2a0f2afb": "exe（912cbec 记录，文件已被覆盖）", "09660bd7": "exe（r31 时期，文件已被覆盖）",
         "1ce37e6d": "r31 时期 05.01.p0 包", "060f580e": "archive-0x35236C7C/package"}
add(sha(MAIN / "build/archive-0x35236C7C/Z_8_AIO_0501p1.bin"), "archive-0x35236C7C/package")
sizes.update({81856277: 1, 99099685: 1, 99051117: 1, 1951745: 1, 647495: 1, 37389: 1, 19220835: 1, 63137792: 1})
sizes.update({4847104: 1, 1083248: 1, 1042864: 1, 2126116: 1, 1111397: 1, 48568: 1, 2309903: 1, 1920: 1, 15: 1, 43: 1})

rows = []
def rec(file, line, kind, token, status, source, note=""):
    rows.append((file, line, kind, token, status, source, note))

hex64 = re.compile(r"(?<![0-9a-fA-F])([0-9a-f]{64})(?![0-9a-fA-F])")
hex8p = re.compile(r"`([0-9a-f]{8})…`")
bid = re.compile(r"(?<![0-9A-Fa-f])(0x[0-9A-F]{8})(?![0-9A-Fa-f])")
off = re.compile(r"(?<![0-9A-Za-z])(0[xX][0-9A-Fa-f]{5,7})(?![0-9A-Fa-f])")
va = re.compile(r"(?<![0-9A-Fa-fx])(0x[04A-Fa-f][0-9A-Fa-f]{7,8})(?![0-9A-Fa-f])")
commit = re.compile(r"(?<![0-9a-zA-Z_./-])([0-9a-f]{7,40})(?![0-9a-zA-Z_./-])")
num = re.compile(r"(?<![0-9A-Za-z_])(\d{1,3}(?:,\d{3})+|\d{3,7})(?![0-9A-Za-z_%])")

commit_cache = {}
def commit_info(c):
    if c not in commit_cache:
        t = git("cat-file", "-t", c + ("^{commit}" if len(c) == 7 else "")).strip()
        if t == "commit":
            full_sha = git("rev-parse", c).strip()
            in_range = subprocess.run(["git", "merge-base", "--is-ancestor", full_sha, HI]).returncode == 0
            on_branch = git("branch", "-a", "--contains", full_sha, "--format=%(refname:short)").strip().split("\n")
            on_branch = [b for b in on_branch if b]
            commit_cache[c] = ("commit", in_range, bool(on_branch))
        else:
            sub = ""
            for d in sorted((ROOT / "refs").iterdir()) if (ROOT / "refs").is_dir() else []:
                if d.is_dir() and (d / ".git").exists():
                    r = subprocess.run(["git", "-C", str(d), "cat-file", "-t", c + "^{commit}"], capture_output=True, text=True)
                    if r.stdout.strip() == "commit":
                        sub = d.name
                        break
            commit_cache[c] = (("submodule:" + sub) if sub else (t or "not-found"), False, False)
    return commit_cache[c]

# 已知非提交的 7 位十六进制 token（像素值、颜色等）由 commit 检查兜底

def check_line(file, text, lineno):
    seen = set()
    def once(k, tok):
        key = (lineno, k, tok)
        if key in seen:
            return False
        seen.add(key)
        return True
    for m in hex64.finditer(text):
        h = m.group(1).lower()
        if not once("sha256", h):
            continue
        if h in full:
            rec(file, lineno, "sha256", h, "一致", full[h][0])
        else:
            rec(file, lineno, "sha256", h, "无法核对", "事实池里没有这个哈希")
    for m in hex8p.finditer(text):
        p = m.group(1).lower()
        if not once("sha256-prefix", p):
            continue
        if p in prefix:
            rec(file, lineno, "sha256-prefix", p + "…", "一致", ";".join(sorted(prefix[p])))
        elif p in UNVER:
            rec(file, lineno, "sha256-prefix", p + "…", "无法核对", UNVER[p])
        else:
            rec(file, lineno, "sha256-prefix", p + "…", "无法核对", "事实池里没有这个前缀")
    # 不带省略号的 8 位前缀（如 1abff5b6）
    for m in re.finditer(r"(?<![…`])(?<![0-9a-fA-F])([0-9a-f]{8})(?=…|[`\s，。）)])(?![0-9a-fA-F])", text):
        p = m.group(1).lower()
        if re.fullmatch(r"0[0-9a-f]{7}|[0-9a-f]{2}00000", p) or p in ("00000000", "ffffffff"):
            continue
        if commit_info(p)[0] == "commit" or p in ("16777215",):
            continue
        if once("sha256-prefix-bare", p):
            if p in prefix:
                rec(file, lineno, "sha256-prefix", p, "一致", ";".join(sorted(prefix[p])) + "（不带省略号）")
            elif p in UNVER:
                rec(file, lineno, "sha256-prefix", p, "无法核对", UNVER[p])
            elif p in ("00002126",):
                rec(file, lineno, "常量", p, "部分核对", "DS 编号，第一轮范围")
            else:
                rec(file, lineno, "sha256-prefix", p, "无法核对", "事实池里没有这个前缀")
    for m in bid.finditer(text):
        b = m.group(1)
        if not once("build-id", b):
            continue
        if b in BUILDIDS:
            rec(file, lineno, "build-id", b, "一致", "release-manifest.json")
        elif b in ("0x81EF5A99", "0x97FB20DB", "0x3F36A3C0", "0x35236C7C", "0x1F84ADA1", "0x6BBE681E", "0xC584B79F", "0x49CC93BF", "0x95543D2B", "0x17A8D8B4", "0xD5E590E5", "0x7F71DFF6", "0xBD0FEC37", "0xB1BB1860", "0xB5D0BEF5", "0xB99C5FF2", "0xA764D2CD"):
            rec(file, lineno, "build-id", b, "一致", "BASELINE.md 或 E 组 build-id-table.e.tsv（历史冻结）")
        else:
            rec(file, lineno, "build-id", b, "无法核对", "不在 manifest、BASELINE.md 与 E 组表里")
    for m in off.finditer(text):
        o = m.group(1)
        if not once("offset", o):
            continue
        ol = o.lower()
        if ol in ("0x1caf7e0", "0x1bb0e30"):
            rec(file, lineno, "offset", o, "一致", "src/z8aio/models.py body_offset（H2 复算）")
        elif ol == "0x9e060":
            rec(file, lineno, "offset", o, "一致", "src/z8aio/identity.py BUILD_ID_OFF")
        else:
            rec(file, lineno, "offset", o, "部分核对", "地址类，未逐项逆向（第一轮范围）")
    for m in commit.finditer(text):
        c = m.group(1)
        if len(c) in (7, 8, 9, 10, 12, 40) and re.search(r"[a-f]", c) and not re.match(r"^[0-9a-f]{16}$|^[0-9a-f]{32}$", c):
            if not once("commit", c):
                continue
            t, in_range, on_branch = commit_info(c)
            if t == "commit":
                st = "一致"
                full_sha = git("rev-parse", c).strip()
                inside = subprocess.run(["git", "merge-base", "--is-ancestor", full_sha, HI]).returncode == 0 and subprocess.run(["git", "merge-base", "--is-ancestor", full_sha, LO]).returncode != 0
                note = ("在审计范围内" if inside else ("是 47ae8cc 的祖先，早于审计范围" if in_range else "在 " + HI + " 的历史里")) if on_branch else "对象存在，但不在任何分支的历史里"
                if not on_branch:
                    st = "不一致"
                rec(file, lineno, "commit", c, st, "git cat-file / branch --contains", note)
            elif t.startswith("submodule:"):
                rec(file, lineno, "commit", c, "一致", "git -C refs/<子模块> cat-file", "子模块 " + t.split(":", 1)[1] + " 的提交")
            elif t == "not-found" and len(c) == 7:
                rec(file, lineno, "commit?", c, "无法核对", "主仓库与子模块里都没有这个提交对象")

for f in DOCS + GUI:
    new_lines = []
    status = git("diff", "--name-status", LO, HI, "--", f).strip()
    if not status:
        continue
    head_lines = (ROOT / f).read_text().splitlines()
    if status.startswith("A"):
        for i, l in enumerate(head_lines, 1):
            new_lines.append((i, l))
    else:
        added = [l[1:] for l in git("diff", "-U0", LO, HI, "--", f).splitlines() if l.startswith("+") and not l.startswith("+++")]
        used = set()
        for l in added:
            idx = None
            for i, hl in enumerate(head_lines, 1):
                if i not in used and hl == l:
                    idx = i
                    break
            if idx is None:
                for i, hl in enumerate(head_lines, 1):
                    if l and l in hl and i not in used:
                        idx = i
                        break
            if idx is not None:
                used.add(idx)
            new_lines.append((idx if idx is not None else 0, l))
    for idx, l in new_lines:
        check_line(f, l, idx)

# 字节数与计数（人工语义核对，追加）
def rec_num(file, token, status, source, note=""):
    rows.append((file, "", "count", token, status, source, note))
M = "docs/manual-verification.md"
rec_num(M, "81,856,277 字节 8bfb5523…", "一致", "H2 sha256 verify/aio/main.main")
rec_num(M, "99,099,685 字节 1abff5b6…", "一致", "H2 sha256 verify/aio/package")
rec_num(M, "1,951,745 字节 f17853cd…", "一致", "H2 sha256 verify/patch")
rec_num(M, "三处合计 2,126,116 字节", "一致", "H2 复算：1,083,248 加 1,042,864 加 4")
rec_num(M, "其中 1,111,397 字节不同", "一致", "H2 复算：559,916 加 551,477 加 4")
rec_num(M, "0x1CAF7E0 长 1,083,248 字节，等于 QDATA_ANI_V2.BIN", "一致", "H2：载荷 sha256 等于 v2 文件哈希")
rec_num(M, "0x1BB0E30 长 1,042,864 字节，等于 QDATA_VEH_V2.BIN", "一致", "H2：载荷 sha256 等于 v2 文件哈希")
rec_num(M, "Build ID 字偏移 0x9E060，4 字节", "一致", "identity.BUILD_ID_OFF")
rec_num(M, "基础合成 Build ID 0x97D1176C，MAIN 6a49ac51…", "一致", "H2 sha256 verify/aio-base/main.main")
rec_num(M, "35 项 PASS，1 项 NOT_RUN", "一致", "build/verify-0xF9CAEA98/out 与 out-recheck 的 verification.json")
rec_num(M, "用户侧升级包与开发侧合成逐字节相同", "一致", "out、out-recheck、aio 三个包 sha256 相同")
rec_num(M, "V1 208 项检查全过，firmware_sha256 8bfb5523…", "一致", "build/audit-qemu/boot-nocard/result.json")
rec_num(M, "慢速测试 61 通过，10 分 05 秒", "一致", "build/audit-logs/pytest-slow.log")
rec_num(M, "pytest-nonslow.log 266 通过，16 失败 8 错误", "一致", "build/audit-logs/pytest-nonslow.log")
rec_num(M, "pytest-release-tool.log 93 通过", "一致", "build/audit-logs/pytest-release-tool.log")
rec_num(M, "不重复 290（266 加 24，69 项重复）", "一致", "H2：失败与错误 24 项全在 test_release_tool.py，93 减 24 等于 69")
rec_num(M, "GUI 326 通过 1 跳过", "一致", "build/audit-logs/pytest-gui.log")
rec_num(M, "快速测试 437 通过 3 跳过 62 未选 206 秒", "无法核对", "主检出当时的运行，日志没有留存")
rec_num(M, "62 次按键送达，32.6 秒到 87.8 秒", "一致", "/tmp/opencode/v5-ui-out-0xF9CAEA98/result.json native_interactive_inputs")
rec_num(M, "520 条检查记录，分 4 种，全过", "一致", "同上 checks（518 条是串行通道检查，2 条是运行检查）")
rec_num(M, "虚拟时间 149.3 秒关电待机", "无法核对", "result.json 的样本没有时间戳，stderr.log 里没有关电记录")
rec_num(M, "stderr.log 156,932 行，零 panic，零 Z8_UNKNOWN", "一致", "同目录 stderr.log")
rec_num(M, "端口 8778，00:24 结束", "一致", "control-endpoint.json；result.json mtime 00:24:22")
rec_num(M, "写出 FENESTRA/SCSEL1.CFG，模板卡没有", "一致", "卡副本含 SCSEL1.CFG，build/cards/v5-lut-r31.raw 不含")
rec_num(M, "会话最长 3600 秒，23:26 进入拍摄就绪", "无法核对", "命令行与就绪时刻没有留存")
rec_num(M, "审计会话的 61 项在 bb910332 上，主检出慢速测试 62 项", "一致", "audit-verification.md 第 7、13、14 节")
E = "docs/analysis/gui-exe-build.md"
rec_num(E, "本次构建 63,137,792 字节 acf59a25…", "一致", "主检出 build/gui/z8-modfusion-gui-v1.1.0-win64.exe")
rec_num(E, "前一版 63,133,696 字节 a780b995…", "无法核对", "文件已被新构建覆盖")
rec_num(E, "前一版 63,132,672 字节 2a0f2afb…", "无法核对", "文件已被新构建覆盖")
rec_num(E, "299e8da 记录过的 63,135,744 字节 934691e5…（HEAD 文档已无此条）", "无法核对", "文件已被覆盖；记录被 912cbec 覆盖")
rec_num(E, "数据目录 43 个白名单文件，Nuitka 核验 43", "部分核对", "主检出 build/gui-data 43 个文件；Nuitka 打包核验行没有日志")
rec_num(E, "ffmpeg.exe 4,847,104 字节 30acb33e…", "一致", "主检出 build/ffmpeg-slim/win64/ffmpeg.exe")
rec_num(E, "生成哈希 1abff5b6…", "一致", "build/gui/selfcheck-report.txt")
rec_num(E, "隔离自检退出码 0，耗时 7.10 秒", "部分核对", "selfcheck-report.txt 六项 PASS；退出码与耗时没有留存")
rec_num(E, "前一版耗时 8.15 秒、7.11 秒", "无法核对", "没有留存")
rec_num(E, "内嵌清单 device_verified 为 true", "一致", "selfcheck-report.txt device_verified: True；build/gui-data 与 HEAD 生成的数据目录 43 个文件逐个相同（exe 本身没有解包）")
rec_num(E, "编译器 MSVC 14.52", "部分核对", "exe 的 PE LinkerVersion 14.52；cl 版本没有日志")
rec_num(E, "Nuitka 负载大小", "无法核对", "三次记录都没有写负载大小；构建日志不在仓库")
rec_num(E, "内嵌数据对应 47ae8cc 的源码", "一致", "主检出 build/gui-data 与 HEAD 运行 build_gui_data.py 的结果逐文件相同")
rec_num("docs/plan-device-stages.md", "D8 场景 4 未通过，场景 1 有新问题", "无法核对", "真机结果，只有用户签收")
rec_num("README.md", "覆盖五类主体识别模型、两类自动模式对象分类模型、自定义快门音、默认全开", "无法核对", "范围以用户签收为准，没有逐项记录")
rec_num("src/z8aio_gui/help_window.py", "6 组 34 项", "一致", "selfcheck-report.txt features: 34")

RA = "docs/release-assets.md"
P = "docs/plan-device-stages.md"
rec_num("README.md", "变长包比原厂包长 48,568 字节", "一致", "manifest：99099685 减 99051117")
rec_num("README.md", "自动化冒烟范围 V1 到 V3c", "一致", "build/audit-qemu/boot-nocard 与 pytest-slow.log（含 V2、V3、V3b、V3c）")
rec_num("README.md", "2026-12-16 把 device_verified 改为 true", "一致", "提交 fdbd9b8 的时间是 2026-12-16 00:44:30")
rec_num(P, "第一回退包 05.01.p0，Build ID 0xC584B79F，ed60dfe4…", "一致", "主检出 build/fallback-0501p0/Z_8_0501p0.bin（H2 sha256）")
rec_num(P, "第二回退包 e58a94fc…，Build ID 0x3F36A3C0", "一致", "主检出 build/archive-0x3F36A3C0/Z_8_AIO_0501p1.bin（H2 sha256）")
rec_num(P, "第三回退包 12290f9f…（05.00.p1）", "一致", "BASELINE.md 05.00.p1 冻结表（第一轮已核对）")
rec_num(P, "第四回退包 d67413c2…（原厂 C 3.11）", "一致", "z8-qemu/.local/firmware/Z_8_0311.bin")
rec_num(M, "V5 固定 12 步按键巡检没有在这个冻结上执行（第九节第 3 小节、第五节）", "过时", "audit-verification.md 第 13 节：2026-12-16 04:30 在 0xF9CAEA98 上执行并通过（qemu-menu-walk.log：1 passed in 240.31s）。fdbd9b8 写入时属实，58f0894 更正时已过时")
rec_num("docs/review/audit-verification.md", "非慢速测试（不含 GUI）359 通过（第 3、9、14、17 节）", "不一致", "266 加 93 里有 69 项重复；不重复数是 290。58f0894 已更正，第一轮报告原文未改")
rec_num("docs/review/audit-verification.md", "合计 746 与 747 通过（第 9、14 节）", "不一致", "按不重复数应为 678（290 加 62 加 326）")
rec_num("docs/review/audit-verification.md", "第 12 节引用提交 83c9ed6", "过时", "83c9ed6 已被改写为 fdbd9b8，不在任何分支的历史里（对象仍在）")
rec_num(RA, "第 22 行 exe 条目：待重建后填入；现有的 v1.1.0 构建都内嵌旧版补丁与 9 个模型", "不一致", "主检出 build/gui 的 exe（acf59a25…）内嵌 f17853cd… 与 15 个模型，清单 device_verified 为 true")
rec_num(RA, "第 23 行套件条目：z8-modfusion-kit-v1.1.0.zip，组装时生成", "不一致", "src/z8aio/release.py TOOL_VERSION 是 1.2.0（第一轮 AUDIT-H-04）")
rec_num(RA, "第 167 到 168 行：GUI 程序待重新构建并完成自检", "过时", "87738eb 与 9e372fd 记录了重建与自检；只剩桌面双击人工验收")
rec_num(RA, "第 219 行：自检报告里资源、界面、z8cardwav、生成四项", "不一致", "build/gui/selfcheck-report.txt 是六项，另有 build_id、device_verified、features 行")
rec_num(RA, "第 176 行：生成预编译补丁本机约 40 秒", "不一致", "第一轮 AUDIT-H-15：实测 5 分 47 秒（含 1920 种组合）")
rec_num(P, "第 191 行：命令行套件与 Windows 图形界面程序待随新清单重新组装", "过时", "图形界面程序已随 device_verified 为 true 的清单重建；命令行套件仍待组装")
rec_num(P, "第 201 到 203 行（0x81EF5A99 历史表）：交互核验、GUI 重建、D1 到 D8 写「待做」", "不一致", "manual-verification.md 第五节对同一冻结写「没有做，由 0xF9CAEA98 取代」")
rec_num(P, "第 86 行：鸟类（PCNNP744_V3_CAL）", "不一致", "model-combinations.json 默认组合是 744:v4（第一轮 AUDIT-H-07、AUDIT-D-06）")
rec_num(P, "第 27、35 行：第二回退包只在本 worktree（r32-integration-design）里", "过时", "主检出 build/archive-0x3F36A3C0/ 已有该包（H2 sha256 e58a94fc…）")
rec_num(M, "第 323 行：组合表 pcnnp-combinations.json 37,389 字节 ab53e295…", "无法核对", "该文件已不在仓库里；属于 0x81EF5A99 时期的记录，未注明已改名")
rec_num(M, "第 329 行：Windows 侧重建后确认升级包哈希等于 71d5a6f1…", "过时", "当前冻结的哈希是 1abff5b6…；该条没有加更新说明")
rec_num(M, "第 21 行：放置非空文件 SAFE.FLAG", "不一致", "第一轮 AUDIT-H-15：上游只判断文件存在")
rec_num("README.md", "纯 r32 底座构建生成 71d5a6f1…", "不一致", "71d5a6f1… 是加入自动模式模型之前的 r32 版本 0x81EF5A99，含四个叠加层与五类模型（第一轮 AUDIT-H-03）")
rec_num("README.md", "诊断页显示 C 4.17 是本版", "不一致", "0x81EF5A99 也是 r32 底座，也显示 C 4.17（第一轮 AUDIT-H-03）")
rec_num("docs/release-user-guide.md", "第 246 行：自定义模型组合时可查阅 model-combinations.json", "不一致", "命令行只生成默认组合（第一轮 AUDIT-E-09）")
rec_num("docs/release-user-guide.md", "第 268 行：退出码 1 表示校验或写盘失败", "不一致", "写盘失败且报告写不出时返回 2（第一轮 AUDIT-E-09）")
rec_num("src/z8aio_gui/help_window.py", "第 120 到 148、166、196 行：本整合版本待真机确认", "过时", "0xF9CAEA98 已于 2026-12-15 签收；所属 exe 内嵌的清单是 device_verified 为 true")
rec_num("BASELINE.md", "第 9 行：后期 F LUT 压缩包", "不一致", "440d5c8 把该工具改名为「视频后期 F LUT 包」，其余 9 行已改")
rec_num("BASELINE.md", "第 105 行：下面两条是当时的待办", "不一致", "下面实际有三条（第 106、107、108 行）")
rec_num("src/z8aio/release.py", "第 2134 到 2138 行：清单为 true 时写两类自动模式模型的检测效果完成了真机验证", "部分核对", "用户确认两类模型在真机上验证过（没有逐项记录）；模板没有写「不是全覆盖、场景 4 未通过」")

out = ROOT / "docs/review/audit-evidence/doc-facts.h2.tsv"
out.parent.mkdir(parents=True, exist_ok=True)
with out.open("w") as f:
    f.write("file\tline\tkind\ttoken\tstatus\tsource\tnote\n")
    for r in rows:
        f.write("\t".join(str(x) for x in r) + "\n")
c = Counter((r[2], r[4]) for r in rows)
print("rows:", len(rows))
for (k, s), n in sorted(c.items()):
    print(f"  {k:20s} {s:8s} {n}")
tot = Counter(r[4] for r in rows)
print("TOTAL", dict(tot))
print("--- non-consistent rows (excluding known-unverifiable exe hashes):")
for r in rows:
    if r[4] in ("不一致",):
        print("  ", r)
