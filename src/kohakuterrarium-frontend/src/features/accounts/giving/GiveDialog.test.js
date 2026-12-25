import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ got: [], refuses: "", without: {}, outside: [] }))
vi.mock("@/platform/api/api", () => ({
  default: {
    get: vi.fn(async (url) => {
      if (!url.endsWith("/give")) return { data: { people: ["mira", "tom"] } }
      if (!server.outside) throw { response: { status: 500, data: {} } }
      return { data: { outside: await server.outside } }
    }),
    post: vi.fn(async (url, { to }) => {
      if (server.refuses) throw { response: { status: 500, data: { detail: server.refuses } } }
      server.got.push([url, to])
      return { data: { to, title: "Garden", left: [], pictures: [], away: "", ...server.without } }
    }),
  },
}))

import { useNotificationsStore } from "@/features/attention/store/notifications"
import { useGivenStore } from "@/features/accounts/giving/given"
import { giveSession } from "@/features/accounts/giving/giveCopy"
import GiveDialog from "@/features/accounts/giving/GiveDialog.vue"

const find = (name) => document.querySelector(`[data-test="${name}"]`)
let dialog

async function givesToMira() {
  find("give-to-mira").querySelector("input").click()
  await flushPromises()
  find("give-now").click()
  await flushPromises()
}

async function opens() {
  giveSession("Garden", "my session")
  dialog = mount(GiveDialog)
  await flushPromises()
}

beforeEach(async () => {
  setActivePinia(createPinia())
  Object.assign(server, { got: [], refuses: "", without: {}, outside: [] })
  await useGivenStore().loadPeople()
})
afterEach(() => dialog.unmount())

it("stays open when the copy was not given, and closes with it", async () => {
  await opens()
  server.refuses = "disk full"
  await givesToMira()
  expect(find("give-fault").textContent).toContain("disk full")
  server.refuses = ""
  await givesToMira()
  expect(server.got).toEqual([["/sessions/my%20session/give", "mira"]])
  expect(useGivenStore().asking).toBe(null)
  const [told] = useNotificationsStore().toasts
  expect(told.title).toContain("mira")
  expect(told.body).toBe("Garden")
})

it("tells what did not come along until the user closes it", async () => {
  await opens()
  server.without = { left: ["ruler"], pictures: ["gone.png"], away: "greenhouse" }
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] })
  await givesToMira()
  vi.advanceTimersByTime(3_600_000)
  vi.useRealTimers()
  const [told] = useNotificationsStore().toasts
  for (const word of ["ruler", "gone.png", "greenhouse"]) expect(told.body).toContain(word)
})

it("names what comes from outside the folder before anything can be given", async () => {
  let found
  server.outside = new Promise((resolve) => (found = resolve))
  await opens()
  await givesToMira()
  expect(server.got).toEqual([])
  found(["../above.png"])
  await flushPromises()
  expect(find("give-outside").textContent).toContain("../above.png")
  await givesToMira()
  expect(server.got).toHaveLength(1)
})

it("can still give when it could not look", async () => {
  server.outside = null
  await opens()
  expect(find("give-fault").textContent).not.toBe("")
  await givesToMira()
  expect(server.got).toHaveLength(1)
})
