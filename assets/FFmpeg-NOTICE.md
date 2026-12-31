# FFmpeg 声明

Windows 图形界面程序在数据目录内嵌由本项目精简构建的 FFmpeg 9.0.2 可执行文件 `ffmpeg.exe`，用于解码 WAV 以外的音频和视频音轨。该文件由仓库中的 `scripts/build_ffmpeg_slim.py` 从 FFmpeg 9.0.2 官方源码编译，未修改 FFmpeg 源码。

- FFmpeg 版本：9.0.2
- FFmpeg 源码：https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz
- 源码压缩包 SHA-256：8c3850283eb25fa026482078a04051e0be17347b09ef81a0849bec15a96e002e
- 构建工具链：LLVM-MinGW 20261202 UCRT Ubuntu x86_64（Clang 23.1.7，目标 x86_64-w64-mingw32），工具链压缩包 SHA-256：a6e2251b0e80035795726afe6b8f5be7c095826ff28434188ce18c4b82f0802b
- 构建脚本：`scripts/build_ffmpeg_slim.py`。完整 configure 参数、工具链关键文件 SHA-256、产物大小和 SHA-256 写入构建目录的 `build/ffmpeg-slim/manifest.json`
- 许可证：LGPL-2.1-or-later（未启用 GPL 组件、外部编解码库、视频解码、网络或硬件加速）
- 构建配置要点：启用 file/pipe 协议、MOV/MP4/M4A、Matroska/WebM、AVI、MPEG-TS/PS、FLV、OGG、FLAC、MP3、AAC、AC3、EAC3、ASF、WAV、AIFF、W64、CAF、WV、APE、TAK、DTS、MLP、TrueHD 解复用器，AAC、ALAC、MP3、FLAC、Opus、Vorbis、WMA、AC3/EAC3、DTS、MLP/TrueHD、APE、WavPack、TAK、PCM 和 ADPCM 等音频解码器，以及 pcm_f32le 输出和 aresample 滤镜

macOS 图形界面程序内嵌的 `ffmpeg` 由 `scripts/build_ffmpeg_slim_macos.py` 从同一份未修改的源码包编译，使用 Xcode 命令行工具的 Clang，功能集、许可证与上面相同。configure 参数、编译器版本、产物大小和 SHA-256 写入 `build/ffmpeg-slim/macos-<架构>/manifest.json`。

FFmpeg 的完整许可证正文在仓库中为 `assets/LICENSE-LGPL-2.1.txt`，随程序暂存为 `LGPL-2.1.txt`。

图形界面程序只调用随程序内嵌的 FFmpeg。源码开发环境没有内嵌可执行文件时使用系统 PATH 中的 `ffmpeg`，不依赖其他 Python 封装。
