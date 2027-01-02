import {
  AlertTriangle,
  Check,
  FolderOpen,
  HardDrive,
  Info,
  RefreshCw,
  ShieldAlert,
} from "lucide-preact";
import { formatBytes, isCardBlocked, oldBinsToClean } from "../lib/logic";
import type { CardInfo, WriteMode } from "../lib/types";

interface CardPickerProps {
  cards: CardInfo[];
  selectedCardId: string | null;
  requiredBytes: number;
  mode: WriteMode;
  outputFilename: string;
  scanning: boolean;
  onSelectCard: (id: string) => void;
  onRefresh: () => void;
  onPickManualDir: () => void;
}

export function CardPicker({
  cards,
  selectedCardId,
  requiredBytes,
  mode,
  outputFilename,
  scanning,
  onSelectCard,
  onRefresh,
  onPickManualDir,
}: CardPickerProps) {
  const selected = cards.find((c) => c.id === selectedCardId) ?? null;
  const stepReady = selected !== null && !isCardBlocked(selected);

  return (
    <section class="rounded-2xl bg-white dark:bg-[#1E1E22] border border-zinc-200/80 dark:border-zinc-800 p-4 sm:p-5 shadow-sm space-y-3.5">
      <div class="flex items-center justify-between gap-2 flex-wrap">
        <div class="flex items-center gap-2.5">
          <div
            class={`w-6 h-6 rounded-full flex items-center justify-center text-[11px] font-bold ${
              stepReady
                ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400"
                : "bg-amber-400/20 text-amber-600 dark:text-amber-400"
            }`}
          >
            {stepReady ? <Check class="w-3.5 h-3.5" /> : "2"}
          </div>
          <h2 class="text-[14px] font-semibold">选择目标存储卡</h2>
        </div>

        <div class="flex items-center gap-1.5">
          <button
            type="button"
            onClick={onRefresh}
            disabled={scanning}
            class="text-[12px] px-2.5 py-1.5 rounded-xl border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-50 dark:hover:bg-zinc-800 transition-colors flex items-center gap-1.5 disabled:opacity-50"
          >
            <RefreshCw class={`w-3.5 h-3.5 ${scanning ? "animate-spin-slow" : ""}`} />
            刷新
          </button>
          <button
            type="button"
            onClick={onPickManualDir}
            class="text-[12px] px-2.5 py-1.5 rounded-xl border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-50 dark:hover:bg-zinc-800 transition-colors flex items-center gap-1.5"
          >
            <FolderOpen class="w-3.5 h-3.5" />
            手动选目录
          </button>
        </div>
      </div>

      {cards.length === 0 ? (
        <div class="rounded-xl border-2 border-dashed border-zinc-200 dark:border-zinc-800 p-6 text-center space-y-2">
          <HardDrive class="w-7 h-7 mx-auto text-zinc-400" />
          <div class="text-[13px] font-medium">未检测到可移动存储卡</div>
          <p class="text-[12px] text-zinc-500 dark:text-zinc-400">
            请插入 CFexpress B / SD 读卡器后点击「刷新」，或直接「手动选目录」指定存储卡根目录。
          </p>
        </div>
      ) : (
        <div class="grid sm:grid-cols-2 gap-2.5">
          {cards.map((card) => {
            const isSelected = card.id === selectedCardId;
            const blocked = isCardBlocked(card);
            return (
              <button
                key={card.id}
                type="button"
                onClick={() => onSelectCard(card.id)}
                class={`text-left rounded-xl p-3.5 border transition-all ${
                  isSelected
                    ? blocked
                      ? "border-red-400/70 bg-red-50/40 dark:bg-red-950/15"
                      : "border-amber-400 bg-amber-400/5 shadow-[0_0_0_1px_rgba(234,179,8,0.25)]"
                    : "border-zinc-200 dark:border-zinc-800 hover:border-zinc-300 dark:hover:border-zinc-700 opacity-80 hover:opacity-100"
                }`}
              >
                <div class="flex items-center justify-between gap-2">
                  <div class="flex items-center gap-2 font-semibold text-[13px] min-w-0">
                    <HardDrive
                      class={`w-4 h-4 shrink-0 ${
                        blocked
                          ? "text-red-500"
                          : isSelected
                            ? "text-amber-500"
                            : "text-zinc-400"
                      }`}
                    />
                    <span class="truncate">{card.label}</span>
                  </div>
                  <span class="text-[10.5px] font-mono px-1.5 py-0.5 rounded bg-zinc-100 dark:bg-zinc-800 text-zinc-500 dark:text-zinc-400 shrink-0">
                    剩余 {formatBytes(card.free_bytes)}
                  </span>
                </div>
                <div class="text-[11.5px] text-zinc-500 dark:text-zinc-400 mt-1.5 flex items-center gap-1.5 flex-wrap">
                  <span>{card.fs_type}</span>
                  <span>·</span>
                  <span>{card.media_hint}</span>
                  {card.is_readonly && (
                    <span class="text-red-500 font-medium">· 只读</span>
                  )}
                </div>
              </button>
            );
          })}
        </div>
      )}

      {selected && (
        <CardStatusBanner
          card={selected}
          requiredBytes={requiredBytes}
          mode={mode}
          outputFilename={outputFilename}
        />
      )}
    </section>
  );
}

