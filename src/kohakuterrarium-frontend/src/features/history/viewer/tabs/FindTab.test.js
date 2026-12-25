import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import FindTab from "@/features/history/viewer/tabs/FindTab.vue"
import { useChatStore } from "@/features/chat/store/chat"
import { useSessionDetailStore } from "@/features/history/store/sessionDetail"
import { sessionAPI } from "@/platform/api/api"

const router = vi.hoisted(() => ({ replace: vi.fn() }))
vi.mock("vue-router", () => ({
  useRoute: () => ({ query: {} }),
  useRouter: () => router,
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

async function searched(search, prepare = async () => ({})) {
  vi.spyOn(sessionAPI, "getIndexStatus").mockResolvedValue({ indexed: true })
  vi.spyOn(sessionAPI, "searchHistory").mockImplementation(search)
  vi.spyOn(sessionAPI, "prepareSearch").mockImplementation(prepare)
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

it("says beside the results why the search went by words only", async () => {
  setActivePinia(createPinia())
  const why = "No key for my.host is saved.\nSet the environment variable MY_KEY."
  const warning = `Embedding unavailable; using keyword search: ${why}`
  const tab = await searched(async () => ({ results: [hit("user")], warning }))
  expect(tab.text()).toContain("hit user")
  const said = tab.get("[data-test=search-reading]").text()
  expect(said).toMatch(/No key for my\.host is saved[\s\S]*variable MY_KEY\./)
})

it("goes to the place in the conversation, to the trace by its own button or without one", async () => {
  setActivePinia(createPinia())
  const results = [
    { ...hit("tool_call"), round: 7, content: "grep: pattern=lantern", tool_name: "grep" },
    { ...hit("text"), agent: "a:attached:b:1", round: 3 },
  ]
  const tab = await searched(async () => ({ results }))
  const detail = useSessionDetailStore()
  detail.targets = ["a"]
  await flushPromises()
  const chat = useChatStore("session:s1")
  const [talk, attached] = tab.findAll("[data-test=find-result]")
  expect(tab.findAll("[data-test=find-trace]")).toHaveLength(1)

  await talk.trigger("click")
  expect(detail.activeTab).toBe("conv")
  expect(chat.landing).toMatchObject({
    tab: "a",
    said: { turn: 7, tool: "grep", words: ["lantern"] },
  })
  chat.landing = null

  await tab.get("[data-test=find-trace]").trigger("click")
  expect(detail.activeTab).toBe("trace")
  expect(router.replace.mock.lastCall[0].query).toMatchObject({ tab: "trace", turn: 7 })
  await attached.trigger("click")
  expect(router.replace.mock.lastCall[0].query).toMatchObject({ tab: "trace", turn: 3 })
  expect(chat.landing).toBeNull()
})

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

  describe("in a long session that is still being read", () => {
    beforeEach(() => vi.useFakeTimers())
    afterEach(() => vi.useRealTimers())

    // Reading ends with the third request; ``early`` is found before that.
    const longSession = (early) => {
      let asked = 0
      const reading = () => (asked < 3 ? { done: asked * 100, total: 300 } : null)
      return [
        async () => {
          const left = reading()
          return left
            ? { results: early.map(hit), reading: left }
            : { results: [...early, "tool_result"].map(hit) }
        },
        async () => {
          asked++
          return reading() || {}
        },
      ]
    }

    it("never says that nothing matches before all is read", async () => {
      const tab = await searched(...longSession([]))
      expect(tab.find("[data-test=search-reading]").text()).toContain("33%")
      expect(tab.text()).not.toContain("No matches")
      await vi.advanceTimersByTimeAsync(5000)
      expect(tab.text()).toContain("hit tool_result")
      expect(tab.find("[data-test=search-reading]").exists()).toBe(false)
    })

    it("shows what is found so far, and all of it at the end", async () => {
      const tab = await searched(...longSession(["user"]))
      expect(tab.text()).toContain("hit user")
      expect(tab.find("[data-test=search-reading]").exists()).toBe(true)
      await vi.advanceTimersByTimeAsync(5000)
      expect(tab.text()).toContain("hit user")
      expect(tab.text()).toContain("hit tool_result")
    })

    it("keeps what the words found until the model has seen all", async () => {
      const answers = [
        { results: [hit("user")], meaning: { done: 0, total: 4 } },
        { results: [hit("text")], meaning: { done: 2, total: 4 } },
        { results: [hit("user"), hit("tool_result")] },
      ]
      const tab = await searched(async () => answers.shift())
      expect(tab.text()).toContain("hit user")
      expect(tab.find("[data-test=search-reading]").text()).toContain("0%")
      await vi.advanceTimersByTimeAsync(1000)
      expect(tab.find("[data-test=search-reading]").text()).toContain("50%")
      expect(tab.text()).toContain("hit user")
      expect(tab.text()).not.toContain("hit text")
      await vi.advanceTimersByTimeAsync(20000)
      expect(tab.text()).toContain("hit tool_result")
      expect(tab.find("[data-test=search-reading]").exists()).toBe(false)
      expect(answers).toEqual([])
    })

    it("stops asking when the page is left", async () => {
      const tab = await searched(...longSession([]))
      tab.unmount()
      const before = sessionAPI.prepareSearch.mock.calls.length
      await vi.advanceTimersByTimeAsync(5000)
      expect(sessionAPI.prepareSearch.mock.calls.length).toBe(before)
    })
  })
})
