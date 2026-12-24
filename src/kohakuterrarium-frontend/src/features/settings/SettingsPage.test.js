import { flushPromises, mount, shallowMount } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"
import ElementPlus, { ElMessage, ElMessageBox } from "element-plus"

vi.mock("@/platform/api/api", () => {
  const settingsAPI = {
    readConfigFile: vi.fn(),
    writeConfigFile: vi.fn(),
    getKeys: vi.fn(async () => ({ providers: [] })),
    saveKey: vi.fn(),
    deleteProfile: vi.fn(),
    getGrokStatus: vi.fn(),
    getBackends: vi.fn(),
    saveBackend: vi.fn(),
    lookAtBackend: vi.fn(async () => null),
    deleteBackend: vi.fn(),
    getProfiles: vi.fn(),
    getNativeTools: vi.fn(),
    listMCP: vi.fn(),
    addMCP: vi.fn(),
    foundMCP: vi.fn(async () => ({ servers: [], others: [] })),
    takeFoundMCP: vi.fn(),
    setDefaultModel: vi.fn(),
  }
  const configAPI = { getModels: vi.fn() }
  return { default: { get: vi.fn().mockResolvedValue({}) }, configAPI, settingsAPI }
})

const { requestAttentionAudioUnlock, requestNotificationPermission } = vi.hoisted(() => ({
  requestAttentionAudioUnlock: vi.fn(),
  requestNotificationPermission: vi.fn(),
}))

vi.mock("@/features/attention/store/useAttentionEffects", () => ({
  requestAttentionAudioUnlock,
  requestNotificationPermission,
}))

vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({
    t: (key, params) => (params?.name ? `${key}:${params.name}` : key),
    locale: "en",
  }),
}))

import BackendForm from "./providers/BackendForm.vue"
import ProviderLook from "./providers/ProviderLook.vue"
import FoundServers from "./sections/FoundServers.vue"
import SettingsPage from "./SettingsPage.vue"
import SettingsTab from "@/features/shell/tabs/kinds/SettingsTab.vue"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useHostsStore } from "@/platform/hosts/hosts"
import ModelsSection from "./sections/ModelsSection.vue"
import { useDensity } from "@/platform/device/useDensity"
import {
  registerSettingsSection,
  unregisterSettingsSection,
} from "@/features/settings/store/settingsSectionRegistry"
import { selectSection } from "@/features/settings/store/settingsNav"
import { configAPI, settingsAPI } from "@/platform/api/api"

function mountSettingsPage(section = "", compact = false) {
  if (section) selectSection(section)
  return shallowMount(SettingsPage, {
    props: compact ? { section, sectionRequest: 1 } : {},
    global: {
      plugins: [ElementPlus],
      stubs: {
        OAuthProviderRow: false,
        PackageProviderRow: false,
        ProviderKeyRow: false,
        ProviderRow: false,
        ElButton: false,
        ElInput: false,
        ElTag: false,
        SettingsLayout: compact ? false : { template: "<div><slot /></div>" },
        TouchPage: false,
        TouchHeader: false,
        KButton: false,
        SettingsGroup: { template: "<div><slot /></div>" },
        SettingsRow: { template: "<div><slot /></div>" },
        SectionShell: { template: "<section><slot name='aside' /><slot /></section>" },
      },
    },
  })
}

