import { flushPromises, mount } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"
import { nextTick } from "vue"
import ElementPlus, { ElMessage } from "element-plus"

vi.mock("@/platform/api/api", () => ({
  settingsAPI: {
    getCodexUsage: vi.fn(),
    getGrokUsage: vi.fn(),
    codexResetConsume: vi.fn(),
  },
}))

vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({
    t: (key, params = {}) => {
      if (!params || !Object.keys(params).length) return key
      return `${key}:${Object.entries(params)
        .map(([name, value]) => `${name}=${value}`)
        .join(",")}`
    },
  }),
}))

import AccountUsagePanel from "./AccountUsagePanel.vue"
import UsageWindow from "./UsageWindow.vue"
import { settingsAPI } from "@/platform/api/api"

const RESET_AT = 1790608097
const CAPTURED_AT = 1790081983
const CAPTURED_LABEL = new Date(CAPTURED_AT * 1000).toLocaleString()

function grokOk(overrides = {}) {
  return {
    status: "ok",
    source: "live",
    credential_source: "grok-cli",
    captured_at: CAPTURED_AT,
    window: { period: "weekly", used_percent: 1, resets_at: RESET_AT },
    products: [{ name: "GrokBuild", used_percent: 1 }],
    prepaid_balance: 0,
    ...overrides,
  }
}

function grokEmpty(status) {
  return {
    status,
    source: "live",
    credential_source: "grok-cli",
    captured_at: null,
    window: null,
    products: [],
    prepaid_balance: null,
  }
}

function codexOk(overrides = {}) {
  return {
    status: "ok",
    source: "live",
    captured_at: CAPTURED_AT,
    snapshots: [
      {
        limit_id: "default",
        limit_name: "ChatGPT",
        plan_type: "plus",
        primary: { used_percent: 10, resets_at: RESET_AT },
        secondary: { used_percent: 82, resets_at: RESET_AT },
        credits: { unlimited: false, has_credits: true, balance: "12" },
      },
    ],
    reset_credits: {
      credits: [{ id: "credit-1", title: "Weekly reset", description: "one free reset" }],
    },
    ...overrides,
  }
}

