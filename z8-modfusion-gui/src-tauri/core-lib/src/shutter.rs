//! Custom shutter sound workbench: FFmpeg sidecar decode, downsampled peaks,
//! 48 kHz / 2ch / 16-bit PCM WAV rendering (2 ms raised-cosine fade, -0.3 dBFS peak norm).

use std::{
    f64::consts::PI,
    fs::{self, File},
    io::{BufWriter, Read, Seek, SeekFrom, Write},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{
        atomic::{AtomicBool, Ordering},
        Arc, Mutex,
    },
};

use serde::Serialize;

use crate::appledouble::remove_sidecar;

pub const TARGET_SAMPLE_RATE: u32 = 48_000;
pub const TARGET_CHANNELS: u16 = 2;
pub const TARGET_BITS: u16 = 16;
pub const MIN_SELECTION_SECS: f64 = 0.15;
pub const MAX_SELECTION_SECS: f64 = 1.50;
pub const FADE_SECS: f64 = 0.002;
pub const TARGET_PEAK_DB: f64 = -0.3;
pub const MAX_CONTAINER_BYTES: usize = 524_288;
pub const MAX_FILENAME_LEN: usize = 111;
pub const PEAK_BUCKETS: usize = 3_000;
pub const MAX_DECODED_SECS: u64 = 30 * 60;
pub const MAX_DECODED_FRAMES: u64 = MAX_DECODED_SECS * TARGET_SAMPLE_RATE as u64;
pub const CUSTOM_SOUND_DIR_NAME: &str = "CUSTOM_SOUND";

const WINDOWS_RESERVED: &[&str] = &[
    "CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8",
    "COM9", "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
];

#[derive(Debug, Clone, Serialize)]
pub struct ShutterImportResult {
    pub session_id: String,
    pub file_name: String,
    pub suggested_export_name: String,
    pub duration_sec: f64,
    pub sample_rate: u32,
    pub channels: u16,
    /// Downsampled peak envelope (<= 3000 buckets, normalized 0.0..=1.0).
    pub peaks: Vec<f32>,
}

#[derive(Debug, Clone, Serialize)]
pub struct ShutterExportResult {
    pub output_path: String,
    pub filename: String,
    pub size_bytes: usize,
    pub duration_sec: f64,
    pub peak_db: f64,
}

#[derive(Debug, Clone, Serialize)]
pub struct ShutterImportProgress {
    pub percent: f32,
    pub message: String,
}

#[derive(Debug)]
struct ActiveSession {
    id: String,
    pcm_path: PathBuf,
    total_frames: u64,
}

impl Drop for ActiveSession {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.pcm_path);
    }
}

#[derive(Default)]
pub struct ShutterManager {
    session: Mutex<Option<ActiveSession>>,
    active_child: Mutex<Option<Child>>,
    pub cancel_flag: Arc<AtomicBool>,
}

impl ShutterManager {
    pub fn cancel_import(&self) {
        self.cancel_flag.store(true, Ordering::SeqCst);
        if let Ok(mut guard) = self.active_child.lock() {
            if let Some(child) = guard.as_mut() {
                let _ = child.kill();
            }
        }
    }

