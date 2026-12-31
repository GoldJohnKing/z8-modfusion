//! Atomic, cancellable firmware + FWEXT card writer with full read-back SHA-256 verification.

use std::{
    collections::HashSet,
    fs::{self, File},
    io::{BufReader, BufWriter, Read, Write},
    path::{Path, PathBuf},
    sync::atomic::{AtomicBool, Ordering},
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

use serde::{Deserialize, Serialize};

use crate::{
    appledouble::remove_sidecar,
    hash::{sha256_file_with_progress, HashError, IO_BUF_SIZE},
    patcher::synthesize_package,
    recipe::{load_recipes, load_release_manifest},
};

pub const PROGRESS_THROTTLE: Duration = Duration::from_millis(60);
pub const CARD_TMP_SUFFIX: &str = ".z8aio-tmp";
pub const TEMP_ROOT_NAME: &str = "z8-modfusion";
pub const BUILD_DIR_PREFIX: &str = "build-";

#[derive(Debug, Clone, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum WriteMode {
    Full,
    ModelsOnly,
}

#[derive(Debug, Clone, Deserialize)]
pub struct WriteRequest {
    pub mode: WriteMode,
    pub recipe_id: String,
    pub card_root: String,
    pub official_firmware_path: Option<String>,
    #[serde(default)]
    pub delete_old_bins: Vec<String>,
}

#[derive(Debug, Clone, Serialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum ProgressStage {
    Preparing,
    Migrating,
    Writing,
    Verifying,
    Finalizing,
}

