//! App metadata, bundled resource inspection, concise license registry, and safe file reading.

use std::{
    fs,
    path::{Path, PathBuf},
};

use serde::Serialize;

use crate::recipe::{load_recipes, load_release_manifest, RecipesManifest};

#[derive(Debug, Clone, Serialize)]
pub struct LicenseDocMeta {
    pub label: String,
    pub file: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct ComponentLicenseEntry {
    pub id: String,
    pub name: String,
    pub license: String,
    pub summary: String,
    pub url: Option<String>,
    pub warning: Option<String>,
    pub docs: Vec<LicenseDocMeta>,
}

#[derive(Debug, Clone, Serialize)]
pub struct CompanionToolStatus {
    pub id: String,
    pub title: String,
    pub available: bool,
    pub rel_path: Option<String>,
    pub external_url: Option<String>,
}

#[derive(Debug, Clone, Serialize)]
pub struct AppMetadata {
    pub app_name: String,
    pub app_version: String,
    pub firmware_version: String,
    pub build_id: String,
    pub device_verified: bool,
    pub output_filename: String,
    pub recipes_manifest: RecipesManifest,
    pub companion_tools: Vec<CompanionToolStatus>,
    pub components: Vec<ComponentLicenseEntry>,
}

pub fn build_app_metadata(resource_dir: &Path, app_version: &str) -> Result<AppMetadata, String> {
    let recipes_manifest = load_recipes(resource_dir)?;
    let release_manifest = load_release_manifest(resource_dir)?;

    let check = |rel: &str| resource_dir.join(rel).is_file();

    let companion_tools = vec![
        CompanionToolStatus {
            id: "slot_manager".into(),
            title: "滤镜槽管理（Nikon Slot Manager）".into(),
            available: check("tools/Nikon-Slot-Manager.html"),
            rel_path: Some("tools/Nikon-Slot-Manager.html".into()),
            external_url: None,
        },
        CompanionToolStatus {
            id: "lut_to_np3".into(),
            title: "LUT 转 NP3 工具".into(),
            available: check("tools/LUT-to-NP3.html"),
            rel_path: Some("tools/LUT-to-NP3.html".into()),
            external_url: None,
        },
        CompanionToolStatus {
            id: "nfp_f_lut".into(),
            title: "F LUT 视频后期调色包".into(),
            available: check("docs/NikonFirmwarePatch-v0.5.2-F-LUT.zip"),
            rel_path: Some("docs/NikonFirmwarePatch-v0.5.2-F-LUT.zip".into()),
            external_url: Some(
                "https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/tag/v0.5.2".into(),
            ),
        },
        CompanionToolStatus {
            id: "manual_beginner".into(),
            title: "入门指南（初级用户）".into(),
            available: check("docs/Z8-Beginner-Guide.pdf"),
            rel_path: Some("docs/Z8-Beginner-Guide.pdf".into()),
            external_url: Some("https://github.com/YCX81/z8-extended".into()),
        },
        CompanionToolStatus {
            id: "manual_full".into(),
            title: "固件功能及使用说明（详细）".into(),
            available: check("docs/YCXz8-firmware-manual.pdf"),
            rel_path: Some("docs/YCXz8-firmware-manual.pdf".into()),
            external_url: Some("https://github.com/YCX81/z8-extended".into()),
        },
        CompanionToolStatus {
            id: "chroma_atlas".into(),
            title: "色彩图鉴（Chroma Atlas）".into(),
            available: true,
            rel_path: None,
            external_url: Some(
                "https://legend-authentication-phoenix-assess.trycloudflare.com".into(),
            ),
        },
    ];

    let components = vec![
        ComponentLicenseEntry {
            id: "z8-modfusion".into(),
            name: "z8-modfusion".into(),
            license: "AGPL-3.0-only".into(),
            summary: "本程序与整合补丁生成工具。".into(),
            url: Some("https://github.com/GoldJohnKing/z8-modfusion".into()),
            warning: None,
            docs: vec![LicenseDocMeta {
                label: "AGPL-3.0".into(),
                file: "LICENSE".into(),
            }],
        },
        ComponentLicenseEntry {
            id: "z8-extended".into(),
            name: "z8-extended".into(),
            license: "GPL-3.0-only".into(),
            summary: "固件扩展底座（纯 EL1 菜单、胶片模拟、3D LUT、C64 滤镜槽、AI 对焦策略）。".into(),
            url: Some("https://github.com/YCX81/z8-extended".into()),
            warning: None,
            docs: vec![
                LicenseDocMeta { label: "GPL-3.0".into(), file: "z8-extended-LICENSE".into() },
                LicenseDocMeta { label: "NOTICE".into(), file: "z8-extended-NOTICE.md".into() },
            ],
        },
        ComponentLicenseEntry {
            id: "z8ui".into(),
            name: "Z8UI".into(),
            license: "GPL-3.0-only".into(),
            summary: "基于 LVGL 9 与原生 OpenVG 渲染的扩展菜单与取景叠加界面后端。".into(),
            url: Some("https://github.com/GoldJohnKing/Z8UI".into()),
            warning: None,
            docs: vec![
                LicenseDocMeta { label: "GPL-3.0".into(), file: "z8ui-LICENSE".into() },
                LicenseDocMeta { label: "NOTICE".into(), file: "z8ui-NOTICE.md".into() },
            ],
        },
        ComponentLicenseEntry {
            id: "lvgl".into(),
            name: "LVGL".into(),
            license: "MIT".into(),
            summary: "Z8UI 内嵌的轻量级嵌入式图形库（用于界面布局与控件绘制）。".into(),
            url: Some("https://github.com/lvgl/lvgl".into()),
            warning: None,
            docs: vec![LicenseDocMeta {
                label: "MIT".into(),
                file: "lvgl-LICENSE".into(),
            }],
        },
        ComponentLicenseEntry {
            id: "nfp".into(),
            name: "NikonFirmwarePatch".into(),
            license: "GPL-3.0-only".into(),
            summary: "视频增强与 Log3G10 后期 F LUT 包。".into(),
            url: Some("https://github.com/XinmiaoZhao/NikonFirmwarePatch".into()),
            warning: None,
            docs: vec![LicenseDocMeta { label: "NOTICE".into(), file: "nfp-NOTICE.md".into() }],
        },
        ComponentLicenseEntry {
            id: "spaf".into(),
            name: "z8-single-point-subject-detection".into(),
            license: "GPL-3.0".into(),
            summary: "单点 AF 主体侦测功能。".into(),
            url: Some("https://github.com/South-Bridge/z8-single-point-subject-detection".into()),
            warning: None,
            docs: vec![
                LicenseDocMeta { label: "GPL-3.0".into(), file: "spaf-LICENSE".into() },
                LicenseDocMeta { label: "NOTICE".into(), file: "spaf-NOTICE".into() },
            ],
        },
        ComponentLicenseEntry {
            id: "z8-card-wav".into(),
            name: "z8-card-wav".into(),
            license: "GPL-3.0-only".into(),
            summary: "存储卡自定义快门音与升级包容器规范。".into(),
            url: Some("https://github.com/PIPA12344/z8-card-wav".into()),
            warning: None,
            docs: vec![
                LicenseDocMeta { label: "GPL-3.0".into(), file: "z8-card-wav-LICENSE".into() },
                LicenseDocMeta { label: "NOTICE".into(), file: "z8-card-wav-NOTICE".into() },
            ],
        },
        ComponentLicenseEntry {
            id: "expeed7-models".into(),
            name: "expeed7-models".into(),
            license: "CC BY-NC-SA 4.0 + 摄影商用例外".into(),
            summary: "卡上主体识别与对焦优化权重模型。".into(),
            url: Some("https://github.com/YCX81/expeed7-models".into()),
            warning: None,
            docs: vec![
                LicenseDocMeta { label: "LICENSE".into(), file: "expeed7-models-LICENSE.txt".into() },
                LicenseDocMeta { label: "EXCEPTIONS".into(), file: "expeed7-models-EXCEPTIONS.md".into() },
                LicenseDocMeta { label: "NOTICE".into(), file: "expeed7-models-NOTICE.md".into() },
            ],
        },
        ComponentLicenseEntry {
            id: "ffmpeg-slim".into(),
            name: "FFmpeg".into(),
            license: "LGPL-2.1-or-later".into(),
            summary: "离线提取音视频音轨（精简音频解码构建，未启用 GPL 或外部编码库）。".into(),
            url: Some("https://ffmpeg.org".into()),
            warning: None,
            docs: vec![
                LicenseDocMeta { label: "LGPL-2.1".into(), file: "LGPL-2.1.txt".into() },
                LicenseDocMeta { label: "NOTICE".into(), file: "FFmpeg-NOTICE.md".into() },
            ],
        },
        ComponentLicenseEntry {
            id: "nikon-slot-manager".into(),
            name: "nikon-slot-manager".into(),
            license: "MIT".into(),
            summary: "离线 C-10 至 C-64 滤镜槽管理工具。".into(),
            url: Some("https://github.com/YCX81/nikon-slot-manager".into()),
            warning: None,
            docs: vec![LicenseDocMeta {
                label: "MIT".into(),
                file: "nikon-slot-manager-LICENSE".into(),
            }],
        },
        ComponentLicenseEntry {
            id: "lut-to-np3".into(),
            name: "lut-to-np3".into(),
            license: "AGPL-3.0-only".into(),
            summary: "离线 .cube 3D LUT 转 Nikon .NP3 配方工具。".into(),
            url: Some("https://github.com/YCX81/lut-to-np3".into()),
            warning: None,
            docs: vec![
                LicenseDocMeta { label: "AGPL-3.0".into(), file: "lut-to-np3-LICENSE".into() },
                LicenseDocMeta { label: "NOTICE".into(), file: "lut-to-np3-NOTICE.md".into() },
            ],
        },
    ];

    Ok(AppMetadata {
        app_name: "Z8 ModFusion".into(),
        app_version: app_version.to_string(),
        firmware_version: release_manifest.firmware_version,
        build_id: release_manifest.build_id,
        device_verified: release_manifest.device_verified,
        output_filename: release_manifest.output.filename,
        recipes_manifest,
        companion_tools,
        components,
    })
}

/// Safely read a bundled license text file from resources/licenses/.
pub fn read_license_file(resource_dir: &Path, filename: &str) -> Result<String, String> {
    if filename.is_empty()
        || filename.contains(['/', '\\'])
        || filename == "."
        || filename == ".."
    {
        return Err("非法许可文件名。".into());
    }
    let path = resource_dir.join("licenses").join(filename);
    fs::read_to_string(&path).map_err(|e| format!("无法读取许可文件 {filename}: {e}"))
}

/// Safely resolve a bundled resource relative path under allowed prefixes (tools/, docs/).
pub fn resolve_safe_resource(resource_dir: &Path, rel_path: &str) -> Result<PathBuf, String> {
    if rel_path.is_empty() || rel_path.starts_with('/') || rel_path.contains('\\') {
        return Err("非法资源路径。".into());
    }
    if !(rel_path.starts_with("tools/") || rel_path.starts_with("docs/")) {
        return Err("仅允许访问 tools/ 或 docs/ 下的内置资源。".into());
    }
    let mut out = resource_dir.to_path_buf();
    for part in rel_path.split('/') {
        if part.is_empty() || part == "." || part == ".." {
            return Err("资源路径包含非法片段。".into());
        }
        out.push(part);
    }
    if !out.is_file() {
        return Err(format!("内置资源不存在: {rel_path}"));
    }
    Ok(out)
}

/// Stage a bundled resource file into a user-writable cache directory so external apps/browsers can open it cleanly.
pub fn stage_resource_to_cache(resource_dir: &Path, rel_path: &str) -> Result<PathBuf, String> {
    let src = resolve_safe_resource(resource_dir, rel_path)?;
    let file_name = src
        .file_name()
        .ok_or_else(|| "无法获取资源文件名。".to_string())?;
    let base = std::env::var_os("LOCALAPPDATA")
        .map(PathBuf::from)
        .unwrap_or_else(std::env::temp_dir);
    let cache_dir = base.join("Z8ModFusion").join("resources-cache");
    fs::create_dir_all(&cache_dir).map_err(|e| format!("创建工具缓存目录失败: {e}"))?;
    let dest = cache_dir.join(file_name);

    let need_copy = match (fs::metadata(&src), fs::metadata(&dest)) {
        (Ok(sm), Ok(dm)) => sm.len() != dm.len(),
        _ => true,
    };
    if need_copy {
        fs::copy(&src, &dest).map_err(|e| format!("同步工具缓存失败: {e}"))?;
    }
    Ok(dest)
}

#[cfg(test)]
mod tests {
    use super::*;
    use tempfile::TempDir;

