import { flushPromises } from "@vue/test-utils"
import { afterEach, expect, it, vi } from "vitest"
import { effectScope, nextTick, ref } from "vue"

const server = vi.hoisted(() => ({ records: {}, asked: [] }))
vi.mock("@/platform/api/api", () => ({
  sessionAPI: {
    getTree: async () => ({
      nodes: Object.keys(server.records).map((id, at) => ({
        id,
        type: "attached",
        plugin: "watch",
        role: "watcher",
        started_at: at + 1,
      })),
    }),
    getEvents: async (_session, { agent, cursor, limit }) => {
      server.asked.push([agent, cursor])
      const events = server.records[agent]
        .filter((id) => id > (cursor ?? 0))
        .slice(0, limit)
        .map((event_id) => ({ event_id, agent }))
      const full = events.length === limit
      return { events, next_cursor: full ? events.at(-1).event_id : null }
    },
  },
}))

import { useBesideRuns } from "./useBesideRuns"

const scope = effectScope()
afterEach(() => {
  scope.stop()
  vi.useRealTimers()
})

it("follows the chosen record from where it is, and asks nothing while it is not shown", async () => {
  vi.useFakeTimers()
  const ids = (from, to) => Array.from({ length: to - from + 1 }, (_, at) => from + at)
  server.records = { first: ids(1, 1003), second: [2000] }
  const [session, shown] = [ref("tides"), ref(true)]
  const beside = scope.run(() => useBesideRuns(session, () => shown.value))
  await flushPromises()
  expect(beside.runs.value.map((run) => run.id)).toEqual(["second", "first"])
  expect(server.asked).toEqual([])

  beside.chosen.value = "first"
  await flushPromises()
  expect(beside.events.value).toHaveLength(1003)
  server.records.first.push(1004)
  await vi.advanceTimersByTimeAsync(5000)
  expect(beside.events.value.map((event) => event.event_id)).toEqual(ids(1, 1004))
  expect(server.asked).toEqual([
    ["first", null],
    ["first", 1000],
    ["first", 1003],
  ])

  beside.chosen.value = "second"
  await nextTick()
  await flushPromises()
  expect(beside.events.value).toEqual([{ event_id: 2000, agent: "second" }])

  shown.value = false
  await nextTick()
  const before = server.asked.length
  await vi.advanceTimersByTimeAsync(20_000)
  expect(server.asked).toHaveLength(before)
})
