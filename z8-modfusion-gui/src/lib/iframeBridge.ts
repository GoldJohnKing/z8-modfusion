/**
 * Injects comprehensive dark-theme synchronization and (for Nikon Slot Manager) a native Tauri
 * FileSystemDirectoryHandle bridge into offline HTML tools loaded via srcDoc.
 * Never mutates upstream submodule files on disk.
 */

const DARK_THEME_CSS = `
html.z8-dark {
  color-scheme: dark !important;
  --paper: #141416 !important;
  --white: #1E1E22 !important;
  --ink: #F4F4F5 !important;
  --muted: #A1A1AA !important;
  --line: #32323A !important;
  --orange: #FACC15 !important;
  --orange-soft: rgba(250, 204, 21, 0.16) !important;
  --green: #34D399 !important;
  --green-soft: rgba(16, 185, 129, 0.15) !important;
  --err: #F87171 !important;
  --err-soft: rgba(239, 68, 68, 0.16) !important;
}
html.z8-dark body {
  background: #141416 !important;
  color: #F4F4F5 !important;
}

/* Header & Brand Marks */
html.z8-dark header {
  background: #141416 !important;
  border-bottom-color: #2E2E36 !important;
}
html.z8-dark .mark {
  background: #FACC15 !important;
  color: #09090B !important;
}
html.z8-dark .mark span {
  color: #713F12 !important;
}
html.z8-dark .brand .ver {
  background: rgba(16, 185, 129, 0.16) !important;
  border-color: rgba(52, 211, 153, 0.38) !important;
  color: #6EE7B7 !important;
}

/* Form Controls, Selects, Inputs */
html.z8-dark input:not([type="checkbox"]):not([type="radio"]):not([type="range"]),
html.z8-dark select,
html.z8-dark textarea,
html.z8-dark .field input:not([type="range"]):not([type="checkbox"]),
html.z8-dark .field select,
html.z8-dark .mini-select,
html.z8-dark .lang-select-wrap,
html.z8-dark .photo-meta-mode select,
html.z8-dark .lib-filter-row select,
html.z8-dark .lib-filter-row input,
html.z8-dark .modal select,
html.z8-dark .modal input,
html.z8-dark .rename-input {
  background-color: #18181C !important;
  color: #F4F4F5 !important;
  border-color: #363640 !important;
}
html.z8-dark .lang-select-wrap:hover {
  background-color: #25252C !important;
  border-color: #4B4B57 !important;
}
html.z8-dark select option {
  background-color: #1E1E22 !important;
  color: #F4F4F5 !important;
}
html.z8-dark select option:disabled {
  color: #63636E !important;
}
html.z8-dark .export-fields input.invalid {
  border-color: #F87171 !important;
  background-color: rgba(239, 68, 68, 0.14) !important;
  color: #FECACA !important;
}

/* Panels, Cards, Modals, Lists */
html.z8-dark .panel,
html.z8-dark .modal,
html.z8-dark .lib-list {
  background-color: #1E1E22 !important;
  border-color: #32323A !important;
  color: #F4F4F5 !important;
}
html.z8-dark .modal-backdrop {
  background: rgba(0, 0, 0, 0.65) !important;
}
html.z8-dark .panel-foot {
  border-top-color: #2E2E36 !important;
}

/* Buttons & Interactive Controls */
html.z8-dark .btn,
html.z8-dark .image-button,
html.z8-dark .overlay-export {
  background-color: #25252C !important;
  border-color: #383842 !important;
  color: #F4F4F5 !important;
}
html.z8-dark .btn:hover:not(:disabled),
html.z8-dark .image-button:hover:not(:disabled),
html.z8-dark .overlay-export:hover:not(:disabled) {
  background-color: #303039 !important;
  border-color: #4E4E5A !important;
  color: #FFFFFF !important;
}
html.z8-dark .btn.primary,
html.z8-dark .btn.accent,
html.z8-dark button.primary,
html.z8-dark .primary {
  background-color: #FACC15 !important;
  border-color: #FACC15 !important;
  color: #09090B !important;
}
html.z8-dark .btn.primary *,
html.z8-dark .btn.accent *,
html.z8-dark button.primary *,
html.z8-dark .primary * {
  color: #09090B !important;
}
html.z8-dark .btn.primary svg,
html.z8-dark .btn.accent svg,
html.z8-dark button.primary svg,
html.z8-dark .primary svg,
html.z8-dark .ic-btn.fill:hover svg,
html.z8-dark .lib-put:hover svg {
  color: #09090B !important;
  stroke: #09090B !important;
}
html.z8-dark .btn.primary:hover:not(:disabled),
html.z8-dark .btn.accent:hover:not(:disabled),
html.z8-dark button.primary:hover:not(:disabled),
html.z8-dark .primary:hover:not(:disabled) {
  background-color: #FDE047 !important;
  border-color: #FDE047 !important;
  color: #09090B !important;
}
html.z8-dark .btn.is-busy::before {
  border-color: rgba(9, 9, 11, 0.25) !important;
  border-top-color: #09090B !important;
}
html.z8-dark .btn.danger {
  background-color: rgba(239, 68, 68, 0.16) !important;
  border-color: rgba(248, 113, 113, 0.42) !important;
  color: #FCA5A5 !important;
}
html.z8-dark .btn.danger:hover:not(:disabled) {
  background-color: rgba(239, 68, 68, 0.28) !important;
  color: #FECACA !important;
}

/* Segmented Tabs, Chips, Badges */
html.z8-dark .seg-tabs {
  background-color: #18181C !important;
  border-color: #32323A !important;
}
html.z8-dark .seg-btn {
  color: #A1A1AA !important;
  background-color: transparent !important;
}
html.z8-dark .seg-btn:hover:not(.active) {
  color: #F4F4F5 !important;
  background-color: #25252C !important;
}
html.z8-dark .seg-btn.active {
  background-color: #FACC15 !important;
  color: #09090B !important;
  font-weight: 600 !important;
}
html.z8-dark .chip {
  background-color: #232329 !important;
  border-color: #363640 !important;
  color: #A1A1AA !important;
}
html.z8-dark .chip:hover:not(.active) {
  background-color: #2E2E36 !important;
  color: #F4F4F5 !important;
}
html.z8-dark .chip.active {
  background-color: #FACC15 !important;
  border-color: #FACC15 !important;
  color: #09090B !important;
  font-weight: 600 !important;
}
html.z8-dark .usage-badge,
html.z8-dark .manual-badge,
html.z8-dark .overlay-badge {
  background-color: #25252C !important;
  border-color: #363640 !important;
  color: #D4D4D8 !important;
}
html.z8-dark .manual-badge.edited,
html.z8-dark .overlay-badge.active {
  background-color: rgba(250, 204, 21, 0.18) !important;
  color: #FDE047 !important;
}
html.z8-dark .tag {
  color: #6EE7B7 !important;
  border-color: rgba(52, 211, 153, 0.35) !important;
  background-color: rgba(16, 185, 129, 0.12) !important;
}

/* Slot Manager: Card Pills, Slot Cards, Library Items, Drop Zone */
html.z8-dark .card-pill {
  background-color: #232329 !important;
  border-color: #363640 !important;
  color: #A1A1AA !important;
}
html.z8-dark .card-pill.rw {
  background-color: rgba(16, 185, 129, 0.16) !important;
  border-color: rgba(52, 211, 153, 0.42) !important;
  color: #6EE7B7 !important;
}
html.z8-dark .card-pill.ro {
  background-color: rgba(245, 158, 11, 0.16) !important;
  border-color: rgba(245, 158, 11, 0.42) !important;
  color: #FCD34D !important;
}
html.z8-dark .slot-card {
  --card-bg: #1E1E22 !important;
  background-color: #1E1E22 !important;
  border-color: #32323A !important;
  color: #F4F4F5 !important;
}
html.z8-dark .slot-card:hover {
  border-color: #52525B !important;
}
html.z8-dark .slot-card.occupied {
  --card-bg: #1B2420 !important;
  background-color: #1B2420 !important;
  border-color: rgba(52, 211, 153, 0.38) !important;
}
html.z8-dark .slot-card.empty {
  --card-bg: #19191D !important;
  background-color: #19191D !important;
  border-color: #34343D !important;
}
html.z8-dark .slot-card.focused {
  --card-bg: #262216 !important;
  background-color: #262216 !important;
  border-color: #FACC15 !important;
  box-shadow: 0 0 0 1px #FACC15 !important;
}
html.z8-dark .slot-card.drag-over {
  --card-bg: #2D291C !important;
  background-color: #2D291C !important;
  border-color: #FACC15 !important;
}
html.z8-dark .slot-card.active-cam {
  border-color: #34D399 !important;
  box-shadow: 0 0 0 1px #34D399 !important;
}
html.z8-dark .slot-card.locked {
  background: repeating-linear-gradient(-45deg, #18181C, #18181C 4px, #212127 4px, #212127 8px) !important;
  border-color: #2C2C34 !important;
  color: #71717A !important;
}
html.z8-dark .sc-name {
  color: #F4F4F5 !important;
}
html.z8-dark .sc-dash {
  color: #63636E !important;
}
html.z8-dark .ic-btn {
  color: #D4D4D8 !important;
}
html.z8-dark .ic-btn:hover {
  background-color: #32323B !important;
  color: #FFFFFF !important;
}
html.z8-dark .ic-btn.fill,
html.z8-dark .lib-put {
  background-color: rgba(250, 204, 21, 0.15) !important;
  border-color: rgba(250, 204, 21, 0.42) !important;
  color: #FDE047 !important;
}
html.z8-dark .ic-btn.fill:hover,
html.z8-dark .lib-put:hover {
  background-color: #FACC15 !important;
  border-color: #FACC15 !important;
  color: #09090B !important;
}
html.z8-dark .lib-item {
  border-bottom-color: #2A2A32 !important;
  color: #F4F4F5 !important;
}
html.z8-dark .lib-item:hover {
  background-color: #27272F !important;
}
html.z8-dark .lib-title {
  color: #F4F4F5 !important;
}
html.z8-dark .drop-btn,
html.z8-dark .drop,
html.z8-dark .overlay-pick {
  background-color: #1A1A1F !important;
  border-color: #3B3B46 !important;
  color: #E4E4E7 !important;
}
html.z8-dark .drop.drag,
html.z8-dark .overlay-pick:hover,
html.z8-dark .overlay-box.drag .overlay-pick {
  background-color: rgba(250, 204, 21, 0.14) !important;
  border-color: #FACC15 !important;
  color: #FDE047 !important;
}
html.z8-dark .progress-track {
  background-color: #27272F !important;
  border-color: #32323A !important;
}
html.z8-dark .status-inline.busy::before {
  border-color: rgba(250, 204, 21, 0.28) !important;
  border-top-color: #FACC15 !important;
}

/* LUT-to-NP3: Preset Info, Overlay Box, Photo Meta Bars, Alerts, Code Hints */
html.z8-dark .step > span {
  color: #FACC15 !important;
  border-color: rgba(250, 204, 21, 0.45) !important;
  background-color: rgba(250, 204, 21, 0.1) !important;
}
html.z8-dark .preset-desc {
  background-color: rgba(16, 185, 129, 0.12) !important;
  border-color: rgba(52, 211, 153, 0.3) !important;
  color: #A7F3D0 !important;
}
html.z8-dark .check-field,
html.z8-dark .overlay-box {
  background-color: #1A1A1F !important;
  border-color: #32323A !important;
  color: #E4E4E7 !important;
}
html.z8-dark .overlay-body {
  border-top-color: #2E2E36 !important;
}
html.z8-dark .photo-meta-bar.ok {
  background-color: rgba(16, 185, 129, 0.14) !important;
  border-color: rgba(52, 211, 153, 0.35) !important;
  color: #A7F3D0 !important;
}
html.z8-dark .photo-meta-bar.info {
  background-color: #23232A !important;
  border-color: #363640 !important;
  color: #D4D4D8 !important;
}
html.z8-dark .photo-meta-bar.info .photo-meta-dot {
  background-color: #A1A1AA !important;
}
html.z8-dark .photo-meta-bar.warn,
html.z8-dark .warnings,
html.z8-dark .name-alert,
html.z8-dark .name-alert.info {
  background-color: rgba(245, 158, 11, 0.14) !important;
  border-color: rgba(245, 158, 11, 0.38) !important;
  color: #FDE68A !important;
}
html.z8-dark .name-suggest-btn,
html.z8-dark .reset-btn {
  background-color: rgba(250, 204, 21, 0.15) !important;
  border-color: rgba(250, 204, 21, 0.45) !important;
  color: #FDE047 !important;
}
html.z8-dark .name-suggest-btn:hover,
html.z8-dark .reset-btn:hover {
  background-color: #FACC15 !important;
  color: #09090B !important;
}
html.z8-dark .export-hint code {
  background-color: #27272F !important;
  color: #FDE047 !important;
}
html.z8-dark .canvas-wrap {
  background-color: #101012 !important;
}
html.z8-dark .fit-overlay {
  background-color: rgba(20, 20, 22, 0.85) !important;
  color: #F4F4F5 !important;
}
html.z8-dark .lut-links a {
  color: #6EE7B7 !important;
  border-bottom-color: rgba(110, 231, 183, 0.4) !important;
}
html.z8-dark #status.error,
html.z8-dark .overlay-status.error {
  color: #FCA5A5 !important;
}
html.z8-dark ::-webkit-scrollbar { width: 7px; height: 7px; }
html.z8-dark ::-webkit-scrollbar-track { background: transparent; }
html.z8-dark ::-webkit-scrollbar-thumb { background: rgba(161, 161, 170, 0.3); border-radius: 9999px; }
`;

