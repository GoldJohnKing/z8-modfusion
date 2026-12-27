import { useState } from "preact/hooks";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  FileUp,
  FolderOpen,
  Loader2,
  XCircle,
} from "lucide-preact";
import { CardPicker } from "../components/CardPicker";
import { CameraChecklist } from "../components/CameraChecklist";
import { OldBinsModal } from "../components/OldBinsModal";
import { RecipeSelector } from "../components/RecipeSelector";
import {
  canStartWrite,
  formatBytes,
  recipeTotalBytes,
  shouldRenderRecipeSelector,
} from "../lib/logic";
import type {
  AppMetadata,
  CardInfo,
  FirmwareValidationResult,
  WriteError,
  WriteMode,
  WriteProgress,
  WriteResult,
} from "../lib/types";

interface FlashViewProps {
  meta: AppMetadata;
  mode: WriteMode;
  onModeChange: (m: WriteMode) => void;
  fwState: "empty" | "validating" | "valid" | "wrong_version" | "corrupt";
  fwResult: FirmwareValidationResult | null;
  onPickFirmware: () => void;
  cards: CardInfo[];
  selectedCardId: string | null;
  scanningCards: boolean;
  onSelectCard: (id: string) => void;
  onRefreshCards: () => void;
  onPickManualDir: () => void;
  selectedRecipeId: string;
  onSelectRecipe: (id: string) => void;
  writePhase: "idle" | "running" | "success" | "error";
  writeProgress: WriteProgress | null;
  writeResult: WriteResult | null;
  writeError: WriteError | null;
  onStartWrite: (deleteOldBins: string[]) => void;
  onCancelWrite: () => void;
  onResetWrite: () => void;
  onCopyText: (text: string, label: string) => void;
  onOpenArchiveDir: (path: string) => void;
}

