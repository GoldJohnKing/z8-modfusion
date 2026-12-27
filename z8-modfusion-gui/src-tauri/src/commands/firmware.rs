use std::{
    path::PathBuf,
    sync::{
        atomic::{AtomicBool, Ordering},
        Arc,
    },
};

use tauri::State;
use z8_modfusion_core::{
    patcher::{validate_official_firmware, FirmwareValidationResult},
    recipe::load_release_manifest,
};

use crate::resolve_resource_dir;

#[derive(Default)]
pub struct FirmwareState {
    pub cancel_flag: Arc<AtomicBool>,
}

#[tauri::command]
pub fn cancel_validate_firmware(state: State<'_, FirmwareState>) {
    state.cancel_flag.store(true, Ordering::SeqCst);
}

#[tauri::command]
pub async fn validate_firmware(
    app: tauri::AppHandle,
    state: State<'_, FirmwareState>,
    path: String,
) -> Result<FirmwareValidationResult, String> {
    state.cancel_flag.store(false, Ordering::SeqCst);
    let cancel_flag = Arc::clone(&state.cancel_flag);
    let resource_dir = resolve_resource_dir(&app)?;

    tauri::async_runtime::spawn_blocking(move || {
        let manifest = load_release_manifest(&resource_dir)?;
        validate_official_firmware(&PathBuf::from(path), &manifest, &cancel_flag)
            .map_err(|e| e.message)
    })
    .await
    .map_err(|e| format!("后台固件校验异常终止: {e}"))?
}
