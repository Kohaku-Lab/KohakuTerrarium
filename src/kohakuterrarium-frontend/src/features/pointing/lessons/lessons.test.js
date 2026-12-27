import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { defineComponent, h, ref } from "vue"

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }))
vi.mock("@/platform/api/api", () => ({ default: api }))

import { kept } from "./kept"
import { showLesson } from "./lessons"
import LessonQuestion from "./LessonQuestion.vue"
import { useLesson } from "./useLesson"
import { end, step } from "@/features/pointing/pointing"
import { useInstancesStore } from "@/state/sessions/instances"
import { useTabsStore } from "@/state/tabs/tabs"
import { setup } from "@/state/setup/state"

const busy = ref(false)
const Page = defineComponent(() => {
  useLesson("graph", { busy })
  return () => h("button", { "data-control": "graph.add-creature" })
})
const Asking = defineComponent(
  () => () =>
    h("div", [
      h(LessonQuestion, { id: "studio", busy: busy.value }),
      h("div", { "data-control": "studio.sentence" }, [h("textarea")]),
    ]),
)

let page

async function open({ isNew = true, seen = [], begins = true, on = Page } = {}) {
  api.get.mockResolvedValue({ data: { new: isNew, way: "creature", seen } })
  api.post.mockResolvedValue({ data: { begins } })
  page = mount(on, { attachTo: document.body })
  await vi.advanceTimersByTimeAsync(3000)
  await flushPromises()
}

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
  vi.clearAllMocks()
  Object.assign(kept, { of: "", isNew: false, way: "", seen: [], loaded: false })
  useInstancesStore().list = [{ id: "s", creatures: [{}] }]
  setup.view = { audience: "owner", connected: true, needed: false }
  busy.value = false
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockReturnValue({ width: 100, height: 30 })
})
afterEach(() => {
  page?.unmount()
  end()
  vi.useRealTimers()
  vi.restoreAllMocks()
})

it("opens once for somebody new", async () => {
  await open()
  expect(step.value?.control).toBe("graph.add-creature")
  end()
  await vi.advanceTimersByTimeAsync(5000)
  expect(step.value).toBeFalsy()
})

it.each([
  ["who had sessions before", { isNew: false }],
  ["who saw it on another device", { seen: ["graph"] }],
  ["whose other device is just showing it", { begins: false }],
])("does not open by itself for somebody %s", async (_, known) => {
  await open(known)
  expect(step.value).toBeFalsy()
})

it("waits while something goes on in the page", async () => {
  busy.value = true
  await open()
  expect(step.value).toBeFalsy()
  busy.value = false
  await vi.advanceTimersByTimeAsync(3000)
  expect(step.value?.control).toBe("graph.add-creature")
})

it.each([
  [2, "", "session.add-channel"],
  [1, "two", undefined],
])("knows of a team that was never opened here: %i creatures", async (count, lacking, control) => {
  const store = useInstancesStore()
  store.list = [{ id: "s", creatures: [], creature_count: count }]
  vi.spyOn(store, "fetchAll").mockResolvedValue()
  expect(await showLesson("channels")).toBe(lacking)
  expect(step.value?.control).toBe(control)
})

const question = () => page.find("[data-test=lesson-ask-studio]")

it.each([
  ["yes", "studio.sentence"],
  ["no", undefined],
])("asks somebody new first, and takes %s for good", async (answer, control) => {
  await open({ on: Asking })
  expect(step.value).toBeFalsy()
  await question().find(`[data-test=lesson-ask-studio-${answer}]`).trigger("click")
  await flushPromises()
  expect(step.value?.control).toBe(control)
  end()
  await flushPromises()
  expect(question().exists()).toBe(false)
  expect(api.post).toHaveBeenCalledWith("/lessons/studio", { by_itself: false })
})

it.each([
  ["had sessions before", { isNew: false }],
  ["answered on another device", { seen: ["studio"] }],
  ["has made something there", {}, true],
])("does not ask somebody who %s", async (_, known, made = false) => {
  busy.value = made
  await open({ ...known, on: Asking })
  expect(question().exists()).toBe(false)
})

it("begins with what the page shows already, and does not leave the page", async () => {
  const Canvas = defineComponent(() => () => h("button", { "data-control": "canvas.point" }))
  page = mount(Canvas, { attachTo: document.body })
  const before = useTabsStore().activeTab
  expect(await showLesson("canvas")).toBe("")
  expect(step.value.control).toBe("canvas.point")
  expect(useTabsStore().activeTab).toBe(before)
})
