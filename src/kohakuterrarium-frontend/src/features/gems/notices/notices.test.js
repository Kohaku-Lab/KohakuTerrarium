import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

const { gems, scope } = vi.hoisted(() => ({ gems: {}, scope: { now: "here" } }))
vi.mock("@/features/gems/api", () => ({ gemsAPI: gems }))
vi.mock("@/platform/scope/runtimeScope", async (original) => ({
  ...(await original()),
  getRuntimeScope: () => scope.now,
}))

import { startNotices } from "@/features/gems/notices/notices"
import { fakeGemsAPI, gemRow } from "@/features/gems/testing"
import { subscribeAttentionEdges } from "@/features/attention/store/attention"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

const result = (id, text = id) => ({ id, at: 1, text })
let told, stops

function rings(...ringing) {
  gems.list.mockImplementation(async () => [gemRow({ ringing })])
}
async function start() {
  stops.push(startNotices())
  await flushPromises()
}
const minute = () => vi.advanceTimersByTimeAsync(60_000)

beforeEach(() => {
  vi.useFakeTimers()
  localStorage.clear()
  setActivePinia(createPinia())
  Object.assign(gems, fakeGemsAPI())
  scope.now = "here"
  told = []
  stops = [subscribeAttentionEdges((edge) => told.push(edge))]
})
afterEach(() => {
  for (const stop of stops) stop()
  vi.useRealTimers()
})

it("rings once for a result that is due after the page opened", async () => {
  rings(result("old"))
  await start()
  expect(told).toEqual([])
  rings(result("new", "**Done**: the tests pass."), result("old"))
  await minute()
  await minute()
  expect(told).toHaveLength(1)
  expect(told[0]).toMatchObject({ kind: "told", title: "Ruby", body: "Done: the tests pass." })
  const openTab = vi.spyOn(useTabsStore(), "openTab")
  told[0].open()
  expect(openTab).toHaveBeenCalledWith({ kind: "gem", id: "gem:ruby", name: "Ruby" })
})

it("says several results of one Gem together", async () => {
  rings()
  await start()
  rings(result("b"), result("a"))
  await minute()
  expect(told.map((edge) => edge.body)).toEqual(["b\nMore results: 1"])
})

it("rings in one window of the browser only", async () => {
  rings()
  await start()
  localStorage.setItem("kt.gems.rung", JSON.stringify(["ruby/a/1"]))
  rings(result("a"))
  await minute()
  expect(told).toEqual([])
})

it("does not ring for what another server had before it was opened here", async () => {
  rings()
  await start()
  scope.now = "there"
  rings(result("theirs"))
  await minute()
  expect(told).toEqual([])
})

it("does not go on asking a server without a Gem", async () => {
  await start()
  await minute()
  expect(gems.list).toHaveBeenCalledTimes(1)
})
