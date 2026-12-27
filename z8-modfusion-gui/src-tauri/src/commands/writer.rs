use std::sync::{
    atomic::{AtomicBool, Ordering},
    Arc,
};

use tauri::{ipc::Channel, State};
use z8_modfusion_core::writer::{
    run_write_pipeline, WriteError, WriteProgress, WriteRequest, WriteResult,
};

use crate::resolve_resource_dir;

#[derive(Default)]
pub struct WriterState {
    pub cancel_flag: Arc<AtomicBool>,
}

#[tauri::command]
pub fn cancel_write(state: State<'_, WriterState>) {
    state.cancel_flag.store(true, Ordering::SeqCst);
}

#[tauri::command]
pub async fn execute_write(
    app: tauri::AppHandle,
    state: State<'_, WriterState>,
    request: WriteRequest,
    on_progress: Channel<WriteProgress>,
) -> Result<WriteResult, WriteError> {
    state.cancel_flag.store(false, Ordering::SeqCst);
    let cancel_flag = Arc::clone(&state.cancel_flag);
    let resource_dir = resolve_resource_dir(&app)
        .map_err(|e| WriteError::new("RESOURCE_DIR", e, None))?;

    tauri::async_runtime::spawn_blocking(move || {
        run_write_pipeline(&resource_dir, &request, &cancel_flag, |progress| {
            let _ = on_progress.send(progress);
        })
    })
    .await
    .map_err(|e| WriteError::new("JOIN_ERROR", format!("后台写入任务异常终止: {e}"), None))?
}
