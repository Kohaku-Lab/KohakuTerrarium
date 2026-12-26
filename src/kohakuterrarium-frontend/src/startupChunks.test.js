import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { brotliDecompressSync } from "node:zlib"

import { describe, expect, it, onTestFinished } from "vitest"

import {
  foreignAssets,
  lazyAtStartup,
  missingAssets,
  assetsOf,
  shellAssets,
  startupAssets,
  utilitiesLast,
} from "../scripts/check-startup-assets.mjs"
import { compressAssets } from "../scripts/compress-assets.mjs"
import { chosenShellHint, shellHints, withLanguageHint } from "../scripts/vite-first-shell.mjs"
import { namePage, partIcons } from "../scripts/vite-later-icons.mjs"
import { startupLeaks } from "../scripts/vite-startup-guard.mjs"
import { viewStages } from "../scripts/vite-view-chunks.mjs"
import { DESKTOP_MEDIA, TOUCH_MEDIA } from "@/platform/device/shellRule"

/** Module info from `{id: [static imports, dynamic imports]}`; the first id is the entry. */
function described(modules) {
  const ids = Object.keys(modules)
  const info = (id) => ({
    isEntry: id === ids[0],
    importedIds: modules[id][0],
    dynamicImporters: ids.filter((other) => modules[other][1]?.includes(id)),
  })
  return [ids, info]
}
const graph = (modules) => viewStages(...described(modules))

const ATTACH = "C:\\app\\src\\features\\shell\\tabs\\kinds\\session\\AttachTab.vue"
const NAMES = {
  Attach: ATTACH,
  Touch: "/app/src/features/shell/touch/touchScreen.js",
  Desk: "/app/src/features/shell/macro/desktopScreen.js",
  TouchSession: "/app/src/features/session/touch/TouchSession.vue",
  Catalog: "/app/src/features/shell/tabs/kinds/CatalogTab.vue",
  Request: "/app/src/features/settings/remote/DeviceRequest.vue",
  access: "/app/src/features/settings/remote/remoteAccess.js",
  LaterDialogs: "/app/src/design/dialog/laterDialogs.js",
  railStyle: "/app/src/Rail.vue?vue&type=style&index=0&lang.css",
}
/** `el-table` is a part of Element Plus, `npm:x` a package, any other name a file of the page. */
const idOf = (name) =>
  NAMES[name] ??
  (name.startsWith("el-")
    ? `/app/node_modules/element-plus/es/components/${name.slice(3)}/index.mjs`
    : name.startsWith("npm:")
      ? `/app/node_modules/${name.slice(4)}.js`
      : `/app/src/${name}.js`)

/** The chunk of each module; every line is `module: what it imports | what it loads later`. */
function chunks(lines) {
  const modules = {}
  const words = (text = "") => text.split(" ").filter(Boolean).map(idOf)
  for (const line of lines) {
    const [name, imports] = line.split(": ")
    const [now, later] = (imports ?? "").split("|")
    modules[idOf(name)] = [words(now), words(later)]
  }
  for (const id of Object.values(modules).flat(2)) modules[id] ??= [[], []]
  return graph(modules)
}

