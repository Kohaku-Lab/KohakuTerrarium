/** One count of what a session used and cost, in every place that shows it. */

import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { nextTick } from "vue"

const { getSubagentUsage } = vi.hoisted(() => ({ getSubagentUsage: vi.fn() }))
vi.mock("@/platform/api/api", async (original) => {
  const real = await original()
  return { ...real, sessionAPI: { ...real.sessionAPI, getSubagentUsage } }
})

import { useChatStore } from "@/features/chat/store/chat"
import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"
import UsageWidget from "@/features/session/dock/widgets/UsageWidget.vue"
import CostSection from "@/features/session/settings/CostSection.vue"
import LeftCreatures from "@/features/session/status/LeftCreatures.vue"
import UsageCard from "@/features/session/status/UsageCard.vue"
import { mountInSession, PHONE_INSTANCE } from "@/features/session/testing/phoneHost"
import { useTabsStore } from "@/state/tabs/tabs"
import { noCost } from "@/platform/cost/cost"

const used = (prompt, cost_usd) => ({
  prompt,
  completion: 0,
  cached: 0,
  total: prompt,
  cost: { ...noCost(), cost_usd },
})
const saved = (prompt, cost_usd) => ({
  totals: { subagents: { tokens: { prompt }, ...noCost(), cost_usd } },
})
const instance = { ...PHONE_INSTANCE, session_id: "s1" }
let chat

beforeEach(() => {
  setActivePinia(createPinia())
  getSubagentUsage.mockReset().mockResolvedValue(saved(900, 1.5))
  chat = useChatStore()
  chat.sessionInfo.sessionId = "s1"
  chat.tokenUsage = { root: used(100, 1) }
  // What the loaded part of the history shows of the sub-agents.
  chat.subagentUsageByJob = { "lead:j": used(50, 0.25) }
})
afterEach(() => vi.useRealTimers())

const PLACES = [
  [UsageWidget, "usage-cost"],
  [UsageCard, "usage-cost"],
  [CostSection, "cost-total"],
]

it("says the same amount in every place, with all sub-agents after a reload, for one question", async () => {
  const shown = PLACES.map(([place, name]) => {
    const { wrapper } = mountInSession(place, { chat, instance })
    return () => wrapper.find(`[data-test='${name}']`).text()
  })
  for (const text of shown) expect(text()).toContain("$1.2500")
  await flushPromises()
  for (const text of shown) expect(text()).toContain("$2.5000")
  expect(chat.sessionTokenTotals.total).toBe(1000)
  expect(getSubagentUsage.mock.calls).toEqual([["s1"]])
})

it("counts a creature that left once, everywhere, and opens its conversation", async () => {
  const gone = { name: "gone", tokens: { prompt: 5000 }, ...noCost(), cost_usd: 3 }
  // Another one of this name was removed on the machine "desk" and used nothing.
  const there = {
    ...noCost(),
    name: "gone@far",
    shown: "gone",
    node_id: "desk",
    tokens: { prompt: 0 },
  }
  getSubagentUsage.mockResolvedValue({ ...saved(900, 1.5), left: [gone, there] })
  // What this page saw of it before it left.
  chat.tokenUsage.gone = used(4000, 2.5)
  const places = PLACES.map(([place]) => mountInSession(place, { chat, instance }).wrapper)
  const { wrapper } = mountInSession(LeftCreatures, { chat, instance })
  await flushPromises()
  expect(chat.sessionTokenTotals.total).toBe(6000)
  for (const place of places) expect(place.text()).toContain("$5.5000")
  expect(wrapper.find("[data-test='status-left-gone@far']").text()).toContain("gone (2)")
  await wrapper.find("[data-test='status-left-gone']").trigger("click")
  expect(useTabsStore().byId["session:s1"].kind).toBe("session-viewer")
  expect(useChatStore("session:s1").landing.tab).toBe("gone")
  expect(useSessionDetailStore("s1").activeTab).toBe("conv")
})

it("asks again once a sub-agent used more, and shows what is seen here meanwhile", async () => {
  vi.useFakeTimers()
  const { wrapper } = mountInSession(UsageWidget, { chat, instance })
  await flushPromises()
  chat.subagentUsageByJob["lead:k"] = used(2000, 4)
  await nextTick()
  expect(wrapper.text()).toContain("$5.2500")
  getSubagentUsage.mockResolvedValue(saved(2900, 5.75))
  await vi.advanceTimersByTimeAsync(3000)
  expect(getSubagentUsage).toHaveBeenCalledTimes(2)
  expect(wrapper.text()).toContain("$6.7500")
})

it("gives side conversations a row of their own, by the jobs seen here and by the server", async () => {
  let answer
  getSubagentUsage.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)))
  chat.subagentUsageByJob = { "lead:j": used(50, 0.25), "lead:agent_fork_1a:1": used(20, 0.5) }
  const { wrapper } = mountInSession(CostSection, { chat, instance })
  const costs = () => wrapper.findAll("[data-test='cost-row']").map((row) => row.text())
  await flushPromises()
  expect(costs()).toHaveLength(3)
  expect(costs()[1]).toContain("$0.2500")
  expect(costs()[2]).toMatch(/\/btw.*\$0\.5000/s)
  const { totals } = saved(900, 1.5)
  const side_conversations = { tokens: { prompt: 300 }, ...noCost(), cost_usd: 1 }
  answer({ totals: { ...totals, side_conversations } })
  await flushPromises()
  expect(costs()[1]).toContain("$0.5000")
  expect(costs()[2]).toMatch(/\/btw.*\$1\.0000/s)
  expect(wrapper.find("[data-test='cost-total']").text()).toContain("$2.5000")
})

it("does not give a session the sub-agents of the one shown before", async () => {
  let answer
  getSubagentUsage.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)))
  mountInSession(UsageWidget, { chat, instance })
  chat._instanceGeneration++
  answer(saved(7000, 9))
  await flushPromises()
  expect(chat.sessionTokenTotals.total).toBe(1000)
})

it("keeps the sub-agents seen here when the server cannot say", async () => {
  getSubagentUsage.mockRejectedValue(new Error("away"))
  const { wrapper } = mountInSession(UsageWidget, { chat, instance })
  await flushPromises()
  expect(wrapper.text()).toContain("$1.2500")
})
