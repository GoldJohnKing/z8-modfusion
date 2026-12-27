use std::{
    fs,
    path::PathBuf,
    sync::atomic::AtomicBool,
};

use tauri_plugin_opener::OpenerExt;
use z8_modfusion_core::{
    hash::sha256_file,
    system::{
        build_app_metadata, read_license_file, resolve_safe_resource, stage_resource_to_cache,
        AppMetadata,
    },
};

use crate::resolve_resource_dir;

#[tauri::command]
pub async fn get_app_metadata(app: tauri::AppHandle) -> Result<AppMetadata, String> {
    let resource_dir = resolve_resource_dir(&app)?;
    let version = app.package_info().version.to_string();
    tauri::async_runtime::spawn_blocking(move || build_app_metadata(&resource_dir, &version))
        .await
        .map_err(|e| format!("读取应用元数据失败: {e}"))?
}

#[tauri::command]
pub async fn get_app_sha256() -> Result<String, String> {
    tauri::async_runtime::spawn_blocking(|| {
        let exe = std::env::current_exe().map_err(|e| format!("定位程序文件失败: {e}"))?;
        let flag = AtomicBool::new(false);
        sha256_file(&exe, &flag).map_err(|e| e.to_string())
    })
    .await
    .map_err(|e| format!("计算程序哈希失败: {e}"))?
}

#[tauri::command]
pub async fn read_license_text(app: tauri::AppHandle, filename: String) -> Result<String, String> {
    let resource_dir = resolve_resource_dir(&app)?;
    tauri::async_runtime::spawn_blocking(move || read_license_file(&resource_dir, &filename))
        .await
        .map_err(|e| format!("读取许可文本失败: {e}"))?
}

#[tauri::command]
pub async fn get_companion_tool_html(
    app: tauri::AppHandle,
    rel_path: String,
) -> Result<String, String> {
    let resource_dir = resolve_resource_dir(&app)?;
    tauri::async_runtime::spawn_blocking(move || {
        let path = resolve_safe_resource(&resource_dir, &rel_path)?;
        fs::read_to_string(&path).map_err(|e| format!("读取内嵌网页失败: {e}"))
    })
    .await
    .map_err(|e| format!("加载内嵌工具失败: {e}"))?
}

#[tauri::command]
pub async fn open_resource_file(app: tauri::AppHandle, rel_path: String) -> Result<(), String> {
    let resource_dir = resolve_resource_dir(&app)?;
    let staged = tauri::async_runtime::spawn_blocking(move || {
        stage_resource_to_cache(&resource_dir, &rel_path)
    })
    .await
    .map_err(|e| format!("准备资源文件失败: {e}"))??;

    app.opener()
        .open_path(staged.to_string_lossy().into_owned(), None::<&str>)
        .map_err(|e| format!("无法打开文件: {e}"))
}

#[tauri::command]
pub fn open_external_url(app: tauri::AppHandle, url: String) -> Result<(), String> {
    if !(url.starts_with("https://") || url.starts_with("http://")) {
        return Err("仅允许打开 HTTP(S) 外部链接。".into());
    }
    app.opener()
        .open_url(url, None::<&str>)
        .map_err(|e| format!("无法打开外部浏览器: {e}"))
}

#[tauri::command]
pub fn open_folder_path(app: tauri::AppHandle, path: String) -> Result<(), String> {
    let p = PathBuf::from(&path);
    if !p.exists() {
        return Err(format!("路径不存在: {path}"));
    }
    app.opener()
        .open_path(path, None::<&str>)
        .map_err(|e| format!("无法打开目录: {e}"))
}