    pub fn import_media<F>(
        &self,
        ffmpeg_bin: &Path,
        input_path: &Path,
        mut on_progress: F,
    ) -> Result<ShutterImportResult, String>
    where
        F: FnMut(ShutterImportProgress),
    {
        if !input_path.is_file() {
            return Err(format!("找不到音频或视频文件: {}", input_path.display()));
        }

        self.cancel_flag.store(false, Ordering::SeqCst);
        let file_name = input_path
            .file_name()
            .map(|n| n.to_string_lossy().into_owned())
            .unwrap_or_else(|| "shutter.wav".into());

        on_progress(ShutterImportProgress {
            percent: 5.0,
            message: format!("正在启动 FFmpeg 解码 {file_name}…"),
        });

        let mut cmd = Command::new(ffmpeg_bin);
        cmd.args([
            "-v", "error", "-nostdin", "-i",
        ])
        .arg(input_path)
        .args([
            "-vn",
            "-ac",
            "2",
            "-ar",
            "48000",
            "-f",
            "f32le",
            "pipe:1",
        ])
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());

        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            cmd.creation_flags(CREATE_NO_WINDOW);
        }

        let mut child = cmd
            .spawn()
            .map_err(|e| format!("无法启动 FFmpeg ({}): {e}", ffmpeg_bin.display()))?;

        let mut stdout = child
            .stdout
            .take()
            .ok_or_else(|| "无法读取 FFmpeg 输出流。".to_string())?;

        // Register child handle so cancel_import() can kill it immediately
        {
            let mut guard = self.active_child.lock().unwrap();
            *guard = Some(child);
        }

        let tmp_dir = std::env::temp_dir().join("z8-modfusion-shutter");
        fs::create_dir_all(&tmp_dir)
            .map_err(|e| format!("创建临时音频目录失败: {e}"))?;
        let session_id = format!(
            "shutter-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap_or_default()
                .as_millis()
        );
        let pcm_path = tmp_dir.join(format!("{session_id}.f32"));

        let decode_result = (|| -> Result<(u64, Vec<f32>), String> {
            let pcm_file = File::create(&pcm_path)
                .map_err(|e| format!("创建临时 PCM 文件失败: {e}"))?;
            let mut writer = BufWriter::with_capacity(256 * 1024, pcm_file);

            // Read 64 KiB chunks (8192 stereo f32 frames per chunk)
            let mut buf = vec![0u8; 64 * 1024];
            let mut leftover = Vec::new();
            let mut total_frames: u64 = 0;
            // Collect coarse peak samples per 2048 frames, then resample to <= PEAK_BUCKETS
            const COARSE_STRIDE: usize = 2048;
            let mut coarse_peaks: Vec<f32> = Vec::new();
            let mut bucket_max: f32 = 0.0;
            let mut bucket_count: usize = 0;

            loop {
                if self.cancel_flag.load(Ordering::Relaxed) {
                    return Err("CANCELLED".into());
                }
                let n = stdout
                    .read(&mut buf)
                    .map_err(|e| format!("读取 FFmpeg 解码流失败: {e}"))?;
                if n == 0 {
                    break;
                }

                let slice = if leftover.is_empty() {
                    &buf[..n]
                } else {
                    leftover.extend_from_slice(&buf[..n]);
                    &leftover[..]
                };

                let usable = (slice.len() / 8) * 8; // 8 bytes per stereo f32 frame
                if usable > 0 {
                    writer
                        .write_all(&slice[..usable])
                        .map_err(|e| format!("写入临时 PCM 失败: {e}"))?;

                    let frames_in_chunk = (usable / 8) as u64;
                    total_frames += frames_in_chunk;
                    if total_frames > MAX_DECODED_FRAMES {
                        return Err("音轨超过 30 分钟上限，请先裁短后再导入。".into());
                    }

                    for frame_bytes in slice[..usable].chunks_exact(8) {
                        let l = f32::from_le_bytes(frame_bytes[0..4].try_into().unwrap()).abs();
                        let r = f32::from_le_bytes(frame_bytes[4..8].try_into().unwrap()).abs();
                        let amp = l.max(r);
                        if amp > bucket_max {
                            bucket_max = amp;
                        }
                        bucket_count += 1;
                        if bucket_count >= COARSE_STRIDE {
                            coarse_peaks.push(bucket_max.min(1.0));
                            bucket_max = 0.0;
                            bucket_count = 0;
                        }
                    }

                    // Smooth progress indicator (asymptotic up to 92% since stream duration may be unknown)
                    let secs = total_frames as f32 / TARGET_SAMPLE_RATE as f32;
                    let pct = (10.0 + (secs / (secs + 12.0)) * 82.0).min(92.0);
                    on_progress(ShutterImportProgress {
                        percent: pct,
                        message: format!("正在后台提取音轨（已解码 {secs:.1} 秒）…"),
                    });
                }

                if leftover.is_empty() {
                    if usable < n {
                        leftover.extend_from_slice(&buf[usable..n]);
                    }
                } else {
                    let rem = slice[usable..].to_vec();
                    leftover = rem;
                }
            }

            if bucket_count > 0 {
                coarse_peaks.push(bucket_max.min(1.0));
            }
            writer
                .flush()
                .map_err(|e| format!("刷新临时 PCM 失败: {e}"))?;

            Ok((total_frames, downsample_peaks(&coarse_peaks, PEAK_BUCKETS)))
        })();

        // Reap FFmpeg child process
        let status_opt = {
            let mut guard = self.active_child.lock().unwrap();
            if let Some(mut child) = guard.take() {
                if decode_result.is_err() {
                    let _ = child.kill();
                }
                child.wait_with_output().ok()
            } else {
                None
            }
        };

        let (total_frames, peaks) = match decode_result {
            Ok(v) => v,
            Err(err) => {
                let _ = fs::remove_file(&pcm_path);
                return Err(err);
            }
        };

        if let Some(output) = status_opt {
            if !output.status.success() {
                let _ = fs::remove_file(&pcm_path);
                let stderr = String::from_utf8_lossy(&output.stderr).trim().to_string();
                return Err(if stderr.is_empty() {
                    "FFmpeg 解码失败，请确认文件包含有效音轨。".into()
                } else {
                    format!("FFmpeg 解码失败: {stderr}")
                });
            }
        }

        if total_frames == 0 {
            let _ = fs::remove_file(&pcm_path);
            return Err("未在文件中检测到有效音频流。".into());
        }

        let duration_sec = total_frames as f64 / TARGET_SAMPLE_RATE as f64;
        {
            let mut guard = self.session.lock().unwrap();
            *guard = Some(ActiveSession {
                id: session_id.clone(),
                pcm_path,
                total_frames,
            });
        }

        on_progress(ShutterImportProgress {
            percent: 100.0,
            message: "音轨解码完成".into(),
        });

        Ok(ShutterImportResult {
            session_id,
            suggested_export_name: suggest_wav_filename(&file_name),
            file_name,
            duration_sec,
            sample_rate: TARGET_SAMPLE_RATE,
            channels: TARGET_CHANNELS,
            peaks,
        })
    }

    /// Render the selected time range into an in-memory 48 kHz / 2ch / 16-bit WAV (max ~288 KB).
    pub fn render_session_clip(
        &self,
        session_id: &str,
        start_sec: f64,
        end_sec: f64,
    ) -> Result<(Vec<u8>, f64, f64), String> {
        let (pcm_path, total_frames) = {
            let guard = self.session.lock().unwrap();
            let sess = guard
                .as_ref()
                .ok_or_else(|| "尚未导入音频文件。".to_string())?;
            if sess.id != session_id {
                return Err("音频会话已过期，请重新导入。".into());
            }
            (sess.pcm_path.clone(), sess.total_frames)
        };

        let samples = read_pcm_slice(&pcm_path, total_frames, start_sec, end_sec)?;
        render_wav_bytes(&samples)
    }

    pub fn export_session_clip(
        &self,
        session_id: &str,
        start_sec: f64,
        end_sec: f64,
        raw_filename: &str,
        target_root: &Path,
    ) -> Result<ShutterExportResult, String> {
        let filename = sanitize_wav_filename(raw_filename)?;
        let (wav_bytes, duration_sec, peak_db) =
            self.render_session_clip(session_id, start_sec, end_sec)?;

        let out_dir = target_root.join(CUSTOM_SOUND_DIR_NAME);
        fs::create_dir_all(&out_dir)
            .map_err(|e| format!("创建 CUSTOM_SOUND 目录失败: {e}"))?;

        let dest = out_dir.join(&filename);
        let tmp = out_dir.join(format!("{filename}.z8aio-tmp"));
        {
            let mut f = File::create(&tmp)
                .map_err(|e| format!("创建临时导出文件失败: {e}"))?;
            f.write_all(&wav_bytes)
                .and_then(|_| f.sync_all())
                .map_err(|e| {
                    let _ = fs::remove_file(&tmp);
                    format!("写入 WAV 文件失败: {e}")
                })?;
        }
        if dest.exists() {
            let _ = fs::remove_file(&dest);
        }
        fs::rename(&tmp, &dest).map_err(|e| {
            let _ = fs::remove_file(&tmp);
            format!("保存 WAV 文件失败: {e}")
        })?;
        remove_sidecar(&dest);
        remove_sidecar(&out_dir);

        Ok(ShutterExportResult {
            output_path: dest.to_string_lossy().into_owned(),
            filename,
            size_bytes: wav_bytes.len(),
            duration_sec,
            peak_db,
        })
    }
}

