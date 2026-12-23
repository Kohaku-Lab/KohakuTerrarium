import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import FindTab from "@/features/history/viewer/tabs/FindTab.vue"
import { useSessionDetailStore } from "@/features/history/store/sessionDetail"
import { sessionAPI } from "@/platform/api/api"

vi.mock("vue-router", () => ({
  useRoute: () => ({ query: {} }),
  useRouter: () => ({ replace: vi.fn() }),
}))
vi.mock("@/features/history/viewer/modals/BuildEmbeddingsModal.vue", () => ({
  default: { template: "<div />" },
}))

const hit = (block_type) => ({
  agent: "a",
  block_type,
  content: `hit ${block_type}`,
  round: 1,
  block: 1,
})

async function searched(search) {
  vi.spyOn(sessionAPI, "getIndexStatus").mockResolvedValue({ indexed: true })
  vi.spyOn(sessionAPI, "searchHistory").mockImplementation(search)
  useSessionDetailStore().name = "s1"
  const tab = mount(FindTab, {
    global: {
      stubs: {
        "el-input": {
          props: ["modelValue"],
          template: `<input :value="modelValue" @input="$emit('update:modelValue', $event.target.value)" />`,
        },
        "el-select": true,
        "el-option": true,
        "el-button": { template: "<button data-run><slot /></button>" },
      },
    },
  })
  await flushPromises()
  await tab.find("input").setValue("lantern")
  await tab.find("[data-run]").trigger("click")
  await flushPromises()
  return tab
}

const chip = (tab, name) => tab.findAll("button").find((b) => b.text() === name)

describe("FindTab event types", () => {
  beforeEach(() => setActivePinia(createPinia()))

  it("asks the server for the chosen type and for all again", async () => {
    const tab = await searched(async (_, { types }) => ({
      results: (types || ["user", "tool_result"]).map(hit),
    }))
    expect(tab.text()).toContain("hit user")
    await chip(tab, "tool").trigger("click")
    await flushPromises()
    expect(sessionAPI.searchHistory.mock.lastCall[1].types).toEqual(["tool_call", "tool_result"])
    expect(tab.text()).toContain("hit tool_call")
    expect(tab.text()).not.toContain("hit user")
    await chip(tab, "tool").trigger("click")
    await flushPromises()
    expect(sessionAPI.searchHistory.mock.lastCall[1].types).toBeUndefined()
    expect(tab.text()).toContain("hit user")
  })

  it("filters itself when an older server ignores the type", async () => {
    const tab = await searched(async () => ({ results: ["user", "text"].map(hit) }))
    await chip(tab, "text").trigger("click")
    await flushPromises()
    expect(tab.text()).toContain("hit text")
    expect(tab.text()).not.toContain("hit user")
  })

  it("drops the answer of an earlier search that comes late", async () => {
    const answers = []
    const tab = await searched(() => new Promise((resolve) => answers.push(resolve)))
    await chip(tab, "user").trigger("click")
    answers[1]({ results: [{ ...hit("user"), content: "new" }] })
    answers[0]({ results: [{ ...hit("user"), content: "late" }] })
    await flushPromises()
    expect(tab.text()).toContain("new")
    expect(tab.text()).not.toContain("late")
  })
})
