# GUI Surface Color Tokens Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the hard-coded light and dark background colors of the Windows GUI with four CSS color tokens, so that a later skin can change every surface by overriding the tokens.

**Architecture:** `src/app.css` defines four RGB-triplet variables under `:root` and `.dark`. `tailwind.config.cjs` exposes them as the `surface` color group with `<alpha-value>`, so an opacity modifier such as `/70` keeps working. The TSX files use `bg-surface-*` classes instead of the `bg-white dark:bg-[#...]` class pairs.

**Tech Stack:** Tailwind CSS 3.4 (`darkMode: "class"`), Preact, bun test, vite.

**Spec:** This document. The change is small, so the Design section is the full spec.

## Global Constraints

- Change only files under `z8-modfusion-gui/` and this plan. Do not touch Rust, Python, firmware, `release-manifest.json`, or `rules/`.
- The look stays identical in both themes. Each old color value moves to `src/app.css` unchanged.
- Do not extract the zinc gray classes, the amber accent classes, `text-white`, `bg-black/50`, `bg-white dark:bg-zinc-900`, or `bg-[#151614]`.
- Do not change `src-tauri/tauri.conf.json`. Its window `backgroundColor` is a native value and stays a literal.
- Commit messages are in English.
- Do not run the release scripts. This change does not touch firmware.

## Design

### Tokens

Each value is a space-separated RGB triplet. Tailwind 3 needs the triplet form for the `<alpha-value>` placeholder, and the opacity modifiers (`/70`, `/85`, `/95`) depend on it.

| Token | Light | Dark | Replaces |
|---|---|---|---|
| `--surface-root` | `245 246 248` (`#F5F6F8`) | `20 20 22` (`#141416`) | `bg-[#F5F6F8] dark:bg-[#141416]` |
| `--surface-panel` | `255 255 255` | `30 30 34` (`#1E1E22`) | `bg-white dark:bg-[#1E1E22]` |
| `--surface-modal` | `255 255 255` | `32 32 36` (`#202024`) | `bg-white dark:bg-[#202024]` |
| `--surface-rail` | `255 255 255` | `27 27 31` (`#1B1B1F`) | `bg-white/95 dark:bg-[#1B1B1F]/95` |

### Class sites

| New class | Old classes | Files |
|---|---|---|
| `bg-surface-root` | `bg-[#F5F6F8] dark:bg-[#141416]` | `index.html` (body), `src/App.tsx`, `src/views/EmbeddedToolView.tsx` |
| `bg-surface-root/85` | `bg-white/85 dark:bg-[#141416]/85` | `src/views/ShutterView.tsx` |
| `bg-surface-panel` | `bg-white dark:bg-[#1E1E22]` | `src/App.tsx`, `src/components/CardPicker.tsx`, `src/views/AboutView.tsx`, `src/views/FlashView.tsx` (6 sites), `src/views/ManualsView.tsx` (3 sites), `src/views/ShutterView.tsx` (3 sites) |
| `bg-surface-panel/70` | `bg-white/70 dark:bg-[#1E1E22]/70` | `src/views/FlashView.tsx` |
| `bg-surface-modal` | `bg-white dark:bg-[#202024]` | `src/components/OldBinsModal.tsx`, `src/views/AboutView.tsx` |
| `bg-surface-rail/95` | `bg-white/95 dark:bg-[#1B1B1F]/95` | `src/components/NavRail.tsx`, `src/views/EmbeddedToolView.tsx` |

A class pair collapses into one class. The `dark:` variant goes away because the variable changes with the `.dark` class on `<html>`.

### Root element

`src/app.css` gets a rule `html { background-color: rgb(var(--surface-root)); }`. `src/App.tsx` stops writing a hex literal to `document.documentElement.style.backgroundColor` and clears that inline style instead, so the stylesheet controls the root color. The inline script in `index.html` keeps its two literals as the fallback before the stylesheet loads. A test pins those literals to the token values.

## Impact Analysis

