import { flushPromises, mount } from "@vue/test-utils"
import ElementPlus from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

const { gems, config, bridge, http } = vi.hoisted(() => ({
  gems: {},
  http: { get: vi.fn(), put: vi.fn(), request: vi.fn() },
  config: {},
  bridge: {
    getAutostart: vi.fn(),
    setAutostart: vi.fn(),
    getShellSettings: vi.fn(),
    patchShellSettings: vi.fn(),
    desktopCapabilities: vi.fn(),
    onHostReady: (listener) => (listener(), () => {}),
    quitApp: vi.fn(),
  },
}))
vi.mock("@/platform/desktop/hostBridge", async (original) => ({ ...(await original()), ...bridge }))
vi.mock("@/state/gems/api", () => ({ gemsAPI: gems }))
vi.mock("@/platform/api/api", () => ({
  default: http,
  configAPI: {
    listCreatures: async () => [{ name: "swe", path: "@kt-biome/creatures/swe" }],
    getModels: async () => [],
  },
  settingsAPI: {
    getDefaultModel: async () => ({ default_model: config.model }),
    getModelPrice: async (model) => ({
      price: /opus|gpt/.test(model) ? { input: 4, cached: 0.2, cache_write: 5, output: 20 } : null,
      subscription: model.startsWith("codex/"),
    }),
  },
  projectsAPI: { list: async () => ({ projects: config.projects }) },
}))

import GemSetup from "@/features/gems/setup/GemSetup.vue"
import { useAttentionPrefs } from "@/state/attention/attentionPrefs"
import AppStays from "@/features/gems/stay/AppStays.vue"
import { useGemsStore } from "@/state/gems/gems"
import { fakeGemsAPI, gemRow } from "@/features/gems/testing"
import { useAuthStore } from "@/platform/hosts/auth"
import { resetShellSettings } from "@/platform/desktop/useShellSettings"
import { backToAsker, connecting } from "@/state/setup/state"
import { useTabsStore } from "@/state/tabs/tabs"

// What Settings > Computer and browser says of this computer, and what was asked of it.
let screens
async function answer({ method, url }) {
  if (method !== "get") screens.calls.push(`${method} ${url}`)
  if (url.startsWith("/settings/browser"))
    return { data: { open: false, program: screens.program, logins: { window: true } } }
  return { data: { places: screens.places, known: screens.known } }
}

let wrapper
async function open() {
  wrapper = mount(GemSetup, { global: { plugins: [ElementPlus] } })
  await flushPromises()
}
const part = (name) => wrapper.find(`[data-test="${name}"]`)
const step = (n) => part(`gem-step-${n}`).trigger("click")

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  Object.assign(gems, fakeGemsAPI())
  config.model = "claude/claude-opus-5-6"
  config.projects = [{ path: "/work/site", name: "site" }]
  resetShellSettings()
  http.get.mockReset().mockResolvedValue({ data: { supported: false } })
  http.put.mockReset()
  screens = { program: { status: "ready", uses: "chrome" }, places: [], known: [], calls: [] }
  http.request.mockReset().mockImplementation(answer)
  bridge.getAutostart.mockReset().mockResolvedValue(null)
  bridge.setAutostart.mockReset().mockResolvedValue(true)
  bridge.desktopCapabilities.mockReset().mockResolvedValue(null)
  bridge.getShellSettings.mockReset().mockResolvedValue(null)
  bridge.patchShellSettings.mockReset().mockResolvedValue({ gemLives: false })
  vi.stubGlobal("Notification", { permission: "default", requestPermission: vi.fn() })
  vi.stubGlobal("isSecureContext", true)
})
afterEach(() => {
  wrapper.unmount()
  vi.unstubAllGlobals()
})