#[derive(Debug, Clone, Serialize)]
pub struct WriteProgress {
    pub stage: ProgressStage,
    pub percent: f32,
    pub current_file: String,
    pub bytes_done: u64,
    pub bytes_total: u64,
    pub message: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct FileVerification {
    pub target: String,
    pub size_bytes: u64,
    pub sha256: String,
    pub verified: bool,
}

#[derive(Debug, Clone, Serialize)]
pub struct WriteResult {
    pub build_id: String,
    pub firmware_version: String,
    pub output_filename: Option<String>,
    pub recipe_id: String,
    pub recipe_name: String,
    pub card_root: String,
    pub archive_dir: String,
    pub renamed_fenestra: bool,
    pub coexistence_warning: Option<String>,
    pub removed_old_bins: Vec<String>,
    pub removed_stale_models: Vec<String>,
    pub files: Vec<FileVerification>,
}

#[derive(Debug, Clone, Serialize)]
pub struct WriteError {
    pub code: String,
    pub message: String,
    pub failed_file: Option<String>,
}

impl WriteError {
    pub fn new(
        code: impl Into<String>,
        message: impl Into<String>,
        failed_file: Option<String>,
    ) -> Self {
        Self {
            code: code.into(),
            message: message.into(),
            failed_file,
        }
    }
}

#[derive(Debug, Clone)]
struct CopyTask {
    source: PathBuf,
    target_rel: String,
    expected_sha256: String,
    size_bytes: u64,
}

fn check_cancelled(cancel_flag: &AtomicBool) -> Result<(), WriteError> {
    if cancel_flag.load(Ordering::Relaxed) {
        return Err(WriteError::new("CANCELLED", "操作已由用户取消。", None));
    }
    Ok(())
}

/// Best-effort cleanup of previous build archive folders under %TEMP%/z8-modfusion/.
pub fn cleanup_old_build_archives() {
    let root = std::env::temp_dir().join(TEMP_ROOT_NAME);
    if let Ok(entries) = fs::read_dir(&root) {
        for entry in entries.flatten() {
            let p = entry.path();
            if let Some(name) = p.file_name().and_then(|n| n.to_str()) {
                if name.starts_with(BUILD_DIR_PREFIX) && p.is_dir() {
                    let _ = fs::remove_dir_all(&p);
                }
            }
        }
    }
}

fn clean_tmp_leftovers(dir: &Path) {
    if let Ok(entries) = fs::read_dir(dir) {
        for entry in entries.flatten() {
            let p = entry.path();
            if p.is_file() {
                if let Some(name) = p.file_name().and_then(|n| n.to_str()) {
                    if name.ends_with(CARD_TMP_SUFFIX) {
                        let _ = fs::remove_file(&p);
                    }
                }
            }
        }
    }
}

/// Validate a relative target path to prevent escaping card_root.
fn safe_card_join(card_root: &Path, rel: &str) -> Result<PathBuf, WriteError> {
    if rel.is_empty() || rel.starts_with('/') || rel.contains('\\') {
        return Err(WriteError::new("INVALID_TARGET", format!("非法目标路径: {rel}"), None));
    }
    let mut out = card_root.to_path_buf();
    for part in rel.split('/') {
        if part.is_empty() || part == "." || part == ".." {
            return Err(WriteError::new("INVALID_TARGET", format!("目标路径包含非法片段: {rel}"), None));
        }
        out.push(part);
    }
    Ok(out)
}

/// Core synchronous write pipeline (invoked from Tokio spawn_blocking in Tauri).
pub fn run_write_pipeline<F>(
    resource_dir: &Path,
    req: &WriteRequest,
    cancel_flag: &AtomicBool,
    mut emit: F,
) -> Result<WriteResult, WriteError>
where
    F: FnMut(WriteProgress),
{
    let mut last_emit = Instant::now() - PROGRESS_THROTTLE;
    let mut emit_throttled = |force: bool, payload: WriteProgress| {
        if force || last_emit.elapsed() >= PROGRESS_THROTTLE {
            emit(payload);
            last_emit = Instant::now();
        }
    };

    let card_root = PathBuf::from(&req.card_root);
    if !card_root.exists() || !card_root.is_dir() {
        return Err(WriteError::new(
            "CARD_NOT_FOUND",
            format!("目标存储卡路径不可访问: {}", req.card_root),
            None,
        ));
    }

    emit_throttled(
        true,
        WriteProgress {
            stage: ProgressStage::Preparing,
            percent: 2.0,
            current_file: "recipes.json".into(),
            bytes_done: 0,
            bytes_total: 0,
            message: "正在解析配方与发布清单…".into(),
        },
    );

    let recipes_manifest = load_recipes(resource_dir)
        .map_err(|e| WriteError::new("RECIPE_LOAD", e, None))?;
    let release_manifest = load_release_manifest(resource_dir)
        .map_err(|e| WriteError::new("MANIFEST_LOAD", e, None))?;

    let recipe = recipes_manifest
        .recipes
        .iter()
        .find(|r| r.id == req.recipe_id)
        .ok_or_else(|| {
            WriteError::new("RECIPE_NOT_FOUND", format!("未找到指定配方: {}", req.recipe_id), None)
        })?;

    cleanup_old_build_archives();
    let ts = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs();
    let archive_dir = std::env::temp_dir()
        .join(TEMP_ROOT_NAME)
        .join(format!("{BUILD_DIR_PREFIX}{}-{ts}", release_manifest.build_id));
    fs::create_dir_all(&archive_dir)
        .map_err(|e| WriteError::new("ARCHIVE_MKDIR", format!("创建留档目录失败: {e}"), None))?;

    let mut tasks: Vec<CopyTask> = Vec::new();
    let mut output_filename: Option<String> = None;

    if matches!(req.mode, WriteMode::Full) {
        let official_path = req.official_firmware_path.as_deref().ok_or_else(|| {
            WriteError::new("MISSING_FIRMWARE", "完整刷写模式需要提供官方 Z_8_0311.bin。", None)
        })?;
        check_cancelled(cancel_flag)?;

        let out_name = release_manifest.output.filename.clone();
        emit_throttled(
            true,
            WriteProgress {
                stage: ProgressStage::Preparing,
                percent: 5.0,
                current_file: out_name.clone(),
                bytes_done: 0,
                bytes_total: 0,
                message: format!("正在合成并校验 {out_name}…"),
            },
        );

        let patch_path = resource_dir.join("patch").join(&release_manifest.patch.filename);
        let staged_fw = archive_dir.join(&out_name);
        let synth = synthesize_package(
            Path::new(official_path),
            &patch_path,
            &release_manifest,
            &staged_fw,
            cancel_flag,
        )
        .map_err(|e| WriteError::new(e.code, e.message, Some(out_name.clone())))?;

        tasks.push(CopyTask {
            source: staged_fw,
            target_rel: out_name.clone(),
            expected_sha256: synth.sha256,
            size_bytes: synth.size_bytes,
        });
        output_filename = Some(out_name);
    }

    let mut active_fwext_names: HashSet<String> = HashSet::new();
    for common in &recipes_manifest.common_assets {
        if let Some(fname) = common.target.strip_prefix("FWEXT/") {
            active_fwext_names.insert(fname.to_ascii_uppercase());
        }
        tasks.push(CopyTask {
            source: resource_dir.join(&common.source),
            target_rel: common.target.clone(),
            expected_sha256: common.sha256.to_lowercase(),
            size_bytes: common.size_bytes,
        });
    }
    for asset in &recipe.files {
        if let Some(fname) = asset.target.strip_prefix("FWEXT/") {
            active_fwext_names.insert(fname.to_ascii_uppercase());
        }
        tasks.push(CopyTask {
            source: resource_dir.join(&asset.source),
            target_rel: asset.target.clone(),
            expected_sha256: asset.sha256.to_lowercase(),
            size_bytes: asset.size_bytes,
        });
    }

    let total_bytes: u64 = tasks.iter().map(|t| t.size_bytes).sum();

    // 2. Clean leftover tmp files & migrate legacy FENESTRA -> FWEXT safely
    check_cancelled(cancel_flag)?;
    clean_tmp_leftovers(&card_root);
    let fenestra_dir = card_root.join("FENESTRA");
    let fwext_dir = card_root.join("FWEXT");
    let mut renamed_fenestra = false;
    let mut coexistence_warning = None;

    if fenestra_dir.is_dir() && !fwext_dir.is_dir() {
        emit_throttled(
            true,
            WriteProgress {
                stage: ProgressStage::Migrating,
                percent: 9.0,
                current_file: "FENESTRA → FWEXT".into(),
                bytes_done: 0,
                bytes_total: total_bytes,
                message: "正在将旧版 FENESTRA 目录无损重命名为 FWEXT…".into(),
            },
        );
        fs::rename(&fenestra_dir, &fwext_dir).map_err(|e| {
            WriteError::new("MIGRATE_FAILED", format!("重命名 FENESTRA 目录失败: {e}"), None)
        })?;
        renamed_fenestra = true;
    } else if fenestra_dir.is_dir() && fwext_dir.is_dir() {
        coexistence_warning = Some(
            "存储卡同时存在 FENESTRA 与 FWEXT 目录。已保留 FENESTRA 不动，建议升级后手动删除闲置目录。"
                .into(),
        );
    }
    if fwext_dir.is_dir() {
        clean_tmp_leftovers(&fwext_dir);
    }

    // 3. Atomic streaming writes (10%..=65%)
    let mut written_bytes: u64 = 0;
    for task in &tasks {
        check_cancelled(cancel_flag)?;
        let dest = safe_card_join(&card_root, &task.target_rel)?;
        if let Some(parent) = dest.parent() {
            fs::create_dir_all(parent).map_err(|e| {
                WriteError::new(
                    "MKDIR_FAILED",
                    format!("创建目录失败: {e}"),
                    Some(task.target_rel.clone()),
                )
            })?;
            if parent != card_root {
                remove_sidecar(parent);
            }
        }

        atomic_copy_streaming(&task.source, &dest, cancel_flag, |chunk| {
            written_bytes += chunk;
            let pct = if total_bytes > 0 {
                10.0 + (written_bytes as f32 / total_bytes as f32) * 55.0
            } else {
                65.0
            };
            emit_throttled(
                false,
                WriteProgress {
                    stage: ProgressStage::Writing,
                    percent: pct.min(65.0),
                    current_file: task.target_rel.clone(),
                    bytes_done: written_bytes,
                    bytes_total: total_bytes,
                    message: format!("正在写入 {}", task.target_rel),
                },
            );
        })
        .map_err(|mut err| {
            err.failed_file = Some(task.target_rel.clone());
            err
        })?;
    }

    // Remove stale owned model files in FWEXT/ not in active recipe (never touch user files)
    let mut removed_stale_models = Vec::new();
    if fwext_dir.is_dir() {
        for owned in &release_manifest.card_models.owned_names {
            let owned_upper = owned.to_ascii_uppercase();
            if active_fwext_names.contains(&owned_upper) {
                continue;
            }
            let stale_path = fwext_dir.join(owned);
            if stale_path.is_file() && fs::remove_file(&stale_path).is_ok() {
                removed_stale_models.push(owned.clone());
            }
        }
    }

    // 4. Full read-back SHA-256 verification (65%..=96%)
    let mut verified_bytes: u64 = 0;
    let mut verifications: Vec<FileVerification> = Vec::with_capacity(tasks.len());
    for task in &tasks {
        check_cancelled(cancel_flag)?;
        let dest = safe_card_join(&card_root, &task.target_rel)?;
        let actual_sha = sha256_file_with_progress(&dest, cancel_flag, |chunk| {
            verified_bytes += chunk;
            let pct = if total_bytes > 0 {
                65.0 + (verified_bytes as f32 / total_bytes as f32) * 31.0
            } else {
                96.0
            };
            emit_throttled(
                false,
                WriteProgress {
                    stage: ProgressStage::Verifying,
                    percent: pct.min(96.0),
                    current_file: task.target_rel.clone(),
                    bytes_done: verified_bytes,
                    bytes_total: total_bytes,
                    message: format!("正在读回校验 {}", task.target_rel),
                },
            );
        })
        .map_err(|e| match e {
            HashError::Cancelled => WriteError::new("CANCELLED", "操作已由用户取消。", None),
            HashError::Io(m) => WriteError::new("DISCONNECTED", m, Some(task.target_rel.clone())),
        })?;

        if actual_sha != task.expected_sha256 {
            return Err(WriteError::new(
                "HASH_MISMATCH",
                format!(
                    "{} 读回 SHA-256 与预期不一致（怀疑存储卡坏块或传输中断）。",
                    task.target_rel
                ),
                Some(task.target_rel.clone()),
            ));
        }

        verifications.push(FileVerification {
            target: task.target_rel.clone(),
            size_bytes: task.size_bytes,
            sha256: actual_sha,
            verified: true,
        });
    }

    // 5. Delete user-confirmed old .bin files ONLY AFTER all read-back verifications pass
    let protected_lower = output_filename
        .as_deref()
        .map(|s| s.to_ascii_lowercase());
    let mut removed_old_bins: Vec<String> = Vec::new();
    for old_name in &req.delete_old_bins {
        if old_name.is_empty()
            || old_name.contains(['/', '\\'])
            || old_name == "."
            || old_name == ".."
        {
            continue;
        }
        if let Some(ref protected) = protected_lower {
            if old_name.to_ascii_lowercase() == *protected {
                continue;
            }
        }
        let old_path = card_root.join(old_name);
        if old_path.is_file() && fs::remove_file(&old_path).is_ok() {
            removed_old_bins.push(old_name.clone());
        }
    }

    // 6. Write verification.json archive report
    let result = WriteResult {
        build_id: release_manifest.build_id.clone(),
        firmware_version: release_manifest.firmware_version.clone(),
        output_filename,
        recipe_id: recipe.id.clone(),
        recipe_name: recipe.name.clone(),
        card_root: req.card_root.clone(),
        archive_dir: archive_dir.to_string_lossy().into_owned(),
        renamed_fenestra,
        coexistence_warning,
        removed_old_bins,
        removed_stale_models,
        files: verifications,
    };

    let report_path = archive_dir.join("verification.json");
    if let Ok(json) = serde_json::to_string_pretty(&result) {
        let _ = fs::write(report_path, json);
    }

    emit_throttled(
        true,
        WriteProgress {
            stage: ProgressStage::Finalizing,
            percent: 100.0,
            current_file: String::new(),
            bytes_done: total_bytes,
            bytes_total: total_bytes,
            message: "写入与读回校验全部完成".into(),
        },
    );

    Ok(result)
}

fn atomic_copy_streaming<F>(
    src: &Path,
    dest: &Path,
    cancel_flag: &AtomicBool,
    mut on_chunk: F,
) -> Result<(), WriteError>
where
    F: FnMut(u64),
{
    let src_file = File::open(src).map_err(|e| {
        WriteError::new("OPEN_SRC", format!("无法读取源文件 {}: {e}", src.display()), None)
    })?;

    let tmp_name = format!(
        "{}{CARD_TMP_SUFFIX}",
        dest.file_name()
            .map(|n| n.to_string_lossy())
            .unwrap_or_default()
    );
    let tmp_dest = dest.with_file_name(tmp_name);

    let dest_file = File::create(&tmp_dest).map_err(|e| {
        WriteError::new(
            "CREATE_DEST",
            format!("无法创建目标临时文件 {}: {e}", tmp_dest.display()),
            None,
        )
    })?;

    let mut reader = BufReader::with_capacity(IO_BUF_SIZE, src_file);
    let mut writer = BufWriter::with_capacity(IO_BUF_SIZE, dest_file);
    let mut buf = vec![0u8; IO_BUF_SIZE];

    let copy_res: Result<(), WriteError> = (|| {
        loop {
            check_cancelled(cancel_flag)?;
            let n = reader
                .read(&mut buf)
                .map_err(|e| WriteError::new("READ_IO", format!("读取源文件出错: {e}"), None))?;
            if n == 0 {
                break;
            }
            writer.write_all(&buf[..n]).map_err(|e| {
                WriteError::new(
                    "DISCONNECTED",
                    format!("写入存储卡出错（可能已断开或写保护）: {e}"),
                    None,
                )
            })?;
            on_chunk(n as u64);
        }
        writer
            .flush()
            .map_err(|e| WriteError::new("FLUSH_IO", format!("刷新缓存失败: {e}"), None))?;
        let inner = writer
            .into_inner()
            .map_err(|e| WriteError::new("FLUSH_IO", format!("完成写入缓冲失败: {e}"), None))?;
        inner
            .sync_all()
            .map_err(|e| WriteError::new("FSYNC_IO", format!("同步存储卡数据失败: {e}"), None))?;
        Ok(())
    })();

    if let Err(err) = copy_res {
        let _ = fs::remove_file(&tmp_dest);
        return Err(err);
    }

    // On Windows fs::rename fails if dest already exists on older FS layers; remove-then-rename fallback
    if let Err(rename_err) = fs::rename(&tmp_dest, dest) {
        if dest.exists() {
            let _ = fs::remove_file(dest);
            if let Err(e2) = fs::rename(&tmp_dest, dest) {
                let _ = fs::remove_file(&tmp_dest);
                return Err(WriteError::new(
                    "RENAME_IO",
                    format!("落盘重命名失败: {e2} (原错误: {rename_err})"),
                    None,
                ));
            }
        } else {
            let _ = fs::remove_file(&tmp_dest);
            return Err(WriteError::new(
                "RENAME_IO",
                format!("落盘重命名失败: {rename_err}"),
                None,
            ));
        }
    }
    remove_sidecar(dest);

    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::hash::sha256_bytes;
    use tempfile::TempDir;

    fn make_test_resources(dir: &Path) {
        let grain = b"grain-payload";
        let m1 = b"model-700-payload";
        fs::create_dir_all(dir.join("assets/card")).unwrap();
        fs::create_dir_all(dir.join("assets/models/ipu")).unwrap();
        fs::write(dir.join("assets/card/ZF_GRAIN.BIN"), grain).unwrap();
        fs::write(dir.join("assets/models/ipu/PCNNP700.BIN"), m1).unwrap();

        let recipes = serde_json::json!({
            "schema_version": 1,
            "baseline": {
                "camera": "Nikon Z8",
                "official_firmware": "C 3.11",
                "expected_filename": "Z_8_0311.bin",
                "expected_sha256": "a".repeat(64)
            },
            "common_assets": [{
                "id": "zf-grain",
                "source": "assets/card/ZF_GRAIN.BIN",
                "target": "FWEXT/ZF_GRAIN.BIN",
                "sha256": sha256_bytes(grain),
                "size_bytes": grain.len(),
                "required": true
            }],
            "recipes": [{
                "id": "stable-recommended",
                "name": "推荐稳定版",
                "short_description": "test",
                "badge": "默认推荐",
                "is_default": true,
                "is_experimental": false,
                "files": [{
                    "source": "assets/models/ipu/PCNNP700.BIN",
                    "target": "FWEXT/PCNNP700.BIN",
                    "sha256": sha256_bytes(m1),
                    "size_bytes": m1.len(),
                    "kind": "replacement"
                }],
                "camera_guidance": []
            }]
        });
        fs::write(dir.join("recipes.json"), serde_json::to_string_pretty(&recipes).unwrap()).unwrap();

        let rel = serde_json::json!({
            "schema": "z8-modfusion-release/v4",
            "firmware_version": "05.03.p0",
            "build_id": "0x01020305",
            "base_build_id": "0x01020304",
            "device_verified": false,
            "patch": { "filename": "p.patch", "size": 1, "sha256": "0".repeat(64), "records": 1, "data_bytes": 1 },
            "card_models": {
                "filename": "card-models.json",
                "size": 1,
                "sha256": "0".repeat(64),
                "owned_names": ["PCNNP700.BIN", "M1U384.BIN", "ZF_GRAIN.BIN"]
            },
            "stock_package": { "filename": "Z_8_0311.bin", "size": 1, "sha256": "0".repeat(64) },
            "stock_main": { "size": 1, "sha256": "0".repeat(64) },
            "base_main": { "size": 1, "sha256": "0".repeat(64) },
            "target_main": { "size": 1, "sha256": "0".repeat(64) },
            "output": { "filename": "Z_8_AIO_0503p0.bin", "size": 1, "sha256": "0".repeat(64) }
        });
        fs::write(dir.join("release-manifest.json"), serde_json::to_string_pretty(&rel).unwrap()).unwrap();
    }

    #[test]
    fn migrates_fenestra_cleans_stale_owned_models_and_guards_old_bins() {
        let res_dir = TempDir::new().unwrap();
        make_test_resources(res_dir.path());

        let card = TempDir::new().unwrap();
        // Legacy FENESTRA with user .CFG, LUTS/, FACEGAL2.BIN, stale owned M1U384.BIN
        fs::create_dir_all(card.path().join("FENESTRA/LUTS")).unwrap();
        fs::write(card.path().join("FENESTRA/USER.CFG"), b"keep-cfg").unwrap();
        fs::write(card.path().join("FENESTRA/LUTS/my.cube"), b"keep-lut").unwrap();
        fs::write(card.path().join("FENESTRA/FACEGAL2.BIN"), b"keep-faces").unwrap();
        fs::write(card.path().join("FENESTRA/M1U384.BIN"), b"stale-owned").unwrap();
        fs::write(card.path().join("Z_8_0311.bin"), b"old-stock-bin").unwrap();
        fs::write(card.path().join("stale.z8aio-tmp"), b"crash-leftover").unwrap();

        let req = WriteRequest {
            mode: WriteMode::ModelsOnly,
            recipe_id: "stable-recommended".into(),
            card_root: card.path().to_string_lossy().into_owned(),
            official_firmware_path: None,
            delete_old_bins: vec![
                "Z_8_0311.bin".into(),
                "../escape.bin".into(),
            ],
        };
        let flag = AtomicBool::new(false);
        let mut stages = Vec::new();
        let out = run_write_pipeline(res_dir.path(), &req, &flag, |p| stages.push(p.stage)).unwrap();

        assert!(out.renamed_fenestra);
        assert!(out.coexistence_warning.is_none());
        assert!(!card.path().join("FENESTRA").exists());
        assert!(card.path().join("FWEXT/USER.CFG").is_file());
        assert!(card.path().join("FWEXT/LUTS/my.cube").is_file());
        assert!(card.path().join("FWEXT/FACEGAL2.BIN").is_file());
        assert!(!card.path().join("FWEXT/M1U384.BIN").exists());
        assert_eq!(out.removed_stale_models, vec!["M1U384.BIN"]);
        assert_eq!(out.removed_old_bins, vec!["Z_8_0311.bin"]);
        assert!(!card.path().join("Z_8_0311.bin").exists());
        assert!(!card.path().join("stale.z8aio-tmp").exists());
        assert!(Path::new(&out.archive_dir).join("verification.json").is_file());
        assert!(stages.contains(&ProgressStage::Finalizing));
    }

    #[test]
    fn coexistence_leaves_fenestra_untouched_and_warns() {
        let res_dir = TempDir::new().unwrap();
        make_test_resources(res_dir.path());
        let card = TempDir::new().unwrap();
        fs::create_dir_all(card.path().join("FENESTRA")).unwrap();
        fs::create_dir_all(card.path().join("FWEXT")).unwrap();
        fs::write(card.path().join("FENESTRA/OLD.CFG"), b"untouched").unwrap();

        let req = WriteRequest {
            mode: WriteMode::ModelsOnly,
            recipe_id: "stable-recommended".into(),
            card_root: card.path().to_string_lossy().into_owned(),
            official_firmware_path: None,
            delete_old_bins: vec![],
        };
        let flag = AtomicBool::new(false);
        let out = run_write_pipeline(res_dir.path(), &req, &flag, |_| {}).unwrap();
        assert!(!out.renamed_fenestra);
        assert!(out.coexistence_warning.is_some());
        assert!(card.path().join("FENESTRA/OLD.CFG").is_file());
    }

    #[test]
    fn hash_mismatch_fails_before_deleting_old_bins() {
        let res_dir = TempDir::new().unwrap();
        make_test_resources(res_dir.path());
        // Corrupt source file so written bytes won't match recipes.json sha256
        fs::write(res_dir.path().join("assets/models/ipu/PCNNP700.BIN"), b"corrupted-bytes").unwrap();

        let card = TempDir::new().unwrap();
        fs::write(card.path().join("OLD.bin"), b"must-survive").unwrap();

        let req = WriteRequest {
            mode: WriteMode::ModelsOnly,
            recipe_id: "stable-recommended".into(),
            card_root: card.path().to_string_lossy().into_owned(),
            official_firmware_path: None,
            delete_old_bins: vec!["OLD.bin".into()],
        };
        let flag = AtomicBool::new(false);
        let err = run_write_pipeline(res_dir.path(), &req, &flag, |_| {}).unwrap_err();
        assert_eq!(err.code, "HASH_MISMATCH");
        assert_eq!(err.failed_file.as_deref(), Some("FWEXT/PCNNP700.BIN"));
        // Safety invariant: old .bin must NOT be deleted when verification fails!
        assert!(card.path().join("OLD.bin").is_file());
    }

    #[test]
    fn cancellation_stops_cleanly() {
        let res_dir = TempDir::new().unwrap();
        make_test_resources(res_dir.path());
        let card = TempDir::new().unwrap();
        let req = WriteRequest {
            mode: WriteMode::ModelsOnly,
            recipe_id: "stable-recommended".into(),
            card_root: card.path().to_string_lossy().into_owned(),
            official_firmware_path: None,
            delete_old_bins: vec![],
        };
        let flag = AtomicBool::new(true);
        let err = run_write_pipeline(res_dir.path(), &req, &flag, |_| {}).unwrap_err();
        assert_eq!(err.code, "CANCELLED");
    }
}
