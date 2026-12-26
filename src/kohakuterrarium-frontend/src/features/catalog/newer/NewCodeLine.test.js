import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const api = vi.hoisted(() => ({ restart: vi.fn() }))
vi.mock("@/platform/api/api", () => ({ ownNodeAPI: api }))

import { lossText } from "@/state/machines/lossText"
import { useAuthStore } from "@/platform/hosts/auth"
import { useNodeProcessStore } from "@/state/machines/nodeProcess"
import NewCodeLine from "./NewCodeLine.vue"

const loss = (kind, creature = "fern", name = "") => ({ kind, creature, name })
const old = (losses, over = {}) => ({
  separate: true,
  state: "ready",
  old_code: { packages: ["plants"], losses, at_next_start: [], ...over },
})

beforeEach(() => setActivePinia(createPinia()))

async function show(status) {
  useNodeProcessStore().status = status
  const wrapper = mount(NewCodeLine)
  await flushPromises()
  return wrapper
}

// Fault: the line stays when the new version is in use, or has a button while nothing is lost.
it("is there while creatures run the former code, with a button only while something would end", async () => {
  expect(
    (await show({ separate: true, state: "ready" })).find("[data-test=new-code]").exists(),
  ).toBe(false)
  const soon = await show(old([]))
  expect(soon.text()).toContain("plants")
  expect(soon.find("[data-test=new-code-now]").exists()).toBe(false)

  const waits = await show(old([loss("terminal"), loss("line", "fern", "npm run dev")]))
  expect(waits.text()).toContain("npm run dev")
  api.restart.mockResolvedValue({ separate: true, state: "restarting" })
  await waits.find("[data-test=new-code-now]").trigger("click")
  await flushPromises()
  expect(waits.find("[data-test=new-code]").exists()).toBe(false)
})

// Fault: the user waits for a program that never ends by itself.
it("says of a program that only the user can tell when it may end", async () => {
  expect((await show(old([loss("turn")]))).find("[data-test=new-code-program]").exists()).toBe(
    false,
  )
  const waits = await show(old([loss("mcp", "fern", "counter"), loss("mcp", "bob", "counter")]))
  expect(
    waits
      .find("[data-test=new-code-program]")
      .text()
      .match(/counter/g),
  ).toHaveLength(1)
})

it("names what only a start of KT brings, without a button", async () => {
  const later = await show(old([], { packages: [], at_next_start: ["numpy"] }))
  expect(later.find("[data-test=new-code-later]").text()).toContain("numpy")
  expect(later.find("[data-test=new-code-now]").exists()).toBe(false)
})

it("leaves it to the user of the app on a phone, also when nothing would end", async () => {
  vi.spyOn(useAuthStore(), "mayChangeHost", "get").mockReturnValue(true)
  const inApp = await show({ ...old([], { by_hand: true }), separate: false })
  expect(inApp.text()).toContain("plants")
  expect(inApp.find("[data-test=new-code-now]").exists()).toBe(true)
})

it("says each thing once, and counts what is too much for a line", () => {
  const t = (key, { creature, name, n }) => (n ? `${n} more` : `${key}:${creature}${name}`)
  expect(lossText(t, [], "en")).toBe("")
  expect(lossText(t, [loss("turn"), loss("turn")], "en")).toBe("node.loss.turn:fern")
  const many = ["a", "b", "c", "d", "e", "f"].map((one) => loss("turn", one))
  expect(lossText(t, many, "en")).toMatch(/:d.* 2 more$/)
})
