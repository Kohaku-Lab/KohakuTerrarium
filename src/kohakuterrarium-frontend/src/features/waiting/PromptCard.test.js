import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { nextTick } from "vue"

import PromptCard from "./PromptCard.vue"
import PromptSheet from "./PromptSheet.vue"
import { SETTLE_MS } from "@/state/waiting/useSettledTap"

// A sheet beside its opener, whose elements stay the same.
const HERE = { template: "<div><slot /></div>" }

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

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
})
afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})
const settle = async () => {
  await nextTick()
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

  it("counts a press only for what lay there long enough to be seen", async () => {
    const place = { y: 300 }
    vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(() => ({
      x: 0,
      y: place.y,
      width: 90,
    }))
    const first = mount(PromptCard, { props: { item: item(1) } })
    const second = mount(PromptCard, { props: { item: item(1) } })
    const answers = async () => {
      await second.find("[data-test=prompt-allow]").trigger("click")
      return second.emitted("answer")?.length || 0
    }
    await settle()
    expect(await answers()).toBe(1)
    // The card of the first leaves, and this one lies where it was.
    first.unmount()
    expect(await answers()).toBe(1)
    await nextTick()
    expect(second.find("[data-test=prompt-allow]").attributes("aria-disabled")).toBe("true")
    await settle()
    expect(await answers()).toBe(2)
    // Something pushes it, which nobody told.
    place.y = 52
    expect(await answers()).toBe(2)
    await settle()
    expect(await answers()).toBe(3)
    // A push of less than a key is high changes nothing.
    place.y = 68
    expect(await answers()).toBe(4)
    // What the person scrolled to counts at once.
    window.dispatchEvent(new Event("wheel"))
    place.y = 10
    window.dispatchEvent(new Event("scroll"))
    expect(await answers()).toBe(5)
    second.unmount()
  })

  it("offers to never ask again where the host does, on the card and the whole call", async () => {
    const options = [{ id: "allow_once" }, { id: "deny" }, { id: "never_ask" }]
    for (const Part of [PromptCard, PromptSheet]) {
      const part = mount(Part, {
        props: { item: item(1, { options }) },
        global: { stubs: { teleport: HERE } },
      })
      await settle()
      await part.find("[data-test=prompt-never]").trigger("click")
      expect(part.emitted("answer")).toEqual([["never_ask"]])
      part.unmount()
    }
    const without = mount(PromptCard, { props: { item: item(1) } })
    expect(without.find("[data-test=prompt-never]").exists()).toBe(false)
  })

  it("offers no permission wider than this call", () => {
    const card = mount(PromptCard, { props: { item: item(1) } })
    expect(card.text()).not.toContain("allow_session")
    expect(card.find("[data-test=prompt-always]").exists()).toBe(false)
    expect(card.find("[data-test=prompt-read]").exists()).toBe(false)
  })

  it("allows a long call at once, and shows its start, its end and how many lines there are", async () => {
    const card = mount(PromptCard, { props: { item: item(12) } })
    expect(card.find("[data-test=prompt-head]").text().split("\n")).toHaveLength(4)
    expect(card.find("[data-test=prompt-tail]").text().split("\n")).toHaveLength(2)
    expect(card.find("[data-test=prompt-read]").text()).toContain("12")
    await settle()
    await card.find("[data-test=prompt-read]").trigger("click")
    expect(card.emitted("read")).toHaveLength(1)
    await settle()
    await card.find("[data-test=prompt-allow]").trigger("click")
    expect(card.emitted("answer")).toEqual([["allow_once"]])
  })

  it("says so on the card when the end of the call is not known", () => {
    const card = mount(PromptCard, { props: { item: item(12, { truncated: true }) } })
    expect(card.find("[data-test=prompt-card-cut]").exists()).toBe(true)
    expect(card.find("[data-test=prompt-tail]").exists()).toBe(false)
    expect(card.find("[data-test=prompt-read]").text()).not.toContain("12")
  })
})

describe("PromptSheet", () => {
  const open = (props) =>
    mount(PromptSheet, { props, global: { stubs: { teleport: HERE } }, attachTo: document.body })

  it("shows every line and allows without scrolling to the last one", async () => {
    const sheet = open({ item: item(12), session: "Export fix" })
    expect(sheet.findAll("[data-test=prompt-lines] li")).toHaveLength(12)
    expect(sheet.find("[data-test=prompt-where]").text()).toContain("/work")
    await settle()
    const allow = () => sheet.find("[data-test=prompt-sheet-allow]")
    const always = () => sheet.find("[data-test=prompt-always]")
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
