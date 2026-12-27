import {
  BookOpen,
  ExternalLink,
  FileText,
  FolderArchive,
  Globe,
} from "lucide-preact";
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

  const mBeginner = byId["manual_beginner"];
  const mFull = byId["manual_full"];
  const fLut = byId["nfp_f_lut"];
  const chroma = byId["chroma_atlas"];

  const openSpec = (spec: (typeof byId)[string] | undefined) => {
    if (!spec) return;
    if (spec.available && spec.rel_path) {
      onOpenResource(spec.rel_path);
    } else if (spec.external_url) {
      onOpenExternal(spec.external_url);
    }
  };

  return (
    <div class="space-y-4">
      <header>
        <h1 class="text-[22px] font-bold tracking-tight">手册与资源</h1>
        <p class="text-[13px] text-zinc-500 dark:text-zinc-400 mt-0.5">
          离线内置的使用手册、视频后期调色包与在线 LUT 图鉴入口。
        </p>
      </header>

      <div class="grid sm:grid-cols-2 gap-3.5">
        {/* Combined z8-extended PDF Manuals Card */}
        <div class="sm:col-span-2 rounded-2xl bg-white dark:bg-[#1E1E22] border border-zinc-200/80 dark:border-zinc-800 p-4 sm:p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div class="flex items-start gap-3 min-w-0">
            <div class="w-9 h-9 rounded-xl bg-amber-400/15 text-amber-600 dark:text-amber-400 flex items-center justify-center shrink-0">
              <BookOpen class="w-4 h-4" />
            </div>
            <div class="min-w-0">
              <div class="flex items-center gap-2 flex-wrap">
                <span class="text-[14px] font-semibold">z8-extended 使用手册</span>
                <span class="text-[11px] px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-600 dark:text-emerald-400">
                  离线 PDF
                </span>
              </div>
              <p class="text-[12px] text-zinc-500 dark:text-zinc-400 mt-1 leading-relaxed">
                包含面向初级用户的固件安装入门指南，以及逐项介绍扩展菜单与高级功能的完整使用说明。
              </p>
            </div>
          </div>

          <div class="flex items-center gap-2 shrink-0 flex-wrap">
            <button
              type="button"
              onClick={() => openSpec(mBeginner)}
              class="whitespace-nowrap inline-flex items-center gap-1.5 text-[12.5px] font-medium px-3.5 py-2 rounded-xl border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-50 dark:hover:bg-zinc-800 transition-colors"
            >
              <FileText class="w-3.5 h-3.5 text-amber-500" />
              入门指南
            </button>
            <button
              type="button"
              onClick={() => openSpec(mFull)}
              class="whitespace-nowrap inline-flex items-center gap-1.5 text-[12.5px] font-medium px-3.5 py-2 rounded-xl border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-50 dark:hover:bg-zinc-800 transition-colors"
            >
              <FileText class="w-3.5 h-3.5 text-amber-500" />
              使用说明
            </button>
          </div>
        </div>

        {/* F LUT Video Grading Package */}
        {fLut && (
          <div class="rounded-2xl bg-white dark:bg-[#1E1E22] border border-zinc-200/80 dark:border-zinc-800 p-4 sm:p-5 shadow-sm flex flex-col justify-between gap-4">
            <div class="flex items-start gap-3">
              <div class="w-9 h-9 rounded-xl bg-amber-400/15 text-amber-600 dark:text-amber-400 flex items-center justify-center shrink-0">
                <FolderArchive class="w-4 h-4" />
              </div>
              <div class="min-w-0">
                <div class="flex items-center gap-2 flex-wrap">
                  <span class="text-[14px] font-semibold">{fLut.title}</span>
                  <span class="text-[11px] px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-600 dark:text-emerald-400">
                    离线 ZIP
                  </span>
                </div>
                <p class="text-[12px] text-zinc-500 dark:text-zinc-400 mt-1 leading-relaxed">
                  NikonFirmwarePatch 发布的 65 阶 Log3G10 视频后期调色 LUT 压缩包。
                </p>
              </div>
            </div>
            <div class="flex justify-end">
              <button
                type="button"
                onClick={() => openSpec(fLut)}
                class="whitespace-nowrap inline-flex items-center gap-1.5 text-[12px] px-3.5 py-1.5 rounded-xl border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-50 dark:hover:bg-zinc-800 transition-colors"
              >
                打开压缩包
              </button>
            </div>
          </div>
        )}

        {/* Chroma Atlas (Default Browser External Link) */}
        {chroma && (
          <div class="rounded-2xl bg-white dark:bg-[#1E1E22] border border-zinc-200/80 dark:border-zinc-800 p-4 sm:p-5 shadow-sm flex flex-col justify-between gap-4">
            <div class="flex items-start gap-3">
              <div class="w-9 h-9 rounded-xl bg-amber-400/15 text-amber-600 dark:text-amber-400 flex items-center justify-center shrink-0">
                <Globe class="w-4 h-4" />
              </div>
              <div class="min-w-0">
                <div class="flex items-center gap-2 flex-wrap">
                  <span class="text-[14px] font-semibold">{chroma.title}</span>
                  <span class="text-[11px] px-2 py-0.5 rounded-full bg-zinc-100 dark:bg-zinc-800 text-zinc-500 dark:text-zinc-400">
                    需联网 · 浏览器打开
                  </span>
                </div>
                <p class="text-[12px] text-zinc-500 dark:text-zinc-400 mt-1 leading-relaxed">
                  收录 905 款照片 LUT 与专属实拍样片，支持自选照片对照风格并打包下载 .CUBE / .NP3。
                </p>
              </div>
            </div>
            <div class="flex justify-end">
              <button
                type="button"
                onClick={() => chroma.external_url && onOpenExternal(chroma.external_url)}
                class="whitespace-nowrap inline-flex items-center gap-1.5 text-[12px] px-3.5 py-1.5 rounded-xl border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-50 dark:hover:bg-zinc-800 transition-colors"
              >
                <ExternalLink class="w-3.5 h-3.5" />
                浏览器打开
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
