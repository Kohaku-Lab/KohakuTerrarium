import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

const api = vi.hoisted(() => ({ usage: vi.fn() }))
vi.mock("@/platform/api/api", () => ({ statsAPI: api }))

import { useLocaleStore } from "@/platform/i18n/locale"

import LabCostLine from "./LabCostLine.vue"
import { AWAY_MS, lastVisit } from "./lastVisit"
import { sinceWords } from "./useUsedSince"

const used = (extra) => ({
  tokens: 1_200_000,
  cost_usd: 0,
  covered_usd: 0,
  covered_tokens: 0,
  unpriced_tokens: 0,
  ...extra,
})

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  useLocaleStore().setLocale("en")
})

describe("since when the Lab counts", () => {
  it("is the end of the visit before this one, however long this one lasts", () => {
    const friday = new Date(2026, 11, 18, 18, 0).getTime()
    lastVisit(friday)
    const monday = new Date(2026, 11, 21, 9, 0).getTime()
    expect(lastVisit(monday)).toBe(friday)
    for (let at = monday; at < monday + 2 * AWAY_MS; at += AWAY_MS / 2)
      expect(lastVisit(at)).toBe(friday)
  })

  it("is the start of today in a browser that was never here", () => {
    const now = new Date(2026, 11, 21, 9, 0).getTime()
    expect(lastVisit(now)).toBe(new Date(2026, 11, 21).getTime())
  })

  it.each([
    [new Date(2026, 11, 21), "today"],
    [new Date(2026, 11, 20, 23, 59), "yesterday"],
    [new Date(2026, 11, 18, 18, 0), "Friday"],
    [new Date(2026, 11, 14, 9, 0), "December 14"],
  ])("reads %s as %s", (at, said) => {
    expect(sinceWords(at.getTime(), "en", new Date(2026, 11, 21, 9, 0).getTime())).toBe(said)
  })
})

describe("the line at the foot of the Lab", () => {
  const line = async (extra) => {
    api.usage.mockResolvedValue({ since: new Date().toISOString(), sessions: [], ...used(extra) })
    const wrapper = mount(LabCostLine)
    await flushPromises()
    return wrapper.text()
  }

  it("names an amount only for what is billed", async () => {
    expect(await line({ cost_usd: 1.4 })).toMatch(/1\.2M tokens · \$1\.40$/)
    const plan = await line({ cost_usd: 9, covered_usd: 9, covered_tokens: 1_200_000 })
    expect(plan).toMatch(/1\.2M tokens · Part of your subscription$/)
    const both = await line({ cost_usd: 10.4, covered_usd: 9, covered_tokens: 200_000 })
    expect(both).toMatch(/\$1\.40 · the rest by your subscription$/)
    expect(await line({ unpriced_tokens: 1_200_000 })).not.toContain("$")
    expect(await line({ tokens: 0, cost_usd: 0.12, pictures: 3 })).toMatch(/\$0\.12 · 3 pictures$/)
  })

  it("is not there while nothing was used", async () => {
    expect(await line({ tokens: 0 })).toBe("")
  })
})
