mod commands;

use std::{
    path::PathBuf,
    sync::{Arc, OnceLock},
};
use tauri::Manager;
use z8_modfusion_core::{
    bundle::{default_cache_base, ensure_extracted_from_exe, ExtractedBundle},
    recipe::{load_recipes, load_release_manifest},
    shutter::ShutterManager,
    system::build_app_metadata,
    writer::cleanup_old_build_archives,
};

use commands::{
    cards::{inspect_card_dir, scan_cards},
    firmware::{cancel_validate_firmware, validate_firmware, FirmwareState},
    fwext::{
        fwext_delete_file, fwext_ensure_dir, fwext_list_dir, fwext_read_file, fwext_write_file,
    },
    shutter::{
        cancel_shutter_import, export_shutter_wav, import_shutter_media, preview_shutter_clip,
    },
    system::{
        get_app_metadata, get_app_sha256, get_companion_tool_html, open_external_url,
        open_folder_path, open_resource_file, read_license_text,
    },
    writer::{cancel_write, execute_write, WriterState},
};

static EMBEDDED_BUNDLE: OnceLock<Result<Option<ExtractedBundle>, String>> = OnceLock::new();

fn embedded_bundle() -> Result<Option<&'static ExtractedBundle>, String> {
    let res = EMBEDDED_BUNDLE.get_or_init(|| {
        let exe = std::env::current_exe().map_err(|e| format!("无法定位当前程序路径: {e}"))?;
        let cache = default_cache_base();
        ensure_extracted_from_exe(&exe, &cache)
    });
    match res {
        Ok(Some(b)) => Ok(Some(b)),
        Ok(None) => Ok(None),
        Err(e) => Err(e.clone()),
    }
}

/// Self-check entry point invoked via `--verify-bundle`.
pub fn verify_embedded_bundle() -> Result<String, String> {
    let bundle = embedded_bundle()?
        .ok_or_else(|| "当前可执行文件未包含内嵌单文件资源包（Z8MFOOT1）。".to_string())?;
    let recipes = load_recipes(&bundle.resource_dir)?;
    let rel = load_release_manifest(&bundle.resource_dir)?;
    let meta = build_app_metadata(&bundle.resource_dir, env!("CARGO_PKG_VERSION"))?;

    // Verify patch file and ffmpeg binary exist
    let patch_path = bundle.resource_dir.join("patch").join(&rel.patch.filename);
    if !patch_path.is_file() {
        return Err(format!("缺失内嵌补丁文件: {}", patch_path.display()));
    }
    if !bundle.ffmpeg_bin.is_file() {
        return Err(format!("缺失内嵌精简 FFmpeg: {}", bundle.ffmpeg_bin.display()));
    }
    // Verify all recipe & common assets exist
    for a in &recipes.common_assets {
        if !bundle.resource_dir.join(&a.source).is_file() {
            return Err(format!("缺失公共资源: {}", a.source));
        }
    }
    for r in &recipes.recipes {
        for f in &r.files {
            if !bundle.resource_dir.join(&f.source).is_file() {
                return Err(format!("缺失配方模型: {}", f.source));
            }
        }
    }

    Ok(serde_json::json!({
        "ok": true,
        "cache_hit": bundle.cache_hit,
        "payload_sha256": bundle.payload_sha256,
        "firmware_version": rel.firmware_version,
        "build_id": rel.build_id,
        "recipes_count": recipes.recipes.len(),
        "models_count": recipes.recipes[0].files.len(),
        "components_count": meta.components.len(),
        "ffmpeg_present": bundle.ffmpeg_bin.is_file(),
    })
    .to_string())
}

pub fn resolve_resource_dir(app: &tauri::AppHandle) -> Result<PathBuf, String> {
    if let Some(bundle) = embedded_bundle()? {
        return Ok(bundle.resource_dir.clone());
    }
    if let Ok(res_dir) = app.path().resource_dir() {
        if res_dir.join("recipes.json").is_file() {
            return Ok(res_dir);
        }
        let nested = res_dir.join("resources");
        if nested.join("recipes.json").is_file() {
            return Ok(nested);
        }
    }
    let dev_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("resources");
    if dev_dir.join("recipes.json").is_file() {
        return Ok(dev_dir);
    }
    Err("无法定位内置资源目录（recipes.json 不存在）。请先运行 scripts/build_gui_data.py。".into())
}

pub fn resolve_ffmpeg_bin() -> PathBuf {
    if let Ok(Some(bundle)) = embedded_bundle() {
        if bundle.ffmpeg_bin.is_file() {
            return bundle.ffmpeg_bin.clone();
        }
    }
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
    // Warm up single-file bundle extraction and temp cleanup strictly off the main UI thread
    std::thread::spawn(|| {
        let _ = embedded_bundle();
        cleanup_old_build_archives();
    });

    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .setup(|app| {
            commands::cards::start_device_change_watcher(app.handle().clone());
            Ok(())
        })
        .manage(FirmwareState::default())
        .manage(WriterState::default())
        .manage(Arc::new(ShutterManager::default()))
        .invoke_handler(tauri::generate_handler![
            validate_firmware,
            cancel_validate_firmware,
            scan_cards,
            inspect_card_dir,
            fwext_list_dir,
            fwext_ensure_dir,
            fwext_read_file,
            fwext_write_file,
            fwext_delete_file,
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
