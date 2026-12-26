import { flushPromises, mount } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"
import ElementPlus from "element-plus"

const { requestAttentionAudioUnlock, requestNotificationPermission } = vi.hoisted(() => ({
  requestAttentionAudioUnlock: vi.fn(),
  requestNotificationPermission: vi.fn(),
}))

vi.mock("@/features/attention/store/useAttentionEffects", () => ({
  requestAttentionAudioUnlock,
  requestNotificationPermission,
}))

vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({ t: (key) => key }),
}))

import NotificationsSection from "./NotificationsSection.vue"

function mountSection() {
  return mount(NotificationsSection, { global: { plugins: [ElementPlus] } })
}

describe("NotificationsSection", () => {
  beforeEach(() => {
    vi.stubGlobal("localStorage", {
      getItem: vi.fn(() => null),
      setItem: vi.fn(),
      removeItem: vi.fn(),
    })
    setActivePinia(createPinia())
    requestNotificationPermission.mockReset()
    requestNotificationPermission.mockResolvedValue("granted")
    requestAttentionAudioUnlock.mockReset()
    vi.stubGlobal("Notification", { permission: "default" })
    delete window.pywebview
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    delete window.pywebview
  })

  it("asks for browser permission instead of offering the system-notification switch", async () => {
    const wrapper = mountSection()
    await flushPromises()

    const permissionButton = wrapper.find("[data-notification-permission-action]")
    expect(permissionButton.exists()).toBe(true)
    expect(wrapper.find("[data-system-notifications]").exists()).toBe(false)
    expect(wrapper.find('[data-attention-setting="notifyWaiting"]').exists()).toBe(false)

    await permissionButton.trigger("click")
    await flushPromises()

    expect(requestNotificationPermission).toHaveBeenCalledOnce()
    expect(wrapper.vm.attentionPrefs.state.systemNotifications).toBe(true)
    expect(wrapper.vm.notificationPermission).toBe("granted")
    expect(wrapper.find("[data-system-notifications]").exists()).toBe(true)
    expect(wrapper.find('[data-attention-setting="notifyWaiting"]').exists()).toBe(true)
  })

  it("unlocks audio immediately when attention sound is enabled", async () => {
    const wrapper = mountSection()
    await flushPromises()

    wrapper.vm.setAttentionPreference("attentionSound", true)

    expect(wrapper.vm.attentionPrefs.state.attentionSound).toBe(true)
    expect(requestAttentionAudioUnlock).toHaveBeenCalledOnce()
  })

  it("does not offer browser notification authorization inside the desktop shell", async () => {
    window.pywebview = { api: {} }
    vi.stubGlobal("Notification", { permission: "denied" })

    const wrapper = mountSection()
    await flushPromises()

    expect(wrapper.vm.desktopSurface).toBe(true)
    expect(wrapper.vm.notificationPermission).toBe("desktop")
    expect(wrapper.find("[data-notification-permission-action]").exists()).toBe(false)
    expect(
      wrapper.find('[data-attention-group="notifications"]').attributes("data-desktop-surface"),
    ).toBe("true")
  })

  it("says that the app of a phone has none, not that a browser lacks them", async () => {
    window.KohakuBridge = { place: () => "{}" }
    vi.stubGlobal("Notification", undefined)
    const wrapper = mountSection()
    await flushPromises()
    delete window.KohakuBridge

    const said = wrapper.find('[data-attention-group="notifications"]').text()
    expect(said).toContain("notificationPermissionHint.app")
    expect(said).not.toContain("unsupported")
    expect(wrapper.find("[data-notification-permission-action]").exists()).toBe(false)
  })

  it("updates notification capability when pywebview is injected after mount", async () => {
    const wrapper = mountSection()
    await flushPromises()
    expect(wrapper.vm.notificationPermission).toBe("default")

    window.pywebview = { api: {} }
    window.dispatchEvent(new Event("pywebviewready"))
    await flushPromises()

    expect(wrapper.vm.desktopSurface).toBe(true)
    expect(wrapper.vm.notificationPermission).toBe("desktop")
    expect(wrapper.find("[data-notification-permission-action]").exists()).toBe(false)
  })
})
