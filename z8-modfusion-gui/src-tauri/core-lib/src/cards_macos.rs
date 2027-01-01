//! macOS memory card discovery and mount/unmount notifications via DiskArbitration.

use std::{
    ffi::{c_void, CStr},
    path::{Path, PathBuf},
    ptr,
};

use core_foundation::{
    base::{kCFAllocatorDefault, CFType, CFTypeRef, TCFType},
    boolean::CFBoolean,
    dictionary::{CFDictionary, CFDictionaryRef},
    runloop::{kCFRunLoopDefaultMode, CFRunLoop, CFRunLoopRef},
    string::{CFString, CFStringRef},
    url::{CFURLRef, CFURL},
};
use core_foundation::array::CFArrayRef;

use crate::cards::{has_camera_card_marker, inspect_directory, CardInfo};

type DASessionRef = *const c_void;
type DADiskRef = *const c_void;
type DescriptionChangedCallback = extern "C" fn(DADiskRef, CFArrayRef, *mut c_void);
type DisappearedCallback = extern "C" fn(DADiskRef, *mut c_void);

#[link(name = "DiskArbitration", kind = "framework")]
extern "C" {
    static kDADiskDescriptionDeviceInternalKey: CFStringRef;
    static kDADiskDescriptionDeviceProtocolKey: CFStringRef;
    static kDADiskDescriptionMediaEjectableKey: CFStringRef;
    static kDADiskDescriptionMediaRemovableKey: CFStringRef;
    static kDADiskDescriptionVolumeKindKey: CFStringRef;
    static kDADiskDescriptionVolumeNameKey: CFStringRef;
    static kDADiskDescriptionWatchVolumePath: CFArrayRef;

    fn DASessionCreate(allocator: *const c_void) -> DASessionRef;
    fn DASessionScheduleWithRunLoop(session: DASessionRef, rl: CFRunLoopRef, mode: CFStringRef);
    fn DADiskCreateFromVolumePath(
        allocator: *const c_void,
        session: DASessionRef,
        path: CFURLRef,
    ) -> DADiskRef;
    fn DADiskCopyDescription(disk: DADiskRef) -> CFDictionaryRef;
    fn DARegisterDiskDescriptionChangedCallback(
        session: DASessionRef,
        matching: CFDictionaryRef,
        watch: CFArrayRef,
        callback: DescriptionChangedCallback,
        context: *mut c_void,
    );
    fn DARegisterDiskDisappearedCallback(
        session: DASessionRef,
        matching: CFDictionaryRef,
        callback: DisappearedCallback,
        context: *mut c_void,
    );
}

#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct MacVolumeFacts {
    /// Filesystem kind as reported by the system, e.g. `exfat`, `msdos`, `apfs`.
    pub fs_kind: String,
    /// Bus name, e.g. `USB`, `Secure Digital`, `PCI-Express`, `Virtual Interface`.
    pub protocol: String,
    /// Unknown when the system does not report device locality.
    pub internal: Option<bool>,
    pub removable: bool,
    pub ejectable: bool,
}

/// Decide whether a mounted volume should appear as a candidate memory card. Cameras only read
/// FAT-family cards, so other filesystems (Time Machine, APFS SSDs) are always excluded.
/// `has_camera_marker` is only evaluated for volumes the hardware facts cannot settle, because
/// looking inside a volume may trigger a macOS privacy prompt.
pub fn classify_mac_volume(
    facts: &MacVolumeFacts,
    has_camera_marker: impl FnOnce() -> bool,
) -> Option<&'static str> {
    if !matches!(facts.fs_kind.to_ascii_lowercase().as_str(), "exfat" | "msdos") {
        return None;
    }
    let protocol = facts.protocol.to_ascii_lowercase();
    // Disk images claim to be external and removable; only list images of actual camera cards.
    if protocol.contains("virtual") || protocol.contains("disk image") {
        return has_camera_marker().then_some("磁盘映像");
    }
    if protocol.contains("secure digital") {
        return Some("SD 存储卡");
    }
    if protocol == "usb" {
        return Some("USB / 外置读卡器");
    }
    if facts.internal == Some(false) || facts.removable || facts.ejectable {
        return Some("外置读卡器");
    }
    has_camera_marker().then_some("PCIe / 雷电读卡器")
}

fn fs_display_name(kind: &str) -> String {
    match kind.to_ascii_lowercase().as_str() {
        "exfat" => "exFAT".into(),
        "msdos" => "FAT32".into(),
        _ => kind.to_string(),
    }
}

struct MountedVolume {
    path: PathBuf,
    fs_kind: String,
}

fn c_chars_to_string(buf: &[libc::c_char]) -> String {
    // SAFETY: the kernel NUL-terminates the fixed-size name fields of `statfs`.
    unsafe { CStr::from_ptr(buf.as_ptr()) }
        .to_string_lossy()
        .into_owned()
}

