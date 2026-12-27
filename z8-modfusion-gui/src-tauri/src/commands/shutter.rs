use std::{path::PathBuf, sync::Arc};

use tauri::{ipc::Channel, State};
use z8_modfusion_core::shutter::{
    ShutterExportResult, ShutterImportProgress, ShutterImportResult, ShutterManager,
};

use crate::resolve_ffmpeg_bin;

#[tauri::command]
pub fn cancel_shutter_import(state: State<'_, Arc<ShutterManager>>) {
    state.cancel_import();
}

#[tauri::command]
pub async fn import_shutter_media(
    state: State<'_, Arc<ShutterManager>>,
    path: String,
    on_progress: Channel<ShutterImportProgress>,
) -> Result<ShutterImportResult, String> {
    let ffmpeg_bin = resolve_ffmpeg_bin();
    let mgr = Arc::clone(state.inner());
    tauri::async_runtime::spawn_blocking(move || {
        mgr.import_media(&ffmpeg_bin, &PathBuf::from(path), |p| {
            let _ = on_progress.send(p);
        })
    })
    .await
    .map_err(|e| format!("后台音频解码异常终止: {e}"))?
}

#[tauri::command]
pub async fn preview_shutter_clip(
    state: State<'_, Arc<ShutterManager>>,
    session_id: String,
    start_sec: f64,
    end_sec: f64,
) -> Result<Vec<u8>, String> {
    let mgr = Arc::clone(state.inner());
    tauri::async_runtime::spawn_blocking(move || {
        let (wav, _, _) = mgr.render_session_clip(&session_id, start_sec, end_sec)?;
        Ok(wav)
    })
    .await
    .map_err(|e| format!("生成试听音频失败: {e}"))?
}

#[tauri::command]
pub async fn export_shutter_wav(
    state: State<'_, Arc<ShutterManager>>,
    session_id: String,
    start_sec: f64,
    end_sec: f64,
    filename: String,
    target_mode: String,
    card_root: Option<String>,
) -> Result<ShutterExportResult, String> {
    let target_root = if target_mode == "card" {
        let root = card_root
            .filter(|s| !s.trim().is_empty())
            .ok_or_else(|| "请先在首页选择有效的存储卡或目标目录。".to_string())?;
        PathBuf::from(root)
    } else {
        std::env::current_exe()
            .ok()
            .and_then(|p| p.parent().map(PathBuf::from))
            .unwrap_or_else(|| PathBuf::from("."))
    };

    let mgr = Arc::clone(state.inner());
    tauri::async_runtime::spawn_blocking(move || {
        mgr.export_session_clip(&session_id, start_sec, end_sec, &filename, &target_root)
    })
    .await
    .map_err(|e| format!("导出快门声失败: {e}"))?
}