describe("chunks by when they are needed", () => {
  it.each([
    [
      "the first screen, the session, and what other views share",
      ["main: shell | Attach Settings Stats", "Attach: shell markdown", "markdown: npm:katex"],
      ["Settings: table npm:big", "Stats: table npm:big"],
      { shell: "startup", Attach: "session", markdown: "session", "npm:katex": "session" },
      { table: "views" },
    ],
    [
      "the first touch screen, with what a session shares with it",
      ["main: shell | Attach Touch", "Touch: shell sheet", "Attach: sheet chat"],
      [],
      { Touch: "touch", sheet: "touch", chat: "session", shell: "startup" },
    ],
    [
      "the shell of a desktop, which a phone never loads",
      ["main: | Touch Desk Attach", "Touch: banner", "Desk: banner rail map railStyle"],
      ["Attach: map", "map: lines"],
      { banner: "startup", railStyle: "startup", Desk: "desk", rail: "desk" },
      { map: "desk-parts", lines: "desk-parts" },
    ],
    [
      "what only a touch screen draws a session with",
      ["main: | Attach", "Attach: chat | TouchSession", "TouchSession: chat strip"],
      [],
      { TouchSession: "touch-session", strip: "touch-session", chat: "session" },
    ],
    [
      "a page of the navigation, without the code of a session",
      ["main: | Catalog Attach Stats", "Catalog: markdown list el-table el-select"],
      ["Attach: markdown chat el-select", "Stats: list chat", "markdown: npm:katex"],
      { markdown: "pages", "npm:katex": "pages", list: "page-parts", chat: "session" },
      { "el-table": "element-page-parts", "el-select": "element-pages" },
    ],
    [
      // A desktop would load all of `soon` before it draws, for the row alone.
      "what is drawn right after the first screen",
      ["main: | Request Desk Attach Settings", "Request: access row", "Desk: row"],
      ["Attach: access chat", "Settings: access chat"],
      { Request: "soon", access: "soon", chat: "session", row: "startup" },
    ],
    [
      "the parts of Element Plus, by the first place that uses them",
      ["main: el-button LaterDialogs | Attach Stats", "LaterDialogs: | dialog"],
      ["dialog: el-dialog el-button", "Attach: el-select el-dialog", "Stats: el-table el-select"],
      { "el-button": "element-plus", "el-dialog": "element-dialogs", dialog: "dialogs" },
      { "el-select": "element-session", "el-table": "element-views" },
    ],
  ])("keeps apart %s", (_what, lines, moreLines, expected, more = {}) => {
    const chunk = chunks([...lines, ...moreLines])
    const wanted = { ...expected, ...more }
    const found = Object.keys(wanted).map((name) => [name, chunk(idOf(name))])
    expect(Object.fromEntries(found)).toEqual(wanted)
  })
})

describe("styles of lazily opened views", () => {
  const LIST = "/app/src/features/shell/macro/registerBuiltins.js"
  const SHELL = "/app/src/features/session/SessionShellV2.vue"
  const TAB = "/app/src/features/shell/tabs/kinds/session/AttachTab.vue"
  const styles = (name) => `/app/src/${name}.vue?vue&type=style&index=0&lang.css`
  const stage = graph({
    "/app/src/main.js": [[LIST, "\0/__uno.css", "/app/src/style.css"], []],
    [LIST]: [[], [TAB, SHELL, "/app/src/Terminal.vue", "/app/src/Stats.vue"]],
    [TAB]: [[styles("AttachTab"), "/app/src/chat.css"], [SHELL]],
    [SHELL]: [[styles("SessionShellV2"), "/app/src/chat.css"], []],
    "/app/src/Terminal.vue": [["/app/node_modules/@xterm/xterm/css/xterm.css"], []],
    "/app/src/Stats.vue": [[styles("Stats")], []],
    [styles("Stats")]: [[], []],
    "\0/__uno.css": [[], []],
    "/app/src/style.css": [[], []],
    "/app/src/chat.css": [[], []],
    [styles("AttachTab")]: [[], []],
    [styles("SessionShellV2")]: [[], []],
    "/app/node_modules/@xterm/xterm/css/xterm.css": [[], []],
  })

  it("load with the view, in sheets of their own apart from the utility classes", () => {
    expect(stage(styles("AttachTab"))).toBe("styles-session")
    expect(stage("/app/src/chat.css")).toBe("styles-session")
    expect(stage(styles("Stats"))).toBe("styles-views")
    expect(stage("\0/__uno.css")).toBe("utilities")
    expect(stage("/app/src/style.css")).toBe("utilities")
  })
})

/** A writer into a new build folder, `dist`. */
function files() {
  const dist = mkdtempSync(join(tmpdir(), "kt-startup-"))
  onTestFinished(() => rmSync(dist, { recursive: true }))
  mkdirSync(join(dist, "assets"))
  return Object.assign((name, text) => writeFileSync(join(dist, name), text), { dist })
}

