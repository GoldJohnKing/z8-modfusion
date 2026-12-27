import type { ToastItem } from "../lib/types";

interface ToastProps {
  items: ToastItem[];
}

export function ToastContainer({ items }: ToastProps) {
  if (items.length === 0) return null;
  return (
    <div class="fixed top-4 right-4 z-50 flex flex-col gap-2 pointer-events-none">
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
            class={`fade-in px-3.5 py-2 rounded-xl text-[12.5px] font-medium shadow-lg ${cls}`}
          >
            {t.message}
          </div>
        );
      })}
    </div>
  );
}
