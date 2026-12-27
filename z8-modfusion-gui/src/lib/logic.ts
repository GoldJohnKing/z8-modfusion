import type {
  CardInfo,
  CommonAsset,
  FirmwareValidationStatus,
  RecipeEntry,
  WriteMode,
} from "./types";

export const MIN_SHUTTER_SEC = 0.15;
export const MAX_SHUTTER_SEC = 1.5;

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
