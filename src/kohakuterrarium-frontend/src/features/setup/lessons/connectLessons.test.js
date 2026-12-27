/** Each guide from its first step to a model that answered, on the screen it points at. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import { ownerView, said, source } from "@/features/setup/testing"

const api = vi.hoisted(() => ({ view: vi.fn(), detect: vi.fn() }))
const wire = vi.hoisted(() => ({ requests: [], scripts: [] }))
const opened = vi.hoisted(() => [])
vi.mock("@/state/setup/setupApi", () => ({
  setupAPI: api,
  async *connectEvents(request) {
    wire.requests.push(request)
    for (const event of wire.scripts.shift() || []) yield await event
  },
}))
vi.mock("@/state/audit/audit", () => ({ useAuditStore: () => ({ accept: async () => {} }) }))
vi.mock("@/platform/links/openLinks", () => ({ openExternal: (url) => opened.push(url) }))
vi.mock("@/state/connect/keptApi", () => ({ keptAPI: { look: vi.fn() } }))
vi.mock("@/features/setup/screen/sources/ProgramSignIn.vue", () => ({
  default: { name: "ProgramSignIn", emits: ["done", "close"], render: () => null },
}))
vi.mock("@/platform/clipboard/clipboard", () => ({ copyText: async () => {} }))
vi.mock("@/features/places/places", () => ({
  openPlace: () => {
    throw new Error("the guide left the page")
  },
}))

import PointLayer from "@/features/pointing/PointLayer.vue"
import { end, step } from "@/features/pointing/pointing"
import { keptAPI } from "@/state/connect/keptApi"
import { setup } from "@/state/setup/state"
import SetupScreen from "@/features/setup/screen/SetupScreen.vue"

const done = { type: "done", model: "m/x", creature: "", text: said("Connected") }
const models = { type: "models", models: ["a", "b"], title: said("Which?") }
const problem = (...ids) => ({
  type: "problem",
  problem: {
    id: "p",
    title: said("No"),
    cause: said("why"),
    detail: "",
    actions: ids.map((id) => ({ id, label: id })),
  },
})
const program = (extra) =>
  source("program", {
    id: "program:claude-code",
    provider: "claude-code",
    provider_name: "Claude Code",
    page: "https://install",
    command: "claude auth login",
    ...extra,
  })

let parts
let beat

const control = (name) => document.querySelector(`[data-control="${name}"]`)

/** Let the screen and the guide catch up; the step it stands at, once its control is framed. */
async function now() {
  for (let i = 0; i < 4; i += 1) {
    // The guide goes on after the event, in a timer.
    await new Promise((resolve) => setTimeout(resolve))
    await flushPromises()
    beat()
  }
  await flushPromises()
  const note = document.querySelector('[data-test="point-note"]')
  return note && note.style.display !== "none" ? step.value.control : null
}

async function press(name) {
  control(name).click()
  return now()
}
async function fill(name, value) {
  const place = control(name)
  const field = place.querySelector("input") || place
  field.value = value
  field.dispatchEvent(new Event("input", { bubbles: true }))
  field.dispatchEvent(new Event("change", { bubbles: true }))
  return now()
}
async function onward() {
  document.querySelector('[data-test="point-next"]').click()
  return now()
}

async function begin(lesson, view = ownerView()) {
  api.view.mockResolvedValue(view)
  api.detect.mockResolvedValue(view)
  parts = [mount(PointLayer), mount(SetupScreen, { attachTo: document.body })]
  await flushPromises()
  document.querySelector('[data-test="setup-show"]').click()
  await flushPromises()
  document.querySelector(`[data-test="setup-pick-${lesson}"]`).click()
  return now()
}

