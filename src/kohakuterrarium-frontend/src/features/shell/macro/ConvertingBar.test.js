import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import ConvertingBar from "./ConvertingBar.vue"
import {
  clearResumeProgress,
  expectConversion,
  setResumeProgress,
} from "@/platform/api/resumeProgress"

const converting = vi.hoisted(() => vi.fn())
vi.mock("@/platform/api/api", async (original) => {
  const real = await original()
  return { ...real, sessionAPI: { ...real.sessionAPI, converting } }
})

const far = (bar) => bar.findAll("[data-test=converting-far]").map((one) => one.text())

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
})
afterEach(() => {
  clearResumeProgress("s1")
  vi.useRealTimers()
})

it("follows what this page resumes: at once, forward only, with the time that passes", async () => {
  converting.mockResolvedValue([])
  const bar = mount(ConvertingBar)
  expectConversion("s1", "Reef")
  await vi.advanceTimersByTimeAsync(100)
  // One that is over at once is not shown.
  expect(far(bar)).toEqual([])
  await vi.advanceTimersByTimeAsync(900)
  expect(far(bar)).toEqual(["0% · 0:01"])
  expect(bar.text()).toContain("Reef")
  setResumeProgress("s1", { phase: "migrating", converts: true, done: 60, total: 100, seconds: 1 })
  setResumeProgress("s1", { phase: "opening", converts: false, done: null, total: null })
  await vi.advanceTimersByTimeAsync(60_000)
  expect(far(bar)).toEqual(["60% · 1:01"])
  setResumeProgress("s1", { phase: "loading", converts: false, done: null, total: null })
  await vi.advanceTimersByTimeAsync(0)
  expect(far(bar)).toEqual([])
  bar.unmount()
})

it("shows what another window or device converts, until the server says that it is over", async () => {
  const row = { name: "s2", title: "Kelp", phase: "migrating", done: 40, total: 100, seconds: 83 }
  converting.mockResolvedValue([row])
  const bar = mount(ConvertingBar)
  await vi.advanceTimersByTimeAsync(300)
  expect(far(bar)).toEqual(["40% · 1:23"])
  expect(bar.text()).toContain("Kelp")
  converting.mockResolvedValue([])
  await vi.advanceTimersByTimeAsync(1500)
  expect(far(bar)).toEqual([])
  bar.unmount()
})
