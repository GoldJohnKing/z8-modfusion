#!/usr/bin/env bash
# F2 组：第一轮 GUI 问题在 47ae8cc 上的状态核对（只读 grep 与 git diff），输出到 build/audit-exp-f2/round1-status-grep.f2.txt 和 tool-rename-grep.f2.txt
set -u
OUT_R=build/audit-exp-f2/round1-status-grep.f2.txt
OUT_T=build/audit-exp-f2/tool-rename-grep.f2.txt
{
echo "# HEAD: $(git rev-parse HEAD)"
echo
echo "## A. 第一轮问题涉及的文件在 bb910332..47ae8cc 有没有改动"
git diff --stat bb910332 47ae8cc -- src/z8aio_gui/controller.py src/z8aio_gui/shutter_audio.py src/z8aio_gui/__main__.py src/z8aio_gui/resources.py src/z8aio/release.py src/z8aio/models.py scripts/build_gui_data.py assets
echo "（上面没有输出表示这些文件在范围内没有改动）"
echo
echo "## B. app.py 在范围内的改动块"
git diff bb910332 47ae8cc -- src/z8aio_gui/app.py | grep '^@@'
echo
echo "## C. help_window.py 在范围内的改动块"
git diff bb910332 47ae8cc -- src/z8aio_gui/help_window.py | grep '^@@'
echo
echo "## D. companion_tools.py 在范围内的改动块"
git diff bb910332 47ae8cc -- src/z8aio_gui/companion_tools.py | grep '^@@'
echo
echo "## AUDIT-F-01 关窗确认文字与单实例保护"
grep -n 'CLOSE_CONFIRM_TEXT\|QLockFile\|CreateMutex\|QLocalServer\|QSharedMemory\|single.instance' src/z8aio_gui/app.py
sed -n 1345,1372p src/z8aio_gui/app.py
echo
echo "## AUDIT-F-02 ffmpeg 清理顺序（shutter_audio.py）"
sed -n 758,772p src/z8aio_gui/shutter_audio.py
echo
echo "## AUDIT-F-03 ffmpeg 失败原因取最后一行"
sed -n 728,734p src/z8aio_gui/shutter_audio.py
echo
echo "## AUDIT-F-04 device_verified 的引用"
grep -rn 'device_verified' src/z8aio_gui/*.py
echo "--- 调用 device_verified_status 的地方"
grep -rn 'device_verified_status' src/ scripts/ tests/ | grep -v '\.pyc'
echo "--- 测试固定「不显示」"
sed -n 598,617p tests/test_gui_app.py
echo "--- 帮助窗口里仍写「待真机确认」的行"
grep -n '待真机确认\|没有在真机上验证\|没有真机验证' src/z8aio_gui/help_window.py | cut -c1-150
echo "--- 清单"
grep -n 'device_verified' release-manifest.json
echo
echo "## AUDIT-F-05（AUDIT-D-05）说明卡片有没有固定的来源说明"
grep -n '离线测量\|上游.*测量\|未做真机\|没有真机' src/z8aio_gui/model_catalog.py src/z8aio_gui/widgets.py | cut -c1-160
echo
echo "## AUDIT-F-06 WAV 解析器的报错条件"
grep -n 'WAV 文件不完整' src/z8aio_gui/shutter_audio.py | cut -c1-140
echo
echo "## AUDIT-F-07 全零输出有没有提示"
grep -n '没有声音\|全零\|all_zero\|silent' src/z8aio_gui/shutter_sound.py src/z8aio_gui/shutter_audio.py | head
echo "（没有输出表示没有相关提示）"
echo
echo "## AUDIT-F-08 进度记步在动作之前"
sed -n 448,452p src/z8aio_gui/controller.py
echo
echo "## AUDIT-F-09 启动失败弹窗显示 traceback"
sed -n 24,27p src/z8aio_gui/__main__.py
echo
echo "## AUDIT-F-10 运行时不核对固定哈希"
grep -n 'strict_hashes' src/z8aio_gui/__main__.py
echo
echo "## AUDIT-F-11 同名直接覆盖"
sed -n 1040,1046p src/z8aio_gui/shutter_audio.py
echo
echo "## AUDIT-F-12 在线工具地址"
grep -n 'trycloudflare' src/z8aio_gui/companion_tools.py
echo
echo "## AUDIT-F-13 压缩包内 README 的 ../docs 链接"
unzip -Z1 build/audit-r2-gui-data/tools/NikonFirmwarePatch-v0.5.1-F-LUT.zip
README_IN_ZIP=$(unzip -Z1 build/audit-r2-gui-data/tools/NikonFirmwarePatch-v0.5.1-F-LUT.zip | grep -i 'readme.md$' | head -1)
unzip -p build/audit-r2-gui-data/tools/NikonFirmwarePatch-v0.5.1-F-LUT.zip "$README_IN_ZIP" | grep -n '\.\./docs' | cut -c1-120
} > "$OUT_R" 2>&1
{
echo "# HEAD: $(git rev-parse HEAD)"
echo
echo "## 旧名在本范围之后的出现位置（不含审计报告、build、refs、superpowers）"
grep -rn '后期 F LUT\|后期 LUT 压缩包' --include='*.py' --include='*.md' --include='*.ps1' --include='*.toml' --include='*.json' . 2>/dev/null | grep -v '^./docs/review/\|^./build/\|^./refs/\|^./z8-qemu/\|^./nikon-fw\|^./.venv\|^./docs/superpowers/' | cut -c1-230
echo
echo "## 新名「视频后期」的出现位置"
grep -rn '视频后期' --include='*.py' --include='*.md' --include='*.ps1' . 2>/dev/null | grep -v '^./docs/review/\|^./build/\|^./refs/\|^./z8-qemu/\|^./nikon-fw\|^./.venv\|^./docs/superpowers/' | cut -c1-230
echo
echo "## EMBEDDED_TOOL_SPECS 的键、源文件、暂存名"
grep -n 'key=\|source_rel=\|staged_name=\|expected_size=' src/z8aio_gui/companion_tools.py | cut -c1-170
echo
echo "## bb910332..47ae8cc 里 companion_tools.py 的全部改动"
git diff bb910332 47ae8cc -- src/z8aio_gui/companion_tools.py | grep '^[-+]' | grep -v '^+++\|^---'
echo
echo "## 数据目录 tools/ 下文件名的第一轮与第二轮对比"
diff <(cd build/gui-data && find tools -type f | sort) <(cd build/audit-r2-gui-data && find tools -type f | sort) && echo "tools/ 下文件名相同"
echo
echo "## 440d5c8 涉及的文件"
git show 440d5c8 --stat --format='%h %s' | cat
echo
echo "## 仍用旧名做子串断言的测试"
grep -n '"后期 F LUT 包" in\|后期 F LUT 包（NikonFirmwarePatch）" in bullets\|都要写到后期' tests/test_gui_app.py tests/test_gui_data.py | cut -c1-150
} > "$OUT_T" 2>&1
wc -l "$OUT_R" "$OUT_T"
