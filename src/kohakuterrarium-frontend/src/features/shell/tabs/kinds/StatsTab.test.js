import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const { counters, gauges, answers } = vi.hoisted(() => ({ counters: {}, gauges: {}, answers: {} }))
vi.mock("@/platform/api/api", async (original) => {
  const real = await original()
  return {
    ...real,
    statsAPI: {
      ...real.statsAPI,
      metrics: async () => ({ counters, gauges }),
      sessionStats: async () => answers.sessions ?? {},
    },
    settingsAPI: {
      ...real.settingsAPI,
      getBackends: async () => answers.backends ?? [],
      getKeys: async () => answers.keys ?? [],
    },
  }
})

import Metric from "@/design/Metric.vue"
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

it("calls a provider ready only when it has a key", async () => {
  const names = ["saved", "from-env", "none"]
  answers.backends = names.map((name) => ({ name, api_key_env: `${name}_KEY` }))
  answers.keys = {
    providers: [
      { provider: "saved", has_key: true, available: true, masked_key: "sk…1" },
      { provider: "from-env", has_key: false, available: true, masked_key: "" },
      { provider: "none", has_key: false, available: false, masked_key: "" },
    ],
  }
  const wrapper = mount(StatsTab, { props: { tab: {} } })
  await flushPromises()
  const states = wrapper.findAll("[data-test^='stats-provider-']").map((row) => row.text())
  expect(states.map((text) => /ready/.test(text))).toEqual([true, true, false])
  expect(states[2]).toContain("none_KEY")
})

it("counts what runs once, and the other sessions by where they stand", async () => {
  answers.sessions = {
    count: 10,
    by_status: { stopped: 6, running: 3, crashed: 1 },
    by_recency: { "1d": 4, "7d": 3, "30d": 2, older: 1 },
  }
  const wrapper = mount(StatsTab, { props: { tab: {} } })
  await flushPromises()
  expect(wrapper.get("[data-test='stats-running']").text()).toContain("3")
  const metrics = wrapper.get("[data-test='stats-sessions']").findAllComponents(Metric)
  expect(metrics.map((metric) => metric.props("value"))).toEqual(["10", "1", "6", "1"])
})
