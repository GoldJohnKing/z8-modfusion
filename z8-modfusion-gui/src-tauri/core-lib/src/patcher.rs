//! Pure-Rust Nikon Z8 C 3.11 firmware validator, unpacker, Z8MODPT1 patch applier,
//! and variable-length envelope repacker.

use std::{
    fs::{self, File},
    io::{Read, Write},
    path::Path,
    sync::atomic::{AtomicBool, Ordering},
};

use flate2::read::ZlibDecoder;
use serde::{Deserialize, Serialize};
use sha1::{Digest as Sha1Digest, Sha1};

use crate::{
    hash::{crc16_hqx, sha256_bytes, sha256_file_with_progress, HashError},
    recipe::ReleaseManifest,
};

pub const STOCK_PACKAGE_BYTES: usize = 99_051_117;
pub const STOCK_MAIN_BYTES: usize = 81_807_709;
pub const PATCH_MAGIC: &[u8; 8] = b"Z8MODPT1";
pub const PATCH_SCHEMA: &str = "z8-modfusion-patch/v1";
pub const MAX_PATCH_STREAM: usize = 256 * 1024 * 1024;

const OUTER_FIELD: [u8; 12] = [
    0x58, 0x66, 0xcd, 0x12, 0x42, 0x69, 0xc2, 0x7e, 0x62, 0x1d, 0xa2, 0x26,
];
const AUTH_APPEND: [u8; 8] = [0x6c, 0x12, 0x03, 0x7e, 0x6f, 0xce, 0xc1, 0x9a];

const ZERO_WINDOW_OFFSET: usize = 0xB1_0000;
const EMBEDDED_C_OFFSET: usize = 0x3FF_1F84;

struct FixedModuleSpec {
    name: Option<&'static str>,
    start: usize,
    size: usize,
    sha256: Option<&'static str>,
}

const STOCK_MODULES: [FixedModuleSpec; 5] = [
    FixedModuleSpec {
        name: Some("ex2070_030000.bi"),
        start: 208,
        size: 524_290,
        sha256: Some("4b7ea2ea40360717ceffd3d8db6fe48f5fae9d5c13b69632dc750bdc41b571c2"),
    },
    FixedModuleSpec {
        name: Some("_tpj01_0210.bin"),
        start: 524_498,
        size: 57_346,
        sha256: Some("689f80feb0d271d73ac719e0c5872cfc0dac643097e528b6a1b156d4c55efe1a"),
    },
    FixedModuleSpec {
        name: None,
        start: 581_844,
        size: 81_807_711,
        sha256: None,
    },
    FixedModuleSpec {
        name: Some("vr2070_010100.bi"),
        start: 82_389_555,
        size: 838_664,
        sha256: Some("30e363077655f9936894fdc00104263eac4a33892e621199f84bf8f4cecea3bb"),
    },
    FixedModuleSpec {
        name: Some("li2070_0311b0.bi"),
        start: 83_228_219,
        size: 15_822_850,
        sha256: Some("804a55508cd6b323336fbba14034810e4b22fcc5fd1030d3a7dc08d62767cc55"),
    },
];

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum FirmwareValidationStatus {
    Valid,
    WrongVersion,
    Corrupt,
}

#[derive(Debug, Clone, Serialize)]
pub struct FirmwareValidationResult {
    pub status: FirmwareValidationStatus,
    pub code: String,
    pub message: String,
    pub path: String,
    pub filename: String,
    pub size_bytes: u64,
    pub sha256: Option<String>,
    pub detected_version: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PatcherError {
    pub code: String,
    pub message: String,
}

impl PatcherError {
    pub fn new(code: impl Into<String>, message: impl Into<String>) -> Self {
        Self {
            code: code.into(),
            message: message.into(),
        }
    }
}

impl std::fmt::Display for PatcherError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "[{}] {}", self.code, self.message)
    }
}

/// Detect another Nikon Z8 firmware version from filename (e.g. Z_8_0210.bin -> C 2.10) or outer header.
fn detect_other_firmware_version(path: &Path, size_bytes: u64) -> Option<String> {
    let fname = path.file_name()?.to_string_lossy();
    let upper = fname.to_ascii_uppercase();
    // Matches Z_8_XXXX.BIN where XXXX != 0311
    if let Some(rest) = upper.strip_prefix("Z_8_") {
        if let Some(digits) = rest.strip_suffix(".BIN") {
            if digits.len() == 4 && digits.chars().all(|c| c.is_ascii_digit()) && digits != "0311" {
                let major: u32 = digits[0..2].parse().ok()?;
                let minor = &digits[2..4];
                return Some(format!("C {major}.{minor}"));
            }
            if digits.starts_with("AIO") {
                return Some(format!("已生成的改装包 ({fname})"));
            }
        }
    }
    // Check outer header signature on mismatched file size (common for other official Nikon Z8 releases)
    if size_bytes != STOCK_PACKAGE_BYTES as u64 && size_bytes >= 64 {
        if let Ok(mut f) = File::open(path) {
            let mut head = [0u8; 64];
            if f.read_exact(&mut head).is_ok()
                && head[20..32] == OUTER_FIELD
                && head[32..64].iter().all(|&b| b == b' ')
            {
                return Some("其他版本 Nikon Z8 官方固件".into());
            }
        }
    }
    None
}