- Scope: 12 files under `z8-modfusion-gui/` (10 source files, `index.html`, `tailwind.config.cjs`) and one new test file. No Rust, Python, firmware, manifest, or card asset changes.
- Build and release: `dist/` is gitignored. The Windows build (`scripts/build_gui_exe.ps1`, Tauri `beforeBuildCommand` = `bun run build`) regenerates it. The change reaches users only after a Windows-side rebuild. No version bump is needed because the look does not change.
- Automated tests: `bun test` and `bun run build` (`tsc --noEmit` + vite) cover the change. The pytest suite does not cover the frontend.
- Visual check: the agent cannot run the exe on WSL. A browser preview (`bun run dev`) shows only the boot error card, because the Tauri `invoke` calls fail outside Tauri. The user checks the pages on Windows with `bun run tauri dev`.
- Risk: Tailwind silently ignores an unknown class name. A typo such as `bg-surface-raile` removes the background and neither tsc nor vite reports it. The test in Task 2 catches it.
- Out of scope and unchanged: 123 `dark:*-zinc-*` gray classes, 110 amber accent classes, the unused `nikon-*` palette in the Tailwind config, `DARK_THEME_CSS` in `src/lib/iframeBridge.ts` (it styles the embedded tool pages), `text-white` on colored buttons, and `bg-black/50` modal backdrops. A future skin can change surfaces only. A skin that also changes text, border, or accent colors needs a second extraction for zinc and amber.
- Known gap for the future skin: the selected segment in `src/views/FlashView.tsx` (two buttons "完整刷写" and the models-only mode) uses `bg-white dark:bg-zinc-900`. Its light side stays white under a tinted skin.
- Documentation: no document describes the GUI colors. `DEVELOPMENT.md` and `README.md` need no change. After this change, `src/app.css` is the single location of the surface color values.

## Review Focus

- An opacity modifier is lost in the migration (`/95`, `/70`, `/85` dropped). Expected: the rail stays translucent over the scrolling page. The test pins each modifier to its token. The final build check greps the generated rules.
- A token name is misspelled in a class. Expected: the surface still has a background. The test rejects unknown `bg-surface-*` names.
- The inline style on `<html>` overrides the stylesheet after a theme toggle. Expected: the root color follows the theme and a future skin. The test rejects a hex literal in `style.backgroundColor` inside `src/`.
- The pre-stylesheet fallback in `index.html` drifts from the token value. Expected: no flash of the wrong color at start. The test compares the two literals to `--surface-root`.
- A future skin block (`.new-year`, `.dark.new-year`) is added with the wrong selector order. Expected: the dark skin wins over `.dark`. Not tested here. The test finds the `.dark` block by an exact line match, so a later `.dark.new-year {` block does not break it.

---

### Task 1: Define the tokens

**Files:**
- Modify: `z8-modfusion-gui/tailwind.config.cjs`
- Modify: `z8-modfusion-gui/src/app.css`
- Create: `z8-modfusion-gui/src/lib/theme.test.ts`

**Interfaces:**
- Produces: Tailwind color group `surface` with keys `root`, `panel`, `modal`, `rail`. Each value is `rgb(var(--surface-<key>) / <alpha-value>)`. CSS variables `--surface-root`, `--surface-panel`, `--surface-modal`, `--surface-rail` under `:root` and `.dark`.

- [ ] **Step 1: Write the failing test** in `z8-modfusion-gui/src/lib/theme.test.ts`

