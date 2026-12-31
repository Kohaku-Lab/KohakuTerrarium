import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({
  settingsAPI: { getUIPrefs: vi.fn(), updateUIPrefs: vi.fn() },
  default: {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
    request: vi.fn(),
  },
}))

import {
  assetUrlFor,
  currentHostKey,
  ensurePackageLoaded,
  followUiPackages,
  reloadUiExtensions,
  setLoaderDeps,
  unloadUiExtensions,
} from "@/ext/host/loader"
import { refreshAssetTokens } from "@/ext/host/loader"
import { registeredContributionKeys } from "@/ext/host/registry"
import { toolRenderers } from "@/ext/kinds/chat/renderers"
import { dockPanels } from "@/ext/kinds/panels/dockPanels"
import { listVoiceRecognizers, loadVoiceRecognizer } from "@/ext/kinds/recognizers"
import { contributionComponents, extState, findPackage, runtime } from "@/ext/kinds/state"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useAuthStore } from "@/platform/hosts/auth"
import { settingsSections } from "@/state/settings/settingsSectionRegistry"
import { tabKinds } from "@/state/tabs/tabKindRegistry"
import api, { settingsAPI } from "@/platform/api/api"
import { flushPromises, mount } from "@vue/test-utils"
import {
  hideOverlay,
  isOverlayVisible,
  overlays,
  petSelection,
  petSelectionKey,
} from "@/ext/overlay/overlays"
import { resetStartupChecks } from "@/ext/overlay/overlayStartup"
import { _resetUIPrefsForTests, ensureUIPrefsLoaded, keepPrefsOn } from "@/platform/prefs/uiPrefs"

const Comp = { template: "<div>x</div>" }

function listing(packages) {
  api.get.mockResolvedValue({ data: { packages } })
}

function pkg(name, extra = {}) {
  return {
    package: name,
    version: "1",
    sdk: ">=1,<2",
    entry: "index.js",
    styles: ["a.css"],
    i18n: { en: "en.json" },
    enabled: true,
    error: "",
    dev_url: "",
    contributes: [
      { kind: "settings", id: "s", label: "S", owner: `package:${name}` },
      { kind: "tab", id: "t", label: "T", owner: `package:${name}` },
      { kind: "tool-renderer", id: "r", label: "R", owner: "tool:send" },
    ],
    ...extra,
  }
}