it("starts from the first step with what is filled in already", async () => {
  useGemsStore().gems = [gemRow({ name: "Opal" })]
  await open()
  await part("gem-start-now").trigger("click")
  await flushPromises()
  const [draft] = gems.create.mock.calls[0]
  expect(draft).toMatchObject({ name: "Jade", creature: "", looks_after: [] })
  expect(draft.settings).toMatchObject({
    rhythm: "day",
    browser: true,
    computer: "",
    app_notices: true,
  })
  expect(draft.purpose).toBe("")
  expect(wrapper.emitted("made")[0][1]).toBe(false)
})

it("remembers earlier things unless that is taken off, and says what comes with it", async () => {
  gems.options.mockResolvedValue({ rhythms: [], memory: "missing" })
  await open()
  // Who starts at once has not seen the switch.
  expect(wrapper.find("footer").text()).toContain("kt-biome")
  await part("gem-next").trigger("click")
  expect(wrapper.find("footer").text()).not.toContain("kt-biome")
  const memory = () => part("gem-memory").text()
  const withPackage = memory()
  await wrapper.findComponent('[data-test="gem-remembers"]').setValue(false)
  expect(memory().length).toBeLessThan(withPackage.length)
  await part("gem-step-1").trigger("click")
  expect(wrapper.find("footer").text()).not.toContain("kt-biome")
  await part("gem-start-now").trigger("click")
  expect(gems.create.mock.calls[0][0].settings.remembers).toBe(false)
})

it("shows each step from its top", async () => {
  await open()
  part("gem-step").element.scrollTop = 300
  await part("gem-next").trigger("click")
  expect(part("gem-step").element.scrollTop).toBe(0)
})

it("keeps what is filled in while the user connects a model, until the Gem starts", async () => {
  config.model = ""
  await open()
  await part("gem-name").setValue("Shiro")
  await part("gem-connect").trigger("click")
  await step(2)
  await flushPromises()
  wrapper.unmount()
  config.model = "claude/claude-opus-5-6"
  // The model is there: Settings leads back to the setup.
  const openTab = vi.spyOn(useTabsStore(), "openTab")
  expect(backToAsker()).toBe(true)
  expect(openTab).toHaveBeenCalledWith({ kind: "gem", id: "gem" })
  await open()
  expect(part("gem-step-2").attributes("aria-current")).toBe("step")
  await part("gem-start-now").trigger("click")
  await flushPromises()
  expect(gems.create.mock.calls[0][0].name).toBe("Shiro")
  wrapper.unmount()
  await open()
  expect(part("gem-name").element.value).not.toBe("Shiro")
})

it("has the chat app chosen for one who came for that", async () => {
  await useGemsStore().openFirst({ chat: true })
  await open()
  await part("gem-start-now").trigger("click")
  await flushPromises()
  expect(wrapper.emitted("made")[0][1]).toBe(true)
})

it("writes down what the user presses, beside their own words", async () => {
  await open()
  await step(2)
  await part("gem-purpose").setValue("Water the plants.")
  await part("gem-wish-projects").trigger("click")
  await part("gem-wish-bills").trigger("click")
  expect(part("gem-wish-bills").attributes("aria-pressed")).toBe("true")
  await part("gem-wish-bills").trigger("click")
  expect(part("gem-wish-bills").attributes("aria-pressed")).toBe("false")
  await part("gem-start-now").trigger("click")
  await flushPromises()
  const said = part("gem-wish-projects").text()
  expect(gems.create.mock.calls[0][0].purpose).toBe(`Water the plants.\n${said}`)
})

const place = (id, status, more = {}) => ({ id, status, reason: "", detail: "", ...more })

it("gets the browser it lacks without opening one for every creature", async () => {
  screens.program = { status: "can_set_up", uses: "chrome", small_mb: 40, chromium_mb: 300 }
  await open()
  await step(2)
  await flushPromises()
  await wrapper.find('[data-action="set-up"]').trigger("click")
  await flushPromises()
  expect(screens.calls).toEqual(["post /settings/browser/set-up"])
  await part("gem-browser").trigger("click")
  expect(part("browser-program").exists()).toBe(false)
  await part("gem-start-now").trigger("click")
  await flushPromises()
  expect(gems.create.mock.calls[0][0].settings.browser).toBe(false)
})

