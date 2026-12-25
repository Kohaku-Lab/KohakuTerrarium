import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import ElementPlus from "element-plus"
vi.mock("@/platform/api/api", () => ({
  settingsAPI: { getGrokStatus: vi.fn() },
}))
vi.mock("@/platform/i18n/i18n", () => ({ useI18n: () => ({ t: (key) => key }) }))
import { settingsAPI } from "@/platform/api/api"
import OAuthProviderRow from "./OAuthProviderRow.vue"
const backend = (type, available = true) => ({ name: type, backend_type: type, available })
function row(type, props = {}) {
  return mount(OAuthProviderRow, {
    props: { backend: backend(type), ...props },
    global: { plugins: [ElementPlus] },
  })
}
describe("OAuth provider actions and status", () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    settingsAPI.getGrokStatus.mockResolvedValue({
      authenticated: true,
      source: "grok-cli",
      expires_at: Date.now() / 1000 + 3600,
    })
  })
  it("keeps Codex's only action as login, without reading borrowed credentials", async () => {
    const wrapper = row("codex")
    expect(wrapper.findAll("button")).toHaveLength(1)
    expect(wrapper.get("button").text()).toBe("settings.oauth.relogin")
    await wrapper.get("button").trigger("click")
    expect(wrapper.emitted("login")).toHaveLength(1)
    await wrapper.setProps({ backend: backend("codex", false) })
    expect(wrapper.get("button").text()).toBe("settings.oauth.login")
    expect(settingsAPI.getGrokStatus).not.toHaveBeenCalled()
  })
  it("distinguishes permission failures from missing login", async () => {
    settingsAPI.getGrokStatus.mockRejectedValue({ response: { status: 403 } })
    const wrapper = row("grok-subscription")
    await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toContain("settings.oauth.adminRequired")
    expect(wrapper.text()).not.toContain("settings.oauth.missing")
  })
  it("shows expired Grok CLI credentials as awaiting automatic refresh", async () => {
    settingsAPI.getGrokStatus.mockResolvedValue({
      authenticated: true,
      source: "grok-cli",
      expires_at: Date.now() / 1000 - 60,
    })
    const wrapper = row("grok-subscription")
    await flushPromises()
    expect(wrapper.text()).toContain("settings.oauth.pending")
    expect(wrapper.findAll("button")).toHaveLength(1)
    settingsAPI.getGrokStatus.mockRejectedValue(new Error("network"))
    await wrapper.get("button").trigger("click")
    await flushPromises()
    expect(wrapper.text()).toContain("settings.oauth.failed")
    expect(wrapper.text()).not.toContain("settings.oauth.missing")
  })
  it("ignores stale Grok responses after switching nodes", async () => {
    let resolveOld
    settingsAPI.getGrokStatus.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveOld = resolve
        }),
    )
    const wrapper = row("grok-subscription")
    settingsAPI.getGrokStatus.mockResolvedValue({ authenticated: false })
    await wrapper.setProps({ node: "worker" })
    await flushPromises()
    resolveOld({ authenticated: true, source: "grok-cli" })
    await flushPromises()
    expect(wrapper.text()).toContain("settings.oauth.missing")
    expect(wrapper.text()).not.toContain("settings.oauth.ready")
  })
})
