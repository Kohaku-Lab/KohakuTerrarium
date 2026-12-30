import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"
import { ref } from "vue"

const { session, prices, getSubagentUsage } = vi.hoisted(() => ({
  session: {},
  prices: {},
  getSubagentUsage: vi.fn(),
}))
vi.mock("@/features/session/model/sessionContext", () => ({ useSessionV2: () => session }))
vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  settingsAPI: { getModelPrice: async (model) => prices[model] },
  sessionAPI: { getSubagentUsage },
}))

import { useChatStore } from "@/features/chat/store/chat"
import CostSection from "@/features/session/settings/CostSection.vue"
import { noCost } from "@/platform/cost/cost"
import { _resetModelPricesForTests } from "@/platform/cost/modelPrice"

const cost = (fields) => ({ ...noCost(), ...fields })

beforeEach(() => {
  setActivePinia(createPinia())
  _resetModelPricesForTests()
  getSubagentUsage.mockReset().mockRejectedValue(new Error("not found"))
  prices["codex/gpt-6-sol"] = {
    price: { input: 2, cached: 0.2, output: 10 },
    subscription: true,
    read_on: "2026-12-23",
  }
  prices["local/mine"] = { price: null, subscription: false, read_on: "" }
})

async function show(tokenUsage, models, subagentUsageByJob = {}) {
  session.chat = useChatStore()
  Object.assign(session.chat, {
    tokenUsage,
    subagentUsageByJob,
    modelByTab: Object.fromEntries(Object.entries(models).map(([k, v]) => [k, { llmName: v }])),
  })
  session.instance = ref({ session_id: "s1" })
  session.sessionId = ref("graph_1")
  const wrapper = mount(CostSection)
  await flushPromises()
  return wrapper
}

const used = (fields) => ({
  prompt: 100,
  completion: 10,
  cached: 0,
  total: 110,
  cost: cost(fields),
})

it("shows each conversation with its rates, who pays, and the sub-agents beside them", async () => {
  const wrapper = await show(
    {
      ann: used({ cost_usd: 2, covered_usd: 2, covered_tokens: 110 }),
      bob: used({ unpriced_tokens: 110 }),
      idle: { prompt: 0, completion: 0, total: 0 },
    },
    { ann: "codex/gpt-6-sol", bob: "local/mine" },
    { "ann:j1": used({ cost_usd: 0.25 }), "ann:j2": used({ cost_usd: 0.5 }) },
  )
  const [ann, bob, children, ...rest] = wrapper
    .findAll("[data-test='cost-row']")
    .map((r) => r.text())
  expect(rest).toEqual([])
  expect(ann).toContain("codex/gpt-6-sol: $2 in, $0.2 cached, $10 out per million tokens")
  expect(ann).toMatch(/Part of your subscription.*\$2\.0000 if paid by API/s)
  expect(bob).toContain("local/mine: price unknown")
  expect(bob).toContain("Price unknown")
  expect(children).toMatch(/Sub-agents.*\$0\.7500/s)
  expect(wrapper.text()).toContain("read on 2026-12-23")
  const total = wrapper.find("[data-test='cost-total']").text()
  expect(total).toMatch(/\$0\.7500.*Subscription: \$2\.0000.*No known price for 110 tokens/s)
})

it("takes the sub-agents of the whole session from the server, which saw more than this page", async () => {
  getSubagentUsage.mockResolvedValue({
    totals: {
      subagents: {
        tokens: { prompt: 900, completion: 100, cached: 0 },
        ...cost({ cost_usd: 1.5 }),
      },
    },
  })
  const wrapper = await show(
    { ann: used({ cost_usd: 1 }) },
    { ann: "codex/gpt-6-sol" },
    { "ann:j": used({ cost_usd: 0.25 }) },
  )
  expect(getSubagentUsage).toHaveBeenCalledWith("s1")
  expect(wrapper.findAll("[data-test='cost-row']")[1].text()).toContain("$1.5000")
  expect(wrapper.find("[data-test='cost-total']").text()).toContain("$2.5000")
})

it("shows pictures that came with no tokens, those of the server when it saw more", async () => {
  const painted = (n) => ({
    ...used({ cost_usd: n, pictures: n }),
    prompt: 0,
    completion: 0,
    total: 0,
  })
  const wrapper = await show({}, {}, { "ann:p1": painted(1) })
  const row = wrapper.find("[data-test='cost-row']")
  expect(row.text()).toMatch(/\$1\.0000.*1 picture/s)
  expect(row.text()).not.toContain("0 in")

  setActivePinia(createPinia())
  const { cost: all } = painted(3)
  getSubagentUsage.mockResolvedValue({ totals: { subagents: { tokens: {}, ...all } } })
  const later = await show({}, {}, { "bob:p1": painted(1) })
  expect(later.find("[data-test='cost-total']").text()).toContain("3 pictures")
})

it("shows no amount before anything was used", async () => {
  const wrapper = await show({}, {})
  expect(wrapper.find("[data-test='cost-total']").text()).toContain("—")
  expect(wrapper.text()).toContain("No tokens spent yet.")
})
