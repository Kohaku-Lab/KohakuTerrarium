import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/device/useDensity", () => ({
  useDensity: () => ({ isCompact: { value: true }, isExpansive: { value: false } }),
}))
vi.mock("@/platform/api/api", () => ({
  moduleAPI: { list: vi.fn(async () => []) },
  moduleDefaultsAPI: { list: vi.fn(async () => []) },
  configAPI: { getModels: vi.fn(async () => []) },
  terrariumAPI: { startCreature: vi.fn(), stopCreature: vi.fn(), switchCreatureModel: vi.fn() },
}))
vi.mock("@/features/session/settings/EnvSection.vue", () => ({
  default: { template: "<div data-test='env-section' />" },
}))
vi.mock("@/features/session/settings/CostSection.vue", () => ({
  default: { template: "<div />" },
}))
vi.mock("@/features/session/settings/TriggersSection.vue", () => ({
  default: { template: "<div />" },
}))
vi.mock("@/features/session/settings/WorkspaceSection.vue", () => ({
  default: { template: "<div />" },
}))
vi.mock("@/features/session/settings/ExtensionsSection.vue", () => ({
  default: { template: "<div />" },
}))
import { mountInSession } from "@/features/session/testing/phoneHost"
import AgentsTable from "@/features/session/status/AgentsTable.vue"
import SettingsTab from "@/features/session/settings/SettingsTab.vue"

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})

describe("phone Settings", () => {
  it("lists the sections and opens one as a page; the model page opens a creature's model sheet", async () => {
    const { wrapper, ctx } = mountInSession(SettingsTab, { tab: "settings" })
    await flushPromises()
    expect(wrapper.findAll("[data-section]")).toHaveLength(7)
    await wrapper.find("[data-section='modules']").trigger("click")
    await flushPromises()
    expect(wrapper.find("[data-test='module-settings']").exists()).toBe(true)
    await wrapper.find("[data-test='touch-back']").trigger("click")
    await wrapper.find("[data-section='env']").trigger("click")
    expect(wrapper.find("[data-test='env-section']").exists()).toBe(true)
    await wrapper.find("[data-test='touch-back']").trigger("click")
    await wrapper.find("[data-section='model']").trigger("click")
    await flushPromises()
    const row = wrapper.find("[data-test='v2-settings-model-worker']")
    expect(row.text()).toContain("codex/gpt-5")
    expect(wrapper.find("[data-test='v2-settings-models-apply']").exists()).toBe(false)
    await row.trigger("click")
    expect(ctx.sheet.value).toEqual({ kind: "model", payload: { agent: "worker" } })
  })
})

describe("phone Status agents", () => {
  it("lists each agent as a row that opens its agent sheet", async () => {
    const { wrapper, ctx } = mountInSession(AgentsTable, { tab: "status" })
    expect(wrapper.find("table").exists()).toBe(false)
    const row = wrapper.find("[data-test='status-agent-lead']")
    expect(row.text()).toContain("codex/gpt-6@reasoning=high")
    await row.trigger("click")
    expect(ctx.sheet.value).toEqual({ kind: "agent", payload: { name: "lead" } })
  })
})
