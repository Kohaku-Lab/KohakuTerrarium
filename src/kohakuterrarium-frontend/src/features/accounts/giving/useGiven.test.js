import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { effectScope } from "vue"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ given: [], changed: null }))
vi.mock("@/features/accounts/giving/givenApi", () => ({
  givenAPI: {
    people: async () => ["tom"],
    list: async () => structuredClone(server.given),
    async seen(ids) {
      for (const one of server.given) one.seen ||= ids.includes(one.id)
    },
  },
}))
vi.mock("@/platform/ws/serverChanges/useServerChanged", () => ({
  followKinds: (_kinds, read) => {
    server.changed = read
    return () => (server.changed = null)
  },
}))

import { useNotificationsStore } from "@/features/attention/store/notifications"
import { useGivenStore } from "@/features/accounts/giving/given"
import { useGiven } from "@/features/accounts/giving/useGiven"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useAuthStore } from "@/platform/hosts/auth"

const copy = (id, more) => ({
  id,
  kind: "session",
  session: `alice_${id}`,
  title: `Copy ${id}`,
  by: "tom",
  seen: false,
  ...more,
})
const toasts = () => useNotificationsStore().toasts
let scope

async function signIn(user) {
  const auth = useAuthStore()
  auth.capabilitiesByHost = { _same_origin: { multi_user: { enabled: true } } }
  auth.sameOriginUser = user
  await flushPromises()
}

beforeEach(async () => {
  setActivePinia(createPinia())
  server.given = [copy("a", { seen: true }), copy("b")]
  scope = effectScope()
  scope.run(useGiven)
  await flushPromises()
})
afterEach(() => scope.stop())

it("tells of what came while the user was away, until they open or close it", async () => {
  expect(toasts()).toEqual([])
  await signIn({ id: 1 })
  expect(toasts().map((one) => one.body)).toEqual(["Copy b"])

  const pearl = { kind: "pearl", creature: "alice", pearl: "p1" }
  server.given.unshift(copy("c", pearl))
  await server.changed()
  await flushPromises()
  expect(toasts().map((one) => one.body)).toEqual(["Copy b", "Copy c"])

  const [first, second] = toasts()
  second.actions[0].run()
  useNotificationsStore().dismiss(second.id)
  expect(useTabsStore().activeTab.id).toBe("pearl:alice_c/alice/p1")
  useNotificationsStore().dismiss(first.id)
  await flushPromises()
  expect(server.given.every((one) => one.seen)).toBe(true)
})

it("does not tell of a copy whose tab is open, and calls it seen", async () => {
  const pearl = copy("p", { kind: "pearl", creature: "alice", pearl: "p1" })
  server.given = [pearl, copy("s"), copy("other")]
  const tabs = useTabsStore()
  // As after a tap on their notifications, before the page knows of any copy.
  tabs.openTab({ kind: "session-viewer", id: "session:alice_s", name: "alice_s" })
  tabs.openTab({ kind: "pearl", id: "pearl:alice_p/alice/p1" })
  await signIn({ id: 1 })
  expect(toasts().map((one) => one.body)).toEqual(["Copy other"])
  expect(server.given.map((one) => one.seen)).toEqual([true, true, false])
})

it("shows nothing of one account to the next, and calls nothing seen", async () => {
  await signIn({ id: 1 })
  expect(useGivenStore().possible).toBe(true)
  await signIn(null)
  expect(toasts()).toEqual([])
  expect(useGivenStore().possible).toBe(false)
  expect(server.given[1].seen).toBe(false)
})
