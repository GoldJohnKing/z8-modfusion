
#!/usr/bin/env python3
"""H 组：生成事实核对全表 docs/review/audit-evidence/doc-facts.h.tsv"""
import csv, re
from pathlib import Path
from collections import Counter
ROOT = Path(__file__).resolve().parents[2]
rows = list(csv.DictReader(open(ROOT / "build/audit-exp-h/facts_v2.tsv", encoding="utf-8"), delimiter="\t"))
HIST = ("docs/review/2026-", "docs/superpowers/")
def historical(doc):
    return doc.startswith(HIST)
out = []
def V(doc, line, cat, tok, ctx, verdict, basis, correct):
    out.append([doc, line, cat, tok, ctx[:200], verdict, basis[:160], correct[:160]])
manual_override = {
    ("BASELINE.md", "23", "0d388fde…"): ("一致", "本组 sha256sum z8-qemu/.local/build/qemu-system-aarch64", "0d388fde88cd6a86…"),
    ("docs/superpowers/specs/2026-12-11-pcnnp-models-design.md", "49", "d2ffff17"): ("一致", "原厂/底座/合成 0x410129D0 四字节", "d2ffff17（三份镜像相同）"),
    ("docs/superpowers/specs/2026-12-15-fenestra-z8-V71.7-r32-integration-design.md", "277", "d2ffff17"): ("一致", "原厂/底座/合成 0x410129D0 四字节", "d2ffff17"),
    ("docs/superpowers/specs/2026-12-15-fenestra-z8-V71.7-r32-integration-design.md", "397", "d2ffff17"): ("一致", "原厂/底座/合成 0x410129D0 四字节", "d2ffff17"),
    ("docs/superpowers/specs/2026-12-15-fenestra-z8-V71.7-r32-integration-design.md", "454", "d2ffff17"): ("一致", "原厂/底座/合成 0x410129D0 四字节", "d2ffff17"),
    ("docs/analysis/chain-0x4032e130.md", "15", "d2958909"): ("一致", "原厂 0x4032E130 指令字（字值记法）", "d2958909 = movz x9,#0xac48"),
    ("docs/analysis/chain-0x4032e130.md", "24", "d299ab88"): ("一致", "原厂 0x4032E134 指令字（字值记法）", "d299ab88"),
    ("docs/superpowers/plans/2026-12-08-z8-aio-integration.md", "78", "0d388fde"): ("一致", "本组计算 qemu 二进制哈希", "0d388fde88cd6a86…"),
    ("BASELINE.md", "193", "3674d014…"): ("无法核对", "", "04.06.p0 首版的包哈希，工作区没有该产物；E 组只有 0xBD0FEC37 版本"),
    ("docs/plan-device-stages.md", "199", "53cd67e5…"): ("无法核对", "", "r31 时期合并补丁的哈希，工作区没有该产物"),
    ("docs/release-assets.md", "57", "53cd67e5…"): ("无法核对", "", "r31 时期合并补丁的哈希，工作区没有该产物"),
    ("docs/manual-verification.md", "276", "d6b15cf"): ("无法核对", "git cat-file 能找到该对象，但不在任何分支的历史里", "rebase 前的分支提交，不可达"),
    ("docs/plan-device-stages.md", "38", "27,588字节"): ("一致", "上游 src_fix37_filmsim_hooks.md：ZF_GRAIN.BIN 27,588 B", "27,588"),
    ("docs/manual-verification.md", "19", "非空"): None,
}
for r in rows:
    doc, line, cat, tok, ctx, verdict, matched, note = r["doc"], r["line"], r["category"], r["token"], r["context"], r["verdict"], r["matched"], r["note"]
    key = (doc, line, tok)
    if key in manual_override and manual_override[key]:
        v, basis, corr = manual_override[key]
        V(doc, line, cat, tok, ctx, v, basis, corr); continue
    if cat == "commit":
        V(doc, line, "commit", tok, ctx, "一致", "git 提交存在于 " + matched, ""); continue
    if cat == "buildid":
        V(doc, line, "Build ID", tok, ctx, "一致（Build ID 存在）", matched, "存在不等于归属正确，归属见报告语义核对"); continue
    if cat == "hash":
        if verdict == "一致":
            V(doc, line, "哈希", tok, ctx, "一致", matched, note)
        elif doc.startswith("docs/analysis/conflicts-r"):
            V(doc, line, "字节值", tok, ctx, "无法核对", "", "层中间值（换窗前坐标或被跳过的写入），最终镜像里不存在")
        elif doc.endswith("gui-exe-build.md"):
            V(doc, line, "哈希", tok, ctx, "无法核对", "", "Windows EXE 历史产物，工作区没有该文件")
        elif historical(doc) or doc.startswith("docs/analysis/"):
            V(doc, line, "哈希", tok, ctx, "无法核对", "", "历史版本或中间产物的值，工作区没有对应文件")
        else:
            V(doc, line, "哈希", tok, ctx, "不一致", "", note)
        continue
    if cat == "bytes":
        V(doc, line, "字节值", tok, ctx, "一致", matched, note); continue
    if cat == "fileoff":
        if verdict == "一致":
            V(doc, line, "文件偏移", tok, ctx, "一致", "同行虚拟地址减 0x40160000", "")
        elif verdict == "不一致":
            V(doc, line, "文件偏移", tok, ctx, "不一致", "同行虚拟地址 0x40f3e780 减 0x40160000 等于 0xdde780", "0xdde780（或虚拟地址应为 0x40F3E75C）")
        else:
            V(doc, line, "常量", tok, ctx, "无法核对", "", "区间终点、DS 编号或常量低位，不是虚拟地址，本组不逐项核对")
        continue
    if cat == "ramaddr":
        V(doc, line, "RAM 地址", tok, ctx, "无法核对", "", "RAM 地址，本组没有做运行时核对"); continue
    if cat == "addr":
        if verdict == "已登记":
            V(doc, line, "地址", tok, ctx, "一致（地址已登记）", matched, "写入登记表、合成报告、规则表或审计报告核过的地址")
        elif verdict == "已核对":
            V(doc, line, "地址", tok, ctx, "一致", note, "")
        elif verdict == "部分核对":
            V(doc, line, "地址", tok, ctx, "部分核对", note, "地址在镜像内非零，但找不到分支或字面量引用（多为数据表项）")
        else:
            V(doc, line, "地址", tok, ctx, "无法核对", note, "镜像里为零的数据区，运行时填充")
        continue
    if cat == "size":
        if verdict in ("已登记", "一致"):
            V(doc, line, "字节数", tok, ctx, "一致", matched, "")
        else:
            n = int(re.sub(r"[^\d]", "", tok.split("B")[0].split("字")[0]) or "0")
            if n == 48568 or tok.startswith("48,568"):
                V(doc, line, "字节数", tok, ctx, "一致", "99099685 - 99051117", "48568")
            elif n == 27588:
                V(doc, line, "字节数", tok, ctx, "一致", "上游 src_fix37_filmsim_hooks.md", "27,588")
            else:
                V(doc, line, "字节数", tok, ctx, "无法核对", "", "不在 manifest、组合表、合成报告或磁盘文件里，需逐项人工核对")
        continue
    V(doc, line, cat, tok, ctx, verdict, matched, note)

