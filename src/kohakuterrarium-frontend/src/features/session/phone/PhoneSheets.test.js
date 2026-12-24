import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/device/useDensity", () => ({
  useDensity: () => ({ isCompact: { value: true } }),
}))
vi.mock("@/platform/api/api", () => ({
  configAPI: { getModels: vi.fn(async () => []) },
  terrariumAPI: { startCreature: vi.fn(), stopCreature: vi.fn(), switchCreatureModel: vi.fn() },
}))

import PhoneAgentSheet from "./PhoneAgentSheet.vue"
import { mountInSession, phoneChat } from "@/features/session/testing/phoneHost"
import { terrariumAPI } from "@/platform/api/api"

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  vi.clearAllMocks()
})

describe("PhoneAgentSheet", () => {
  it("shows one agent, stops it, opens its model sheet and its chat", async () => {
    const { wrapper, ctx, chat } = mountInSession(PhoneAgentSheet, {
      props: { name: "worker" },
      tab: "status",
    })
    expect(wrapper.find("[data-test='phone-agent-model']").text()).toContain("gpt-5")
    await wrapper.find("[data-test='phone-agent-stop']").trigger("click")
    await flushPromises()
    expect(terrariumAPI.stopCreature).toHaveBeenCalledWith("g1", "worker")
    await wrapper.find("[data-test='phone-agent-model']").trigger("click")
    expect(ctx.sheet.value).toEqual({ kind: "model", payload: { agent: "worker" } })
    await wrapper.find("[data-test='phone-agent-chat']").trigger("click")
    expect(chat.activeTab).toBe("worker")
    expect(ctx.tab.value).toBe("chat")
    expect(ctx.sheet.value).toBeNull()
  })

  it("says whether the creature works, is idle or stopped, not merely that it is loaded", () => {
    const state = (extra) =>
      mountInSession(PhoneAgentSheet, { props: { name: "worker" }, ...extra })
        .wrapper.find("[data-test='phone-agent-state']")
        .text()
    expect(state()).toBe("idle")
    expect(state({ chat: phoneChat({ processingByTab: { worker: true } }) })).toBe("working")
    const creatures = [{ name: "worker", status: "stopped", running: false }]
    expect(state({ instance: { id: "g1", graph_id: "g1", creatures, channels: [] } })).toBe(
      "stopped",
    )
  })
})
