import { mount } from "@vue/test-utils"
import { afterEach, describe, expect, it } from "vitest"
import { defineComponent, h } from "vue"

import {
  PAGE,
  injectViewOwner,
  isNews,
  markShown,
  provideViewOwner,
  registerView,
  resetViews,
  settingsOf,
  stoodStill,
  viewsOf,
  windowSaid,
} from "./views.js"

/** A view with one setting `name`, which shows `shown.now`. */
function view(id, owner, name, shown = { now: "a" }) {
  return {
    id,
    owner,
    settings: () => ({ [name]: { values: ["a", "b"], now: shown.now } }),
    mark: () => shown.now,
  }
}

describe("what of a window can change", () => {
  afterEach(() => resetViews())

  it("knows the views of one chat while they are mounted, and none without a chat", () => {
    const first = registerView(view("t:a", "alice", "tab"))
    registerView(view("t:b", "bob", "tab"))
    registerView(view("t:c", "alice", "panel"))
    expect(Object.keys(settingsOf("alice"))).toEqual(["tab", "panel"])
    first.unregister()
    expect(Object.keys(settingsOf("alice"))).toEqual(["panel"])
    for (const wrong of [view("t:x", "", "tab"), view("", "alice", "tab"), null])
      expect(registerView(wrong)).toBe(null)
    expect(viewsOf(null)).toEqual([])
    expect(windowSaid(null)).toBe(null)
  })

  it("a view mounted again takes the place of the one that goes after it", () => {
    const old = registerView(view("t:a", "alice", "tab"))
    const now = registerView(view("t:a", "alice", "tab"))
    old.unregister()
    expect(viewsOf("alice")).toEqual([now.entry])
  })

  it("a message tells of it, takes the line away and remembers what was shown", () => {
    const shown = { now: "a" }
    const { entry } = registerView(view("t:a", "alice", "tab", shown))
    entry.changed = { lines: {} }
    const said = windowSaid("alice")
    expect(said).toEqual({ page: PAGE, message: expect.any(Number), can: { tab: ["a", "b"] } })
    expect(entry.changed).toBe(null)

    expect(stoodStill(entry, said.message)).toBe(true)
    shown.now = "b"
    // Told once; who asks again means what is shown now.
    expect([stoodStill(entry, said.message), stoodStill(entry, said.message)]).toEqual([
      false,
      true,
    ])
    shown.now = "a"
    markShown(entry, said.message)
    expect(stoodStill(entry, said.message)).toBe(true)
    // What came after the message had nothing to be taken for.
    const later = registerView(view("t:later", "alice", "panel")).entry
    expect(stoodStill(later, said.message)).toBe(true)
  })

  it("says once what can be changed since the message", () => {
    registerView(view("t:a", "alice", "tab"))
    const { can, message } = windowSaid("alice")
    expect(isNews(can, message)).toBe(false)
    const more = { ...can, panel: ["a"] }
    expect([isNews(more, message), isNews(more, message)]).toEqual([true, false])
  })

  it("provides the owner to descendants only", () => {
    const seen = []
    const Child = defineComponent({
      setup() {
        seen.push(injectViewOwner())
        return () => h("i")
      },
    })
    const Parent = defineComponent({
      setup() {
        provideViewOwner("alice")
        return () => h(Child)
      },
    })
    mount(Parent)
    mount(Child)
    expect(seen).toEqual(["alice", null])
  })
})
