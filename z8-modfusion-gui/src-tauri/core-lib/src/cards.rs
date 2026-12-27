//! Memory card inspection (cross-platform directory check + Windows removable drive scan).

use std::{
    fs::{self, OpenOptions},
    path::Path,
};

use serde::Serialize;

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum CardStatus {
    Clean,
    FenestraOnly,
    Coexist,
    OldBins,
    Readonly,
    LowSpace,
}

#[derive(Debug, Clone, Serialize)]
pub struct OldBinEntry {
    pub name: String,
    pub size_bytes: u64,
}

#[derive(Debug, Clone, Serialize)]
pub struct CardInfo {
    pub id: String,
    pub path: String,
    pub label: String,
    pub volume_name: String,
    pub fs_type: String,
    pub media_hint: String,
    pub free_bytes: u64,
    pub total_bytes: u64,
    pub status: CardStatus,
    pub old_bins: Vec<OldBinEntry>,
    pub is_readonly: bool,
    pub has_fenestra: bool,
    pub has_fwext: bool,
    pub is_removable: bool,
}

fn check_directory_writable(dir: &Path) -> bool {
    let probe = dir.join(format!(".z8aio-probe-{}", std::process::id()));
    match OpenOptions::new().write(true).create(true).truncate(true).open(&probe) {
        Ok(file) => {
            drop(file);
            let _ = fs::remove_file(&probe);
            true
        }
        Err(_) => false,
    }
}

#[cfg(windows)]
fn query_disk_space(path: &Path) -> Option<(u64, u64)> {
    use std::os::windows::ffi::OsStrExt;
    use windows_sys::Win32::Storage::FileSystem::GetDiskFreeSpaceExW;

    let mut wide: Vec<u16> = path.as_os_str().encode_wide().collect();
    if !wide.ends_with(&[b'\\' as u16]) {
        wide.push(b'\\' as u16);
    }
    wide.push(0);

    let mut free_avail: u64 = 0;
    let mut total: u64 = 0;
    let mut total_free: u64 = 0;
    let ok = unsafe {
        GetDiskFreeSpaceExW(
            wide.as_ptr(),
            &mut free_avail,
            &mut total,
            &mut total_free,
        )
    };
    if ok != 0 {
        Some((free_avail, total))
    } else {
        None
    }
}

#[cfg(not(windows))]
fn query_disk_space(_path: &Path) -> Option<(u64, u64)> {
    // On Linux/test hosts, report ample virtual space unless overridden in tests.
    Some((64 * 1024 * 1024 * 1024, 128 * 1024 * 1024 * 1024))
}

/// Inspect a card root directory and determine its status, legacy directories, and old .bin files.
pub fn inspect_directory(
    path: &Path,
    required_bytes: u64,
    volume_name: Option<String>,
    fs_type: Option<String>,
    media_hint: Option<String>,
    is_removable: bool,
    free_total_override: Option<(u64, u64)>,
) -> Result<CardInfo, String> {
    if !path.exists() || !path.is_dir() {
        return Err(format!("目标路径不存在或不是目录: {}", path.display()));
    }

    let (free_bytes, total_bytes) = free_total_override
        .or_else(|| query_disk_space(path))
        .unwrap_or((0, 0));

    let is_readonly = !check_directory_writable(path);
    let has_fenestra = path.join("FENESTRA").is_dir();
    let has_fwext = path.join("FWEXT").is_dir();

    let mut old_bins = Vec::new();
    if let Ok(entries) = fs::read_dir(path) {
        for entry in entries.flatten() {
            let p = entry.path();
            if !p.is_file() {
                continue;
            }
            if let Some(name) = p.file_name().and_then(|n| n.to_str()) {
                if name.to_ascii_lowercase().ends_with(".bin") {
                    let size_bytes = entry.metadata().map(|m| m.len()).unwrap_or(0);
                    old_bins.push(OldBinEntry {
                        name: name.to_string(),
                        size_bytes,
                    });
                }
            }
        }
    }
    old_bins.sort_by(|a, b| a.name.cmp(&b.name));

    let status = if is_readonly {
        CardStatus::Readonly
    } else if free_bytes < required_bytes {
        CardStatus::LowSpace
    } else if !old_bins.is_empty() {
        CardStatus::OldBins
    } else if has_fenestra && has_fwext {
        CardStatus::Coexist
    } else if has_fenestra {
        CardStatus::FenestraOnly
    } else {
        CardStatus::Clean
    };

    let path_str = path.to_string_lossy().into_owned();
    let vol = volume_name.unwrap_or_else(|| {
        path.file_name()
            .map(|n| n.to_string_lossy().into_owned())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| path_str.clone())
    });

    Ok(CardInfo {
        id: path_str.to_ascii_lowercase(),
        label: if is_removable {
            format!("{path_str} {vol}")
        } else {
            vol.clone()
        },
        path: path_str,
        volume_name: vol,
        fs_type: fs_type.unwrap_or_else(|| "exFAT".into()),
        media_hint: media_hint.unwrap_or_else(|| {
            if is_removable {
                "可移动存储卡".into()
            } else {
                "自定义目录".into()
            }
        }),
        free_bytes,
        total_bytes,
        status,
        old_bins,
        is_readonly,
        has_fenestra,
        has_fwext,
        is_removable,
    })
}