/// User-visible local volumes under /Volumes (excludes the system volume and hidden mounts).
fn mounted_volumes() -> Vec<MountedVolume> {
    // SAFETY: a null buffer asks for the mount count; the second call is given the exact byte
    // size of the allocation and returns how many entries it initialized.
    let entries = unsafe {
        let count = libc::getfsstat(ptr::null_mut(), 0, libc::MNT_NOWAIT);
        if count <= 0 {
            return Vec::new();
        }
        let capacity = count as usize + 8;
        let mut buf: Vec<libc::statfs> = Vec::with_capacity(capacity);
        let bytes = capacity * std::mem::size_of::<libc::statfs>();
        let filled = libc::getfsstat(buf.as_mut_ptr(), bytes as libc::c_int, libc::MNT_NOWAIT);
        if filled <= 0 {
            return Vec::new();
        }
        buf.set_len((filled as usize).min(capacity));
        buf
    };

    entries
        .iter()
        .filter(|e| {
            e.f_flags & libc::MNT_LOCAL as u32 != 0 && e.f_flags & libc::MNT_DONTBROWSE as u32 == 0
        })
        .map(|e| MountedVolume {
            path: PathBuf::from(c_chars_to_string(&e.f_mntonname)),
            fs_kind: c_chars_to_string(&e.f_fstypename),
        })
        .filter(|v| v.path.starts_with("/Volumes"))
        .collect()
}

/// (available, total) bytes of the volume containing `path`.
pub fn query_disk_space(path: &Path) -> Option<(u64, u64)> {
    use std::os::unix::ffi::OsStrExt;
    let c_path = std::ffi::CString::new(path.as_os_str().as_bytes()).ok()?;
    let mut st = std::mem::MaybeUninit::<libc::statfs>::uninit();
    // SAFETY: `c_path` is NUL-terminated and `st` is only read after statfs reports success.
    let st = unsafe {
        if libc::statfs(c_path.as_ptr(), st.as_mut_ptr()) != 0 {
            return None;
        }
        st.assume_init()
    };
    let block = st.f_bsize as u64;
    Some((st.f_bavail * block, st.f_blocks * block))
}

fn describe_volume(session: DASessionRef, path: &Path) -> Option<(MacVolumeFacts, String)> {
    let url = CFURL::from_path(path, true)?;
    // SAFETY: both functions follow the Create/Copy rule. The disk is released once and the
    // description is owned by the CFDictionary wrapper.
    let desc: CFDictionary<CFString, CFType> = unsafe {
        let disk =
            DADiskCreateFromVolumePath(kCFAllocatorDefault, session, url.as_concrete_TypeRef());
        if disk.is_null() {
            return None;
        }
        let raw = DADiskCopyDescription(disk);
        core_foundation::base::CFRelease(disk as CFTypeRef);
        if raw.is_null() {
            return None;
        }
        CFDictionary::wrap_under_create_rule(raw)
    };

    let get = |key: CFStringRef| {
        // SAFETY: `key` is a constant CFString exported by DiskArbitration.
        let key = unsafe { CFString::wrap_under_get_rule(key) };
        desc.find(&key).map(|v| v.clone())
    };
    let text = |key| {
        get(key)
            .and_then(|v| v.downcast::<CFString>())
            .map(|s| s.to_string())
            .unwrap_or_default()
    };
    let flag = |key| {
        get(key)
            .and_then(|v| v.downcast::<CFBoolean>())
            .map(bool::from)
    };

    // SAFETY: reading constant pointers exported by the DiskArbitration framework.
    unsafe {
        Some((
            MacVolumeFacts {
                fs_kind: text(kDADiskDescriptionVolumeKindKey),
                protocol: text(kDADiskDescriptionDeviceProtocolKey),
                internal: flag(kDADiskDescriptionDeviceInternalKey),
                removable: flag(kDADiskDescriptionMediaRemovableKey).unwrap_or(false),
                ejectable: flag(kDADiskDescriptionMediaEjectableKey).unwrap_or(false),
            },
            text(kDADiskDescriptionVolumeNameKey),
        ))
    }
}

