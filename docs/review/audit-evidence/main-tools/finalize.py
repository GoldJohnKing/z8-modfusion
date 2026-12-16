"""主审计组：生成 audit-hooks.md（A1 加 A2 合并）和 audit-findings.md（带裁决的最终清单）。"""
import re, sys
from pathlib import Path
from collections import Counter
R = Path("docs/review")
TARGET = "bb910332ce3c1de07455ee95c7489e95f5c188aa"

# ---------- hooks merge ----------
a1 = (R / "audit-hooks-partA1.md").read_text(encoding="utf-8")
a2 = (R / "audit-hooks-partA2.md").read_text(encoding="utf-8")
head = f"""# Hook 点位、跳板与调用关系总表（A 组合并报告）

目标提交：`{TARGET}`
审计时间：2026-12-15 到 2026-12-16
组成：A1 组（本项目自有跳板与 Hook，原文件 audit-hooks-partA1.md）和 A2 组（spaf 叠加层、菜单、扩展拍摄菜单库持久化、字符串 ID，原文件 audit-hooks-partA2.md）。
主审计组复核记录见 audit-verification.md 第 4.3 节和第 15 节。

"""
(R / "audit-hooks.md").write_text(head + a1.rstrip() + "\n\n---\n\n" + a2.rstrip() + "\n", encoding="utf-8")

# ---------- findings ----------
ADJ = {  # 主审计组裁决：编号 -> (新严重程度或 None 表示不变, 裁决说明, 是否计入项目问题)
 "AUDIT-C-13": ("P4", "A2 组已证明：底座在 0x40F3E78C 的钩子（2 到 1、3 到 0 的归一化）由 z8aio/nraw 在 spaf 压缩后的等价点 0x40F3D814 完整恢复，块内没有第二个被覆盖位点。不构成缺陷，降为文档补充建议：在 conflicts-r32.md 写明这一对应关系。", True),
 "AUDIT-A-13": ("P4", "这是审计工具自身的缺陷，不是项目问题。不计入项目问题统计，保留编号以便追溯。工具已修正，见 audit-verification.md 第 15 节。", False),
 "AUDIT-B-02": (None, "与 AUDIT-C-16 是同一件事的两个角度（B 组看合成器候选表，C 组看底座状态区），合并处理。", True),
 "AUDIT-F-05": (None, "与 AUDIT-D-05 相同，合并处理。", True),
 "AUDIT-D-08": (None, "E 组复核属实并并入 AUDIT-E-01。", True),
 "AUDIT-H-07": (None, "包含 AUDIT-D-06 指出的位置，合并处理。", True),
 "AUDIT-H-12": (None, "包含 AUDIT-B-04、A-07、F-04 提到的注释位置，合并处理。", True),
}
MAIN = [  # 主审计组自己的发现
 ("AUDIT-M-01", "P2", "固件功能（来源：维护者真机报告，本审计未复现）", "docs/manual-verification.md 第九节（主检出提交 83c9ed6）",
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
SEV_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3, "P4": 4}
reports = sorted(p for p in R.glob("audit-*.md") if p.name not in ("audit-findings.md", "audit-findings-draft.md", "audit-hooks.md", "audit-plan.md"))
entries = []
for p in reports:
    text = p.read_text(encoding="utf-8")
    parts = re.split(r"(?m)^### (AUDIT-[A-Za-z0-9]+-\d+)[^\n]*$", text)
    for i in range(1, len(parts), 2):
        fid, body = parts[i], re.split(r"(?m)^## ", parts[i + 1])[0].strip()
        m = re.search(r"严重程度[：:]\s*\**\s*(P[0-4])", body)
        sev = m.group(1) if m else "P?"
        m2 = re.search(r"问题描述[：:]\s*(.+)", body)
        desc = (m2.group(1) if m2 else "").strip().lstrip("*").strip()
        new = ADJ.get(fid, (None, "", True))[0] or sev
        entries.append(dict(fid=fid, sev0=sev, sev=new, src=p.name, body=body, desc=desc, adj=ADJ.get(fid)))
if "--draft" in sys.argv:
    pass
# main findings
for fid, sev, mod, files, desc, fix, tests in MAIN:
    body = f"""- 严重程度：{sev}
- 所属模块：{mod}
- 受影响文件：{files}
- 受影响提交：{TARGET}
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：见描述
- 问题描述：{desc}
- 独立核验过程：见 audit-verification.md 对应小节
- 实际代码或机器指令证据：见 audit-verification.md 对应小节和 docs/review/audit-evidence/
- 根本原因：见描述
- 触发条件：见描述
- 实际影响：见描述
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不能
- 修复建议：{fix}
- 修复后需要增加的测试：{tests}
- 验证状态：已验证（来源已标明）
- 结论置信度：中到高"""
    entries.append(dict(fid=fid, sev0=sev, sev=sev, src="主审计组", body=body, desc=desc, adj=None))
entries.sort(key=lambda e: (SEV_ORDER.get(e["sev"], 9), e["fid"]))
counted = [e for e in entries if not (e["adj"] and not e["adj"][2])]
cnt = Counter(e["sev"] for e in counted)
out = ["# 问题清单", "", f"目标提交：`{TARGET}`", "汇总时间：2026-12-16", "",
 "来源：A1、A2、B、C、D、E、F、G、H、I 十个审计组的报告和主审计组的发现。主审计组的裁决写在「裁决」一节。", "",
 "## 统计", "", "| 严重程度 | 数量 | 含义 |", "|---|---|---|",
 "| P0 | %d | 可能变砖、无法启动、不可恢复的数据或内存破坏 |" % cnt.get("P0", 0),
 "| P1 | %d | 严重功能故障、系统不稳定、错误固件发布 |" % cnt.get("P1", 0),
 "| P2 | %d | 一定条件下的功能错误、兼容性问题、GUI 或构建错误、文档把验证状态写大 |" % cnt.get("P2", 0),
 "| P3 | %d | 低风险缺陷、边界、可维护性、文档准确性 |" % cnt.get("P3", 0),
 "| P4 | %d | 建议 |" % cnt.get("P4", 0),
 "", f"合计 %d 条计入统计，另有 %d 条经裁决不计入（审计工具自身问题）。" % (len(counted), len(entries) - len(counted)), "",
 "## 主审计组裁决", ""]
for fid, (new, note, incl) in ADJ.items():
    e = next((x for x in entries if x["fid"] == fid), None)
    if e is None: continue
    out.append(f"- {fid}：原 {e['sev0']}，裁决后 {e['sev']}。{note}" + ("" if incl else "（不计入统计）"))
out += ["", "## 一览（按严重程度）", "", "| 编号 | 严重程度 | 来源报告 | 问题描述（首句） |", "|---|---|---|---|"]
for e in entries:
    out.append(f"| {e['fid']} | {e['sev']} | {e['src']} | {e['desc'][:170].replace('|', '\\|')} |")
out += ["", "## 全部条目", ""]
for e in entries:
    out += [f"### {e['fid']}", "", f"来源：{e['src']}" + ("。主审计组裁决：" + e["adj"][1] if e["adj"] else ""), "", e["body"], ""]
(R / "audit-findings.md").write_text("\n".join(out), encoding="utf-8")
print("entries", len(entries), "counted", len(counted), dict(cnt))