function buildBridgeScript(initialDark: boolean, enableFsBridge: boolean): string {
  const fsBridgeCode = enableFsBridge
    ? `
  var rpcSeq = 1;
  var pending = new Map();
  var pendingAutoPath = null;

  function rpc(method, payload) {
    return new Promise(function (resolve, reject) {
      var id = rpcSeq++;
      pending.set(id, { resolve: resolve, reject: reject });
      window.parent.postMessage({ source: "z8-slot-bridge", id: id, method: method, payload: payload }, "*");
    });
  }

  function makeFileHandle(cardRoot, relPath, name) {
    return {
      kind: "file",
      name: name,
      getFile: async function () {
        var arr = await rpc("readFile", { cardRoot: cardRoot, relPath: relPath });
        var u8 = new Uint8Array(arr);
        return {
          name: name,
          size: u8.byteLength,
          arrayBuffer: async function () { return u8.buffer; }
        };
      },
      createWritable: async function () {
        var chunks = [];
        return {
          write: async function (data) {
            if (data instanceof Uint8Array) chunks.push(data);
            else if (data instanceof ArrayBuffer) chunks.push(new Uint8Array(data));
            else if (typeof data === "string") chunks.push(new TextEncoder().encode(data));
            else if (data && data.buffer) chunks.push(new Uint8Array(data.buffer, data.byteOffset || 0, data.byteLength || data.buffer.byteLength));
          },
          close: async function () {
            var total = chunks.reduce(function (s, c) { return s + c.byteLength; }, 0);
            var merged = new Uint8Array(total);
            var off = 0;
            for (var i = 0; i < chunks.length; i++) { merged.set(chunks[i], off); off += chunks[i].byteLength; }
            await rpc("writeFile", { cardRoot: cardRoot, relPath: relPath, data: Array.from(merged) });
          }
        };
      }
    };
  }

  function makeDirHandle(cardRoot, subRel, name) {
    var join = function (child) { return subRel ? subRel + "/" + child : child; };
    return {
      kind: "directory",
      name: name,
      queryPermission: async function () { return "granted"; },
      requestPermission: async function () { return "granted"; },
      values: async function* () {
        var items = await rpc("listDir", { cardRoot: cardRoot, subRel: subRel });
        for (var i = 0; i < items.length; i++) {
          var it = items[i];
          if (it.kind === "directory") yield makeDirHandle(cardRoot, join(it.name), it.name);
          else yield makeFileHandle(cardRoot, join(it.name), it.name);
        }
      },
      getDirectoryHandle: async function (childName, opts) {
        var rel = join(childName);
        if (opts && opts.create) await rpc("ensureDir", { cardRoot: cardRoot, subRel: rel });
        return makeDirHandle(cardRoot, rel, childName);
      },
      getFileHandle: async function (childName) {
        return makeFileHandle(cardRoot, join(childName), childName);
      },
      removeEntry: async function (childName) {
        await rpc("deleteFile", { cardRoot: cardRoot, relPath: join(childName) });
      }
    };
  }

  try {
    Object.defineProperty(window, "isSecureContext", { value: true, configurable: true });
  } catch (e) {}

  window.showDirectoryPicker = async function () {
    var chosen = pendingAutoPath;
    pendingAutoPath = null;
    if (!chosen) {
      chosen = await rpc("pickCardDir", {});
    }
    if (!chosen) {
      var err = new Error("User cancelled");
      err.name = "AbortError";
      throw err;
    }
    var trimmed = chosen.replace(/[\\/]+$/, "");
    var leaf = trimmed.split(/[\\/]/).pop() || trimmed;
    return makeDirHandle(chosen, "", leaf);
  };

  window.addEventListener("message", function (ev) {
    var msg = ev.data;
    if (!msg) return;
    if (msg.source === "z8-slot-bridge-resp" && pending.has(msg.id)) {
      var h = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) h.reject(new Error(msg.error));
      else h.resolve(msg.result);
      return;
    }
    if (msg.type === "z8-sync-card" && msg.path) {
      pendingAutoPath = msg.path;
      var btn = document.getElementById("btnOpenCard");
      if (btn) btn.click();
    }
  });

  window.addEventListener("load", function () {
    window.parent.postMessage({ source: "z8-slot-bridge-ready" }, "*");
  });
`
    : "";

  return `
<style id="z8-dark-override">${DARK_THEME_CSS}</style>
<script>
(function () {
  if (${initialDark ? "true" : "false"}) {
    document.documentElement.classList.add("z8-dark");
  }
  window.addEventListener("message", function (ev) {
    if (ev.data && ev.data.type === "z8-theme") {
      document.documentElement.classList.toggle("z8-dark", !!ev.data.dark);
    }
  });
  ${fsBridgeCode}
})();
</script>
`;
}

export function injectOfflineToolEnhancements(
  rawHtml: string,
  options: { darkMode: boolean; enableFsBridge: boolean },
): string {
  const injection = buildBridgeScript(options.darkMode, options.enableFsBridge);
  const headClose = rawHtml.indexOf("</head>");
  if (headClose >= 0) {
    return rawHtml.slice(0, headClose) + injection + rawHtml.slice(headClose);
  }
  return injection + rawHtml;
}
