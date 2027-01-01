//! Memory card inspection (cross-platform directory check + Windows/macOS card scan).

use std::{
    fs::{self, OpenOptions},
    path::Path,
};

use serde::Serialize;

use crate::appledouble::is_paired_sidecar;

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

#[cfg(target_os = "macos")]
use crate::cards_macos::query_disk_space;

#[cfg(not(any(windows, target_os = "macos")))]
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
            if !p.is_file() || is_paired_sidecar(&p) {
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

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct WindowsDriveFacts {
    pub is_system_drive: bool,
    pub drive_type: u32,
    pub bus_type: Option<i32>,
    pub removable_media: bool,
    pub media_removable: bool,
    pub media_hotplug: bool,
    pub device_hotplug: bool,
    pub fs_type: String,
    pub has_camera_marker: bool,
}

pub const WIN_DRIVE_REMOVABLE: u32 = 2;
pub const WIN_DRIVE_FIXED: u32 = 3;
pub const WIN_BUS_1394: i32 = 4;
pub const WIN_BUS_USB: i32 = 7;
pub const WIN_BUS_SD: i32 = 12;
pub const WIN_BUS_MMC: i32 = 13;

/// Decide whether a Windows logical volume should appear as a candidate memory card.
/// Returns the display media hint when accepted, or None when excluded.
pub fn classify_windows_drive(facts: &WindowsDriveFacts) -> Option<&'static str> {
    if facts.is_system_drive {
        return None;
    }
    if facts.drive_type == WIN_DRIVE_REMOVABLE {
        return Some("CFexpress / SD 存储卡");
    }
    if facts.drive_type != WIN_DRIVE_FIXED {
        return None;
    }

    let fs_upper = facts.fs_type.trim().to_ascii_uppercase();
    let is_camera_fs = matches!(fs_upper.as_str(), "EXFAT" | "FAT32" | "FAT");
    let is_card_bus = matches!(
        facts.bus_type,
        Some(WIN_BUS_1394 | WIN_BUS_USB | WIN_BUS_SD | WIN_BUS_MMC)
    );
    let is_removable_or_hotplug = facts.removable_media
        || facts.media_removable
        || facts.media_hotplug
        || facts.device_hotplug
        || is_card_bus;

    if is_removable_or_hotplug {
        if is_camera_fs || facts.has_camera_marker {
            return if matches!(facts.bus_type, Some(WIN_BUS_SD | WIN_BUS_MMC)) {
                Some("SD / MMC 存储卡")
            } else {
                Some("USB / 外置读卡器")
            };
        }
        return None;
    }

    // Thunderbolt / USB4 direct-PCIe CFexpress readers can report as non-hotplug fixed NVMe.
    // Require both camera filesystem and camera card marker to avoid listing internal data SSDs.
    if is_camera_fs && facts.has_camera_marker {
        return Some("PCIe / 雷电读卡器");
    }

    None
}

pub fn has_camera_card_marker(root: &Path, volume_name: &str) -> bool {
    let label_upper = volume_name.trim().to_ascii_uppercase();
    if label_upper.contains("NIKON") || label_upper.contains("CFEXPRESS") {
        return true;
    }
    ["DCIM", "NIKON", "FWEXT", "FENESTRA"]
        .iter()
        .any(|dir| root.join(dir).is_dir())
}

#[cfg(windows)]
fn system_drive_letter() -> Option<u8> {
    let val = std::env::var_os("SystemDrive")?;
    let s = val.to_string_lossy();
    let first = s.bytes().next()?.to_ascii_uppercase();
    if first.is_ascii_uppercase() {
        Some(first)
    } else {
        None
    }
}

#[cfg(windows)]
#[repr(C, align(8))]
struct AlignedBuf<const N: usize>([u8; N]);

#[cfg(windows)]
#[derive(Default)]
struct StorageProbe {
    bus_type: Option<i32>,
    removable_media: bool,
    media_removable: bool,
    media_hotplug: bool,
    device_hotplug: bool,
}

