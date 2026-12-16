"""主审计组：生成 audit-hooks.md（A1 加 A2 合并）和 audit-findings.md（两轮，带裁决）。"""
import re, sys
from pathlib import Path
from collections import Counter
R = Path("docs/review")
TARGET = "bb910332ce3c1de07455ee95c7489e95f5c188aa"
TARGET2 = "47ae8cced5ff0316af1da176475bd0fd676d517f"

a1 = (R / "audit-hooks-partA1.md").read_text(encoding="utf-8")
a2 = (R / "audit-hooks-partA2.md").read_text(encoding="utf-8")
head = "# Hook 点位、跳板与调用关系总表（A 组合并报告）" + chr(10) + chr(10)
head += "目标提交：" + chr(96) + TARGET + chr(96) + chr(10) + "审计时间：2026-12-15 到 2026-12-16" + chr(10)
head += "组成：A1 组（本项目自有跳板与 Hook，原文件 audit-hooks-partA1.md）和 A2 组（spaf 叠加层、菜单、扩展拍摄菜单库持久化、字符串 ID，原文件 audit-hooks-partA2.md）。" + chr(10)
head += "主审计组复核记录见 audit-verification.md 第 4.3 节和第 15 节。" + chr(10) + chr(10)
(R / "audit-hooks.md").write_text(head + a1.rstrip() + chr(10) + chr(10) + "---" + chr(10) + chr(10) + a2.rstrip() + chr(10), encoding="utf-8")

