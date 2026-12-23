import { flushPromises, mount } from "@vue/test-utils"
import ElementPlus from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

const { gems, files } = vi.hoisted(() => ({
  gems: {},
  files: { readBlob: vi.fn(async () => "x") },
}))
vi.mock("@/features/gems/api", () => ({ gemsAPI: gems }))
vi.mock("@/platform/api/api", async (original) => {
  const real = await original()
  return { ...real, filesAPI: { ...real.filesAPI, ...files } }
})

import GemTab from "@/features/gems/page/GemTab.vue"
import { useGemsStore } from "@/features/gems/store/gems"
import { fakeGemsAPI, gemRow } from "@/features/gems/testing"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

const HOUR = 3600
const wake = (seq, ago, more = {}) => ({
  seq,
  started: Date.now() / 1000 - ago,
  ended: Date.now() / 1000 - ago + 60,
  why: [{ kind: "look", text: "" }],
  outcome: "done",
  nothing: true,
  error: "",
  said: "",
  did: [],
  ...more,
})

let wrapper
async function open() {
  wrapper = mount(GemTab, {
    props: { tab: { kind: "gem", id: "gem:ruby" } },
    global: { plugins: [ElementPlus] },
  })
  await flushPromises()
}
const part = (name) => wrapper.find(`[data-test="${name}"]`)

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  Object.assign(gems, fakeGemsAPI())
})
afterEach(() => wrapper.unmount())

it("shows the diary: results first seen now, quiet wakes as one line, sessions to open", async () => {
  const told = [
    { do: "started", session: "s1", title: "Fix the tests" },
    {
      do: "told",
      text: "The tests pass again.",
      result: "r1",
      files: ["D:\\code\\out\\report.pdf"],
    },
    { do: "stop", session: "s1", place: "s1/helper", at: 5 },
  ]
  gems.diary.mockResolvedValue({
    entries: [
      wake(9, 1 * HOUR, { nothing: false, did: told }),
      wake(8, 40 * 24 * HOUR),
      wake(7, 40 * 24 * HOUR + 60),
    ],
    more: false,
  })
  gems.results.mockResolvedValue([{ id: "r1", text: "The tests pass again.", opened: null }])
  await open()
  expect(part("diary-wake").text()).toContain("New")
  expect(part("diary-wake").text()).toContain("The tests pass again.")
  expect(gems.opened).toHaveBeenCalledWith("ruby", "r1")
  expect(wrapper.findAll('[data-test="diary-quiet"]')).toHaveLength(1)
  expect(part("diary-quiet").text()).toContain("Looked around 2 times")
  await part("diary-more").trigger("click")
  expect(part("diary-wake").text()).toContain("stop s1/helper")
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {})
  URL.createObjectURL = () => "blob:x"
  URL.revokeObjectURL = () => {}
  expect(part("diary-file").text()).toBe("report.pdf")
  await part("diary-file").trigger("click")
  await flushPromises()
  expect(files.readBlob).toHaveBeenCalledWith("D:\\code\\out\\report.pdf")
  expect(click).toHaveBeenCalled()
  const openTab = vi.spyOn(useTabsStore(), "openTab")
  await part("diary-session-s1").trigger("click")
  expect(openTab).toHaveBeenCalledWith(expect.objectContaining({ id: "session:s1" }))
})

it("wakes, rests and says so", async () => {
  await open()
  expect(part("gem-state").text()).toMatch(/^Wakes .* Time to look around$/)
  gems.get.mockResolvedValue(gemRow({ state: "working" }))
  await part("gem-wake").trigger("click")
  await flushPromises()
  expect(gems.wake).toHaveBeenCalledWith("ruby")
  expect(part("gem-state").text()).toBe("Working")
  gems.get.mockResolvedValue(gemRow({ state: "resting" }))
  await part("gem-rest").trigger("click")
  await flushPromises()
  expect(part("gem-state").text()).toMatch(/^Rests until/)
  await part("gem-end-rest").trigger("click")
  expect(gems.rest).toHaveBeenLastCalledWith("ruby", { end: true })
})

it("saves quiet hours and notices with the settings", async () => {
  await open()
  await part("gem-view-settings").trigger("click")
  await flushPromises()
  expect(part("gem-save").attributes("disabled")).toBeDefined()
  await part("gem-quiet_from").setValue("23:30")
  await part("gem-app-notices").trigger("click")
  await part("gem-save").trigger("click")
  const [id, draft] = gems.change.mock.calls[0]
  expect(id).toBe("ruby")
  expect(draft.settings).toMatchObject({
    quiet_from: "23:30",
    quiet_to: "08:00",
    app_notices: false,
  })
})

it("begins at the chat apps once when the setup asked for one", async () => {
  gems.chat.mockResolvedValue({
    apps: [{ name: "discord", title: "Discord", steps: ["Open it."] }],
    links: [],
  })
  useGemsStore().beginChat = "ruby"
  await open()
  await flushPromises()
  expect(part("gem-chat-connect").exists()).toBe(true)
  wrapper.unmount()
  await open()
  expect(part("gem-diary").exists()).toBe(true)
})
