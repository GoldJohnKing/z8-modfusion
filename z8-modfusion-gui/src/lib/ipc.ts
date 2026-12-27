import { Channel, invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";
import type {
  AppMetadata,
  BridgeDirEntry,
  CardInfo,
  FirmwareValidationResult,
  ShutterExportResult,
  ShutterImportProgress,
  ShutterImportResult,
  WriteProgress,
  WriteRequest,
  WriteResult,
} from "./types";

export async function getAppMetadata(): Promise<AppMetadata> {
  return invoke<AppMetadata>("get_app_metadata");
}

export async function getAppSha256(): Promise<string> {
  return invoke<string>("get_app_sha256");
}

export async function readLicenseText(filename: string): Promise<string> {
  return invoke<string>("read_license_text", { filename });
}

export async function getCompanionToolHtml(relPath: string): Promise<string> {
  return invoke<string>("get_companion_tool_html", { relPath });
}

export async function openResourceFile(relPath: string): Promise<void> {
  return invoke<void>("open_resource_file", { relPath });
}

export async function openExternalUrl(url: string): Promise<void> {
  return invoke<void>("open_external_url", { url });
}

export async function openFolderPath(path: string): Promise<void> {
  return invoke<void>("open_folder_path", { path });
}

export async function validateFirmware(
  path: string,
): Promise<FirmwareValidationResult> {
  return invoke<FirmwareValidationResult>("validate_firmware", { path });
}

export async function cancelValidateFirmware(): Promise<void> {
  return invoke<void>("cancel_validate_firmware");
}

export async function scanCards(requiredBytes: number): Promise<CardInfo[]> {
  return invoke<CardInfo[]>("scan_cards", { requiredBytes });
}

export async function inspectCardDir(
  path: string,
  requiredBytes: number,
): Promise<CardInfo> {
  return invoke<CardInfo>("inspect_card_dir", { path, requiredBytes });
}

export async function fwextListDir(
  cardRoot: string,
  subRel: string,
): Promise<BridgeDirEntry[]> {
  return invoke<BridgeDirEntry[]>("fwext_list_dir", { cardRoot, subRel });
}

export async function fwextEnsureDir(
  cardRoot: string,
  subRel: string,
): Promise<void> {
  return invoke<void>("fwext_ensure_dir", { cardRoot, subRel });
}

export async function fwextReadFile(
  cardRoot: string,
  relPath: string,
): Promise<number[]> {
  return invoke<number[]>("fwext_read_file", { cardRoot, relPath });
}

export async function fwextWriteFile(
  cardRoot: string,
  relPath: string,
  data: number[],
): Promise<void> {
  return invoke<void>("fwext_write_file", { cardRoot, relPath, data });
}

export async function fwextDeleteFile(
  cardRoot: string,
  relPath: string,
): Promise<void> {
  return invoke<void>("fwext_delete_file", { cardRoot, relPath });
}

export async function executeWrite(
  request: WriteRequest,
  onProgress: (p: WriteProgress) => void,
): Promise<WriteResult> {
  const channel = new Channel<WriteProgress>();
  channel.onmessage = onProgress;
  return invoke<WriteResult>("execute_write", {
    request,
    onProgress: channel,
  });
}

export async function cancelWrite(): Promise<void> {
  return invoke<void>("cancel_write");
}

export async function importShutterMedia(
  path: string,
  onProgress: (p: ShutterImportProgress) => void,
): Promise<ShutterImportResult> {
  const channel = new Channel<ShutterImportProgress>();
  channel.onmessage = onProgress;
  return invoke<ShutterImportResult>("import_shutter_media", {
    path,
    onProgress: channel,
  });
}

export async function cancelShutterImport(): Promise<void> {
  return invoke<void>("cancel_shutter_import");
}

export async function previewShutterClip(
  sessionId: string,
  startSec: number,
  endSec: number,
): Promise<Uint8Array> {
  const raw = await invoke<number[]>("preview_shutter_clip", {
    sessionId,
    startSec,
    endSec,
  });
  return new Uint8Array(raw);
}

export async function exportShutterWav(params: {
  sessionId: string;
  startSec: number;
  endSec: number;
  filename: string;
  cardRoot: string;
}): Promise<ShutterExportResult> {
  return invoke<ShutterExportResult>("export_shutter_wav", {
    sessionId: params.sessionId,
    startSec: params.startSec,
    endSec: params.endSec,
    filename: params.filename,
    cardRoot: params.cardRoot,
  });
}

export async function pickFirmwareFile(): Promise<string | null> {
  const selected = await open({
    title: "选择官方 Nikon Z8 C 3.11 固件 (Z_8_0311.bin)",
    multiple: false,
    filters: [{ name: "Nikon 固件升级包", extensions: ["bin"] }],
  });
  return typeof selected === "string" ? selected : null;
}

export async function pickCardDirectory(): Promise<string | null> {
  const selected = await open({
    title: "选择存储卡根目录或目标文件夹",
    directory: true,
    multiple: false,
  });
  return typeof selected === "string" ? selected : null;
}

export async function pickMediaFile(): Promise<string | null> {
  const selected = await open({
    title: "选择音频或视频文件",
    multiple: false,
    filters: [
      {
        name: "音频与视频文件",
        extensions: [
          "wav",
          "wave",
          "mp3",
          "flac",
          "m4a",
          "aac",
          "ogg",
          "opus",
          "wma",
          "aiff",
          "aif",
          "ape",
          "wv",
          "mp4",
          "mov",
          "mkv",
          "avi",
          "webm",
          "m4v",
          "mts",
          "m2ts",
          "3gp",
        ],
      },
    ],
  });
  return typeof selected === "string" ? selected : null;
}