it("takes the computer that disturbs least, and sets up only what the user chose", async () => {
  screens.known = [
    place("linux.docker", "ready"),
    place("windows.background", "can_set_up", { reason: "not_set_up" }),
    place("linux.wsl", "not_here", { reason: "wsl_missing" }),
    place("macos.background", "not_here", { reason: "not_macos" }),
  ]
  await open()
  await step(2)
  await flushPromises()
  expect(part("gem-computer-where").exists()).toBe(false)
  await part("gem-computer").trigger("click")
  await flushPromises()
  await wrapper.find('[data-place="windows.background"] [data-action="set-up"]').trigger("click")
  await flushPromises()
  expect(screens.calls).toEqual(["post /settings/computer/places/windows.background/set-up"])
  await part("gem-start-now").trigger("click")
  await flushPromises()
  expect(gems.create.mock.calls[0][0].settings.computer).toBe("windows.background")
})

it("leaves programs of this computer to who may change it", async () => {
  useAuthStore().$patch({
    capabilitiesByHost: { _same_origin: { multi_user: { enabled: true } } },
    sameOriginUser: { id: 2, username: "tom", role: "user" },
  })
  await open()
  await step(2)
  await flushPromises()
  expect(part("gem-browser").exists()).toBe(true)
  expect(part("gem-computer").exists() || part("browser-program").exists()).toBe(false)
  expect(http.request).not.toHaveBeenCalled()
})

it("sees everything unless its account is limited, and folders are only an extra", async () => {
  await open()
  await step(2)
  expect(wrapper.text()).toContain("read files anywhere on this machine")
  expect(part("gem-place-site").exists()).toBe(false)
  await part("gem-attention").trigger("click")
  expect(part("gem-place-site").element.checked).toBe(false)
  await part("gem-place-site").trigger("change")
  await part("gem-attention").trigger("click")
  expect(part("gem-attention").text()).toContain("site")
  await part("gem-start-now").trigger("click")
  await flushPromises()
  expect(gems.create.mock.calls[0][0].looks_after).toEqual(["/work/site"])
  wrapper.unmount()
  gems.options.mockResolvedValue({ rhythms: [], everywhere: false })
  await open()
  await step(2)
  expect(wrapper.text()).toContain("the files your account may open")
  expect(wrapper.text()).not.toContain("anywhere on this machine")
})

it("shows each part as soon as its own list is there", async () => {
  let told
  gems.options.mockReturnValue(new Promise((resolve) => (told = resolve)))
  await open()
  expect(part("gem-name").exists()).toBe(true)
  await step(2)
  expect(part("gem-attention").exists()).toBe(true)
  expect(part("gem-rhythm-day").exists()).toBe(false)
  expect(part("loading-line").exists()).toBe(true)
  // How far it sees is not said before it is known.
  expect(wrapper.text()).not.toContain("anywhere on this machine")
  told({ rhythms: [], everywhere: true })
  await flushPromises()
  expect(part("gem-rhythm-day").exists()).toBe(true)
  expect(part("loading-line").exists()).toBe(false)
  expect(wrapper.text()).toContain("anywhere on this machine")
})

it("takes a folder that is no project of KT", async () => {
  config.projects = []
  await open()
  await step(2)
  await part("gem-attention").trigger("click")
  await part("gem-add-folder").trigger("click")
  wrapper.findComponent({ name: "DirectoryPickerDialog" }).vm.$emit("pick", "/work/tea")
  await flushPromises()
  await part("gem-start-now").trigger("click")
  await flushPromises()
  expect(gems.create.mock.calls[0][0].looks_after).toEqual(["/work/tea"])
})

it("shows the way to an agent from outside, on the first step only", async () => {
  await open()
  const openTab = vi.spyOn(useTabsStore(), "openTab")
  await part("gem-invite-agent").trigger("click")
  expect(openTab).toHaveBeenCalledWith({
    kind: "symbiont",
    id: "symbiont",
    start: "manage",
    program: "",
  })
  await step(2)
  expect(part("gem-invite-agent").exists()).toBe(false)
})

