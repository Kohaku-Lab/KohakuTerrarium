import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const error = vi.hoisted(() => vi.fn())
vi.mock("element-plus", () => ({ ElMessage: { error } }))

import { useSessionMarksStore } from "@/state/sessions/saved/sessionMarks"
import { sessionAPI } from "@/platform/api/api"

let marks
beforeEach(() => {
  setActivePinia(createPinia())
  vi.restoreAllMocks()
  error.mockReset()
  marks = useSessionMarksStore()
})

it("shows a change at once, and takes it back with a message when the server refuses", async () => {
  let refuse
  vi.spyOn(sessionAPI, "getMarks").mockResolvedValue({ pinned: ["a"], hidden: [] })
  await marks.load()
  vi.spyOn(sessionAPI, "setMarks").mockReturnValue(new Promise((_, reject) => (refuse = reject)))
  const done = marks.mark(["b", "c"], { hidden: true })
  expect([marks.isHidden("b"), marks.isHidden("c"), marks.isPinned("a")]).toEqual([
    true,
    true,
    true,
  ])
  refuse(new Error("disk full"))
  expect(await done).toBe(false)
  expect([marks.isHidden("b"), marks.isPinned("a")]).toEqual([false, true])
  expect(error.mock.lastCall[0]).toContain("disk full")
})

it("is not undone by an answer that was asked for before the change", async () => {
  let old
  vi.spyOn(sessionAPI, "getMarks").mockReturnValueOnce(new Promise((resolve) => (old = resolve)))
  const reading = marks.load()
  vi.spyOn(sessionAPI, "setMarks").mockResolvedValue({ pinned: ["a"], hidden: [] })
  await marks.mark(["a"], { pinned: true })
  old({ pinned: [], hidden: [] })
  await reading
  expect(marks.isPinned("a")).toBe(true)
})

it("has the lists read again when another device changed something, not at the first look", async () => {
  const get = vi.spyOn(sessionAPI, "getMarks").mockResolvedValue({ pinned: ["a"], hidden: [] })
  await marks.load()
  await marks.load()
  const before = marks.version
  expect(before).toBe(0)
  get.mockResolvedValue({ pinned: [], hidden: ["a"] })
  await marks.load()
  await flushPromises()
  expect(marks.version).toBeGreaterThan(before)
  expect(marks.isHidden("a")).toBe(true)
})