/// Enumerate removable drives on Windows; returns empty list on non-Windows.
#[cfg(windows)]
pub fn scan_removable_cards(required_bytes: u64) -> Vec<CardInfo> {
    use std::ffi::OsString;
    use std::os::windows::ffi::OsStringExt;
    use std::path::PathBuf;
    use windows_sys::Win32::Storage::FileSystem::{
        GetDriveTypeW, GetLogicalDrives, GetVolumeInformationW,
    };

    const DRIVE_REMOVABLE: u32 = 2;
    let mask = unsafe { GetLogicalDrives() };
    let mut cards = Vec::new();

    for i in 0..26u32 {
        if (mask & (1 << i)) == 0 {
            continue;
        }
        let letter = (b'A' + i as u8) as char;
        let root_str = format!("{letter}:\\");
        let wide_root: Vec<u16> = root_str.encode_utf16().chain(Some(0)).collect();
        let dtype = unsafe { GetDriveTypeW(wide_root.as_ptr()) };
        if dtype != DRIVE_REMOVABLE {
            continue;
        }

        let mut vol_buf = [0u16; 261];
        let mut fs_buf = [0u16; 261];
        let mut serial: u32 = 0;
        let mut max_comp: u32 = 0;
        let mut flags: u32 = 0;
        let ok = unsafe {
            GetVolumeInformationW(
                wide_root.as_ptr(),
                vol_buf.as_mut_ptr(),
                vol_buf.len() as u32,
                &mut serial,
                &mut max_comp,
                &mut flags,
                fs_buf.as_mut_ptr(),
                fs_buf.len() as u32,
            )
        };
        if ok == 0 {
            // Card reader slot with no media inserted
            continue;
        }

        let vol_len = vol_buf.iter().position(|&c| c == 0).unwrap_or(0);
        let fs_len = fs_buf.iter().position(|&c| c == 0).unwrap_or(0);
        let vol_name = OsString::from_wide(&vol_buf[..vol_len])
            .to_string_lossy()
            .into_owned();
        let fs_name = OsString::from_wide(&fs_buf[..fs_len])
            .to_string_lossy()
            .into_owned();
        let vol_display = if vol_name.is_empty() {
            "NIKON Z 8".into()
        } else {
            vol_name
        };

        let path = PathBuf::from(&root_str);
        if let Ok(info) = inspect_directory(
            &path,
            required_bytes,
            Some(vol_display),
            Some(if fs_name.is_empty() { "exFAT".into() } else { fs_name }),
            Some("CFexpress / SD 存储卡".into()),
            true,
            None,
        ) {
            cards.push(info);
        }
    }

    cards
}

#[cfg(not(windows))]
pub fn scan_removable_cards(_required_bytes: u64) -> Vec<CardInfo> {
    Vec::new()
}

#[cfg(test)]
mod tests {
    use super::*;
    use tempfile::TempDir;

    #[test]
    fn detects_all_card_states() {
        let dir = TempDir::new().unwrap();

        // Clean
        let c1 = inspect_directory(dir.path(), 1024, None, None, None, true, Some((10_000, 20_000))).unwrap();
        assert_eq!(c1.status, CardStatus::Clean);
        assert!(!c1.has_fenestra && !c1.has_fwext);

        // LowSpace
        let c2 = inspect_directory(dir.path(), 100_000, None, None, None, true, Some((10_000, 20_000))).unwrap();
        assert_eq!(c2.status, CardStatus::LowSpace);

        // FenestraOnly
        fs::create_dir(dir.path().join("FENESTRA")).unwrap();
        let c3 = inspect_directory(dir.path(), 1024, None, None, None, true, Some((10_000, 20_000))).unwrap();
        assert_eq!(c3.status, CardStatus::FenestraOnly);
        assert!(c3.has_fenestra && !c3.has_fwext);

        // Coexist
        fs::create_dir(dir.path().join("FWEXT")).unwrap();
        let c4 = inspect_directory(dir.path(), 1024, None, None, None, true, Some((10_000, 20_000))).unwrap();
        assert_eq!(c4.status, CardStatus::Coexist);

        // OldBins
        fs::write(dir.path().join("Z_8_0311.bin"), b"old-fw").unwrap();
        let c5 = inspect_directory(dir.path(), 1024, None, None, None, true, Some((10_000, 20_000))).unwrap();
        assert_eq!(c5.status, CardStatus::OldBins);
        assert_eq!(c5.old_bins.len(), 1);
        assert_eq!(c5.old_bins[0].name, "Z_8_0311.bin");
    }

    #[cfg(unix)]
    #[test]
    fn detects_readonly_directory() {
        use std::os::unix::fs::PermissionsExt;
        let dir = TempDir::new().unwrap();
        let mut perms = fs::metadata(dir.path()).unwrap().permissions();
        perms.set_mode(0o555);
        fs::set_permissions(dir.path(), perms).unwrap();

        let info = inspect_directory(dir.path(), 1024, None, None, None, true, Some((10_000, 20_000))).unwrap();
        // Restore permissions so TempDir cleanup succeeds
        let mut restore = fs::metadata(dir.path()).unwrap().permissions();
        restore.set_mode(0o755);
        fs::set_permissions(dir.path(), restore).unwrap();

        assert_eq!(info.status, CardStatus::Readonly);
        assert!(info.is_readonly);
    }
}
