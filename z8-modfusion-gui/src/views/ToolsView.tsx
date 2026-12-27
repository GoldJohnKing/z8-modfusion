import { useEffect, useState } from "preact/hooks";
import {
  BookOpen,
  ExternalLink,
  FileText,
  FolderArchive,
  Globe,
  Layers,
  Loader2,
  Sparkles,
} from "lucide-preact";
import type { AppMetadata } from "../lib/types";

type ToolTab = "slots" | "lut" | "manuals";

interface ToolsViewProps {
  meta: AppMetadata;
  onLoadHtml: (relPath: string) => Promise<string>;
  onOpenResource: (relPath: string) => void;
  onOpenExternal: (url: string) => void;
}

export function ToolsView({
  meta,
  onLoadHtml,
  onOpenResource,
  onOpenExternal,
}: ToolsViewProps) {
  const [tab, setTab] = useState<ToolTab>("slots");
  const [loadedHtml, setLoadedHtml] = useState<Record<string, string>>({});
  const [loadingKey, setLoadingKey] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const byId = Object.fromEntries(
    meta.companion_tools.map((t) => [t.id, t]),
  );

  // Strict lazy load: fetch offline HTML only when the corresponding tab is selected
  useEffect(() => {
    const toolId = tab === "slots" ? "slot_manager" : tab === "lut" ? "lut_to_np3" : null;
    if (!toolId) return;
    const spec = byId[toolId];
    if (!spec?.available || !spec.rel_path || loadedHtml[toolId]) return;

    let cancelled = false;
    setLoadingKey(toolId);
    setLoadError(null);
    onLoadHtml(spec.rel_path)
      .then((html) => {
        if (!cancelled) {
          setLoadedHtml((prev) => ({ ...prev, [toolId]: html }));
        }
      })
      .catch((err) => {
        if (!cancelled) setLoadError(String(err));
      })
      .finally(() => {
        if (!cancelled) setLoadingKey(null);
      });
    return () => {
      cancelled = true;
    };
  }, [tab]);

  const tabBtn = (id: ToolTab, label: string, Icon: typeof Layers) => (
    <button
      type="button"
      onClick={() => setTab(id)}
      class={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-[12.5px] font-medium transition-all ${
        tab === id
          ? "bg-white dark:bg-zinc-900 text-zinc-900 dark:text-zinc-100 shadow-sm"
          : "text-zinc-500 dark:text-zinc-400 hover:text-zinc-800 dark:hover:text-zinc-200"
      }`}
    >
      <Icon class="w-3.5 h-3.5" />
      {label}
    </button>
  );

  const renderEmbeddedTool = (toolId: string, note: string) => {
    const spec = byId[toolId];
    const html = loadedHtml[toolId];
    return (
      <section class="rounded-2xl bg-white dark:bg-[#1E1E22] border border-zinc-200/80 dark:border-zinc-800 shadow-sm overflow-hidden flex flex-col">
        <div class="flex items-center justify-between gap-3 px-4 py-3 border-b border-zinc-200/80 dark:border-zinc-800 flex-wrap">
          <div class="text-[12px] text-zinc-500 dark:text-zinc-400">{note}</div>
          {spec?.available && spec.rel_path && (
            <button
              type="button"
              onClick={() => onOpenResource(spec.rel_path!)}
              class="inline-flex items-center gap-1.5 text-[12px] px-3 py-1 rounded-lg border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-50 dark:hover:bg-zinc-800 transition-colors shrink-0"
            >
              <ExternalLink class="w-3.5 h-3.5" /> 在浏览器中打开
            </button>
          )}
        </div>

        {loadingKey === toolId ? (
          <div class="h-[540px] flex items-center justify-center gap-2 text-[13px] text-zinc-500">
            <Loader2 class="w-4 h-4 animate-spin-slow text-amber-500" />
            正在按需加载离线工具…
          </div>
        ) : loadError ? (
          <div class="p-6 text-[12.5px] text-red-500">{loadError}</div>
        ) : html ? (
          <iframe
            title={spec?.title ?? toolId}
            srcDoc={html}
            class="w-full h-[560px] border-0 bg-white"
          />
        ) : (
          <div class="p-6 text-[12.5px] text-zinc-500">
            未检测到内嵌工具资源，请确认已执行资源组装。
          </div>
        )}
      </section>
    );
  };

  const fLut = byId["nfp_f_lut"];
  const mBeginner = byId["manual_beginner"];
  const mFull = byId["manual_full"];
  const chroma = byId["chroma_atlas"];

  return (
    <div class="space-y-4">
      <header>
        <h1 class="text-[22px] font-bold tracking-tight">配套工具</h1>
        <p class="text-[13px] text-zinc-500 dark:text-zinc-400 mt-0.5">
          离线网页工具按需懒加载，不影响启动速度。
        </p>
      </header>

      <div class="inline-flex flex-wrap gap-1.5 p-1 rounded-2xl bg-zinc-200/60 dark:bg-zinc-800/60">
        {tabBtn("slots", "滤镜槽管理", Layers)}
        {tabBtn("lut", "LUT 转 NP3", Sparkles)}
        {tabBtn("manuals", "LUT 包与手册", BookOpen)}
      </div>

      {tab === "slots" &&
        renderEmbeddedTool(
          "slot_manager",
          "读写存储卡 FWEXT 中的 C-10 至 C-64 扩展优化校准槽（直写存储卡建议点右侧在 Edge / Chrome 中打开）。",
        )}

      {tab === "lut" &&
        renderEmbeddedTool(
          "lut_to_np3",
          "离线将 .cube 3D LUT 转换为 Nikon .NP3 配方文件。",
        )}

      {tab === "manuals" && (
        <div class="grid sm:grid-cols-2 gap-3">
          {[
            {
              spec: fLut,
              meta: "离线压缩包 · NikonFirmwarePatch Log3G10 后期调色",
              action: "打开压缩包",
              Icon: FolderArchive,
              online: false,
            },
            {
              spec: mBeginner,
              meta: "PDF · YCX81 编写 · 安装与常用功能入门",
              action: mBeginner?.available ? "打开 PDF" : "前往上游获取",
              Icon: FileText,
              online: !mBeginner?.available,
            },
            {
              spec: mFull,
              meta: "PDF · YCX81 编写 · 扩展功能完整说明",
              action: mFull?.available ? "打开 PDF" : "前往上游获取",
              Icon: FileText,
              online: !mFull?.available,
            },
            {
              spec: chroma,
              meta: "需联网 · 浏览器打开 · 905 款照片 LUT 图鉴",
              action: "浏览器打开",
              Icon: Globe,
              online: true,
            },
          ].map(({ spec, meta: desc, action, Icon, online }) => {
            if (!spec) return null;
            return (
              <div
                key={spec.id}
                class="rounded-2xl bg-white dark:bg-[#1E1E22] border border-zinc-200/80 dark:border-zinc-800 p-4 shadow-sm flex flex-col justify-between gap-3"
              >
                <div class="flex items-start gap-3">
                  <div class="w-9 h-9 rounded-xl bg-amber-400/15 text-amber-600 dark:text-amber-400 flex items-center justify-center shrink-0">
                    <Icon class="w-4 h-4" />
                  </div>
                  <div class="min-w-0">
                    <div class="text-[13.5px] font-semibold">{spec.title}</div>
                    <div class="text-[11.5px] text-zinc-500 dark:text-zinc-400 mt-0.5">
                      {desc}
                    </div>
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
                    class="inline-flex items-center gap-1.5 text-[12px] px-3.5 py-1.5 rounded-xl border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-50 dark:hover:bg-zinc-800 transition-colors"
                  >
                    {online && <ExternalLink class="w-3.5 h-3.5" />}
                    {action}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
