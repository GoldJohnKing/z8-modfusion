#!/usr/bin/env bash
# F2 组证据复制脚本：把 build/audit-exp-f2 里的脚本和输出复制到 docs/review/audit-evidence，文件名加 .f2。
# 在仓库根目录运行：bash docs/review/audit-evidence/00_copy_evidence.f2.sh
set -euo pipefail
SRC=build/audit-exp-f2
DST=docs/review/audit-evidence
mkdir -p "$DST"
copy() { cp -f "$1" "$DST/$2"; echo "$2"; }

# 核查 2：模型目录
copy "$SRC/f2_01_catalog.py"                       01_catalog.f2.py
copy "$SRC/catalog-consistency.f2.json"            catalog-consistency.f2.json
copy "$SRC/catalog-consistency.f2.tsv"             catalog-consistency.f2.tsv
copy "$SRC/f2_08_order_check.py"                   13_order_check.f2.py
copy "$SRC/order-check.f2.json"                    order-check.f2.json

# 核查 3：界面选择到构建参数
copy "$SRC/test_model_selection.f2.py"             02_model_selection.f2.py
copy "$SRC/model-selection-pytest.f2.log"          model-selection-pytest.f2.log
copy "$SRC/f2_02_real_build.py"                    03_real_build.f2.py
copy "$SRC/real-build.f2.json"                     real-build.f2.json

# 核查 1、4：说明卡片与窗口尺寸
copy "$SRC/f2_04_popover.py"                       10_popover.f2.py
copy "$SRC/popover.f2.json"                        popover.f2.json
copy "$SRC/popover-scale-1.5.f2.json"              popover-scale-1.5.f2.json
copy "$SRC/popover-scale-2.f2.json"                popover-scale-2.f2.json
copy "$SRC/f2_05_popover_focus.py"                 11_popover_focus.f2.py
copy "$SRC/popover-focus.f2.log"                   popover-focus.f2.log
copy "$SRC/dbg_theme.py"                           12_popover_theme_pixels.f2.py
copy "$SRC/dbg_popup2.py"                          15_combo_popup.f2.py
copy "$SRC/f2_09_qss_names.py"                     14_qss_names.f2.py
copy "$SRC/qss-names.f2.txt"                       qss-names.f2.txt
copy "$SRC/probe_dpi.py"                           04_probe_dpi.f2.py
copy "$SRC/probe_sizes.py"                         05_probe_sizes.f2.py
copy "$SRC/sizes-r1.json"                          window-sizes-main-r1.f2.json
copy "$SRC/sizes-r2.json"                          window-sizes-main-r2.f2.json
copy "$SRC/f2_03_window_sizes.py"                  06_window_sizes.f2.py
copy "$SRC/window-sizes.f2.json"                   window-sizes.f2.json
copy "$SRC/f2_07_shrink.py"                        07_window_shrink.f2.py
copy "$SRC/window-shrink.f2.json"                  window-shrink.f2.json
copy "$SRC/f2_10_main_rows.py"                     08_main_window_rows.f2.py
copy "$SRC/main-window-rows.f2.json"               main-window-rows.f2.json

copy "$SRC/f2_11_tools_page.py"                     09a_tools_page.f2.py
copy "$SRC/f2_12_tools_resize.py"                  09b_tools_resize.f2.py
copy "$SRC/tools-page.f2.json"                     tools-page.f2.json
copy "$SRC/tools-resize-r1.f2.json"                tools-resize-r1.f2.json
copy "$SRC/tools-resize-r2.f2.json"                tools-resize-r2.f2.json

# 核查 5：工具改名；第一轮问题状态
copy "$SRC/tool-rename-grep.f2.txt"                tool-rename-grep.f2.txt
copy "$SRC/round1-status-grep.f2.txt"              round1-status-grep.f2.txt

# 核查 6：快门声导出
copy "$SRC/f2_06_shutter_export.py"                20_shutter_export.f2.py
copy "$SRC/shutter-export.f2.json"                 shutter-export.f2.json

# 核查 7：变异实验（mut/ 下的 <编号>.log 是每个变异的完整 pytest 输出；mutation.f2.log 是合并后的摘要）
copy "$SRC/f2_mut.py"                              30_mutate.f2.py
copy "$SRC/f2_mutants_def.py"                      31_mutants_def.f2.py
copy "$SRC/whereami.py"                            32_whereami.f2.py
copy "$SRC/mut/matrix.json"                        mutation-matrix.f2.json
copy "$SRC/mut/matrix.tsv"                         mutation-matrix.f2.tsv
copy "$SRC/mut/mutation.f2.log"                   mutation.f2.log

# 核查 9：GUI 数据构建
copy "$SRC/hashes-r1.txt"                          gui-data-hashes-r1.f2.txt
copy "$SRC/hashes-r2-main.txt"                     gui-data-hashes-r2.f2.txt
copy "$SRC/hashes-f2.txt"                          gui-data-hashes-own-build.f2.txt
copy "$SRC/prepare-stage.f2.json"                  gui-prepare-stage.f2.json
copy "$SRC/prepare-stage.f2.files.txt"             gui-prepare-stage.f2.files.txt
copy "$SRC/prepare-stage.f2.hashes"                gui-prepare-stage.f2.hashes

# 基线
copy "$SRC/baseline-gui.f2.log"                    baseline-gui.f2.log
copy "$SRC/registry.f2.tsv"                        registry.f2.tsv
