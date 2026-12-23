import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { nextTick } from "vue"

import PromptCard from "./PromptCard.vue"
import PromptSheet from "./PromptSheet.vue"
import { SETTLE_MS } from "./useSettledTap"

const item = (lines, extra = {}) => ({
  key: "e1",
  who: "coder",
  message: {
    uiEventType: "confirm",
    eventId: "e1",
    payload: {
      tool: "bash",
      cwd: "/work",
      args: [{ name: "command", value: Array(lines).fill("echo hi").join("\n") }],
      options: [{ id: "allow_once" }, { id: "allow_session" }, { id: "deny" }],
      ...extra,
    },
  },
})

let seen
beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      constructor(cb) {
        seen = () => cb([{ isIntersecting: true }])
      }
      observe() {}
      disconnect() {}
    },
  )
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})
const settle = async () => {
  vi.advanceTimersByTime(SETTLE_MS)
  await nextTick()
}

describe("PromptCard", () => {
  it("answers nothing for a moment after it appears", async () => {
    const card = mount(PromptCard, { props: { item: item(1) } })
    for (const id of ["prompt-allow", "prompt-deny", "prompt-details"]) {
      await card.find(`[data-test=${id}]`).trigger("click")
    }
    expect(card.emitted()).not.toHaveProperty("answer")
    expect(card.emitted()).not.toHaveProperty("read")
    await settle()
    await card.find("[data-test=prompt-allow]").trigger("click")
    expect(card.emitted("answer")).toEqual([["allow_once"]])
  })

  it("lets a second tap grant nothing on the card that moves up under it", async () => {
    const first = mount(PromptCard, { props: { item: item(1) } })
    const second = mount(PromptCard, { props: { item: item(1) } })
    await settle()
    await first.find("[data-test=prompt-allow]").trigger("click")
    await second.find("[data-test=prompt-allow]").trigger("click")
    expect(second.emitted("answer")).toBeUndefined()
    await settle()
    first.unmount()
    await second.find("[data-test=prompt-allow]").trigger("click")
    expect(second.emitted("answer")).toBeUndefined()
  })

  it("offers no permission wider than this call, and none at all for a long one", async () => {
    const short = mount(PromptCard, { props: { item: item(1) } })
    expect(short.text()).not.toContain("allow_session")
    expect(short.find("[data-test=prompt-always]").exists()).toBe(false)
    const long = mount(PromptCard, { props: { item: item(12) } })
    expect(long.find("[data-test=prompt-allow]").exists()).toBe(false)
    await settle()
    await long.find("[data-test=prompt-read]").trigger("click")
    expect(long.emitted("read")).toHaveLength(1)
  })
})

describe("PromptSheet", () => {
  const open = (props) =>
    mount(PromptSheet, { props, global: { stubs: { teleport: true } }, attachTo: document.body })

  it("shows every line and allows only after the last one was on the screen", async () => {
    const sheet = open({ item: item(12), session: "Export fix" })
    expect(sheet.findAll("[data-test=prompt-lines] li")).toHaveLength(12)
    expect(sheet.find("[data-test=prompt-where]").text()).toContain("/work")
    await settle()
    const allow = () => sheet.find("[data-test=prompt-sheet-allow]")
    const always = () => sheet.find("[data-test=prompt-always]")
    expect(allow().attributes("disabled")).toBeDefined()
    expect(always().attributes("disabled")).toBeDefined()
    seen()
    await nextTick()
    await allow().trigger("click")
    expect(sheet.emitted("answer")).toEqual([["allow_once"]])
    await settle()
    await always().trigger("click")
    expect(sheet.emitted("answer")[1]).toEqual(["allow_session"])
    sheet.unmount()
  })

  it("says that a cut call is not all of it", () => {
    const sheet = open({ item: item(2, { truncated: true }) })
    expect(sheet.find("[data-test=prompt-cut]").exists()).toBe(true)
    sheet.unmount()
  })
})
