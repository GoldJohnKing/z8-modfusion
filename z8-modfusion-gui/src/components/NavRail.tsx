import {
  AudioWaveform,
  BookOpen,
  Cpu,
  Info,
  Layers,
  Moon,
  Palette,
  Sparkles,
  Sun,
} from "lucide-preact";
import type { ViewId } from "../lib/types";

interface NavRailProps {
  activeView: ViewId;
  onSelectView: (view: ViewId) => void;
  appVersion: string;
  darkMode: boolean;
  onToggleTheme: () => void;
}

const NAV_ITEMS: Array<{
  id: ViewId;
  label: string;
  Icon: typeof Cpu;
}> = [
  { id: "flash", label: "固件与写卡", Icon: Cpu },
  { id: "shutter", label: "快门声工作台", Icon: AudioWaveform },
  { id: "slot_manager", label: "滤镜槽管理", Icon: Layers },
  { id: "lut_to_np3", label: "LUT 转 NP3", Icon: Sparkles },
  { id: "chroma_atlas", label: "色彩图鉴", Icon: Palette },
  { id: "manuals", label: "手册与资源", Icon: BookOpen },
  { id: "about", label: "帮助与关于", Icon: Info },
];

export function NavRail({
  activeView,
  onSelectView,
  appVersion,
  darkMode,
  onToggleTheme,
}: NavRailProps) {
  return (
    <aside class="flex md:flex-col items-center md:items-stretch justify-between md:w-[76px] lg:w-[196px] shrink-0 bg-white/95 dark:bg-[#1B1B1F]/95 border-b md:border-b-0 md:border-r border-zinc-200/80 dark:border-zinc-800/80 px-2 py-2 md:py-4 z-20">
      <div class="flex md:flex-col items-center md:items-stretch gap-1 md:gap-5 w-full md:w-auto overflow-x-auto md:overflow-visible">
        <div class="flex items-center gap-2.5 px-2 md:px-2.5 shrink-0">
          <div class="w-8 h-8 rounded-lg bg-amber-400 text-zinc-950 font-black text-xs flex items-center justify-center shadow-sm tracking-tighter">
            Z8
          </div>
          <div class="hidden lg:block leading-tight">
            <div class="text-[13px] font-semibold tracking-tight">ModFusion</div>
            <div class="text-[10px] text-zinc-500 dark:text-zinc-400 font-mono">
              v{appVersion}
            </div>
          </div>
        </div>

        <nav class="flex md:flex-col gap-1 flex-1 md:flex-none justify-center md:justify-start">
          {NAV_ITEMS.map(({ id, label, Icon }) => {
            const active = activeView === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => onSelectView(id)}
                title={label}
                class={`flex items-center justify-center lg:justify-start gap-2.5 px-2.5 lg:px-3 py-2 rounded-xl text-[13px] font-medium transition-colors whitespace-nowrap ${
                  active
                    ? "bg-amber-400/15 text-amber-600 dark:text-amber-400"
                    : "text-zinc-600 dark:text-zinc-400 hover:bg-zinc-100 dark:hover:bg-zinc-800/80 hover:text-zinc-900 dark:hover:text-zinc-100"
                }`}
              >
                <Icon class="w-[18px] h-[18px] shrink-0" />
                <span class="hidden lg:inline truncate">{label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      <div class="flex md:flex-col items-center md:items-stretch gap-1 shrink-0">
        <button
          type="button"
          onClick={onToggleTheme}
          title={darkMode ? "切换为浅色主题" : "切换为深色主题"}
          class="flex items-center justify-center lg:justify-start gap-2.5 px-2.5 lg:px-3 py-2 rounded-xl text-[12px] text-zinc-500 dark:text-zinc-400 hover:bg-zinc-100 dark:hover:bg-zinc-800/80 transition-colors whitespace-nowrap"
        >
          {darkMode ? (
            <Sun class="w-4 h-4 shrink-0" />
          ) : (
            <Moon class="w-4 h-4 shrink-0" />
          )}
          <span class="hidden lg:inline">{darkMode ? "浅色模式" : "深色模式"}</span>
        </button>
      </div>
    </aside>
  );
}
