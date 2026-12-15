"""自定义快门声的纯标准库音频处理。

本模块不依赖 Qt，也不依赖 numpy。它负责读取常见 WAV、把选区转成 z8-card-wav
接受的 48 kHz 双声道 16-bit PCM WAV，并处理淡入淡出和峰值归一化。
"""

from __future__ import annotations

import array
import io
import math
import os
import re
import secrets
import shutil
import struct
import subprocess
import sys
import time
import wave
from dataclasses import dataclass
from pathlib import Path

# 相机固件 mark2_import.c 要求的值。
TARGET_SAMPLE_RATE = 48000
TARGET_CHANNELS = 2
TARGET_SAMPLE_BITS = 16
MAX_DURATION_SECONDS = 1.5
MAX_FRAMES = 72000
MAX_PCM_BYTES = 288000
MAX_CONTAINER_BYTES = 524288
MAX_FILENAME_LENGTH = 111

# 首尾各 2 ms 的升余弦淡入淡出，首帧和末帧严格为 0。
FADE_SECONDS = 0.002
MIN_SELECTION_SECONDS = 0.01

# 归一化目标比 0 dBFS 低 0.3 dB，给 16-bit 量化和重建留余量。
TARGET_PEAK_DB = -0.3

CUSTOM_SOUND_DIR_NAME = "CUSTOM_SOUND"
_WINDOWS_FORBIDDEN = set('\\/:*?"<>|')
_WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL"}
_WINDOWS_RESERVED_NUMBERED = re.compile(r"(?:COM|LPT)[1-9]")


class AudioError(ValueError):
    """音频读取、处理或导出失败。"""


@dataclass(frozen=True)
class AudioData:
    """解码后的音频。channels 中每条通道都是 -1 到 1 附近的 float 数组。"""

    path: Path
    sample_rate: int
    channels: tuple[array.array, ...]
    bit_depth: int | None
    format_name: str

    @property
    def channel_count(self) -> int:
        return len(self.channels)

    @property
    def frame_count(self) -> int:
        return len(self.channels[0]) if self.channels else 0

    @property
    def duration(self) -> float:
        if self.sample_rate <= 0:
            return 0.0
        return self.frame_count / self.sample_rate

    @property
    def metadata_text(self) -> str:
        rate = f"{self.sample_rate / 1000:g} kHz"
        if self.channel_count == 1:
            channel = "单声道"
        elif self.channel_count == 2:
            channel = "立体声"
        else:
            channel = f"{self.channel_count} 声道"
        bits = f"{self.bit_depth}-bit {self.format_name}" if self.bit_depth else self.format_name
        return f"{rate} · {channel} · {bits} · {self.duration:.3f} 秒"