```ts
import { describe, expect, test } from "bun:test";

const TOKENS = ["root", "panel", "modal", "rail"] as const;
const GUI_DIR = import.meta.dir + "/..";

const readText = (rel: string) => Bun.file(`${GUI_DIR}/${rel}`).text();

function toHex(r: string, g: string, b: string): string {
  return "#" + [r, g, b].map((v) => Number(v).toString(16).padStart(2, "0")).join("").toUpperCase();
}

/** Return the declarations of one exact-selector block, as name -> hex. */
async function tokenBlock(selector: string): Promise<Record<string, string>> {
  const css = await readText("src/app.css");
  const match = css.match(new RegExp(`^${selector.replace(".", "\\.")} \\{([^}]*)\\}`, "m"));
  expect(match, `${selector} block in src/app.css`).not.toBeNull();
  const out: Record<string, string> = {};
  for (const m of match![1]!.matchAll(/--surface-(\w+):\s*(\d+) (\d+) (\d+);\s*\/\* (#[0-9A-Fa-f]{6}) \*\//g)) {
    expect(toHex(m[2]!, m[3]!, m[4]!), `comment of --surface-${m[1]}`).toBe(m[5]!.toUpperCase());
    out[m[1]!] = m[5]!.toUpperCase();
  }
  return out;
}

async function sourceFiles(): Promise<Array<[string, string]>> {
  const files = ["index.html", ...new Bun.Glob("src/**/*.{ts,tsx}").scanSync(GUI_DIR).map((p) => p.slice(GUI_DIR.length + 1))];
  return Promise.all(files.map(async (f) => [f, await readText(f)] as [string, string]));
}

describe("surface color tokens", () => {
  test("app.css defines the four tokens in :root and .dark with a matching comment", async () => {
    for (const selector of [":root", ".dark"]) {
      const tokens = await tokenBlock(selector);
      expect(Object.keys(tokens).sort()).toEqual([...TOKENS].sort());
    }
  });

  test("the index.html fallback literals equal the root token", async () => {
    const [light, dark] = [(await tokenBlock(":root")).root, (await tokenBlock(".dark")).root];
    const html = await readText("index.html");
    const m = html.match(
      /classList\.add\("dark"\);[\s\S]*?backgroundColor = "(#[0-9A-Fa-f]{6})"[\s\S]*?classList\.remove\("dark"\);[\s\S]*?backgroundColor = "(#[0-9A-Fa-f]{6})"/,
    );
    expect(m, "fallback literals in index.html").not.toBeNull();
    expect(m![1]!.toUpperCase()).toBe(dark);
    expect(m![2]!.toUpperCase()).toBe(light);
  });

  test("html takes its background from the root token", async () => {
    const css = await readText("src/app.css");
    expect(css).toMatch(/^html \{\s*background-color: rgb\(var\(--surface-root\)\);\s*\}/m);
  });

  test("tailwind exposes the tokens with an alpha placeholder", async () => {
    const config = await readText("tailwind.config.cjs");
    for (const name of TOKENS) {
      expect(config).toContain(`${name}: "rgb(var(--surface-${name}) / <alpha-value>)"`);
    }
  });
});
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd z8-modfusion-gui && bun test src/lib/theme.test.ts`
Expected: FAIL. The first test reports that the `:root` block is not in `src/app.css`.

- [ ] **Step 3: Add the token blocks and the html rule to `z8-modfusion-gui/src/app.css`**

Insert the blocks after the `@tailwind` lines. Keep the comments exactly in the form the test reads.

```css
/* Surface colors. Light theme here, dark theme under .dark. A skin overrides these four. */
:root {
  --surface-root: 245 246 248; /* #F5F6F8 */
  --surface-panel: 255 255 255; /* #FFFFFF */
  --surface-modal: 255 255 255; /* #FFFFFF */
  --surface-rail: 255 255 255; /* #FFFFFF */
}

.dark {
  --surface-root: 20 20 22; /* #141416 */
  --surface-panel: 30 30 34; /* #1E1E22 */
  --surface-modal: 32 32 36; /* #202024 */
  --surface-rail: 27 27 31; /* #1B1B1F */
}

html {
  background-color: rgb(var(--surface-root));
}
```

- [ ] **Step 4: Add the `surface` color group to `z8-modfusion-gui/tailwind.config.cjs`**

Inside `theme.extend.colors`, before `nikon`:

