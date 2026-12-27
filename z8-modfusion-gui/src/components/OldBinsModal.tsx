import { useState } from "preact/hooks";
import { Trash2 } from "lucide-preact";
import { formatBytes } from "../lib/logic";
import type { OldBinEntry } from "../lib/types";

interface OldBinsModalProps {
  bins: OldBinEntry[];
  outputFilename: string | null;
  onCancel: () => void;
  onConfirm: (selectedNames: string[]) => void;
}

export function OldBinsModal({
  bins,
  outputFilename,
  onCancel,
  onConfirm,
}: OldBinsModalProps) {
  const candidates = bins.filter(
    (b) =>
      !outputFilename ||
      b.name.toLowerCase() !== outputFilename.toLowerCase(),
  );
  const [checked, setChecked] = useState<Record<string, boolean>>(() =>
    Object.fromEntries(candidates.map((b) => [b.name, true])),
  );

  const toggle = (name: string) =>
    setChecked((prev) => ({ ...prev, [name]: !prev[name] }));

  return (
    <div class="fixed inset-0 z-50 bg-black/50 backdrop-blur-[2px] flex items-center justify-center p-4">
      <div class="w-full max-w-md rounded-2xl bg-white dark:bg-[#202024] border border-zinc-200 dark:border-zinc-700/80 shadow-2xl p-5 fade-in space-y-4">
        <div class="flex items-start gap-3">
          <div class="w-9 h-9 rounded-xl bg-amber-400/15 text-amber-600 dark:text-amber-400 flex items-center justify-center shrink-0">
            <Trash2 class="w-5 h-5" />
          </div>
          <div>
            <h3 class="text-[15px] font-semibold">确认清理卡上的旧 .bin 文件</h3>
            <p class="text-[12px] text-zinc-500 dark:text-zinc-400 mt-0.5 leading-relaxed">
              为防止相机误识别旧固件包，以下勾选文件将在新文件写入并全部通过读回校验后删除。
            </p>
          </div>
        </div>

        <div class="rounded-xl bg-zinc-50 dark:bg-zinc-900/60 border border-zinc-200 dark:border-zinc-800 divide-y divide-zinc-200/70 dark:divide-zinc-800 max-h-56 overflow-y-auto scrollbar-thin">
          {candidates.map((b) => (
            <label
              key={b.name}
              class="flex items-center justify-between px-3.5 py-2.5 text-[12.5px] cursor-pointer"
            >
              <div class="flex items-center gap-2.5 min-w-0">
                <input
                  type="checkbox"
                  checked={!!checked[b.name]}
                  onChange={() => toggle(b.name)}
                  class="accent-amber-500 w-4 h-4 rounded shrink-0"
                />
                <span class="font-mono truncate">{b.name}</span>
              </div>
              <span class="text-[11px] text-zinc-400 font-mono shrink-0 ml-2">
                {formatBytes(b.size_bytes)}
              </span>
            </label>
          ))}
        </div>

        <div class="flex justify-end gap-2">
          <button
            type="button"
            onClick={onCancel}
            class="px-4 py-2 rounded-xl border border-zinc-200 dark:border-zinc-700 text-[12.5px] font-medium hover:bg-zinc-50 dark:hover:bg-zinc-800 transition-colors"
          >
            取消
          </button>
          <button
            type="button"
            onClick={() =>
              onConfirm(
                candidates.filter((b) => checked[b.name]).map((b) => b.name),
              )
            }
            class="px-4 py-2 rounded-xl bg-amber-400 text-zinc-950 text-[12.5px] font-semibold hover:bg-amber-300 transition-colors"
          >
            确认并开始写入
          </button>
        </div>
      </div>
    </div>
  );
}
