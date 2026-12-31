import { describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"
import { useInstancesStore } from "@/state/sessions/instances"
import { useTabsStore } from "@/state/tabs/tabs"
import { useChatStore } from "@/features/chat/store/chat"

import * as Sdk from "@/ext/sdk/index"
import * as Mock from "@/ext/sdk/mock"
import { SDK_EXPORT_NAMES } from "@/ext/sdk/exports"
import {
  FRAME_PROTOCOL,
  FrameIsolationUnsupportedError,
  createFrameBridge,
} from "@/ext/sdk/frameBridge"
import { SDK_VERSION, satisfiesRange } from "@/ext/sdk/version"
import { readFileSync } from "node:fs"
import { join } from "node:path"

import {
  elementPlusSource,
  importMap,
  proxySource,
  stripThemeVariables,
} from "../../../scripts/vite-ext-shared.mjs"

describe("extension Element Plus stylesheet", () => {
  it("drops root and dark-mode variable blocks but keeps component rules", () => {
    const css = [
      ":root{--el-color-primary:#409eff;--el-font-size-base:14px}",
      "html.dark{--el-bg-color:#141414}",
      ":root.dark,html.dark{--el-color-white:#fff}",
      ":root{color-scheme:light;--el-x:1}",
      ".el-button{color:var(--el-color-primary);--el-button-size:32px}",
      "@media (max-width:600px){.el-dialog{width:90%}}",
    ].join("")
    const out = stripThemeVariables(css)
    expect(out).not.toMatch(/(^|})\s*(:root|html\.dark)[^{]*\{--/)
    expect(out).toContain(".el-button{color:var(--el-color-primary);--el-button-size:32px}")
    expect(out).toContain("@media (max-width:600px){.el-dialog{width:90%}}")
    expect(out).toContain(":root{color-scheme:light}")
  })

  it("leaves no theme variables in the real Element Plus stylesheet", () => {
    const real = readFileSync(
      join(process.cwd(), "node_modules/element-plus/dist/index.css"),
      "utf-8",
    )
    expect(real).toMatch(/:root\{[^}]*--el-color-primary/)
    const out = stripThemeVariables(real)
    expect(out).not.toMatch(/:root\{[^}]*--el-color-primary/)
    expect(out).toContain(".el-button{")
    expect(out.length).toBeGreaterThan(real.length / 2)
  })
})

describe("UI SDK surface", () => {
  it("opens the requested live creature and ignores cancelled navigation or missing targets", async () => {
    setActivePinia(createPinia())
    const instance = {
      id: "session",
      config_name: "Dragon chat",
      creatures: [
        { creature_id: "lookalike", name: "cid", is_root: false },
        { creature_id: "cid", name: "dragon", is_root: true },
        { creature_id: "other", name: "helper", is_root: false },
      ],
    }
    const fetch = vi.spyOn(useInstancesStore(), "fetchOne").mockResolvedValue(instance)
    const tabs = useTabsStore()
    const chat = useChatStore("session")
    try {
      expect(await Sdk.openChat({ sessionId: "session", creatureId: "cid" })).toBe(true)
      expect(tabs.activeTab).toMatchObject({ target: "session", config_name: "Dragon chat" })
      expect(chat.activeTab).toBe("root")
      await Sdk.openChat({ sessionId: "session", creatureId: "other" })
      expect(chat.activeTab).toBe("helper")
      await expect(Sdk.openChat({ sessionId: "session", creatureId: "missing" })).rejects.toThrow(
        "no longer available",
      )
      expect(chat.activeTab).toBe("helper")
      let finish
      fetch.mockReturnValueOnce(new Promise((resolve) => (finish = resolve)))
      const cancel = new AbortController()
      const pending = Sdk.openChat(
        { sessionId: "session", creatureId: "cid" },
        { signal: cancel.signal },
      )
      cancel.abort()
      finish(instance)
      expect(await pending).toBe(false)
      expect(chat.activeTab).toBe("helper")
      expect(await Sdk.openChat()).toBe(false)
    } finally {
      fetch.mockRestore()
      tabs.closeAll()
    }
  })

  it("keeps reviewed-pet navigation restricted while allowing L2D to open its conversation", async () => {
    const invoke = vi.fn(async (name) =>
      name === "get_desktop_capabilities"
        ? { surface: "desktop", protocol: 1, mainNavigation: true }
        : true,
    )
    window.__TAURI_INTERNALS__ = { invoke }
    try {
      window.history.replaceState({}, "", "/?kt_overlay=ext%3Avirtual-pet%2Fpet")
      expect(await Sdk.openChat({ sessionId: "session" })).toBe(false)
      expect(invoke).not.toHaveBeenCalledWith("navigate_main", expect.anything())
      window.history.replaceState({}, "", "/?kt_overlay=ext%3Alive2d-pet-demo%2Fdragon")
      expect(await Sdk.openChat({ sessionId: "session", creatureId: "dragon" })).toBe(true)
      expect(invoke).toHaveBeenCalledWith("navigate_main", {
        args: [{ kind: "attach", sessionId: "session", creatureId: "dragon" }],
      })
    } finally {
      window.history.replaceState({}, "", "/")
      delete window.__TAURI_INTERNALS__
    }
  })

  it("exports exactly the published names, and the mock exports them too", () => {
    expect(Object.keys(Sdk).sort()).toEqual([...SDK_EXPORT_NAMES].sort())
    for (const name of SDK_EXPORT_NAMES) expect(Mock[name], name).toBeDefined()
    expect(Mock.createMockHost).toBeTypeOf("function")
  })

  it("checks version ranges", () => {
    expect(satisfiesRange(SDK_VERSION, ">=1,<2")).toBe(true)
    expect(satisfiesRange(SDK_VERSION, ">=1.1,<2")).toBe(true)
    expect(satisfiesRange(SDK_VERSION, ">=1.4,<2")).toBe(true)
    expect(satisfiesRange("1.4.2", "^1.2")).toBe(true)
    expect(satisfiesRange("2.0.0", "^1.2")).toBe(false)
    expect(satisfiesRange("1.2.9", "~1.2")).toBe(true)
    expect(satisfiesRange("1.3.0", "~1.2")).toBe(false)
    expect(satisfiesRange("1.0.0", "1")).toBe(true)
    expect(satisfiesRange("1.0.0", ">1")).toBe(false)
    expect(satisfiesRange("1.0.0", "<=1.0.0")).toBe(true)
    expect(satisfiesRange("1.0.0", "")).toBe(false)
    expect(satisfiesRange("1.0.0", ">=1,")).toBe(false)
    expect(satisfiesRange("1.0.0", "latest")).toBe(false)
  })

  it("supports the frame bridge and refuses one built without a target", () => {
    expect(Sdk.FRAME_SUPPORTED).toBe(true)
    expect(Mock.FRAME_SUPPORTED).toBe(true)
    expect(FRAME_PROTOCOL).toBe("kt-ui-frame/1")
    expect(() => createFrameBridge()).toThrow(FrameIsolationUnsupportedError)
    expect(() => createFrameBridge({ handlers: {} })).toThrow(FrameIsolationUnsupportedError)
  })

  it("generates shared-module proxies and the import map", () => {
    const source = proxySource("vue", ["ref", "computed", "default", "not-an-ident", "ref"])
    expect(source).toContain('globalThis.__KT_SHARED__.load("vue")')
    expect(source).toContain("export const { computed, ref } = __m")
    expect(elementPlusSource("css", "esm")).toContain('export * from "./vendor/element-plus.mjs?v=')
  })

  it("gives a shared file a new address when its content changes", () => {
    const files = {
      "ext-shared/vue.js": "a",
      "ext-shared/element-plus.js": elementPlusSource("css", "esm"),
      "ext-shared/sdk.js": "c",
    }
    const { imports } = JSON.parse(importMap(files))
    expect(Object.keys(imports)).toEqual(["vue", "element-plus", "@kohakuterrarium/ui-sdk"])
    expect(imports.vue).toMatch(/^\/ext-shared\/vue\.js\?v=[0-9a-f]{8}$/)

    const changed = {
      ...files,
      "ext-shared/sdk.js": "d",
      "ext-shared/element-plus.js": elementPlusSource("css", "other"),
    }
    const after = JSON.parse(importMap(changed)).imports
    expect(after.vue).toBe(imports.vue)
    expect(after["@kohakuterrarium/ui-sdk"]).not.toBe(imports["@kohakuterrarium/ui-sdk"])
    expect(after["element-plus"]).not.toBe(imports["element-plus"])
  })

  it("puts the shared Element Plus stylesheet before the host's own styles", () => {
    document.head.innerHTML = '<style id="host">.el-select{width:auto}</style>'
    const run = new Function(
      "document",
      elementPlusSource("css", "esm")
        .split("export ")[0]
        .replace("import.meta.url", '"http://h/ext-shared/element-plus.js"'),
    )
    run(document)
    run(document)
    const links = document.head.querySelectorAll("link[data-kt-shared=element-plus]")
    expect(links).toHaveLength(1)
    expect(document.head.firstElementChild).toBe(links[0])
  })

  it("mock host records registrations, owner calls and pushes", async () => {
    const host = Mock.createMockHost({
      package: "p",
      owner: { state: { n: 1 }, actions: { inc: (a) => a.by + 1 } },
      messages: { en: { hi: "Hi {who}" } },
    })
    await host.register((kt) => kt.registerToolRenderer("r", {}))
    expect(host.registered["tool-renderer"].has("r")).toBe(true)
    const owner = Mock.useOwner()
    expect(await owner.call("inc", { by: 2 })).toBe(3)
    await expect(owner.call("nope")).rejects.toMatchObject({ code: "bad_request" })
    const seen = []
    owner.on("tick", (d) => seen.push(d))
    host.emit("tick", 7)
    host.emit("state", { n: 2 })
    expect(seen).toEqual([7])
    expect(owner.state.value).toEqual({ n: 2 })
    expect(Mock.useExtension().t("hi", { who: "you" })).toBe("Hi you")
    const absent = Mock.createMockHost({ owner: null })
    expect(absent.owner.status.value).toBe("absent")
    await expect(Mock.useOwner().call("x")).rejects.toMatchObject({ code: "owner_not_loaded" })
  })
})
