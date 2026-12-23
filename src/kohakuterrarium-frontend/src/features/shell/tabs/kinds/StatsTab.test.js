import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const { counters, gauges } = vi.hoisted(() => ({ counters: {}, gauges: {} }))
vi.mock("@/platform/api/api", async (original) => {
  const real = await original()
  return { ...real, statsAPI: { ...real.statsAPI, metrics: async () => ({ counters, gauges }) } }
})

import StatsTab from "@/features/shell/tabs/kinds/StatsTab.vue"

beforeEach(() => setActivePinia(createPinia()))

it("shows what each model used and cost since the start, and all of them together", async () => {
  counters.tokens_total = {
    "codex|gpt-6-sol|prompt": 1000,
    "anthropic|opus|prompt": 500,
    "local|mine|prompt": 90,
  }
  counters.cost_total = {
    "codex|gpt-6-sol|cost_usd": 2,
    "codex|gpt-6-sol|covered_usd": 2,
    "codex|gpt-6-sol|covered_tokens": 1000,
    "anthropic|opus|cost_usd": 0.5,
    "local|mine|unpriced_tokens": 90,
  }
  const wrapper = mount(StatsTab, { props: { tab: {} } })
  await flushPromises()
  const cells = wrapper.findAll("[data-test='cost-short']").map((cell) => cell.text())
  expect(cells).toEqual(["$2.000", "$0.500", "—"])
  const total = wrapper.find("[data-test='stats-cost']").text()
  expect(total).toMatch(/\$0\.5000.*Subscription: \$2\.0000.*No known price for 90 tokens/s)
})

it("tells how many tools and sub-agents the server runs", async () => {
  gauges.jobs_running = 3
  const wrapper = mount(StatsTab, { props: { tab: {} } })
  await flushPromises()
  expect(wrapper.find("[data-test='stats-jobs']").text()).toContain("3")
})
