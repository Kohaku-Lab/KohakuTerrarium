import { flushPromises, mount } from "@vue/test-utils"
import ElementPlus from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeAll, beforeEach, expect, it, vi } from "vitest"

const { list, everywhere, gems } = vi.hoisted(() => ({
  list: vi.fn(),
  everywhere: vi.fn(),
  gems: {},
}))
vi.mock("@/platform/api/api", async (original) => {
  const api = await original()
  return { ...api, sessionAPI: { ...api.sessionAPI, list } }
})
vi.mock("@/features/canvas/store/pearlsApi", () => ({ pearlsAPI: { everywhere } }))
vi.mock("@/state/gems/api", () => ({ gemsAPI: gems }))
vi.mock("@/state/setup/setupApi", () => ({ setupAPI: { view: async () => ownerView() } }))

import CommandPalette from "./CommandPalette.vue"
import { ElementDialog } from "@/design/dialog/laterDialogs"
import { fakeGemsAPI } from "@/features/gems/testing"
import { setup } from "@/state/setup/state"
import { ownerView } from "@/features/setup/testing"
import { FindDialog } from "@/features/shell/palette/lazyDialog"
import { firePaletteOpen } from "@/state/palette/layoutEvents"
import { usePaletteStore } from "@/state/palette/palette"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useTabsStore } from "@/state/tabs/tabs"
import { loadView } from "@/platform/pageVersion/lazyView"

let wrapper
let palette

const page = (names, total = names.length) => ({
  sessions: names.map((name) => ({ name, agents: ["ann"] })),
  total,
})
const input = () => document.querySelector("[data-test=palette-input]")
const rows = () => [...document.querySelectorAll("[data-find]")].map((row) => row.dataset.find)
const row = (id) => document.querySelector(`[data-find="${id}"]`)

/** Let the dialog mount, its focus trap place the focus, and a search be asked for. */
async function settle(ms = 60) {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, ms))
}
async function type(text) {
  input().value = text
  input().dispatchEvent(new Event("input"))
  await settle(260)
}
async function press(key) {
  input().dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true }))
  await settle()
}

beforeAll(() => Promise.all([loadView(ElementDialog), loadView(FindDialog)]))
beforeEach(() => {
  setActivePinia(createPinia())
  setup.view = null
  Object.assign(gems, fakeGemsAPI())
  list.mockReset().mockResolvedValue(page([]))
  everywhere.mockReset().mockResolvedValue({ pearls: [], sessions: {}, total: 0 })
  palette = usePaletteStore()
  wrapper = mount(CommandPalette, { attachTo: document.body, global: { plugins: [ElementPlus] } })
})
afterEach(() => wrapper.unmount())

it("puts the cursor in the field at every opening", async () => {
  firePaletteOpen()
  await settle()
  expect(document.activeElement).toBe(input())
  palette.closePalette()
  await settle()
  document.body.focus()
  firePaletteOpen()
  await settle()
  expect(document.activeElement).toBe(input())
})

it("takes what is typed before its field has the focus, and leaves it alone afterwards", async () => {
  const message = document.body.appendChild(document.createElement("textarea"))
  message.focus()
  const typed = (key, at = message) => {
    const event = new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true })
    at.dispatchEvent(event)
    return event.defaultPrevented
  }
  expect(typed("x")).toBe(false)
  firePaletteOpen()
  // Enter sends no message that waits below.
  expect(["O", "p", "x", "Backspace", "e", "Enter"].map((key) => typed(key))).not.toContain(false)
  await settle()
  expect([input().value, document.activeElement]).toEqual(["Ope", input()])
  expect(typed("n", input())).toBe(false)
  palette.closePalette()
  expect(typed("x")).toBe(false)
  firePaletteOpen()
  typed("Escape")
  expect(palette.open).toBe(false)
  message.remove()
})