it("offers to start KT with the computer in the app, and does it only for a Gem that was made", async () => {
  await open()
  await step(3)
  expect(wrapper.text()).toContain("Notifications come while KT is open")
  expect(part("gem-with-computer").exists()).toBe(false)
  wrapper.unmount()

  bridge.getShellSettings.mockResolvedValue({ gemLives: false })
  bridge.getAutostart.mockResolvedValue(false)
  await open()
  await step(3)
  await flushPromises()
  expect(part("gem-app-stays").text()).toContain("KT stays in the tray")
  gems.create.mockRejectedValueOnce(new Error("no"))
  await part("gem-with-computer").trigger("click")
  await part("gem-start").trigger("click")
  await flushPromises()
  expect(bridge.setAutostart).not.toHaveBeenCalled()
  await part("gem-start").trigger("click")
  await flushPromises()
  expect(bridge.setAutostart).toHaveBeenCalledWith(true)
  expect(bridge.patchShellSettings).toHaveBeenCalledWith({ startHidden: true })
  wrapper.unmount()

  bridge.setAutostart.mockClear()
  await open()
  await step(3)
  await part("gem-start").trigger("click")
  await flushPromises()
  expect(bridge.setAutostart).not.toHaveBeenCalled()
  wrapper.unmount()

  // Someone who has it already is not asked.
  bridge.getAutostart.mockResolvedValue(true)
  await open()
  await step(3)
  await flushPromises()
  expect(part("gem-app-stays").exists()).toBe(true)
  expect(part("gem-with-computer").exists()).toBe(false)
})

it("has the server start at login when the user takes that offer", async () => {
  const off = {
    supported: true,
    on: false,
    gone: "",
    to_outlive_logout: "",
    can_switch: true,
    computer: "tower",
  }
  // Where it is on already, or cannot be switched, nothing is offered.
  for (const other of [{ on: true }, { can_switch: false }]) {
    setActivePinia(createPinia())
    http.get.mockResolvedValue({ data: { ...off, ...other } })
    await open()
    await step(3)
    await flushPromises()
    expect(part("gem-with-computer").exists()).toBe(false)
    wrapper.unmount()
  }

  setActivePinia(createPinia())
  http.get.mockResolvedValue({ data: off })
  await open()
  await step(3)
  await flushPromises()
  expect(wrapper.text()).toContain("Notifications come while KT is open")
  // On a phone it says which computer is meant.
  expect(wrapper.text()).toContain("KT on tower starts when its user logs in there")
  await part("gem-with-computer").trigger("click")
  expect(http.put).not.toHaveBeenCalled()
  // The Gem lives all the same when the start cannot be switched on.
  http.put.mockRejectedValue(new Error("no room"))
  await part("gem-start").trigger("click")
  await flushPromises()
  expect(http.put).toHaveBeenCalledWith("/app/at-login", { on: true })
  expect(bridge.setAutostart).not.toHaveBeenCalled()
  expect(wrapper.emitted("made")).toHaveLength(1)
})

it("says in an app without a tray that KT goes on without its window", async () => {
  bridge.desktopCapabilities.mockResolvedValue({ staysForGem: true })
  await open()
  await step(3)
  await flushPromises()
  expect(part("gem-app-stays").text()).toContain("KT keeps running, and your Gems")
  expect(wrapper.text()).not.toContain("Notifications come while KT is open")
  // Nothing lives yet that would go on.
  expect(part("gem-quit-app").exists()).toBe(false)
  expect(part("gem-with-computer").exists()).toBe(false)
  wrapper.unmount()
  wrapper = mount(AppStays, { props: { way: "window" }, global: { plugins: [ElementPlus] } })
  await flushPromises()
  await part("gem-quit-app").trigger("click")
  expect(bridge.quitApp).toHaveBeenCalledWith(expect.stringMatching(/your Gems sleeps.*Quit\?/))
})

