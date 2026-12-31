import { useCallback, useEffect, useRef, useState } from "preact/hooks";
import { listen } from "@tauri-apps/api/event";
import { getCurrentWebview } from "@tauri-apps/api/webview";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { Loader2 } from "lucide-preact";
import { NavRail } from "./components/NavRail";
import { ToastContainer } from "./components/Toast";
import * as ipc from "./lib/ipc";
import {
  defaultRecipeId,
  recipeTotalBytes,
  shouldResetWriteOnModeChange,
} from "./lib/logic";
import type {
  AppMetadata,
  CardInfo,
  FirmwareValidationResult,
  ShutterImportProgress,
  ShutterImportResult,
  ToastItem,
  ViewId,
  WriteError,
  WriteMode,
  WriteProgress,
  WriteResult,
} from "./lib/types";
import { AboutView } from "./views/AboutView";
import { EmbeddedToolView } from "./views/EmbeddedToolView";
import { FlashView } from "./views/FlashView";
import { ManualsView } from "./views/ManualsView";
import { ShutterView } from "./views/ShutterView";

function getInitialDarkMode(): boolean {
  const saved = localStorage.getItem("z8-modfusion-theme");
  if (saved === "dark") return true;
  if (saved === "light") return false;
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? true;
}

export function App() {
  const [darkMode, setDarkMode] = useState<boolean>(getInitialDarkMode);
  const [activeView, setActiveView] = useState<ViewId>("flash");
  const [meta, setMeta] = useState<AppMetadata | null>(null);
  const [bootError, setBootError] = useState<string | null>(null);
  const [appSha256, setAppSha256] = useState<string | null>(null);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const toastSeq = useRef(1);
  const toastTimers = useRef<Map<number, number>>(new Map());

  // Global synced target card / directory state (shared across FlashView, ShutterView, SlotManager)
  const [cards, setCards] = useState<CardInfo[]>([]);
  const [selectedCardId, setSelectedCardId] = useState<string | null>(null);
  const [scanningCards, setScanningCards] = useState(false);

  // FlashView state
  const [mode, setMode] = useState<WriteMode>("full");
  const [fwState, setFwState] = useState<
    "empty" | "validating" | "valid" | "wrong_version" | "corrupt"
  >("empty");
  const [fwResult, setFwResult] = useState<FirmwareValidationResult | null>(null);
  const [selectedRecipeId, setSelectedRecipeId] = useState("");
  const [writePhase, setWritePhase] = useState<
    "idle" | "running" | "success" | "error"
  >("idle");
  const [writeProgress, setWriteProgress] = useState<WriteProgress | null>(null);
  const [writeResult, setWriteResult] = useState<WriteResult | null>(null);
  const [writeError, setWriteError] = useState<WriteError | null>(null);

  // ShutterView state
  const [shutterSession, setShutterSession] = useState<ShutterImportResult | null>(
    null,
  );
  const [shutterImporting, setShutterImporting] = useState(false);
  const [shutterProgress, setShutterProgress] =
    useState<ShutterImportProgress | null>(null);

  const dismissToast = useCallback((id: number) => {
    const timer = toastTimers.current.get(id);
    if (timer !== undefined) {
      window.clearTimeout(timer);
      toastTimers.current.delete(id);
    }
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const showToast = useCallback(
    (message: string, tone: ToastItem["tone"] = "info") => {
      const id = toastSeq.current++;
      setToasts((prev) => {
        const next: ToastItem[] = [];
        for (const t of prev) {
          if (t.message === message && t.tone === tone) {
            const oldTimer = toastTimers.current.get(t.id);
            if (oldTimer !== undefined) {
              window.clearTimeout(oldTimer);
              toastTimers.current.delete(t.id);
            }
          } else {
            next.push(t);
          }
        }
        while (next.length >= 3) {
          const dropped = next.shift();
          if (dropped) {
            const oldTimer = toastTimers.current.get(dropped.id);
            if (oldTimer !== undefined) {
              window.clearTimeout(oldTimer);
              toastTimers.current.delete(dropped.id);
            }
          }
        }
        return [...next, { id, message, tone }];
      });
      const timer = window.setTimeout(() => {
        toastTimers.current.delete(id);
        setToasts((prev) => prev.filter((t) => t.id !== id));
      }, 3200);
      toastTimers.current.set(id, timer);
    },
    [],
  );

  useEffect(() => {
    return () => {
      for (const timer of toastTimers.current.values()) {
        window.clearTimeout(timer);
      }
      toastTimers.current.clear();
    };
  }, []);

  // Show hidden Tauri window only after first themed frame paints (eliminates white flash).
  // WKWebView never runs animation frames in a hidden window, so a timer guarantees the call.
  useEffect(() => {
    let shown = false;
    const show = () => {
      if (shown) return;
      shown = true;
      getCurrentWindow().show().catch(() => {});
    };
    requestAnimationFrame(show);
    const timer = window.setTimeout(show, 200);
    return () => window.clearTimeout(timer);
  }, []);

  // Sync dark class & root background color
  useEffect(() => {
    const root = document.documentElement;
    if (darkMode) {
      root.classList.add("dark");
      root.style.backgroundColor = "#141416";
    } else {
      root.classList.remove("dark");
      root.style.backgroundColor = "#F5F6F8";
    }
    localStorage.setItem("z8-modfusion-theme", darkMode ? "dark" : "light");
  }, [darkMode]);

  const computeRequiredBytes = useCallback(
    (m: AppMetadata | null, recipeId: string, writeMode: WriteMode): number => {
      if (!m) return 150 * 1024 * 1024;
      const r =
        m.recipes_manifest.recipes.find((x) => x.id === recipeId) ??
        m.recipes_manifest.recipes[0];
      const base = r ? recipeTotalBytes(r, m.recipes_manifest.common_assets) : 0;
      return writeMode === "full"
        ? base + 110 * 1024 * 1024
        : base + 16 * 1024 * 1024;
    },
    [],
  );

  const refreshCards = useCallback(
    async (m?: AppMetadata | null) => {
      const activeMeta = m ?? meta;
      const reqBytes = computeRequiredBytes(activeMeta, selectedRecipeId, mode);
      setScanningCards(true);
      try {
        const scanned = await ipc.scanCards(reqBytes);
        setCards((prev) => {
          const manual = prev.filter((c) => !c.is_removable);
          const merged = [...scanned, ...manual];
          if (
            merged.length > 0 &&
            (!selectedCardId || !merged.some((c) => c.id === selectedCardId))
          ) {
            setSelectedCardId(merged[0].id);
          }
          return merged;
        });
      } catch (e) {
        showToast(`扫描存储卡失败：${String(e)}`, "error");
      } finally {
        setScanningCards(false);
      }
    },
    [meta, selectedRecipeId, mode, selectedCardId, computeRequiredBytes, showToast],
  );

  const handlePickGlobalManualDir = useCallback(async (): Promise<string | null> => {
    const dir = await ipc.pickCardDirectory();
    if (!dir) return null;
    try {
      const reqBytes = computeRequiredBytes(meta, selectedRecipeId, mode);
      const info = await ipc.inspectCardDir(dir, reqBytes);
      setCards((prev) => {
        const filtered = prev.filter((c) => c.id !== info.id);
        return [info, ...filtered];
      });
      setSelectedCardId(info.id);
      showToast(`已同步目标目录：${info.path}`, "success");
      return info.path;
    } catch (e) {
      showToast(`无法检查目录：${String(e)}`, "error");
      return null;
    }
  }, [meta, selectedRecipeId, mode, computeRequiredBytes, showToast]);

  const writePhaseRef = useRef(writePhase);
  writePhaseRef.current = writePhase;
  const refreshCardsRef = useRef(refreshCards);
  refreshCardsRef.current = refreshCards;

  // Initial load: metadata + card scan + lazy app SHA-256
  useEffect(() => {
    ipc
      .getAppMetadata()
      .then((m) => {
        setMeta(m);
        const defId = defaultRecipeId(m.recipes_manifest.recipes);
        setSelectedRecipeId(defId);
        refreshCards(m);
      })
      .catch((e) => setBootError(String(e)));

    ipc
      .getAppSha256()
      .then((sha) => setAppSha256(sha))
      .catch(() => {});
  }, []);

  // Auto-refresh card list on OS volume arrival/removal events (debounced)
  useEffect(() => {
    let unlisten: (() => void) | undefined;
    let debounceTimer: number | undefined;
    listen("cards-changed", () => {
      if (debounceTimer !== undefined) {
        window.clearTimeout(debounceTimer);
      }
      debounceTimer = window.setTimeout(() => {
        debounceTimer = undefined;
        if (writePhaseRef.current !== "running") {
          refreshCardsRef.current();
        }
      }, 500);
    })
      .then((fn) => {
        unlisten = fn;
      })
      .catch(() => {});
    return () => {
      if (debounceTimer !== undefined) {
        window.clearTimeout(debounceTimer);
      }
      unlisten?.();
    };
  }, []);

  const handleValidateFirmwarePath = useCallback(
    async (path: string) => {
      setFwState("validating");
      setFwResult(null);
      try {
        const res = await ipc.validateFirmware(path);
        setFwResult(res);
        setFwState(res.status);
        if (res.status === "valid") {
          showToast(`官方固件 ${res.filename} 校验通过`, "success");
        }
      } catch (e) {
        setFwState("corrupt");
        setFwResult({
          status: "corrupt",
          code: "READ_IO",
          message: String(e),
          path,
          filename: path.split(/[\\/]/).pop() ?? path,
          size_bytes: 0,
          sha256: null,
          detected_version: null,
        });
      }
    },
    [showToast],
  );

  const handleImportShutterPath = useCallback(
    async (path: string) => {
      setShutterImporting(true);
      setShutterProgress({ percent: 5, message: "正在准备解码…" });
      try {
        const res = await ipc.importShutterMedia(path, (p) =>
          setShutterProgress(p),
        );
        setShutterSession(res);
        showToast(`已导入 ${res.file_name}`, "success");
      } catch (e) {
        const msg = String(e);
        if (msg.includes("CANCELLED")) {
          showToast("已取消音轨导入", "info");
        } else {
          showToast(msg, "error");
        }
      } finally {
        setShutterImporting(false);
        setShutterProgress(null);
      }
    },
    [showToast],
  );

  useEffect(() => {
    let unlisten: (() => void) | undefined;
    getCurrentWebview()
      .onDragDropEvent((event) => {
        if (event.payload.type !== "drop") return;
        const first = event.payload.paths[0];
        if (!first) return;
        if (activeView === "flash" && mode === "full" && writePhase !== "running") {
          handleValidateFirmwarePath(first);
        } else if (activeView === "shutter" && !shutterImporting) {
          handleImportShutterPath(first);
        }
      })
      .then((fn) => {
        unlisten = fn;
      })
      .catch(() => {});
    return () => {
      unlisten?.();
    };
  }, [
    activeView,
    mode,
    writePhase,
    shutterImporting,
    handleValidateFirmwarePath,
    handleImportShutterPath,
  ]);

  const handlePickFirmware = async () => {
    const path = await ipc.pickFirmwareFile();
    if (path) {
      await handleValidateFirmwarePath(path);
    }
  };

  const handleStartWrite = async (deleteOldBins: string[]) => {
    const selectedCard = cards.find((c) => c.id === selectedCardId);
    if (!selectedCard || !selectedRecipeId) return;
    setWritePhase("running");
    setWriteError(null);
    setWriteResult(null);
    setWriteProgress({
      stage: "preparing",
      percent: 2,
      current_file: "",
      bytes_done: 0,
      bytes_total: 0,
      message: "正在初始化写入任务…",
    });

    try {
      const result = await ipc.executeWrite(
        {
          mode,
          recipe_id: selectedRecipeId,
          card_root: selectedCard.path,
          official_firmware_path: mode === "full" ? (fwResult?.path ?? null) : null,
          delete_old_bins: deleteOldBins,
        },
        (progress) => setWriteProgress(progress),
      );
      setWriteResult(result);
      setWritePhase("success");
      showToast("写入与读回 SHA-256 校验全部通过", "success");
      refreshCards();
    } catch (err: unknown) {
      const parsed: WriteError =
        typeof err === "object" && err !== null && "code" in err
          ? (err as WriteError)
          : { code: "UNKNOWN", message: String(err), failed_file: null };
      setWriteError(parsed);
      setWritePhase("error");
    }
  };

  const handleResetWrite = useCallback(() => {
    setWritePhase("idle");
    setWriteError(null);
  }, []);

  const handleModeChange = useCallback(
    (nextMode: WriteMode) => {
      if (nextMode === mode) return;
      setMode(nextMode);
      if (shouldResetWriteOnModeChange(mode, nextMode, writePhase)) {
        handleResetWrite();
      }
    },
    [mode, writePhase, handleResetWrite],
  );

  const handleCopyText = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      showToast(label, "success");
    } catch {
      showToast("复制失败，请手动选中文本复制", "warn");
    }
  };

  if (bootError) {
    return (
      <div class="h-full w-full flex items-center justify-center p-6">
        <div class="max-w-md rounded-2xl bg-white dark:bg-[#1E1E22] border border-red-300 dark:border-red-900 p-6 space-y-2">
          <h1 class="text-[16px] font-semibold text-red-600 dark:text-red-400">
            启动初始化失败
          </h1>
          <p class="text-[13px] text-zinc-600 dark:text-zinc-300">{bootError}</p>
        </div>
      </div>
    );
  }

  if (!meta) {
    return (
      <div class="h-full w-full flex items-center justify-center gap-2 text-[13px] text-zinc-500 bg-[#F5F6F8] dark:bg-[#141416]">
        <Loader2 class="w-5 h-5 animate-spin-slow text-amber-500" />
        正在加载 Z8 ModFusion…
      </div>
    );
  }

  const selectedCard = cards.find((c) => c.id === selectedCardId) ?? null;
  const toolsById = Object.fromEntries(
    meta.companion_tools.map((t) => [t.id, t]),
  );
  const isFullBleed =
    activeView === "slot_manager" ||
    activeView === "lut_to_np3";

  return (
    <div class="flex flex-col md:flex-row h-full w-full">
      <NavRail
        activeView={activeView}
        onSelectView={setActiveView}
        appVersion={meta.app_version}
        darkMode={darkMode}
        onToggleTheme={() => setDarkMode((d) => !d)}
      />

      <main class="flex-1 min-w-0 h-full overflow-hidden relative">
        {/* Scrollable centered views */}
        <div
          class={`h-full w-full overflow-y-auto scrollbar-thin ${
            isFullBleed ? "hidden" : ""
          }`}
        >
          <div class="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-5 sm:py-7 fade-in">
            {activeView === "flash" && (
              <FlashView
                meta={meta}
                mode={mode}
                onModeChange={handleModeChange}
                fwState={fwState}
                fwResult={fwResult}
                onPickFirmware={handlePickFirmware}
                cards={cards}
                selectedCardId={selectedCardId}
                scanningCards={scanningCards}
                onSelectCard={setSelectedCardId}
                onRefreshCards={() => refreshCards()}
                onPickManualDir={() => {
                  handlePickGlobalManualDir();
                }}
                selectedRecipeId={selectedRecipeId}
                onSelectRecipe={setSelectedRecipeId}
                writePhase={writePhase}
                writeProgress={writeProgress}
                writeResult={writeResult}
                writeError={writeError}
                onStartWrite={handleStartWrite}
                onCancelWrite={() => ipc.cancelWrite()}
                onResetWrite={handleResetWrite}
                onCopyText={handleCopyText}
                onOpenArchiveDir={(p) =>
                  ipc
                    .openFolderPath(p)
                    .catch((e) => showToast(String(e), "error"))
                }
              />
            )}

            {activeView === "shutter" && (
              <ShutterView
                session={shutterSession}
                importing={shutterImporting}
                importProgress={shutterProgress}
                cards={cards}
                selectedCardId={selectedCardId}
                scanningCards={scanningCards}
                darkMode={darkMode}
                onSelectCard={setSelectedCardId}
                onRefreshCards={() => refreshCards()}
                onPickManualDir={() => {
                  handlePickGlobalManualDir();
                }}
                onPickMedia={async () => {
                  const p = await ipc.pickMediaFile();
                  if (p) await handleImportShutterPath(p);
                }}
                onCancelImport={() => ipc.cancelShutterImport()}
                onPreviewClip={ipc.previewShutterClip}
                onExportClip={async (params) => {
                  try {
                    const res = await ipc.exportShutterWav(params);
                    showToast(`已导出至 ${res.output_path}`, "success");
                  } catch (e) {
                    showToast(String(e), "error");
                  }
                }}
              />
            )}

            {activeView === "manuals" && (
              <ManualsView
                meta={meta}
                onOpenResource={(rel) =>
                  ipc
                    .openResourceFile(rel)
                    .catch((e) => showToast(String(e), "error"))
                }
                onOpenExternal={(url) =>
                  ipc
                    .openExternalUrl(url)
                    .catch((e) => showToast(String(e), "error"))
                }
              />
            )}

            {activeView === "about" && (
              <AboutView
                meta={meta}
                appSha256={appSha256}
                onCopyText={handleCopyText}
                onReadLicense={ipc.readLicenseText}
                onOpenExternal={(url) =>
                  ipc
                    .openExternalUrl(url)
                    .catch((e) => showToast(String(e), "error"))
                }
              />
            )}
          </div>
        </div>

        {/* Full-bleed lazy-mounted embedded tools (keep state across tab switches) */}
        <EmbeddedToolView
          toolId="slot_manager"
          title="滤镜槽管理"
          relPath={toolsById["slot_manager"]?.rel_path ?? null}
          externalUrl={null}
          active={activeView === "slot_manager"}
          darkMode={darkMode}
          selectedCard={selectedCard}
          onPickGlobalCardDir={handlePickGlobalManualDir}
          onOpenResource={(rel) =>
            ipc.openResourceFile(rel).catch((e) => showToast(String(e), "error"))
          }
          onOpenExternal={(url) =>
            ipc.openExternalUrl(url).catch((e) => showToast(String(e), "error"))
          }
        />

        <EmbeddedToolView
          toolId="lut_to_np3"
          title="LUT 转 NP3"
          relPath={toolsById["lut_to_np3"]?.rel_path ?? null}
          externalUrl={null}
          active={activeView === "lut_to_np3"}
          darkMode={darkMode}
          selectedCard={selectedCard}
          onPickGlobalCardDir={handlePickGlobalManualDir}
          onOpenResource={(rel) =>
            ipc.openResourceFile(rel).catch((e) => showToast(String(e), "error"))
          }
          onOpenExternal={(url) =>
            ipc.openExternalUrl(url).catch((e) => showToast(String(e), "error"))
          }
        />


      </main>

      <ToastContainer items={toasts} onDismiss={dismissToast} />
    </div>
  );
}
