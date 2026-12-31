//! Typed manifests for recipes.json and release-manifest.json.

use std::{fs, path::Path};

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BaselineSpec {
    pub camera: String,
    pub official_firmware: String,
    pub expected_filename: String,
    pub expected_sha256: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CommonAsset {
    pub id: String,
    pub source: String,
    pub target: String,
    pub sha256: String,
    pub size_bytes: u64,
    #[serde(default)]
    pub required: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RecipeFile {
    pub source: String,
    pub target: String,
    pub sha256: String,
    pub size_bytes: u64,
    pub kind: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CameraGuidanceItem {
    pub id: String,
    pub title: String,
    pub detail: String,
    #[serde(default)]
    pub requires_reboot: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RecipeEntry {
    pub id: String,
    pub name: String,
    pub short_description: String,
    #[serde(default)]
    pub badge: String,
    #[serde(default)]
    pub is_default: bool,
    #[serde(default)]
    pub is_experimental: bool,
    pub files: Vec<RecipeFile>,
    #[serde(default)]
    pub camera_guidance: Vec<CameraGuidanceItem>,
}

impl RecipeEntry {
    pub fn total_bytes(&self, common_assets: &[CommonAsset]) -> u64 {
        let common: u64 = common_assets.iter().map(|a| a.size_bytes).sum();
        let files: u64 = self.files.iter().map(|f| f.size_bytes).sum();
        common + files
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RecipesManifest {
    pub schema_version: u32,
    pub baseline: BaselineSpec,
    pub common_assets: Vec<CommonAsset>,
    pub recipes: Vec<RecipeEntry>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FileRef {
    pub filename: String,
    pub size: u64,
    pub sha256: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HashRef {
    pub size: u64,
    pub sha256: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PatchRef {
    pub filename: String,
    pub size: u64,
    pub sha256: String,
    pub records: usize,
    pub data_bytes: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CardModelsRef {
    pub filename: String,
    pub size: u64,
    pub sha256: String,
    pub owned_names: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ReleaseManifest {
    pub schema: String,
    pub firmware_version: String,
    pub build_id: String,
    pub base_build_id: String,
    pub device_verified: bool,
    pub patch: PatchRef,
    pub card_models: CardModelsRef,
    pub stock_package: FileRef,
    pub stock_main: HashRef,
    pub base_main: HashRef,
    pub target_main: HashRef,
    pub output: FileRef,
}

impl ReleaseManifest {
    /// Derive the EG container module name from firmware_version, e.g. "05.01.p1" -> "eg2070_0501p1.bi".
    pub fn eg_module_name(&self) -> Result<String, String> {
        let compact = self.firmware_version.replace('.', "");
        let name = format!("eg2070_{compact}.bi");
        if name.len() > 16 || !name.is_ascii() {
            return Err(format!("invalid derived module name: {name}"));
        }
        Ok(name)
    }
}

pub fn load_recipes(resource_dir: &Path) -> Result<RecipesManifest, String> {
    let path = resource_dir.join("recipes.json");
    let raw = fs::read_to_string(&path)
        .map_err(|e| format!("读取 recipes.json 失败 ({}): {e}", path.display()))?;
    let manifest: RecipesManifest = serde_json::from_str(&raw)
        .map_err(|e| format!("解析 recipes.json 失败: {e}"))?;
    if manifest.schema_version != 1 {
        return Err(format!(
            "不支持的 recipes.json schema_version: {}",
            manifest.schema_version
        ));
    }
    if manifest.recipes.is_empty() || manifest.recipes.len() > 2 {
        return Err(format!(
            "recipes.json 配方数量非法: {}（必须为 1 或 2）",
            manifest.recipes.len()
        ));
    }
    Ok(manifest)
}

pub fn load_release_manifest(resource_dir: &Path) -> Result<ReleaseManifest, String> {
    let path = resource_dir.join("release-manifest.json");
    let raw = fs::read_to_string(&path)
        .map_err(|e| format!("读取 release-manifest.json 失败 ({}): {e}", path.display()))?;
    let manifest: ReleaseManifest = serde_json::from_str(&raw)
        .map_err(|e| format!("解析 release-manifest.json 失败: {e}"))?;
    if manifest.schema != "z8-modfusion-release/v4" {
        return Err(format!(
            "不支持的 release-manifest.json schema: {}",
            manifest.schema
        ));
    }
    Ok(manifest)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::PathBuf;

    #[test]
    fn loads_repo_assembled_resources_if_present() {
        let res_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .join("..")
            .join("resources");
        if !res_dir.join("recipes.json").is_file() {
            return;
        }
        let recipes = load_recipes(&res_dir).expect("valid recipes.json");
        assert_eq!(recipes.schema_version, 1);
        assert_eq!(recipes.recipes.len(), 2);
        assert_eq!(recipes.recipes[0].files.len(), 14);
        assert_eq!(recipes.recipes[1].files.len(), 14);

        let rel = load_release_manifest(&res_dir).expect("valid release-manifest.json");
        let name = rel.eg_module_name().unwrap();
        assert!(
            name.starts_with("eg2070_") && name.ends_with(".bi") && name.len() == 16,
            "{name}"
        );
        assert!(!rel.card_models.owned_names.is_empty());
    }
}