it("says what a month uses, without money where nothing is paid by the token", async () => {
  await open()
  await step(2)
  expect(part("gem-rhythm-day").text()).toContain("about $22 a month")
  expect(part("gem-month").text()).toBe(
    "About 17M tokens and $22 a month. A guess, until it has woken a few times.",
  )
  await flushPromises()
  wrapper.unmount()
  const day = { tokens: 1.6e6, usd: null }
  gems.month.mockResolvedValueOnce({ measured: true, rhythms: { patrol: day, day, steady: day } })
  await open()
  await step(2)
  expect(part("gem-rhythm-day").text()).toContain("about 1.6M tokens a month")
  expect(part("gem-month").text()).toBe("About 1.6M tokens a month, by its last days.")
  await flushPromises()
  wrapper.unmount()
  // An older KT does not know it.
  gems.month.mockRejectedValueOnce(new Error("404"))
  await open()
  await step(2)
  expect(part("gem-month").exists()).toBe(false)
  await flushPromises()
})

it("asks last how it tells: no notifications, a chat app next", async () => {
  await open()
  for (let i = 0; i < 2; i += 1) await part("gem-next").trigger("click")
  expect(part("gem-device-notices").exists()).toBe(true)
  await part("gem-app-notices").trigger("click")
  expect(part("gem-device-notices").exists()).toBe(false)
  expect(wrapper.text()).toContain("Between 22:00 and 08:00 you get no notifications")
  await part("gem-wants-chat").trigger("click")
  await part("gem-start").trigger("click")
  await flushPromises()
  const [{ settings }] = gems.create.mock.calls[0]
  expect(settings.app_notices).toBe(false)
  expect(wrapper.emitted("made")[0][1]).toBe(true)
})

it("turns the notifications of this device on in the same place", async () => {
  Notification.requestPermission.mockResolvedValue("granted")
  await open()
  await step(3)
  await part("gem-device-allow").trigger("click")
  await flushPromises()
  expect(part("gem-device-notices").exists()).toBe(false)
})

it("says in kt app what a result does there instead of a notification", async () => {
  const hint = () => part("gem-device-notices").text()
  window.pywebview = { api: {} }
  try {
    bridge.desktopCapabilities.mockResolvedValue({ nativeAttention: true })
    await open()
    await step(3)
    await flushPromises()
    expect(hint()).toContain("the icon of KT calls you")
    expect(part("gem-device-allow").exists()).toBe(false)
    useAttentionPrefs().state.desktopAttention = false
    await flushPromises()
    expect(hint()).toBe("KT shows no notifications here. You find results in the diary.")
  } finally {
    useAttentionPrefs().state.desktopAttention = true
    delete window.pywebview
  }
})

it("stays with what was written when the server refuses", async () => {
  gems.create.mockRejectedValue({ response: { data: { detail: "There is a Ruby already." } } })
  await open()
  await part("gem-name").setValue("Ruby")
  await part("gem-start-now").trigger("click")
  await flushPromises()
  expect(wrapper.find('[role="alert"]').text()).toBe("There is a Ruby already.")
  expect(wrapper.emitted("made")).toBeUndefined()
  expect(part("gem-name").element.value).toBe("Ruby")
})

it("says that KT has no model and leads to where it gets one", async () => {
  config.model = ""
  await open()
  await part("gem-no-model").find("button").trigger("click")
  expect(connecting.value).toBe(true)
  wrapper.unmount()
  // Who may not connect one only reads that there is none.
  useAuthStore().$patch({
    capabilitiesByHost: { _same_origin: { multi_user: { enabled: true } } },
    sameOriginUser: { id: 2, username: "tom", role: "user" },
  })
  await open()
  expect(part("gem-no-model").find("button").exists()).toBe(false)
  wrapper.unmount()
  config.model = "claude/claude-opus-5-6"
  await open()
  expect(part("gem-no-model").exists()).toBe(false)
})
