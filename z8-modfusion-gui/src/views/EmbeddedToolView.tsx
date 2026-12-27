import { useEffect, useRef, useState } from "preact/hooks";
import {
  ExternalLink,
  FolderOpen,
  HardDrive,
  Loader2,
} from "lucide-preact";
import { injectOfflineToolEnhancements } from "../lib/iframeBridge";
import * as ipc from "../lib/ipc";
import type { CardInfo } from "../lib/types";

interface EmbeddedToolViewProps {
  toolId: "slot_manager" | "lut_to_np3" | "chroma_atlas";
  title: string;
  relPath: string | null;
  externalUrl: string | null;
  active: boolean;
  darkMode: boolean;
  selectedCard: CardInfo | null;
  onPickGlobalCardDir: () => Promise<string | null>;
  onOpenResource: (relPath: string) => void;
  onOpenExternal: (url: string) => void;
}

export function EmbeddedToolView({
  toolId,
  title,
  relPath,
  externalUrl,
  active,
  darkMode,
  selectedCard,
  onPickGlobalCardDir,
  onOpenResource,
  onOpenExternal,
}: EmbeddedToolViewProps) {
  const iframeRef = useRef<HTMLIFrameElement | null>(null);
  const [hasActivated, setHasActivated] = useState(active);
  const [srcDoc, setSrcDoc] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [bridgeReady, setBridgeReady] = useState(false);
  const lastSyncedPathRef = useRef<string | null>(null);

  useEffect(() => {
    if (active && !hasActivated) {
      setHasActivated(true);
    }
  }, [active, hasActivated]);

  // Lazy load offline HTML once on first visit
  useEffect(() => {
    if (!hasActivated || !relPath || srcDoc) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    ipc
      .getCompanionToolHtml(relPath)
      .then((raw) => {
        if (cancelled) return;
        const enhanced = injectOfflineToolEnhancements(raw, {
          darkMode,
          enableFsBridge: toolId === "slot_manager",
        });
        setSrcDoc(enhanced);
      })
      .catch((e) => {
        if (!cancelled) setError(String(e));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [hasActivated, relPath]);

  // Live theme sync to offline iframe without reload
  useEffect(() => {
    if (!relPath) return;
    iframeRef.current?.contentWindow?.postMessage(
      { type: "z8-theme", dark: darkMode },
      "*",
    );
  }, [darkMode, relPath, bridgeReady]);

  // Handle Slot Manager RPC bridge (Rust FWEXT file I/O + global folder picker sync)
  useEffect(() => {
    if (toolId !== "slot_manager") return;

    const onMessage = async (ev: MessageEvent) => {
      const win = iframeRef.current?.contentWindow;
      if (!win || ev.source !== win) return;
      const msg = ev.data;
      if (!msg) return;

      if (msg.source === "z8-slot-bridge-ready") {
        setBridgeReady(true);
        return;
      }
      if (msg.source !== "z8-slot-bridge") return;

      const reply = (result?: unknown, err?: unknown) => {
        win.postMessage(
          {
            source: "z8-slot-bridge-resp",
            id: msg.id,
            result,
            error: err ? String(err) : undefined,
          },
          "*",
        );
      };

      try {
        const p = msg.payload ?? {};
        if (msg.method === "listDir") {
          reply(await ipc.fwextListDir(p.cardRoot, p.subRel ?? ""));
        } else if (msg.method === "ensureDir") {
          await ipc.fwextEnsureDir(p.cardRoot, p.subRel ?? "");
          reply(true);
        } else if (msg.method === "readFile") {
          reply(await ipc.fwextReadFile(p.cardRoot, p.relPath));
        } else if (msg.method === "writeFile") {
          await ipc.fwextWriteFile(p.cardRoot, p.relPath, p.data);
          reply(true);
        } else if (msg.method === "deleteFile") {
          await ipc.fwextDeleteFile(p.cardRoot, p.relPath);
          reply(true);
        } else if (msg.method === "pickCardDir") {
          const picked = await onPickGlobalCardDir();
          if (picked) lastSyncedPathRef.current = picked;
          reply(picked);
        } else {
          reply(undefined, `Unsupported bridge method: ${msg.method}`);
        }
      } catch (err) {
        reply(undefined, err);
      }
    };

    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [toolId, onPickGlobalCardDir]);

  // Auto-sync global selectedCard path into Slot Manager whenever ready or changed
  useEffect(() => {
    if (toolId !== "slot_manager" || !bridgeReady || !selectedCard?.path) return;
    if (lastSyncedPathRef.current === selectedCard.path) return;
    lastSyncedPathRef.current = selectedCard.path;
    iframeRef.current?.contentWindow?.postMessage(
      { type: "z8-sync-card", path: selectedCard.path },
      "*",
    );
  }, [toolId, bridgeReady, selectedCard?.path]);

  if (!hasActivated) return null;

  return (
    <div class={`h-full w-full flex flex-col ${active ? "" : "hidden"}`}>
      {/* Slim 44px top utility strip so the tool fills nearly 100% of the window */}
      <div class="h-11 shrink-0 px-4 bg-white/95 dark:bg-[#1B1B1F]/95 border-b border-zinc-200/80 dark:border-zinc-800/80 flex items-center justify-between gap-3">
        <div class="flex items-center gap-3 min-w-0">
          <span class="text-[13.5px] font-semibold truncate">{title}</span>
          {toolId === "slot_manager" && (
            <div class="hidden sm:flex items-center gap-2 text-[11.5px] text-zinc-500 dark:text-zinc-400 min-w-0">
              <HardDrive class="w-3.5 h-3.5 text-amber-500 shrink-0" />
              <span class="font-mono truncate">
                {selectedCard
                  ? `已同步：${selectedCard.path}`
                  : "尚未选择目标存储卡"}
              </span>
            </div>
          )}
          {toolId === "chroma_atlas" && (
            <span class="text-[11px] px-2 py-0.5 rounded-full bg-zinc-100 dark:bg-zinc-800 text-zinc-500 dark:text-zinc-400">
              在线图鉴
            </span>
          )}
        </div>

        <div class="flex items-center gap-2 shrink-0">
          {toolId === "slot_manager" && (
            <button
              type="button"
              onClick={() => {
                onPickGlobalCardDir();
              }}
              class="whitespace-nowrap inline-flex items-center gap-1.5 text-[12px] px-2.5 py-1 rounded-lg border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800 transition-colors"
            >
              <FolderOpen class="w-3.5 h-3.5" /> 切换目录
            </button>
          )}
          <button
            type="button"
            onClick={() => {
              if (relPath) onOpenResource(relPath);
              else if (externalUrl) onOpenExternal(externalUrl);
            }}
            class="whitespace-nowrap inline-flex items-center gap-1.5 text-[12px] px-2.5 py-1 rounded-lg border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800 transition-colors"
          >
            <ExternalLink class="w-3.5 h-3.5" /> 在浏览器中打开
          </button>
        </div>
      </div>

      {/* Full-bleed tool surface */}
      <div class="flex-1 min-h-0 w-full relative bg-[#F5F6F8] dark:bg-[#141416]">
        {loading ? (
          <div class="h-full w-full flex items-center justify-center gap-2 text-[13px] text-zinc-500">
            <Loader2 class="w-5 h-5 animate-spin-slow text-amber-500" />
            正在加载 {title}…
          </div>
        ) : error ? (
          <div class="p-6 text-[13px] text-red-500">{error}</div>
        ) : relPath && srcDoc ? (
          <iframe
            ref={iframeRef}
            title={title}
            srcDoc={srcDoc}
            class="w-full h-full border-0 block"
          />
        ) : externalUrl ? (
          <iframe
            ref={iframeRef}
            title={title}
            src={externalUrl}
            class="w-full h-full border-0 block bg-[#151614]"
          />
        ) : null}
      </div>
    </div>
  );
}
