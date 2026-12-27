<#
本文件必须带 UTF-8 BOM：Windows PowerShell 5.1 按 BOM 识别编码。
.SYNOPSIS
    构建 Z8 ModFusion GUI v2（Tauri v2，Windows 10/11）。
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
$TauriConfPath = Join-Path $GuiDir "src-tauri\tauri.conf.json"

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

# 2. 校验 Tauri v2 配置：禁止打入 Fixed Version WebView2
$tauriConf = Get-Content -Path $TauriConfPath -Raw -Encoding UTF8 | ConvertFrom-Json
if ($tauriConf.bundle.windows.webviewInstallMode.type -eq "fixedRuntime") {
    throw "tauri.conf.json 不允许使用 fixedRuntime WebView2 模式，请改用 downloadBootstrapper。"
}

# 3. 通过 WSL 校验或构建精简 Windows FFmpeg（LGPL-2.1-or-later）
$repoWsl = (& wsl.exe -e wslpath -u $RepoRoot 2>$null | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or -not $repoWsl) {
    throw "wslpath 转换仓库路径失败：$RepoRoot"
}
& wsl.exe -e bash -lc "cd '$repoWsl' && source tools/env.sh && python3 scripts/build_ffmpeg_slim.py"
if ($LASTEXITCODE -ne 0) {
    throw "精简 FFmpeg 校验或构建失败"
}

# 4. 组装并校验 Tauri 资源目录与 sidecar（生成 recipes.json 并裁剪未引用模型）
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

# 5. 暂存到本机 NTFS 临时目录进行构建（避免 UNC 路径与跨系统 IO 性能问题）
$stage = Join-Path $env:TEMP "z8modfusion-gui-v2-stage"
$targetCache = Join-Path $env:TEMP "z8modfusion-gui-v2-target"
if (Test-Path $stage) { Remove-Item -Path $stage -Recurse -Force }
New-Item -ItemType Directory -Path $stage -Force | Out-Null
New-Item -ItemType Directory -Path $targetCache -Force | Out-Null

# 使用 robocopy 复制源码与组装好的 resources/binaries，排除 node_modules/dist/target
& robocopy $GuiDir $stage /E /XD node_modules dist target /NFL /NDL /NJH /NJS /NC /NS | Out-Null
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

        & bun run tauri build
        if ($LASTEXITCODE -ne 0) { throw "tauri build 失败" }
    } finally {
        Pop-Location
    }

    # 6. 复制产物到 build/gui 并核对体积与 SHA-256
    New-Item -ItemType Directory -Path $OutDir -Force | Out-Null

    $releaseDir = Join-Path $targetCache "release"
    $exeSrc = Join-Path $releaseDir "z8-modfusion-gui.exe"
    if (-not (Test-Path $exeSrc)) {
        throw "找不到编译产物：$exeSrc"
    }

    $version = $tauriConf.version
    $portableDst = Join-Path $OutDir "z8-modfusion-gui-v$version-win64.exe"
    Copy-Item -Path $exeSrc -Destination $portableDst -Force

    $nsisDir = Join-Path $releaseDir "bundle\nsis"
    if (Test-Path $nsisDir) {
        Get-ChildItem -Path $nsisDir -Filter "*-setup.exe" | ForEach-Object {
            $dst = Join-Path $OutDir $_.Name
            Copy-Item -Path $_.FullName -Destination $dst -Force
            $hash = (Get-FileHash -Path $dst -Algorithm SHA256).Hash.ToLowerInvariant()
            $mb = [math]::Round($_.Length / 1MB, 2)
            "NSIS Installer: $dst ($mb MB) SHA-256=$hash"
        }
    }

    $exeHash = (Get-FileHash -Path $portableDst -Algorithm SHA256).Hash.ToLowerInvariant()
    $exeMb = [math]::Round((Get-Item $portableDst).Length / 1MB, 2)
    "Portable Exe:   $portableDst ($exeMb MB) SHA-256=$exeHash"
} finally {
    $env:CARGO_TARGET_DIR = $prevTargetDir
    if (-not $KeepStage -and (Test-Path $stage)) {
        Remove-Item -Path $stage -Recurse -Force -ErrorAction SilentlyContinue
    }
}
