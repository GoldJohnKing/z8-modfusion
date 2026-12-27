/**
 * Injects dark-theme synchronization and (for Nikon Slot Manager) a native Tauri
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
  --line: #2E2E34 !important;
  --orange: #EAB308 !important;
  --orange-soft: rgba(234, 179, 8, 0.16) !important;
  --green: #34D399 !important;
  --green-soft: rgba(16, 185, 129, 0.15) !important;
  --err: #F87171 !important;
  --err-soft: rgba(239, 68, 68, 0.16) !important;
}
html.z8-dark body {
  background: #141416 !important;
  color: #F4F4F5 !important;
}
html.z8-dark .mark {
  background: #FACC15 !important;
  color: #09090B !important;
}
html.z8-dark .mark span {
  color: #713F12 !important;
}
html.z8-dark .brand .ver {
  background: rgba(16, 185, 129, 0.15) !important;
  border-color: rgba(52, 211, 153, 0.35) !important;
  color: #34D399 !important;
}
html.z8-dark input,
html.z8-dark select,
html.z8-dark textarea,
html.z8-dark .lang-select-wrap {
  background-color: #18181B !important;
  color: #F4F4F5 !important;
  border-color: #32323A !important;
}
html.z8-dark .btn,
html.z8-dark button.ghost,
html.z8-dark .chip,
html.z8-dark .pill,
html.z8-dark .card,
html.z8-dark .panel,
html.z8-dark .modal,
html.z8-dark .dialog,
html.z8-dark .slot-card,
html.z8-dark .drop,
html.z8-dark .box {
  background-color: #1E1E22 !important;
  border-color: #2E2E34 !important;
  color: #F4F4F5 !important;
}
html.z8-dark .btn.primary,
html.z8-dark button.primary {
  background-color: #FACC15 !important;
  border-color: #FACC15 !important;
  color: #09090B !important;
}
html.z8-dark .btn.primary:hover,
html.z8-dark button.primary:hover {
  background-color: #FDE047 !important;
}
html.z8-dark .slot-card:hover,
html.z8-dark .btn:hover:not(.primary):not(:disabled) {
  background-color: #27272D !important;
  border-color: #3F3F48 !important;
}
html.z8-dark ::-webkit-scrollbar { width: 7px; height: 7px; }
html.z8-dark ::-webkit-scrollbar-track { background: transparent; }
html.z8-dark ::-webkit-scrollbar-thumb { background: rgba(161, 161, 170, 0.28); border-radius: 9999px; }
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
