import { mount } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { ref } from "vue"

vi.mock("@/platform/i18n/i18n", () => ({
  useI18n: () => ({ t: (key, params) => (params?.name ? `${params.name}:${key}` : key) }),
}))

import ViewChangeLine from "./ViewChangeLine.vue"
import { onViewWidgetClose, onViewWidgetOpen, resetViewController } from "./viewController.js"
import { PAGE, registerView, resetViews, windowSaid } from "./views.js"

let seq = 0
let shown
let entry

/** A view with two settings that stand in one place, such as a tab and a panel. */
function page(owner = "alice") {
  shown = ref({ tab: "chat", panel: "none" })
  const setting = (name, values) => ({
    values,
    now: shown.value[name],
    set: (value) => (shown.value = { ...shown.value, [name]: value }),
    said: (value) => ({ key: `${name}.${value}` }),
  })
  return registerView({
    id: `page:${owner}`,
    owner,
    settings: () => ({
      tab: setting("tab", ["chat", "graph", "status"]),
      panel: setting("panel", ["none", "usage"]),
    }),
    mark: () => JSON.stringify(shown.value),
    keep() {
      const before = shown.value
      return () => (shown.value = before)
    },
  }).entry
}

function chat(arrives = true) {
  const sent = []
  return {
    $id: "chat:alice",
    sent,
    creatureForTab: (tab) => (tab === "root" ? "moss" : tab),
    submitWidgetMessage(tab, id, name, data) {
      sent.push(data)
      return arrives
    },
  }
}

/** What the page answers to a call for `message`. */
async function ask(message, change, to, { store = chat(), at = PAGE } = {}) {
  const spec = { page: at, message, op: change ? "set" : "look", change, to }
  onViewWidgetOpen({ widget: { id: `w_${++seq}`, spec }, store, tab: "root" })
  await vi.advanceTimersByTimeAsync(50)
  return store.sent.at(-1)
}

const line = () => mount(ViewChangeLine, { props: { view: entry } })

beforeEach(() => {
  vi.useFakeTimers()
  entry = page()
})
afterEach(() => {
  resetViewController()
  resetViews()
  vi.useRealTimers()
})

describe("a creature shows something else in the window that wrote", () => {
  it("at once, with a line that names it and takes everything back", async () => {
    const { message } = windowSaid("alice")
    const answer = await ask(message, "tab", "graph")
    expect(answer).toEqual({
      outcome: "changed",
      shows: { tab: "graph", panel: "none" },
      can: { tab: ["chat", "graph", "status"], panel: ["none", "usage"] },
      other: false,
    })
    expect(line().text()).toContain("moss:tab.graph")

    // A second change of the same answer is no move of the person, and shares the Undo.
    expect((await ask(message, "panel", "usage")).outcome).toBe("changed")
    expect(line().text()).toContain("moss:tab.graph moss:panel.usage")
    await line().get("[data-test=view-change-undo]").trigger("click")
    expect(shown.value).toEqual({ tab: "chat", panel: "none" })
    expect(line().find("[data-test=view-change]").exists()).toBe(false)
  })

  it("the line goes when the person goes on by themselves, closes it or writes again", async () => {
    let { message } = windowSaid("alice")
    const isThere = () => line().find("[data-test=view-change]").exists()
    for (const go of [
      () => (shown.value = { tab: "status", panel: "none" }),
      () => line().get("[data-test=view-change-close]").trigger("click"),
      () => windowSaid("alice"),
    ]) {
      shown.value = { tab: "chat", panel: "none" }
      message = windowSaid("alice").message
      await ask(message, "tab", "graph")
      expect(isThere()).toBe(true)
      await go()
      expect(isThere()).toBe(false)
    }
  })

  it("not when the person has gone elsewhere since, until it is asked again", async () => {
    const { message } = windowSaid("alice")
    shown.value = { tab: "status", panel: "none" }
    const answer = await ask(message, "tab", "graph")
    expect(answer).toMatchObject({ outcome: "moved", shows: { tab: "status" } })
    expect(shown.value.tab).toBe("status")
    expect((await ask(message, "tab", "graph")).outcome).toBe("changed")
  })

  it("with its line and Undo in the view that is mounted anew by the change", async () => {
    const { message } = windowSaid("alice")
    const { settings } = entry
    entry.settings = () => {
      const { tab } = settings()
      const set = (value) => {
        tab.set(value)
        entry = registerView({ ...entry, settings }).entry
      }
      return { tab: { ...tab, set } }
    }
    expect((await ask(message, "tab", "graph")).outcome).toBe("changed")
    expect(line().text()).toContain("moss:tab.graph")
    await line().get("[data-test=view-change-undo]").trigger("click")
    expect(shown.value.tab).toBe("chat")
    expect(line().find("[data-test=view-change]").exists()).toBe(false)
  })

  it("nothing for another page, and only words for what is shown or unknown", async () => {
    const { message } = windowSaid("alice")
    expect(await ask(message, "tab", "graph", { at: "p_other" })).toBe(undefined)
    expect((await ask(message, "tab", "chat")).outcome).toBe("same")
    for (const [change, to] of [
      ["tab", "nowhere"],
      ["constructor", "graph"],
    ])
      expect((await ask(message, change, to)).outcome).toBe("unknown")
    expect((await ask(message)).outcome).toBe("shown")
    expect(shown.value).toEqual({ tab: "chat", panel: "none" })
    expect(line().find("[data-test=view-change]").exists()).toBe(false)
  })

  it("nothing for a call that is over, or whose answer does not arrive", async () => {
    const { message } = windowSaid("alice")
    const store = chat()
    const widget = {
      id: "w_late",
      spec: { page: PAGE, message, op: "set", change: "tab", to: "graph" },
    }
    onViewWidgetOpen({ widget, store, tab: "root" })
    onViewWidgetClose({ widget })
    await vi.advanceTimersByTimeAsync(50)
    expect([store.sent, shown.value.tab]).toEqual([[], "chat"])

    await ask(message, "tab", "graph", { store: chat(false) })
    expect(shown.value.tab).toBe("chat")
    expect(line().find("[data-test=view-change]").exists()).toBe(false)
  })
})