/// Stream-validate a user-selected official firmware file against release-manifest.json.
pub fn validate_official_firmware(
    path: &Path,
    manifest: &ReleaseManifest,
    cancel_flag: &AtomicBool,
) -> Result<FirmwareValidationResult, PatcherError> {
    let meta = fs::metadata(path).map_err(|e| {
        PatcherError::new("READ_IO", format!("无法读取固件文件 {}: {e}", path.display()))
    })?;
    if !meta.is_file() {
        return Err(PatcherError::new("NOT_A_FILE", "所选路径不是有效文件。"));
    }
    let size_bytes = meta.len();
    let filename = path
        .file_name()
        .map(|s| s.to_string_lossy().into_owned())
        .unwrap_or_default();

    let detected_other = detect_other_firmware_version(path, size_bytes);
    if size_bytes != manifest.stock_package.size {
        if let Some(ver) = detected_other {
            return Ok(FirmwareValidationResult {
                status: FirmwareValidationStatus::WrongVersion,
                code: "WRONG_VERSION".into(),
                message: format!("检测到 {ver}，本工具仅支持官方 Nikon Z8 C 3.11（Z_8_0311.bin）。"),
                path: path.to_string_lossy().into_owned(),
                filename,
                size_bytes,
                sha256: None,
                detected_version: Some(ver),
            });
        }
        return Ok(FirmwareValidationResult {
            status: FirmwareValidationStatus::Corrupt,
            code: "HASH_MISMATCH".into(),
            message: format!(
                "文件大小与官方 C 3.11 不符（实际 {size_bytes} 字节，预期 {} 字节），文件可能不完整或非官方固件。",
                manifest.stock_package.size
            ),
            path: path.to_string_lossy().into_owned(),
            filename,
            size_bytes,
            sha256: None,
            detected_version: None,
        });
    }

    let sha = sha256_file_with_progress(path, cancel_flag, |_| {}).map_err(|e| match e {
        HashError::Cancelled => PatcherError::new("CANCELLED", "校验已取消。"),
        HashError::Io(m) => PatcherError::new("READ_IO", m),
    })?;

    if sha != manifest.stock_package.sha256.to_lowercase() {
        if let Some(ver) = detected_other {
            return Ok(FirmwareValidationResult {
                status: FirmwareValidationStatus::WrongVersion,
                code: "WRONG_VERSION".into(),
                message: format!("检测到 {ver}，请重新选择官方 Nikon Z8 C 3.11 固件（Z_8_0311.bin）。"),
                path: path.to_string_lossy().into_owned(),
                filename,
                size_bytes,
                sha256: Some(sha),
                detected_version: Some(ver),
            });
        }
        return Ok(FirmwareValidationResult {
            status: FirmwareValidationStatus::Corrupt,
            code: "HASH_MISMATCH".into(),
            message: "SHA-256 校验未通过，文件可能下载不完整、已损坏或已被修改。".into(),
            path: path.to_string_lossy().into_owned(),
            filename,
            size_bytes,
            sha256: Some(sha),
            detected_version: None,
        });
    }

    Ok(FirmwareValidationResult {
        status: FirmwareValidationStatus::Valid,
        code: "OK".into(),
        message: "官方固件 C 3.11 已验证".into(),
        path: path.to_string_lossy().into_owned(),
        filename,
        size_bytes,
        sha256: Some(sha),
        detected_version: Some("C 3.11".into()),
    })
}

pub struct XorTables {
    pub a: [u8; 256],
    pub b: [u8; 256],
    pub c: [u8; 256],
}

pub fn recover_xor_tables(encoded: &[u8]) -> Result<XorTables, PatcherError> {
    if encoded.len() <= EMBEDDED_C_OFFSET + 256 {
        return Err(PatcherError::new(
            "STOCK_FORMAT",
            "原厂包长度不足，无法恢复 XOR 参数表。",
        ));
    }
    let z0 = encoded[ZERO_WINDOW_OFFSET];
    let mut a = [0u8; 256];
    let mut b = [0u8; 256];
    for i in 0..256 {
        a[i] = encoded[ZERO_WINDOW_OFFSET + i] ^ z0;
        b[i] = encoded[ZERO_WINDOW_OFFSET + 256 * i] ^ z0;
    }
    let mut partial = [0u8; 256];
    for x in 0..256 {
        let idx = EMBEDDED_C_OFFSET + x;
        partial[x] = encoded[idx] ^ a[idx & 255] ^ b[(idx >> 8) & 255];
    }
    let shift = partial[(ZERO_WINDOW_OFFSET >> 16) & 255] ^ z0;
    let mut c = [0u8; 256];
    for i in 0..256 {
        c[i] = partial[i] ^ shift;
    }
    Ok(XorTables { a, b, c })
}

