import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import TraceEventRow from "./TraceEventRow.vue"

function row(event) {
  return mount(TraceEventRow, { props: { event } })
}

beforeEach(() => setActivePinia(createPinia()))

describe("TraceEventRow sub-agent model identity", () => {
  it("shows the canonical selector before the effective model", () => {
    const wrapper = row({
      type: "subagent_call",
      name: "explore",
      llm_name: "anthropic/worker@reasoning=high",
      model: "claude-actual",
    })
    expect(wrapper.text()).toContain("explore · anthropic/worker@reasoning=high")
    expect(wrapper.text()).not.toContain("claude-actual")
  })

  it("falls back to the effective model and omits an empty identity", () => {
    expect(row({ type: "subagent_call", name: "explore", model: "raw-worker" }).text()).toContain(
      "explore · raw-worker",
    )
    expect(row({ type: "subagent_call", name: "explore" }).text()).toContain("explore")
  })

  it("says the tokens of an event, and the cached ones only where there are some", () => {
    const usage = { type: "token_usage", prompt_tokens: 1200, completion_tokens: 30 }
    expect(row(usage).text()).toContain("1.2K in, 30 out")
    expect(row(usage).text()).not.toContain("cached")
    expect(row({ ...usage, cached_tokens: 900 }).text()).toContain(
      "1.2K in (900 of it cached), 30 out",
    )
  })

  it("names the hooks a turn's summed timings are of", () => {
    const hooks = [
      { plugin: "computer", hook: "pre_llm_call", count: 3 },
      { plugin: "persistent", hook: "on_event", count: 1 },
    ]
    const text = row({ type: "plugin_hook_timing", hooks, duration_ms: 2 }).text()
    expect(text).toContain("computer pre_llm_call ×3, persistent on_event ×1")
  })
})