# ---- 人工语义核对行 ----
M = []
def m(doc, line, stmt, verdict, basis, correct):
    M.append([doc, line, "语义核对", stmt, "", verdict, basis, correct])
m("README.md", 7, "当前默认推荐组合 Build ID 0xF9CAEA98", "一致", "release-manifest.json build_id", "")
m("README.md", 118, "英文摘要：0x35236C7C 的真机验证包含两类自动模式模型", "不一致", "E 组 build-id-table.e.tsv：0x35236C7C 的模型键 qdata_ani:stock|qdata_veh:stock；QData 于 2026-12-15 加入", "0x35236C7C 不含自动模式模型；中文第 7 行写法正确")
m("README.md", 7, "最近一次真机验证 0x35236C7C 覆盖五类主体识别模型", "部分核对", "E 组：该版本鸟类模型是 744:v3_cal，本版默认 744:v4 在截止点前没有真机记录", "应写明该版本的鸟类模型与本版默认不同")
m("README.md", 29, "e58a94fc… 是 2026-12-15 的 r31 底座构建", "一致", "BASELINE.md 第 117 行 0x3F36A3C0 升级包", "")
m("README.md", 29, "71d5a6f1… 是纯 r32 底座构建", "不一致", "0x81EF5A99 含四个叠加层与五类主体识别模型（BASELINE 第 93 到 94 行）；纯 r32 底座是 05.01.p0 / Z_8_0417.bin", "应叫「加入自动模式模型之前的 r32 底座版本 0x81EF5A99」")
m("README.md", 35, "诊断页显示 C 4.17 Pure EL1 +USB 是本版", "不一致", "0x81EF5A99 与 0xF9CAEA98 都是 r32 底座，都显示 C 4.17；上游固定文字", "只能分辨 r32 与 r31，分辨不了两个 r32 版本；要用升级包 SHA-256 前缀 1abff5b6")
m("README.md", 29, "从 Releases 下载 z8-modfusion-gui-v1.1.0-win64.exe 得到本版", "不一致", "release-assets.md 第 22 行 exe 大小与哈希「待填入」；manual-verification.md 第 179 行 Windows 程序重建「待做」", "截止点没有内嵌本版补丁的 exe；README 应说明程序待发布")
m("README.md", 72, "十个固定版本的子模块", "一致", ".gitmodules 10 个子模块", "")
m("README.md", 78, "15 个修改版模型、1920 组合、默认组合键、升级包前缀 1abff5b6", "一致", "manifest、model-combinations.json（1920 项）、build/gui-data/models 15 个文件", "")
m("README.md", 43, "FFmpeg 9.0.2；48 kHz、立体声、16-bit PCM；2 ms 淡入淡出；-0.3 dBFS", "一致", "build/ffmpeg-slim/manifest.json；shutter_sound.py 第 1346 到 1352 行标签", "")
m("README.md", 50, "默认全开已在真机验证", "一致", "manual-verification.md 第 208、213 行（0x35236C7C，2026-12-14）", "只对 r31 底座的 0x35236C7C 成立")
m("README.md", 65, "同样长度的变长包已在真机验证（2026-12-13 与 2026-12-14）", "一致", "plan-device-stages.md 第 192、213 行；audit-verification.md 4.2 节封装比对", "只对 r31 底座构建成立")
m("README.md", 54, "鸟类默认 PCNNP744_V4，车辆默认 PCNNP750_CAL，自动模式默认 V2", "一致", "model-combinations.json default_combination", "")
m("BASELINE.md", 11, "新冻结的默认推荐组合 Build ID 是 0x81EF5A99", "不一致", "release-manifest.json build_id 0xF9CAEA98；同文件第 72 到 83 行", "0xF9CAEA98")
m("BASELINE.md", 22, "权重字节随预编译补丁携带", "不一致", "manifest patch.role「不含 7 类对焦优化模型」；release-assets.md 第 88 行", "权重作为独立文件随套件和 GUI 数据目录分发")
m("BASELINE.md", 89, "GUI v1.1.0 与套件 1.2.0 的版本号也不变", "一致", "src/z8aio/release.py TOOL_VERSION、scripts/build_release_kit.py TOOL_VERSION 都是 1.2.0", "但 release-assets.md 与用户指南写 kit-v1.1.0")
m("BASELINE.md", 89, "四个跳板落在换窗窗口内", "不一致", "r32 设计第 376 行、audit-memory-map.md 第 8 节：五个跳板区段 0x40A35000/36000/37000/38000/38200；compose.py assert_shim_window 循环含 cwburst", "五个跳板")
m("BASELINE.md", 144, "前一冻结 0x97FB20DB「已真机验证」", "无法核对", "该节正文（第 155 到 159 行）记录的是 0x1F84ADA1 与 0x35236C7C 的验证；正文写「本版在 0x97FB20DB 之上合入」是自指；E 组没有找到 0x97FB20DB 的产物", "标题与正文不对应，0x97FB20DB 本身的真机验证记录缺失")
m("BASELINE.md", 74, "QData Animal 0x1CAF7E0（1,083,248 B）、Vehicle 0x1BB0E30（1,042,864 B）", "一致", "build/aio/report.json qdata 段", "偏移依据见 AUDIT-D-09")
m("BASELINE.md", 78, "基础 MAIN 6a49ac51… 81,856,277 B", "一致", "manifest base_main；E 组表 W:build/verify-0xF9CAEA98/aio-base/main.main", "")
m("BASELINE.md", 80, "升级包 1abff5b6… 99,099,685 B", "一致", "本组 sha256sum build/aio/Z_8_AIO_0501p1.bin", "")
m("BASELINE.md", 81, "补丁 f17853cd… 1,951,745 B", "一致", "本组 sha256sum build/aio/Z_8_AIO_0501p1.patch", "")
m("BASELINE.md", 82, "组合表 69f42cb3… 647,495 B", "一致", "本组 sha256sum model-combinations.json", "")
m("BASELINE.md", 46, "r32 底座 MAIN 4fea9a02…；升级包 a14cd17b…；Build ID 0xB5D0BEF5", "一致", "audit-verification.md 第 2 节；本组未重算 82 MB 以外的值", "")
m("BASELINE.md", 70, "msyh.ttc 19,704,352 B d79c55e6…", "一致", "本组 sha256sum /mnt/c/Windows/Fonts/msyh.ttc", "")
m("docs/release-user-guide.md", 5, "Build ID 0xF9CAEA98，最近真机验证 0x35236C7C", "一致", "manifest；E 组表", "")
m("docs/release-user-guide.md", 18, "纯 r32 底座构建生成 71d5a6f1…", "不一致", "同 README 第 29 行", "加入自动模式模型之前的 r32 版本 0x81EF5A99")
m("docs/release-user-guide.md", 28, "Nikon 官方下载中心主推 C 3.12，C 3.11 官方页面已经下线", "一致", "2026-12-16 联网检索：NikonFirmwarePatch issue #11 记录 C 3.11 页面 404，Nikon 下载中心当前为 3.12", "")
m("docs/release-user-guide.md", 34, "原厂包 d67413c2… 99,051,117 字节", "一致", "本组 sha256sum z8-qemu/.local/firmware/Z_8_0311.bin", "")
m("docs/release-user-guide.md", 131, "65 阶后期 LUT 压缩包", "一致", "unzip -l：RWG_Log3G10_F_v1_65.cube", "")
m("docs/release-user-guide.md", 138, "窗口启动时会自动创建 CUSTOM_SOUND 文件夹", "一致", "shutter_sound.py 第 1226 行 __init__ 里 mkdir", "")
m("docs/release-user-guide.md", 151, "最多整段载入 30 分钟", "一致", "shutter_audio.py MAX_DECODED_SECONDS = 30 * 60", "")
m("docs/release-user-guide.md", 152, "鸟类和车辆主体识别模型采用阈值校准版本", "不一致", "默认组合 744:v4；feature-catalog.md 第 73 行；model_catalog.py 第 372 行", "鸟类默认 PCNNP744_V4（姿态均衡），车辆默认 PCNNP750_CAL（AUDIT-D-06）")
m("docs/release-user-guide.md", 167, "r31 底座的 05.01.p1 Build ID 0x3F36A3C0，前缀 e58a94fc…", "一致", "BASELINE.md 第 117、120 行", "")
m("docs/release-user-guide.md", 200, "z8-modfusion-kit-v1.1.0.zip", "不一致", "release.py TOOL_VERSION = 1.2.0；BASELINE.md 第 89 行", "套件工具版本 1.2.0")
m("docs/release-user-guide.md", 207, "套件目录树只列 scripts、src/z8aio、refs/z8-card-wav、manifest、inputs", "不一致", "release.py KIT_SRC_MODULES 8 个模块；_build_kit_inner 复制 15 个模型与 model-combinations.json；audit-build.md 第 6 节 42 个文件", "目录树缺模型文件、组合表、README.txt、LICENSE、docs/")
m("docs/release-user-guide.md", 245, "自定义模型组合时可查阅 model-combinations.json 中对应组合的预期值", "不一致", "AUDIT-E-09：命令行 build 没有模型选择参数", "命令行只生成默认组合")
m("docs/release-user-guide.md", 267, "退出码 1 表示校验或写盘失败", "不一致", "AUDIT-E-09：报告写不出时返回 2", "见 AUDIT-E-09")
m("docs/release-user-guide.md", 103, "SAFE.FLAG 放一个文件即生效", "一致", "上游 ext_cfg.c 第 1178 行 file_exists_raw，只判断存在", "")
m("docs/feature-catalog.md", 7, "r32 首版 0x81EF5A99 已过 z8-qemu 自动化冒烟；当前 0xF9CAEA98 待做", "一致", "manual-verification.md 第五节、第六节；manifest device_verified=false", "")
m("docs/feature-catalog.md", 7, "子模块 c027a6b，tag v71.7-r32", "一致", "git submodule status", "")
m("docs/feature-catalog.md", 13, "RAW 预览应用在胶片模拟子菜单第 8 行，三档", "一致", "plan-device-stages.md 第 131 行；manual-verification.md 第 104 行", "")
m("docs/feature-catalog.md", 59, "WAV 48 kHz、双声道、16-bit PCM，不超过 1.5 秒", "一致", "help_window.py 第 340 行；shutter_sound.py 标签", "")
m("docs/release-assets.md", 9, "z8-modfusion-kit-v1.1.0.zip", "不一致", "TOOL_VERSION = 1.2.0", "kit-v1.2.0")
m("docs/release-assets.md", 37, "套件自带 src/z8aio/{__init__,identity,envelope,release}.py", "不一致", "KIT_SRC_MODULES 有 8 个模块（加 writeset、pcnnp、qdata、models）", "8 个模块")
m("docs/release-assets.md", 40, "数据目录白名单 43 个文件；十六份许可", "一致", "audit-verification.md 第 10 节 43 个文件；build/gui-data/licenses 16 个文件", "")
m("docs/release-assets.md", 90, "FFmpeg 9.0.2 源码 SHA-256 8c385028…", "一致", "build/ffmpeg-slim/manifest.json", "")
m("docs/release-assets.md", 96, "F-LUT 包 1,586,899 字节 a88ecb13…", "一致", "本组 sha256sum build/inputs/lut/NikonFirmwarePatch-v0.5.1-F-LUT.zip", "")
m("docs/release-assets.md", 174, "生成预编译补丁本机约 40 秒", "不一致", "audit-verification.md 第 2 节：build_release_patch.py（含 1920 组合）5 分 47 秒", "脚本现在还算 1920 种组合，约 6 分钟")
m("docs/release-assets.md", 22, "exe 大小与哈希待重建后填入", "一致（如实写待办）", "", "与 README 第 29 行「下载即得本版」矛盾")
m("docs/release-assets.md", 14, "本版还没有做 z8-qemu 冒烟与真机验证", "一致", "manifest device_verified=false", "")
m("docs/plan-device-stages.md", 3, "被测产物 Build ID 0x81EF5A99，SHA-256 71d5a6f1…", "不一致", "manifest 0xF9CAEA98 / 1abff5b6…", "当前冻结是 0xF9CAEA98")
m("docs/plan-device-stages.md", 23, "待刷整合包 71d5a6f1…（0x81EF5A99）", "不一致", "同上", "按此表核对哈希会通过并刷入旧版")
m("docs/plan-device-stages.md", 84, "鸟类（PCNNP744_V3_CAL）", "不一致", "默认 744:v4", "PCNNP744_V4")
m("docs/plan-device-stages.md", 38, "ZF_GRAIN.BIN 27,588 字节", "一致", "上游 src_fix37_filmsim_hooks.md", "")
m("docs/plan-device-stages.md", 31, "第一回退包 Z_8_0501p0.bin ed60dfe4… Build ID 0xC584B79F；main 1ec329ce…", "一致", "E 组表 M:archive-0x81EF5A99/fallback-0501p0", "")
m("docs/plan-device-stages.md", 180, "D1 到 D8 每阶段注明 Build ID 0x81EF5A99", "不一致", "当前冻结 0xF9CAEA98", "0xF9CAEA98")
m("docs/manual-verification.md", 5, "当前冻结的 Build ID 是 0x81EF5A99", "不一致", "manifest 0xF9CAEA98；README 第 7 行", "0xF9CAEA98")
m("docs/manual-verification.md", 19, "放置非空文件 SAFE.FLAG", "不一致", "上游 ext_cfg.c 第 1178 行 file_exists_raw 只判断存在", "空文件也生效")
m("docs/manual-verification.md", 42, "WarmFilm.cube 19,768 B", "无法核对", "模板卡 v5-lut-r31.raw 存在，本组没有解析 exFAT 镜像", "")
m("docs/manual-verification.md", 43, "test_shutter.wav 48,044 B", "无法核对", "同上", "")
m("docs/manual-verification.md", 215, "第六节「本版自动化结果」的 Build ID 是 0x81EF5A99", "不一致", "标题写「本版」，被测对象是旧冻结；README 说本版没有做 z8-qemu 冒烟", "应标明是上一冻结 0x81EF5A99 的结果")
m("docs/manual-verification.md", 317, "组合表 pcnnp-combinations.json 37,389 字节 ab53e295…（列为当前产物）", "不一致", "仓库里只有 model-combinations.json；BASELINE 第 82 行", "model-combinations.json 647,495 字节")
m("docs/manual-verification.md", 28, "V2 六个链位点 0x4032DB6C、0x4032E130、0x44F6D0F8、0x40A32040、0x40A35000、0x401EC618", "一致", "audit-hooks-partA1.md 4.5 节；audit-verification.md 第 7 节 execution_probe 通过", "")
m("docs/manual-verification.md", 274, "快速测试 398 通过、1 跳过、62 项慢速未选（0x81EF5A99 时期）", "无法核对", "本审计在目标提交的结果是 359 通过（非慢速、不含 GUI），见 audit-verification.md；数字因测试集变化不可比", "")
m("docs/manual-verification.md", 276, "全量 491 通过、3 跳过", "无法核对", "同上；本审计合计 747 通过、1 跳过（含 GUI 与慢速）", "")
m("docs/analysis/gui-exe-build.md", 4, "本次构建 Build ID 0x3F36A3C0（r31 底座）", "过时", "当前冻结 0xF9CAEA98；release-assets.md 第 22 行说现有构建都内嵌旧补丁", "标题仍叫「本次构建」")
m("docs/analysis/3137-touchpoints.md", 4, "历史归档说明：当前 V71.7-r31 底座", "过时", "当前底座 r32（base.py、BASELINE.md）", "V71.7-r32")
m("docs/analysis/menus-r17.md", 3, "历史归档说明：当前 V71.7-r31 底座", "过时", "同上", "V71.7-r32")
m("docs/analysis/chain-0x4032e130.md", 5, "历史归档说明：当前 V71.7-r31 底座的三方链（0x401EC470）", "过时", "同文件第 3 行已写 r32 的 0x401EC618，两行互相矛盾", "删去 r31 一行")
m("docs/analysis/nfp-parity-r32.md", 7, "底座内嵌的就是 NFP v0.5.1，不是另一个版本", "不一致", "AUDIT-C-10：底座先铺 rc.2 四组补丁再覆盖 v0.5.1，45879 字节被改回；最终镜像同时含两代改动", "应写明两代共存")
m("docs/analysis/conflicts-r32.md", 195, "他方 diff[0xdde75c..0xdde812) 与虚拟地址 0x40f3e780", "不一致", "0x40f3e780 - 0x40160000 = 0xdde780", "0xdde780；r17、r31 两份同")
m("docs/analysis/cardwav-burst.md", 15, "三个包装 0x40E312D8/0x40E31494/0x40E314D0，返回 0x40E31308/0x40E314A8/0x40E31514", "一致", "原厂 xref：bl 0x40E3133C 位于 0x40E31304、0x40E314A4、0x40E31510", "")
m("docs/analysis/cardwav-burst.md", 122, "五处补丁字 + 三段跳板共 8 条写入", "一致", "audit-memory-map.md 第 7 节 cwburst applied 8", "")
m("docs/analysis/extbank-persistence.md", 17, "carrier 把条目 197 的 storage 改指 0xA02A60670、模板改指 0x44ECB670", "一致", "audit-hooks-partA2.md 7.2 节", "")
m("docs/analysis/extbank-persistence.md", 3, "对象 0x97FB20DB 及更早的 r31 底座线", "无法核对", "E 组没有 0x97FB20DB 的产物", "")
m("docs/analysis/pcnnp-r17.md", 12, "700 记录 VA 0x42030000；区间表 0x4B1E258、ID 表 0x4B1E330", "一致", "report.json record_offset 0x1ed0000 + 0x40160000；pcnnp.py 第 11 行", "")
m("docs/analysis/pcnnp-r17.md", 68, "700 差异 790811、740 差异 768759", "一致", "report.json pcnnp 段 diff_bytes", "744 的 1140394 是 V3_CAL 的值，当前 V4 为 1140663")
m("docs/analysis/smoke-r17.md", 9, "变长 MAIN 81,856,277 B", "一致", "manifest", "")
m("docs/analysis/hif-filmsim-and-auto-review.md", 3, "分析对象是 r17 底座 9be010ef… 与 05.00.p1 9df464f8…", "一致（历史）", "E 组表；BASELINE 第 165 行", "README 把它当作 r31 结论的出处")
m("docs/analysis/freeze-r17.md", 39, "04.06.p0 MAIN 727d82e8…；包 c38e4127…；Build ID 0xBD0FEC37", "一致", "E 组表 M:aio-p0-backup-20261211", "")
m("docs/analysis/lut-page-frame.md", 4, "被测 r17 底座 9be010ef…", "一致（历史）", "E 组表 M:base-r17/main.main", "")
m("src/z8aio/chain.py", 1, "r32 底座钩字 b 0x401EC618；落空 0x401FDD80 回 0x4032E134；区间 0x1F40..0x1F4A、0x1F50..0x1F6F", "一致", "audit-hooks-partA1.md 4.5 节", "")
m("src/z8aio/cwburst.py", 8, "三个包装、分派器 0x40F9CE60、掩码 0x2222040 于 0x40F9CEAC、序列收尾 0x40F9D06C 的两个调用者", "一致", "audit-hooks-partA1.md 4.2 节；本组 xref 0x40F801F4→0x40F9D00C", "")
m("src/z8aio/cwburst.py", 26, "两处 cmp x8,#6 换跳板即完成修复", "部分核对", "AUDIT-A-03：预算路径（DS 0x00002126 等于 6）仍只接受 kind 0", "说明里应写预算路径未覆盖")
m("src/z8aio/liveguard.py", 13, "wanted() 0x4019FB10 的 7 项条件；分派钩 0x40E30E3C；返回 0 出口 0x44F6C654", "一致", "audit-hooks-partA1.md 4.3 节", "")
m("src/z8aio/nraw.py", 16, "跳板为底座 0x40951510..+0x24 的 10 条指令", "一致（记法不一）", "10 条指令是 0x28 字节；同文件第 39 行写 +0x28", "统一写成 +0x28")
m("src/z8aio/spaf_defaults.py", 5, "掩码在 DS 组 0x0A 条目 0 银行 1 存储 [0xA03D49D04, 0xA03D49D24)；三处钩位与基址装载", "一致", "audit-hooks-partA1.md 4.1 节、A2 7.1 节", "")
m("src/z8aio/spaf_defaults.py", 22, "用户手动全关的状态不会被重新打开", "部分核对", "AUDIT-A-01：只对已带 ZAF2 标记的版本成立；从无标记的旧版本升级且全关时会重新全开", "说明里应写这一条件")
m("src/z8aio/identity.py", 23, "对账表 R4：上游 spaf 04.47.l1 / card-wav 04.23.w0 全部跳过", "不一致", "AUDIT-B-04(a)：card-wav 3 个身份字节判为幂等并执行了写入", "写「跳过或幂等」")
m("src/z8aio/identity.py", 6, "Build ID 公式；对 r32 底座重算得 0xB5D0BEF5；五处终写地址", "一致", "audit-hooks-partA1.md 4.6 节", "漏记第三处版本串（AUDIT-A-07）")
m("src/z8aio/extbank.py", 6, "条目 197 位于 0x4400B838；存储 0xA03D481C8；序列化表 0x44DC2E68 起 218 条", "一致", "A2 7.1 节；本组读 0x44DC2E68 与 0x44DC3150/3160 的记录", "")
m("src/z8aio/extbank.py", 26, "保存桩 arena+0x3E0，acquire 0x41014524 换成 mov x0, xzr", "一致", "A2 7.3 节；report.json extbank.toggle_stub_neutralized 0x40a33424", "")
m("src/z8aio/menus.py", 7, "32 个钩子均为直通桩", "不一致", "A2 8.1 节：19 个字体桩与 1 个行度量桩是替代实现，菜单页桩是原厂函数拷贝加空指针检查；纯跳板只有 12 个", "写明只有 12 个是纯跳板")
m("src/z8aio/menus.py", 10, "32 处被剔除位点中 29 处原厂字节、3 处底座钩子", "一致", "A2 8.3 节、9d 节", "")
m("src/z8aio/pcnnp.py", 10, "9 个 IPU 模型各 64 字节 Z8M1 头 + 等长 body", "一致", "PCNNP700.BIN 1301036 = 64 + 1300972（report.json）", "")
m("src/z8aio/base.py", 24, "BASE_MAIN_SHA 4fea9a02…；包 a14cd17b…；Build ID 0xB5D0BEF5", "一致", "audit-verification.md 第 2 节", "")
m("src/z8aio/fixtures.py", 30, "模块表 off=0x8E0D4，MAIN 载荷起于 off+0x20", "一致", "本组：Z_8_0311.dec 在 0x8E0F4 起的 81807709 字节等于 stock_main.bi", "")
m("src/z8aio/smoke.py", 50, "控制块 0xA1171B090，112 字节", "一致", "上游 z8_nf_shared.h 第 10、115 行", "")
m("src/z8aio/audit/ramalias.py", 26, "INIT_DATA_OFF 0x4B13000、END 0x4DC0000、VA 0xA02808000", "一致", "audit-memory-map.md 第 3 节", "")
m("src/z8aio/audit/ramalias.py", 11, "四个跳板", "不一致", "五个跳板区段", "五个")
m("src/z8aio/compose.py", 33, "四个跳板（L12）", "不一致", "同上", "五个")
m("src/z8aio/compose.py", 426, "四个跳板的起点", "不一致", "assert_shim_window 循环有 nraw、liveguard、spaf_defaults、cwburst 加 chain 共五项", "五个")
m("src/z8aio/audit/pointers.py", 199, "0x44DC3150 起对 0xA03D49CE4、D04、D24 各记 0x20", "一致", "本组读原厂 0x44DC3150 与 0x44DC3160 两条 16 字节记录", "")
m("src/z8aio/release.py", 2137, "device_verified 为 true 时套件说明写「两类自动模式对象分类模型的检测效果也完成了真机验证」", "不一致", "plan-device-stages D4 阶段没有自动模式模型核对项；D 组 AUDIT-D-01 指出该字段原样沿用", "只写清单字段能支撑的范围")
m("src/z8aio/release.py", 40, "TOOL_VERSION = 1.2.0", "一致", "scripts/build_release_kit.py 同值", "与 release-assets.md、用户指南的 v1.1.0 不一致")
m("src/z8aio_gui/resources.py", 88, "主窗口和帮助窗口共用这一句（真机验证状态）", "不一致", "全仓没有调用 device_verified_status；AUDIT-F-04", "界面上不显示")
m("src/z8aio_gui/help_window.py", 5, "功能目录 6 组 34 项", "一致", "本组数 FEATURE_GROUPS：9+10+3+2+7+3", "")
m("src/z8aio_gui/model_catalog.py", 294, "QDATA_ANI_CAL「改善无目标画面误报」", "不一致", "同卡片第 297 行：纯净帧 95.8%，V1 为 97.0%，误报比 V1 多", "应写「检出更高，空画面误报比 V1 略多」")
m("src/z8aio_gui/companion_tools.py", 90, "65 阶后期 LUT 压缩包", "一致", "zip 内 RWG_Log3G10_F_v1_65.cube", "")
m("src/z8aio_gui/companion_tools.py", 113, "色彩图鉴收录 905 款照片 LUT", "无法核对", "在线工具，本组没有访问", "")
m("src/z8aio_gui/companion_tools.py", 54, "内置 39 套胶片预设", "无法核对", "本组没有解析 Nikon-Slot-Manager.html", "")
m("src/z8aio_gui/__init__.py", 8, "APP_VERSION v1.1.0", "一致", "README、用户指南、release-assets 的 exe 文件名", "")
for x in M:
    out.append(x)
path = ROOT / "docs/review/audit-evidence/doc-facts.h.tsv"
with open(path, "w", encoding="utf-8") as f:
    f.write("文档\t行号\t类别\t陈述\t上下文\t核对结果\t依据\t正确值或备注\n")
    for r in out:
        f.write("\t".join(str(c).replace("\t", " ").replace("\n", " ") for c in r) + "\n")
c = Counter()
for r in out:
    v = r[5]
    k = "一致" if v.startswith("一致") else ("不一致" if v.startswith("不一致") else ("无法核对" if v.startswith("无法核对") else ("部分核对" if v.startswith("部分") else v)))
    c[k] += 1
print(c, "rows", len(out))
c2 = Counter((r[0].split("/")[0] if not r[0].startswith("docs/") else "/".join(r[0].split("/")[:2]), r[5].split("（")[0]) for r in out)
for k in sorted(c2): print(k, c2[k])