function CardStatusBanner({
  card,
  requiredBytes,
  mode,
  outputFilename,
}: {
  card: CardInfo;
  requiredBytes: number;
  mode: WriteMode;
  outputFilename: string;
}) {
  if (card.status === "readonly") {
    return (
      <div class="rounded-xl bg-red-50/70 dark:bg-red-950/25 border border-red-200 dark:border-red-900/60 px-3.5 py-2.5 flex items-start gap-2.5 text-[12px] text-red-700 dark:text-red-300">
        <ShieldAlert class="w-4 h-4 shrink-0 mt-0.5" />
        <span>
          目标目录处于写保护或只读状态，无法写入。请拨开存储卡 LOCK 开关或重插读卡器后刷新。
        </span>
      </div>
    );
  }

  if (card.status === "low_space") {
    return (
      <div class="rounded-xl bg-red-50/70 dark:bg-red-950/25 border border-red-200 dark:border-red-900/60 px-3.5 py-2.5 flex items-start gap-2.5 text-[12px] text-red-700 dark:text-red-300">
        <AlertTriangle class="w-4 h-4 shrink-0 mt-0.5" />
        <span>
          可用空间不足：剩余 {formatBytes(card.free_bytes)}，至少需要{" "}
          {formatBytes(requiredBytes)}。请清理空间后重试。
        </span>
      </div>
    );
  }

  const toClean = oldBinsToClean(mode, card.old_bins, outputFilename);

  return (
    <div class="space-y-2">
      {card.has_fenestra && !card.has_fwext && (
        <div class="rounded-xl bg-sky-50/80 dark:bg-sky-950/25 border border-sky-200 dark:border-sky-900/60 px-3.5 py-2.5 flex items-start gap-2.5 text-[12px] text-sky-800 dark:text-sky-200">
          <Info class="w-4 h-4 shrink-0 mt-0.5" />
          <span>
            检测到旧版 <code class="font-mono">FENESTRA</code> 目录。写入前将自动无损重命名为{" "}
            <code class="font-mono">FWEXT</code>，保留原有 <code class="font-mono">.CFG</code> 与{" "}
            <code class="font-mono">LUTS</code>。
          </span>
        </div>
      )}

      {card.has_fenestra && card.has_fwext && (
        <div class="rounded-xl bg-amber-50/80 dark:bg-amber-950/25 border border-amber-200 dark:border-amber-900/60 px-3.5 py-2.5 flex items-start gap-2.5 text-[12px] text-amber-800 dark:text-amber-200">
          <AlertTriangle class="w-4 h-4 shrink-0 mt-0.5" />
          <span>
            存储卡同时存在 <code class="font-mono">FENESTRA</code> 与{" "}
            <code class="font-mono">FWEXT</code>。写入将保留{" "}
            <code class="font-mono">FENESTRA</code> 不动并仅更新{" "}
            <code class="font-mono">FWEXT</code>，建议升级后手动删掉闲置目录。
          </span>
        </div>
      )}

      {toClean && (
        <div class="rounded-xl bg-amber-50/80 dark:bg-amber-950/25 border border-amber-200 dark:border-amber-900/60 px-3.5 py-2.5 flex items-start gap-2.5 text-[12px] text-amber-800 dark:text-amber-200">
          <AlertTriangle class="w-4 h-4 shrink-0 mt-0.5" />
          <span>
            存储卡根目录发现 {toClean.length} 个旧 <code class="font-mono">.bin</code>{" "}
            文件。开始写入前将弹窗确认清理列表，且仅在读回校验全部通过后执行删除。
          </span>
        </div>
      )}
    </div>
  );
}