ADJ = {
 "AUDIT-C-13": ("P4", "A2 组已证明：底座在 0x40F3E78C 的钩子（2 到 1、3 到 0 的归一化）由 z8aio/nraw 在 spaf 压缩后的等价点 0x40F3D814 完整恢复，块内没有第二个被覆盖位点。不构成缺陷，降为文档补充建议：在 conflicts-r32.md 写明这一对应关系。", True),
 "AUDIT-A-13": ("P4", "这是审计工具自身的缺陷，不是项目问题。不计入项目问题统计，保留编号以便追溯。工具已修正，见 audit-verification.md 第 15、16 节。", False),
 "AUDIT-B-02": (None, "与 AUDIT-C-16 是同一件事的两个角度（B 组看合成器候选表，C 组看底座状态区），合并处理。", True),
 "AUDIT-F-05": (None, "与 AUDIT-D-05 相同，合并处理。", True),
 "AUDIT-D-08": (None, "E 组复核属实并并入 AUDIT-E-01。", True),
 "AUDIT-H-07": (None, "包含 AUDIT-D-06 指出的位置，合并处理。", True),
 "AUDIT-H-12": (None, "包含 AUDIT-B-04、A-07、F-04 提到的注释位置，合并处理。", True),
}
MAIN = [
 ("AUDIT-M-01", "P2", "固件功能（来源：维护者真机报告，本审计未复现）", "docs/manual-verification.md 第九节（主检出提交 fdbd9b8，历史改写前是 83c9ed6）",
  "Build ID 0xF9CAEA98 的真机核验里，D8 场景 4（10-bit HIF 的颗粒与 HDF）未通过：颗粒与 HDF 对原厂 HLG 照片和 NFP 的 SDR HEIF 照片不生效，或时生效时不生效。另一条：一组 JPEG 连拍里只有部分照片带 HDF，原因未确认。",
  "把这两条写进用户文档的已知问题和功能清单，并在修复或确认原因之前不把 HIF 颗粒与 HDF 列为可用功能。连拍 HDF 的问题与 AUDIT-C-02 的异步提交队列有关，建议在上游确认队列满时的行为。",
  "不需要新增自动化测试。真机 D8 场景 4 和场景 1 要有逐项记录。"),
 ("AUDIT-M-02", "P3", "合成流水线", "src/z8aio/compose.py 的 assert_copy_end 和 decode_copy_end",
  "启动拷贝窗口 [0x40200000, 0x40C00000) 的长度 0xA00000 恰好等于固定复制长度和第二块缓冲区的偏移，没有余量。底座已经把窗口开到上限，本项目叠加层在窗口内的最高地址是 0x40A382C0。",
  "窗口本身没有越界（主审计组独立反汇编核实）。风险在将来：底座再增大窗口会越界，而本项目只在叠加层一侧有 assert_copy_end。建议在 compose 里加一条断言：解码出的拷贝终点不超过 0x40C00000。",
  "加一个单元测试：把底座拷贝终点改成 0x40C00004，断言 compose 拒绝。"),
 ("AUDIT-M-03", "P4", "工程配置", "pyproject.toml",
  "仓库没有 ruff 配置。全仓运行 ruff check 得到 14134 条，因为子模块目录也被扫描。src/z8aio 有 3 条、tests 有 8 条告警，与文档「零告警」的说法只在「改动的文件」这个口径下成立。",
  "在 pyproject.toml 加 [tool.ruff] 的 extend-exclude，排除 refs/ 和 build/。修掉 11 条现存告警。", "不需要新增测试。"),
 ("AUDIT-M-04", "P4", "GUI 构建", "scripts/build_ffmpeg_slim.py",
  "精简 FFmpeg 的两次构建只差 PE 头时间戳的 3 个字节，功能可复现但不是逐位可复现。manifest 的 binary_sha256 只用于本机缓存一致性，不能作为发布二进制的固定身份。",
  "在构建脚本里给链接器加可复现选项（lld 的 --reproducible），或在文档里写明发布 EXE 里的 ffmpeg.exe 哈希以当次构建记录为准。", "不需要新增测试。"),
 ("AUDIT-M-05", "P4", "测试基础设施", "tests/（运行环境）",
  "G 组在机器满载时运行变异实验，观察到 5 次 pytest 进程段错误和 20 个作业的确定性校验失败（CRC、SHA-1、哈希不符），空闲时重跑全部通过，根因没有查明。主审计组在满载时运行的冻结流水线（12 个并行进程）结果逐字节稳定。",
  "在空闲机器上单独重跑一次全套慢速测试和冻结流水线，确认结果稳定。如果段错误复现，用 faulthandler 定位到具体用例和原生库（keystone-engine、unicorn）。在根因查明之前，满载时得到的哈希或 CRC 不符结果不能当作结论。",
  "不需要新增测试。记录在案，等根因查明后决定是否补充。"),
]
STATUS = [
 ("A1、A2 固件跳板与 spaf 叠加层", "A-01 到 A-15", "全部未修复", "src/z8aio 在两轮之间没有改动"),
 ("B 补丁整合", "B-01 到 B-04", "全部未修复", "同上"),
 ("C 上游 FENESTRA", "C-01 到 C-16", "全部未修复", "子模块 gitlink 没有变化。C-01（底座未经上游真机验证）的情况有变化：本项目已在 0xF9CAEA98 上完成维护者签收的真机验证，但上游标记没有变"),
 ("D 模型", "D-01 到 D-09", "D-06 已修复（提交 b674822），其余未修复", "src/z8aio、模型子模块没有变化；D-06 是文档问题"),
 ("E 构建与发布", "E-01 到 E-12、D-01、D-03", "全部未修复", "src/z8aio/release.py 和 scripts 在两轮之间没有改动"),
 ("F GUI", "F-01 到 F-13、D-05", "全部未修复", "F2 组逐条核对，涉及文件没有改动。F-04 的情况有变化：清单已是 true，界面仍不显示"),
 ("H 文档", "H-01 到 H-18", "已修复 0，部分修复 6（H-01、H-02、H-05、H-06、H-07、H-13），未修复 12", "H2 组逐条核对。五条 P2：H-01、H-02、H-05 部分修复，H-03、H-04 未修复"),
 ("G 测试", "G-01 到 G-03 等", "未修复", "新增的 GUI 测试没有补上第一轮指出的缺口"),
]
SEV_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3, "P4": 4}
reports = sorted(p for p in R.glob("audit-*.md") if p.name not in ("audit-findings.md", "audit-hooks.md", "audit-plan.md"))
entries = []
for p in reports:
    text = p.read_text(encoding="utf-8")
    parts = re.split(r"(?m)^#{3,5} (AUDIT-[A-Za-z0-9]+-\d+)[^\n]*$", text)
    for i in range(1, len(parts), 2):
        fid = parts[i]
        body = re.split(r"(?m)^#{1,5} (?!AUDIT-)", parts[i + 1])[0].strip()
        m = re.search(r"严重程度[：:]\s*\**\s*(P[0-4])", body)
        sev = m.group(1) if m else "P?"
        m2 = re.search(r"问题描述[：:]\s*(.+)", body)
        desc = (m2.group(1) if m2 else "").strip().lstrip("*").strip()
        new = ADJ.get(fid, (None, "", True))[0] or sev
        entries.append(dict(fid=fid, sev0=sev, sev=new, src=p.name, body=body, desc=desc, adj=ADJ.get(fid)))
