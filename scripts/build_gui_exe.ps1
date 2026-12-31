<#
本文件必须带 UTF-8 BOM：Windows PowerShell 5.1 按 BOM 识别编码。
.SYNOPSIS
    构建 Z8 ModFusion GUI v2 独立单文件便携 exe（Tauri v2，Windows 10/11，无需安装）。
.PARAMETER RepoRoot
    仓库根目录，默认是脚本所在目录的上一级。
.PARAMETER OutDir
    产物输出目录，默认 <RepoRoot>\build\gui。
.PARAMETER AllowMissingManuals
    开发构建允许缺失本地 manuals/ 下的 PDF 手册。正式发布请勿开启。
.PARAMETER KeepStage
    构建结束后保留临时暂存目录，便于排查编译问题。
#>
param(
    [string]$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).ProviderPath,
    [string]$OutDir = "",
    [switch]$AllowMissingManuals,
    [switch]$KeepStage
)

$ErrorActionPreference = "Stop"

if (-not $OutDir) { $OutDir = Join-Path $RepoRoot "build\gui" }
$GuiDir = Join-Path $RepoRoot "z8-modfusion-gui"
$CargoTomlPath = Join-Path $GuiDir "src-tauri\Cargo.toml"

# 1. 核对 MSVC、Rust、Bun 与 WSL 环境
$vswhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio\Installer\vswhere.exe"
if (-not (Test-Path $vswhere)) {
    throw "找不到 vswhere，请先安装 Visual Studio Build Tools (MSVC)。"
}
$msvc = & $vswhere -latest -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $msvc) {
    throw "找不到 MSVC C++ 工具链。"
}
"MSVC: $msvc"

foreach ($tool in @("cargo", "bun", "wsl.exe")) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        throw "找不到所需命令：$tool"
    }
}

$cargoToml = Get-Content -Path $CargoTomlPath -Raw -Encoding UTF8
$packageSection = [regex]::Match($cargoToml, '(?ms)^\[package\].*?(?=^\[|\z)')
if (-not $packageSection.Success) {
    throw "读不到 [package] 段：$CargoTomlPath。"
}
$versionMatch = [regex]::Match($packageSection.Value, '(?m)^version\s*=\s*"([^"]+)"')
if (-not $versionMatch.Success) {
    throw "读不到 GUI 版本号：$CargoTomlPath 的 [package] 段没有 version = ""..."" 这一行。"
}
$version = $versionMatch.Groups[1].Value

# 2. 通过 WSL 校验或构建精简 Windows FFmpeg（LGPL-2.1-or-later）
$repoWsl = (& wsl.exe -e wslpath -u $RepoRoot 2>$null | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or -not $repoWsl) {
    throw "wslpath 转换仓库路径失败：$RepoRoot"
}
& wsl.exe -e bash -lc "cd '$repoWsl' && source tools/env.sh && python3 scripts/build_ffmpeg_slim.py"
if ($LASTEXITCODE -ne 0) {
    throw "精简 FFmpeg 校验或构建失败"
}

# 3. 组装并校验资源目录与 FFmpeg（生成 recipes.json 并裁剪未引用模型）
$dataArgs = @(
    "run", "python", "scripts/build_gui_data.py",
    "--repo-root", $repoWsl,
    "--require-ffmpeg"
)
if ($AllowMissingManuals) {
    $dataArgs += "--allow-missing-manuals"
}
$dataCmd = "cd '$repoWsl' && uv " + ($dataArgs -join " ")
& wsl.exe -e bash -lc $dataCmd
if ($LASTEXITCODE -ne 0) {
    throw "scripts/build_gui_data.py 资源组装与校验失败"
}

# 4. 暂存到本机 NTFS 临时目录编译裸 Tauri v2 exe（--no-bundle，不生成安装包）
$stage = Join-Path $env:TEMP "z8modfusion-gui-v2-stage"
$targetCache = Join-Path $env:TEMP "z8modfusion-gui-v2-target"
if (Test-Path $stage) { Remove-Item -Path $stage -Recurse -Force }
New-Item -ItemType Directory -Path $stage -Force | Out-Null
New-Item -ItemType Directory -Path $targetCache -Force | Out-Null

& robocopy $GuiDir $stage /E /XD node_modules dist target resources binaries /NFL /NDL /NJH /NJS /NC /NS | Out-Null
if ($LASTEXITCODE -ge 8) {
    throw "robocopy 暂存 z8-modfusion-gui 失败（退出码 $LASTEXITCODE）"
}

$prevTargetDir = $env:CARGO_TARGET_DIR
try {
    $env:CARGO_TARGET_DIR = $targetCache
    Push-Location $stage
    try {
        & bun install --frozen-lockfile
        if ($LASTEXITCODE -ne 0) { throw "bun install 失败" }

        & bun run tauri build --no-bundle
        if ($LASTEXITCODE -ne 0) { throw "tauri build --no-bundle 失败" }
    } finally {
        Pop-Location
    }

    $baseExe = Join-Path $targetCache "release\z8-modfusion-gui.exe"
    if (-not (Test-Path $baseExe)) {
        throw "找不到编译产物：$baseExe"
    }

    # 5. 将校验后的 resources/ 与精简 ffmpeg.exe 打包进单一独立 exe（Z8MBNDL1 + Z8MFOOT1）
    New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
    $outExeName = "z8-modfusion-gui-v$version-win64.exe"
    $outExeWin = Join-Path $OutDir $outExeName

    $baseExeWsl = (& wsl.exe -e wslpath -u $baseExe 2>$null | Out-String).Trim()
    $outExeWsl = (& wsl.exe -e wslpath -u $outExeWin 2>$null | Out-String).Trim()
    & wsl.exe -e bash -lc "cd '$repoWsl' && uv run python scripts/build_gui_data.py --repo-root '$repoWsl' --pack-exe '$baseExeWsl' --pack-out '$outExeWsl'"
    if ($LASTEXITCODE -ne 0) {
        throw "单文件 exe 打包失败"
    }

    # 6. 隔离自检：把单文件 exe 复制到空临时目录并执行 --verify-bundle，验证零外部依赖可独立运行
    $verifyDir = Join-Path $env:TEMP "z8modfusion-gui-v2-verify"
    if (Test-Path $verifyDir) { Remove-Item -Path $verifyDir -Recurse -Force }
    New-Item -ItemType Directory -Path $verifyDir -Force | Out-Null
    try {
        $isolatedExe = Join-Path $verifyDir $outExeName
        Copy-Item -Path $outExeWin -Destination $isolatedExe -Force
        & $isolatedExe --verify-bundle
        if ($LASTEXITCODE -ne 0) {
            throw "单文件 exe 隔离自检（--verify-bundle）失败（退出码 $LASTEXITCODE）"
        }
    } finally {
        Remove-Item -Path $verifyDir -Recurse -Force -ErrorAction SilentlyContinue
    }

    $exeHash = (Get-FileHash -Path $outExeWin -Algorithm SHA256).Hash.ToLowerInvariant()
    $exeMb = [math]::Round((Get-Item $outExeWin).Length / 1MB, 2)
    "Standalone Exe: $outExeWin ($exeMb MB) SHA-256=$exeHash"
} finally {
    $env:CARGO_TARGET_DIR = $prevTargetDir
    if (-not $KeepStage -and (Test-Path $stage)) {
        Remove-Item -Path $stage -Recurse -Force -ErrorAction SilentlyContinue
    }
}
