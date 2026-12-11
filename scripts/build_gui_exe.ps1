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
#>
param(
    [string]$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).ProviderPath,
    [ValidateSet("standalone", "onefile")]
    [string]$Mode = "onefile",
    [string]$DataDir = "",
    [string]$OutDir = ""
)

$ErrorActionPreference = "Stop"
$ExeName = "z8-modfusion-gui-v0.0.1-win64.exe"

if (-not $DataDir) { $DataDir = Join-Path $RepoRoot "build\gui-data" }
if (-not $OutDir) { $OutDir = Join-Path $RepoRoot "build\gui" }

# 1. 检查输入
$manifestPath = Join-Path $DataDir "release-manifest.json"
if (-not (Test-Path $manifestPath) -or -not (Test-Path (Join-Path $DataDir "FENESTRA"))) {
    throw "数据目录不完整：$DataDir。先在仓库里运行：uv run python scripts/build_gui_data.py"
}
$manifest = Get-Content $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
$patchPath = Join-Path $DataDir $manifest.patch.filename
if (-not (Test-Path $patchPath)) { throw "数据目录缺少补丁：$patchPath" }
$iconPath = Join-Path $RepoRoot "assets\app.ico"
if (-not (Test-Path $iconPath)) { throw "缺少程序图标：$iconPath" }
foreach ($iconName in @('github.svg', 'help.svg')) {
    $svgPath = Join-Path $DataDir $iconName
    if (-not (Test-Path $svgPath)) { throw "数据目录缺少图标：$svgPath。先在仓库里运行：uv run python scripts/build_gui_data.py" }
}
$inputJson = Join-Path $RepoRoot "refs\z8-card-wav\resources\input.json"
if (-not (Test-Path $inputJson)) { throw "缺少 $inputJson，先初始化子模块 refs/z8-card-wav" }

# 2. 找 MSVC；找不到就终止，不让 Nuitka 下载 MinGW64
$vswhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio\Installer\vswhere.exe"
if (-not (Test-Path $vswhere)) {
    throw "找不到 vswhere，MSVC 未安装。脚本不会让 Nuitka 下载 MinGW64。"
}
$msvc = & $vswhere -latest -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $msvc) {
    throw "找不到 MSVC C++ 工具链。脚本不会让 Nuitka 下载 MinGW64。"
}
"MSVC: $msvc"

# 3. 把源码和数据复制到 Windows 临时目录
$stage = Join-Path $env:TEMP "z8modfusion-gui-build"
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Path $stage | Out-Null
Copy-Item (Join-Path $RepoRoot "src") (Join-Path $stage "src") -Recurse
Copy-Item (Join-Path $RepoRoot "assets") (Join-Path $stage "assets") -Recurse
Copy-Item (Join-Path $RepoRoot "refs\z8-card-wav") (Join-Path $stage "refs\z8-card-wav") -Recurse
Copy-Item $DataDir (Join-Path $stage "z8aio_gui_data") -Recurse
$project = Join-Path $stage "tools-src\gui-build"
New-Item -ItemType Directory -Path $project -Force | Out-Null
Copy-Item (Join-Path $RepoRoot "tools-src\gui-build\pyproject.toml") (Join-Path $project "pyproject.toml")
Copy-Item (Join-Path $RepoRoot "tools-src\gui-build\uv.lock") (Join-Path $project "uv.lock")
"stage: $stage"

# 4. 构建环境
$env:PYTHONPATH = "$stage\src;$stage\refs\z8-card-wav"
& uv sync --locked --project $project
if ($LASTEXITCODE -ne 0) { throw "uv sync 失败" }
# 构建环境里必须真的装了 Qt，否则 Nuitka 的 pyside6 插件会静默跳过。
$qtVersion = & uv run --project $project python -c "import PySide6; print(PySide6.__version__)"
if ($LASTEXITCODE -ne 0) { throw "构建环境里没有 PySide6" }
"PySide6: $qtVersion"

# 5. Nuitka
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
    "--include-data-dir=$stage\z8aio_gui_data=z8aio_gui_data",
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
    "--company-name=GoldJohnKing",
    "--product-name=Z8 ModFusion",
    "--file-version=0.0.1.0",
    "--product-version=0.0.1.0",
    "--output-filename=$ExeName",
    "--output-dir=$dist",
    $entry
)
& uv run --project $project python -m nuitka @nuitkaArgs
if ($LASTEXITCODE -ne 0) { throw "Nuitka 构建失败" }

# 6. 取回产物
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