it("shows how to begin where nothing happened yet, else the latest sessions", async () => {
  palette.openPalette()
  await settle()
  expect(rows().slice(0, 4)).toEqual([
    "step:connect",
    "step:newSession",
    "step:tutorial",
    "place:gemNew",
  ])
  palette.closePalette()
  await settle()
  list.mockResolvedValue(page(["one", "two"]))
  palette.openPalette()
  await settle()
  expect(rows().slice(0, 3)).toEqual(["step:connect", "session:one", "session:two"])
})

it("runs what the arrows chose, and nothing when it is closed", async () => {
  const run = { first: vi.fn(), second: vi.fn() }
  for (const id of ["first", "second"])
    palette.register({ id, label: `Do it ${id}`, handler: run[id] })
  palette.openPalette(">do it")
  await settle()
  expect(rows()).toEqual(["first", "second"])
  document.querySelector('[data-test="palette-close"]').click()
  await settle()
  expect(palette.open).toBe(false)
  palette.openPalette(">do it")
  await settle()
  await press("ArrowDown")
  await press("Enter")
  expect([run.first.mock.calls.length, run.second.mock.calls.length]).toEqual([0, 1])
  expect(palette.open).toBe(false)
})

it("finds sessions by what was said and hands the rest to History", async () => {
  palette.openPalette()
  await settle()
  list.mockResolvedValue(page(["budget"], 30))
  await type("the budget")
  expect(list.mock.lastCall[0]).toMatchObject({ search: "the budget" })
  row("session:all").click()
  await settle()
  const tabs = useTabsStore()
  expect(tabs.activeId).toBe("saved-sessions")
  expect(tabs.takeSearch("saved-sessions")).toBe("the budget")
})

it("finds pearls by title below everything else, and the rest on their page", async () => {
  list.mockResolvedValue(page(["library"]))
  const pearl = { pearl_id: "p1", same_as: "x", session: "s1", kind: "doc", title: "Library plan" }
  const sessions = { s1: { name: "s1", title: "Reading", project: { id: "p", name: "books" } } }
  everywhere.mockResolvedValue({ pearls: [pearl], sessions, total: 9 })
  palette.openPalette("library")
  await settle(300)
  expect(everywhere.mock.lastCall[0]).toMatchObject({ search: "library", title_only: true })
  expect(rows()[0]).not.toMatch(/^(session|pearl):/)
  expect(rows().slice(-3)).toEqual(["session:library", "pearl:x", "pearl:all"])
  for (const word of ["Library plan", "Document", "books", "Reading"])
    expect(row("pearl:x").textContent).toContain(word)
  row("pearl:all").click()
  await settle()
  const tabs = useTabsStore()
  expect([tabs.activeId, tabs.takeSearch("pearls")]).toEqual(["pearls", "library"])
  // A sign asks for one kind, and no sign stands for pearls.
  palette.openPalette("#library")
  await settle(300)
  expect(rows()).toEqual(["session:library"])
})

it("finds what a team that runs said since it was last listed", async () => {
  useConversationsStore().rows = [{ is_live: true, runtime_id: "g1", saved_name: "two" }]
  const team = { name: "one", agents: ["ann", "ben"], parts: [{ name: "one" }, { name: "two" }] }
  let isListed = false
  list.mockImplementation(async ({ search, refresh }) => {
    isListed ||= Boolean(refresh)
    return search && !isListed ? page([]) : { sessions: [team], total: 1 }
  })
  palette.openPalette("#budget")
  await settle(300)
  expect(rows()).toEqual(["session:one"])
  expect(row("session:one").textContent).toContain("ann, ben")
})

it("does not show the answer to an older question under a newer one", async () => {
  palette.openPalette()
  await settle()
  const answer = {}
  list.mockImplementation(({ search }) => new Promise((resolve) => (answer[search] = resolve)))
  await type("#old")
  await type("#new")
  answer.new(page(["new"]))
  await settle()
  answer.old(page(["old"]))
  await settle()
  expect(rows()).toEqual(["session:new"])
})
