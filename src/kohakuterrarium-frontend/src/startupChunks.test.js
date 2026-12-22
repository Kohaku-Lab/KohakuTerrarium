import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { brotliDecompressSync } from "node:zlib"

import { describe, expect, it } from "vitest"

import {
  foreignAssets,
  lazyAtStartup,
  startupAssets,
  utilitiesLast,
} from "../scripts/check-startup-assets.mjs"
import { compressAssets } from "../scripts/compress-assets.mjs"
import { viewStages } from "../scripts/vite-view-chunks.mjs"

/** Module info from `{id: [static imports, dynamic imports]}`; the first id is the entry. */
function graph(modules) {
  const ids = Object.keys(modules)
  const info = (id) => ({
    isEntry: id === ids[0],
    importedIds: modules[id][0],
    dynamicImporters: ids.filter((other) => modules[other][1]?.includes(id)),
  })
  return viewStages(ids, info)
}

const ATTACH = "C:\\app\\src\\components\\shell\\tabs\\AttachTab.vue"

describe("chunks by when they are needed", () => {
  const stage = graph({
    "/app/src/main.js": [
      ["/app/src/shell.js"],
      [ATTACH, "/app/src/Settings.vue", "/app/src/Stats.vue"],
    ],
    "/app/src/shell.js": [[], []],
    [ATTACH]: [["/app/src/shell.js", "/app/src/markdown.js"], []],
    "/app/src/markdown.js": [["/app/node_modules/katex.js"], []],
    "/app/node_modules/katex.js": [[], []],
    "/app/src/Settings.vue": [["/app/src/table.js", "/app/node_modules/big.js"], []],
    "/app/src/Stats.vue": [["/app/src/table.js", "/app/node_modules/big.js"], []],
    "/app/src/table.js": [[], []],
    "/app/node_modules/big.js": [[], []],
  })

  it("keeps the first screen, the session and the shared parts of other views apart", () => {
    expect(stage("/app/src/shell.js")).toBe("startup")
    expect(stage(ATTACH)).toBe("session")
    expect(stage("/app/src/markdown.js")).toBe("session")
    expect(stage("/app/node_modules/katex.js")).toBe("session")
    expect(stage("/app/src/table.js")).toBe("views")
  })

  it("keeps the first touch screen apart from both, with what a session shares with it", () => {
    const TOUCH = "/app/src/components/shell/touch/TouchShell.vue"
    const apart = graph({
      "/app/src/main.js": [["/app/src/shell.js"], [ATTACH, TOUCH]],
      "/app/src/shell.js": [[], []],
      [TOUCH]: [["/app/src/shell.js", "/app/src/sheet.js"], []],
      [ATTACH]: [["/app/src/sheet.js", "/app/src/chat.js"], []],
      "/app/src/sheet.js": [[], []],
      "/app/src/chat.js": [[], []],
    })
    expect(apart(TOUCH)).toBe("touch")
    expect(apart("/app/src/sheet.js")).toBe("touch")
    expect(apart("/app/src/chat.js")).toBe("session")
    expect(apart("/app/src/shell.js")).toBe("startup")
  })

  it("leaves the entry, single views and libraries they share to the bundler", () => {
    for (const id of ["/app/src/main.js", "/app/src/Settings.vue", "/app/node_modules/big.js"])
      expect(stage(id), id).toBe(null)
  })
})

describe("styles of lazily opened views", () => {
  const LIST = "/app/src/components/shell/registerBuiltins.js"
  const SHELL = "/app/src/components/session-v2/SessionShellV2.vue"
  const TAB = "/app/src/components/shell/tabs/AttachTab.vue"
  const styles = (name) => `/app/src/${name}.vue?vue&type=style&index=0&lang.css`
  const stage = graph({
    "/app/src/main.js": [[LIST, "\0/__uno.css", "/app/src/style.css"], []],
    [LIST]: [[], [TAB, SHELL, "/app/src/Terminal.vue"]],
    [TAB]: [[styles("AttachTab"), "/app/src/chat.css"], [SHELL]],
    [SHELL]: [[styles("SessionShellV2"), "/app/src/chat.css"], []],
    "/app/src/Terminal.vue": [["/app/node_modules/@xterm/xterm/css/xterm.css"], []],
    "\0/__uno.css": [[], []],
    "/app/src/style.css": [[], []],
    "/app/src/chat.css": [[], []],
    [styles("AttachTab")]: [[], []],
    [styles("SessionShellV2")]: [[], []],
    "/app/node_modules/@xterm/xterm/css/xterm.css": [[], []],
  })

  it("come with the first screen, before the utility classes that win over them", () => {
    expect(stage(styles("AttachTab"))).toBe("startup")
    expect(stage("/app/src/chat.css")).toBe("startup")
    expect(stage("\0/__uno.css")).toBe("utilities")
    expect(stage("/app/src/style.css")).toBe("utilities")
  })

  it("stay with their code for the session shell and for libraries", () => {
    expect(stage(styles("SessionShellV2"))).toBe("session")
    expect(stage("/app/node_modules/@xterm/xterm/css/xterm.css")).toBe(null)
  })
})

/** A writer into a new build folder, `dist`. */
function files() {
  const dist = mkdtempSync(join(tmpdir(), "kt-startup-"))
  mkdirSync(join(dist, "assets"))
  return Object.assign((name, text) => writeFileSync(join(dist, name), text), { dist })
}

describe("startup check", () => {
  it("wants the utility classes after every other stylesheet", () => {
    const put = files()
    const link = (name) => `<link rel="stylesheet" href="/assets/${name}-x1.css">`
    put("index.html", link("startup") + link("utilities"))
    expect(utilitiesLast(put.dist)).toBe(true)
    put("index.html", link("utilities") + link("startup"))
    expect(utilitiesLast(put.dist)).toBe(false)
    put("index.html", "")
    expect(utilitiesLast(put.dist)).toBe(false)
  })

  it("finds what the page loads from another host", () => {
    const put = files()
    put("index.html", '<link href="/assets/a.css"><script src="./b.js"></script>')
    expect(foreignAssets(put.dist)).toEqual([])
    put("index.html", '<link href="https://fonts.example/css"><script src="//cdn.example/x.js">')
    expect(foreignAssets(put.dist)).toEqual(["https://fonts.example/css", "//cdn.example/x.js"])
  })

  it("finds a lazy chunk another startup chunk pulls in", () => {
    const put = files()
    const { dist } = put
    put("index.html", '<script src="/assets/index-a.js"></script>')
    put("assets/index-a.js", 'import{a}from"./startup-b.js";import("./views-d.js")')
    put("assets/startup-b.js", 'import"./session-c.js";')
    put("assets/session-c.js", "")
    put("assets/views-d.js", "")
    const assets = startupAssets(dist)
    expect(assets).toEqual(["assets/index-a.js", "assets/session-c.js", "assets/startup-b.js"])
    expect(lazyAtStartup(assets)).toEqual(["assets/session-c.js"])
  })
})

describe("Brotli copies", () => {
  it("are written for text files worth compressing and hold the same content", async () => {
    const put = files()
    const script = "export const words = 1\n".repeat(200)
    put("assets/app-a.js", script)
    put("assets/tiny-a.js", "export {}")
    put("assets/face-a.woff2", "x".repeat(4096))
    const total = await compressAssets(put.dist)
    expect(total.files).toBe(1)
    const packed = readFileSync(join(put.dist, "assets/app-a.js.br"))
    expect(packed.length).toBe(total.packed)
    expect(brotliDecompressSync(packed).toString()).toBe(script)
  })
})