pub fn downsample_peaks(coarse: &[f32], max_buckets: usize) -> Vec<f32> {
    if coarse.is_empty() || max_buckets == 0 {
        return Vec::new();
    }
    if coarse.len() <= max_buckets {
        return coarse.to_vec();
    }
    let mut out = Vec::with_capacity(max_buckets);
    for i in 0..max_buckets {
        let start = (i * coarse.len()) / max_buckets;
        let end = (((i + 1) * coarse.len()) / max_buckets).max(start + 1).min(coarse.len());
        let mut peak = 0.0f32;
        for &v in &coarse[start..end] {
            if v > peak {
                peak = v;
            }
        }
        out.push(peak);
    }
    out
}

fn read_pcm_slice(
    pcm_path: &Path,
    total_frames: u64,
    start_sec: f64,
    end_sec: f64,
) -> Result<Vec<[f32; 2]>, String> {
    if !start_sec.is_finite() || !end_sec.is_finite() || start_sec < 0.0 || end_sec <= start_sec {
        return Err("选区起止时间无效。".into());
    }
    let sel_dur = end_sec - start_sec;
    if sel_dur < MIN_SELECTION_SECS - 1e-4 {
        return Err(format!("选区时长不能短于 {MIN_SELECTION_SECS:.2} 秒。"));
    }
    if sel_dur > MAX_SELECTION_SECS + 1e-4 {
        return Err(format!("选区时长不能超过 {MAX_SELECTION_SECS:.2} 秒。"));
    }

    let start_frame = ((start_sec * TARGET_SAMPLE_RATE as f64).round() as u64).min(total_frames);
    let max_frames = (MAX_SELECTION_SECS * TARGET_SAMPLE_RATE as f64).round() as u64;
    let end_frame = ((end_sec * TARGET_SAMPLE_RATE as f64).round() as u64)
        .min(total_frames)
        .min(start_frame + max_frames);

    if end_frame <= start_frame {
        return Err("选区超出音频总时长。".into());
    }
    let frame_count = (end_frame - start_frame) as usize;

    let mut file = File::open(pcm_path)
        .map_err(|e| format!("读取临时 PCM 失败: {e}"))?;
    file.seek(SeekFrom::Start(start_frame * 8))
        .map_err(|e| format!("定位临时 PCM 失败: {e}"))?;

    let mut raw = vec![0u8; frame_count * 8];
    file.read_exact(&mut raw)
        .map_err(|e| format!("读取选区 PCM 失败: {e}"))?;

    let mut out = Vec::with_capacity(frame_count);
    for chunk in raw.chunks_exact(8) {
        let l = f32::from_le_bytes(chunk[0..4].try_into().unwrap());
        let r = f32::from_le_bytes(chunk[4..8].try_into().unwrap());
        out.push([l, r]);
    }
    Ok(out)
}

