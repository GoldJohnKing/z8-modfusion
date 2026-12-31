#!/bin/bash
# 构建 macOS 图形界面程序：Z8 ModFusion.app 与 DMG，输出到 build/gui/。
#
# 用法：scripts/build_gui_macos.sh [--from-exe <已发布的 Windows exe>] [--allow-missing-manuals]
#   --from-exe               从对应版本的 Windows 单文件 exe 读取数据资源（只读取，不运行），
#                            用于没有 card-assets/、manuals/ 和预编译补丁的机器
#   --allow-missing-manuals  开发构建允许缺失 manuals/ 下的 PDF。正式发布请勿使用
set -euo pipefail

repo="$(cd "$(dirname "$0")/.." && pwd)"
data_args=()
while [ $# -gt 0 ]; do
  case "$1" in
    --from-exe)
      [ $# -ge 2 ] || { echo "--from-exe 需要文件路径" >&2; exit 2; }
      data_args+=(--from-exe "$(cd "$(dirname "$2")" && pwd)/$(basename "$2")"); shift 2 ;;
    --allow-missing-manuals) data_args+=(--allow-missing-manuals); shift ;;
    *) echo "未知参数：$1" >&2; exit 2 ;;
  esac
done

[ "$(uname -s)" = Darwin ] || { echo "该脚本只能在 macOS 上运行" >&2; exit 1; }
xcrun --find clang >/dev/null 2>&1 || { echo "缺少 Xcode 命令行工具：xcode-select --install" >&2; exit 1; }
command -v cargo >/dev/null || { echo "缺少 Rust（cargo）" >&2; exit 1; }
if command -v bun >/dev/null; then
  with_bun() { bash -c "$1"; }
elif command -v npx >/dev/null; then
  with_bun() { npx --yes --package=bun -- bash -c "$1"; }
else
  echo "缺少 Bun（或可用来临时运行 Bun 的 npx）" >&2; exit 1
fi
if command -v uv >/dev/null; then py=(uv run python); else py=(python3); fi
"${py[@]}" -c 'import sys; sys.exit(sys.version_info < (3, 12))' || { echo "需要 Python 3.12 或更高" >&2; exit 1; }

cd "$repo"
case "$(uname -m)" in
  arm64) triple=aarch64-apple-darwin ;;
  *) triple=x86_64-apple-darwin ;;
esac

# 1. 精简 FFmpeg 与数据资源
"${py[@]}" scripts/build_ffmpeg_slim_macos.py
stage="$repo/build/gui-macos-stage"
mkdir -p "$stage"
rsync -a --delete --exclude /node_modules --exclude /dist --exclude /src-tauri/target \
  --exclude /src-tauri/core-lib/target --exclude /src-tauri/gen --exclude /src-tauri/Cargo.lock \
  --exclude /src-tauri/resources --exclude /src-tauri/binaries \
  z8-modfusion-gui/ "$stage/"
"${py[@]}" scripts/build_gui_data.py --out "$stage/src-tauri/resources" \
  --binaries-out "$stage/src-tauri/binaries" ${data_args[@]+"${data_args[@]}"}
mkdir -p "$stage/src-tauri/binaries"
cp "build/ffmpeg-slim/macos-$(uname -m)/ffmpeg" "$stage/src-tauri/binaries/ffmpeg-$triple"

# 2. 编译 .app（ad-hoc 签名）
cd "$stage"
unset CARGO_TARGET_DIR
with_bun 'bun install --frozen-lockfile && bun run tauri build --bundles app --config src-tauri/tauri.bundle-macos.conf.json'
app="$stage/src-tauri/target/release/bundle/macos/Z8 ModFusion.app"
codesign --verify --deep --strict "$app"

# 3. 打包 DMG，再从挂载后的 DMG 里自检，确认不依赖仓库文件
version="$(plutil -extract CFBundleShortVersionString raw "$app/Contents/Info.plist")"
out="$repo/build/gui"
dmg="$out/z8-modfusion-gui-v$version-macos-$(uname -m).dmg"
work="$(mktemp -d)"
cleanup() {
  hdiutil detach "$work/mnt" -quiet 2>/dev/null || true
  rm -rf "$work"
}
trap cleanup EXIT
mkdir -p "$out" "$work/root" "$work/mnt"
ditto "$app" "$work/root/Z8 ModFusion.app"
ln -s /Applications "$work/root/Applications"
hdiutil create -quiet -ov -fs HFS+ -format UDZO -volname "Z8 ModFusion" -srcfolder "$work/root" "$dmg"
hdiutil attach -quiet -nobrowse -readonly -mountpoint "$work/mnt" "$dmg"
"$work/mnt/Z8 ModFusion.app/Contents/MacOS/z8-modfusion-gui" --verify-bundle

echo "App: $app"
echo "DMG: $dmg"
shasum -a 256 "$dmg"