pub fn xor_transform(body: &[u8], tables: &XorTables) -> Vec<u8> {
    let mut out = vec![0u8; body.len()];
    let prefix = body.len().min(32);
    out[..prefix].copy_from_slice(&body[..prefix]);

    let mut pos = 32;
    while pos < body.len() {
        let block_end = ((pos & !255) + 256).min(body.len());
        let yz = tables.b[(pos >> 8) & 255] ^ tables.c[(pos >> 16) & 255];
        for i in pos..block_end {
            out[i] = body[i] ^ tables.a[i & 255] ^ yz;
        }
        pos = block_end;
    }
    out
}

pub struct ParsedModule {
    pub name: String,
    pub start: usize,
    pub size: usize,
}

pub struct ParsedStockPackage {
    pub tables: XorTables,
    pub body: Vec<u8>,
    pub modules: Vec<ParsedModule>,
}

impl ParsedStockPackage {
    pub fn parse(raw: &[u8]) -> Result<Self, PatcherError> {
        if raw.len() != STOCK_PACKAGE_BYTES {
            return Err(PatcherError::new(
                "STOCK_SIZE",
                format!("原厂包长度不符：{} != {STOCK_PACKAGE_BYTES}", raw.len()),
            ));
        }
        if raw[20..32] != OUTER_FIELD {
            return Err(PatcherError::new("STOCK_HEADER", "原厂包外层魔数不匹配。"));
        }

        let tables = recover_xor_tables(&raw[32..])?;
        let body = xor_transform(&raw[32..], &tables);

        if body.len() < 208 + 16 {
            return Err(PatcherError::new("STOCK_BODY", "原厂包解包长度异常。"));
        }
        if !body[..32].iter().all(|&b| b == b' ') {
            return Err(PatcherError::new("STOCK_HEADER", "原厂包体头校验失败。"));
        }
        let dir_count = u32::from_be_bytes(body[32..36].try_into().unwrap());
        let dir_base = u32::from_be_bytes(body[36..40].try_into().unwrap());
        let dir_r0 = u32::from_be_bytes(body[40..44].try_into().unwrap());
        let dir_r1 = u32::from_be_bytes(body[44..48].try_into().unwrap());
        if (dir_count, dir_base, dir_r0, dir_r1) != (5, 208, 0, 0) {
            return Err(PatcherError::new("STOCK_DIR", "原厂包模块目录结构不匹配。"));
        }
        if !body[body.len() - 14..].iter().all(|&b| b == 0) {
            return Err(PatcherError::new("STOCK_TRAILER", "原厂包尾部保留区非零。"));
        }
        if crc16_hqx(&body[..body.len() - 14], 0) != 0 {
            return Err(PatcherError::new("STOCK_CRC", "原厂包体 CRC16 校验失败。"));
        }

        let mut sha1_hasher = Sha1::new();
        sha1_hasher.update(&body);
        sha1_hasher.update(AUTH_APPEND);
        let auth_digest = sha1_hasher.finalize();
        if auth_digest.as_slice() != &raw[..20] {
            return Err(PatcherError::new("STOCK_SHA1", "原厂包 SHA-1 认证校验失败。"));
        }

        let mut modules = Vec::with_capacity(5);
        for (i, spec) in STOCK_MODULES.iter().enumerate() {
            let entry_off = 48 + i * 32;
            let name_bytes = &body[entry_off..entry_off + 16];
            let trimmed_len = name_bytes
                .iter()
                .rposition(|&b| b != 0)
                .map(|p| p + 1)
                .unwrap_or(0);
            let name = std::str::from_utf8(&name_bytes[..trimmed_len])
                .map_err(|_| PatcherError::new("STOCK_MOD", format!("模块 {i} 名称非 ASCII")))?
                .to_string();
            let mut canonical = [0u8; 16];
            canonical[..name.len()].copy_from_slice(name.as_bytes());
            if name_bytes != canonical {
                return Err(PatcherError::new("STOCK_MOD", format!("模块 {i} 名称填充异常")));
            }

            let start = u32::from_be_bytes(body[entry_off + 16..entry_off + 20].try_into().unwrap()) as usize;
            let size = u32::from_be_bytes(body[entry_off + 20..entry_off + 24].try_into().unwrap()) as usize;
            let r0 = u32::from_be_bytes(body[entry_off + 24..entry_off + 28].try_into().unwrap());
            let r1 = u32::from_be_bytes(body[entry_off + 28..entry_off + 32].try_into().unwrap());
            if (start, size, r0, r1) != (spec.start, spec.size, 0, 0) {
                return Err(PatcherError::new("STOCK_MOD", format!("模块 {i} 布局不符")));
            }
            if let Some(expected_name) = spec.name {
                if name != expected_name {
                    return Err(PatcherError::new("STOCK_MOD", format!("模块 {i} 名称不符: {name}")));
                }
            }
            let data = &body[start..start + size];
            if crc16_hqx(data, 0) != 0 {
                return Err(PatcherError::new("STOCK_MOD_CRC", format!("模块 {name} CRC16 校验失败")));
            }
            if let Some(expected_sha) = spec.sha256 {
                let actual = sha256_bytes(data);
                if actual != expected_sha {
                    return Err(PatcherError::new(
                        "STOCK_MOD_SHA",
                        format!("模块 {name} SHA-256 与官方 C 3.11 不符"),
                    ));
                }
            }
            modules.push(ParsedModule { name, start, size });
        }

        Ok(Self {
            tables,
            body,
            modules,
        })
    }

