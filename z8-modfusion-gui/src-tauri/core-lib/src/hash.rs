//! Streaming SHA-256 and CRC-16/HQX (XMODEM) utilities.

use std::{
    fs::File,
    io::{BufReader, Read},
    path::Path,
    sync::atomic::{AtomicBool, Ordering},
};

use sha2::{Digest, Sha256};

pub const IO_BUF_SIZE: usize = 1024 * 1024; // 1 MiB streaming buffer

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum HashError {
    Cancelled,
    Io(String),
}

impl std::fmt::Display for HashError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            HashError::Cancelled => write!(f, "操作已由用户取消。"),
            HashError::Io(msg) => write!(f, "{msg}"),
        }
    }
}

/// Compute lowercase hex SHA-256 of an in-memory byte slice.
pub fn sha256_bytes(data: &[u8]) -> String {
    let mut hasher = Sha256::new();
    hasher.update(data);
    format!("{:x}", hasher.finalize())
}

/// Stream-hash a file with 1 MiB chunks, supporting cancellation and byte progress callbacks.
pub fn sha256_file_with_progress<F>(
    path: &Path,
    cancel_flag: &AtomicBool,
    mut on_chunk: F,
) -> Result<String, HashError>
where
    F: FnMut(u64),
{
    let file = File::open(path)
        .map_err(|e| HashError::Io(format!("无法打开文件 {}: {e}", path.display())))?;
    let mut reader = BufReader::with_capacity(IO_BUF_SIZE, file);
    let mut hasher = Sha256::new();
    let mut buf = vec![0u8; IO_BUF_SIZE];

    loop {
        if cancel_flag.load(Ordering::Relaxed) {
            return Err(HashError::Cancelled);
        }
        let n = reader
            .read(&mut buf)
            .map_err(|e| HashError::Io(format!("读取文件出错 {}: {e}", path.display())))?;
        if n == 0 {
            break;
        }
        hasher.update(&buf[..n]);
        on_chunk(n as u64);
    }

    Ok(format!("{:x}", hasher.finalize()))
}

pub fn sha256_file(path: &Path, cancel_flag: &AtomicBool) -> Result<String, HashError> {
    sha256_file_with_progress(path, cancel_flag, |_| {})
}

/// CRC-16/HQX (CCITT poly 0x1021, non-reflected, init = initial value), matching Python binascii.crc_hqx.
const CRC16_TABLE: [u16; 256] = {
    let mut table = [0u16; 256];
    let mut i = 0;
    while i < 256 {
        let mut crc = (i as u16) << 8;
        let mut bit = 0;
        while bit < 8 {
            if (crc & 0x8000) != 0 {
                crc = (crc << 1) ^ 0x1021;
            } else {
                crc <<= 1;
            }
            bit += 1;
        }
        table[i] = crc;
        i += 1;
    }
    table
};

pub fn crc16_hqx(data: &[u8], init: u16) -> u16 {
    let mut crc = init;
    for &b in data {
        let idx = ((crc >> 8) as u8 ^ b) as usize;
        crc = (crc << 8) ^ CRC16_TABLE[idx];
    }
    crc
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;
    use tempfile::NamedTempFile;

    #[test]
    fn crc16_hqx_matches_standard_and_zero_check() {
        // Standard XMODEM/HQX test vector for "123456789" is 0x31C3
        assert_eq!(crc16_hqx(b"123456789", 0), 0x31C3);
        let payload = b"Nikon Z8 firmware envelope test";
        let crc = crc16_hqx(payload, 0);
        let mut with_trailer = payload.to_vec();
        with_trailer.extend_from_slice(&crc.to_be_bytes());
        assert_eq!(crc16_hqx(&with_trailer, 0), 0);
    }

    #[test]
    fn sha256_file_streams_and_respects_cancel() {
        let mut tmp = NamedTempFile::new().unwrap();
        tmp.write_all(b"hello z8 modfusion").unwrap();
        tmp.flush().unwrap();

        let flag = AtomicBool::new(false);
        let mut total = 0u64;
        let digest = sha256_file_with_progress(tmp.path(), &flag, |n| total += n).unwrap();
        assert_eq!(total, 18);
        assert_eq!(digest, sha256_bytes(b"hello z8 modfusion"));

        flag.store(true, Ordering::SeqCst);
        let cancelled = sha256_file(tmp.path(), &flag);
        assert_eq!(cancelled, Err(HashError::Cancelled));
    }
}
