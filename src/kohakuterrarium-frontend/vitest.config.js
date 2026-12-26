import { defineConfig } from "vitest/config"
import vue from "@vitejs/plugin-vue"
import AutoImport from "unplugin-auto-import/vite"
import { fileURLToPath, URL } from "node:url"

import { texts } from "./scripts/vite-texts.mjs"

// Minimal vitest config — shares a subset of vite's plugins so .vue
// files and pinia/vue auto-imports work in tests.
export default defineConfig({
  plugins: [
    vue(),
    texts({ whole: true }),
    AutoImport({
      imports: ["vue", "pinia"],
      dts: false,
    }),
  ],
  resolve: {
    alias: [
      // Element Plus in one file: its 1,250 files take half a second in every test file.
      {
        find: /^element-plus$/,
        replacement: fileURLToPath(
          new URL("./node_modules/element-plus/dist/index.full.mjs", import.meta.url),
        ),
      },
      {
        find: /^@kohakuterrarium\/ui-sdk$/,
        replacement: fileURLToPath(new URL("./src/ext/sdk/mock.js", import.meta.url)),
      },
      {
        find: /^monaco-editor$/,
        replacement: fileURLToPath(
          new URL("./node_modules/monaco-editor/esm/vs/editor/editor.main.js", import.meta.url),
        ),
      },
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
  test: {
    environment: "jsdom",
    // A worker takes up to 3 GB of memory.
    maxWorkers: 4,
    environmentOptions: {
      jsdom: {
        // Don't try to fetch <img> / <link> assets; they have no
        // bundler context in tests so any reference to /foo.png throws
        // a URL parse error.
        resources: "usable",
        url: "http://localhost/",
      },
    },
    globals: false,
    setupFiles: ["./vitest.setup.js"],
    include: ["src/**/*.test.js", "src/**/*.test.ts"],
    // jsdom is flagged unstable for form elements — suppress the noise.
    silent: false,
  },
})
