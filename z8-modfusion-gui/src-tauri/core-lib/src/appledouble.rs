//! macOS stores extended attributes (e.g. `com.apple.provenance`, which the system attaches to
//! every file an app creates) as `._NAME` AppleDouble sidecars on exFAT/FAT volumes. On a camera
//! card this would leave a bogus `._*.bin` next to the real firmware package, so every file the
//! app writes to a card has its sidecar removed afterwards. All helpers are no-ops elsewhere.

use std::path::Path;

/// Remove the `._NAME` sidecar belonging to `path`, if any. The data file itself is untouched.
#[cfg(target_os = "macos")]
pub fn remove_sidecar(path: &Path) {
    if let Some(name) = path.file_name().and_then(|n| n.to_str()) {
        let sidecar = path.with_file_name(format!("._{name}"));
        if sidecar.is_file() {
            let _ = std::fs::remove_file(sidecar);
        }
    }
}

#[cfg(not(target_os = "macos"))]
pub fn remove_sidecar(_path: &Path) {}

/// True when `path` is a sidecar whose data file still exists. macOS deletes such a sidecar
/// together with its data file, so it must not be presented as a separate file.
#[cfg(target_os = "macos")]
pub fn is_paired_sidecar(path: &Path) -> bool {
    path.file_name()
        .and_then(|n| n.to_str())
        .and_then(|n| n.strip_prefix("._"))
        .is_some_and(|data_name| !data_name.is_empty() && path.with_file_name(data_name).exists())
}

#[cfg(not(target_os = "macos"))]
pub fn is_paired_sidecar(_path: &Path) -> bool {
    false
}

#[cfg(all(test, target_os = "macos"))]
mod tests {
    use super::*;
    use std::fs;
    use tempfile::TempDir;

    #[test]
    fn removes_only_the_sidecar_and_detects_pairs() {
        let dir = TempDir::new().unwrap();
        let data = dir.path().join("FW.bin");
        let sidecar = dir.path().join("._FW.bin");
        let orphan = dir.path().join("._GONE.bin");
        for p in [&data, &sidecar, &orphan] {
            fs::write(p, b"x").unwrap();
        }
        assert!(is_paired_sidecar(&sidecar));
        assert!(!is_paired_sidecar(&orphan));
        assert!(!is_paired_sidecar(&data));

        remove_sidecar(&data);
        assert!(data.is_file() && orphan.is_file());
        assert!(!sidecar.exists());
    }
}
