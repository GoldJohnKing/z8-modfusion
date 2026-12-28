import { X } from "lucide-preact";
import type { ToastItem } from "../lib/types";

interface ToastProps {
  items: ToastItem[];
  onDismiss: (id: number) => void;
}

export function ToastContainer({ items, onDismiss }: ToastProps) {
  if (items.length === 0) return null;
  return (
    <div
      role="status"
      aria-live="polite"
      class="fixed left-2.5 bottom-4 md:bottom-14 z-50 flex flex-col items-start gap-2 pointer-events-none max-w-[calc(100vw-1.5rem)]"
    >
      {items.map((t) => {
        const cls =
          t.tone === "success"
            ? "bg-emerald-600 text-white"
            : t.tone === "error"
              ? "bg-red-600 text-white"
              : t.tone === "warn"
                ? "bg-amber-500 text-zinc-950"
                : "bg-zinc-900 text-zinc-100 dark:bg-zinc-100 dark:text-zinc-900";
        return (
          <div
            key={t.id}
            class={`fade-in pointer-events-auto inline-flex items-center gap-2 max-w-[min(440px,calc(100vw-1.5rem))] pl-3 pr-2 py-1.5 rounded-xl text-[12px] font-medium shadow-lg ${cls}`}
          >
            <span class="min-w-0 leading-snug break-words">{t.message}</span>
            <button
              type="button"
              onClick={() => onDismiss(t.id)}
              aria-label="关闭通知"
              class="shrink-0 p-0.5 rounded-md opacity-75 hover:opacity-100 transition-opacity"
            >
              <X class="w-3.5 h-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