for fid, sev, mod, files, desc, fix, tests in MAIN:
    lines = ["- 严重程度：" + sev, "- 所属模块：" + mod, "- 受影响文件：" + files, "- 受影响提交：" + TARGET,
             "- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98", "- 涉及固件地址：见描述", "- 问题描述：" + desc,
             "- 独立核验过程：见 audit-verification.md 对应小节", "- 实际代码或机器指令证据：见 audit-verification.md 对应小节和 docs/review/audit-evidence/",
             "- 根本原因：见描述", "- 触发条件：见描述", "- 实际影响：见描述", "- 是否可能影响刷机或设备安全：否",
             "- 目前测试是否能够发现：不能", "- 修复建议：" + fix, "- 修复后需要增加的测试：" + tests,
             "- 验证状态：已验证（来源已标明）", "- 结论置信度：中到高"]
    entries.append(dict(fid=fid, sev0=sev, sev=sev, src="主审计组", body=chr(10).join(lines), desc=desc, adj=None))
def rnd(e):
    n = int(re.search(r"-(\d+)$", e["fid"]).group(1))
    return 1 if n < 20 else 2
for e in entries:
    e["round"] = rnd(e)
entries.sort(key=lambda e: (SEV_ORDER.get(e["sev"], 9), e["fid"]))
counted = [e for e in entries if not (e["adj"] and not e["adj"][2])]
c1 = Counter(e["sev"] for e in counted if e["round"] == 1)
c2 = Counter(e["sev"] for e in counted if e["round"] == 2)
ids = [e["fid"] for e in entries]
dups = sorted({i for i in ids if ids.count(i) > 1})
def row(cnt, sev, meaning):
    return "| " + sev + " | " + str(cnt.get(sev, 0)) + " | " + meaning + " |"
out = ["# 问题清单", "", "第一轮目标提交：" + chr(96) + TARGET + chr(96) + "。第二轮目标提交：" + chr(96) + TARGET2 + chr(96) + "（范围 bb910332 到 47ae8cc）。汇总时间：2026-12-16。", "",
       "来源：十个审计组在两轮里的报告和主审计组的发现。主审计组的裁决写在「裁决」一节。第一轮的条目编号小于 20，第二轮的条目编号从 20 起。", "",
       "## 统计", "", "| 严重程度 | 第一轮 | 第二轮 | 含义 |", "|---|---|---|---|"]
for sev, meaning in (("P0", "可能变砖、无法启动、不可恢复的数据或内存破坏"), ("P1", "严重功能故障、系统不稳定、错误固件发布"),
                     ("P2", "一定条件下的功能错误、兼容性问题、GUI 或构建错误、文档把验证状态写大、分发物缺少权利依据"),
                     ("P3", "低风险缺陷、边界、可维护性、文档准确性"), ("P4", "建议")):
    out.append("| " + sev + " | " + str(c1.get(sev, 0)) + " | " + str(c2.get(sev, 0)) + " | " + meaning + " |")
n1 = sum(1 for e in counted if e["round"] == 1); n2 = sum(1 for e in counted if e["round"] == 2)
out += ["", "第一轮 " + str(n1) + " 条计入统计，第二轮新增 " + str(n2) + " 条，另有 " + str(len(entries) - len(counted)) + " 条经裁决不计入（AUDIT-A-13，审计工具自身的问题）。重复编号：" + (", ".join(dups) if dups else "无"), ""]
out += ["## 主审计组裁决", ""]
for fid, (new, note, incl) in ADJ.items():
    e = next((x for x in entries if x["fid"] == fid), None)
    if e is None:
        continue
    out.append("- " + fid + "：原 " + e["sev0"] + "，裁决后 " + e["sev"] + "。" + note + ("" if incl else "（不计入统计）"))
out += ["", "## 第一轮问题在第二轮目标提交（47ae8cc）上的状态", "", "| 领域 | 编号 | 状态 | 依据 |", "|---|---|---|---|"]
for a, b, c, d in STATUS:
    out.append("| " + a + " | " + b + " | " + c + " | " + d + " |")
out += ["", "逐条状态见各组报告的第二轮章节（audit-gui.md 第 9 节、audit-docs.md 的 R1 到 R3）。", "", "## 一览（按严重程度）", "", "| 编号 | 轮次 | 严重程度 | 来源报告 | 问题描述（首句） |", "|---|---|---|---|---|"]
for e in entries:
    out.append("| " + e["fid"] + " | " + str(e["round"]) + " | " + e["sev"] + " | " + e["src"] + " | " + e["desc"][:170].replace("|", chr(92) + "|") + " |")
out += ["", "## 全部条目", ""]
for e in entries:
    out += ["### " + e["fid"], "", "来源：" + e["src"] + "（第 " + str(e["round"]) + " 轮）" + ("。主审计组裁决：" + e["adj"][1] if e["adj"] else ""), "", e["body"], ""]
(R / "audit-findings.md").write_text(chr(10).join(out), encoding="utf-8")
print("entries", len(entries), "counted", len(counted), "round1", dict(c1), "round2", dict(c2), "dups", dups)
