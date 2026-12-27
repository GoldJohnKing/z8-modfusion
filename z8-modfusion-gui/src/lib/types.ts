export type ViewId =
  | "flash"
  | "shutter"
  | "slot_manager"
  | "lut_to_np3"
  | "chroma_atlas"
  | "manuals"
  | "about";

export type WriteMode = "full" | "models_only";
export type FirmwareValidationStatus = "valid" | "wrong_version" | "corrupt";
export type CardStatus =
  | "clean"
  | "fenestra_only"
  | "coexist"
  | "old_bins"
  | "readonly"
  | "low_space";
export type ProgressStage =
  | "preparing"
  | "migrating"
  | "writing"
  | "verifying"
  | "finalizing";

export interface BaselineSpec {
  camera: string;
  official_firmware: string;
  expected_filename: string;
  expected_sha256: string;
}

export interface CommonAsset {
  id: string;
  source: string;
  target: string;
  sha256: string;
  size_bytes: number;
  required: boolean;
}

export interface RecipeFile {
  source: string;
  target: string;
  sha256: string;
  size_bytes: number;
  kind: "replacement" | "additive" | string;
}

export interface CameraGuidanceItem {
  id: string;
  title: string;
  detail: string;
  requires_reboot: boolean;
}

export interface RecipeEntry {
  id: string;
  name: string;
  short_description: string;
  badge: string;
  is_default: boolean;
  is_experimental: boolean;
  files: RecipeFile[];
  camera_guidance: CameraGuidanceItem[];
}

export interface RecipesManifest {
  schema_version: number;
  baseline: BaselineSpec;
  common_assets: CommonAsset[];
  recipes: RecipeEntry[];
}

export interface LicenseDocMeta {
  label: string;
  file: string;
}

export interface ComponentLicenseEntry {
  id: string;
  name: string;
  license: string;
  summary: string;
  url: string | null;
  warning: string | null;
  docs: LicenseDocMeta[];
}

export interface CompanionToolStatus {
  id: string;
  title: string;
  available: boolean;
  rel_path: string | null;
  external_url: string | null;
}

export interface AppMetadata {
  app_name: string;
  app_version: string;
  firmware_version: string;
  build_id: string;
  device_verified: boolean;
  output_filename: string;
  recipes_manifest: RecipesManifest;
  companion_tools: CompanionToolStatus[];
  components: ComponentLicenseEntry[];
}

export interface FirmwareValidationResult {
  status: FirmwareValidationStatus;
  code: string;
  message: string;
  path: string;
  filename: string;
  size_bytes: number;
  sha256: string | null;
  detected_version: string | null;
}

export interface OldBinEntry {
  name: string;
  size_bytes: number;
}

export interface CardInfo {
  id: string;
  path: string;
  label: string;
  volume_name: string;
  fs_type: string;
  media_hint: string;
  free_bytes: number;
  total_bytes: number;
  status: CardStatus;
  old_bins: OldBinEntry[];
  is_readonly: boolean;
  has_fenestra: boolean;
  has_fwext: boolean;
  is_removable: boolean;
}

export interface BridgeDirEntry {
  name: string;
  kind: "file" | "directory";
}

export interface WriteRequest {
  mode: WriteMode;
  recipe_id: string;
  card_root: string;
  official_firmware_path: string | null;
  delete_old_bins: string[];
}

export interface WriteProgress {
  stage: ProgressStage;
  percent: number;
  current_file: string;
  bytes_done: number;
  bytes_total: number;
  message: string;
}

export interface FileVerification {
  target: string;
  size_bytes: number;
  sha256: string;
  verified: boolean;
}

export interface WriteResult {
  build_id: string;
  firmware_version: string;
  output_filename: string | null;
  recipe_id: string;
  recipe_name: string;
  card_root: string;
  archive_dir: string;
  renamed_fenestra: boolean;
  coexistence_warning: string | null;
  removed_old_bins: string[];
  removed_stale_models: string[];
  files: FileVerification[];
}

export interface WriteError {
  code: string;
  message: string;
  failed_file: string | null;
}

export interface ShutterImportResult {
  session_id: string;
  file_name: string;
  suggested_export_name: string;
  duration_sec: number;
  sample_rate: number;
  channels: number;
  peaks: number[];
}

export interface ShutterImportProgress {
  percent: number;
  message: string;
}

export interface ShutterExportResult {
  output_path: string;
  filename: string;
  size_bytes: number;
  duration_sec: number;
  peak_db: number;
}

export interface ToastItem {
  id: number;
  message: string;
  tone: "info" | "success" | "warn" | "error";
}
