import { useEffect, useRef, useState } from "preact/hooks";
import {
  Download,
  FileAudio,
  Film,
  FolderOpen,
  HardDrive,
  Loader2,
  Maximize2,
  Play,
  RefreshCw,
  Square,
  ZoomIn,
  ZoomOut,
} from "lucide-preact";
import {
  clampShutterSelection,
  formatBytes,
  MAX_SHUTTER_SEC,
  MIN_SHUTTER_SEC,
  zoomAroundAnchor,
} from "../lib/logic";
import type {
  CardInfo,
  ShutterImportProgress,
  ShutterImportResult,
} from "../lib/types";

interface ShutterViewProps {
  session: ShutterImportResult | null;
  importing: boolean;
  importProgress: ShutterImportProgress | null;
  cards: CardInfo[];
  selectedCardId: string | null;
  scanningCards: boolean;
  darkMode: boolean;
  onSelectCard: (id: string) => void;
  onRefreshCards: () => void;
  onPickManualDir: () => void;
  onPickMedia: () => void;
  onCancelImport: () => void;
  onPreviewClip: (
    sessionId: string,
    startSec: number,
    endSec: number,
  ) => Promise<Uint8Array>;
  onExportClip: (params: {
    sessionId: string;
    startSec: number;
    endSec: number;
    filename: string;
    cardRoot: string;
  }) => Promise<void>;
}

type DragKind = "none" | "move" | "left" | "right" | "pan";
type HoverZone = "none" | "left" | "right" | "body";

