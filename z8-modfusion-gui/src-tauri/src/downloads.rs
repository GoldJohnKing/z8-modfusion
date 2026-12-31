//! Saves files exported by the embedded offline tools to the user's Downloads folder (macOS).

use std::{
    collections::HashMap,
    path::{Path, PathBuf},
    sync::Mutex,
};

use tauri::{webview::DownloadEvent, Manager, Webview, Wry};
use tauri_plugin_opener::OpenerExt;

/// `dir/name.ext`, or `dir/name 2.ext`, `dir/name 3.ext`… if already taken.
fn unique_path(dir: &Path, file_name: &str) -> PathBuf {
    let first = dir.join(file_name);
    if !first.exists() {
        return first;
    }
    let as_path = Path::new(file_name);
    let stem = as_path
        .file_stem()
        .map(|s| s.to_string_lossy().into_owned())
        .unwrap_or_else(|| file_name.to_string());
    let ext = as_path
        .extension()
        .map(|e| format!(".{}", e.to_string_lossy()))
        .unwrap_or_default();
    (2u32..)
        .map(|n| dir.join(format!("{stem} {n}{ext}")))
        .find(|p| !p.exists())
        .unwrap_or(first)
}

pub fn handler() -> impl Fn(Webview<Wry>, DownloadEvent<'_>) -> bool + Send + Sync + 'static {
    // The Finished event carries no path on macOS, so remember where each URL went.
    let pending: Mutex<HashMap<String, PathBuf>> = Mutex::new(HashMap::new());
    move |webview, event| {
        match event {
            DownloadEvent::Requested { url, destination } => {
                let Ok(dir) = webview.path().download_dir() else {
                    return false;
                };
                let name = destination
                    .file_name()
                    .map(|n| n.to_string_lossy().into_owned())
                    .unwrap_or_else(|| "download".into());
                *destination = unique_path(&dir, &name);
                pending
                    .lock()
                    .unwrap()
                    .insert(url.to_string(), destination.clone());
            }
            DownloadEvent::Finished { url, success, .. } => {
                let saved = pending.lock().unwrap().remove(url.as_str());
                if let (true, Some(path)) = (success, saved) {
                    let _ = webview.opener().reveal_item_in_dir(path);
                }
            }
            _ => {}
        }
        true
    }
}

#[cfg(test)]
mod tests {
    use super::unique_path;

    #[test]
    fn never_overwrites_existing_downloads() {
        let dir = std::env::temp_dir().join(format!("z8-dl-test-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        assert_eq!(unique_path(&dir, "LOOK.NP3"), dir.join("LOOK.NP3"));
        std::fs::write(dir.join("LOOK.NP3"), b"x").unwrap();
        assert_eq!(unique_path(&dir, "LOOK.NP3"), dir.join("LOOK 2.NP3"));
        std::fs::remove_dir_all(&dir).unwrap();
    }
}
