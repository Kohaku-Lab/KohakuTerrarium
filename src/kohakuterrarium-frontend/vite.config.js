import { defineConfig } from "vite"
import vue from "@vitejs/plugin-vue"
import AutoImport from "unplugin-auto-import/vite"
import Components from "unplugin-vue-components/vite"
import { ElementPlusResolver } from "unplugin-vue-components/resolvers"
import UnoCSS from "unocss/vite"
import { readFileSync } from "node:fs"
import { fileURLToPath, URL } from "node:url"

import { pageScreen } from "./scripts/postcss-page-screen.mjs"
import { chineseFont } from "./scripts/vite-chinese-font.mjs"
import { controlsOfPage } from "./scripts/vite-controls.mjs"
import { elementParts } from "./scripts/vite-element-parts.mjs"
import { elementSelectors } from "./scripts/vite-element-selectors.mjs"
import extSharedPlugin from "./scripts/vite-ext-shared.mjs"
import { firstShell } from "./scripts/vite-first-shell.mjs"
import { laterIcons } from "./scripts/vite-later-icons.mjs"
import { oneElk } from "./scripts/vite-one-elk.mjs"
import { sheetOrder } from "./scripts/vite-sheet-order.mjs"
import { startupGuard } from "./scripts/vite-startup-guard.mjs"
import { texts, textsChunk } from "./scripts/vite-texts.mjs"
import { licenses } from "./scripts/vite-licenses.mjs"
import { FIRST_SCREEN, viewChunks } from "./scripts/vite-view-chunks.mjs"
import { vditor } from "./scripts/vite-vditor.mjs"

// Backend the dev server proxies to; set KT_API_TARGET when the API runs on another port.
const apiTarget = process.env.KT_API_TARGET || "http://127.0.0.1:8001"

// The template compiler for UI extensions stays in its own lazy chunk.
const notCompiler = (id) => !id.includes("vue/dist/vue.esm-bundler")

// highlight.js with its common languages; the other languages load on demand.
const commonLanguages = readFileSync(
  fileURLToPath(new URL("./node_modules/highlight.js/lib/common.js", import.meta.url)),
  "utf8",
)
function isCommonHighlight(id) {
  const file = /highlight\.js\/(?:lib|es)\/(.*)\.js/.exec(id.replaceAll("\\", "/"))?.[1]
  if (!file || file === "index") return false
  return !file.startsWith("languages/") || commonLanguages.includes(`'./${file}'`)
}

// What is needed before the editor stays out of its chunk: its worker and its words.
const isEditor = (id) =>
  id.includes("monaco-editor") && !/\?worker|esm[\\/]nls\.messages\./.test(id)

// A module goes to the first matching group by priority, together with what it imports.
// Vite's dynamic-import helper and what the texts of all languages use come first: whichever
// chunk held them would load on every page.
const isShared = (id) => /vite\/preload-helper|\/i18n\/counted\.js/.test(id.replaceAll("\\", "/"))
const views = viewChunks()
const CHUNK_GROUPS = [
  { name: "preload-helper", test: isShared, priority: 22 },
  { name: textsChunk, debugName: "texts", priority: 21 },
  {
    name: "vue-vendor",
    test: (id) => notCompiler(id) && /node_modules\/(vue|pinia)/.test(id),
    priority: 10,
  },
  { name: "highlight", test: isCommonHighlight, priority: 5 },
  { name: "vue-flow", test: /vue-flow/, priority: 5 },
  { name: "monaco-editor", test: isEditor, priority: 5 },
  ...views.groups,
]

// Browsers keep a built file for good under its name. Hashes of 10 characters set these
// names apart from those of 8, which may be kept with a type no page can use.
const FILE_NAMES = {
  entryFileNames: "assets/[name]-[hash:10].js",
  chunkFileNames: "assets/[name]-[hash:10].js",
  assetFileNames: "assets/[name]-[hash:10][extname]",
}

export default defineConfig({
  css: { postcss: { plugins: [pageScreen()] } },
  plugins: [
    vue(),
    UnoCSS(),
    AutoImport({
      imports: ["vue", "pinia", "vue-router"],
      resolvers: [ElementPlusResolver()],
    }),
    Components({
      dirs: [],
      resolvers: [ElementPlusResolver()],
    }),
    chineseFont(),
    controlsOfPage(),
    elementSelectors(),
    elementParts(),
    oneElk(),
    extSharedPlugin(),
    licenses(),
    vditor(),
    texts({ first: FIRST_SCREEN }),
    views.plugin,
    sheetOrder(),
    firstShell(),
    startupGuard(),
    laterIcons(),
  ],
  resolve: {
    alias: [
      {
        find: /^@kohakuterrarium\/chat-ui$/,
        replacement: fileURLToPath(new URL("./src/public/chat/index.js", import.meta.url)),
      },
      {
        find: /^@popperjs\/core$/,
        replacement: fileURLToPath(new URL("./src/design/menu/popperZoom.js", import.meta.url)),
      },
      { find: "@", replacement: fileURLToPath(new URL("./src", import.meta.url)) },
    ],
  },
  server: {
    // The names of the controls and the looks come from the Python package beside this folder.
    fs: { allow: [".", "../kohakuterrarium/studio/manage/point", "../kohakuterrarium/looks"] },
    host: "127.0.0.1",
    port: 5173,
    proxy: {
      "/api": {
        target: apiTarget,
        changeOrigin: true,
      },
      "/ws/": {
        target: apiTarget,
        ws: true,
        changeOrigin: true,
      },
    },
  },
  worker: { rollupOptions: { output: FILE_NAMES } },
  build: {
    outDir: "../kohakuterrarium/web_dist",
    emptyOutDir: true,
    // How much a page loads at its start is measured by scripts/check-startup-assets.mjs.
    chunkSizeWarningLimit: 5000,
    rollupOptions: {
      // Imports that wait only to break a circle, and a report of times, are no news of a build.
      checks: { ineffectiveDynamicImport: false, bundlerTimings: false },
      output: {
        ...FILE_NAMES,
        codeSplitting: { groups: CHUNK_GROUPS },
      },
    },
  },
})
