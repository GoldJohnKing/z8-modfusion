//! Self-contained single-file executable bundle reader/extractor (Z8MBNDL1 / Z8MFOOT1).
//!
//! At build time, a zlib-compressed archive of `resources/` and `ffmpeg.exe` is appended to the
//! Windows PE executable followed by a 56-byte footer:
//!   [payload_offset: u64 LE][payload_len: u64 LE][payload_sha256: 32 bytes][magic: b"Z8MFOOT1"]
//!
//! At runtime, the executable checks its footer once and extracts into a content-addressed cache
//! directory (`%LOCALAPPDATA%/Z8ModFusion/bundle-<sha16>/`). Subsequent launches hit the cache
//! with zero extraction overhead.

use std::{
    fs::{self, File},
    io::{Read, Seek, SeekFrom, Write},
    path::{Path, PathBuf},
};

use flate2::read::ZlibDecoder;
use sha2::{Digest, Sha256};

pub const BUNDLE_MAGIC: &[u8; 8] = b"Z8MBNDL1";
pub const FOOTER_MAGIC: &[u8; 8] = b"Z8MFOOT1";
pub const FOOTER_LEN: u64 = 56;
pub const MAX_UNCOMPRESSED_BUNDLE: usize = 256 * 1024 * 1024;
const READY_MARKER: &str = ".ready";
const BUNDLE_DIR_PREFIX: &str = "bundle-";

#[derive(Debug, Clone)]
pub struct ExtractedBundle {
    pub root_dir: PathBuf,
    pub resource_dir: PathBuf,
    pub ffmpeg_bin: PathBuf,
    pub payload_sha256: String,
    pub cache_hit: bool,
}

#[derive(Debug, Clone)]
struct Footer {
    payload_offset: u64,
    payload_len: u64,
    payload_sha256: [u8; 32],
}

fn read_footer(file: &mut File) -> Result<Option<Footer>, String> {
    let file_len = file
        .metadata()
        .map_err(|e| format!("无法读取程序文件信息: {e}"))?
        .len();
    if file_len < FOOTER_LEN {
        return Ok(None);
    }
    file.seek(SeekFrom::End(-(FOOTER_LEN as i64)))
        .map_err(|e| format!("定位内嵌资源尾标失败: {e}"))?;
    let mut buf = [0u8; FOOTER_LEN as usize];
    file.read_exact(&mut buf)
        .map_err(|e| format!("读取内嵌资源尾标失败: {e}"))?;
    if &buf[48..56] != FOOTER_MAGIC {
        return Ok(None);
    }
    let payload_offset = u64::from_le_bytes(buf[0..8].try_into().unwrap());
    let payload_len = u64::from_le_bytes(buf[8..16].try_into().unwrap());
    let mut payload_sha256 = [0u8; 32];
    payload_sha256.copy_from_slice(&buf[16..48]);

    let expected_end = payload_offset
        .checked_add(payload_len)
        .and_then(|v| v.checked_add(FOOTER_LEN))
        .ok_or_else(|| "内嵌资源尾标偏移溢出。".to_string())?;
    if expected_end != file_len || payload_len == 0 {
        return Err(format!(
            "内嵌资源尾标长度与程序文件不符（预期 {expected_end}，实际 {file_len}）。"
        ));
    }
    Ok(Some(Footer {
        payload_offset,
        payload_len,
        payload_sha256,
    }))
}

fn safe_relative_join(root: &Path, rel: &str) -> Result<PathBuf, String> {
    if rel.is_empty() || rel.starts_with('/') || rel.contains('\\') || rel.contains(':') {
        return Err(format!("内嵌资源路径非法: {rel}"));
    }
    let mut out = root.to_path_buf();
    for part in rel.split('/') {
        if part.is_empty() || part == "." || part == ".." {
            return Err(format!("内嵌资源路径包含非法片段: {rel}"));
        }
        out.push(part);
    }
    Ok(out)
}

fn hex_lower(bytes: &[u8]) -> String {
    let mut s = String::with_capacity(bytes.len() * 2);
    for &b in bytes {
        use std::fmt::Write;
        let _ = write!(&mut s, "{b:02x}");
    }
    s
}

pub fn default_cache_base() -> PathBuf {
    std::env::var_os("LOCALAPPDATA")
        .map(PathBuf::from)
        .unwrap_or_else(std::env::temp_dir)
        .join("Z8ModFusion")
}

/// Remove older `bundle-*` cache directories other than `keep_name`.
pub fn cleanup_stale_bundle_caches(cache_base: &Path, keep_name: &str) {
    if let Ok(entries) = fs::read_dir(cache_base) {
        for entry in entries.flatten() {
            let p = entry.path();
            if let Some(name) = p.file_name().and_then(|n| n.to_str()) {
                if name.starts_with(BUNDLE_DIR_PREFIX) && name != keep_name && p.is_dir() {
                    let _ = fs::remove_dir_all(&p);
                }
            }
        }
    }
}