describe("SettingsPage model presets", () => {
  beforeEach(() => {
    vi.clearAllMocks()
    selectSection("providers")
    vi.stubGlobal("localStorage", {
      getItem: vi.fn(() => null),
      setItem: vi.fn(),
      removeItem: vi.fn(),
    })
    setActivePinia(createPinia())
    settingsAPI.getGrokStatus.mockResolvedValue({ authenticated: true, source: "grok-cli" })
    settingsAPI.getKeys.mockResolvedValue({ providers: [] })
    settingsAPI.getBackends.mockResolvedValue({ backends: [] })
    settingsAPI.getNativeTools.mockResolvedValue({ tools: [] })
    settingsAPI.listMCP.mockResolvedValue({ servers: [] })
    settingsAPI.setDefaultModel.mockResolvedValue({})
    requestNotificationPermission.mockReset()
    requestNotificationPermission.mockResolvedValue("granted")
    vi.stubGlobal("Notification", { permission: "default" })
    delete window.pywebview
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it("isolates saved presets, drafts and pending deletes when switching hosts", async () => {
    const hosts = useHostsStore()
    const first = hosts.addHost({ name: "First", url: "https://first.example" })
    const second = hosts.addHost({ name: "Second", url: "https://second.example" })
    hosts.setActive(first)
    const preset = { source: "user", name: "fast", provider: "gateway", model: "first-model" }
    configAPI.getModels.mockImplementation(async () => {
      if (hosts.activeHostId === second) throw new Error("second host offline")
      return [preset]
    })
    vi.spyOn(ElMessage, "error").mockImplementation(() => {})
    const confirmation = Promise.withResolvers()
    vi.spyOn(ElMessageBox, "confirm").mockReturnValue(confirmation.promise)
    selectSection("models")
    const wrapper = shallowMount(SettingsTab, {
      props: { tab: { id: "settings", kind: "settings" } },
      global: {
        stubs: {
          SettingsPage: false,
          SettingsLayout: { template: "<div><slot /></div>" },
          SectionShell: { template: "<section><slot /></section>" },
          ModelsSection: false,
        },
      },
    })
    await flushPromises()
    const firstModels = wrapper.getComponent(ModelsSection).vm.models
    expect(firstModels.presets.value).toEqual([preset])
    firstModels.select(preset)
    const pendingDelete = firstModels.remove(preset)
    hosts.setActive(second)
    await flushPromises()
    const secondModels = wrapper.getComponent(ModelsSection).vm.models
    expect(secondModels.presets.value).toEqual([])
    expect(secondModels.editing.value).toBeNull()
    expect(secondModels.open.value).toBe(false)
    confirmation.resolve("confirm")
    await pendingDelete
    expect(settingsAPI.deleteProfile).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it.each([
    ["openai", "gemini", "anthropic"],
    ["openai", "gemini", null],
    ["anthropic", "gemini", null],
  ])("saves backend type %s with only the intended raw dialect", async (type, raw, expected) => {
    settingsAPI.getBackends.mockResolvedValue({
      backends: [
        {
          name: "gateway",
          backend_type: "openai",
          api_dialect: raw,
          effective_api_dialect: "gemini",
        },
      ],
    })
    settingsAPI.saveBackend.mockResolvedValue({})
    const wrapper = mountSettingsPage()
    await flushPromises()
    const edit = wrapper
      .get('[data-provider-section="custom"]')
      .findAll("button")
      .find((button) => button.text() === "common.edit")
    await edit.trigger("click")
    const form = wrapper.getComponent(BackendForm)
    expect(form.props("form")).toMatchObject({ api_dialect: raw, effective_api_dialect: "gemini" })
    if (type === "openai") form.vm.$emit("update-field", { key: "api_dialect", value: expected })
    else form.vm.$emit("update-field", { key: "backend_type", value: type })
    form.vm.$emit("save")
    await flushPromises()
    expect(settingsAPI.saveBackend).toHaveBeenCalledWith(
      expect.objectContaining({ name: "gateway", backend_type: type, api_dialect: expected }),
    )
    expect(settingsAPI.saveBackend.mock.lastCall[0]).not.toHaveProperty("effective_api_dialect")
    wrapper.unmount()
  })

  it.each([
    ["codex", "codex", ["image_gen"]],
    ["codex", "gateway", []],
    ["openai", "codex", []],
  ])("saves %s/%s backends with native tools %j", async (backend_type, provider_name, tools) => {
    const wrapper = mountSettingsPage()
    wrapper.vm.startEditBackend({ name: "gateway", backend_type, provider_name })
    await wrapper.vm.saveBackend()
    expect(settingsAPI.saveBackend.mock.lastCall[0].provider_native_tools).toEqual(tools)
    wrapper.unmount()
  })

  it("says under a provider just saved whether it can be used, and shows its completed address", async () => {
    const typed = { name: "gateway", backend_type: "openai", base_url: "https://a.test" }
    settingsAPI.getBackends.mockResolvedValue({ backends: [typed] })
    const answer = Promise.withResolvers()
    settingsAPI.lookAtBackend.mockReturnValueOnce(answer.promise)
    const wrapper = mountSettingsPage()
    await flushPromises()
    wrapper.vm.startEditBackend(typed)
    await wrapper.vm.saveBackend()
    await flushPromises()
    const shown = () => wrapper.findAllComponents(ProviderLook).at(-1).props("look")
    expect(shown()).toEqual({ busy: true })
    const found = { ok: true, title: "a.test answers", base_url: "https://a.test/v1" }
    settingsAPI.getBackends.mockResolvedValue({ backends: [{ ...typed, ...found, ok: undefined }] })
    answer.resolve(found)
    await flushPromises()
    expect(shown()).toEqual(found)
    expect(wrapper.vm.backends[0].base_url).toBe("https://a.test/v1")
    wrapper.unmount()
  })

  it("separates OAuth identities from API keys without reclassifying a custom Codex endpoint", async () => {
    configAPI.getModels.mockResolvedValue([])
    settingsAPI.getBackends.mockResolvedValue({
      backends: [
        { name: "codex", backend_type: "codex", built_in: true, available: true },
        { name: "grok-subscription", backend_type: "grok-subscription", built_in: true },
        { name: "openai", backend_type: "openai", built_in: true, has_token: true },
        {
          name: "my-proxy",
          backend_type: "codex",
          base_url: "https://proxy.test/v1",
          built_in: false,
        },
      ],
    })
    const wrapper = mountSettingsPage()
    await flushPromises()
    const oauth = wrapper.get('[data-provider-section="oauth"]')
    expect(oauth.findAll(".provider-row")).toHaveLength(2)
    expect(oauth.text()).toContain("Grok")
    expect(oauth.text()).not.toContain("settings.keys.storageHint")
    const keys = wrapper.get('[data-provider-section="keys"]')
    expect(keys.findAll(".provider-row")).toHaveLength(1)
    expect(keys.text()).toContain("OpenAI")
    expect(keys.text()).not.toContain("Grok")
    const custom = wrapper.get('[data-provider-section="custom"]')
    expect(custom.text()).toContain("my-proxy")
    expect(custom.text()).toContain("https://proxy.test/v1")
    expect(custom.text()).toContain("settings.keys.setKey")
    expect(custom.text()).not.toContain("settings.oauth.login")
    await oauth.findAll("button")[0].trigger("click")
    expect(wrapper.vm.codexModalOpen).toBe(true)
  })

  it("lists package-provided backends in their own section, not as editable custom providers", async () => {
    configAPI.getModels.mockResolvedValue([])
    settingsAPI.getBackends.mockResolvedValue({
      backends: [
        { name: "openai", backend_type: "openai", built_in: true, source: "builtin" },
        {
          name: "echo",
          backend_type: "echo",
          built_in: false,
          source: "package",
          package: "pkg-x",
          credentials: "external",
          available: true,
        },
        {
          name: "echo-2",
          backend_type: "echo",
          built_in: false,
          source: "user",
          package: "pkg-x",
          credentials: "external",
        },
      ],
    })
    const wrapper = mountSettingsPage()
    await flushPromises()
    const pkg = wrapper.get('[data-provider-section="package"]')
    expect(pkg.findAll(".provider-row")).toHaveLength(1)
    expect(pkg.text()).toContain("settings.providers.fromPackage:pkg-x")
    expect(pkg.findAll("button")).toHaveLength(0)
    const custom = wrapper.get('[data-provider-section="custom"]')
    expect(custom.text()).toContain("echo-2")
    expect(custom.text()).not.toContain("pkg-x")
  })

  it("deletes a custom provider once the question is answered and reads the list again", async () => {
    const acme = { name: "acme", backend_type: "openai", base_url: "https://a/v1" }
    settingsAPI.getBackends.mockResolvedValueOnce({ backends: [acme] })
    settingsAPI.deleteBackend.mockResolvedValue({ kept_presets: [], without_model: [] })
    const answer = Promise.withResolvers()
    vi.spyOn(ElMessageBox, "confirm").mockReturnValue(answer.promise)
    vi.spyOn(ElMessage, "success").mockImplementation(() => {})
    const wrapper = mountSettingsPage("providers")
    await flushPromises()
    const custom = wrapper.get('[data-provider-section="custom"]')
    await custom.get('[aria-label="settings.providers.removeProvider"]').trigger("click")
    await flushPromises()
    expect(settingsAPI.deleteBackend).not.toHaveBeenCalled()
    answer.resolve()
    await flushPromises()
    expect(settingsAPI.deleteBackend).toHaveBeenCalledExactlyOnceWith("acme", { presets: false })
    expect(custom.text()).not.toContain("acme")
    wrapper.unmount()
  })

  it("takes the question along when the page goes, and deletes nothing", async () => {
    const close = vi.spyOn(ElMessageBox, "close").mockImplementation(() => {})
    settingsAPI.getBackends.mockResolvedValue({ backends: [{ name: "acme" }] })
    const answer = Promise.withResolvers()
    vi.spyOn(ElMessageBox, "confirm").mockReturnValue(answer.promise)
    const wrapper = mountSettingsPage("providers")
    await flushPromises()
    await wrapper.get('[aria-label="settings.providers.removeProvider"]').trigger("click")
    expect(close).not.toHaveBeenCalled()
    wrapper.unmount()
    expect(close).toHaveBeenCalledOnce()
    answer.resolve()
    await flushPromises()
    expect(settingsAPI.deleteBackend).not.toHaveBeenCalled()
  })

  it("saves the key for the selected provider and updates its configured state", async () => {
    configAPI.getModels.mockResolvedValue([])
    settingsAPI.getBackends.mockResolvedValue({
      backends: [{ name: "openai", backend_type: "openai", built_in: true }],
    })
    settingsAPI.saveKey.mockResolvedValue({})
    vi.spyOn(ElMessage, "success").mockImplementation(() => {})
    const wrapper = mountSettingsPage()
    await flushPromises()
    const keys = wrapper.get('[data-provider-section="keys"]')
    await keys.get('[data-test="keys-fold-toggle"]').trigger("click")
    expect(keys.text()).toContain("settings.providers.unconfigured")
    await keys.findAll(".provider-row button")[0].trigger("click")
    await keys.get("input").setValue("test-only-key")
    settingsAPI.getKeys.mockResolvedValue({
      providers: [{ provider: "openai", has_key: true, available: true }],
    })
    await keys.get("input").trigger("keydown", { key: "Enter" })
    await flushPromises()
    expect(settingsAPI.saveKey).toHaveBeenCalledWith("openai", "test-only-key", "_host")
    expect(keys.text()).toContain("settings.oauth.configured")
    expect(keys.find("input").exists()).toBe(false)
  })

  it("folds built-in key providers without a key, keeping configured and edited ones shown", async () => {
    configAPI.getModels.mockResolvedValue([])
    settingsAPI.getBackends.mockResolvedValue({
      backends: [
        { name: "openai", backend_type: "openai", built_in: true },
        { name: "deepseek", backend_type: "openai", built_in: true },
        { name: "gemini", backend_type: "openai", built_in: true },
      ],
    })
    settingsAPI.getKeys.mockResolvedValue({
      providers: [{ provider: "deepseek", has_key: true, available: true }],
    })
    const wrapper = mountSettingsPage()
    await flushPromises()
    const keys = wrapper.get('[data-provider-section="keys"]')
    const names = () => keys.findAll(".provider-row").map((row) => row.text())
    expect(names()).toHaveLength(1)
    expect(names()[0]).toContain("DeepSeek")
    const toggle = keys.get('[data-test="keys-fold-toggle"]')
    const hintRow = toggle.element.parentElement
    expect(toggle.element.previousElementSibling.textContent).toBe("settings.keys.storageHint")
    expect(hintRow.nextElementSibling).toBe(keys.get(".provider-row").element)
    expect(toggle.text()).toBe("")
    expect(toggle.attributes("aria-expanded")).toBe("false")
    expect(toggle.attributes("aria-label")).toBe("settings.providers.showUnconfigured")
    expect(toggle.attributes("title")).toBe("settings.providers.showUnconfigured")
    expect(toggle.get("span").classes()).toContain("i-carbon-chevron-down")

    await toggle.trigger("click")
    expect(names()).toHaveLength(3)
    expect(toggle.attributes("aria-expanded")).toBe("true")
    expect(toggle.attributes("aria-label")).toBe("settings.providers.hideUnconfigured")
    expect(toggle.get("span").classes()).toContain("i-carbon-chevron-up")
    expect(keys.get('[data-test="keys-fold-toggle"]').element.parentElement).toBe(hintRow)
    await toggle.trigger("click")
    expect(names()).toHaveLength(1)
    expect(toggle.attributes("aria-expanded")).toBe("false")
    expect(toggle.attributes("aria-label")).toBe("settings.providers.showUnconfigured")
    expect(keys.get('[data-test="keys-fold-toggle"]').element.parentElement).toBe(hintRow)

    // Configure from the Models page opens the folded row's key editor in place.
    wrapper.vm.configureDiscovery("gemini")
    await wrapper.vm.$nextTick()
    expect(names()).toHaveLength(2)
    expect(keys.find("input").exists()).toBe(true)
    await keys
      .findAll("button")
      .find((b) => b.text() === "common.cancel")
      .trigger("click")
    expect(names()).toHaveLength(1)

    settingsAPI.getKeys.mockResolvedValue({
      providers: ["openai", "deepseek", "gemini"].map((provider) => ({ provider, has_key: true })),
    })
    await wrapper.vm.loadKeys()
    await flushPromises()
    expect(names()).toHaveLength(3)
    expect(keys.find('[data-test="keys-fold-toggle"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it("saves a folded provider's key once and keeps the row shown after its editor closes", async () => {
    configAPI.getModels.mockResolvedValue([])
    settingsAPI.getBackends.mockResolvedValue({
      backends: [
        { name: "openai", backend_type: "openai", built_in: true },
        { name: "gemini", backend_type: "openai", built_in: true },
      ],
    })
    settingsAPI.getKeys.mockResolvedValue({ providers: [] })
    settingsAPI.saveKey.mockResolvedValue({})
    vi.spyOn(ElMessage, "success").mockImplementation(() => {})
    const wrapper = mountSettingsPage()
    await flushPromises()
    const keys = wrapper.get('[data-provider-section="keys"]')
    const names = () => keys.findAll(".provider-row").map((row) => row.text())
    expect(names()).toHaveLength(0)

    wrapper.vm.configureDiscovery("gemini")
    await wrapper.vm.$nextTick()
    await keys.get("input").setValue("test-only-key")
    settingsAPI.getKeys.mockResolvedValue({
      providers: [{ provider: "gemini", has_key: true, available: true }],
    })
    // A second Enter while the reload is pending must not save again.
    await keys.get("input").trigger("keydown", { key: "Enter" })
    await keys.get("input").trigger("keydown", { key: "Enter" })
    await flushPromises()
    expect(settingsAPI.saveKey).toHaveBeenCalledTimes(1)
    expect(keys.find("input").exists()).toBe(false)
    expect(names()).toHaveLength(1)
    expect(names()[0]).toContain("settings.oauth.configured")
    expect(keys.get('[data-test="keys-fold-toggle"]').attributes("aria-label")).toBe(
      "settings.providers.showUnconfigured",
    )
    wrapper.unmount()
  })

  it("lists registered sections last, in the Extensions group, and renders the open one", async () => {
    const DemoSection = { name: "DemoSection", template: "<p>demo body</p>" }
    registerSettingsSection({ id: "ext:demo/s", label: "Demo", order: 15, component: DemoSection })
    try {
      const wrapper = mountSettingsPage("ext:demo/s")
      await flushPromises()
      const ids = wrapper.vm.sections.map((s) => s.id)
      expect(ids.at(-1)).toBe("ext:demo/s")
      expect(wrapper.vm.groups.at(-1).id).toBe("extensions")
      expect(ids).toContain("sites")
      expect(wrapper.findComponent(DemoSection).exists()).toBe(true)
      await wrapper.setProps({ section: "ext:demo/s", sectionRequest: 1 })
      expect(wrapper.vm.activeTab).toBe("ext:demo/s")
      selectSection("models")
      registerSettingsSection({ id: "ext:other/s", label: "Other", component: DemoSection })
      await flushPromises()
      expect(wrapper.vm.activeTab).toBe("models")
      unregisterSettingsSection("ext:other/s")
      await wrapper.setProps({ sectionRequest: 2 })
      expect(wrapper.vm.activeTab).toBe("ext:demo/s")
      unregisterSettingsSection("ext:demo/s")
      await flushPromises()
      expect(wrapper.findComponent(DemoSection).exists()).toBe(false)
      expect(wrapper.vm.activeTab).toBe(wrapper.vm.sections[0].id)
      wrapper.unmount()
      useDensity().setOverride("compact")
      registerSettingsSection({ id: "ext:demo/s", label: "Demo", component: DemoSection })
      const phone = mountSettingsPage("ext:demo/s", true)
      await flushPromises()
      expect(phone.find("[data-test='settings-page']").exists()).toBe(true)
      await phone.find("[data-test='touch-back']").trigger("click")
      expect(phone.find("[data-settings-nav]").exists()).toBe(true)
      await phone.setProps({ sectionRequest: 2 })
      expect(phone.find("[data-test='settings-page']").exists()).toBe(true)
      phone.unmount()
      const tabs = useTabsStore()
      tabs.openTab({ kind: "settings", id: "settings", section: "ext:demo/s" })
      const mountTab = () =>
        shallowMount(SettingsTab, {
          props: { tab: tabs.byId.settings },
          global: { stubs: { SettingsPage: false, SettingsLayout: true } },
        })
      const tab = mountTab()
      await flushPromises()
      expect(tab.findComponent(SettingsPage).vm.activeTab).toBe("ext:demo/s")
      expect(tabs.byId.settings.section).toBe("")
      selectSection("models")
      await flushPromises()
      tab.unmount()
      const remounted = mountTab()
      await flushPromises()
      expect(remounted.findComponent(SettingsPage).vm.activeTab).toBe("models")
      tabs.openTab({ kind: "settings", id: "settings", section: "ext:demo/s" })
      await flushPromises()
      expect(remounted.findComponent(SettingsPage).vm.activeTab).toBe("ext:demo/s")
      expect(tabs.byId.settings.section).toBe("")
      remounted.unmount()
    } finally {
      useDensity().setOverride("auto")
      unregisterSettingsSection("ext:demo/s")
      unregisterSettingsSection("ext:other/s")
    }
  })
})

describe("SettingsPage MCP add form", () => {
  beforeEach(() => {
    vi.clearAllMocks()
    setActivePinia(createPinia())
    settingsAPI.listMCP.mockResolvedValue({ servers: [] })
    settingsAPI.addMCP.mockResolvedValue({ status: "saved" })
  })

  it("adds a streamable HTTP server with its URL", async () => {
    vi.spyOn(ElMessage, "success").mockImplementation(() => {})
    const wrapper = mountSettingsPage("mcp")
    await flushPromises()
    wrapper.vm.mcpForm.name = "sandbox"
    wrapper.vm.mcpForm.transport = "streamable_http"
    wrapper.vm.mcpForm.url = "http://127.0.0.1:8765/mcp"
    await wrapper.vm.$nextTick()
    expect(wrapper.find("[data-test=mcp-add-url]").exists()).toBe(true)
    expect(wrapper.find("[data-test=mcp-add-transport-hint]").text()).toBe(
      "settings.mcp.transportStreamableHttpHint",
    )
    await wrapper.vm.addMCPServer()
    expect(settingsAPI.addMCP).toHaveBeenCalledWith({
      name: "sandbox",
      transport: "streamable_http",
      command: "",
      args: [],
      url: "http://127.0.0.1:8765/mcp",
    })
    wrapper.unmount()
  })

  it("offers found servers, takes all of them over but those turned off, and hides what fails", async () => {
    vi.spyOn(ElMessage, "success").mockImplementation(() => {})
    const row = { folder: "/w/tern", file: "/w/tern/.mcp.json", target: "npx", why_not: "" }
    const one = (name, more) => ({
      id: `id-${name}`,
      name,
      ...row,
      missing: [],
      left_out: [],
      ...more,
    })
    const servers = [one("db"), one("hub"), one("off", { off: true }), one("ws", { why_not: "ws" })]
    settingsAPI.foundMCP.mockResolvedValue({ servers, others: [] })
    settingsAPI.takeFoundMCP.mockResolvedValue({ names: ["db", "hub"] })
    const wrapper = mount(FoundServers, { props: { servers: [] } })
    await flushPromises()
    expect(wrapper.findAll("[data-test=found-take]")).toHaveLength(3)
    await wrapper.get("[data-test=found-all]").trigger("click")
    await flushPromises()
    expect(settingsAPI.takeFoundMCP).toHaveBeenCalledWith(["id-db", "id-hub"])
    expect(wrapper.emitted("taken")).toHaveLength(1)
    wrapper.unmount()
    const nothing = [
      () => Promise.resolve({ servers: servers.slice(2), others: [] }),
      () => Promise.reject(new Error("401")),
    ]
    for (const answer of nothing) {
      settingsAPI.foundMCP.mockImplementation(answer)
      const none = mount(FoundServers, { props: { servers: [] } })
      await flushPromises()
      expect(none.find("[data-test=found-servers]").exists()).toBe(false)
      none.unmount()
    }
  })

  it("says that a server of the name is replaced, and replaces it", async () => {
    vi.spyOn(ElMessage, "success").mockImplementation(() => {})
    settingsAPI.listMCP.mockResolvedValue({
      servers: [{ name: "files", transport: "stdio", command: "npx", args: [] }],
    })
    const wrapper = mountSettingsPage("mcp")
    await flushPromises()
    const taken = () => wrapper.find("[data-test=mcp-name-taken]").exists()
    const button = () => wrapper.get("[data-control='mcp.add']")
    Object.assign(wrapper.vm.mcpForm, { name: "file", command: "uvx" })
    await wrapper.vm.$nextTick()
    expect([taken(), button().text()]).toEqual([false, "settings.mcp.addServerButton"])
    wrapper.vm.mcpForm.name = "files"
    await wrapper.vm.$nextTick()
    expect([taken(), button().text()]).toEqual([true, "settings.mcp.replace"])
    await button().trigger("click")
    await flushPromises()
    expect(settingsAPI.addMCP.mock.lastCall[0]).toMatchObject({ name: "files", command: "uvx" })
    expect(taken()).toBe(false)
    wrapper.unmount()
  })

  it("keeps the URL field for legacy SSE and hides it for stdio", async () => {
    const wrapper = mountSettingsPage("mcp")
    await flushPromises()
    wrapper.vm.mcpForm.transport = "sse"
    await wrapper.vm.$nextTick()
    expect(wrapper.find("[data-test=mcp-add-url]").exists()).toBe(true)
    wrapper.vm.mcpForm.transport = "stdio"
    await wrapper.vm.$nextTick()
    expect(wrapper.find("[data-test=mcp-add-url]").exists()).toBe(false)
    wrapper.unmount()
  })
})