#[cfg(windows)]
fn query_storage_probe(letter: char) -> StorageProbe {
    use std::ffi::c_void;
    use windows_sys::Win32::Foundation::{CloseHandle, INVALID_HANDLE_VALUE};
    use windows_sys::Win32::Storage::FileSystem::{
        CreateFileW, FILE_SHARE_READ, FILE_SHARE_WRITE, OPEN_EXISTING,
    };
    use windows_sys::Win32::System::IO::DeviceIoControl;
    use windows_sys::Win32::System::Ioctl::{
        PropertyStandardQuery, StorageDeviceProperty, IOCTL_STORAGE_GET_HOTPLUG_INFO,
        IOCTL_STORAGE_QUERY_PROPERTY, STORAGE_DEVICE_DESCRIPTOR, STORAGE_HOTPLUG_INFO,
        STORAGE_PROPERTY_QUERY,
    };

    let dev_path = format!(r"\\.\{letter}:");
    let wide_dev: Vec<u16> = dev_path.encode_utf16().chain(Some(0)).collect();
    // dwDesiredAccess = 0 allows metadata IOCTL queries without administrator elevation.
    let handle = unsafe {
        CreateFileW(
            wide_dev.as_ptr(),
            0,
            FILE_SHARE_READ | FILE_SHARE_WRITE,
            std::ptr::null(),
            OPEN_EXISTING,
            0,
            std::ptr::null_mut(),
        )
    };
    if handle == INVALID_HANDLE_VALUE {
        return StorageProbe::default();
    }

    let mut probe = StorageProbe::default();

    let query = STORAGE_PROPERTY_QUERY {
        PropertyId: StorageDeviceProperty,
        QueryType: PropertyStandardQuery,
        AdditionalParameters: [0],
    };
    let mut desc_buf = AlignedBuf([0u8; 1024]);
    let mut returned: u32 = 0;
    let desc_ok = unsafe {
        DeviceIoControl(
            handle,
            IOCTL_STORAGE_QUERY_PROPERTY,
            (&query as *const STORAGE_PROPERTY_QUERY).cast::<c_void>(),
            std::mem::size_of::<STORAGE_PROPERTY_QUERY>() as u32,
            desc_buf.0.as_mut_ptr().cast::<c_void>(),
            desc_buf.0.len() as u32,
            &mut returned,
            std::ptr::null_mut(),
        )
    };
    if desc_ok != 0 && (returned as usize) >= std::mem::size_of::<STORAGE_DEVICE_DESCRIPTOR>() {
        let desc = unsafe {
            std::ptr::read_unaligned(desc_buf.0.as_ptr().cast::<STORAGE_DEVICE_DESCRIPTOR>())
        };
        probe.bus_type = Some(desc.BusType);
        probe.removable_media = desc.RemovableMedia != 0;
    }

    let mut hp_buf = AlignedBuf([0u8; 64]);
    let mut hp_returned: u32 = 0;
    let hp_ok = unsafe {
        DeviceIoControl(
            handle,
            IOCTL_STORAGE_GET_HOTPLUG_INFO,
            std::ptr::null(),
            0,
            hp_buf.0.as_mut_ptr().cast::<c_void>(),
            std::mem::size_of::<STORAGE_HOTPLUG_INFO>() as u32,
            &mut hp_returned,
            std::ptr::null_mut(),
        )
    };
    if hp_ok != 0 && (hp_returned as usize) >= std::mem::size_of::<STORAGE_HOTPLUG_INFO>() {
        let hp = unsafe {
            std::ptr::read_unaligned(hp_buf.0.as_ptr().cast::<STORAGE_HOTPLUG_INFO>())
        };
        probe.media_removable = hp.MediaRemovable != 0;
        probe.media_hotplug = hp.MediaHotplug != 0;
        probe.device_hotplug = hp.DeviceHotplug != 0;
    }

    unsafe {
        CloseHandle(handle);
    }

    probe
}

/// Enumerate removable drives and external card readers; returns an empty list on hosts other than
/// Windows and macOS.
#[cfg(windows)]
pub fn scan_removable_cards(required_bytes: u64) -> Vec<CardInfo> {
    use std::ffi::OsString;
    use std::os::windows::ffi::OsStringExt;
    use std::path::PathBuf;
    use windows_sys::Win32::Storage::FileSystem::{
        GetDriveTypeW, GetLogicalDrives, GetVolumeInformationW,
    };

    let sys_letter = system_drive_letter();
    let mask = unsafe { GetLogicalDrives() };
    let mut cards = Vec::new();

    for i in 0..26u32 {
        if (mask & (1 << i)) == 0 {
            continue;
        }
        let letter_byte = b'A' + i as u8;
        let letter = letter_byte as char;
        let is_system_drive = sys_letter == Some(letter_byte);
        if is_system_drive {
            continue;
        }

        let root_str = format!("{letter}:\\");
        let wide_root: Vec<u16> = root_str.encode_utf16().chain(Some(0)).collect();
        let dtype = unsafe { GetDriveTypeW(wide_root.as_ptr()) };
        if dtype != WIN_DRIVE_REMOVABLE && dtype != WIN_DRIVE_FIXED {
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
            // Card reader slot with no media inserted or unreadable volume
            continue;
        }

        let vol_len = vol_buf.iter().position(|&c| c == 0).unwrap_or(0);
        let fs_len = fs_buf.iter().position(|&c| c == 0).unwrap_or(0);
        let vol_name = OsString::from_wide(&vol_buf[..vol_len])
            .to_string_lossy()
            .trim()
            .to_string();
        let fs_name = OsString::from_wide(&fs_buf[..fs_len])
            .to_string_lossy()
            .trim()
            .to_string();

        let path = PathBuf::from(&root_str);
        let probe = if dtype == WIN_DRIVE_FIXED {
            query_storage_probe(letter)
        } else {
            StorageProbe::default()
        };
        let has_camera_marker = if dtype == WIN_DRIVE_FIXED {
            has_camera_card_marker(&path, &vol_name)
        } else {
            false
        };

        let Some(media_hint) = classify_windows_drive(&WindowsDriveFacts {
            is_system_drive,
            drive_type: dtype,
            bus_type: probe.bus_type,
            removable_media: probe.removable_media,
            media_removable: probe.media_removable,
            media_hotplug: probe.media_hotplug,
            device_hotplug: probe.device_hotplug,
            fs_type: fs_name.clone(),
            has_camera_marker,
        }) else {
            continue;
        };

        let vol_display = if vol_name.is_empty() {
            "未命名存储卡".into()
        } else {
            vol_name
        };

        if let Ok(info) = inspect_directory(
            &path,
            required_bytes,
            Some(vol_display),
            Some(if fs_name.is_empty() { "exFAT".into() } else { fs_name }),
            Some(media_hint.into()),
            true,
            None,
        ) {
            cards.push(info);
        }
    }

    cards
}

