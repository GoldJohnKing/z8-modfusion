import { ExternalLink, FileText, FolderArchive } from "lucide-preact";
import type { AppMetadata } from "../lib/types";

interface ManualsViewProps {
  meta: AppMetadata;
  onOpenResource: (relPath: string) => void;
  onOpenExternal: (url: string) => void;
}

export function ManualsView({
  meta,
  onOpenResource,
  onOpenExternal,
}: ManualsViewProps) {
  const byId = Object.fromEntries(
    meta.companion_tools.map((t) => [t.id, t]),
  );

  const items = [
    {
      spec: byId["nfp_f_lut"],
      desc: "NikonFirmwarePatch 发布的 65 阶 Log3G10 视频后期调色 LUT 压缩包（离线内置）。",
      action: "打开压缩包",
      Icon: FolderArchive,
      online: false,
    },
    {
      spec: byId["manual_beginner"],
      desc: "固件安装流程与常用扩展功能入门指南（PDF）。",
      action: byId["manual_beginner"]?.available ? "打开 PDF" : "前往上游获取",
      Icon: FileText,
      online: !byId["manual_beginner"]?.available,
    },
    {
      spec: byId["manual_full"],
      desc: "固件全部扩展功能与相机内菜单项的详细使用说明（PDF）。",
      action: byId["manual_full"]?.available ? "打开 PDF" : "前往上游获取",
      Icon: FileText,
      online: !byId["manual_full"]?.available,
    },
  ];

  return (
    <div class="space-y-4">
      <header>
        <h1 class="text-[22px] font-bold tracking-tight">手册与资源</h1>
        <p class="text-[13px] text-zinc-500 dark:text-zinc-400 mt-0.5">
          离线视频后期 F LUT 包与固件使用手册，点击即可使用系统默认程序打开。
        </p>
      </header>

      <div class="grid sm:grid-cols-2 gap-3.5">
        {items.map(({ spec, desc, action, Icon, online }) => {
          if (!spec) return null;
          return (
            <div
              key={spec.id}
              class="rounded-2xl bg-white dark:bg-[#1E1E22] border border-zinc-200/80 dark:border-zinc-800 p-4 sm:p-5 shadow-sm flex flex-col justify-between gap-4"
            >
              <div class="flex items-start gap-3">
                <div class="w-9 h-9 rounded-xl bg-amber-400/15 text-amber-600 dark:text-amber-400 flex items-center justify-center shrink-0">
                  <Icon class="w-4 h-4" />
                </div>
                <div class="min-w-0">
                  <div class="text-[14px] font-semibold">{spec.title}</div>
                  <p class="text-[12px] text-zinc-500 dark:text-zinc-400 mt-1 leading-relaxed">
                    {desc}
                  </p>
                </div>
              </div>
              <div class="flex justify-end">
                <button
                  type="button"
                  onClick={() => {
                    if (!online && spec.available && spec.rel_path) {
                      onOpenResource(spec.rel_path);
                    } else if (spec.external_url) {
                      onOpenExternal(spec.external_url);
                    }
                  }}
                  class="whitespace-nowrap inline-flex items-center gap-1.5 text-[12px] px-3.5 py-1.5 rounded-xl border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-50 dark:hover:bg-zinc-800 transition-colors"
                >
                  {online && <ExternalLink class="w-3.5 h-3.5" />}
                  {action}
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
