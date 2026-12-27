import { useEffect, useRef, useState } from "preact/hooks";
import {
  Download,
  FileAudio,
  Film,
  Loader2,
  Maximize2,
  Play,
  Square,
  ZoomIn,
  ZoomOut,
} from "lucide-preact";
import {
  clampShutterSelection,
  MAX_SHUTTER_SEC,
  MIN_SHUTTER_SEC,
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
  selectedCard: CardInfo | null;
  darkMode: boolean;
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
    targetMode: "card" | "app";
    cardRoot: string | null;
  }) => Promise<void>;
}

type DragKind = "none" | "move" | "left" | "right" | "pan";

export function ShutterView({
  session,
  importing,
  importProgress,
  selectedCard,
  darkMode,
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
  const [exportName, setExportName] = useState("shutter.wav");
  const [exportTarget, setExportTarget] = useState<"card" | "app">(
    selectedCard ? "card" : "app",
  );
  const [playing, setPlaying] = useState(false);
  const [exporting, setExporting] = useState(false);

  const dragRef = useRef<{
    kind: DragKind;
    startX: number;
    origStart: number;
    origEnd: number;
    origPan: number;
  }>({ kind: "none", startX: 0, origStart: 0, origEnd: 0, origPan: 0 });

  // Reset selection whenever a new media file is imported
  useEffect(() => {
    if (!session) return;
    const end = Math.min(session.duration_sec, MAX_SHUTTER_SEC);
    setSelStart(0);
    setSelEnd(Math.max(Math.min(MIN_SHUTTER_SEC, session.duration_sec), end));
    setZoom(1);
    setPanOffset(0);
    setExportName(session.suggested_export_name || "shutter.wav");
  }, [session?.session_id]);

  // Stop playback on unmount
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

      // Center baseline
      ctx.strokeStyle = darkMode ? "rgba(255,255,255,0.08)" : "rgba(0,0,0,0.08)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(0, midY);
      ctx.lineTo(w, midY);
      ctx.stroke();

      // Waveform bars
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

      // Selection highlight & handles
      const sx1 = secToX(selStart, w);
      const sx2 = secToX(selEnd, w);
      const selW = Math.max(2, sx2 - sx1);

      ctx.fillStyle = "rgba(234, 179, 8, 0.16)";
      ctx.fillRect(sx1, 0, selW, h);

      ctx.fillStyle = "#EAB308";
      ctx.fillRect(sx1 - 2, 0, 4, h);
      ctx.fillRect(sx2 - 2, 0, 4, h);

      // Handle pills
      ctx.fillStyle = "#FACC15";
      ctx.fillRect(sx1 - 4, midY - 14, 8, 28);
      ctx.fillRect(sx2 - 4, midY - 14, 8, 28);
    };

    renderCanvas();
    const ro = new ResizeObserver(renderCanvas);
    ro.observe(canvas);
    return () => ro.disconnect();
  }, [session, selStart, selEnd, zoom, panOffset, darkMode]);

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
      return;
    }

    const sx1 = secToX(selStart, rect.width);
    const sx2 = secToX(selEnd, rect.width);
    let kind: DragKind = "none";

    if (Math.abs(x - sx1) <= 10) {
      kind = "left";
    } else if (Math.abs(x - sx2) <= 10) {
      kind = "right";
    } else if (x > sx1 && x < sx2) {
      kind = "move";
    } else {
      // Click outside selection: center current duration around click
      const clickedSec = xToSec(x, rect.width);
      const dur = Math.min(MAX_SHUTTER_SEC, Math.max(MIN_SHUTTER_SEC, selEnd - selStart));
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
      return;
    }

    dragRef.current = {
      kind,
      startX: x,
      origStart: selStart,
      origEnd: selEnd,
      origPan: panOffset,
    };
  };

  const handlePointerMove = (e: PointerEvent) => {
    const drag = dragRef.current;
    const canvas = canvasRef.current;
    if (drag.kind === "none" || !canvas || totalSec <= 0) return;
    const rect = canvas.getBoundingClientRect();
    const x = e.clientX - rect.left;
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

  const handlePointerUp = () => {
    dragRef.current.kind = "none";
  };

  const handleWheel = (e: WheelEvent) => {
    if (!session || totalSec <= 0) return;
    e.preventDefault();
    if (e.shiftKey) {
      if (maxPan > 0) {
        const step = (e.deltaY / 500) * (viewSpan / maxPan);
        setPanOffset((p) => Math.max(0, Math.min(1, p + step)));
      }
      return;
    }
    const factor = e.deltaY < 0 ? 1.25 : 0.8;
    setZoom((z) => Math.max(1, Math.min(20, Number((z * factor).toFixed(2)))));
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

  const handleExport = async () => {
    if (!session || exporting) return;
    setExporting(true);
    try {
      await onExportClip({
        sessionId: session.session_id,
        startSec: selStart,
        endSec: selEnd,
        filename: exportName,
        targetMode: exportTarget,
        cardRoot: selectedCard?.path ?? null,
      });
    } finally {
      setExporting(false);
    }
  };

  const selDur = Math.max(0, selEnd - selStart);

  return (
    <div class="space-y-4">
      <header class="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 class="text-[22px] font-bold tracking-tight">快门声工作台</h1>
          <p class="text-[13px] text-zinc-500 dark:text-zinc-400 mt-0.5">
            拖入音频或视频提取音轨，截取最长 1.50 秒 · 自动 48 kHz / 16-bit 立体声 WAV、2 ms 淡入淡出与 -0.3 dBFS 归一化
          </p>
        </div>
        <button
          type="button"
          onClick={onPickMedia}
          disabled={importing}
          class="text-[12.5px] px-3.5 py-2 rounded-xl border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800 transition-colors inline-flex items-center gap-1.5 self-start sm:self-auto"
        >
          <Film class="w-4 h-4" />
          导入音频 / 视频
        </button>
      </header>

      <section class="relative rounded-2xl bg-white dark:bg-[#1E1E22] border border-zinc-200/80 dark:border-zinc-800 p-4 sm:p-5 shadow-sm space-y-4 overflow-hidden">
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
                  <div class="text-[13px] font-semibold truncate">
                    {session.file_name}
                  </div>
                  <div class="text-[11.5px] font-mono text-zinc-500 dark:text-zinc-400">
                    总时长 {totalSec.toFixed(2)}s · 选区 {selStart.toFixed(2)}s –{" "}
                    {selEnd.toFixed(2)}s（
                    <span class="text-amber-600 dark:text-amber-400 font-semibold">
                      {selDur.toFixed(2)}s
                    </span>{" "}
                    / 1.50s 上限）
                  </div>
                </div>
              </div>

              <div class="flex items-center gap-1">
                <button
                  type="button"
                  title="缩小"
                  onClick={() => setZoom((z) => Math.max(1, Number((z / 1.4).toFixed(2))))}
                  class="p-1.5 rounded-lg border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800"
                >
                  <ZoomOut class="w-3.5 h-3.5" />
                </button>
                <span class="text-[11.5px] font-mono w-12 text-center text-zinc-500">
                  {zoom.toFixed(1)}x
                </span>
                <button
                  type="button"
                  title="放大"
                  onClick={() => setZoom((z) => Math.min(20, Number((z * 1.4).toFixed(2))))}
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
                onWheel={handleWheel}
                class="w-full h-full block cursor-ew-resize"
              />
            </div>

            <p class="text-[11.5px] text-zinc-400">
              操作提示：拖动高亮选区平移 · 拖动左右手柄调时长（0.15s–1.50s） · 滚轮缩放 · Shift + 滚轮或中键平移
            </p>

            <div class="flex items-center justify-between gap-3 flex-wrap pt-1 border-t border-zinc-200/70 dark:border-zinc-800">
              <button
                type="button"
                onClick={handleTogglePlay}
                class="px-4 py-2 rounded-xl border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-50 dark:hover:bg-zinc-800 text-[12.5px] font-medium inline-flex items-center gap-1.5 transition-colors"
              >
                {playing ? (
                  <>
                    <Square class="w-3.5 h-3.5 text-amber-500" /> 停止试听
                  </>
                ) : (
                  <>
                    <Play class="w-3.5 h-3.5 text-amber-500" /> 试听选区
                  </>
                )}
              </button>

              <div class="flex items-center gap-2 flex-wrap">
                <input
                  type="text"
                  value={exportName}
                  onInput={(e) =>
                    setExportName((e.target as HTMLInputElement).value)
                  }
                  placeholder="输出文件名.wav"
                  class="w-40 rounded-xl bg-zinc-100 dark:bg-zinc-800 border border-zinc-200 dark:border-zinc-700 px-3 py-2 text-[12.5px] font-mono focus:outline-none focus:ring-1 focus:ring-amber-400"
                />
                <select
                  value={exportTarget}
                  onChange={(e) =>
                    setExportTarget(
                      (e.target as HTMLSelectElement).value as "card" | "app",
                    )
                  }
                  class="rounded-xl bg-zinc-100 dark:bg-zinc-800 border border-zinc-200 dark:border-zinc-700 px-3 py-2 text-[12.5px] focus:outline-none"
                >
                  <option value="card">
                    直接导出到卡 CUSTOM_SOUND
                    {selectedCard ? ` (${selectedCard.volume_name})` : " (未选卡)"}
                  </option>
                  <option value="app">导出到程序目录 CUSTOM_SOUND</option>
                </select>
                <button
                  type="button"
                  disabled={exporting || (exportTarget === "card" && !selectedCard)}
                  onClick={handleExport}
                  class="px-4 py-2 rounded-xl bg-amber-400 text-zinc-950 text-[12.5px] font-semibold hover:bg-amber-300 disabled:opacity-40 transition-colors inline-flex items-center gap-1.5"
                >
                  <Download class="w-3.5 h-3.5" />
                  {exporting ? "正在导出…" : "导出 WAV"}
                </button>
              </div>
            </div>
          </>
        )}
      </section>
    </div>
  );
}