#[cfg(target_os = "macos")]
pub use crate::cards_macos::scan_removable_cards;

#[cfg(not(any(windows, target_os = "macos")))]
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

    #[test]
    fn classifies_windows_drives_without_false_positives() {
        let base_fixed_nvme = WindowsDriveFacts {
            is_system_drive: false,
            drive_type: WIN_DRIVE_FIXED,
            bus_type: Some(17),
            removable_media: false,
            media_removable: false,
            media_hotplug: false,
            device_hotplug: false,
            fs_type: "NTFS".into(),
            has_camera_marker: false,
        };

        // System drive C: and internal NVMe data drives D:/E:/F:/G: must be excluded
        assert_eq!(
            classify_windows_drive(&WindowsDriveFacts {
                is_system_drive: true,
                ..base_fixed_nvme.clone()
            }),
            None
        );
        assert_eq!(classify_windows_drive(&base_fixed_nvme), None);
        assert_eq!(
            classify_windows_drive(&WindowsDriveFacts {
                has_camera_marker: true,
                ..base_fixed_nvme.clone()
            }),
            None
        );

        // Realtek RTL9210 USB-to-NVMe CFexpress B reader (drive H:) reporting DRIVE_FIXED
        let cfb_rtl9210 = WindowsDriveFacts {
            bus_type: Some(WIN_BUS_USB),
            device_hotplug: true,
            fs_type: "exFAT".into(),
            has_camera_marker: true,
            ..base_fixed_nvme.clone()
        };
        assert_eq!(classify_windows_drive(&cfb_rtl9210), Some("USB / 外置读卡器"));

        // Freshly formatted exFAT CFexpress card without DCIM/NIKON folders yet
        let empty_cfb = WindowsDriveFacts {
            has_camera_marker: false,
            ..cfb_rtl9210
        };
        assert_eq!(classify_windows_drive(&empty_cfb), Some("USB / 外置读卡器"));

        // External USB NTFS backup HDD without camera markers must be excluded
        let usb_backup_hdd = WindowsDriveFacts {
            bus_type: Some(WIN_BUS_USB),
            device_hotplug: true,
            fs_type: "NTFS".into(),
            has_camera_marker: false,
            ..base_fixed_nvme.clone()
        };
        assert_eq!(classify_windows_drive(&usb_backup_hdd), None);

        // Thunderbolt/USB4 direct-PCIe CFexpress reader with camera markers & exFAT
        let tb_cfb = WindowsDriveFacts {
            fs_type: "exFAT".into(),
            has_camera_marker: true,
            ..base_fixed_nvme.clone()
        };
        assert_eq!(classify_windows_drive(&tb_cfb), Some("PCIe / 雷电读卡器"));

        // Standard removable drive stays accepted
        let removable_sd = WindowsDriveFacts {
            drive_type: WIN_DRIVE_REMOVABLE,
            bus_type: None,
            fs_type: "exFAT".into(),
            ..base_fixed_nvme
        };
        assert_eq!(
            classify_windows_drive(&removable_sd),
            Some("CFexpress / SD 存储卡")
        );
    }

    #[test]
    fn detects_camera_card_markers() {
        let dir = TempDir::new().unwrap();
        assert!(!has_camera_card_marker(dir.path(), "DATA"));
        assert!(has_camera_card_marker(dir.path(), "NIKON Z 8  "));
        assert!(has_camera_card_marker(dir.path(), "CFexpress"));

        fs::create_dir(dir.path().join("DCIM")).unwrap();
        assert!(has_camera_card_marker(dir.path(), ""));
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
