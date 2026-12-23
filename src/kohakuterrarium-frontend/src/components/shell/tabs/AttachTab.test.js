import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const INSTANCE = { id: "sid", graph_id: "sid", creatures: [{ name: "alice" }] }
const pending = vi.hoisted(() => ({ load: null, init: vi.fn(), start: vi.fn() }))

vi.mock("@/stores/instances", () => ({
  useInstancesStore: () => ({
    current: null,
    list: [],
    fetchOne: vi.fn(async () => pending.load || INSTANCE),
  }),
}))
vi.mock("@/stores/chat", () => ({
  useChatStore: () => ({
    _instanceId: null,
    activeTab: null,
    attentionByTab: {},
    initForInstance: pending.init,
    resetForRouteSwitch: vi.fn(),
    markAttentionRead: vi.fn(),
  }),
}))
vi.mock("@/stores/editor", () => ({ useEditorStore: () => ({ openFile: vi.fn() }) }))
vi.mock("@/stores/layout", () => ({
  useLayoutStore: () => ({
    allPresets: {},
    activePresetId: null,
    loadInstanceOverrides: vi.fn(),
    getInstancePresetId: () => null,
    switchPreset: vi.fn(),
    rememberInstancePreset: vi.fn(),
  }),
}))
vi.mock("@/stores/tabs", () => ({
  useTabsStore: () => ({ tabGroups: {}, focusedGroup: null, detach: vi.fn() }),
}))
vi.mock("@/composables/useArtifactDetector", () => ({ useArtifactDetector: vi.fn() }))
vi.mock("@/composables/useVisibilityInterval", () => ({
  createVisibilityInterval: () => ({ start: pending.start, stop: vi.fn() }),
}))
vi.mock("@/components/session-v2/SessionShellV2.vue", () => ({
  __esModule: true,
  default: { template: "<div data-test='shell-v2' />" },
}))
vi.mock("@/components/session-v2/touch/TouchSession.vue", () => ({
  __esModule: true,
  default: { template: "<div />" },
}))
vi.mock("@/components/shell/CompactWorkspaceShell.vue", () => ({
  __esModule: true,
  default: { template: "<div data-test='shell-phone' />" },
}))
vi.mock("@/components/layout/WorkspaceShell.vue", () => ({
  __esModule: true,
  default: { template: "<div data-test='shell-v1' />" },
}))

vi.mock("@/components/setup/lessons/SetupBar.vue", () => ({
  __esModule: true,
  default: { props: ["kind"], template: "<div data-test='setup-bar'>{{ kind }}</div>" },
}))

import AttachTab from "./AttachTab.vue"
import { follow } from "@/components/setup/state"
import { _resetUiVersionForTests, useUiVersion } from "@/components/session-v2/model/useUiVersion"
import { _resetDensityForTests, useDensity } from "@/composables/useDensity"

async function shellShown() {
  const w = mount(AttachTab, { props: { tab: { id: "attach:sid", target: "sid" } } })
  await flushPromises()
  await vi.dynamicImportSettled()
  await flushPromises()
  const shown = ["shell-phone", "shell-v2", "shell-v1"].filter((t) =>
    w.find(`[data-test='${t}']`).exists(),
  )
  w.unmount()
  return shown
}

beforeEach(() => {
  setActivePinia(createPinia())
  pending.load = null
  pending.init.mockClear()
  pending.start.mockClear()
  _resetUiVersionForTests()
  _resetDensityForTests()
})

afterEach(() => {
  useDensity().setOverride("auto")
})

describe("AttachTab shell choice", () => {
  it("does not reattach or start polling after unmount during the initial fetch", async () => {
    let resolve
    pending.load = new Promise((done) => {
      resolve = done
    })
    const w = mount(AttachTab, { props: { tab: { id: "attach:sid", target: "sid" } } })
    w.unmount()
    resolve(INSTANCE)
    await flushPromises()
    expect(pending.init).not.toHaveBeenCalled()
    expect(pending.start).not.toHaveBeenCalled()
  })

  it("puts the bar of the guide over the session it follows, and over no other", async () => {
    const bar = async () => {
      const w = mount(AttachTab, { props: { tab: { id: "attach:sid", target: "sid" } } })
      await flushPromises()
      await vi.dynamicImportSettled()
      await flushPromises()
      const found = w.find("[data-test='setup-bar']")
      const kind = found.exists() ? found.text() : ""
      w.unmount()
      return kind
    }
    expect(await bar()).toBe("")
    follow("other")
    expect(await bar()).toBe("")
    follow("sid", "first")
    expect(await bar()).toBe("first")
    follow(null)
    pending.load = { ...INSTANCE, llm_name: "demo/demo-en" }
    expect(await bar()).toBe("demo")
  })

  it("on a phone shows v2 (with its own phone layout), or the classic phone shell under v1", async () => {
    useDensity().setOverride("compact")
    useUiVersion().setUiVersion("v2")
    expect(await shellShown()).toEqual(["shell-v2"])
    useUiVersion().setUiVersion("v1")
    expect(await shellShown()).toEqual(["shell-phone"])
  })

  it("follows the desktop shell setting above phone width", async () => {
    useDensity().setOverride("regular")
    useUiVersion().setUiVersion("v2")
    expect(await shellShown()).toEqual(["shell-v2"])
    useUiVersion().setUiVersion("v1")
    expect(await shellShown()).toEqual(["shell-v1"])
  })
})