describe("what must not load with the first screen", () => {
  const part = (name) => `C:\\app\\node_modules\\element-plus\\es\\components\\${name}\\index.mjs`
  const later = {
    "shell of one kind of device": "/app/src/features/shell/rail/RailPane.vue",
    "words of a chat": "/app/src/features/chat/widgets/ktui/markup/index.js",
    lessons: "/app/src/features/pointing/lessons/lessons.js",
    "picture viewer": "/app/src/platform/links/imageLightbox.js",
    settings: "/app/src/features/settings/SettingsPage.vue",
    "setup guide": "/app/src/features/setup/screen/SetupScreen.vue",
    "host dialogs": "/app/src/features/accounts/hosts/add/AddHost.vue",
    chat: "/app/src/features/chat/message/ChatMessage.vue",
    session: "/app/src/features/session/SessionShellV2.vue",
    studio: "/app/src/features/studio/app/StudioApp.vue",
    "editor and library": "/app/src/features/editor/MonacoEditor.vue",
    "folder picker": "/app/src/design/dialog/DirectoryPickerDialog.vue",
    "desktop and overlay settings": "/app/src/ext/overlay/OverlaysSettings.vue",
    "other languages": "/app/src/platform/i18n/locales/lab.zh-TW.js",
    "Element Plus part": part("dialog"),
    library: "/app/node_modules/katex/dist/katex.mjs",
  }
  const found = (at) =>
    startupLeaks(
      ...described({
        "/app/src/main.js": at(Object.values(later)),
        ...Object.fromEntries(Object.values(later).map((id) => [id, [[], []]])),
      }),
    ).map(({ what }) => what)

  it("is found by name when it is imported and left alone when it is loaded later", () => {
    expect(found((ids) => [ids, []])).toEqual(Object.keys(later))
    expect(found((ids) => [[], ids])).toEqual([])
  })

  it("is found in the shell of one kind of device, whose own parts belong there", () => {
    const DESK = "/app/src/features/shell/macro/desktopScreen.js"
    const RAIL = later["shell of one kind of device"]
    const leaks = startupLeaks(
      ...described({
        "/app/src/main.js": [[], [DESK]],
        [DESK]: [[RAIL], []],
        [RAIL]: [[later["words of a chat"]], []],
        [later["words of a chat"]]: [[], []],
      }),
    )
    expect(leaks).toEqual([
      { what: "words of a chat", path: [DESK, RAIL, later["words of a chat"]] },
    ])
  })

  it("comes with the imports that bring it, and without what it imports itself", () => {
    const SHELL = "/app/src/features/shell/macro/MacroShell.vue"
    const leaks = startupLeaks(
      ...described({
        "/app/src/main.js": [[SHELL, part("message")], []],
        [SHELL]: [[later.settings], []],
        [later.settings]: [[part("table")], []],
        [part("table")]: [[], []],
        [part("message")]: [[], []],
      }),
    )
    expect(leaks).toEqual([{ what: "settings", path: ["/app/src/main.js", SHELL, later.settings] }])
  })
})