/// Apply 2 ms raised-cosine fade-in/out and -0.3 dBFS peak normalization, then encode 48 kHz/2ch/16-bit WAV.
pub fn render_wav_bytes(frames: &[[f32; 2]]) -> Result<(Vec<u8>, f64, f64), String> {
    if frames.is_empty() {
        return Err("选区为空，无法生成 WAV。".into());
    }
    let max_frames = (MAX_SELECTION_SECS * TARGET_SAMPLE_RATE as f64).round() as usize;
    if frames.len() > max_frames {
        return Err(format!("选区帧数超过 1.50 秒上限（{} > {max_frames}）。", frames.len()));
    }

    let mut buf: Vec<[f64; 2]> = frames
        .iter()
        .map(|&[l, r]| [l as f64, r as f64])
        .collect();

    // 2 ms raised-cosine fade-in & fade-out with strictly 0.0 on first & last frame
    let n = buf.len();
    let fade_frames = ((FADE_SECS * TARGET_SAMPLE_RATE as f64).round() as usize).min(n / 2);
    if fade_frames >= 1 {
        for i in 0..fade_frames {
            let gain = if fade_frames == 1 {
                0.0
            } else {
                0.5 * (1.0 - (PI * (i as f64) / ((fade_frames - 1) as f64)).cos())
            };
            buf[i][0] *= gain;
            buf[i][1] *= gain;
            buf[n - 1 - i][0] *= gain;
            buf[n - 1 - i][1] *= gain;
        }
        buf[0] = [0.0, 0.0];
        buf[n - 1] = [0.0, 0.0];
    }

    // Peak normalize to -0.3 dBFS
    let mut peak = 0.0f64;
    for &[l, r] in &buf {
        peak = peak.max(l.abs()).max(r.abs());
    }
    let target_linear = 10.0f64.powf(TARGET_PEAK_DB / 20.0);
    let gain = if peak > 1e-9 { target_linear / peak } else { 1.0 };

    let mut pcm_bytes = Vec::with_capacity(n * 4);
    let mut final_peak = 0.0f64;
    for &[l, r] in &buf {
        for sample in [l * gain, r * gain] {
            let clamped = sample.clamp(-1.0, 1.0);
            let q = (clamped * 32767.0).round().clamp(-32768.0, 32767.0) as i16;
            final_peak = final_peak.max((q as f64).abs() / 32767.0);
            pcm_bytes.extend_from_slice(&q.to_le_bytes());
        }
    }

    let data_size = pcm_bytes.len() as u32;
    let riff_size = 36u32 + data_size;
    let total_size = 44 + pcm_bytes.len();
    if total_size > MAX_CONTAINER_BYTES {
        return Err(format!(
            "WAV 体积超过相机上限 ({total_size} > {MAX_CONTAINER_BYTES} 字节)。"
        ));
    }

    let mut wav = Vec::with_capacity(total_size);
    wav.extend_from_slice(b"RIFF");
    wav.extend_from_slice(&riff_size.to_le_bytes());
    wav.extend_from_slice(b"WAVE");
    wav.extend_from_slice(b"fmt ");
    wav.extend_from_slice(&16u32.to_le_bytes()); // PCM fmt chunk size
    wav.extend_from_slice(&1u16.to_le_bytes()); // PCM format
    wav.extend_from_slice(&TARGET_CHANNELS.to_le_bytes());
    wav.extend_from_slice(&TARGET_SAMPLE_RATE.to_le_bytes());
    let byte_rate = TARGET_SAMPLE_RATE * (TARGET_CHANNELS as u32) * (TARGET_BITS as u32 / 8);
    let block_align = TARGET_CHANNELS * (TARGET_BITS / 8);
    wav.extend_from_slice(&byte_rate.to_le_bytes());
    wav.extend_from_slice(&block_align.to_le_bytes());
    wav.extend_from_slice(&TARGET_BITS.to_le_bytes());
    wav.extend_from_slice(b"data");
    wav.extend_from_slice(&data_size.to_le_bytes());
    wav.extend_from_slice(&pcm_bytes);

    let duration_sec = n as f64 / TARGET_SAMPLE_RATE as f64;
    let peak_db = if final_peak > 1e-9 {
        20.0 * final_peak.log10()
    } else {
        -120.0
    };
    Ok((wav, duration_sec, peak_db))
}

