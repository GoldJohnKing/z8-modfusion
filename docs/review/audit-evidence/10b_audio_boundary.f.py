"""F 组实验 f10b：快门声边界输入实验。

对 build/audit-exp-f/media 下的每个输入：
  1. 调用未改动的 z8aio_gui.shutter_audio.decode_audio（peak_points=1600，与界面一致）；
  2. render_clip 取 0 到 min(1.5 s, 时长)；
  3. 自己解析导出 WAV 的 RIFF 结构（不看函数返回值）；
  4. 用 mark2_import.c 的 parse() 逐行移植的 Python 版本模拟相机端是否接受；
  5. 检查采样极值、首末帧、残留临时文件，并记录实际拼出的 ffmpeg 命令行。

用法：uv run python f10b_audio_boundary.py --mode host|slim [--only 子串]
slim 模式把 PATH 里的 ffmpeg 换成 build/audit-exp-f/bin/ffmpeg 包装脚本，脚本只把 -i 后的路径
用 wslpath 转成 Windows 路径后原样转交给 build/ffmpeg-slim/win64/ffmpeg.exe。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from z8aio_gui import shutter_audio as sa  # noqa: E402

MEDIA = HERE / "media"
OUTDIR = HERE / "out"
REAL_POPEN = subprocess.Popen
POPEN_LOG: list[dict] = []


class _RecPopen(REAL_POPEN):
    """记录命令行、pid 和最终退出码，其余行为不变。"""

    def __init__(self, args, *a, **kw):
        self._rec = {
            "argv": [str(x) for x in args] if isinstance(args, (list, tuple)) else str(args),
            "pid": None,
            "returncode": None,
        }
        POPEN_LOG.append(self._rec)
        super().__init__(args, *a, **kw)
        self._rec["pid"] = self.pid

    def poll(self):
        rc = super().poll()
        if rc is not None and self._rec["returncode"] is None:
            self._rec["returncode"] = rc
        return rc

    def wait(self, *a, **kw):
        rc = super().wait(*a, **kw)
        if rc is not None and self._rec["returncode"] is None:
            self._rec["returncode"] = rc
        return rc

    def kill(self):
        self._rec["killed"] = True
        return super().kill()


def _temp_snapshot() -> set[str]:
    names = set()
    for d in {Path(tempfile.gettempdir()), OUTDIR}:
        if d.is_dir():
            for p in d.iterdir():
                if p.name.endswith(".tmp") or "z8modfusion" in p.name or p.name.startswith("."):
                    names.add(str(p))
    return names


def parse_riff(payload: bytes) -> dict:
    """独立解析 RIFF/WAVE 结构。"""
    info = {"file_size": len(payload)}
    if len(payload) < 12:
        info["error"] = "shorter than 12 bytes"
        return info
    info["magic"] = payload[:4].decode("latin-1")
    info["riff_size"] = struct.unpack_from("<I", payload, 4)[0]
    info["riff_size_plus_8"] = info["riff_size"] + 8
    info["riff_size_matches_file"] = info["riff_size"] + 8 == len(payload)
    info["wave"] = payload[8:12].decode("latin-1")
    chunks = []
    pos = 12
    fmt = None
    data = None
    while pos + 8 <= len(payload):
        cid = payload[pos:pos + 4]
        size = struct.unpack_from("<I", payload, pos + 4)[0]
        body_start = pos + 8
        body_end = body_start + size
        pad = size & 1
        entry = {
            "id": cid.decode("latin-1"), "offset": pos, "size": size,
            "declared_end": body_end + pad,
        }
        if body_end + pad > len(payload):
            entry["error"] = "declared size exceeds file"
            chunks.append(entry)
            break
        if cid == b"fmt ":
            tag, ch, rate, br, ba, bits = struct.unpack_from("<HHIIHH", payload, body_start)
            fmt = {"tag": tag, "channels": ch, "sample_rate": rate, "byte_rate": br,
                   "block_align": ba, "bits": bits, "chunk_size": size}
            if size == 18:
                fmt["cb_size"] = struct.unpack_from("<H", payload, body_start + 16)[0]
        elif cid == b"data":
            data = {"offset": body_start, "size": size, "pad_byte": payload[body_end] if pad else None,
                    "pad_is_zero": (payload[body_end] == 0) if pad else None}
        chunks.append(entry)
        pos = body_end + pad
    info["chunks"] = chunks
    info["trailing_bytes"] = len(payload) - pos
    info["fmt"] = fmt
    info["data"] = data
    info["chunk_count"] = len(chunks)
    return info


# ---- mark2_import.c parse() 的逐行移植（M2_* 错误名照搬） ----
M2_PCM_MAX = 288000
M2_FILE_MAX = 524288
M2_SCAN_MAX = 512


def camera_parse(buf: bytes, capacity: int = M2_PCM_MAX) -> dict:
    res = {"status": "M2_OK"}
    pcm = bytearray(capacity)
    info = {"valid_bytes": 0, "play_bytes": 0, "frames": 0, "rate": 0, "channels": 0, "bits": 0}

    def bad(code: str, why: str = ""):
        res["status"] = code
        if why:
            res["why"] = why
        return res

    s = {"pos": 0}

    def exact(n: int) -> bytes | None:
        if s["pos"] + n > len(buf):
            return None
        b = buf[s["pos"]:s["pos"] + n]
        s["pos"] += n
        return b

    total = len(buf)
    if total < 12:
        return bad("M2_CONTAINER", "bytes<12")
    if total > M2_FILE_MAX:
        return bad("M2_LIMIT", "bytes>M2_FILE_MAX")
    head = exact(12)
    if head[:4] != b"RIFF" or head[8:12] != b"WAVE":
        return bad("M2_CONTAINER", "not RIFF/WAVE")
    end = struct.unpack_from("<I", head, 4)[0] + 8
    if end != total or end < 12:
        return bad("M2_CONTAINER", f"RIFF size+8={end} != file bytes {total}")
    seen = 0
    chunks = 0
    data_bytes = 0
    while s["pos"] < end:
        chunks += 1
        if chunks > M2_SCAN_MAX:
            return bad("M2_LIMIT", "chunks>M2_SCAN_MAX")
        if end - s["pos"] < 8:
            return bad("M2_CONTAINER", "chunk header truncated")
        h = exact(8)
        n = struct.unpack("<I", h[4:8])[0]
        padded = n + (n & 1)
        if padded > end - s["pos"]:
            return bad("M2_CONTAINER", "chunk exceeds container")
        cid = h[:4]
        if cid == b"fmt ":
            if seen & 1:
                return bad("M2_DUPLICATE", "fmt")
            seen |= 1
            if n != 16 and n != 18:
                return bad("M2_FORMAT", f"fmt size {n}")
            f = exact(16)
            tag, ch, rate, br, ba, bits = struct.unpack("<HHIIHH", f)
            if not (tag == 1 and ch == 2 and rate == 48000 and br == 192000 and ba == 4 and bits == 16):
                return bad("M2_FORMAT", f"fmt fields tag={tag} ch={ch} rate={rate} br={br} ba={ba} bits={bits}")
            if n == 18:
                cb = struct.unpack("<H", exact(2))[0]
                if cb != 0:
                    return bad("M2_FORMAT", f"cbSize {cb}")
        elif cid == b"data":
            if seen & 2:
                return bad("M2_DUPLICATE", "data")
            seen |= 2
            if not n or (n & 3):
                return bad("M2_FORMAT", f"data size {n} not positive multiple of 4")
            if n > M2_PCM_MAX:
                return bad("M2_LIMIT", "data>M2_PCM_MAX")
            play = ((n + 191) // 192) * 192
            info["play_bytes"] = play
            if play > capacity or play > M2_PCM_MAX:
                return bad("M2_LIMIT", "play_bytes>capacity")
            body = exact(n)
            pcm[:n] = body
            data_bytes = n
        else:
            if exact(n) is None:
                return bad("M2_EOF", "skip short")
        if padded != n:
            if exact(1) is None:
                return bad("M2_EOF", "pad missing")
    if seen != 3:
        return bad("M2_MISSING", f"seen={seen}")
    info["valid_bytes"] = data_bytes
    info["frames"] = data_bytes // 4
    info.update(rate=48000, channels=2, bits=16)
    res["info"] = info
    res["pcm"] = pcm
    return res


def wav_bytes_info(payload: bytes) -> dict:
    """对导出的 WAV 做结构与内容核对。"""
    out = {}
    st = parse_riff(payload)
    out["structure"] = st
    cam = camera_parse(payload)
    pcm = cam.pop("pcm", None)
    out["camera_parse"] = cam
    if st.get("data") and st.get("fmt"):
        n = st["data"]["size"]
        samples = struct.unpack_from("<%dh" % (n // 2), payload, st["data"]["offset"])
        absmax = max(abs(x) for x in samples) if samples else 0
        out["pcm_frames"] = n // 4
        out["pcm_bytes"] = n
        out["max_abs_sample"] = absmax
        out["peak_dbfs"] = round(20 * math.log10(absmax / 32767.0), 4) if absmax else None
        out["first_frame"] = list(samples[:2])
        out["last_frame"] = list(samples[-2:])
        out["first_last_zero"] = samples[0] == 0 and samples[1] == 0 and samples[-1] == 0 and samples[-2] == 0
        out["all_zero"] = absmax == 0
        out["nonzero_samples"] = sum(1 for x in samples if x)
        out["clipped_samples"] = sum(1 for x in samples if x in (-32768, 32767))
    return out


def run_case(path: Path, mode: str, out_dir: Path) -> dict:
    rec: dict = {"case": str(path.relative_to(MEDIA)), "mode": mode, "bytes": path.stat().st_size if path.is_file() else None}
    before = _temp_snapshot()
    POPEN_LOG.clear()
    subprocess.Popen = _RecPopen
    t0 = time.monotonic()
    try:
        audio = sa.decode_audio(path, peak_points=1600)
        rec["decode"] = "OK"
        rec["decode_s"] = round(time.monotonic() - t0, 3)
        rec["duration"] = round(audio.duration, 6)
        rec["sample_rate"] = audio.sample_rate
        rec["channels"] = audio.channel_count
        rec["format_name"] = audio.format_name
        rec["peaks"] = len(audio.peaks) if audio.peaks is not None else None
        if audio.channel_count and audio.frame_count:
            pk = max(abs(v) for ch in audio.channels for v in ch[: min(len(ch), 200000)])
            rec["decoded_peak_sample"] = pk
            if any(not math.isfinite(v) for ch in audio.channels for v in ch[: min(len(ch), 200000)]):
                rec["decoded_nonfinite"] = True
        sel_end = min(1.5, audio.duration)
        t1 = time.monotonic()
        try:
            clip = sa.render_clip(audio, 0.0, sel_end)
            payload = clip.to_wav_bytes()
            rec["render"] = "OK"
            rec["render_s"] = round(time.monotonic() - t1, 3)
            rec["clip"] = {"frames": clip.frame_count, "peak_db": clip.peak_db, "gain_db": round(clip.gain_db, 4),
                           "fade_seconds": clip.fade_seconds, "selection": [0.0, round(sel_end, 6)]}
            rec["wav"] = wav_bytes_info(payload)
            # 再走一遍 export_clip（含文件名校验、原子写）
            name = "case.wav"
            res = sa.export_clip(audio, 0.0, sel_end, out_dir, name)
            on_disk = res.path.read_bytes()
            rec["export_file"] = {"path": str(res.path.relative_to(HERE)), "bytes": len(on_disk),
                                  "same_as_payload": on_disk == payload}
        except sa.AudioError as exc:
            rec["render"] = f"AudioError: {exc}"
        except Exception as exc:  # noqa: BLE001
            rec["render"] = f"{type(exc).__name__}: {exc}"
            rec["render_traceback"] = traceback.format_exc()[-600:]
    except sa.AudioError as exc:
        rec["decode"] = f"AudioError: {exc}"
        rec["decode_s"] = round(time.monotonic() - t0, 3)
    except Exception as exc:  # noqa: BLE001
        rec["decode"] = f"{type(exc).__name__}: {exc}"
        rec["decode_traceback"] = traceback.format_exc()[-600:]
        rec["decode_s"] = round(time.monotonic() - t0, 3)
    finally:
        subprocess.Popen = REAL_POPEN
    rec["total_s"] = round(time.monotonic() - t0, 3)
    rec["ffmpeg_calls"] = list(POPEN_LOG)
    rec["temp_leftovers"] = sorted(p for p in _temp_snapshot() - before if not p.endswith("case.wav"))
    return rec


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("host", "slim"), required=True)
    ap.add_argument("--only", default=None)
    ap.add_argument("--media", default=None, help="替换素材目录（用于 Windows 盘符路径实验）")
    ap.add_argument("--log", default=None, help="输出 jsonl 文件名")
    args = ap.parse_args()
    global MEDIA
    if args.media:
        MEDIA = Path(args.media).resolve()
    if args.mode == "slim":
        bin_dir = HERE / "bin"
        bin_dir.mkdir(exist_ok=True)
        wrapper = bin_dir / "ffmpeg"
        wrapper.write_text(
            "#!/bin/bash\n"
            "# F 组实验包装：只把 -i 后面的输入路径翻译成 Windows 路径，其余参数原样转交。\n"
            "exe=/tmp/opencode/f_ff/ffmpeg.exe\n"
            "args=(); prev=0\n"
            "while [ $# -gt 0 ]; do\n"
            "  a=\"$1\"\n"
            "  if [ \"$prev\" = 1 ]; then a=\"$(wslpath -w \"$a\")\"; prev=0; fi\n"
            "  if [ \"$a\" = \"-i\" ]; then prev=1; fi\n"
            "  args+=(\"$a\"); shift\n"
            "done\n"
            "exec \"$exe\" \"${args[@]}\"\n",
            encoding="utf-8",
        )
        wrapper.chmod(0o755)
        os.environ["PATH"] = f"{bin_dir}:{os.environ['PATH']}"
    out_dir = OUTDIR / args.mode
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    which = shutil.which("ffmpeg")
    ver = sa.ffmpeg_version(which)
    print(f"# mode={args.mode} which={which} version={ver}", file=sys.stderr)
    files = sorted(p for p in MEDIA.rglob("*") if p.is_file())
    if args.only:
        files = [p for p in files if args.only in str(p)]
    results = []
    log_path = HERE / (args.log or f"f10b_{args.mode}.jsonl")
    with log_path.open("w", encoding="utf-8") as log:
        for p in files:
            rec = run_case(p, args.mode, out_dir)
            results.append(rec)
            log.write(json.dumps(rec, ensure_ascii=False) + "\n")
            dec = rec.get("decode")
            ren = rec.get("render")
            wav = rec.get("wav") or {}
            cam = (wav.get("camera_parse") or {}).get("status")
            print(f"{rec['case']:<50} decode={dec!s:.70} render={ren!s:.40} camera={cam} "
                  f"peak_db={wav.get('peak_dbfs')} t={rec['total_s']}s", file=sys.stderr)
    print(f"wrote {log_path} ({len(results)} cases)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())