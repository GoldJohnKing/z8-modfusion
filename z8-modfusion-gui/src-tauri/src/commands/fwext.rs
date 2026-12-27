use std::path::PathBuf;

use z8_modfusion_core::fwext_bridge::{
    delete_file, ensure_dir, list_dir, read_file, write_file_atomic, BridgeDirEntry,
};

#[tauri::command]
pub async fn fwext_list_dir(
    card_root: String,
    sub_rel: String,
) -> Result<Vec<BridgeDirEntry>, String> {
    tauri::async_runtime::spawn_blocking(move || list_dir(&PathBuf::from(card_root), &sub_rel))
        .await
        .map_err(|e| format!("读取存储卡目录失败: {e}"))?
}

#[tauri::command]
pub async fn fwext_ensure_dir(card_root: String, sub_rel: String) -> Result<(), String> {
    tauri::async_runtime::spawn_blocking(move || ensure_dir(&PathBuf::from(card_root), &sub_rel))
        .await
        .map_err(|e| format!("创建存储卡目录失败: {e}"))?
}

#[tauri::command]
pub async fn fwext_read_file(card_root: String, rel_path: String) -> Result<Vec<u8>, String> {
    tauri::async_runtime::spawn_blocking(move || read_file(&PathBuf::from(card_root), &rel_path))
        .await
        .map_err(|e| format!("读取存储卡文件失败: {e}"))?
}

#[tauri::command]
pub async fn fwext_write_file(
    card_root: String,
    rel_path: String,
    data: Vec<u8>,
) -> Result<(), String> {
    tauri::async_runtime::spawn_blocking(move || {
        write_file_atomic(&PathBuf::from(card_root), &rel_path, &data)
    })
    .await
    .map_err(|e| format!("写入存储卡文件失败: {e}"))?
}

#[tauri::command]
pub async fn fwext_delete_file(card_root: String, rel_path: String) -> Result<(), String> {
    tauri::async_runtime::spawn_blocking(move || delete_file(&PathBuf::from(card_root), &rel_path))
        .await
        .map_err(|e| format!("删除存储卡文件失败: {e}"))?
}
