#!/bin/bash
# F 组：把实验脚本与结果复制到 docs/review/audit-evidence/（文件名带 .f），并清理沙箱里的大文件。
# 用法：bash build/audit-exp-f/copy_evidence.sh
set -u
ROOT=/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332
S=$ROOT/build/audit-exp-f
D=$ROOT/docs/review/audit-evidence
cd "$S" || exit 1
find "$S" -type f -name '*.bin' -size +10M -delete
rm -rf "$S/gui-data-rebuilt"
missing=0
while IFS='|' read -r src dst; do
  [ -z "$src" ] && continue
  if [ -e "$S/$src" ]; then
    cp -p "$S/$src" "$D/$dst"
  else
    echo "缺少 $src" >&2
    missing=$((missing + 1))
  fi
done <<'LIST'
f01_html_scan.py|01_html_scan.f.py
f01b_html_scan2.py|01b_html_scan2.f.py
f01_html_scan.out.json|html-scan.f.json
f01b_html_scan2.out.json|html-scan2.f.json
f01c_ctx.py|01c_html_context.f.py
f01c_ctx.out.txt|html-context.f.txt
f05_edge_offline.py|05_edge_offline.f.py
f05_edge.json|edge-offline.f.json
f05_edge.log|edge-offline.f.log
test_f02_model_selection.py|test_model_selection.f.py
f02_pytest.log|model-selection-pytest.f.log
f10a_gen_media.py|10a_gen_media.f.py
f10a2_gen_more.py|10a2_gen_more.f.py
f10a3_one.py|10a3_one.f.py
f10b_audio_boundary.py|10b_audio_boundary.f.py
f10b_summary.py|10b_summary.f.py
f10b_host.jsonl|shutter-boundary-host.f.jsonl
f10b_slim.jsonl|shutter-boundary-slim.f.jsonl
f10b_slim_drive.jsonl|shutter-boundary-slim-drive.f.jsonl
f10b_host.table.txt|shutter-boundary-host.f.table.txt
f10b_slim.table.txt|shutter-boundary-slim.f.table.txt
f14_make_table.py|14_make_table.f.py
shutter-boundary-table.f.md|shutter-boundary-table.f.md
f11_cancel_fail.py|11_cancel_fail.f.py
f11_host.json|ffmpeg-cancel-fail-host.f.json
f11_slim.json|ffmpeg-cancel-fail-slim.f.json
f11_host_timeout.json|ffmpeg-timeout-host.f.json
f11_slim_timeout.json|ffmpeg-timeout-slim.f.json
f11_host_timeout.log|ffmpeg-timeout-host.f.log
f11_slim_timeout.log|ffmpeg-timeout-slim.f.log
f11b_deadlock.py|11b_deadlock.f.py
deadlock/f11b_deadlock.log|ffmpeg-cleanup-deadlock.f.log
ffmpeg_stderr_full.f.log|ffmpeg-stderr-full.f.log
slim_decoders.txt|ffmpeg-slim-decoders.f.txt
slim_demuxers.txt|ffmpeg-slim-demuxers.f.txt
slim_encoders.txt|ffmpeg-slim-encoders.f.txt
slim_filters.txt|ffmpeg-slim-filters.f.txt
slim_protocols.txt|ffmpeg-slim-protocols.f.txt
slim_formats.txt|ffmpeg-slim-formats.f.txt
f12_shutter_dialog.py|12_shutter_dialog.f.py
f12.json|shutter-dialog.f.json
f13_render_math.py|13_render_math.f.py
f13.json|render-math.f.json
f20_app_lifecycle.py|20_app_lifecycle.f.py
f20.json|app-lifecycle.f.json
f20_bad.json|app-lifecycle-bad-data.f.json
f21_race.py|21_race.f.py
f21_worker.py|21_worker.f.py
f21_race.json|two-instance-race.f.json
f21_race.log|two-instance-race.f.log
f22_custom_build.py|22_custom_build.f.py
f22.json|custom-selection-build.f.json
f23_crash_leftover_and_help.py|23_crash_leftover_and_help.f.py
f23.json|crash-leftover-and-help.f.json
f30_real_build.py|30_real_build.f.py
f30_real_build.jsonl|real-build.f.jsonl
f40_assets_licenses.py|40_assets_licenses.f.py
f40.json|assets-licenses.f.json
gui-data.hashes|gui-data-hashes.f.txt
prepare-stage.out.json|gui-prepare-stage.f.json
prepare-stage.files|gui-prepare-stage.f.files.txt
verify_report.json|gui-verify-bundle.f.txt
verify_report2.json|gui-verify-bundle-no-stock.f.txt
f31_verify_bundle.log|gui-verify-bundle.f.log
LIST
printf 'owner\tva\tfile_off\tkind\torig_bytes\tnew_bytes\tpurpose\tdepends_on\tconflicts\tverified_by\tsource_ref\n' > "$D/registry.f.tsv"
cp -p "$S/copy_evidence.sh" "$D/00_copy_evidence.f.sh"
echo "缺失 $missing 个；证据文件数：$(ls "$D" | grep -c '\.f\.')"
du -sh "$S"