/// Enumerate mounted camera cards and card readers.
pub fn scan_removable_cards(required_bytes: u64) -> Vec<CardInfo> {
    // SAFETY: Create rule; released below after the last use.
    let session = unsafe { DASessionCreate(kCFAllocatorDefault) };
    if session.is_null() {
        return Vec::new();
    }

    let mut cards = Vec::new();
    for vol in mounted_volumes() {
        let Some((mut facts, name)) = describe_volume(session, &vol.path) else {
            continue;
        };
        if facts.fs_kind.is_empty() {
            facts.fs_kind = vol.fs_kind;
        }
        let Some(hint) = classify_mac_volume(&facts, || has_camera_card_marker(&vol.path, &name))
        else {
            continue;
        };
        let display_name = if name.trim().is_empty() {
            "未命名存储卡".to_string()
        } else {
            name.trim().to_string()
        };
        if let Ok(mut info) = inspect_directory(
            &vol.path,
            required_bytes,
            Some(display_name.clone()),
            Some(fs_display_name(&facts.fs_kind)),
            Some(hint.into()),
            true,
            None,
        ) {
            // The mount point already ends in the volume name; do not show it twice.
            info.label = display_name;
            cards.push(info);
        }
    }

    // SAFETY: balances DASessionCreate.
    unsafe { core_foundation::base::CFRelease(session as CFTypeRef) };
    cards
}

type ChangeHandler = Box<dyn Fn() + Send>;

extern "C" fn on_description_changed(_disk: DADiskRef, _keys: CFArrayRef, ctx: *mut c_void) {
    // SAFETY: `ctx` is the leaked ChangeHandler registered in `watch_volume_changes`.
    unsafe { (*(ctx as *const ChangeHandler))() }
}

extern "C" fn on_disappeared(_disk: DADiskRef, ctx: *mut c_void) {
    // SAFETY: as above.
    unsafe { (*(ctx as *const ChangeHandler))() }
}

/// Call `handler` whenever a volume is mounted, unmounted or unplugged. Lives for the whole
/// process on its own run-loop thread.
pub fn watch_volume_changes(handler: impl Fn() + Send + 'static) {
    let handler: ChangeHandler = Box::new(handler);
    let _ = std::thread::Builder::new()
        .name("z8-volume-watcher".into())
        .spawn(move || {
            // SAFETY: the session and handler are intentionally never freed, so the callback
            // context stays valid for as long as the run loop below can deliver events.
            unsafe {
                let session = DASessionCreate(kCFAllocatorDefault);
                if session.is_null() {
                    return;
                }
                let ctx = Box::into_raw(Box::new(handler)) as *mut c_void;
                DARegisterDiskDescriptionChangedCallback(
                    session,
                    ptr::null(),
                    kDADiskDescriptionWatchVolumePath,
                    on_description_changed,
                    ctx,
                );
                DARegisterDiskDisappearedCallback(session, ptr::null(), on_disappeared, ctx);
                DASessionScheduleWithRunLoop(
                    session,
                    CFRunLoop::get_current().as_concrete_TypeRef(),
                    kCFRunLoopDefaultMode,
                );
            }
            CFRunLoop::run_current();
        });
}

#[cfg(test)]
mod tests {
    use super::*;

    fn facts(fs: &str, protocol: &str, internal: bool, removable: bool) -> MacVolumeFacts {
        MacVolumeFacts {
            fs_kind: fs.into(),
            protocol: protocol.into(),
            internal: Some(internal),
            removable,
            ejectable: removable,
        }
    }

    #[test]
    fn classifies_card_readers_without_false_positives() {
        let no = || false;
        let yes = || true;
        // Built-in MacBook SD slot is an *internal* device.
        assert_eq!(
            classify_mac_volume(&facts("exfat", "Secure Digital", true, true), no),
            Some("SD 存储卡")
        );
        // USB CFexpress readers report fixed media, with or without DCIM folders.
        assert_eq!(
            classify_mac_volume(&facts("exfat", "USB", false, false), no),
            Some("USB / 外置读卡器")
        );
        assert_eq!(
            classify_mac_volume(&facts("msdos", "PCI-Express", false, false), no),
            Some("外置读卡器")
        );
        // External APFS/HFS+ drives are never cards, even with a DCIM folder on them.
        assert_eq!(classify_mac_volume(&facts("apfs", "USB", false, true), yes), None);
        assert_eq!(classify_mac_volume(&facts("hfs", "USB", false, true), yes), None);
        // Internal exFAT partitions and disk images need a camera marker.
        assert_eq!(classify_mac_volume(&facts("exfat", "PCI-Express", true, false), no), None);
        assert_eq!(
            classify_mac_volume(&facts("exfat", "PCI-Express", true, false), yes),
            Some("PCIe / 雷电读卡器")
        );
        let image = facts("exfat", "Virtual Interface", false, true);
        assert_eq!(classify_mac_volume(&image, no), None);
        assert_eq!(classify_mac_volume(&image, yes), Some("磁盘映像"));
    }

    #[test]
    fn reads_real_volume_facts() {
        let (free, total) = query_disk_space(Path::new("/")).unwrap();
        assert!(free > 0 && total >= free);
        assert!(query_disk_space(Path::new("/nonexistent-z8")).is_none());
        assert!(mounted_volumes().iter().all(|v| v.path != Path::new("/")));
    }
}