/// Inspect `exe_path`; if an embedded `Z8MFOOT1` bundle is attached, verify and extract it
/// (using content-addressed cache under `cache_base`). Returns `Ok(None)` if running an
/// unbundled development binary.
pub fn ensure_extracted_from_exe(
    exe_path: &Path,
    cache_base: &Path,
) -> Result<Option<ExtractedBundle>, String> {
    let mut file = File::open(exe_path)
        .map_err(|e| format!("无法打开程序文件 {}: {e}", exe_path.display()))?;
    let Some(footer) = read_footer(&mut file)? else {
        return Ok(None);
    };

    let sha_hex = hex_lower(&footer.payload_sha256);
    let dir_name = format!("{BUNDLE_DIR_PREFIX}{}", &sha_hex[..16]);
    let target_dir = cache_base.join(&dir_name);
    let ready_path = target_dir.join(READY_MARKER);
    let resource_dir = target_dir.join("resources");
    let ffmpeg_bin = target_dir.join("ffmpeg.exe");

    // Fast path: cache hit
    if let Ok(marker) = fs::read_to_string(&ready_path) {
        if marker.trim() == sha_hex && resource_dir.join("recipes.json").is_file() {
            return Ok(Some(ExtractedBundle {
                root_dir: target_dir,
                resource_dir,
                ffmpeg_bin,
                payload_sha256: sha_hex,
                cache_hit: true,
            }));
        }
    }

    // Read & verify compressed payload SHA-256
    file.seek(SeekFrom::Start(footer.payload_offset))
        .map_err(|e| format!("定位内嵌资源数据失败: {e}"))?;
    let mut compressed = vec![0u8; footer.payload_len as usize];
    file.read_exact(&mut compressed)
        .map_err(|e| format!("读取内嵌资源数据失败: {e}"))?;

    let mut hasher = Sha256::new();
    hasher.update(&compressed);
    let actual_sha = hasher.finalize();
    if actual_sha.as_slice() != footer.payload_sha256 {
        return Err("程序内嵌资源完整性校验失败（SHA-256 不匹配），请重新下载完整程序。".into());
    }

    // Bounded zlib decompression
    let mut decoder = ZlibDecoder::new(&compressed[..]);
    let mut raw = Vec::new();
    (&mut decoder)
        .take((MAX_UNCOMPRESSED_BUNDLE + 1) as u64)
        .read_to_end(&mut raw)
        .map_err(|e| format!("解压内嵌资源失败: {e}"))?;
    if raw.len() > MAX_UNCOMPRESSED_BUNDLE {
        return Err("内嵌资源解压体积超过安全上限。".into());
    }

    if raw.len() < 12 || &raw[..8] != BUNDLE_MAGIC {
        return Err("内嵌资源包格式魔数不匹配。".into());
    }
    let file_count = u32::from_le_bytes(raw[8..12].try_into().unwrap()) as usize;
    let mut pos = 12usize;

    fs::create_dir_all(cache_base)
        .map_err(|e| format!("创建本地缓存目录失败 {}: {e}", cache_base.display()))?;
    let tmp_dir = cache_base.join(format!("{dir_name}.tmp-{}", std::process::id()));
    if tmp_dir.exists() {
        let _ = fs::remove_dir_all(&tmp_dir);
    }
    fs::create_dir_all(&tmp_dir)
        .map_err(|e| format!("创建临时解压目录失败: {e}"))?;

    let extract_res: Result<(), String> = (|| {
        for _ in 0..file_count {
            if pos + 4 > raw.len() {
                return Err("内嵌资源表头截断。".into());
            }
            let path_len = u32::from_le_bytes(raw[pos..pos + 4].try_into().unwrap()) as usize;
            pos += 4;
            if pos + path_len + 8 > raw.len() {
                return Err("内嵌资源条目路径或长度截断。".into());
            }
            let rel_path = std::str::from_utf8(&raw[pos..pos + path_len])
                .map_err(|_| "内嵌资源路径非 UTF-8。".to_string())?;
            pos += path_len;
            let data_len = u64::from_le_bytes(raw[pos..pos + 8].try_into().unwrap()) as usize;
            pos += 8;
            if pos + data_len > raw.len() {
                return Err(format!("内嵌资源文件 {rel_path} 数据截断。"));
            }
            let dest = safe_relative_join(&tmp_dir, rel_path)?;
            if let Some(parent) = dest.parent() {
                fs::create_dir_all(parent)
                    .map_err(|e| format!("创建目录失败 {}: {e}", parent.display()))?;
            }
            let mut out = File::create(&dest)
                .map_err(|e| format!("写出内嵌文件失败 {}: {e}", dest.display()))?;
            out.write_all(&raw[pos..pos + data_len])
                .map_err(|e| format!("写入内嵌文件失败 {}: {e}", dest.display()))?;
            pos += data_len;
        }
        if pos != raw.len() {
            return Err("内嵌资源包存在未解析的尾部字节。".into());
        }
        fs::write(tmp_dir.join(READY_MARKER), format!("{sha_hex}\n"))
            .map_err(|e| format!("写入缓存就绪标记失败: {e}"))?;
        Ok(())
    })();

    if let Err(err) = extract_res {
        let _ = fs::remove_dir_all(&tmp_dir);
        return Err(err);
    }

    if target_dir.exists() {
        let _ = fs::remove_dir_all(&target_dir);
    }
    if let Err(rename_err) = fs::rename(&tmp_dir, &target_dir) {
        let _ = fs::remove_dir_all(&tmp_dir);
        // Another concurrent launch may have just completed extraction
        if !ready_path.is_file() {
            return Err(format!("提交内嵌资源缓存目录失败: {rename_err}"));
        }
    }

    // Best-effort cleanup of older bundle versions
    cleanup_stale_bundle_caches(cache_base, &dir_name);

    Ok(Some(ExtractedBundle {
        root_dir: target_dir,
        resource_dir,
        ffmpeg_bin,
        payload_sha256: sha_hex,
        cache_hit: false,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;
    use flate2::{write::ZlibEncoder, Compression};
    use tempfile::TempDir;

    fn build_fake_single_exe(base: &[u8], entries: &[(&str, &[u8])]) -> Vec<u8> {
        let mut raw = Vec::new();
        raw.extend_from_slice(BUNDLE_MAGIC);
        raw.extend_from_slice(&(entries.len() as u32).to_le_bytes());
        for (path, data) in entries {
            raw.extend_from_slice(&(path.len() as u32).to_le_bytes());
            raw.extend_from_slice(path.as_bytes());
            raw.extend_from_slice(&(data.len() as u64).to_le_bytes());
            raw.extend_from_slice(data);
        }
        let mut enc = ZlibEncoder::new(Vec::new(), Compression::default());
        enc.write_all(&raw).unwrap();
        let compressed = enc.finish().unwrap();

        let mut hasher = Sha256::new();
        hasher.update(&compressed);
        let sha: [u8; 32] = hasher.finalize().into();

        let mut exe = base.to_vec();
        let offset = exe.len() as u64;
        exe.extend_from_slice(&compressed);
        exe.extend_from_slice(&offset.to_le_bytes());
        exe.extend_from_slice(&(compressed.len() as u64).to_le_bytes());
        exe.extend_from_slice(&sha);
        exe.extend_from_slice(FOOTER_MAGIC);
        exe
    }

    #[test]
    fn extracts_caches_and_verifies_embedded_single_exe_bundle() {
        let dir = TempDir::new().unwrap();
        let exe_path = dir.path().join("app.exe");
        let cache_base = dir.path().join("cache");

        // Unbundled exe returns None
        fs::write(&exe_path, b"MZ-plain-exe-bytes").unwrap();
        assert!(ensure_extracted_from_exe(&exe_path, &cache_base).unwrap().is_none());

        // Bundled single exe extracts on first run, hits cache on second run
        let bundled = build_fake_single_exe(
            b"MZ-base-pe-binary",
            &[
                ("resources/recipes.json", br#"{"schema_version":1}"#),
                ("ffmpeg.exe", b"fake-ffmpeg-binary"),
            ],
        );
        fs::write(&exe_path, &bundled).unwrap();

        let first = ensure_extracted_from_exe(&exe_path, &cache_base)
            .unwrap()
            .expect("must detect bundle");
        assert!(!first.cache_hit);
        assert!(first.resource_dir.join("recipes.json").is_file());
        assert_eq!(fs::read(&first.ffmpeg_bin).unwrap(), b"fake-ffmpeg-binary");

        let second = ensure_extracted_from_exe(&exe_path, &cache_base)
            .unwrap()
            .expect("must hit cache");
        assert!(second.cache_hit);
        assert_eq!(second.root_dir, first.root_dir);

        // Corrupting payload byte fails SHA-256 integrity check on fresh cache
        let mut tampered = bundled.clone();
        tampered[25] ^= 0xFF;
        fs::write(&exe_path, &tampered).unwrap();
        let fresh_cache = dir.path().join("cache2");
        assert!(ensure_extracted_from_exe(&exe_path, &fresh_cache).is_err());
    }

    #[test]
    fn rejects_path_traversal_inside_bundle() {
        let dir = TempDir::new().unwrap();
        let exe_path = dir.path().join("evil.exe");
        let cache_base = dir.path().join("cache");
        let bundled = build_fake_single_exe(b"MZ", &[("../escape.txt", b"bad")]);
        fs::write(&exe_path, &bundled).unwrap();
        assert!(ensure_extracted_from_exe(&exe_path, &cache_base).is_err());
    }
}