    /// Stock MAIN image (EG module without trailing 2-byte CRC16).
    pub fn stock_main(&self) -> &[u8] {
        let eg_mod = &self.modules[2];
        &self.body[eg_mod.start..eg_mod.start + eg_mod.size - 2]
    }

    /// Repack with a variable-length replacement EG module (must already end in zeroing CRC16).
    pub fn repack_with_eg(&self, eg: &[u8], eg_module_name: &str) -> Result<Vec<u8>, PatcherError> {
        if crc16_hqx(eg, 0) != 0 {
            return Err(PatcherError::new("REPACK_CRC", "合成 EG 模块 CRC16 校验不为零。"));
        }
        if eg_module_name.len() > 16 || !eg_module_name.is_ascii() {
            return Err(PatcherError::new("REPACK_NAME", "非法 EG 模块名称。"));
        }

        let total_mod_bytes: usize = self
            .modules
            .iter()
            .enumerate()
            .map(|(i, m)| if i == 2 { eg.len() } else { m.size })
            .sum();
        let mut body = Vec::with_capacity(208 + total_mod_bytes + 16);
        body.extend_from_slice(&self.body[..208]);

        for (i, m) in self.modules.iter().enumerate() {
            let data: &[u8] = if i == 2 {
                eg
            } else {
                &self.body[m.start..m.start + m.size]
            };
            let label = if i == 2 { eg_module_name } else { &m.name };
            let offset = body.len() as u32;
            let len = data.len() as u32;

            let entry_off = 48 + i * 32;
            let mut name_buf = [0u8; 16];
            name_buf[..label.len()].copy_from_slice(label.as_bytes());
            body[entry_off..entry_off + 16].copy_from_slice(&name_buf);
            body[entry_off + 16..entry_off + 20].copy_from_slice(&offset.to_be_bytes());
            body[entry_off + 20..entry_off + 24].copy_from_slice(&len.to_be_bytes());
            body[entry_off + 24..entry_off + 28].copy_from_slice(&0u32.to_be_bytes());
            body[entry_off + 28..entry_off + 32].copy_from_slice(&0u32.to_be_bytes());

            body.extend_from_slice(data);
        }

        let body_crc = crc16_hqx(&body, 0);
        body.extend_from_slice(&body_crc.to_be_bytes());
        body.extend_from_slice(&[0u8; 14]);

        let mut sha1_hasher = Sha1::new();
        sha1_hasher.update(&body);
        sha1_hasher.update(AUTH_APPEND);
        let auth = sha1_hasher.finalize();

        let encrypted = xor_transform(&body, &self.tables);
        let mut out = Vec::with_capacity(32 + encrypted.len());
        out.extend_from_slice(auth.as_slice());
        out.extend_from_slice(&OUTER_FIELD);
        out.extend_from_slice(&encrypted);
        Ok(out)
    }
}

#[derive(Debug, Deserialize)]
struct PatchHashSection {
    size: u64,
    sha256: String,
}

#[derive(Debug, Deserialize)]
struct PatchHeader {
    schema: String,
    firmware_version: String,
    build_id: String,
    record_count: usize,
    stock_main: PatchHashSection,
    target_main: PatchHashSection,
}

fn decode_varuint(data: &[u8], pos: &mut usize) -> Result<usize, PatcherError> {
    let mut result: u64 = 0;
    let mut shift: u32 = 0;
    loop {
        if *pos >= data.len() {
            return Err(PatcherError::new("PATCH_STREAM", "补丁记录流 varuint 截断。"));
        }
        let byte = data[*pos];
        *pos += 1;
        result |= ((byte & 0x7F) as u64) << shift;
        if byte < 0x80 {
            return usize::try_from(result)
                .map_err(|_| PatcherError::new("PATCH_STREAM", "varuint 超出平台范围。"));
        }
        shift += 7;
        if shift > 63 {
            return Err(PatcherError::new("PATCH_STREAM", "补丁记录流 varuint 溢出。"));
        }
    }
}

