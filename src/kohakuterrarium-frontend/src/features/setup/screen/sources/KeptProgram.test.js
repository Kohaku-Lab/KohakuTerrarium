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

const { entered, opened } = vi.hoisted(() => ({ entered: [], opened: [] }))
vi.mock("@/features/terminal/XtermHost.vue", () => ({
  default: {
    name: "XtermHost",
    emits: ["output", "ended", "state"],
    methods: { enter: (text) => entered.push(text) },
    render: () => null,
  },
}))
vi.mock("@/platform/links/openLinks", () => ({ openExternal: (url) => opened.push(url) }))
vi.mock("@/platform/clipboard/readClipboard", () => ({
  readClipboard: async () => " the-code\n",
}))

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
const answer = (kept = {}) => ({ kept: { ...NOTHING, ...kept }, signing_in: false })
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
  card = mount(KeptProgram, { props: { source }, global: { stubs: { teleport: true } } })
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
  await next(answer({ stage: "waiting", done: 63e6, total: 126e6, fault: "No network." }))
  expect(card.get("[data-test=kept-fault]").text()).toBe("No network.")
  await next(answer({ version: "2.0.1", size: 317e6 }))
  expect(card.emitted("search")).toHaveLength(1)
})

it("leads through the program's own terminal: its page, the code, and back", async () => {
  const there = { version: "2.0.1", size: 317e6 }
  last().answer(answer(there))
  await flushPromises()
  await card.get("[data-test=kept-sign-in]").trigger("click")
  await vi.dynamicImportSettled()
  await flushPromises()
  // The stand-in of Teleport mounts its content anew whenever that changes.
  const terminal = () => card.getComponent({ name: "XtermHost" })
  const open = () => card.get("[data-test=program-sign-in-open]")
  // The address comes in two pieces: half of it is not offered.
  terminal().vm.$emit("output", "Visit: https://sign.in/pa")
  await flushPromises()
  expect(open().attributes("disabled")).toBeDefined()
  terminal().vm.$emit("output", "ge?state=1\r\nPaste code here > ")
  await flushPromises()
  await open().trigger("click")
  expect(opened).toEqual(["https://sign.in/page?state=1"])
  await card.get("[data-test=program-sign-in-paste]").trigger("click")
  await flushPromises()
  expect(entered).toEqual(["the-code"])

  terminal().vm.$emit("ended", 1)
  await flushPromises()
  expect(card.emitted("search")).toHaveLength(1)
  await card.get("[data-test=program-sign-in-again]").trigger("click")
  terminal().vm.$emit("ended", 0)
  await flushPromises()
  expect(card.emitted("search")).toHaveLength(2)
  expect(card.findComponent({ name: "XtermHost" }).exists()).toBe(false)
})
