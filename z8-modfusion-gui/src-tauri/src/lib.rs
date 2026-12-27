mod commands;

use std::{path::PathBuf, sync::Arc};
use tauri::Manager;
use z8_modfusion_core::{shutter::ShutterManager, writer::cleanup_old_build_archives};

use commands::{
    cards::{inspect_card_dir, scan_cards},
    firmware::{cancel_validate_firmware, validate_firmware, FirmwareState},
    shutter::{
        cancel_shutter_import, export_shutter_wav, import_shutter_media, preview_shutter_clip,
    },
    system::{
        get_app_metadata, get_app_sha256, get_companion_tool_html, open_external_url,
        open_folder_path, open_resource_file, read_license_text,
    },
    writer::{cancel_write, execute_write, WriterState},
};

pub fn resolve_resource_dir(app: &tauri::AppHandle) -> Result<PathBuf, String> {
    if let Ok(res_dir) = app.path().resource_dir() {
        if res_dir.join("recipes.json").is_file() {
            return Ok(res_dir);
        }
        let nested = res_dir.join("resources");
        if nested.join("recipes.json").is_file() {
            return Ok(nested);
        }
    }
    // Development fallback
    let dev_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("resources");
    if dev_dir.join("recipes.json").is_file() {
        return Ok(dev_dir);
    }
    Err("无法定位内置资源目录（recipes.json 不存在）。请先运行 scripts/build_gui_data.py。".into())
}

pub fn resolve_ffmpeg_bin() -> PathBuf {
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            for name in ["ffmpeg.exe", "ffmpeg-x86_64-pc-windows-msvc.exe", "ffmpeg"] {
                let candidate = dir.join(name);
                if candidate.is_file() {
                    return candidate;
                }
            }
        }
    }
    let dev_bin = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("binaries")
        .join("ffmpeg-x86_64-pc-windows-msvc.exe");
    if dev_bin.is_file() {
        return dev_bin;
    }
    PathBuf::from("ffmpeg")
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    // Asynchronous startup cleanup of previous temporary build folders
    std::thread::spawn(cleanup_old_build_archives);

    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .manage(FirmwareState::default())
        .manage(WriterState::default())
        .manage(Arc::new(ShutterManager::default()))
        .invoke_handler(tauri::generate_handler![
            validate_firmware,
            cancel_validate_firmware,
            scan_cards,
            inspect_card_dir,
            execute_write,
            cancel_write,
            import_shutter_media,
            cancel_shutter_import,
            preview_shutter_clip,
            export_shutter_wav,
            get_app_metadata,
            get_app_sha256,
            read_license_text,
            get_companion_tool_html,
            open_resource_file,
            open_external_url,
            open_folder_path,
        ])
        .run(tauri::generate_context!())
        .expect("error while running Z8 ModFusion GUI");
}