/// Apply a Z8MODPT1 binary patch blob to stock_main, validating every record and the resulting SHA-256.
pub fn apply_patch_blob(
    patch_blob: &[u8],
    stock_main: &[u8],
    manifest: &ReleaseManifest,
    cancel_flag: &AtomicBool,
) -> Result<Vec<u8>, PatcherError> {
    if patch_blob.len() < 12 || &patch_blob[..8] != PATCH_MAGIC {
        return Err(PatcherError::new("PATCH_MAGIC", "补丁文件魔数不匹配。"));
    }
    let header_len = u32::from_be_bytes(patch_blob[8..12].try_into().unwrap()) as usize;
    if header_len == 0 || 12 + header_len > patch_blob.len() {
        return Err(PatcherError::new("PATCH_HEADER", "补丁头长度越界。"));
    }

    let header: PatchHeader = serde_json::from_slice(&patch_blob[12..12 + header_len])
        .map_err(|e| PatcherError::new("PATCH_HEADER", format!("解析补丁头 JSON 失败: {e}")))?;

    if header.schema != PATCH_SCHEMA {
        return Err(PatcherError::new("PATCH_SCHEMA", format!("不支持的补丁格式: {}", header.schema)));
    }
    if header.firmware_version != manifest.firmware_version {
        return Err(PatcherError::new("PATCH_VERSION", "补丁版本与清单不一致。"));
    }
    if header.build_id.to_ascii_uppercase() != manifest.base_build_id.to_ascii_uppercase() {
        return Err(PatcherError::new("PATCH_BUILD_ID", "补丁 Build ID 与清单不一致。"));
    }
    if header.stock_main.size != manifest.stock_main.size
        || header.stock_main.sha256.to_lowercase() != manifest.stock_main.sha256.to_lowercase()
    {
        return Err(PatcherError::new("PATCH_STOCK_REF", "补丁 stock_main 参考值与清单不一致。"));
    }
    if header.target_main.size != manifest.base_main.size
        || header.target_main.sha256.to_lowercase() != manifest.base_main.sha256.to_lowercase()
    {
        return Err(PatcherError::new("PATCH_TARGET_REF", "补丁 target_main 参考值与清单不一致。"));
    }

    // Bounded zlib decompression
    let compressed = &patch_blob[12 + header_len..];
    let mut decoder = ZlibDecoder::new(compressed);
    let mut stream = Vec::new();
    let mut limited = (&mut decoder).take((MAX_PATCH_STREAM + 1) as u64);
    limited
        .read_to_end(&mut stream)
        .map_err(|e| PatcherError::new("PATCH_ZLIB", format!("补丁解压失败: {e}")))?;
    if stream.len() > MAX_PATCH_STREAM {
        return Err(PatcherError::new("PATCH_LIMIT", "补丁解压流超过大小上限。"));
    }
    if decoder.total_in() as usize != compressed.len() {
        return Err(PatcherError::new("PATCH_TRAILING", "补丁 zlib 流尾部存在多余字节。"));
    }

    let stock_len = stock_main.len();
    let target_len = manifest.base_main.size as usize;
    if stock_len != manifest.stock_main.size as usize {
        return Err(PatcherError::new("STOCK_MAIN_LEN", "stock MAIN 长度与清单不符。"));
    }
    if target_len < stock_len {
        return Err(PatcherError::new("TARGET_MAIN_LEN", "目标 MAIN 长度小于原厂 MAIN。"));
    }

    let mut out = vec![0u8; target_len];
    out[..stock_len].copy_from_slice(stock_main);

    let mut pos = 0usize;
    let mut prev_end = 0usize;
    let mut covered = stock_len;
    let mut count = 0usize;

    while pos < stream.len() {
        if (count & 0x3FFF) == 0 && cancel_flag.load(Ordering::Relaxed) {
            return Err(PatcherError::new("CANCELLED", "合成已由用户取消。"));
        }
        let tag = stream[pos];
        pos += 1;
        let length = decode_varuint(&stream, &mut pos)?;
        let delta = decode_varuint(&stream, &mut pos)?;
        let dst = prev_end
            .checked_add(delta)
            .ok_or_else(|| PatcherError::new("PATCH_BOUNDS", "记录偏移溢出。"))?;
        count += 1;

        if length == 0 {
            return Err(PatcherError::new("PATCH_BOUNDS", "补丁记录长度为 0。"));
        }
        let end = dst
            .checked_add(length)
            .ok_or_else(|| PatcherError::new("PATCH_BOUNDS", "记录终点溢出。"))?;
        if end > target_len {
            return Err(PatcherError::new("PATCH_BOUNDS", "补丁记录超出目标 MAIN 边界。"));
        }
        if dst < stock_len && end > stock_len {
            return Err(PatcherError::new("PATCH_BOUNDS", "补丁记录跨越原厂区与追加区边界。"));
        }

        match tag {
            1 => {
                let src = decode_varuint(&stream, &mut pos)?;
                let src_end = src
                    .checked_add(length)
                    .ok_or_else(|| PatcherError::new("PATCH_BOUNDS", "copy 源偏移溢出。"))?;
                if src_end > stock_len {
                    return Err(PatcherError::new("PATCH_BOUNDS", "copy 记录超出原厂 MAIN 边界。"));
                }
                out[dst..end].copy_from_slice(&stock_main[src..src_end]);
            }
            0 => {
                let data_end = pos
                    .checked_add(length)
                    .ok_or_else(|| PatcherError::new("PATCH_STREAM", "data 记录长度溢出。"))?;
                if data_end > stream.len() {
                    return Err(PatcherError::new("PATCH_STREAM", "data 记录内容截断。"));
                }
                out[dst..end].copy_from_slice(&stream[pos..data_end]);
                pos = data_end;
            }
            _ => {
                return Err(PatcherError::new("PATCH_STREAM", format!("未知补丁记录类型: {tag}")));
            }
        }

        if dst >= stock_len {
            if dst != covered {
                return Err(PatcherError::new("PATCH_GAP", "追加区存在空洞或乱序。"));
            }
            covered = end;
        }
        prev_end = end;
    }

    if count != header.record_count {
        return Err(PatcherError::new(
            "PATCH_COUNT",
            format!("补丁记录数不符: 实际 {count} != 预期 {}", header.record_count),
        ));
    }
    if covered != target_len {
        return Err(PatcherError::new("PATCH_GAP", "补丁未完整覆盖追加区。"));
    }

    let result_sha = sha256_bytes(&out);
    if result_sha != manifest.base_main.sha256.to_lowercase() {
        return Err(PatcherError::new(
            "MAIN_SHA_MISMATCH",
            "合成 MAIN SHA-256 与清单不一致。",
        ));
    }

    Ok(out)
}