```js
        surface: {
          root: "rgb(var(--surface-root) / <alpha-value>)",
          panel: "rgb(var(--surface-panel) / <alpha-value>)",
          modal: "rgb(var(--surface-modal) / <alpha-value>)",
          rail: "rgb(var(--surface-rail) / <alpha-value>)",
        },
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `cd z8-modfusion-gui && bun test`
Expected: PASS. 10 tests pass (6 in `logic.test.ts`, 4 in `theme.test.ts`).

- [ ] **Step 6: Commit**

```bash
git add z8-modfusion-gui/src/app.css z8-modfusion-gui/tailwind.config.cjs z8-modfusion-gui/src/lib/theme.test.ts
git commit -m "refactor(gui): define surface color tokens for the light and dark themes"
```

### Task 2: Migrate the class sites

**Files:**
- Modify: `z8-modfusion-gui/index.html`
- Modify: `z8-modfusion-gui/src/App.tsx`
- Modify: `z8-modfusion-gui/src/components/NavRail.tsx`
- Modify: `z8-modfusion-gui/src/components/CardPicker.tsx`
- Modify: `z8-modfusion-gui/src/components/OldBinsModal.tsx`
- Modify: `z8-modfusion-gui/src/views/AboutView.tsx`
- Modify: `z8-modfusion-gui/src/views/EmbeddedToolView.tsx`
- Modify: `z8-modfusion-gui/src/views/FlashView.tsx`
- Modify: `z8-modfusion-gui/src/views/ManualsView.tsx`
- Modify: `z8-modfusion-gui/src/views/ShutterView.tsx`
- Test: `z8-modfusion-gui/src/lib/theme.test.ts`

**Interfaces:**
- Consumes: the `surface` color group and the CSS variables from Task 1.

- [ ] **Step 1: Add the failing migration tests** to the `describe("surface color tokens", ...)` block in `z8-modfusion-gui/src/lib/theme.test.ts`

```ts
  test("no hard-coded surface hex class remains", async () => {
    for (const [file, text] of await sourceFiles()) {
      for (const m of text.matchAll(/(?:dark:)?bg-\[#([0-9A-Fa-f]{3,8})\]/g)) {
        expect(m[1], `${file}: ${m[0]}`).toBe("151614");
      }
    }
  });

  test("every bg-surface class uses a known token and the original opacity", async () => {
    const allowed: Record<string, Set<string>> = {
      root: new Set(["", "/85"]),
      panel: new Set(["", "/70"]),
      modal: new Set([""]),
      rail: new Set(["/95"]),
    };
    for (const [file, text] of await sourceFiles()) {
      for (const m of text.matchAll(/bg-surface-([a-z]+)(\/\d+)?(?![\w-])/g)) {
        expect(allowed[m[1]!], `${file}: ${m[0]}`).toBeDefined();
        expect(allowed[m[1]!]!.has(m[2] ?? ""), `${file}: ${m[0]}`).toBe(true);
      }
    }
  });

  test("no component writes a hex color to the root element", async () => {
    for (const [file, text] of await sourceFiles()) {
      if (file === "index.html") continue;
      expect(text.includes('style.backgroundColor = "#'), file).toBe(false);
    }
  });
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd z8-modfusion-gui && bun test src/lib/theme.test.ts`
Expected: FAIL. "no hard-coded surface hex class remains" reports `dark:bg-[#1E1E22]` and the other old classes.

- [ ] **Step 3: Replace the class pairs** with the new classes from the table in the Design section. Replace both classes of each pair with one class. Keep every other class in the attribute unchanged. The sites are:

1. `index.html`, `<body>`: `bg-[#F5F6F8] ... dark:bg-[#141416]` to `bg-surface-root`. Do not change the inline script.
1. `src/App.tsx`, error card (`max-w-md rounded-2xl`): `bg-white dark:bg-[#1E1E22]` to `bg-surface-panel`.
1. `src/App.tsx`, loading div (`h-full w-full flex items-center`): `bg-[#F5F6F8] dark:bg-[#141416]` to `bg-surface-root`.
1. `src/App.tsx`, theme effect: delete the two lines `root.style.backgroundColor = "#141416";` and `root.style.backgroundColor = "#F5F6F8";`. Add one line after the `if` / `else`: `root.style.backgroundColor = "";`. Keep the comment above the effect and the `localStorage` line.
1. `src/components/NavRail.tsx`, `<aside>`: `bg-white/95 dark:bg-[#1B1B1F]/95` to `bg-surface-rail/95`.
1. `src/components/CardPicker.tsx`, `<section>`: `bg-white dark:bg-[#1E1E22]` to `bg-surface-panel`.
1. `src/components/OldBinsModal.tsx`, dialog div: `bg-white dark:bg-[#202024]` to `bg-surface-modal`.
1. `src/views/AboutView.tsx`, two `<section>` cards: `bg-white dark:bg-[#1E1E22]` to `bg-surface-panel`. The license dialog div: `bg-white dark:bg-[#202024]` to `bg-surface-modal`.
1. `src/views/EmbeddedToolView.tsx`, header div (`h-11`): `bg-white/95 dark:bg-[#1B1B1F]/95` to `bg-surface-rail/95`. The tool surface div (`flex-1 min-h-0`): `bg-[#F5F6F8] dark:bg-[#141416]` to `bg-surface-root`. Leave `bg-[#151614]` on the external iframe.
1. `src/views/FlashView.tsx`, the dashed placeholder (`models_only` step): `bg-white/70 dark:bg-[#1E1E22]/70` to `bg-surface-panel/70`. Six `<section>` and button cards: `bg-white dark:bg-[#1E1E22]` to `bg-surface-panel`. Leave `bg-white dark:bg-zinc-900` on the two mode buttons.
1. `src/views/ManualsView.tsx`, three cards: `bg-white dark:bg-[#1E1E22]` to `bg-surface-panel`.
1. `src/views/ShutterView.tsx`, three cards: `bg-white dark:bg-[#1E1E22]` to `bg-surface-panel`. The import overlay (`absolute inset-0 z-20`): `bg-white/85 dark:bg-[#141416]/85` to `bg-surface-root/85`.

- [ ] **Step 4: Run the tests and the type check**

Run: `cd z8-modfusion-gui && bun test && bunx tsc --noEmit`
Expected: PASS. 13 tests pass. tsc prints nothing.

- [ ] **Step 5: Build to a temporary directory and check the generated rules**

Run: `cd z8-modfusion-gui && bunx vite build --outDir /tmp/opencode/z8gui-dist-tokens --emptyOutDir && grep -o -E '\.bg-surface-[a-z]+(\\/[0-9]+)?\{[^}]*\}|html\{background-color:rgb\(var\(--surface-root\)\)\}' /tmp/opencode/z8gui-dist-tokens/assets/index-*.css`
Expected output has one rule per line below, each with the variable and the opacity of its class. The minifier writes `0.7` as `.7`:

```
.bg-surface-modal{background-color:rgb(var(--surface-modal))}
.bg-surface-panel{background-color:rgb(var(--surface-panel))}
.bg-surface-panel\/70{background-color:rgb(var(--surface-panel)/.7)}
.bg-surface-rail\/95{background-color:rgb(var(--surface-rail)/.95)}
.bg-surface-root{background-color:rgb(var(--surface-root))}
.bg-surface-root\/85{background-color:rgb(var(--surface-root)/.85)}
html{background-color:rgb(var(--surface-root))}
```

- [ ] **Step 6: Commit**

```bash
git add z8-modfusion-gui/index.html z8-modfusion-gui/src z8-modfusion-gui/src/lib/theme.test.ts
git commit -m "refactor(gui): use the surface tokens for the light and dark backgrounds"
```

### Final verification (user, Windows side)

The agent cannot run the exe. Ask the user to run this on Windows in `z8-modfusion-gui/`:

```powershell
bun run tauri dev
```

The window shows the first theme from the saved setting. Then check both themes with the toggle at the bottom of the navigation rail:

1. Flash page: the step cards, the dashed placeholder in models-only mode, the mode buttons.
1. Shutter sound page: the three cards and the import overlay (start an import).
1. Embedded tool pages: the header bar and the page background.
1. Manuals page, About page, the license dialog, the old-bin confirmation dialog.
1. Toggle the theme while a page is open. The root color changes at once and the body fades over 200 ms, as before.