pub fn suggest_wav_filename(input_name: &str) -> String {
    let stem = Path::new(input_name)
        .file_stem()
        .map(|s| s.to_string_lossy().into_owned())
        .unwrap_or_else(|| "shutter".into());
    sanitize_wav_filename(&stem).unwrap_or_else(|_| "shutter.wav".into())
}

pub fn sanitize_wav_filename(raw: &str) -> Result<String, String> {
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return Err("导出文件名不能为空。".into());
    }
    let without_ext = if trimmed.to_ascii_lowercase().ends_with(".wav") {
        &trimmed[..trimmed.len() - 4]
    } else {
        trimmed
    };
    let mut cleaned: String = without_ext
        .chars()
        .map(|c| {
            if matches!(c, '\\' | '/' | ':' | '*' | '?' | '"' | '<' | '>' | '|') || c.is_control()
            {
                '_'
            } else {
                c
            }
        })
        .collect();
    cleaned = cleaned.trim().trim_end_matches('.').to_string();
    if cleaned.is_empty() {
        cleaned = "shutter".into();
    }
    if WINDOWS_RESERVED.contains(&cleaned.to_ascii_uppercase().as_str()) {
        cleaned = format!("{cleaned}_clip");
    }
    // Enforce <= MAX_FILENAME_LEN bytes/chars including ".wav"
    let max_stem = MAX_FILENAME_LEN - 4;
    while cleaned.len() > max_stem {
        cleaned.pop();
    }
    Ok(format!("{cleaned}.wav"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn renders_exact_48khz_stereo_16bit_wav_with_fade_and_norm() {
        // 0.5 seconds of constant 0.25 amplitude stereo signal
        let n = 24_000;
        let frames = vec![[0.25f32, -0.25f32]; n];
        let (wav, dur, peak_db) = render_wav_bytes(&frames).unwrap();

        assert!((dur - 0.5).abs() < 1e-6);
        assert!((peak_db - (-0.3)).abs() < 0.05, "peak_db={peak_db}");
        assert_eq!(&wav[0..4], b"RIFF");
        assert_eq!(&wav[8..12], b"WAVE");
        assert_eq!(u16::from_le_bytes(wav[22..24].try_into().unwrap()), 2);
        assert_eq!(u32::from_le_bytes(wav[24..28].try_into().unwrap()), 48_000);
        assert_eq!(u16::from_le_bytes(wav[34..36].try_into().unwrap()), 16);
        assert_eq!(wav.len(), 44 + n * 4);

        // First & last frames strictly 0 due to 2ms raised-cosine fade
        assert_eq!(i16::from_le_bytes(wav[44..46].try_into().unwrap()), 0);
        assert_eq!(i16::from_le_bytes(wav[46..48].try_into().unwrap()), 0);
        let last = wav.len() - 4;
        assert_eq!(i16::from_le_bytes(wav[last..last + 2].try_into().unwrap()), 0);
        assert_eq!(i16::from_le_bytes(wav[last + 2..last + 4].try_into().unwrap()), 0);
    }

    #[test]
    fn rejects_over_1_5_seconds_and_sanitizes_windows_names() {
        let too_long = vec![[0.1f32, 0.1f32]; 72_001];
        assert!(render_wav_bytes(&too_long).is_err());

        assert_eq!(sanitize_wav_filename("CON").unwrap(), "CON_clip.wav");
        assert_eq!(sanitize_wav_filename("my:bad*name?.wav").unwrap(), "my_bad_name_.wav");
        let long_name = "a".repeat(200);
        assert!(sanitize_wav_filename(&long_name).unwrap().len() <= MAX_FILENAME_LEN);
    }

    #[test]
    fn downsamples_peaks_to_target_bucket_count() {
        let coarse: Vec<f32> = (0..10_000).map(|i| (i % 100) as f32 / 100.0).collect();
        let down = downsample_peaks(&coarse, 3_000);
        assert_eq!(down.len(), 3_000);
        assert!(down.iter().all(|&v| (0.0..=1.0).contains(&v)));
    }
}
