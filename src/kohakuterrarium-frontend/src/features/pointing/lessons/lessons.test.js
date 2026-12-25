import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { defineComponent, h, ref } from "vue"

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }))
vi.mock("@/platform/api/api", () => ({ default: api }))

import { kept } from "./lessons"
import { useLesson } from "./useLesson"
import { end, step } from "@/features/pointing/pointing"
import { setup } from "@/features/setup/state"

const busy = ref(false)
const Page = defineComponent(() => {
  useLesson("studio", { busy })
  return () => h("div", { "data-control": "studio.sentence" }, [h("textarea")])
})

let page

async function open({ isNew = true, seen = [], begins = true } = {}) {
  api.get.mockResolvedValue({ data: { new: isNew, way: "creature", seen } })
  api.post.mockResolvedValue({ data: { begins } })
  page = mount(Page, { attachTo: document.body })
  await vi.advanceTimersByTimeAsync(3000)
  await flushPromises()
}

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
  vi.clearAllMocks()
  Object.assign(kept, { of: "", isNew: false, way: "", seen: [], loaded: false })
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
  expect(step.value?.control).toBe("studio.sentence")
  end()
  await vi.advanceTimersByTimeAsync(5000)
  expect(step.value).toBeFalsy()
})

it.each([
  ["who had sessions before", { isNew: false }],
  ["who saw it on another device", { seen: ["studio"] }],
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
  expect(step.value?.control).toBe("studio.sentence")
})