function deferred() {
  let resolve
  let reject
  const promise = new Promise((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

async function mountPanel(props = {}) {
  const wrapper = mount(AccountUsagePanel, {
    props: { node: "_host", active: true, ...props },
    global: { plugins: [ElementPlus] },
  })
  return wrapper
}

function provider(wrapper, name) {
  return wrapper.find(`[data-provider='${name}']`)
}

describe("AccountUsagePanel", () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    settingsAPI.getCodexUsage.mockReset().mockResolvedValue(codexOk())
    settingsAPI.getGrokUsage.mockReset().mockResolvedValue(grokOk())
    settingsAPI.codexResetConsume.mockReset()
    vi.spyOn(ElMessage, "success").mockImplementation(() => {})
    vi.spyOn(ElMessage, "info").mockImplementation(() => {})
    vi.spyOn(ElMessage, "warning").mockImplementation(() => {})
    vi.spyOn(ElMessage, "error").mockImplementation(() => {})
  })

  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it("loads each provider for the shared node when the account tab is active", async () => {
    const wrapper = await mountPanel({ node: "worker-a" })
    await flushPromises()

    expect(provider(wrapper, "codex").exists()).toBe(true)
    expect(provider(wrapper, "grok").exists()).toBe(true)
    expect(settingsAPI.getCodexUsage).toHaveBeenCalledWith("worker-a")
    expect(settingsAPI.getGrokUsage).toHaveBeenCalledWith("worker-a")
    expect(wrapper.text()).toContain("settings.account.grok.weekly")
    expect(wrapper.text()).toContain("Build")
    expect(provider(wrapper, "grok").get("[data-extra-credits] dd").text()).toBe("0")
    expect(wrapper.text()).toContain("settings.account.grok.cliSignIn")
    expect(provider(wrapper, "grok").get("[data-quota] time").attributes("title")).toBe(
      new Date(RESET_AT * 1000).toLocaleString(),
    )
    expect(wrapper.text()).toContain("settings.account.grok.sharedPool")
  })

  it("colors the shared quota and adapts monthly or unknown period labels", async () => {
    settingsAPI.getGrokUsage.mockResolvedValue(
      grokOk({ window: { period: "monthly", used_percent: 96, resets_at: RESET_AT } }),
    )
    const high = await mountPanel()
    await flushPromises()
    expect(high.find("[data-provider='grok'] [data-usage-bar]").attributes("data-tone")).toBe(
      "coral",
    )
    expect(high.text()).toContain("settings.account.grok.monthly")
    expect(high.text()).toContain("settings.account.grok.remaining:value=4")

    settingsAPI.getGrokUsage.mockResolvedValue(
      grokOk({
        window: { period: null, used_percent: 80, resets_at: null },
        products: [{ name: "GrokBuild", used_percent: null }],
        prepaid_balance: null,
        captured_at: null,
      }),
    )
    const unknown = await mountPanel()
    await flushPromises()
    expect(unknown.find("[data-provider='grok'] [data-usage-bar]").attributes("data-tone")).toBe(
      "amber",
    )
    expect(unknown.text()).toContain("settings.account.grok.unknownPeriod")
    expect(unknown.text()).toContain("settings.account.grok.unknown")
    expect(provider(unknown, "grok").get("[data-extra-credits] dd").text()).toBe(
      "settings.account.grok.unknown",
    )
    expect(unknown.text()).not.toContain("settings.account.grok.remaining:value=100")
  })

  const http = (status) => () =>
    Promise.reject({ response: { status, data: { detail: "worker-a: a token sk-secret" } } })
  const answers = (data) => async () => data
  // What a refresh ends with, and what is said where nothing is shown.
  const LOST = [
    ["the service fails", "kept", http(500), "loadFailed"],
    ["KT over there fails", "kept", http(502), "loadFailed"],
    ["nothing answers", "kept", () => Promise.reject(new Error("timeout")), "loadFailed"],
    ["the sign-in is refused", "gone", http(401), "loadFailed"],
    ["the account may not", "gone", http(403), "loadFailed"],
    ["the machine is not there", "gone", http(404), "loadFailed"],
  ]
  it.each([
    ...["codex", "grok"].flatMap((name) => LOST.map((row) => [name, ...row])),
    ["grok", "it cannot be told now", "kept", answers(grokEmpty("unavailable")), "unavailable"],
    ["grok", "there is none", "gone", answers(grokEmpty("no_data")), "noData"],
    [
      "codex",
      "KT says what is not known here",
      "gone",
      answers({ ...codexOk(), status: "weird" }),
      "loadFailed",
    ],
  ])("%s, when %s: the figures before are %s", async (name, _how, what, answer, said) => {
    const [api, other] =
      name === "codex"
        ? [settingsAPI.getCodexUsage, settingsAPI.getGrokUsage]
        : [settingsAPI.getGrokUsage, settingsAPI.getCodexUsage]
    const wrapper = await mountPanel({ node: "worker-a" })
    await flushPromises()
    other.mockClear()
    const section = provider(wrapper, name)
    const refresh = async () => {
      await section.get("[data-refresh]").trigger("click")
      await flushPromises()
    }
    const shown = () => [
      section.find("[data-usage-bar]").exists(),
      section.text().includes(`settings.account.${name}.stale:value=${CAPTURED_LABEL}`),
    ]
    api.mockImplementationOnce(answer)
    await refresh()
    expect(shown()).toEqual(what === "kept" ? [true, true] : [false, false])
    if (what === "gone") expect(section.find("[data-reset-redeem]").exists()).toBe(false)
    if (said === "loadFailed") expect(section.text()).toContain(`settings.account.${name}.${said}`)
    expect(wrapper.text()).not.toContain("sk-secret")
    expect(other).not.toHaveBeenCalled()

    await refresh()
    expect(api).toHaveBeenLastCalledWith("worker-a")
    expect(shown()).toEqual([true, false])
    expect(section.text()).not.toContain("loadFailed")

    // The same without figures from before.
    api.mockImplementationOnce(answer)
    const first = await mountPanel()
    await flushPromises()
    expect(provider(first, name).text()).toContain(`settings.account.${name}.${said}`)
    expect(provider(first, name).find("[data-usage-bar]").exists()).toBe(false)
  })

  it("shows nothing of a service the user has signed out of", async () => {
    const wrapper = await mountPanel()
    await flushPromises()
    settingsAPI.getGrokUsage.mockResolvedValueOnce(grokOk({ status: "not_logged_in" }))
    await provider(wrapper, "grok").find("[data-refresh]").trigger("click")
    await flushPromises()
    expect(provider(wrapper, "grok").exists()).toBe(false)
    expect(provider(wrapper, "codex").text()).toContain("ChatGPT")
  })

  it("does not name a time for old figures when none is known", async () => {
    settingsAPI.getGrokUsage.mockResolvedValueOnce(grokOk({ captured_at: null }))
    const wrapper = await mountPanel()
    await flushPromises()
    settingsAPI.getGrokUsage.mockRejectedValueOnce(new Error("timeout"))
    await provider(wrapper, "grok").find("[data-refresh]").trigger("click")
    await flushPromises()
    expect(provider(wrapper, "grok").text()).toContain(
      "settings.account.grok.stale:value=settings.account.grok.unknown",
    )
  })

  it("invalidates node state and a pending redemption even while the tab is inactive", async () => {
    const firstA = deferred()
    const redeem = deferred()
    settingsAPI.getGrokUsage.mockReturnValueOnce(firstA.promise)
    settingsAPI.codexResetConsume.mockReturnValue(redeem.promise)
    const wrapper = await mountPanel({ node: "node-a", active: true })
    await flushPromises()
    await provider(wrapper, "codex").find("[data-reset-redeem]").trigger("click")
    expect(
      provider(wrapper, "codex").find("[data-reset-redeem]").attributes("disabled"),
    ).toBeDefined()

    await wrapper.setProps({ active: false, node: "node-b" })
    await nextTick()
    expect(settingsAPI.getGrokUsage).toHaveBeenCalledTimes(1)
    expect(wrapper.text()).not.toContain("Weekly reset")
    expect(wrapper.find("[data-reset-redeem]").exists()).toBe(false)

    firstA.resolve(grokOk({ products: [{ name: "GrokOld", used_percent: 9 }] }))
    redeem.resolve({ outcome: "reset" })
    await flushPromises()
    expect(wrapper.text()).not.toContain("Old")
    expect(ElMessage.success).not.toHaveBeenCalled()
    expect(ElMessage.error).not.toHaveBeenCalled()

    await wrapper.setProps({ node: "node-a" })
    await flushPromises()
    expect(settingsAPI.getGrokUsage).toHaveBeenCalledTimes(1)
    expect(wrapper.text()).not.toContain("Old")

    const lateA = deferred()
    settingsAPI.getGrokUsage.mockReturnValueOnce(lateA.promise)
    await wrapper.setProps({ active: true })
    await nextTick()
    lateA.reject(new Error("replaced"))
    lateA.promise.catch(() => {})
    settingsAPI.getGrokUsage.mockClear()
    settingsAPI.getCodexUsage.mockClear()
    await wrapper.setProps({ active: false, node: "node-b" })
    await flushPromises()
    expect(settingsAPI.getGrokUsage).not.toHaveBeenCalled()
    expect(settingsAPI.getCodexUsage).not.toHaveBeenCalled()
    expect(wrapper.text()).not.toContain("Old")
    expect(wrapper.text()).not.toContain("loadFailed")
  })

  it("labels a Codex cache snapshot as stale using its captured time", async () => {
    settingsAPI.getCodexUsage.mockResolvedValueOnce(codexOk({ source: "cache" }))
    const wrapper = await mountPanel({ node: "worker-a" })
    await flushPromises()

    const codex = provider(wrapper, "codex")
    expect(codex.text()).toContain("ChatGPT")
    expect(codex.text()).toContain(`settings.account.codex.stale:value=${CAPTURED_LABEL}`)
    expect(codex.text()).not.toContain("settings.account.codex.loadFailed")
    expect(provider(wrapper, "grok").text()).not.toContain("settings.account.grok.stale")
  })

  it("drops stale success, error, and finally results after A to B to A", async () => {
    const firstA = deferred()
    const nodeB = deferred()
    const secondA = deferred()
    settingsAPI.getGrokUsage
      .mockReturnValueOnce(firstA.promise)
      .mockReturnValueOnce(nodeB.promise)
      .mockReturnValueOnce(secondA.promise)
    const wrapper = await mountPanel({ node: "node-a" })
    await nextTick()

    await wrapper.setProps({ node: "node-b" })
    await nextTick()
    expect(wrapper.text()).not.toContain("Build")

    await wrapper.setProps({ node: "node-a" })
    firstA.resolve(grokOk({ products: [{ name: "GrokOld", used_percent: 9 }] }))
    firstA.promise.catch(() => {})
    await flushPromises()
    expect(wrapper.text()).not.toContain("Old")
    expect(provider(wrapper, "grok").exists()).toBe(false)

    secondA.resolve(grokOk({ products: [{ name: "GrokCurrent", used_percent: 4 }] }))
    await flushPromises()
    nodeB.reject({ response: { status: 404 } })
    nodeB.promise.catch(() => {})
    await flushPromises()
    expect(wrapper.text()).toContain("Current")
    expect(wrapper.text()).not.toContain("loadFailed")
    expect(wrapper.text()).not.toContain("Old")
  })

  it("loads once when node and active change in the same update", async () => {
    const wrapper = await mountPanel({ node: "node-a", active: false })
    await flushPromises()
    settingsAPI.getGrokUsage.mockClear()
    settingsAPI.getCodexUsage.mockClear()

    await wrapper.setProps({ node: "node-b", active: true })
    await flushPromises()

    expect(settingsAPI.getGrokUsage).toHaveBeenCalledTimes(1)
    expect(settingsAPI.getGrokUsage).toHaveBeenCalledWith("node-b")
    expect(settingsAPI.getCodexUsage).toHaveBeenCalledTimes(1)
    expect(settingsAPI.getCodexUsage).toHaveBeenCalledWith("node-b")
  })

  it("redeems a reset on its node, and says nothing of it on another one", async () => {
    const redeem = deferred()
    settingsAPI.codexResetConsume.mockReturnValue(redeem.promise)
    const wrapper = await mountPanel({ node: "node-a" })
    await flushPromises()

    await provider(wrapper, "codex").find("[data-reset-redeem]").trigger("click")
    settingsAPI.getCodexUsage.mockClear()
    await wrapper.setProps({ node: "node-b" })
    await flushPromises()
    const callsForB = settingsAPI.getCodexUsage.mock.calls.length

    redeem.resolve({ outcome: "reset" })
    await flushPromises()

    expect(settingsAPI.codexResetConsume).toHaveBeenCalledWith(
      { idempotencyKey: "reset-credit-1", creditId: "credit-1" },
      "node-a",
    )
    expect(settingsAPI.getCodexUsage.mock.calls.length).toBe(callsForB)
    expect(settingsAPI.getCodexUsage).toHaveBeenLastCalledWith("node-b")
    expect(ElMessage.success).not.toHaveBeenCalled()

    settingsAPI.codexResetConsume.mockResolvedValue({ outcome: "reset" })
    await provider(wrapper, "codex").find("[data-reset-redeem]").trigger("click")
    await flushPromises()
    expect(settingsAPI.codexResetConsume.mock.lastCall[1]).toBe("node-b")
    expect(settingsAPI.getCodexUsage.mock.calls.length).toBe(callsForB + 1)
    expect(ElMessage.success).toHaveBeenCalledTimes(1)
  })
})

describe("UsageWindow", () => {
  function mountWindow(used) {
    return mount(UsageWindow, {
      props: { label: "Short-term window", window: { used_percent: used, resets_at: null } },
      global: { plugins: [ElementPlus] },
    })
  }

  it.each([undefined, null, Number.NaN, "later", true, false])(
    "announces unknown usage instead of 0%% for %s",
    (used) => {
      const wrapper = mountWindow(used)
      expect(wrapper.text()).toContain("settings.account.grok.unknown")
      expect(wrapper.text()).not.toContain("settings.account.used:value=0")
      expect(wrapper.find("[data-usage-bar]").exists()).toBe(false)
    },
  )

  it("keeps a real numeric zero", () => {
    const wrapper = mountWindow(0)
    expect(wrapper.text()).toContain("settings.account.used:value=0")
    expect(wrapper.text()).not.toContain("settings.account.grok.unknown")
    expect(wrapper.find("[data-usage-bar]").attributes("data-tone")).toBe("purple")
  })
})