    #[test]
    fn blocks_path_traversal_on_licenses_and_resources() {
        let dir = TempDir::new().unwrap();
        fs::create_dir_all(dir.path().join("licenses")).unwrap();
        fs::write(dir.path().join("licenses/LICENSE"), "AGPL").unwrap();
        fs::write(dir.path().join("secret.txt"), "nope").unwrap();

        assert_eq!(read_license_file(dir.path(), "LICENSE").unwrap(), "AGPL");
        assert!(read_license_file(dir.path(), "../secret.txt").is_err());
        assert!(resolve_safe_resource(dir.path(), "../secret.txt").is_err());
        assert!(resolve_safe_resource(dir.path(), "licenses/LICENSE").is_err());
    }

    #[test]
    fn metadata_lists_z8ui_and_lvgl_with_licenses() {
        let dir = TempDir::new().unwrap();
        let manifest = serde_json::json!({
            "schema": "z8-modfusion-release/v4",
            "firmware_version": "99.99.z9",
            "build_id": "0x00000001",
            "base_build_id": "0x01020304",
            "device_verified": false,
            "patch": { "filename": "p.patch", "size": 1, "sha256": "0".repeat(64), "records": 1, "data_bytes": 1 },
            "card_models": { "filename": "card-models.json", "size": 1, "sha256": "0".repeat(64), "owned_names": [] },
            "stock_package": { "filename": "Z_8_0311.bin", "size": 1, "sha256": "0".repeat(64) },
            "stock_main": { "size": 1, "sha256": "0".repeat(64) },
            "base_main": { "size": 1, "sha256": "0".repeat(64) },
            "target_main": { "size": 1, "sha256": "0".repeat(64) },
            "output": { "filename": "Z_8_0503.bin", "size": 1, "sha256": "0".repeat(64) }
        });
        let recipes = serde_json::json!({
            "schema_version": 1,
            "baseline": { "camera": "Nikon Z8", "official_firmware": "C 3.11", "expected_filename": "Z_8_0311.bin", "expected_sha256": "0".repeat(64) },
            "common_assets": [],
            "recipes": [{
                "id": "stable-recommended",
                "name": "推荐稳定版",
                "short_description": "test",
                "badge": "默认推荐",
                "is_default": true,
                "is_experimental": false,
                "files": [],
                "camera_guidance": []
            }]
        });
        fs::write(dir.path().join("release-manifest.json"), manifest.to_string()).unwrap();
        fs::write(dir.path().join("recipes.json"), recipes.to_string()).unwrap();
        let meta = build_app_metadata(dir.path(), "0.0.0-test").unwrap();
        let z8ui = meta.components.iter().find(|c| c.id == "z8ui").expect("z8ui component");
        assert_eq!(z8ui.name, "Z8UI");
        assert_eq!(z8ui.license, "GPL-3.0-only");
        assert_eq!(z8ui.docs.len(), 2);
        assert_eq!(z8ui.docs[0].file, "z8ui-LICENSE");
        assert_eq!(z8ui.docs[1].file, "z8ui-NOTICE.md");
        let lvgl = meta.components.iter().find(|c| c.id == "lvgl").expect("lvgl component");
        assert_eq!(lvgl.name, "LVGL");
        assert_eq!(lvgl.license, "MIT");
        assert_eq!(lvgl.docs.len(), 1);
        assert_eq!(lvgl.docs[0].file, "lvgl-LICENSE");
    }
}