export function ShutterView({
  session,
  importing,
  importProgress,
  cards,
  selectedCardId,
  scanningCards,
  darkMode,
  onSelectCard,
  onRefreshCards,
  onPickManualDir,
  onPickMedia,
  onCancelImport,
  onPreviewClip,
  onExportClip,
}: ShutterViewProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const activeSrcRef = useRef<AudioBufferSourceNode | null>(null);

  const [selStart, setSelStart] = useState(0);
  const [selEnd, setSelEnd] = useState(1.0);
  const [zoom, setZoom] = useState(1);
  const [panOffset, setPanOffset] = useState(0);
  const [exportStem, setExportStem] = useState("shutter");
  const [playing, setPlaying] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [hoverZone, setHoverZone] = useState<HoverZone>("none");
  const [activeDrag, setActiveDrag] = useState<DragKind>("none");

  const dragRef = useRef<{
    kind: DragKind;
    startX: number;
    origStart: number;
    origEnd: number;
    origPan: number;
  }>({ kind: "none", startX: 0, origStart: 0, origEnd: 0, origPan: 0 });

  const selectedCard = cards.find((c) => c.id === selectedCardId) ?? null;

  useEffect(() => {
    if (!session) return;
    const end = Math.min(session.duration_sec, MAX_SHUTTER_SEC);
    setSelStart(0);
    setSelEnd(Math.max(Math.min(MIN_SHUTTER_SEC, session.duration_sec), end));
    setZoom(1);
    setPanOffset(0);
    setExportStem(
      (session.suggested_export_name || "shutter.wav").replace(/\.wav$/i, ""),
    );
  }, [session?.session_id]);

  useEffect(() => {
    return () => {
      try {
        activeSrcRef.current?.stop();
      } catch {
        // ignore
      }
      audioCtxRef.current?.close();
    };
  }, []);

  const totalSec = session?.duration_sec ?? 0;
  const viewSpan = totalSec > 0 ? totalSec / zoom : 1;
  const maxPan = Math.max(0, totalSec - viewSpan);
  const viewStart = panOffset * maxPan;
  const viewEnd = viewStart + viewSpan;

  const secToX = (sec: number, width: number) =>
    ((sec - viewStart) / Math.max(1e-6, viewSpan)) * width;
  const xToSec = (x: number, width: number) =>
    viewStart + (x / Math.max(1, width)) * viewSpan;

  const hitZone = (x: number, width: number): HoverZone => {
    const sx1 = secToX(selStart, width);
    const sx2 = secToX(selEnd, width);
    if (Math.abs(x - sx1) <= 10) return "left";
    if (Math.abs(x - sx2) <= 10) return "right";
    if (x > sx1 && x < sx2) return "body";
    return "none";
  };

  // High-DPI Canvas Waveform Renderer
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !session) return;

    const renderCanvas = () => {
      const rect = canvas.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      const dpr = window.devicePixelRatio || 1;
      canvas.width = Math.round(rect.width * dpr);
      canvas.height = Math.round(rect.height * dpr);

      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.scale(dpr, dpr);

      const w = rect.width;
      const h = rect.height;
      const midY = h / 2;

      ctx.fillStyle = darkMode ? "#141417" : "#F8FAFC";
      ctx.fillRect(0, 0, w, h);

      ctx.strokeStyle = darkMode ? "rgba(255,255,255,0.08)" : "rgba(0,0,0,0.08)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(0, midY);
      ctx.lineTo(w, midY);
      ctx.stroke();

      const peaks = session.peaks;
      const n = peaks.length;
      if (n > 0 && totalSec > 0) {
        const startIdx = Math.max(0, Math.floor((viewStart / totalSec) * n));
        const endIdx = Math.min(n - 1, Math.ceil((viewEnd / totalSec) * n));
        const visibleCount = Math.max(1, endIdx - startIdx + 1);
        const step = Math.max(1, Math.floor(visibleCount / w));
        const barW = Math.max(1.5, w / (visibleCount / step));

        for (let i = startIdx; i <= endIdx; i += step) {
          let peak = 0;
          for (let j = i; j < Math.min(n, i + step); j++) {
            if (peaks[j] > peak) peak = peaks[j];
          }
          const t = (i / n) * totalSec;
          const x = secToX(t, w);
          const barH = Math.max(2, peak * (h * 0.82));
          const inSel = t >= selStart && t <= selEnd;
          ctx.fillStyle = inSel
            ? "#FACC15"
            : darkMode
              ? "rgba(161,161,170,0.45)"
              : "rgba(113,113,122,0.45)";
          ctx.fillRect(x, midY - barH / 2, Math.max(1.2, barW - 0.6), barH);
        }
      }

      const sx1 = secToX(selStart, w);
      const sx2 = secToX(selEnd, w);
      const selW = Math.max(2, sx2 - sx1);

      ctx.fillStyle =
        hoverZone === "body" || activeDrag === "move"
          ? "rgba(234, 179, 8, 0.24)"
          : "rgba(234, 179, 8, 0.14)";
      ctx.fillRect(sx1, 0, selW, h);

      const leftHot = hoverZone === "left" || activeDrag === "left";
      ctx.fillStyle = leftHot ? "#FEF08A" : "#EAB308";
      ctx.fillRect(sx1 - 2, 0, 4, h);
      ctx.fillRect(sx1 - (leftHot ? 6 : 4), midY - 16, leftHot ? 12 : 8, 32);

      const rightHot = hoverZone === "right" || activeDrag === "right";
      ctx.fillStyle = rightHot ? "#FEF08A" : "#EAB308";
      ctx.fillRect(sx2 - 2, 0, 4, h);
      ctx.fillRect(sx2 - (rightHot ? 6 : 4), midY - 16, rightHot ? 12 : 8, 32);
    };

    renderCanvas();
    const ro = new ResizeObserver(renderCanvas);
    ro.observe(canvas);
    return () => ro.disconnect();
  }, [session, selStart, selEnd, zoom, panOffset, darkMode, hoverZone, activeDrag]);

  const applyAnchoredZoom = (targetZoom: number, anchorFraction: number) => {
    const next = zoomAroundAnchor(zoom, panOffset, totalSec, targetZoom, anchorFraction);
    setZoom(next.zoom);
    setPanOffset(next.pan);
  };

  const handlePointerDown = (e: PointerEvent) => {
    const canvas = canvasRef.current;
    if (!canvas || !session || totalSec <= 0) return;
    canvas.setPointerCapture(e.pointerId);
    const rect = canvas.getBoundingClientRect();
    const x = e.clientX - rect.left;

    if (e.button === 1 || e.shiftKey) {
      dragRef.current = {
        kind: "pan",
        startX: x,
        origStart: selStart,
        origEnd: selEnd,
        origPan: panOffset,
      };
      setActiveDrag("pan");
      return;
    }

    const z = hitZone(x, rect.width);
    if (z === "left" || z === "right") {
      dragRef.current = {
        kind: z,
        startX: x,
        origStart: selStart,
        origEnd: selEnd,
        origPan: panOffset,
      };
      setActiveDrag(z);
    } else if (z === "body") {
      dragRef.current = {
        kind: "move",
        startX: x,
        origStart: selStart,
        origEnd: selEnd,
        origPan: panOffset,
      };
      setActiveDrag("move");
    } else {
      const clickedSec = xToSec(x, rect.width);
      const dur = Math.min(
        MAX_SHUTTER_SEC,
        Math.max(MIN_SHUTTER_SEC, selEnd - selStart),
      );
      const clamped = clampShutterSelection(
        clickedSec - dur / 2,
        clickedSec + dur / 2,
        totalSec,
        "move",
      );
      setSelStart(clamped.start);
      setSelEnd(clamped.end);
      dragRef.current = {
        kind: "move",
        startX: x,
        origStart: clamped.start,
        origEnd: clamped.end,
        origPan: panOffset,
      };
      setActiveDrag("move");
    }
  };

  const handlePointerMove = (e: PointerEvent) => {
    const canvas = canvasRef.current;
    if (!canvas || totalSec <= 0) return;
    const rect = canvas.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const drag = dragRef.current;

    if (drag.kind === "none") {
      const z = hitZone(x, rect.width);
      if (z !== hoverZone) setHoverZone(z);
      return;
    }

    const dx = x - drag.startX;
    const dSec = (dx / Math.max(1, rect.width)) * viewSpan;

    if (drag.kind === "pan") {
      if (maxPan > 0) {
        const deltaPan = -dSec / maxPan;
        setPanOffset(Math.max(0, Math.min(1, drag.origPan + deltaPan)));
      }
      return;
    }

    if (drag.kind === "move") {
      const clamped = clampShutterSelection(
        drag.origStart + dSec,
        drag.origEnd + dSec,
        totalSec,
        "move",
      );
      setSelStart(clamped.start);
      setSelEnd(clamped.end);
    } else if (drag.kind === "left") {
      const clamped = clampShutterSelection(
        drag.origStart + dSec,
        drag.origEnd,
        totalSec,
        "start",
      );
      setSelStart(clamped.start);
      setSelEnd(clamped.end);
    } else if (drag.kind === "right") {
      const clamped = clampShutterSelection(
        drag.origStart,
        drag.origEnd + dSec,
        totalSec,
        "end",
      );
      setSelStart(clamped.start);
      setSelEnd(clamped.end);
    }
  };

  const handlePointerUp = (e: PointerEvent) => {
    dragRef.current.kind = "none";
    setActiveDrag("none");
    const canvas = canvasRef.current;
    if (canvas && totalSec > 0) {
      const rect = canvas.getBoundingClientRect();
      setHoverZone(hitZone(e.clientX - rect.left, rect.width));
    }
  };

  const handlePointerLeave = () => {
    if (dragRef.current.kind === "none") {
      setHoverZone("none");
    }
  };

  const handleWheel = (e: WheelEvent) => {
    const canvas = canvasRef.current;
    if (!canvas || !session || totalSec <= 0) return;
    e.preventDefault();
    if (e.shiftKey) {
      if (maxPan > 0) {
        const step = (e.deltaY / 500) * (viewSpan / maxPan);
        setPanOffset((p) => Math.max(0, Math.min(1, p + step)));
      }
      return;
    }
    const rect = canvas.getBoundingClientRect();
    const anchorFraction = Math.max(
      0,
      Math.min(1, (e.clientX - rect.left) / Math.max(1, rect.width)),
    );
    const factor = e.deltaY < 0 ? 1.25 : 0.8;
    applyAnchoredZoom(zoom * factor, anchorFraction);
  };

  const handleTogglePlay = async () => {
    if (!session) return;
    if (playing) {
      try {
        activeSrcRef.current?.stop();
      } catch {
        // ignore
      }
      activeSrcRef.current = null;
      setPlaying(false);
      return;
    }

    try {
      setPlaying(true);
      const wavBytes = await onPreviewClip(session.session_id, selStart, selEnd);
      const ctx = audioCtxRef.current ?? new AudioContext();
      audioCtxRef.current = ctx;
      if (ctx.state === "suspended") {
        await ctx.resume();
      }
      const copy = new Uint8Array(wavBytes).buffer;
      const audioBuf = await ctx.decodeAudioData(copy);
      const src = ctx.createBufferSource();
      src.buffer = audioBuf;
      src.connect(ctx.destination);
      src.onended = () => {
        activeSrcRef.current = null;
        setPlaying(false);
      };
      activeSrcRef.current = src;
      src.start();
    } catch {
      setPlaying(false);
    }
  };

  const cleanedName =
    (exportStem.trim() || "shutter").replace(/\.wav$/i, "") + ".wav";

  const handleExport = async () => {
    if (!session || exporting || !selectedCard) return;
    setExporting(true);
    try {
      await onExportClip({
        sessionId: session.session_id,
        startSec: selStart,
        endSec: selEnd,
        filename: cleanedName,
        cardRoot: selectedCard.path,
      });
    } finally {
      setExporting(false);
    }
  };

  const cursorClass =
    activeDrag === "move" || activeDrag === "pan"
      ? "cursor-hand-grab"
      : activeDrag === "left" ||
          activeDrag === "right" ||
          hoverZone === "left" ||
          hoverZone === "right"
        ? "cursor-trim"
        : hoverZone === "body"
          ? "cursor-hand-open"
          : "cursor-seek";

  const selDur = Math.max(0, selEnd - selStart);
  const sep = selectedCard?.path.endsWith("\\") || selectedCard?.path.endsWith("/")
    ? ""
    : "\\";

  return (
    <div class="space-y-4">
      <header class="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div class="min-w-0">
          <h1 class="text-[22px] font-bold tracking-tight">快门声工作台</h1>
          <p class="text-[13px] text-zinc-500 dark:text-zinc-400 mt-0.5">
            截取最长 1.50 秒片段，自动转为 48 kHz / 16-bit 立体声 WAV（2 ms 淡入淡出 · -0.3 dBFS）
          </p>
        </div>
        <button
          type="button"
          onClick={onPickMedia}
          disabled={importing}
          class="whitespace-nowrap shrink-0 text-[12.5px] font-medium px-4 py-2 rounded-xl border border-zinc-200 dark:border-zinc-700 bg-white dark:bg-[#1E1E22] hover:bg-zinc-50 dark:hover:bg-zinc-800 transition-colors inline-flex items-center gap-2 self-start sm:self-auto"
        >
          <Film class="w-4 h-4 text-amber-500 shrink-0" />
          <span>导入音频 / 视频</span>
        </button>
      </header>

      {/* Card 1: Waveform Trim & Preview */}
      <section class="relative rounded-2xl bg-white dark:bg-[#1E1E22] border border-zinc-200/80 dark:border-zinc-800 p-4 sm:p-5 shadow-sm space-y-3.5 overflow-hidden">
        {importing && (
          <div class="absolute inset-0 z-20 bg-white/85 dark:bg-[#141416]/85 backdrop-blur-sm flex flex-col items-center justify-center p-6 text-center space-y-3">
            <Loader2 class="w-7 h-7 text-amber-500 animate-spin-slow" />
            <div class="text-[14px] font-semibold">
              {importProgress?.message ?? "正在后台调用 FFmpeg 解码音轨…"}
            </div>
            <div class="w-56 h-1.5 rounded-full bg-zinc-200 dark:bg-zinc-800 overflow-hidden">
              <div
                class="h-full bg-amber-400 transition-all duration-150"
                style={{ width: `${Math.round(importProgress?.percent ?? 10)}%` }}
              />
            </div>
            <button
              type="button"
              onClick={onCancelImport}
              class="text-[12px] px-3.5 py-1.5 rounded-xl border border-zinc-300 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800 transition-colors"
            >
              取消导入
            </button>
          </div>
        )}

        {!session ? (
          <div
            onClick={onPickMedia}
            class="rounded-xl border-2 border-dashed border-zinc-300 dark:border-zinc-700 hover:border-amber-400 p-10 text-center cursor-pointer transition-colors space-y-2"
          >
            <FileAudio class="w-8 h-8 mx-auto text-amber-500" />
            <div class="text-[14px] font-semibold">
              拖入音频或视频文件，或点击此处选择
            </div>
            <p class="text-[12px] text-zinc-500 dark:text-zinc-400">
              支持 WAV / MP3 / FLAC / M4A / MP4 / MOV / MKV 等格式，内置精简 FFmpeg 离线解码
            </p>
          </div>
        ) : (
          <>
            <div class="flex items-center justify-between gap-3 flex-wrap">
              <div class="flex items-center gap-2.5 min-w-0">
                <div class="w-8 h-8 rounded-lg bg-amber-400/15 text-amber-600 dark:text-amber-400 flex items-center justify-center shrink-0">
                  <FileAudio class="w-4 h-4" />
                </div>
                <div class="min-w-0">
                  <div class="text-[13.5px] font-semibold truncate">
                    {session.file_name}
                  </div>
                  <div class="text-[11.5px] font-mono text-zinc-500 dark:text-zinc-400">
                    总时长 {totalSec.toFixed(2)}s · 选区 {selStart.toFixed(2)}s –{" "}
                    {selEnd.toFixed(2)}s（
                    <span class="text-amber-600 dark:text-amber-400 font-semibold">
                      {selDur.toFixed(2)}s
                    </span>{" "}
                    / 1.50s）
                  </div>
                </div>
              </div>

              <div class="flex items-center gap-1 shrink-0">
                <button
                  type="button"
                  title="缩小（以当前视图中心为锚点）"
                  onClick={() => applyAnchoredZoom(zoom / 1.4, 0.5)}
                  class="p-1.5 rounded-lg border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800"
                >
                  <ZoomOut class="w-3.5 h-3.5" />
                </button>
                <span class="text-[11.5px] font-mono w-12 text-center text-zinc-500">
                  {zoom.toFixed(1)}x
                </span>
                <button
                  type="button"
                  title="放大（以当前视图中心为锚点）"
                  onClick={() => applyAnchoredZoom(zoom * 1.4, 0.5)}
                  class="p-1.5 rounded-lg border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800"
                >
                  <ZoomIn class="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  title="自适应全长"
                  onClick={() => {
                    setZoom(1);
                    setPanOffset(0);
                  }}
                  class="p-1.5 rounded-lg border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800"
                >
                  <Maximize2 class="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            <div class="relative h-44 rounded-xl overflow-hidden border border-zinc-200 dark:border-zinc-800">
              <canvas
                ref={canvasRef}
                onPointerDown={handlePointerDown}
                onPointerMove={handlePointerMove}
                onPointerUp={handlePointerUp}
                onPointerLeave={handlePointerLeave}
                onWheel={handleWheel}
                class={`w-full h-full block ${cursorClass}`}
              />
            </div>

            <div class="flex items-center gap-2.5 flex-wrap pt-0.5">
              <button
                type="button"
                onClick={handleTogglePlay}
                class="whitespace-nowrap px-4 py-2 rounded-xl bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-950 hover:opacity-90 text-[12.5px] font-semibold inline-flex items-center gap-1.5 transition-opacity"
              >
                {playing ? (
                  <>
                    <Square class="w-3.5 h-3.5" /> 停止试听
                  </>
                ) : (
                  <>
                    <Play class="w-3.5 h-3.5" /> 试听选区
                  </>
                )}
              </button>
              <div class="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-zinc-100 dark:bg-zinc-800/80 text-[11.5px] font-mono text-zinc-600 dark:text-zinc-300">
                <span>起 <strong>{selStart.toFixed(2)}s</strong></span>
                <span class="text-zinc-400">·</span>
                <span>止 <strong>{selEnd.toFixed(2)}s</strong></span>
                <span class="text-zinc-400">·</span>
                <span class="text-amber-600 dark:text-amber-400">
                  时长 <strong>{selDur.toFixed(2)}s</strong>
                </span>
              </div>
            </div>
          </>
        )}
      </section>

      {/* Card 2: Unified Export Panel (Globally synced target + pixel-aligned input & CTA) */}
      <section class="rounded-2xl bg-white dark:bg-[#1E1E22] border border-zinc-200/80 dark:border-zinc-800 p-4 sm:p-5 shadow-sm space-y-4">
        <div class="space-y-2.5">
          <div class="flex items-center justify-between gap-2 flex-wrap">
            <div class="flex items-center gap-2 flex-wrap">
              <HardDrive class="w-4 h-4 text-amber-500 shrink-0" />
              <h2 class="text-[14px] font-semibold">目标存储卡 / 导出目录</h2>
              <span class="text-[11px] px-2 py-0.5 rounded-full bg-zinc-100 dark:bg-zinc-800 text-zinc-500 dark:text-zinc-400">
                与固件写卡、滤镜槽管理全局同步
              </span>
            </div>
            <div class="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                disabled={scanningCards}
                onClick={onRefreshCards}
                class="whitespace-nowrap text-[12px] px-2.5 py-1.5 rounded-xl border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-50 dark:hover:bg-zinc-800 transition-colors inline-flex items-center gap-1.5 disabled:opacity-50"
              >
                <RefreshCw class={`w-3.5 h-3.5 ${scanningCards ? "animate-spin-slow" : ""}`} />
                刷新
              </button>
              <button
                type="button"
                onClick={onPickManualDir}
                class="whitespace-nowrap text-[12px] px-2.5 py-1.5 rounded-xl border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-50 dark:hover:bg-zinc-800 transition-colors inline-flex items-center gap-1.5"
              >
                <FolderOpen class="w-3.5 h-3.5" />
                手动选目录
              </button>
            </div>
          </div>

          {cards.length === 0 ? (
            <div class="rounded-xl border-2 border-dashed border-zinc-200 dark:border-zinc-800 px-4 py-4 text-[12.5px] text-zinc-500 dark:text-zinc-400">
              未检测到存储卡。插入读卡器后点击「刷新」，或点击「手动选目录」指定任意导出文件夹。
            </div>
          ) : (
            <div class="grid sm:grid-cols-2 gap-2.5">
              {cards.map((c) => {
                const active = c.id === selectedCardId;
                return (
                  <button
                    key={c.id}
                    type="button"
                    onClick={() => onSelectCard(c.id)}
                    class={`text-left rounded-xl px-3.5 py-2.5 border transition-all ${
                      active
                        ? "border-amber-400 bg-amber-400/5 shadow-[0_0_0_1px_rgba(234,179,8,0.22)]"
                        : "border-zinc-200 dark:border-zinc-800 hover:border-zinc-300 dark:hover:border-zinc-700 opacity-80 hover:opacity-100"
                    }`}
                  >
                    <div class="text-[13px] font-semibold truncate">{c.label}</div>
                    <div class="text-[11.5px] font-mono text-zinc-500 dark:text-zinc-400 mt-0.5">
                      {c.fs_type} · 剩余 {formatBytes(c.free_bytes)}
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <div class="pt-3.5 border-t border-zinc-200/70 dark:border-zinc-800 space-y-2">
          <label
            for="shutter-filename-input"
            class="block text-[12px] font-medium text-zinc-600 dark:text-zinc-300"
          >
            输出文件名
          </label>

          <div class="flex flex-col sm:flex-row items-stretch gap-3">
            <div class="flex-1 min-w-0 h-10 flex items-center rounded-xl bg-zinc-100 dark:bg-zinc-800/90 border border-zinc-200 dark:border-zinc-700 focus-within:ring-2 focus-within:ring-amber-400/60 overflow-hidden">
              <input
                id="shutter-filename-input"
                type="text"
                value={exportStem}
                onInput={(e) =>
                  setExportStem((e.target as HTMLInputElement).value)
                }
                placeholder="输入快门声名称"
                class="flex-1 min-w-0 h-full bg-transparent px-3.5 text-[13px] font-mono focus:outline-none"
              />
              <span class="h-full px-3 flex items-center text-[12px] font-mono text-zinc-400 border-l border-zinc-200 dark:border-zinc-700 bg-zinc-200/50 dark:bg-zinc-900/50 shrink-0">
                .wav
              </span>
            </div>

            <button
              type="button"
              disabled={!session || exporting || !selectedCard}
              onClick={handleExport}
              class="h-10 whitespace-nowrap shrink-0 px-6 rounded-xl bg-amber-400 text-zinc-950 text-[13px] font-semibold hover:bg-amber-300 disabled:opacity-40 disabled:cursor-not-allowed transition-colors inline-flex items-center justify-center gap-2 shadow-sm"
            >
              <Download class="w-4 h-4" />
              <span>{exporting ? "正在导出…" : "导出 WAV"}</span>
            </button>
          </div>

          <div class="text-[11.5px] font-mono text-zinc-400 truncate">
            {selectedCard
              ? `导出位置：${selectedCard.path}${sep}CUSTOM_SOUND\\${cleanedName}`
              : "请先在上方点击「刷新」检测存储卡，或点击「手动选目录」选择导出位置"}
          </div>
        </div>
      </section>
    </div>
  );
}
