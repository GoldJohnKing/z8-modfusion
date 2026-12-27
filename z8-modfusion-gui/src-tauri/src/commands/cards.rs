use std::path::PathBuf;

use z8_modfusion_core::cards::{inspect_directory, scan_removable_cards, CardInfo};

#[tauri::command]
pub async fn scan_cards(required_bytes: u64) -> Result<Vec<CardInfo>, String> {
    tauri::async_runtime::spawn_blocking(move || scan_removable_cards(required_bytes))
        .await
        .map_err(|e| format!("扫描存储卡失败: {e}"))
}

#[tauri::command]
pub async fn inspect_card_dir(path: String, required_bytes: u64) -> Result<CardInfo, String> {
    tauri::async_runtime::spawn_blocking(move || {
        inspect_directory(&PathBuf::from(path), required_bytes, None, None, None, false, None)
    })
    .await
    .map_err(|e| format!("检测目标目录失败: {e}"))?
}