beforeEach(() => {
  setActivePinia(createPinia())
  setup.view = null
  opened.length = wire.requests.length = wire.scripts.length = 0
  vi.stubGlobal("requestAnimationFrame", (run) => ((beat = run), 1))
  vi.stubGlobal("cancelAnimationFrame", () => {})
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }))
  Element.prototype.scrollIntoView = () => {}
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockReturnValue({
    left: 50,
    top: 50,
    right: 150,
    bottom: 80,
    width: 100,
    height: 30,
  })
})
afterEach(() => {
  end()
  for (const part of parts) part.unmount()
  document.body.innerHTML = ""
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

it("leads through another provider, over a failed test, to the first answer", async () => {
  expect(await begin("own")).toBe("setup.way:address")
  expect(await press("setup.way:address")).toBe("setup.value:address")
  expect(await fill("setup.value:address", "https://x/v1")).toBe("setup.api")
  expect(await onward()).toBe("setup.value:key")
  expect(await fill("setup.value:key", "k")).toBe("setup.send")
  wire.scripts.push([problem("edit_key", "other_way")], [models], [done])
  expect(await press("setup.send")).toBe("setup.problem")

  document.querySelector('[data-test="setup-act-edit_key"]').click()
  await now()
  await fill("setup.value:key", "k2")
  document.querySelector('[data-test="setup-value-send"]').click()
  expect(await now()).toBe("setup.models")
  document.querySelector('[data-test="setup-pick-b"]').click()
  expect(await now()).toBe("setup.done")
  expect(wire.requests.at(-1)).toMatchObject({ base_url: "https://x/v1", key: "k2", model: "b" })
  await onward()
  expect(step.value).toBeNull()
})

it("goes on with a server that needs no key when its form is sent at once", async () => {
  await begin("own")
  await press("setup.way:address")
  wire.scripts.push([models], [done])
  await fill("setup.value:address", "localhost:1")
  expect(await press("setup.send")).toBe("setup.models")
  document.querySelector('[data-test="setup-pick-a"]').click()
  expect(await now()).toBe("setup.done")
})

it("leads to the page of the key and back", async () => {
  expect(await begin("openrouter")).toBe("setup.way:key:openrouter")
  expect(await press("setup.way:key:openrouter")).toBe("setup.key-page:openrouter")
  expect(await press("setup.key-page:openrouter")).toBe("setup.value:key")
  expect(opened).toEqual(["https://or/keys"])
  expect(await fill("setup.value:key", "sk-or-1")).toBe("setup.send")
  wire.scripts.push([done])
  expect(await press("setup.send")).toBe("setup.done")
})

it("waits while the user signs in on another page", async () => {
  let finish
  const signedIn = new Promise((resolve) => (finish = resolve))
  const page = { type: "sign_in", url: "https://x/auth", text: said("t") }
  wire.scripts.push([page, signedIn])
  expect(await begin("codex", ownerView({ other: [source("codex")] }))).toBe("setup.way:codex")
  expect(await press("setup.way:codex")).toBe("setup.sign-in")
  await press("setup.sign-in")
  expect(step.value.control).toBe("setup.models")
  finish(done)
  expect(await now()).toBe("setup.done")
})

it("leads from a program that is not there to the one that answers", async () => {
  const missing = ownerView({ other: [program({ usable: false, here: false })] })
  const way = "setup.way:program:claude-code"
  expect(await begin("claude", missing)).toBe(way)
  expect(await press(way)).toBe("setup.install")
  expect(await press("setup.install")).toBe("setup.command")
  expect(opened).toEqual(["https://install"])
  expect(await press("setup.command")).toBe("setup.search")
  // Not there yet: the guide does not say that it can be chosen.
  expect(await press("setup.search")).toBeNull()
  api.detect.mockResolvedValue(ownerView({ found: [program({ usable: true, here: true })] }))
  wire.scripts.push([{ ...done, creature: "@kt-claude-code/creatures/claude" }])
  expect(await press("setup.search")).toBe("setup.done")
  expect(wire.requests).toMatchObject([{ kind: "program", provider: "claude-code" }])
  expect(document.querySelector('[data-test="point-note"]').textContent).toContain("Claude Code")
})

it("goes on by itself after the sign-in on a phone, over a package that did not come", async () => {
  const kept = { version: "2.0.1", size: 3e8, stage: "", fault: "", expects: {} }
  keptAPI.look.mockResolvedValue({ kept, signing_in: false })
  const signedOut = ownerView({ other: [program({ usable: false, kept })] })
  const way = "setup.way:program:claude-code"
  expect(await begin("claude", signedOut)).toBe(way)
  expect(await press(way)).toBe("setup.keep.sign-in")
  await press("setup.keep.sign-in")
  await vi.dynamicImportSettled()
  await now()
  const here = program({ usable: true, installs: true, here: true, kept })
  api.detect.mockResolvedValue(ownerView({ found: [here] }))
  wire.scripts.push([problem("retry", "other_way")], [done])
  parts[1].getComponent({ name: "ProgramSignIn" }).vm.$emit("done")
  expect(await now()).toBe("setup.problem")
  document.querySelector('[data-test="setup-act-retry"]').click()
  expect(await now()).toBe("setup.done")
  expect(wire.requests).toHaveLength(2)
})

it("passes over the installation where the program is signed in already", async () => {
  const ready = ownerView({ found: [program({ usable: true, here: true })] })
  await begin("claude", ready)
  wire.scripts.push([done])
  expect(await press("setup.way:program:claude-code")).toBe("setup.done")
})

it("leads from a phone to the KT of a computer, where the program is", async () => {
  const away = { usable: false, elsewhere: true, how: "Start KT there", button: "Connect" }
  const way = "setup.way:program:claude-code"
  expect(await begin("claude", ownerView({ other: [program(away)] }))).toBe(way)
  expect(await press(way)).toBe("setup.elsewhere")
  await press("setup.elsewhere")
  expect(step.value).toBeNull()
})