describe("startup check", () => {
  const chunk = (name, moduleIds, { isEntry = false, imports = [], root } = {}) => ({
    type: "chunk",
    fileName: `assets/${name}`,
    moduleIds,
    isEntry,
    imports,
    facadeModuleId: root,
  })

  it("wants the utility classes after every other stylesheet", () => {
    const put = files()
    const link = (name) => `<link rel="stylesheet" href="/assets/${name}-x1.css">`
    put("index.html", link("startup") + link("utilities"))
    expect(utilitiesLast(put.dist)).toBe(true)
    put("index.html", link("utilities") + link("startup"))
    expect(utilitiesLast(put.dist)).toBe(false)
    put("index.html", "")
    expect(utilitiesLast(put.dist)).toBe(false)
    const hint = '<link media="(pointer: coarse)" href="/assets/styles-touch-x1.css">'
    put("index.html", link("startup") + link("utilities") + hint)
    expect(utilitiesLast(put.dist)).toBe(true)
  })

  it("finds what the page loads from another host", () => {
    const put = files()
    put("index.html", '<link href="/assets/a.css"><script src="./b.js"></script>')
    expect(foreignAssets(put.dist)).toEqual([])
    put("index.html", '<link href="https://fonts.example/css"><script src="//cdn.example/x.js">')
    expect(foreignAssets(put.dist)).toEqual(["https://fonts.example/css", "//cdn.example/x.js"])
  })

  it("finds a file that a script names and the build does not have", () => {
    const put = files()
    put("index.html", '<script src="/assets/index-a.js"></script>')
    put("assets/index-a.js", 'load("assets/view-b.js", ["assets/utilities-c.css"])')
    put("assets/view-b.js", "")
    expect(missingAssets(put.dist)).toEqual(["utilities-c.css"])
    put("assets/utilities-c.css", "")
    expect(missingAssets(put.dist)).toEqual([])

    // As the VS Code package is built, whose files name each other without the folder.
    put("assets/index-a.js", 'load(["./utilities-kxR4c9jvto.css"]);require("./elk-api.js")')
    expect(missingAssets(put.dist)).toEqual(["utilities-kxR4c9jvto.css"])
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
    const names = ["element-views-a.js", "styles-session-a.css", "dialogs-a.js", "startup-a.css"]
    expect(lazyAtStartup(["element-plus-a.js", ...names])).toEqual(names.slice(0, 3))
  })

  it("asks for the texts of the reader's language in the head, after the line with the charset", () => {
    const texts = (name) => [name, { name, fileName: `assets/${name}-a.js` }]
    const bundle = Object.fromEntries(["texts-zh-TW", "texts-de", "texts-de-later"].map(texts))
    const html = '<head>\n<meta charset="UTF-8" />\n<title>KT</title></head>'
    expect(withLanguageHint(html, {}, "/")).toBe(html)
    const [before, script] = /^([^]*)<script>([^]*)<\/script>/
      .exec(withLanguageHint(html, bundle, "/"))
      .slice(1)
    expect(before).toContain('<meta charset="UTF-8" />')
    expect(before).not.toContain("<title>")
    const asked = (languages, chosen = null) => {
      const head = document.createElement("head")
      const page = { head, createElement: (name) => document.createElement(name) }
      const run = new Function("document", "navigator", "localStorage", script)
      run(page, { languages }, { getItem: (key) => (key === "kt-locale" ? chosen : null) })
      return [...head.children].map((link) => link.getAttribute("href"))
    }
    expect(asked(["zh-Hant-HK", "en"])).toEqual(["/assets/texts-zh-TW-a.js"])
    expect(asked(["fr", "de-AT"])).toEqual(["/assets/texts-de-a.js"])
    expect(asked(["de"], "en")).toEqual([])
  })

  it("asks for the shell of the chosen layout only where the screen would not", () => {
    const tag = (media, href) => ({ attrs: { media, href } })
    const script = chosenShellHint([
      tag(TOUCH_MEDIA, "/touch.js"),
      tag(DESKTOP_MEDIA, "/desk.js"),
      tag(DESKTOP_MEDIA, "/parts.js"),
    ])
    const asked = (chosen, screen) => {
      const head = document.createElement("head")
      const page = { head, createElement: (name) => document.createElement(name) }
      const run = new Function("document", "localStorage", "matchMedia", script)
      const kept = { getItem: (key) => (key === "kt.density.override" ? chosen : null) }
      run(page, kept, (media) => ({ matches: media === screen }))
      return [...head.children].map((link) => link.getAttribute("href"))
    }
    expect(asked("tablet", DESKTOP_MEDIA)).toEqual(["/touch.js"])
    expect(asked("desktop", TOUCH_MEDIA)).toEqual(["/desk.js", "/parts.js"])
    expect(asked("compact", TOUCH_MEDIA)).toEqual([])
    expect(asked(null, DESKTOP_MEDIA)).toEqual([])
    expect(asked("of a later version", DESKTOP_MEDIA)).toEqual([])
  })

  it("tells what every screen loads from the shell only one kind of screen asks for", () => {
    const put = files()
    const { dist } = put
    const html = shellHints(
      {
        start: chunk("startup-a.js", ["/app/src/main.js"], { isEntry: true, imports: ["lib"] }),
        lib: chunk("vue-a.js", []),
        phone: chunk("touch-a.js", ["C:\\app\\src\\features\\shell\\touch\\touchScreen.js"], {
          imports: ["lib"],
        }),
        name: chunk("touchScreen-a.js", [], {
          imports: ["phone"],
          root: "C:\\app\\src\\features\\shell\\touch\\touchScreen.js",
        }),
        parts: chunk("desk-parts-a.js", []),
        desk: chunk("desk-a.js", ["/app/src/features/shell/macro/desktopScreen.js"], {
          imports: ["lib", "parts"],
        }),
      },
      "/",
    ).map(({ attrs: { media, href } }) => `<link media="${media}" href="${href}">`)
    put("index.html", `<script src="/assets/startup-a.js"></script>${html.join("")}`)
    put("assets/startup-a.js", "")
    expect(startupAssets(dist)).toEqual(["assets/startup-a.js"])
    expect(shellAssets(dist)).toEqual({
      [TOUCH_MEDIA]: ["assets/touchScreen-a.js", "assets/touch-a.js"],
      [DESKTOP_MEDIA]: ["assets/desk-a.js", "assets/desk-parts-a.js"],
    })
  })
})

