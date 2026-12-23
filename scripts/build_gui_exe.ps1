<#
本文件必须带 UTF-8 BOM：Windows PowerShell 5.1 按 BOM 识别编码，没有 BOM 时
中文会按 ANSI 读入并导致语法错误。读取其它文本文件时要显式写 -Encoding UTF8。
.SYNOPSIS
    构建 Z8 ModFusion 图形界面工具（Nuitka，Windows）。
.PARAMETER RepoRoot
    仓库根目录，默认是脚本所在目录的上一级。
.PARAMETER Mode
    standalone 或 onefile，默认 onefile。
.PARAMETER DataDir
    内嵌数据目录，默认 <RepoRoot>\build\gui-data。
.PARAMETER OutDir
    产物输出目录，默认 <RepoRoot>\build\gui。
.PARAMETER KeepStage
    构建结束后保留临时暂存目录，便于排查编译产物。默认清理。
#>
param(
    [string]$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).ProviderPath,
    [ValidateSet("standalone", "onefile")]
    [string]$Mode = "onefile",
    [string]$DataDir = "",
    [string]$OutDir = "",
    [switch]$KeepStage
)

$ErrorActionPreference = "Stop"

if (-not $DataDir) { $DataDir = Join-Path $RepoRoot "build\gui-data" }
if (-not $OutDir) { $OutDir = Join-Path $RepoRoot "build\gui" }

# 1. 找 MSVC；找不到就终止，不让 Nuitka 下载 MinGW64
$vswhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio\Installer\vswhere.exe"
if (-not (Test-Path $vswhere)) {
    throw "找不到 vswhere，MSVC 未安装。脚本不会让 Nuitka 下载 MinGW64。"
}
$msvc = & $vswhere -latest -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $msvc) {
    throw "找不到 MSVC C++ 工具链。脚本不会让 Nuitka 下载 MinGW64。"
}
"MSVC: $msvc"

$stage = Join-Path $env:TEMP "z8modfusion-gui-build"
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Path $stage | Out-Null
$prevPythonPath = $env:PYTHONPATH

