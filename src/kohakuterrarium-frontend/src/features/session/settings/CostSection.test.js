import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"
import { reactive } from "vue"

const { session, prices } = vi.hoisted(() => ({ session: {}, prices: {} }))
vi.mock("@/features/session/model/sessionContext", () => ({ useSessionV2: () => session }))
vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  settingsAPI: { getModelPrice: async (model) => prices[model] },
}))

import CostSection from "@/features/session/settings/CostSection.vue"
import { noCost, sumCosts } from "@/platform/cost/cost"
import { clearModelPrices } from "@/platform/cost/modelPrice"

const cost = (fields) => ({ ...noCost(), ...fields })

beforeEach(() => {
  setActivePinia(createPinia())
  clearModelPrices()
  prices["codex/gpt-6-sol"] = {
    price: { input: 2, cached: 0.2, output: 10 },
    subscription: true,
    read_on: "2026-12-23",
  }
  prices["local/mine"] = { price: null, subscription: false, read_on: "" }
})

async function show(tokenUsage, models, subagentUsageByJob = {}) {
  const all = [...Object.values(tokenUsage), ...Object.values(subagentUsageByJob)]
  session.chat = reactive({
    tokenUsage,
    subagentUsageByJob,
    modelByTab: Object.fromEntries(Object.entries(models).map(([k, v]) => [k, { llmName: v }])),
    sessionTokenTotals: {
      prompt: 0,
      completion: 0,
      cached: 0,
      cost: sumCosts(all.map((u) => u.cost)),
    },
  })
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
  expect(ann).toMatch(/Part of your subscription.*\$2\.0000 by API/s)
  expect(bob).toContain("local/mine: price unknown")
  expect(bob).toContain("Price unknown")
  expect(children).toMatch(/Sub-agents.*\$0\.7500/s)
  expect(wrapper.text()).toContain("read on 2026-12-23")
  const total = wrapper.find("[data-test='cost-total']").text()
  expect(total).toMatch(/\$0\.7500.*Part of your subscription.*No known price for 110 tokens/s)
})

it("shows no amount before anything was used", async () => {
  const wrapper = await show({}, {})
  expect(wrapper.find("[data-test='cost-total']").text()).toContain("—")
  expect(wrapper.text()).toContain("No tokens spent yet.")
})
