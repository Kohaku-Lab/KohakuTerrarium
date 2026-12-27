import { flushPromises, shallowMount } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"
import ElementPlus, { ElMessage, ElMessageBox } from "element-plus"

vi.mock(
  "@/platform/ws/serverChanges/feed",
  () => import("@/platform/ws/serverChanges/testing/news"),
)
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
  }),
}))

import SettingsPage from "./SettingsPage.vue"
import SettingsTab from "@/features/shell/tabs/kinds/SettingsTab.vue"
import { useTabsStore } from "@/state/tabs/tabs"
import { useHostsStore } from "@/platform/hosts/hosts"
import ModelsSection from "./sections/ModelsSection.vue"
import { useDensity } from "@/platform/device/useDensity"
import {
  registerSettingsSection,
  unregisterSettingsSection,
} from "@/state/settings/settingsSectionRegistry"
import { selectSection } from "@/state/settings/settingsNav"
import { configAPI, settingsAPI } from "@/platform/api/api"

function mountSettingsPage(section = "", compact = false) {
  if (section) selectSection(section)
  return shallowMount(SettingsPage, {
    props: compact ? { section, sectionRequest: 1 } : {},
    global: {
      plugins: [ElementPlus],
      stubs: {
        SettingsLayout: compact ? false : { template: "<div><slot /></div>" },
        TouchPage: false,
        TouchHeader: false,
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