#[derive(Debug, Clone)]
pub struct SynthesizedPackage {
    pub size_bytes: u64,
    pub sha256: String,
}

/// Full end-to-end pure-Rust firmware synthesis:
/// 1. Verify official Z_8_0311.bin & precompiled .patch against manifest.
/// 2. Unpack stock package and verify stock_main SHA-256.
/// 3. Apply Z8MODPT1 patch and verify base_main SHA-256.
/// 4. Append CRC16-HQX, repack variable-length container, verify output size & SHA-256.
/// 5. Write final package to output_path.
pub fn synthesize_package(
    official_firmware_path: &Path,
    patch_path: &Path,
    manifest: &ReleaseManifest,
    output_path: &Path,
    cancel_flag: &AtomicBool,
) -> Result<SynthesizedPackage, PatcherError> {
    if cancel_flag.load(Ordering::Relaxed) {
        return Err(PatcherError::new("CANCELLED", "操作已由用户取消。"));
    }

    let stock_raw = fs::read(official_firmware_path).map_err(|e| {
        PatcherError::new(
            "STOCK_READ",
            format!("读取官方固件失败 {}: {e}", official_firmware_path.display()),
        )
    })?;
    if stock_raw.len() as u64 != manifest.stock_package.size {
        return Err(PatcherError::new("STOCK_SIZE", "官方固件大小与清单不一致。"));
    }
    let stock_sha = sha256_bytes(&stock_raw);
    if stock_sha != manifest.stock_package.sha256.to_lowercase() {
        return Err(PatcherError::new("STOCK_SHA", "官方固件 SHA-256 与清单不一致。"));
    }

    if cancel_flag.load(Ordering::Relaxed) {
        return Err(PatcherError::new("CANCELLED", "操作已由用户取消。"));
    }

    let patch_blob = fs::read(patch_path).map_err(|e| {
        PatcherError::new(
            "PATCH_READ",
            format!("读取预编译补丁失败 {}: {e}", patch_path.display()),
        )
    })?;
    if patch_blob.len() as u64 != manifest.patch.size {
        return Err(PatcherError::new("PATCH_SIZE", "内置补丁大小与清单不一致。"));
    }
    let patch_sha = sha256_bytes(&patch_blob);
    if patch_sha != manifest.patch.sha256.to_lowercase() {
        return Err(PatcherError::new("PATCH_SHA", "内置补丁 SHA-256 与清单不一致。"));
    }

    let pkg = ParsedStockPackage::parse(&stock_raw)?;
    let stock_main = pkg.stock_main();
    if stock_main.len() as u64 != manifest.stock_main.size {
        return Err(PatcherError::new("STOCK_MAIN_SIZE", "解包得到的 stock MAIN 长度不符。"));
    }
    if sha256_bytes(stock_main) != manifest.stock_main.sha256.to_lowercase() {
        return Err(PatcherError::new("STOCK_MAIN_SHA", "解包得到的 stock MAIN SHA-256 不符。"));
    }

    let patched_main = apply_patch_blob(&patch_blob, stock_main, manifest, cancel_flag)?;
    if cancel_flag.load(Ordering::Relaxed) {
        return Err(PatcherError::new("CANCELLED", "操作已由用户取消。"));
    }

    // Build EG = patched_main + CRC16-HQX (big-endian)
    let mut eg = Vec::with_capacity(patched_main.len() + 2);
    eg.extend_from_slice(&patched_main);
    let eg_crc = crc16_hqx(&patched_main, 0);
    eg.extend_from_slice(&eg_crc.to_be_bytes());
    if crc16_hqx(&eg, 0) != 0 {
        return Err(PatcherError::new("EG_CRC", "合成 EG CRC16 归零检查失败。"));
    }

    let eg_name = manifest
        .eg_module_name()
        .map_err(|m| PatcherError::new("MODULE_NAME", m))?;
    let final_pkg = pkg.repack_with_eg(&eg, &eg_name)?;
    if final_pkg.len() as u64 != manifest.output.size {
        return Err(PatcherError::new(
            "OUTPUT_SIZE",
            format!(
                "生成升级包大小不符: 实际 {} != 预期 {}",
                final_pkg.len(),
                manifest.output.size
            ),
        ));
    }
    let final_sha = sha256_bytes(&final_pkg);
    if final_sha != manifest.output.sha256.to_lowercase() {
        return Err(PatcherError::new(
            "OUTPUT_SHA",
            format!(
                "生成升级包 SHA-256 与清单不符: {final_sha} != {}",
                manifest.output.sha256
            ),
        ));
    }

    if let Some(parent) = output_path.parent() {
        fs::create_dir_all(parent).map_err(|e| {
            PatcherError::new("OUTPUT_MKDIR", format!("创建输出目录失败: {e}"))
        })?;
    }
    let mut out_file = File::create(output_path)
        .map_err(|e| PatcherError::new("OUTPUT_WRITE", format!("创建输出升级包失败: {e}")))?;
    out_file
        .write_all(&final_pkg)
        .and_then(|_| out_file.sync_all())
        .map_err(|e| PatcherError::new("OUTPUT_WRITE", format!("写入输出升级包失败: {e}")))?;

    Ok(SynthesizedPackage {
        size_bytes: final_pkg.len() as u64,
        sha256: final_sha,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::recipe::{load_release_manifest, CardModelsRef, FileRef, HashRef, PatchRef};
    use flate2::{write::ZlibEncoder, Compression};
    use std::path::PathBuf;
    use tempfile::TempDir;

    fn encode_varuint(mut v: usize, out: &mut Vec<u8>) {
        loop {
            let mut byte = (v & 0x7F) as u8;
            v >>= 7;
            if v != 0 {
                byte |= 0x80;
            }
            out.push(byte);
            if v == 0 {
                break;
            }
        }
    }

    #[test]
    fn synthetic_patch_applies_copy_and_data_records_and_rejects_bad_magic() {
        let stock = b"ABCDEFGHIJKLMNOP".to_vec();
        // Target: replace bytes 2..5 with copy from 10..13 ("KLM"), append "XYZ"
        let mut expected = stock.clone();
        expected[2..5].copy_from_slice(&stock[10..13]);
        expected.extend_from_slice(b"XYZ");

        let mut stream = Vec::new();
        // Record 1: copy len=3, delta=2, src=10
        stream.push(1);
        encode_varuint(3, &mut stream);
        encode_varuint(2, &mut stream);
        encode_varuint(10, &mut stream);
        // Record 2: data len=3, delta=16-5=11, bytes="XYZ"
        stream.push(0);
        encode_varuint(3, &mut stream);
        encode_varuint(11, &mut stream);
        stream.extend_from_slice(b"XYZ");

        let mut enc = ZlibEncoder::new(Vec::new(), Compression::default());
        enc.write_all(&stream).unwrap();
        let compressed = enc.finish().unwrap();

        let header = serde_json::json!({
            "schema": PATCH_SCHEMA,
            "firmware_version": "99.99.z9",
            "build_id": "0x01020304",
            "record_count": 2,
            "stock_main": { "size": stock.len(), "sha256": sha256_bytes(&stock) },
            "target_main": { "size": expected.len(), "sha256": sha256_bytes(&expected) },
        });
        let header_bytes = serde_json::to_vec(&header).unwrap();

        let mut blob = Vec::new();
        blob.extend_from_slice(PATCH_MAGIC);
        blob.extend_from_slice(&(header_bytes.len() as u32).to_be_bytes());
        blob.extend_from_slice(&header_bytes);
        blob.extend_from_slice(&compressed);

        let manifest = ReleaseManifest {
            schema: "z8-modfusion-release/v4".into(),
            firmware_version: "99.99.z9".into(),
            build_id: "0x01020305".into(),
            base_build_id: "0x01020304".into(),
            device_verified: false,
            patch: PatchRef {
                filename: "test.patch".into(),
                size: blob.len() as u64,
                sha256: sha256_bytes(&blob),
                records: 2,
                data_bytes: 3,
            },
            card_models: CardModelsRef {
                filename: "card-models.json".into(),
                size: 1,
                sha256: "0".repeat(64),
                owned_names: vec![],
            },
            stock_package: FileRef {
                filename: "Z_8_0311.bin".into(),
                size: 100,
                sha256: "0".repeat(64),
            },
            stock_main: HashRef {
                size: stock.len() as u64,
                sha256: sha256_bytes(&stock),
            },
            base_main: HashRef {
                size: expected.len() as u64,
                sha256: sha256_bytes(&expected),
            },
            target_main: HashRef {
                size: expected.len() as u64,
                sha256: sha256_bytes(&expected),
            },
            output: FileRef {
                filename: "Z_8_AIO_9999z9.bin".into(),
                size: 100,
                sha256: "0".repeat(64),
            },
        };

        let flag = AtomicBool::new(false);
        let applied = apply_patch_blob(&blob, &stock, &manifest, &flag).unwrap();
        assert_eq!(applied, expected);

        let mut bad = blob.clone();
        bad[0] = b'X';
        assert_eq!(
            apply_patch_blob(&bad, &stock, &manifest, &flag).unwrap_err().code,
            "PATCH_MAGIC"
        );
    }

    #[test]
    fn validate_official_firmware_distinguishes_wrong_version_and_corrupt() {
        let dir = TempDir::new().unwrap();
        let manifest = ReleaseManifest {
            schema: "z8-modfusion-release/v4".into(),
            firmware_version: "99.99.z9".into(),
            build_id: "0x01020305".into(),
            base_build_id: "0x01020304".into(),
            device_verified: false,
            patch: PatchRef {
                filename: "p".into(),
                size: 1,
                sha256: "0".repeat(64),
                records: 1,
                data_bytes: 1,
            },
            card_models: CardModelsRef {
                filename: "c".into(),
                size: 1,
                sha256: "0".repeat(64),
                owned_names: vec![],
            },
            stock_package: FileRef {
                filename: "Z_8_0311.bin".into(),
                size: 16,
                sha256: sha256_bytes(b"0123456789abcdef"),
            },
            stock_main: HashRef { size: 1, sha256: "0".repeat(64) },
            base_main: HashRef { size: 1, sha256: "0".repeat(64) },
            target_main: HashRef { size: 1, sha256: "0".repeat(64) },
            output: FileRef { filename: "out.bin".into(), size: 1, sha256: "0".repeat(64) },
        };
        let flag = AtomicBool::new(false);

        let wrong_ver = dir.path().join("Z_8_0210.bin");
        fs::write(&wrong_ver, b"short-other-ver").unwrap();
        let r1 = validate_official_firmware(&wrong_ver, &manifest, &flag).unwrap();
        assert_eq!(r1.code, "WRONG_VERSION");
        assert_eq!(r1.detected_version.as_deref(), Some("C 2.10"));

        let corrupt = dir.path().join("Z_8_0311.bin");
        fs::write(&corrupt, b"corrupted-16byte").unwrap();
        let r2 = validate_official_firmware(&corrupt, &manifest, &flag).unwrap();
        assert_eq!(r2.code, "HASH_MISMATCH");

        let valid = dir.path().join("Z_8_0311_ok.bin");
        fs::write(&valid, b"0123456789abcdef").unwrap();
        let r3 = validate_official_firmware(&valid, &manifest, &flag).unwrap();
        assert_eq!(r3.code, "OK");
    }

    #[test]
    fn real_firmware_synthesis_matches_release_manifest_byte_for_byte() {
        let repo_root = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .join("..")
            .join("..")
            .join("..");
        let stock_path = repo_root.join("build/inputs/firmware/Z_8_0311.bin");
        let manifest = load_release_manifest(&repo_root).expect("load repo release-manifest.json");
        let patch_path = repo_root.join("build/aio-z8ext").join(&manifest.patch.filename);
        if !stock_path.is_file() || !patch_path.is_file() {
            return;
        }
        let out_dir = TempDir::new().unwrap();
        let out_fw = out_dir.path().join(&manifest.output.filename);
        let flag = AtomicBool::new(false);

        let v = validate_official_firmware(&stock_path, &manifest, &flag).unwrap();
        assert_eq!(v.code, "OK");

        let synth = synthesize_package(&stock_path, &patch_path, &manifest, &out_fw, &flag)
            .expect("pure-Rust firmware synthesis must succeed");
        assert_eq!(synth.size_bytes, manifest.output.size);
        assert_eq!(synth.sha256, manifest.output.sha256);
    }
}