export function FlashView(props: FlashViewProps) {
  const [showOldBinsModal, setShowOldBinsModal] = useState(false);

  const recipes = props.meta.recipes_manifest.recipes;
  const commonAssets = props.meta.recipes_manifest.common_assets;
  const selectedRecipe =
    recipes.find((r) => r.id === props.selectedRecipeId) ?? recipes[0];
  const selectedCard =
    props.cards.find((c) => c.id === props.selectedCardId) ?? null;

  const recipeBytes = selectedRecipe
    ? recipeTotalBytes(selectedRecipe, commonAssets)
    : 0;
  const requiredBytes =
    props.mode === "full" ? recipeBytes + 110 * 1024 * 1024 : recipeBytes + 16 * 1024 * 1024;

  const readyToWrite = canStartWrite({
    mode: props.mode,
    fwStatus: props.fwState,
    card: selectedCard,
    recipeId: selectedRecipe?.id ?? "",
    isRunning: props.writePhase === "running",
  });

  const handlePrimaryClick = () => {
    if (!readyToWrite || !selectedCard) return;
    const outputLower = props.meta.output_filename.toLowerCase();
    const otherBins = selectedCard.old_bins.filter(
      (b) => b.name.toLowerCase() !== outputLower,
    );
    if (otherBins.length > 0 && props.mode === "full") {
      setShowOldBinsModal(true);
      return;
    }
    props.onStartWrite([]);
  };

  return (
    <div class="space-y-4">
      <header class="flex flex-col sm:flex-row sm:items-end justify-between gap-3 mb-1">
        <div>
          <h1 class="text-[22px] font-bold tracking-tight">固件与存储卡</h1>
          <p class="text-[13px] text-zinc-500 dark:text-zinc-400 mt-0.5">
            面向 {props.meta.recipes_manifest.baseline.camera} 官方{" "}
            {props.meta.recipes_manifest.baseline.official_firmware} 基线 · 固件{" "}
            <span class="font-mono">{props.meta.firmware_version}</span>
          </p>
        </div>

        <div class="inline-flex rounded-xl p-1 bg-zinc-200/70 dark:bg-zinc-800/80 text-[12px] self-start sm:self-auto">
          <button
            type="button"
            disabled={props.writePhase === "running"}
            onClick={() => props.onModeChange("full")}
            class={`px-3 py-1.5 rounded-lg font-medium transition-all ${
              props.mode === "full"
                ? "bg-white dark:bg-zinc-900 shadow-sm text-zinc-900 dark:text-zinc-100"
                : "text-zinc-500 dark:text-zinc-400 hover:text-zinc-800 dark:hover:text-zinc-200"
            }`}
          >
            完整刷写
          </button>
          <button
            type="button"
            disabled={props.writePhase === "running"}
            onClick={() => props.onModeChange("models_only")}
            class={`px-3 py-1.5 rounded-lg font-medium transition-all ${
              props.mode === "models_only"
                ? "bg-white dark:bg-zinc-900 shadow-sm text-zinc-900 dark:text-zinc-100"
                : "text-zinc-500 dark:text-zinc-400 hover:text-zinc-800 dark:hover:text-zinc-200"
            }`}
          >
            仅更新模型
          </button>
        </div>
      </header>

      {/* Step 1: Official Firmware */}
      {props.mode === "models_only" ? (
        <div class="rounded-2xl bg-white/70 dark:bg-[#1E1E22]/70 border border-dashed border-zinc-200 dark:border-zinc-800 px-5 py-3.5 flex items-center justify-between gap-3">
          <div class="flex items-center gap-3 text-[13px] text-zinc-500 dark:text-zinc-400">
            <div class="w-6 h-6 rounded-full bg-zinc-200 dark:bg-zinc-800 flex items-center justify-center text-[11px] font-semibold">
              1
            </div>
            <span>已跳过官方固件校验（当前仅更新卡上模型与扩展资源）。</span>
          </div>
          <button
            type="button"
            onClick={() => props.onModeChange("full")}
            class="text-[12px] font-medium text-amber-600 dark:text-amber-400 hover:underline whitespace-nowrap"
          >
            切回完整刷写
          </button>
        </div>
      ) : props.fwState === "valid" && props.fwResult ? (
        <section class="rounded-2xl bg-white dark:bg-[#1E1E22] border border-zinc-200/80 dark:border-zinc-800 p-4 sm:p-5 shadow-sm">
          <div class="flex items-center justify-between gap-3 flex-wrap">
            <div class="flex items-center gap-3">
              <div class="w-7 h-7 rounded-full bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 flex items-center justify-center shrink-0">
                <Check class="w-4 h-4" />
              </div>
              <div>
                <div class="flex items-center gap-2 flex-wrap">
                  <span class="text-[14px] font-semibold">
                    官方固件 C 3.11 已验证
                  </span>
                  <span class="font-mono text-[11px] px-1.5 py-0.5 rounded bg-zinc-100 dark:bg-zinc-800 text-zinc-600 dark:text-zinc-300">
                    {props.fwResult.filename}
                  </span>
                </div>
                <p class="text-[12px] text-zinc-500 dark:text-zinc-400 mt-0.5 font-mono">
                  SHA-256 校验通过 · {formatBytes(props.fwResult.size_bytes)} · 将在本地生成{" "}
                  {props.meta.output_filename}
                </p>
              </div>
            </div>
            <button
              type="button"
              disabled={props.writePhase === "running"}
              onClick={props.onPickFirmware}
              class="text-[12px] px-3 py-1.5 rounded-xl border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-50 dark:hover:bg-zinc-800 transition-colors"
            >
              重新选择
            </button>
          </div>
        </section>
      ) : props.fwState === "validating" ? (
        <section class="rounded-2xl bg-white dark:bg-[#1E1E22] border border-zinc-200/80 dark:border-zinc-800 p-5 shadow-sm">
          <div class="flex items-center gap-3">
            <Loader2 class="w-5 h-5 text-amber-500 animate-spin-slow" />
            <div>
              <div class="text-[14px] font-semibold">
                正在后台流式校验固件哈希…
              </div>
              <p class="text-[12px] text-zinc-500 dark:text-zinc-400 mt-0.5">
                后台线程运行，不阻塞界面操作
              </p>
            </div>
          </div>
        </section>
      ) : props.fwState === "wrong_version" || props.fwState === "corrupt" ? (
        <section class="rounded-2xl bg-red-50/70 dark:bg-red-950/25 border border-red-200 dark:border-red-900/60 p-4 sm:p-5">
          <div class="flex items-start gap-3">
            <div class="w-7 h-7 rounded-full bg-red-500/15 text-red-600 dark:text-red-400 flex items-center justify-center shrink-0 mt-0.5">
              <AlertTriangle class="w-4 h-4" />
            </div>
            <div class="flex-1 min-w-0">
              <div class="text-[14px] font-semibold text-red-700 dark:text-red-300">
                {props.fwState === "wrong_version"
                  ? `固件版本不匹配${props.fwResult?.detected_version ? `（检测到 ${props.fwResult.detected_version}）` : ""}`
                  : "官方固件 SHA-256 校验失败"}
              </div>
              <p class="text-[12px] text-red-600/90 dark:text-red-300/90 mt-1">
                {props.fwResult?.message}
              </p>
              <button
                type="button"
                onClick={props.onPickFirmware}
                class="mt-3 text-[12px] px-3.5 py-1.5 rounded-xl bg-red-600 text-white font-medium hover:bg-red-500 transition-colors"
              >
                重新选择正确固件
              </button>
            </div>
          </div>
        </section>
      ) : (
        <section
          onClick={props.onPickFirmware}
          class="rounded-2xl bg-white dark:bg-[#1E1E22] border-2 border-dashed border-zinc-300 dark:border-zinc-700 hover:border-amber-400 dark:hover:border-amber-400/80 p-6 sm:p-7 transition-colors cursor-pointer group"
        >
          <div class="flex flex-col sm:flex-row items-center justify-between gap-4">
            <div class="flex items-center gap-3.5">
              <div class="w-10 h-10 rounded-xl bg-amber-400/15 text-amber-600 dark:text-amber-400 flex items-center justify-center shrink-0">
                <FileUp class="w-5 h-5" />
              </div>
              <div>
                <div class="text-[14px] font-semibold">
                  1. 拖入或选择官方 <code class="font-mono">Z_8_0311.bin</code>
                </div>
                <p class="text-[12px] text-zinc-500 dark:text-zinc-400 mt-0.5">
                  仅支持 Nikon 官方 Z8 C 3.11 升级包，所有合成与校验均在本地离线完成
                </p>
              </div>
            </div>
            <span class="px-4 py-2 rounded-xl bg-zinc-100 dark:bg-zinc-800 group-hover:bg-amber-400 group-hover:text-zinc-950 text-[12.5px] font-medium transition-colors shrink-0">
              选择文件
            </span>
          </div>
        </section>
      )}

      {/* Step 2: Target Card */}
      <CardPicker
        cards={props.cards}
        selectedCardId={props.selectedCardId}
        requiredBytes={requiredBytes}
        scanning={props.scanningCards}
        onSelectCard={props.onSelectCard}
        onRefresh={props.onRefreshCards}
        onPickManualDir={props.onPickManualDir}
      />

      {/* Step 3: Action / Progress / Error / Success */}
      {props.writePhase === "running" && (
        <section class="rounded-2xl bg-white dark:bg-[#1E1E22] border border-amber-400/40 p-5 sm:p-6 shadow-sm fade-in space-y-4">
          <div class="flex items-center justify-between gap-3">
            <div class="flex items-center gap-2.5">
              <Loader2 class="w-5 h-5 text-amber-500 animate-spin-slow" />
              <h3 class="text-[15px] font-semibold">正在执行，请勿拔出存储卡…</h3>
            </div>
            <button
              type="button"
              onClick={props.onCancelWrite}
              class="text-[12px] px-3 py-1 rounded-xl border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800 transition-colors"
            >
              取消
            </button>
          </div>

          <div class="space-y-1.5">
            <div class="flex justify-between text-[12px] font-mono text-zinc-500 dark:text-zinc-400">
              <span class="truncate pr-3">
                {props.writeProgress?.message ?? "正在准备…"}
              </span>
              <span>{Math.round(props.writeProgress?.percent ?? 0)}%</span>
            </div>
            <div class="w-full h-2 rounded-full bg-zinc-200 dark:bg-zinc-800 overflow-hidden">
              <div
                class="h-full bg-amber-400 transition-all duration-150"
                style={{
                  width: `${Math.min(100, Math.max(2, props.writeProgress?.percent ?? 2))}%`,
                }}
              />
            </div>
          </div>

          <div class="grid sm:grid-cols-3 gap-2 pt-1">
            {[
              {
                key: "preparing",
                label:
                  props.mode === "full"
                    ? "1. 合成升级包与校验"
                    : "1. 准备扩展模型资源",
              },
              { key: "writing", label: "2. 写入存储卡与 FWEXT" },
              { key: "verifying", label: "3. 逐文件读回 SHA-256" },
            ].map((s, idx) => {
              const stageOrder: Record<string, number> = {
                preparing: 0,
                migrating: 1,
                writing: 1,
                verifying: 2,
                finalizing: 3,
              };
              const cur = stageOrder[props.writeProgress?.stage ?? "preparing"] ?? 0;
              const done = cur > idx;
              const active = cur === idx;
              return (
                <div
                  key={s.key}
                  class={`rounded-xl px-3 py-2.5 text-[12px] border ${
                    done
                      ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                      : active
                        ? "border-amber-400/50 bg-amber-400/10 text-amber-700 dark:text-amber-300 font-medium"
                        : "border-zinc-200 dark:border-zinc-800 text-zinc-400"
                  }`}
                >
                  {s.label}
                </div>
              );
            })}
          </div>
        </section>
      )}

      {props.writePhase === "error" && props.writeError && (
        <section class="rounded-2xl bg-red-50/70 dark:bg-red-950/25 border border-red-200 dark:border-red-900/60 p-5 fade-in space-y-3">
          <div class="flex items-start gap-3">
            <XCircle class="w-5 h-5 text-red-500 shrink-0 mt-0.5" />
            <div class="min-w-0">
              <h3 class="text-[15px] font-semibold text-red-700 dark:text-red-300">
                {props.writeError.code === "HASH_MISMATCH"
                  ? "读回 SHA-256 校验失败"
                  : props.writeError.code === "CANCELLED"
                    ? "写入已取消"
                    : "写入中途出错"}
              </h3>
              <p class="text-[12.5px] text-red-600/90 dark:text-red-300/90 mt-1">
                {props.writeError.message}
              </p>
              {props.writeError.failed_file && (
                <p class="text-[11.5px] font-mono text-red-500 mt-1">
                  失败文件：{props.writeError.failed_file}
                </p>
              )}
            </div>
          </div>
          <div class="flex items-center gap-2 pt-1">
            <button
              type="button"
              onClick={handlePrimaryClick}
              class="px-4 py-2 rounded-xl bg-amber-400 text-zinc-950 text-[12.5px] font-semibold hover:bg-amber-300 transition-colors"
            >
              重新写入并校验
            </button>
            <button
              type="button"
              onClick={props.onResetWrite}
              class="px-4 py-2 rounded-xl border border-zinc-300 dark:border-zinc-700 text-[12.5px] font-medium hover:bg-zinc-100 dark:hover:bg-zinc-800 transition-colors"
            >
              返回修改
            </button>
          </div>
        </section>
      )}

      {props.writePhase === "success" && props.writeResult && (
        <section class="rounded-2xl bg-white dark:bg-[#1E1E22] border border-emerald-500/40 p-5 sm:p-6 shadow-sm fade-in space-y-4">
          <div class="flex items-start justify-between gap-3 flex-wrap">
            <div class="flex items-center gap-3">
              <div class="w-9 h-9 rounded-xl bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 flex items-center justify-center shrink-0">
                <CheckCircle2 class="w-5 h-5" />
              </div>
              <div>
                <h3 class="text-[15px] font-semibold">
                  写入与逐文件读回校验全部通过
                </h3>
                <p class="text-[12px] text-zinc-500 dark:text-zinc-400 mt-0.5">
                  配方：{props.writeResult.recipe_name} · 目标：
                  <span class="font-mono">{props.writeResult.card_root}</span> · 共{" "}
                  {props.writeResult.files.length} 个文件
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={props.onResetWrite}
              class="text-[12px] px-3.5 py-1.5 rounded-xl border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-50 dark:hover:bg-zinc-800 transition-colors"
            >
              完成并返回
            </button>
          </div>

          {props.writeResult.coexistence_warning && (
            <div class="rounded-xl bg-amber-50/80 dark:bg-amber-950/25 border border-amber-200 dark:border-amber-900/60 px-3.5 py-2.5 text-[12px] text-amber-800 dark:text-amber-200">
              {props.writeResult.coexistence_warning}
            </div>
          )}

          <CameraChecklist
            mode={props.mode}
            guidance={selectedRecipe?.camera_guidance ?? []}
          />

          <details class="rounded-xl border border-zinc-200/80 dark:border-zinc-800 px-3.5 py-2.5 text-[12px]">
            <summary class="cursor-pointer font-medium text-zinc-600 dark:text-zinc-300">
              构建留档与 Build ID 详情
            </summary>
            <div class="mt-2.5 space-y-2 text-zinc-500 dark:text-zinc-400 font-mono text-[11.5px]">
              <div class="flex items-center justify-between gap-2">
                <span>Build ID: {props.writeResult.build_id}</span>
                <button
                  type="button"
                  onClick={() =>
                    props.onCopyText(props.writeResult!.build_id, "已复制 Build ID")
                  }
                  class="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800 font-sans"
                >
                  <Copy class="w-3 h-3" /> 复制
                </button>
              </div>
              <div class="flex items-center justify-between gap-2">
                <span class="truncate">
                  留档目录：{props.writeResult.archive_dir}
                </span>
                <button
                  type="button"
                  onClick={() => props.onOpenArchiveDir(props.writeResult!.archive_dir)}
                  class="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800 font-sans shrink-0"
                >
                  <FolderOpen class="w-3 h-3" /> 打开目录
                </button>
              </div>
              <p class="font-sans text-[11px] text-zinc-400">
                目录内含逐文件 SHA-256 校验记录 <code class="font-mono">verification.json</code>。
              </p>
            </div>
          </details>
        </section>
      )}

      {props.writePhase === "idle" && (
        <section class="rounded-2xl bg-white dark:bg-[#1E1E22] border border-zinc-200/80 dark:border-zinc-800 p-4 sm:p-5 shadow-sm space-y-4">
          <div class="flex items-center justify-between gap-2 flex-wrap">
            <div class="flex items-center gap-2.5">
              <div class="w-6 h-6 rounded-full bg-amber-400/20 text-amber-600 dark:text-amber-400 flex items-center justify-center text-[11px] font-bold">
                3
              </div>
              <h2 class="text-[14px] font-semibold">
                {shouldRenderRecipeSelector(recipes)
                  ? "选择对焦模型配方并写入"
                  : "确认并写入存储卡"}
              </h2>
            </div>

            {!shouldRenderRecipeSelector(recipes) && selectedRecipe && (
              <span class="text-[12px] text-zinc-500 dark:text-zinc-400 font-mono">
                唯一预设：{selectedRecipe.name}（{selectedRecipe.files.length} 个模型 ·{" "}
                {formatBytes(recipeBytes)}）
              </span>
            )}
          </div>

          <RecipeSelector
            recipes={recipes}
            commonAssets={commonAssets}
            selectedId={selectedRecipe?.id ?? ""}
            onSelect={props.onSelectRecipe}
          />

          <div class="flex items-center justify-between gap-3 flex-wrap pt-1">
            <p class="text-[12px] text-zinc-500 dark:text-zinc-400">
              {props.mode === "full"
                ? `将生成 ${props.meta.output_filename} 并同步 FWEXT 扩展资源，完成后逐文件读回校验。`
                : "仅同步卡上 FWEXT 扩展模型与 ZF_GRAIN.BIN，不重新生成固件包。"}
            </p>
            <button
              type="button"
              disabled={!readyToWrite}
              onClick={handlePrimaryClick}
              class="px-5 py-2.5 rounded-xl bg-amber-400 text-zinc-950 text-[13.5px] font-semibold hover:bg-amber-300 disabled:opacity-40 disabled:cursor-not-allowed transition-colors shadow-sm"
            >
              {props.mode === "full" ? "生成并写入存储卡" : "更新卡上资源"}
            </button>
          </div>
        </section>
      )}

      {showOldBinsModal && selectedCard && (
        <OldBinsModal
          bins={selectedCard.old_bins}
          outputFilename={props.meta.output_filename}
          onCancel={() => setShowOldBinsModal(false)}
          onConfirm={(selectedNames) => {
            setShowOldBinsModal(false);
            props.onStartWrite(selectedNames);
          }}
        />
      )}
    </div>
  );
}
