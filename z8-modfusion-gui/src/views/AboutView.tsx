import { useState } from "preact/hooks";
import { AlertTriangle, Copy, ExternalLink, FileText, X } from "lucide-preact";
import type { AppMetadata } from "../lib/types";

interface AboutViewProps {
  meta: AppMetadata;
  appSha256: string | null;
  onCopyText: (text: string, label: string) => void;
  onReadLicense: (filename: string) => Promise<string>;
  onOpenExternal: (url: string) => void;
}

export function AboutView({
  meta,
  appSha256,
  onCopyText,
  onReadLicense,
  onOpenExternal,
}: AboutViewProps) {
  const [licenseModal, setLicenseModal] = useState<{
    title: string;
    content: string;
  } | null>(null);

  const openLicense = async (title: string, file: string) => {
    try {
      const content = await onReadLicense(file);
      setLicenseModal({ title, content });
    } catch (e) {
      setLicenseModal({
        title,
        content: `无法加载许可文件：${String(e)}`,
      });
    }
  };

  return (
    <div class="space-y-4">
      <header>
        <h1 class="text-[22px] font-bold tracking-tight">帮助与关于</h1>
        <p class="text-[13px] text-zinc-500 dark:text-zinc-400 mt-0.5">
          版本基线、校验值、风险提示与内置开源组件许可。
        </p>
      </header>

      <section class="rounded-2xl bg-white dark:bg-[#1E1E22] border border-zinc-200/80 dark:border-zinc-800 p-5 shadow-sm space-y-3.5">
        <div class="flex items-start justify-between gap-3 flex-wrap">
          <div>
            <div class="text-[14.5px] font-semibold">
              {meta.app_name} v{meta.app_version}
            </div>
            <div class="text-[12px] font-mono text-zinc-500 dark:text-zinc-400 mt-1 space-y-0.5">
              <div>
                基线：{meta.recipes_manifest.baseline.camera}{" "}
                {meta.recipes_manifest.baseline.official_firmware} · 固件版本：
                {meta.firmware_version} · Build ID：{meta.build_id}
              </div>
              <div class="truncate max-w-xl">
                程序 SHA-256：{appSha256 ?? "正在后台计算…"}
              </div>
            </div>
          </div>

          <div class="flex items-center gap-2">
            <button
              type="button"
              onClick={() => onCopyText(meta.build_id, "已复制 Build ID")}
              class="inline-flex items-center gap-1.5 text-[12px] px-3 py-1.5 rounded-xl border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-50 dark:hover:bg-zinc-800 transition-colors"
            >
              <Copy class="w-3.5 h-3.5" /> 复制 Build ID
            </button>
            <button
              type="button"
              disabled={!appSha256}
              onClick={() =>
                appSha256 && onCopyText(appSha256, "已复制程序 SHA-256")
              }
              class="inline-flex items-center gap-1.5 text-[12px] px-3 py-1.5 rounded-xl border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-50 dark:hover:bg-zinc-800 disabled:opacity-40 transition-colors"
            >
              <Copy class="w-3.5 h-3.5" /> 复制 SHA-256
            </button>
          </div>
        </div>

        <div class="rounded-xl bg-amber-50/70 dark:bg-amber-950/20 border border-amber-200/80 dark:border-amber-900/50 p-3.5 text-[12px] text-amber-900 dark:text-amber-200 space-y-1 leading-relaxed">
          <div class="flex items-center gap-1.5 font-semibold">
            <AlertTriangle class="w-4 h-4 shrink-0" />
            风险与免责声明
          </div>
          <ul class="list-disc pl-5 space-y-0.5">
            <li>本项目非 Nikon 官方软件，与 Nikon 无任何关联，刷写第三方固件的风险由使用者自行承担。</li>
            <li>刷机前请备份存储卡重要数据，并确保相机电池电量充足。</li>
            <li>若需临时关闭扩展功能，可在存储卡根目录放置空文件 <code class="font-mono">SAFE.FLAG</code> 进入安全旁路。</li>
          </ul>
        </div>
      </section>

      <section class="rounded-2xl bg-white dark:bg-[#1E1E22] border border-zinc-200/80 dark:border-zinc-800 p-5 shadow-sm space-y-3">
        <h2 class="text-[14px] font-semibold">组件与开源许可</h2>
        <div class="divide-y divide-zinc-200/70 dark:divide-zinc-800">
          {meta.components.map((comp) => (
            <div key={comp.id} class="py-3 first:pt-0 last:pb-0 space-y-1.5">
              <div class="flex items-center justify-between gap-2 flex-wrap">
                <div class="flex items-center gap-2 flex-wrap">
                  <span class="text-[13px] font-semibold">{comp.name}</span>
                  <span class="text-[11px] font-mono px-2 py-0.5 rounded-md bg-zinc-100 dark:bg-zinc-800 text-zinc-600 dark:text-zinc-300">
                    {comp.license}
                  </span>
                </div>
                <div class="flex items-center gap-1.5 flex-wrap">
                  {comp.docs.map((doc) => (
                    <button
                      key={doc.file}
                      type="button"
                      onClick={() =>
                        openLicense(`${comp.name} · ${doc.label}`, doc.file)
                      }
                      class="inline-flex items-center gap-1 text-[11.5px] px-2.5 py-1 rounded-lg border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-50 dark:hover:bg-zinc-800 transition-colors"
                    >
                      <FileText class="w-3 h-3" /> {doc.label}
                    </button>
                  ))}
                  {comp.url && (
                    <button
                      type="button"
                      onClick={() => onOpenExternal(comp.url!)}
                      class="inline-flex items-center gap-1 text-[11.5px] px-2 py-1 rounded-lg text-zinc-500 hover:text-amber-500 transition-colors"
                      title={comp.url}
                    >
                      <ExternalLink class="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>
              <p class="text-[12px] text-zinc-500 dark:text-zinc-400">
                {comp.summary}
              </p>
              {comp.warning && (
                <p class="text-[11.5px] text-amber-700 dark:text-amber-300 bg-amber-50/70 dark:bg-amber-950/25 border border-amber-200/70 dark:border-amber-900/50 rounded-lg px-2.5 py-1.5">
                  {comp.warning}
                </p>
              )}
            </div>
          ))}
        </div>
      </section>

      {licenseModal && (
        <div class="fixed inset-0 z-50 bg-black/50 backdrop-blur-[2px] flex items-center justify-center p-4">
          <div class="w-full max-w-2xl max-h-[80vh] flex flex-col rounded-2xl bg-white dark:bg-[#202024] border border-zinc-200 dark:border-zinc-700/80 shadow-2xl fade-in">
            <div class="flex items-center justify-between px-5 py-3.5 border-b border-zinc-200 dark:border-zinc-800">
              <h3 class="text-[14px] font-semibold">{licenseModal.title}</h3>
              <button
                type="button"
                onClick={() => setLicenseModal(null)}
                class="p-1 rounded-lg hover:bg-zinc-100 dark:hover:bg-zinc-800"
              >
                <X class="w-4 h-4" />
              </button>
            </div>
            <pre class="flex-1 overflow-auto scrollbar-thin p-5 text-[11.5px] font-mono leading-relaxed whitespace-pre-wrap text-zinc-700 dark:text-zinc-300 selectable">
              {licenseModal.content}
            </pre>
          </div>
        </div>
      )}
    </div>
  );
}
