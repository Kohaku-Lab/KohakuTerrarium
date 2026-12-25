/** The installation and sign-in of a program that this phone keeps, as its card shows them. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

const wire = vi.hoisted(() => ({ asked: [] }))
vi.mock("@/platform/api/api", () => {
  const send = (method) => (url, body) =>
    new Promise((answer) =>
      wire.asked.push({ method, url, body, answer: (data) => answer({ data }) }),
    )
  return { default: { get: send("get"), post: send("post"), delete: send("delete") } }
})

import KeptProgram from "./KeptProgram.vue"

const NOTHING = {
  version: "",
  newer: "",
  size: 0,
  stage: "",
  done: 0,
  total: 0,
  begun: false,
  fault: "",
  expects: { download: 126e6, size: 342e6 },
}
const answer = (kept = {}, signIn = null) => ({ kept: { ...NOTHING, ...kept }, sign_in: signIn })
const last = () => wire.asked.at(-1)

let card

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
  wire.asked.length = 0
  const source = {
    provider: "claude-code",
    provider_name: "Claude Code",
    usable: false,
    kept: NOTHING,
  }
  card = mount(KeptProgram, { props: { source } })
})
afterEach(() => {
  card.unmount()
  vi.useRealTimers()
})

async function next(data) {
  await vi.advanceTimersByTimeAsync(1000)
  last().answer(data)
  await flushPromises()
}

it("keeps showing the download when an older answer comes late", async () => {
  const [first] = wire.asked
  await card.get("[data-test=kept-install]").trigger("click")
  last().answer(answer({ stage: "asking" }))
  await flushPromises()
  first.answer(answer())
  await flushPromises()
  expect(card.find("[data-test=kept-stage]").exists()).toBe(true)

  await next(answer({ stage: "fetching", done: 63e6, total: 126e6 }))
  expect(card.get("[role=progressbar]").attributes("aria-valuenow")).toBe("50")
  await next(answer({ version: "2.0.1", size: 317e6 }))
  expect(card.emitted("search")).toHaveLength(1)
})

it("has the list read again once the sign-in went well, and not for an old one", async () => {
  const there = { version: "", stage: "" }
  last().answer(answer(there, { state: "done", url: "", fault: "" }))
  await flushPromises()
  expect(card.emitted("search")).toBeUndefined()

  await card.get("[data-test=kept-install]").trigger("click")
  last().answer(answer(there, { state: "checking", url: "", fault: "" }))
  await flushPromises()
  await next(answer(there, { state: "done", url: "", fault: "" }))
  expect(card.emitted("search")).toHaveLength(1)
})