@dataclass(frozen=True)
class RenderedClip:
    """处理完成的导出片段。samples 是各声道的 int16 采样。"""

    sample_rate: int
    channels: int
    samples: tuple[array.array, ...]
    peak_db: float | None
    gain_db: float
    fade_seconds: float = FADE_SECONDS

    @property
    def frame_count(self) -> int:
        return len(self.samples[0]) if self.samples else 0

    @property
    def duration(self) -> float:
        return self.frame_count / self.sample_rate if self.sample_rate else 0.0

    @property
    def pcm_bytes(self) -> bytes:
        interleaved = array.array("h")
        frames = self.frame_count
        channel_count = len(self.samples)
        if channel_count == 1:
            interleaved = array.array("h", self.samples[0])
        elif channel_count == 2:
            left, right = self.samples
            interleaved = array.array("h", [0]) * (frames * 2)
            for i in range(frames):
                interleaved[2 * i] = left[i]
                interleaved[2 * i + 1] = right[i]
        else:
            interleaved = array.array("h", [0]) * (frames * channel_count)
            for c in range(channel_count):
                source = self.samples[c]
                for i in range(frames):
                    interleaved[i * channel_count + c] = source[i]
        if sys.byteorder != "little":
            interleaved.byteswap()
        return interleaved.tobytes()

    def to_wav_bytes(self) -> bytes:
        raw = self.pcm_bytes
        if not raw or len(raw) % 4 != 0 or len(raw) > MAX_PCM_BYTES:
            raise AudioError("处理后的音频长度超出 z8-card-wav 的限制")
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as writer:
            writer.setnchannels(TARGET_CHANNELS)
            writer.setsampwidth(TARGET_SAMPLE_BITS // 8)
            writer.setframerate(TARGET_SAMPLE_RATE)
            writer.writeframes(raw)
        result = buffer.getvalue()
        if len(result) > MAX_CONTAINER_BYTES:
            raise AudioError("处理后的 WAV 文件超过 524,288 字节")
        return result


@dataclass(frozen=True)
class ExportResult:
    path: Path
    clip: RenderedClip


def _is_reserved_stem(stem: str) -> bool:
    base = stem.split(".", 1)[0].strip().upper()
    return base in _WINDOWS_RESERVED or bool(_WINDOWS_RESERVED_NUMBERED.fullmatch(base))


def validate_output_filename(name: str) -> str:
    """校验并返回规范文件名：可打印 ASCII、小写 .wav、最多 111 字符。"""
    if not isinstance(name, str):
        raise AudioError("文件名必须是文本")
    cleaned = name.strip()
    if not cleaned:
        raise AudioError("文件名不能为空")
    if len(cleaned) > MAX_FILENAME_LENGTH:
        raise AudioError(f"文件名不能超过 {MAX_FILENAME_LENGTH} 个字符")
    if not cleaned.lower().endswith(".wav"):
        raise AudioError("文件名必须以 .wav 结尾")
    if any(ord(ch) < 32 or ord(ch) > 126 for ch in cleaned):
        raise AudioError("文件名只能使用可打印 ASCII 字符（英文、数字和常见符号）")
    if any(ch in _WINDOWS_FORBIDDEN for ch in cleaned):
        raise AudioError('文件名不能包含路径分隔符或 \\ : * ? " < > | 字符')
    stem = cleaned[:-4]
    if not stem.strip():
        raise AudioError("文件名不能没有名称部分")
    if stem.endswith((" ", ".")):
        raise AudioError("文件名不能在扩展名前以空格或句点结尾")
    if _is_reserved_stem(stem):
        raise AudioError("文件名不能使用 Windows 保留名称")
    return stem + ".wav"


def suggest_filename(source_path: Path | str) -> str:
    """根据输入文件名生成一个 ASCII 安全的默认导出文件名。"""
    stem = Path(source_path).stem
    cleaned = re.sub(r"[^A-Za-z0-9 ._-]+", "_", stem)
    cleaned = re.sub(r"_+", "_", cleaned).strip(" ._-")
    if not cleaned:
        cleaned = "shutter_sound"
    if _is_reserved_stem(cleaned):
        cleaned = "sound_" + cleaned
    max_stem = MAX_FILENAME_LENGTH - 4
    if len(cleaned) > max_stem:
        cleaned = cleaned[:max_stem].rstrip(" ._-") or "shutter_sound"
    return cleaned + ".wav"


def _decode_pcm_samples(
    raw: bytes,
    tag: int,
    bits: int,
    channels: int,
) -> tuple[array.array, ...]:
    if tag == 1:
        if bits == 8:
            values = array.array("B")
            values.frombytes(raw)
            total = len(values)
            return tuple(
                array.array("f", ((values[i] - 128) / 128.0 for i in range(c, total, channels)))
                for c in range(channels)
            )
        if bits == 16:
            values = array.array("h")
            values.frombytes(raw)
            if sys.byteorder != "little":
                values.byteswap()
            total = len(values)
            scale = 1.0 / 32768.0
            return tuple(
                array.array("f", (values[i] * scale for i in range(c, total, channels)))
                for c in range(channels)
            )
        if bits == 32:
            values = array.array("i")
            values.frombytes(raw)
            if sys.byteorder != "little":
                values.byteswap()
            total = len(values)
            scale = 1.0 / 2147483648.0
            return tuple(
                array.array("f", (values[i] * scale for i in range(c, total, channels)))
                for c in range(channels)
            )
        if bits == 24:
            frame_count = len(raw) // (channels * 3)
            result = [array.array("f", [0.0]) * frame_count for _ in range(channels)]
            index = 0
            scale = 1.0 / 8388608.0
            for frame in range(frame_count):
                for c in range(channels):
                    value = raw[index] | (raw[index + 1] << 8) | (raw[index + 2] << 16)
                    if value & 0x800000:
                        value -= 0x1000000
                    result[c][frame] = value * scale
                    index += 3
            return tuple(result)
    elif tag == 3:
        if bits == 32:
            values = array.array("f")
            values.frombytes(raw)
            # WAV 浮点数据是小端；大端主机需要交换字节序。
            if sys.byteorder != "little":
                values.byteswap()
            total = len(values)
            return tuple(
                array.array(
                    "f",
                    ((values[i] if math.isfinite(values[i]) else 0.0) for i in range(c, total, channels)),
                )
                for c in range(channels)
            )
        if bits == 64:
            values = array.array("d")
            values.frombytes(raw)
            if sys.byteorder != "little":
                values.byteswap()
            total = len(values)
            return tuple(
                array.array(
                    "f",
                    ((values[i] if math.isfinite(values[i]) else 0.0) for i in range(c, total, channels)),
                )
                for c in range(channels)
            )
    raise AudioError(f"不支持的 WAV 编码：format={tag}, bits={bits}")


def _decode_wav(path: Path) -> AudioData:
    try:
        file_size = path.stat().st_size
        handle = path.open("rb")
    except OSError as exc:
        raise AudioError(f"无法打开音频文件：{path}（{exc}）") from exc

    with handle:
        header = handle.read(12)
        if len(header) < 12 or header[:4] != b"RIFF" or header[8:12] != b"WAVE":
            raise AudioError("不是有效的 RIFF WAV 文件")
        fmt_chunk: bytes | None = None
        data_offset: int | None = None
        data_size = 0
        chunk_count = 0
        while handle.tell() < file_size:
            if handle.tell() + 8 > file_size:
                break
            chunk_header = handle.read(8)
            if len(chunk_header) < 8:
                break
            chunk_id, chunk_size = struct.unpack("<4sI", chunk_header)
            payload_start = handle.tell()
            chunk_count += 1
            if chunk_count > 4096:
                raise AudioError("WAV 文件包含过多数据块")
            if payload_start + chunk_size > file_size:
                raise AudioError("WAV 文件不完整")
            if chunk_id == b"fmt ":
                if fmt_chunk is not None:
                    raise AudioError("WAV 文件包含重复的 fmt 块")
                if chunk_size < 16 or chunk_size > 4096:
                    raise AudioError("WAV fmt 块大小无效")
                fmt_chunk = handle.read(chunk_size)
            elif chunk_id == b"data":
                if data_offset is not None:
                    raise AudioError("WAV 文件包含重复的 data 块")
                data_offset = payload_start
                data_size = chunk_size
            next_pos = payload_start + chunk_size + (chunk_size & 1)
            next_pos = min(next_pos, file_size)
            handle.seek(next_pos)

        if fmt_chunk is None or data_offset is None:
            raise AudioError("WAV 文件缺少 fmt 或 data 块")
        if data_size <= 0:
            raise AudioError("WAV 数据块为空")

        tag, channels, sample_rate, _byte_rate, _block_align, bits = struct.unpack_from(
            "<HHIIHH", fmt_chunk, 0
        )
        if tag == 0xFFFE:
            if len(fmt_chunk) < 40:
                raise AudioError("WAVE_FORMAT_EXTENSIBLE 的 fmt 块不完整")
            tag = struct.unpack_from("<H", fmt_chunk, 24)[0]
        if channels < 1 or channels > 64:
            raise AudioError(f"不支持的声道数：{channels}")
        if sample_rate < 1 or sample_rate > 1_000_000:
            raise AudioError(f"不支持的采样率：{sample_rate}")
        if not (
            (tag == 1 and bits in (8, 16, 24, 32))
            or (tag == 3 and bits in (32, 64))
        ):
            raise AudioError(f"不支持的 WAV 编码：format={tag}, bits={bits}")
        frame_size = channels * (bits // 8)
        if data_size % frame_size != 0:
            raise AudioError("WAV 数据块长度与声道数或位深不匹配")
        handle.seek(data_offset)
        raw = handle.read(data_size)
        if len(raw) != data_size:
            raise AudioError("WAV 数据块不完整")

    samples = _decode_pcm_samples(raw, tag, bits, channels)
    return AudioData(
        path=path,
        sample_rate=sample_rate,
        channels=samples,
        bit_depth=bits,
        format_name="IEEE Float" if tag == 3 else "PCM",
    )


def _bundled_data_ffmpeg_path() -> Path | None:
    """返回冻结程序数据目录内嵌的精简 FFmpeg 路径。"""
    try:
        from .resources import data_root

        candidate = data_root() / "ffmpeg.exe"
    except Exception:  # noqa: BLE001 - 源码脚本独立导入或资源缺失时回落到其它查找方式
        return None
    return candidate if candidate.is_file() else None


def _package_ffmpeg_path() -> Path | None:
    """返回 imageio-ffmpeg 随包分发的 FFmpeg 可执行文件路径（源码环境回退）。"""
    try:
        import imageio_ffmpeg
        from imageio_ffmpeg._definitions import FNAME_PER_PLATFORM, get_platform
    except ImportError:
        return None
    module_file = getattr(imageio_ffmpeg, "__file__", None)
    if not module_file:
        return None
    binaries = Path(module_file).resolve().parent / "binaries"
    candidates: list[Path] = []
    try:
        preferred = FNAME_PER_PLATFORM.get(get_platform(), "")
    except Exception:  # noqa: BLE001 - 上游平台表异常时继续按目录扫描
        preferred = ""
    if preferred:
        candidates.append(binaries / preferred)
    if binaries.is_dir():
        candidates.extend(sorted(binaries.glob("ffmpeg*")))
    for candidate in candidates:
        if (
            candidate.name
            and candidate.is_file()
            and candidate.suffix.lower() not in (".py", ".md")
        ):
            return candidate
    return None


def find_ffmpeg_executable() -> str | None:
    """优先返回冻结程序内嵌的精简 FFmpeg，其次用开发环境封装或系统 PATH。"""
    data_bundled = _bundled_data_ffmpeg_path()
    if data_bundled is not None:
        return str(data_bundled)
    bundled = _package_ffmpeg_path()
    if bundled is not None:
        return str(bundled)
    try:
        import imageio_ffmpeg

        exe = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001 - 包缺失或查找失败时回落到系统 PATH
        exe = None
    if exe and Path(exe).is_file():
        return str(exe)
    return shutil.which("ffmpeg")


def ffmpeg_version(executable: str | None = None) -> str | None:
    """运行 FFmpeg 的 -version 并返回版本字符串；不可用时返回 None。"""
    exe = executable or find_ffmpeg_executable()
    if not exe:
        return None
    try:
        completed = subprocess.run(
            [exe, "-version"],
            capture_output=True,
            timeout=15,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if completed.returncode != 0:
        return None
    lines = completed.stdout.decode("utf-8", errors="replace").splitlines()
    if not lines:
        return None
    first = lines[0].strip()
    if " version " in first:
        rest = first.split(" version ", 1)[1].strip()
        return rest.split(" ", 1)[0] if rest else None
    return first or None


def _decode_with_ffmpeg(path: Path, *, should_cancel=None) -> AudioData:
    exe = find_ffmpeg_executable()
    if not exe:
        raise AudioError(
            "无法解码这个音频格式：未找到可用的 FFmpeg。请确认程序完整，"
            "或安装系统 ffmpeg 后再试。"
        )
    command = [
        exe,
        "-v",
        "error",
        "-nostdin",
        "-i",
        str(path),
        "-vn",
        "-sn",
        "-dn",
        "-f",
        "f32le",
        "-acodec",
        "pcm_f32le",
        "-ac",
        str(TARGET_CHANNELS),
        "-ar",
        str(TARGET_SAMPLE_RATE),
        "-",
    ]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if should_cancel is None:
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                timeout=120,
                check=False,
                creationflags=flags,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise AudioError(f"调用 ffmpeg 解码失败：{exc}") from exc
        returncode = completed.returncode
        stdout = completed.stdout
        stderr = completed.stderr
    else:
        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=flags,
            )
        except OSError as exc:
            raise AudioError(f"调用 ffmpeg 解码失败：{exc}") from exc
        deadline = time.monotonic() + 120.0
        try:
            while True:
                if should_cancel():
                    process.kill()
                    process.communicate()
                    raise AudioError("操作已取消")
                if time.monotonic() > deadline:
                    process.kill()
                    process.communicate()
                    raise AudioError("调用 ffmpeg 解码超时")
                try:
                    stdout, stderr = process.communicate(timeout=0.15)
                    break
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()
        returncode = process.returncode
    if returncode != 0:
        detail = stderr.decode("utf-8", errors="replace").strip().splitlines()
        reason = detail[-1] if detail else f"退出码 {returncode}"
        raise AudioError(f"无法解码音频：{reason}")
    raw = stdout
    if not raw or len(raw) % 8 != 0:
        raise AudioError("ffmpeg 没有返回有效的双声道音频数据")
    values = array.array("f")
    values.frombytes(raw)
    if sys.byteorder == "big":
        values.byteswap()
    frames = len(values) // 2
    left = array.array("f", [0.0]) * frames
    right = array.array("f", [0.0]) * frames
    for i in range(frames):
        if should_cancel is not None and i % 16384 == 0 and should_cancel():
            raise AudioError("操作已取消")
        value_l = values[2 * i]
        value_r = values[2 * i + 1]
        left[i] = value_l if math.isfinite(value_l) else 0.0
        right[i] = value_r if math.isfinite(value_r) else 0.0
    return AudioData(
        path=path,
        sample_rate=TARGET_SAMPLE_RATE,
        channels=(left, right),
        bit_depth=32,
        format_name="FFmpeg",
    )


def decode_audio(
    path: Path | str,
    *,
    should_cancel=None,
) -> AudioData:
    """读取音频或视频文件。WAV 由内置解析器读取，其它格式调用 FFmpeg。"""
    file_path = Path(path)
    if not file_path.is_file():
        raise AudioError(f"音频文件不存在：{file_path}")
    if should_cancel is not None and should_cancel():
        raise AudioError("操作已取消")
    try:
        with file_path.open("rb") as handle:
            header = handle.read(12)
    except OSError as exc:
        raise AudioError(f"无法读取音频文件：{file_path}（{exc}）") from exc
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WAVE":
        audio = _decode_wav(file_path)
    else:
        audio = _decode_with_ffmpeg(file_path, should_cancel=should_cancel)
    if should_cancel is not None and should_cancel():
        raise AudioError("操作已取消")
    return audio


def compute_peaks(
    audio: AudioData,
    points: int = 1600,
    *,
    start_frame: int | None = None,
    end_frame: int | None = None,
    should_cancel=None,
) -> list[tuple[float, float]]:
    """按段计算波形的最小值和最大值，供自绘波形使用。"""
    if points <= 0:
        raise ValueError("points must be positive")
    frames = audio.frame_count
    if frames <= 0 or not audio.channels:
        return []
    first = 0 if start_frame is None else max(0, min(frames, int(start_frame)))
    last = frames if end_frame is None else max(first, min(frames, int(end_frame)))
    span = last - first
    if span <= 0:
        return []
    count = min(int(points), span)
    peaks: list[tuple[float, float]] = []
    channels = audio.channels
    for bucket in range(count):
        if should_cancel is not None and should_cancel():
            raise AudioError("操作已取消")
        start = first + bucket * span // count
        end = first + (bucket + 1) * span // count
        if end <= start:
            end = min(last, start + 1)
        low = 1.0
        high = -1.0
        for channel in channels:
            for index in range(start, end):
                value = channel[index]
                low = min(low, value)
                high = max(high, value)
        if low > high:
            low = high = 0.0
        peaks.append((low, high))
    return peaks


def _to_stereo(audio: AudioData, start_frame: int, end_frame: int) -> tuple[array.array, array.array]:
    frame_count = end_frame - start_frame
    source_channels = audio.channels
    if len(source_channels) == 1:
        mono = array.array("f", source_channels[0][start_frame:end_frame])
        return mono, array.array("f", mono)
    left = array.array("f", source_channels[0][start_frame:end_frame])
    right = array.array("f", source_channels[1][start_frame:end_frame])
    if len(left) != frame_count:
        left = array.array("f", [0.0]) * frame_count
    if len(right) != frame_count:
        right = array.array("f", [0.0]) * frame_count
    return left, right


def _resample_channel(
    source: array.array,
    source_rate: int,
    target_rate: int,
    target_frames: int,
) -> array.array:
    source_frames = len(source)
    if target_frames <= 0 or source_frames <= 0:
        return array.array("f")
    if source_rate == target_rate:
        if source_frames == target_frames:
            return array.array("f", source)
        result = array.array("f", [0.0]) * target_frames
        limit = min(source_frames, target_frames)
        result[:limit] = source[:limit]
        return result
    result = array.array("f", [0.0]) * target_frames
    step = source_rate / target_rate
    if source_rate > target_rate:
        # 降采样时对每个输出采样覆盖的源区间取平均，减少混叠。
        for i in range(target_frames):
            start = i * step
            end = (i + 1) * step
            low = math.floor(start)
            high = math.ceil(end)
            if high <= low:
                high = low + 1
            low = max(0, min(low, source_frames - 1))
            high = max(low + 1, min(high, source_frames))
            total = 0.0
            for index in range(low, high):
                total += source[index]
            result[i] = total / (high - low)
    else:
        # 升采样使用线性插值。
        for i in range(target_frames):
            position = i * step
            if position >= source_frames - 1:
                result[i] = source[source_frames - 1]
                continue
            index = int(position)
            fraction = position - index
            result[i] = source[index] * (1.0 - fraction) + source[index + 1] * fraction
    return result


def _apply_fade(channel: array.array) -> int:
    frames = len(channel)
    if frames <= 0:
        return 0
    if frames == 1:
        channel[0] = 0.0
        return 1
    fade_frames = min(round(FADE_SECONDS * TARGET_SAMPLE_RATE), frames // 2)
    fade_frames = max(1, fade_frames)
    gains = [
        0.5 - 0.5 * math.cos(math.pi * index / fade_frames)
        for index in range(fade_frames)
    ]
    for index, gain in enumerate(gains):
        channel[index] *= gain
        channel[-1 - index] *= gain
    return fade_frames


def render_clip(
    audio: AudioData,
    start_seconds: float,
    end_seconds: float,
) -> RenderedClip:
    """把选区转换为 48 kHz 双声道 16-bit PCM，并做淡入淡出与峰值归一化。"""
    try:
        start = float(start_seconds)
        end = float(end_seconds)
    except (TypeError, ValueError) as exc:
        raise AudioError("裁剪时间必须是数字") from exc
    if not math.isfinite(start) or not math.isfinite(end):
        raise AudioError("裁剪时间必须是有限数字")
    tolerance = 1e-6
    if start < -tolerance or end <= start:
        raise AudioError("裁剪起点必须小于终点，且不能小于 0")
    if end > audio.duration + tolerance:
        raise AudioError("裁剪终点不能超过音频总时长")
    if end - start > MAX_DURATION_SECONDS + tolerance:
        raise AudioError(f"裁剪范围不能超过 {MAX_DURATION_SECONDS:g} 秒")
    start_frame = max(0, round(start * audio.sample_rate))
    end_frame = min(audio.frame_count, round(end * audio.sample_rate))
    if end_frame <= start_frame:
        raise AudioError("裁剪范围太短，至少需要保留一个采样帧")

    left, right = _to_stereo(audio, start_frame, end_frame)
    selected_frames = end_frame - start_frame
    target_frames = round(selected_frames * TARGET_SAMPLE_RATE / audio.sample_rate)
    target_frames = max(1, min(MAX_FRAMES, target_frames))

    left = _resample_channel(left, audio.sample_rate, TARGET_SAMPLE_RATE, target_frames)
    right = _resample_channel(right, audio.sample_rate, TARGET_SAMPLE_RATE, target_frames)
    actual_frames = min(len(left), len(right))
    left = left[:actual_frames]
    right = right[:actual_frames]

    fade_frames = _apply_fade(left)
    _apply_fade(right)

    peak = 0.0
    for channel in (left, right):
        for value in channel:
            magnitude = abs(value)
            peak = max(peak, magnitude)

    if peak > 1e-7:
        target_linear = 10.0 ** (TARGET_PEAK_DB / 20.0)
        gain = target_linear / peak
        gain_db = 20.0 * math.log10(gain)
    else:
        gain = 1.0
        gain_db = 0.0

    quantized: list[array.array] = []
    max_int = 0
    for channel in (left, right):
        converted = array.array("h", [0]) * len(channel)
        for index, value in enumerate(channel):
            scaled = value * gain
            if scaled > 1.0:
                scaled = 1.0
            elif scaled < -1.0:
                scaled = -1.0
            sample = round(scaled * 32767.0)
            if sample > 32767:
                sample = 32767
            elif sample < -32768:
                sample = -32768
            converted[index] = sample
            magnitude = abs(sample)
            max_int = max(max_int, magnitude)
        quantized.append(converted)

    peak_db = 20.0 * math.log10(max_int / 32767.0) if max_int > 0 else None
    return RenderedClip(
        sample_rate=TARGET_SAMPLE_RATE,
        channels=TARGET_CHANNELS,
        samples=(quantized[0], quantized[1]),
        peak_db=peak_db,
        gain_db=gain_db,
        fade_seconds=fade_frames / TARGET_SAMPLE_RATE if fade_frames else FADE_SECONDS,
    )


def export_clip(
    audio: AudioData,
    start_seconds: float,
    end_seconds: float,
    output_dir: Path | str,
    filename: str,
) -> ExportResult:
    """渲染选区并原子写出到 output_dir/filename。"""
    clean_name = validate_output_filename(filename)
    clip = render_clip(audio, start_seconds, end_seconds)
    payload = clip.to_wav_bytes()
    directory = Path(output_dir)
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        detail = exc.strerror or type(exc).__name__
        raise AudioError(f"无法创建输出文件夹：{detail}") from exc
    target = directory / clean_name
    temp_path = directory / f".{clean_name}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
    try:
        with temp_path.open("xb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, target)
    except OSError as exc:
        detail = exc.strerror or type(exc).__name__
        raise AudioError(f"无法写入导出文件：{detail}") from exc
    finally:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
    return ExportResult(path=target, clip=clip)