try {
    # 2. 准备构建环境（只复制锁定依赖定义）
    $project = Join-Path $stage "tools-src\gui-build"
    New-Item -ItemType Directory -Path $project -Force | Out-Null
    Copy-Item (Join-Path $RepoRoot "tools-src\gui-build\pyproject.toml") (Join-Path $project "pyproject.toml")
    Copy-Item (Join-Path $RepoRoot "tools-src\gui-build\uv.lock") (Join-Path $project "uv.lock")
    "stage: $stage"

    & uv sync --locked --project $project
    if ($LASTEXITCODE -ne 0) { throw "uv sync 失败" }
    # 构建环境里必须真的装了 Qt，否则 Nuitka 的 pyside6 插件会静默跳过。
    $qtVersion = & uv run --project $project python -c "import PySide6; print(PySide6.__version__)"
    if ($LASTEXITCODE -ne 0) { throw "构建环境里没有 PySide6" }
    "PySide6: $qtVersion"

    # 3.1 精简 FFmpeg：按固定源码 SHA、LLVM-MinGW 与配置参数通过 WSL 重建或核对
    $wsl = Get-Command wsl.exe -ErrorAction SilentlyContinue
    if (-not $wsl) { throw "找不到 wsl.exe，无法运行 scripts/build_ffmpeg_slim.py" }
    $repoWsl = (& wsl.exe -e wslpath -u $RepoRoot 2>$null | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $repoWsl) {
        if ($RepoRoot -like '\\wsl.localhost\*\*') {
            $rest = $RepoRoot.Substring($RepoRoot.IndexOf('\', 2) + 1)
            $slash = $rest.IndexOf('\')
            if ($slash -gt 0) {
                $repoWsl = '/' + $rest.Substring($slash + 1).Replace('\', '/')
            }
        }
        if (-not $repoWsl) { throw "无法把仓库路径转换为 WSL 路径：$RepoRoot" }
    }
    & wsl.exe -e python3 "$repoWsl/scripts/build_ffmpeg_slim.py" --repo-root "$repoWsl"
    if ($LASTEXITCODE -ne 0) { throw "精简 FFmpeg 构建失败" }
    $slimFfmpeg = Join-Path $RepoRoot "build\ffmpeg-slim\win64\ffmpeg.exe"
    if (-not (Test-Path $slimFfmpeg)) { throw "找不到精简 FFmpeg 构建产物：$slimFfmpeg" }
    "精简 FFmpeg: $slimFfmpeg ($((Get-Item $slimFfmpeg).Length) 字节)"

    # 3. 校验数据目录与上游源码哈希，按白名单暂存并读取单一来源元数据
    $stageScript = Join-Path $RepoRoot "scripts\build_gui_data.py"
    $metaLines = & uv run --project $project python $stageScript --repo-root $RepoRoot --data-dir $DataDir --prepare-stage $stage
    if ($LASTEXITCODE -ne 0) { throw "暂存校验失败，请先确认已运行 build_gui_data.py 且子模块完整" }
    $metaJson = ($metaLines -join "`n").Trim()
    $meta = $metaJson | ConvertFrom-Json
    $ExeName = [string]$meta.exe_name
    $CompanyName = [string]$meta.app_author
    $ProductName = [string]$meta.app_name
    $FileVersion = [string]$meta.file_version
    if (-not $ExeName -or -not $CompanyName -or -not $ProductName -or -not $FileVersion) {
        throw "暂存脚本返回的元数据不完整：$metaJson"
    }

    # 4. Nuitka
    $env:PYTHONPATH = "$stage\src;$stage\refs\z8-card-wav"
    $dist = Join-Path $stage "dist"
    # 入口给包目录而不是 __main__.py：Nuitka 会把 __main__ 当成包里的模块编译，
    # 相对导入才成立（直接给 __main__.py 时它会警告并按顶层脚本处理）。
    $entry = Join-Path $stage "src\z8aio_gui"
    $nuitkaArgs = @(
        "--mode=$Mode",
        "--msvc=latest",
        "--windows-console-mode=disable",
        "--enable-plugin=pyside6",
        "--include-package=z8aio",
        "--include-package=z8aio_gui",
        "--include-package=z8cardwav",
        "--nofollow-import-to=numpy",
        "--include-data-files=$slimFfmpeg=z8aio_gui_data/ffmpeg.exe",
        "--include-data-dir=$stage\z8aio_gui_data=z8aio_gui_data",
        # Nuitka 的 --include-data-dir 把 .BIN 当作代码文件忽略。卡上资源文件在 models/ 的
        # 各子目录里，数组定义之后按暂存目录动态补每个子目录一条
        # 「源模式=目标目录/」规则（见下方 $modelIncludeRules），目录结构保持不变。
        # 三段式「源=目标=模式」在 Nuitka 4.4.2 会报 "matches more than one file,
        # but target has no trailing slash"，不用。
        "--include-data-files=$stage\z8aio_gui_data\tools\*=z8aio_gui_data/tools/",
        "--include-data-files=$stage\refs\z8-card-wav\resources\input.json=resources/input.json",
        # Qt 插件：Nuitka 默认带一整套，--include-qt-plugins 只会往上加，往下减要用
        # --noinclude-qt-plugins（按类）和 --noinclude-dlls（按文件，匹配发布目录里的路径）。
        # 界面用到的是 windows 平台、windows11 样式、SVG 图片格式和 SVG 图标引擎。
        "--include-qt-plugins=platforms,styles,imageformats,iconengines",
        # tls 插件会把 Qt6Network.dll 带进来，程序不联网。
        "--noinclude-qt-plugins=tls",
        "--noinclude-qt-translations",
        # 软件 OpenGL 渲染器压缩后还有 8 MB，纯窗口程序用不到。
        "--noinclude-dlls=PySide6/opengl32sw.*",
        # 多余的平台插件（只要 qwindows）和用不到的图片格式（只留 svg 和 ico）。
        "--noinclude-dlls=PySide6/qt-plugins/platforms/qdirect2d.dll",
        "--noinclude-dlls=PySide6/qt-plugins/platforms/qminimal.dll",
        "--noinclude-dlls=PySide6/qt-plugins/platforms/qoffscreen.dll",
        "--noinclude-dlls=PySide6/qt-plugins/imageformats/qpdf.dll",
        "--noinclude-dlls=PySide6/qt-plugins/imageformats/qjpeg.dll",
        "--noinclude-dlls=PySide6/qt-plugins/imageformats/qtiff.dll",
        "--noinclude-dlls=PySide6/qt-plugins/imageformats/qwebp.dll",
        "--noinclude-dlls=PySide6/qt-plugins/imageformats/qgif.dll",
        "--noinclude-dlls=PySide6/qt-plugins/imageformats/qicns.dll",
        "--noinclude-dlls=PySide6/qt-plugins/imageformats/qtga.dll",
        "--noinclude-dlls=PySide6/qt-plugins/imageformats/qwbmp.dll",
        "--windows-icon-from-ico=$stage\assets\app.ico",
        "--company-name=$CompanyName",
        "--product-name=$ProductName",
        "--file-version=$FileVersion",
        "--product-version=$FileVersion",
        "--output-filename=$ExeName",
        "--output-dir=$dist",
        $entry
    )
    # models/ 的各子目录逐个补一条 .BIN 包含规则（缘由见数组里的注释）。
    # 目录清单从暂存目录枚举，跟着 rules/card-assets.json 走，不写死目录名。
    $modelsRoot = Join-Path $stage "z8aio_gui_data\models"
    if (-not (Test-Path $modelsRoot)) { throw "暂存目录里没有模型目录：$modelsRoot" }
    $modelIncludeRules = Get-ChildItem -Path $modelsRoot -Directory | Sort-Object Name | ForEach-Object {
        "--include-data-files=$($_.FullName)\*.BIN=z8aio_gui_data/models/$($_.Name)/"
    }
    $nuitkaArgs += $modelIncludeRules
    & uv run --project $project python -m nuitka @nuitkaArgs
    if ($LASTEXITCODE -ne 0) { throw "Nuitka 构建失败" }

    # 4.5 核验打包内容：比对 z8aio_gui.dist\z8aio_gui_data 与暂存目录逐文件一致，防止 Nuitka 静默漏打（如 .BIN）
    $stagedData = (Get-Item (Join-Path $stage "z8aio_gui_data")).FullName
    $packedData = Join-Path $dist "z8aio_gui.dist\z8aio_gui_data"
    if (-not (Test-Path $packedData)) { throw "Nuitka 产物缺少数据目录：$packedData" }
    $expectedFiles = Get-ChildItem -Path $stagedData -Recurse -File
    foreach ($f in $expectedFiles) {
        $rel = $f.FullName.Substring($stagedData.Length).TrimStart('\', '/')
        $dst = Join-Path $packedData $rel
        if (-not (Test-Path $dst)) { throw "Nuitka 打包漏掉了数据文件：$rel" }
        $h1 = (Get-FileHash $f.FullName -Algorithm SHA256).Hash
        $h2 = (Get-FileHash $dst -Algorithm SHA256).Hash
        if ($h1 -ne $h2) { throw "Nuitka 打包数据文件哈希不一致：$rel" }
    }
    "打包核验通过：$($expectedFiles.Count) 个数据文件全部一致"

    $packedRoot = Join-Path $dist "z8aio_gui.dist"
    $ffmpegPacked = Join-Path $packedRoot "z8aio_gui_data\ffmpeg.exe"
    if (-not (Test-Path $ffmpegPacked)) { throw "Nuitka 产物缺少内嵌 FFmpeg 可执行文件：$ffmpegPacked" }
    $slimHash = (Get-FileHash $slimFfmpeg -Algorithm SHA256).Hash
    $packedFfmpegHash = (Get-FileHash $ffmpegPacked -Algorithm SHA256).Hash
    if ($slimHash -ne $packedFfmpegHash) { throw "Nuitka 打包的精简 FFmpeg 与构建产物哈希不一致" }
    $ffmpegSize = (Get-Item $ffmpegPacked).Length
    if ($ffmpegSize -gt 8MB) { throw "Nuitka 打包的 FFmpeg 超过精简上限 8 MB：$ffmpegSize 字节" }
    "打包核验通过：内嵌精简 FFmpeg $ffmpegSize 字节，SHA-256 $($packedFfmpegHash.ToLower())"

    # 5. 取回产物
    New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
    if ($Mode -eq "onefile") {
        $artifactPath = Join-Path $dist $ExeName
        if (-not (Test-Path $artifactPath)) { throw "找不到单文件产物：$artifactPath" }
        $final = Join-Path $OutDir $ExeName
        Copy-Item $artifactPath $final -Force
    } else {
        $distDir = Join-Path $dist "z8aio_gui.dist"
        $artifactPath = Join-Path $distDir $ExeName
        if (-not (Test-Path $artifactPath)) { throw "找不到目录形态产物：$artifactPath" }
        $target = Join-Path $OutDir "$ExeName.dist"
        if (Test-Path $target) { Remove-Item $target -Recurse -Force }
        Copy-Item $distDir $target -Recurse -Force
        $final = Join-Path $target $ExeName
    }
    $size = (Get-Item $final).Length
    $hash = (Get-FileHash $final -Algorithm SHA256).Hash.ToLower()
    "产物: $final"
    "大小: $size 字节"
    "SHA-256: $hash"
} finally {
    if ($null -eq $prevPythonPath) {
        Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
    } else {
        $env:PYTHONPATH = $prevPythonPath
    }
    if (-not $KeepStage -and (Test-Path $stage)) {
        Remove-Item $stage -Recurse -Force
    }
}