describe("ui extension loader", () => {
  let imported
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    unloadUiExtensions()
    vi.clearAllMocks()
    _resetUIPrefsForTests()
    keepPrefsOn(settingsAPI)
    resetStartupChecks()
    imported = []
    api.post.mockResolvedValue({ data: { token: "TOK", expires_at: Date.now() / 1000 + 3600 } })
    setLoaderDeps({
      builtinPackages: () => [],
      enableCompiler: async () => true,
      fetchJson: async (url) => ({ hello: `hi from ${url.split("/").pop()}` }),
      importModule: async (url) => {
        imported.push(url)
        return { default: (kt) => kt.registerSettingsSection("s", Comp) }
      },
    })
  })

  afterEach(() => {
    _resetUIPrefsForTests()
    resetStartupChecks()
    vi.useRealTimers()
  })

  it.each([false, true])(
    "restores a lone desktop pet from backend preferences (manifest group: %s)",
    async (explicitGroup) => {
      vi.useFakeTimers()
      const values = {}
      settingsAPI.getUIPrefs.mockImplementation(async () => ({ values: structuredClone(values) }))
      settingsAPI.updateUIPrefs.mockImplementation(async (update) => {
        Object.assign(values, structuredClone(update))
        return { values: structuredClone(values) }
      })
      const key = "ext:virtual-pet/pet"
      listing([
        pkg("virtual-pet", {
          desktop_pet: true,
          contributes: [
            {
              kind: "overlay",
              id: "pet",
              owner: "package:virtual-pet",
              overlay: { defaultVisible: true, ...(explicitGroup ? { startupGroup: "pet" } : {}) },
            },
          ],
        }),
      ])
      await reloadUiExtensions()
      expect(isOverlayVisible(key)).toBe(true)
      hideOverlay(key)
      await vi.advanceTimersByTimeAsync(1600)
      expect(values[petSelectionKey(currentHostKey())]).toEqual({ selected: key, visible: false })

      for (const preload of [true, false]) {
        unloadUiExtensions()
        localStorage.clear()
        _resetUIPrefsForTests()
        resetStartupChecks()
        let finishPrefs
        if (preload) await ensureUIPrefsLoaded()
        else
          settingsAPI.getUIPrefs.mockImplementationOnce(
            () =>
              new Promise((resolve) => {
                finishPrefs = resolve
              }),
          )
        const loading = reloadUiExtensions()
        await flushPromises()
        if (!preload) {
          expect(overlays.has(key)).toBe(false)
          finishPrefs({ values: structuredClone(values) })
        }
        await loading
        expect(petSelection()).toEqual({ selected: key, visible: false })
        expect(isOverlayVisible(key)).toBe(false)
      }
    },
  )

  it("registers declared contributions and loads the entry lazily once", async () => {
    listing([pkg("alpha")])
    await reloadUiExtensions()
    expect(settingsSections.has("ext:alpha/s")).toBe(true)
    expect(tabKinds.has("ext:alpha/t")).toBe(true)
    expect(toolRenderers.get("send").key).toBe("ext:alpha/r")
    expect(imported).toEqual([])

    await Promise.all([ensurePackageLoaded("alpha"), ensurePackageLoaded("alpha")])
    expect(imported).toEqual(["/api/ext/alpha/ui/TOK/index.js"])
    expect(contributionComponents.has("ext:alpha/s")).toBe(true)
    const record = findPackage("alpha")
    expect(record.status).toBe("loaded")
    expect(record.handle.t("hello")).toBe("hi from en.json")
    expect(document.querySelector('link[data-kt-ext="alpha"]').href).toContain(
      "/api/ext/alpha/ui/TOK/a.css",
    )
    expect(api.post).toHaveBeenCalledTimes(1)
  })

  it("disposes extension resources once on unload, including late registrations", async () => {
    listing([pkg("alpha")])
    await reloadUiExtensions()
    let handle
    const dispose = vi.fn()
    setLoaderDeps({
      importModule: async () => ({
        default: (kt) => {
          handle = kt
          kt.onDispose(dispose)
        },
      }),
    })
    await ensurePackageLoaded("alpha")
    unloadUiExtensions()
    unloadUiExtensions()
    expect(dispose).toHaveBeenCalledTimes(1)
    const late = vi.fn()
    handle.onDispose(late)
    expect(late).toHaveBeenCalledTimes(1)
    expect(handle.signal.aborted).toBe(true)
    handle.registerTab("too-late", { template: "<div />" })
    expect(contributionComponents.has("ext:alpha/too-late")).toBe(false)
  })

  it("loads a declared voice recognizer on demand and rejects pending work on unload", async () => {
    const engine = async ({ samples, language }) => `${samples.length}:${language}`
    let waiting = null
    let liveWaiting = null
    let finishedPreview
    const live = async ({ audio, language, signal, preview }) => {
      if (language === "wait") {
        liveWaiting = signal
        signal.addEventListener("abort", () => queueMicrotask(() => preview("late")))
        return new Promise(() => {})
      }
      let count = 0
      for await (const chunk of audio) count += chunk.length
      finishedPreview = preview
      preview(`${count}`)
      return `live:${count}:${language}`
    }
    setLoaderDeps({
      builtinPackages: () => [],
      enableCompiler: async () => true,
      fetchJson: async () => ({}),
      importModule: async (url) => {
        imported.push(url)
        return {
          default: (kt) => {
            kt.registerVoiceRecognizer(
              "ear",
              (request) => {
                if (request.language === "wait") {
                  waiting = request.signal
                  return new Promise(() => {})
                }
                return engine(request)
              },
              { live },
            )
          },
        }
      },
    })
    listing([
      pkg("alpha", {
        sdk: ">=1.4,<2",
        contributes: [{ kind: "voice-recognizer", id: "ear", label: "Ear" }],
      }),
    ])
    await reloadUiExtensions()
    expect(findPackage("alpha").status).toBe("idle")
    expect(listVoiceRecognizers()).toEqual([
      { selector: "ext:alpha/ear", label: "Ear", description: "" },
    ])
    expect(imported).toEqual([])

    const ensure = runtime.ensureLoaded
    runtime.ensureLoaded = ensurePackageLoaded
    try {
      const loaded = await loadVoiceRecognizer("ext:alpha/ear")
      expect(imported).toEqual(["/api/ext/alpha/ui/TOK/index.js"])
      expect(await loaded({ samples: new Int16Array([1, 2]), language: "zh-CN" })).toBe("2:zh-CN")
      const previews = []
      async function* chunks() {
        yield new Int16Array(3)
        yield new Int16Array(5)
      }
      const preview = (text) => previews.push(text)
      expect(await loaded.live({ audio: chunks(), language: "zh-CN", preview })).toBe(
        "live:8:zh-CN",
      )
      expect(previews).toEqual(["8"])
      const pendingLive = loaded.live({ audio: chunks(), language: "wait", preview })
      const pending = loaded({ samples: new Int16Array([1]), language: "wait" })
      unloadUiExtensions()
      await expect(pending).rejects.toMatchObject({ name: "AbortError" })
      await expect(pendingLive).rejects.toMatchObject({ name: "AbortError" })
      expect(waiting.aborted).toBe(true)
      expect(liveWaiting.aborted).toBe(true)
      finishedPreview("after unload")
      expect(previews).toEqual(["8"])
    } finally {
      runtime.ensureLoaded = ensure
    }
    expect(await loadVoiceRecognizer("ext:alpha/ear")).toBeNull()
  })

  it("never loads disabled, broken or incompatible packages", async () => {
    listing([
      pkg("off", { enabled: false }),
      pkg("bad", { error: "boom" }),
      pkg("future", { sdk: ">=2" }),
    ])
    await reloadUiExtensions()
    expect(extState.packages.map((p) => p.status)).toEqual(["disabled", "error", "incompatible"])
    expect(settingsSections.has("ext:off/s")).toBe(false)
    await expect(ensurePackageLoaded("future")).rejects.toThrow(/needs UI SDK >=2/)
    await expect(ensurePackageLoaded("ghost")).rejects.toThrow(/not available/)
    expect(imported).toEqual([])
  })

  it("reports an entry without register() and lets a retry succeed", async () => {
    listing([pkg("alpha")])
    await reloadUiExtensions()
    let calls = 0
    setLoaderDeps({
      builtinPackages: () => [],
      enableCompiler: async () => true,
      fetchJson: async () => ({}),
      importModule: async () =>
        ++calls === 1 ? {} : { register: (kt) => kt.registerSettingsSection("s", Comp) },
    })
    await expect(ensurePackageLoaded("alpha")).rejects.toThrow(/no register/)
    expect(findPackage("alpha").status).toBe("error")
    await ensurePackageLoaded("alpha")
    expect(findPackage("alpha").status).toBe("loaded")
  })

  it("uses the dev server URL and skips package styles", async () => {
    listing([pkg("alpha", { dev_url: "http://localhost:5174/ui/index.js" })])
    await reloadUiExtensions()
    await ensurePackageLoaded("alpha")
    expect(imported).toEqual(["http://localhost:5174/ui/index.js"])
    expect(document.querySelector('link[data-kt-ext="alpha"]')).toBeNull()
  })

  it("runs nothing of a package inside VS Code: its pages are lines, its other parts are left out", async () => {
    window.ktEditor = {}
    try {
      listing([pkg("alpha")])
      await reloadUiExtensions()
      expect(tabKinds.has("ext:alpha/t")).toBe(true)
      expect(settingsSections.has("ext:alpha/s")).toBe(true)
      expect(toolRenderers.get("send")).toBeUndefined()

      const page = mount(tabKinds.get("ext:alpha/t").component, { props: { tab: {} } })
      await vi.waitFor(() => expect(page.find("[data-test=ext-elsewhere]").exists()).toBe(true))
      expect(imported).toEqual([])
      expect(api.post).not.toHaveBeenCalled()
      page.unmount()
    } finally {
      delete window.ktEditor
    }
  })

  it("loads built-in contributions from the app bundle without asset tokens", async () => {
    listing([])
    const load = vi.fn(async () => ({ default: (kt) => kt.registerPanel("budget", Comp) }))
    setLoaderDeps({
      builtinPackages: () => [
        {
          package: "@builtin",
          sdk: ">=1,<2",
          contributes: [{ kind: "panel", id: "budget", label: "B", owner: "plugin:budget" }],
          load,
        },
      ],
      enableCompiler: async () => true,
      importModule: async () => {
        throw new Error("must not import a URL")
      },
    })
    await reloadUiExtensions()
    expect(dockPanels.has("ext:@builtin/budget")).toBe(true)
    await ensurePackageLoaded("@builtin")
    expect(load).toHaveBeenCalledOnce()
    expect(api.post).not.toHaveBeenCalled()
    expect(contributionComponents.has("ext:@builtin/budget")).toBe(true)
  })

  it("keeps built-ins when the host listing fails and drops everything on host switch", async () => {
    api.get.mockRejectedValue(new Error("offline"))
    setLoaderDeps({
      builtinPackages: () => [
        { package: "@builtin", sdk: ">=1", contributes: [], load: async () => ({}) },
      ],
    })
    await reloadUiExtensions()
    expect(extState.error).toBe("offline")
    expect(extState.packages.map((p) => p.package)).toEqual(["@builtin"])

    listing([pkg("alpha")])
    await reloadUiExtensions()
    expect(settingsSections.has("ext:alpha/s")).toBe(true)
    const auth = useAuthStore()
    const anonymous = currentHostKey()
    auth.sameOriginUser = { id: 7 }
    expect(currentHostKey()).not.toBe(anonymous)
    const alice = currentHostKey()
    auth.sameOriginUser = { id: 8 }
    expect(currentHostKey()).not.toBe(alice)
    const hosts = useHostsStore()
    const id = hosts.addHost({ name: "remote", url: "https://remote.example" })
    hosts.setActive(id)
    expect(currentHostKey()).toContain(id)
    listing([])
    await reloadUiExtensions()
    expect(settingsSections.has("ext:alpha/s")).toBe(false)
    expect(toolRenderers.size).toBe(0)
    expect(assetUrlFor("p q", "a b/c.js", "T")).toBe(
      "https://remote.example/api/ext/p%20q/ui/T/a%20b/c.js",
    )
  })

  it("asks for a token per package and refreshes it before expiry", async () => {
    let clock = 1000
    let minted = 0
    api.post.mockImplementation(async (url, body) => ({
      data: {
        token: `T${++minted}-${body.package}`,
        expires_at: clock + 600,
        package: body.package,
      },
    }))
    setLoaderDeps({
      builtinPackages: () => [],
      enableCompiler: async () => true,
      fetchJson: async () => ({}),
      now: () => clock,
      importModule: async (url) => {
        imported.push(url)
        return { default: (kt) => kt.registerSettingsSection("s", Comp) }
      },
    })
    listing([pkg("alpha"), pkg("beta")])
    await reloadUiExtensions()
    await ensurePackageLoaded("alpha")
    await ensurePackageLoaded("beta")
    expect(api.post.mock.calls.map((c) => c[1])).toEqual([
      { package: "alpha" },
      { package: "beta" },
    ])
    const alpha = findPackage("alpha").handle
    expect(alpha.assetUrl("x.png")).toBe("/api/ext/alpha/ui/T1-alpha/x.png")
    clock += 590
    expect(alpha.assetUrl("x.png")).toBe("/api/ext/alpha/ui/T1-alpha/x.png")
    await refreshAssetTokens()
    expect(alpha.assetUrl("x.png")).toBe("/api/ext/alpha/ui/T3-alpha/x.png")
    expect(alpha.assetUrl("x.png")).not.toContain("/-/")
  })

  it("refreshes asset URLs on demand after expiry or a server restart and rejects stale handles", async () => {
    let clock = 1000
    let minted = 0
    setLoaderDeps({
      now: () => clock,
      builtinPackages: () => [],
      enableCompiler: async () => true,
      fetchJson: async () => ({}),
      importModule: async () => ({ default: (kt) => kt.registerSettingsSection("s", Comp) }),
    })
    api.post.mockImplementation(async () => ({
      data: { token: `T${++minted}`, expires_at: clock + 21600 },
    }))
    listing([pkg("alpha")])
    await reloadUiExtensions()
    await ensurePackageLoaded("alpha")
    const handle = findPackage("alpha").handle
    const old = handle.assetUrl("stage.html")
    clock += 21601
    expect(await handle.freshAssetUrl("stage.html")).toBe("/api/ext/alpha/ui/T2/stage.html")
    expect(old).toContain("/T1/")
    expect(await handle.freshAssetUrl("stage.html")).toContain("/T3/")
    api.post.mockRejectedValueOnce(new Error("offline"))
    await expect(handle.freshAssetUrl("stage.html")).rejects.toThrow("offline")
    let finish
    api.post.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = resolve
        }),
    )
    const pending = handle.freshAssetUrl("stage.html")
    unloadUiExtensions()
    finish({ data: { token: "OLD-HOST", expires_at: clock + 21600 } })
    await expect(pending).rejects.toThrow(/no longer active/)
    await expect(handle.freshAssetUrl("stage.html")).rejects.toThrow(/no longer active/)
  })

  it("re-imports the entry with a fresh token after a failed import", async () => {
    let minted = 0
    api.post.mockImplementation(async () => ({
      data: { token: `T${++minted}`, expires_at: Date.now() / 1000 + 3600 },
    }))
    setLoaderDeps({
      builtinPackages: () => [],
      enableCompiler: async () => true,
      fetchJson: async () => ({}),
      importModule: async (url) => {
        imported.push(url)
        if (url.includes("/T1/")) throw new TypeError("Failed to fetch dynamically imported module")
        return { default: (kt) => kt.registerSettingsSection("s", Comp) }
      },
    })
    listing([pkg("alpha")])
    await reloadUiExtensions()
    await ensurePackageLoaded("alpha")
    expect(imported).toEqual(["/api/ext/alpha/ui/T1/index.js", "/api/ext/alpha/ui/T2/index.js"])
    expect(findPackage("alpha").status).toBe("loaded")
  })

  it("takes over a package that came meanwhile, and leaves everything alone while none did", async () => {
    listing([pkg("alpha")])
    await reloadUiExtensions()
    await ensurePackageLoaded("alpha")
    const loaded = findPackage("alpha")
    await followUiPackages()
    api.get.mockRejectedValueOnce(new Error("away"))
    await followUiPackages()
    expect(findPackage("alpha")).toBe(loaded)
    expect(loaded.status).toBe("loaded")

    listing([pkg("alpha", { version: "2" }), pkg("beta")])
    await followUiPackages()
    expect(settingsSections.has("ext:beta/s")).toBe(true)
    await ensurePackageLoaded("alpha")
    expect(imported).toHaveLength(2)
  })

  it("applies only the newest of overlapping reloads", async () => {
    const pending = []
    api.get.mockImplementation(() => new Promise((resolve) => pending.push(resolve)))
    const first = reloadUiExtensions()
    const second = reloadUiExtensions()
    pending[1]({ data: { packages: [pkg("new")] } })
    pending[0]({ data: { packages: [pkg("old")] } })
    await Promise.all([first, second])
    expect(extState.packages.map((p) => p.package)).toEqual(["new"])
    expect(settingsSections.has("ext:old/s")).toBe(false)
    const keys = registeredContributionKeys()
    expect(new Set(keys).size).toBe(keys.length)
    expect(keys).toContain("ext:new/s")
  })
})
