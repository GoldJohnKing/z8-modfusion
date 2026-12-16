# 审计证据目录说明

目标提交：bb910332ce3c1de07455ee95c7489e95f5c188aa
整理时间：2026-12-16

本目录是各审计组报告引用的原始证据：提交清单、写入表、地址登记表、反汇编输出、差分仿真输出、
对抗实验日志、变异矩阵、文档事实核对表、许可对照表。各组报告在上一级目录，文件名以 audit- 开头。

## 命名

| 后缀 | 来源 |
|---|---|
| 无后缀或 .main | 主审计组（commits.tsv、files-numstat.tsv、BRIEFING.md 等） |
| .a1、.a2 | A1 组（自有跳板）、A2 组（spaf 叠加层） |
| .b | B 组（补丁整合与内存布局） |
| .c | C 组（上游 FENESTRA r17 到 r32） |
| .d | D 组（模型系统） |
| .e | E 组（构建与发布） |
| .f | F 组（GUI 与配套工具） |
| .g | G 组（测试系统） |
| .h | H 组（文档、注释、界面文案） |
| .i | I 组（许可证与供应链） |

## 地址登记表

registry.<组>.tsv 是各组的固件地址登记表，列固定为 owner、va、file_off、kind、orig_bytes、new_bytes、
purpose、depends_on、conflicts、verified_by、source_ref。writetable.b.tsv 是 B 组从字节独立推导的写入总表。

## 原厂内容的处理

仓库原则是不携带原厂固件内容。整理时用 redact_stock_hex.py 把本目录里所有与原厂 MAIN 匹配的、
16 字节以上的十六进制片段替换成 <stock-bytes-omitted len=字节数 sha256=哈希前 16 位> 这样的标注。
全 0 或全 FF 的单一重复字节片段没有专有内容，保留原样。替换后复查，残留的匹配片段为 0。
需要核对某一段原厂字节时，按标注里的长度和哈希在原厂 MAIN（SHA-256 2b43a31c…）里重新定位。

## 主审计组的工具

main-tools/ 下是主审计组自己写的脚本：vdis.py（capstone 反汇编）、xref.py（直接分支和数据字面量的交叉引用，
已两次修正，见 audit-verification.md 第 15、16 节）、adrp.py（ADRP 加 ADD 或 LDR 的引用扫描）、
stock_leak.py（补丁数据记录里的原厂子串扫描）、cmp_packages.py（升级包逐模块比较）、
finalize.py（合并 A 组报告并生成问题清单）。这些脚本在仓库根目录用 uv run python 运行，依赖 build/ 下的固件产物。

## 没有放进本目录的产物

各组的大型实验沙箱在 worktree 的 build/audit-exp-*/ 和 build/audit-mutants/ 下（固件副本、用例目录、变异体），
占用约 20 GB，不入库。日志和结果已经摘录到本目录。

## 第二轮文件

第二轮（bb910332 到 47ae8cc）的证据文件后缀是 .f2（GUI）、.h2（文档与记录）、.e2（构建发布）。脱敏规则与第一轮相同，整理时用同一个脚本再跑了一遍。