describe("the icons of later views", () => {
  const icon = (names) => `${names}{--un-icon:url("data:image/svg+xml,<svg style='a{b}'/>")}`

  it("leave the first sheet, which keeps its rules in their order", () => {
    const [tab, tabOn, both] = [
      icon(".i-carbon-tab"),
      icon(".i-carbon-tab-on"),
      icon(".i-a-x,.i-a-y"),
    ]
    const rest = "@media print{.p-1{margin:0}}.i-later-looking .p-2{margin:0}"
    const css = `@layer a;:root{--a:1}${tab}${tabOn}${both}${rest}`
    expect(partIcons(css, 'h("i",{class:"i-carbon-tab mr-1"}),"i-a-y"')).toEqual({
      first: `@layer a;:root{--a:1}${tab}${both}${rest}`,
      later: tabOn,
    })
  })

  it("are named by the page, which does not load them at the start", () => {
    const put = files()
    const html = '<link rel="stylesheet" crossorigin href="/assets/utilities-x1.css">'
    const names = ["assets/utilities-x1.css", "assets/utilities-x2.css", "assets/icons-x3.css"]
    put("index.html", namePage(html, ...names))
    expect(readFileSync(join(put.dist, "index.html"), "utf8")).toContain("/assets/icons-x3.css")
    expect(startupAssets(put.dist)).toEqual(["assets/utilities-x2.css"])
    expect(utilitiesLast(put.dist)).toBe(true)
  })
})

describe("what is drawn right after the first screen", () => {
  it("is followed to the chunks it brings, which must not be those of a view", () => {
    const put = files()
    put("assets/soon-a.js", 'import{s}from"./startup-b.js";import("./session-c.js")')
    put("assets/startup-b.js", "")
    expect(lazyAtStartup(assetsOf(put.dist, "soon"))).toEqual([])
    put("assets/soon-a.js", 'import{s}from"./views-d.js"')
    put("assets/views-d.js", 'import"./session-c.js"')
    put("assets/session-c.js", "")
    expect(lazyAtStartup(assetsOf(put.dist, "soon"))).toEqual([
      "assets/session-c.js",
      "assets/views-d.js",
    ])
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
