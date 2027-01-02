import type {
  CardInfo,
  CommonAsset,
  FirmwareValidationStatus,
  OldBinEntry,
  RecipeEntry,
  WriteMode,
} from "./types";

export const MIN_SHUTTER_SEC = 0.15;
export const MAX_SHUTTER_SEC = 1.5;
export const MIN_ZOOM = 1;
export const MAX_ZOOM = 20;

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return "0 B";
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(1)} GB`;
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(1)} MB`;
  if (bytes >= 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${bytes} B`;
}

export function recipeTotalBytes(
  recipe: RecipeEntry,
  commonAssets: CommonAsset[],
): number {
  const common = commonAssets.reduce((sum, a) => sum + a.size_bytes, 0);
  const files = recipe.files.reduce((sum, f) => sum + f.size_bytes, 0);
  return common + files;
}

export function shouldRenderRecipeSelector(recipes: RecipeEntry[]): boolean {
  return recipes.length > 1;
}

export function defaultRecipeId(recipes: RecipeEntry[]): string {
  const found = recipes.find((r) => r.is_default);
  return found ? found.id : (recipes[0]?.id ?? "");
}

export function isCardBlocked(card: CardInfo | null): boolean {
  if (!card) return true;
  return card.status === "readonly" || card.status === "low_space";
}

/**
 * Old .bin files that the cleanup modal offers for deletion. Returns null when there is
 * nothing to clean: the mode is not "full", or the card holds only the output file
 * (matched case-insensitively, since it is overwritten rather than deleted).
 * The amber warning in CardPicker and the modal in FlashView both key off this one rule.
 */
export function oldBinsToClean(
  mode: WriteMode,
  bins: OldBinEntry[],
  outputFilename: string,
): OldBinEntry[] | null {
  if (mode !== "full") return null;
  const outputLower = outputFilename.toLowerCase();
  const foreign = bins.filter((b) => b.name.toLowerCase() !== outputLower);
  return foreign.length > 0 ? foreign : null;
}

export function shouldResetWriteOnModeChange(
  currentMode: WriteMode,
  nextMode: WriteMode,
  writePhase: "idle" | "running" | "success" | "error",
): boolean {
  return currentMode !== nextMode && writePhase === "success";
}

export function canStartWrite(params: {
  mode: WriteMode;
  fwStatus: FirmwareValidationStatus | "empty" | "validating";
  card: CardInfo | null;
  recipeId: string;
  isRunning: boolean;
}): boolean {
  if (params.isRunning || !params.recipeId) return false;
  if (params.mode === "full" && params.fwStatus !== "valid") return false;
  if (isCardBlocked(params.card)) return false;
  return true;
}

export function clampShutterSelection(
  start: number,
  end: number,
  totalSec: number,
  anchor: "start" | "end" | "move",
): { start: number; end: number } {
  if (totalSec <= 0) return { start: 0, end: 0 };
  const minDur = Math.min(MIN_SHUTTER_SEC, totalSec);
  const maxDur = Math.min(MAX_SHUTTER_SEC, totalSec);

  if (anchor === "move") {
    const dur = Math.min(maxDur, Math.max(minDur, end - start));
    const clampedStart = Math.max(0, Math.min(totalSec - dur, start));
    return { start: clampedStart, end: clampedStart + dur };
  }

  if (anchor === "start") {
    let s = Math.max(0, Math.min(end - minDur, start));
    if (end - s > maxDur) s = end - maxDur;
    return { start: Math.max(0, s), end: Math.min(totalSec, end) };
  }

  let e = Math.min(totalSec, Math.max(start + minDur, end));
  if (e - start > maxDur) e = start + maxDur;
  return { start: Math.max(0, start), end: Math.min(totalSec, e) };
}

/**
 * Zoom waveform around a normalized viewport anchor (0.0 = left edge, 0.5 = viewport center, 1.0 = right edge).
 * Keeps the audio timestamp under `anchorFraction` fixed at the same viewport position.
 */
export function zoomAroundAnchor(
  currentZoom: number,
  currentPan: number,
  totalSec: number,
  targetZoom: number,
  anchorFraction: number,
): { zoom: number; pan: number } {
  const clampedZoom = Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, targetZoom));
  if (totalSec <= 0 || clampedZoom <= 1.0001) {
    return { zoom: 1, pan: 0 };
  }
  const frac = Math.max(0, Math.min(1, anchorFraction));
  const oldSpan = totalSec / Math.max(1, currentZoom);
  const oldMaxPan = Math.max(0, totalSec - oldSpan);
  const oldViewStart = currentPan * oldMaxPan;
  const anchorSec = oldViewStart + frac * oldSpan;

  const newSpan = totalSec / clampedZoom;
  const newMaxPan = Math.max(0, totalSec - newSpan);
  const newViewStart = Math.max(0, Math.min(newMaxPan, anchorSec - frac * newSpan));
  const newPan = newMaxPan > 0 ? newViewStart / newMaxPan : 0;

  return {
    zoom: Number(clampedZoom.toFixed(3)),
    pan: Math.max(0, Math.min(1, newPan)),
  };
}
