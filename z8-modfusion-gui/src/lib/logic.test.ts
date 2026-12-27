import { describe, expect, test } from "bun:test";
import {
  canStartWrite,
  clampShutterSelection,
  defaultRecipeId,
  formatBytes,
  recipeTotalBytes,
  shouldRenderRecipeSelector,
} from "./logic";
import type { CardInfo, CommonAsset, RecipeEntry } from "./types";

const sampleCommon: CommonAsset[] = [
  {
    id: "zf-grain",
    source: "assets/card/ZF_GRAIN.BIN",
    target: "FWEXT/ZF_GRAIN.BIN",
    sha256: "a".repeat(64),
    size_bytes: 27_588,
    required: true,
  },
];

const recipe1: RecipeEntry = {
  id: "stable-recommended",
  name: "推荐稳定版",
  short_description: "默认配方",
  badge: "默认推荐",
  is_default: true,
  is_experimental: false,
  files: [
    {
      source: "assets/models/ipu/PCNNP700.BIN",
      target: "FWEXT/PCNNP700.BIN",
      sha256: "b".repeat(64),
      size_bytes: 1_000_000,
      kind: "replacement",
    },
  ],
  camera_guidance: [],
};

const recipe2: RecipeEntry = {
  ...recipe1,
  id: "experimental",
  name: "实验版",
  is_default: false,
  is_experimental: true,
};

const cleanCard: CardInfo = {
  id: "e:\\",
  path: "E:\\",
  label: "E:\\ NIKON Z 8",
  volume_name: "NIKON Z 8",
  fs_type: "exFAT",
  media_hint: "CFexpress",
  free_bytes: 100 * 1024 ** 3,
  total_bytes: 128 * 1024 ** 3,
  status: "clean",
  old_bins: [],
  is_readonly: false,
  has_fenestra: false,
  has_fwext: false,
  is_removable: true,
};

describe("GUI v2 logic", () => {
  test("hides RecipeSelector when recipes.length === 1 and shows when === 2", () => {
    expect(shouldRenderRecipeSelector([recipe1])).toBe(false);
    expect(shouldRenderRecipeSelector([recipe1, recipe2])).toBe(true);
    expect(defaultRecipeId([recipe2, recipe1])).toBe("stable-recommended");
    expect(recipeTotalBytes(recipe1, sampleCommon)).toBe(1_027_588);
  });

  test("gates write readiness properly for full vs models_only and card blocks", () => {
    expect(
      canStartWrite({
        mode: "full",
        fwStatus: "empty",
        card: cleanCard,
        recipeId: "stable-recommended",
        isRunning: false,
      }),
    ).toBe(false);

    expect(
      canStartWrite({
        mode: "models_only",
        fwStatus: "empty",
        card: cleanCard,
        recipeId: "stable-recommended",
        isRunning: false,
      }),
    ).toBe(true);

    expect(
      canStartWrite({
        mode: "full",
        fwStatus: "valid",
        card: { ...cleanCard, status: "readonly", is_readonly: true },
        recipeId: "stable-recommended",
        isRunning: false,
      }),
    ).toBe(false);

    expect(
      canStartWrite({
        mode: "full",
        fwStatus: "valid",
        card: { ...cleanCard, status: "low_space" },
        recipeId: "stable-recommended",
        isRunning: false,
      }),
    ).toBe(false);
  });

  test("clamps shutter selection to 0.15s..1.50s and total duration", () => {
    const tooLong = clampShutterSelection(0, 3.0, 5.0, "end");
    expect(tooLong.end - tooLong.start).toBeCloseTo(1.5, 4);

    const tooShort = clampShutterSelection(1.0, 1.05, 5.0, "end");
    expect(tooShort.end - tooShort.start).toBeCloseTo(0.15, 4);

    const moved = clampShutterSelection(4.5, 5.5, 5.0, "move");
    expect(moved.end).toBeCloseTo(5.0, 4);
    expect(moved.start).toBeCloseTo(4.0, 4);
  });

  test("formats byte sizes cleanly", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(2048)).toBe("2.0 KB");
    expect(formatBytes(10 * 1024 * 1024)).toBe("10.0 MB");
  });
});
