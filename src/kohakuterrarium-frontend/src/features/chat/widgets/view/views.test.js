import { mount } from "@vue/test-utils"
import { afterEach, describe, expect, it } from "vitest"
import { defineComponent, h } from "vue"

import {
  findView,
  nextViewRevision,
  injectViewOwner,
  provideViewOwner,
  registerView,
  resetViews,
  viewsOwnedBy,
} from "./views.js"

function view(id, owner, extra = {}) {
  return {
    id,
    kind: "test.view",
    owner,
    title: "Test",
    state: () => ({}),
    revision: () => 0,
    actions: {},
    ...extra,
  }
}

describe("view registry", () => {
  afterEach(() => resetViews())

  it("lists the views of one owner while they are registered", () => {
    const a = registerView(view("t:a", "alice"))
    registerView(view("t:b", "bob"))
    registerView(view("t:a2", "alice"))
    expect(viewsOwnedBy("alice").map((v) => v.id)).toEqual(["t:a", "t:a2"])
    expect(findView("t:b").owner).toBe("bob")
    a.unregister()
    expect(viewsOwnedBy("alice").map((v) => v.id)).toEqual(["t:a2"])
    expect(findView("t:a")).toBe(null)
    a.unregister()
    expect(viewsOwnedBy("alice")).toHaveLength(1)
  })

  it("never registers or offers a view without an owner or id", () => {
    expect(registerView(view("t:none", ""))).toBe(null)
    expect(registerView(view("", "alice"))).toBe(null)
    expect(registerView(null)).toBe(null)
    expect(findView("t:none")).toBe(null)
    expect(viewsOwnedBy("")).toEqual([])
    expect(viewsOwnedBy(null)).toEqual([])
  })

  it("a second registration of an id replaces the first, which then unregisters harmlessly", () => {
    let ended = ""
    const first = registerView(view("t:x", "alice"))
    first.entry.proposal = { end: (outcome) => (ended = outcome) }
    const second = registerView(view("t:x", "alice", { title: "Second" }))
    expect(ended).toBe("unavailable")
    expect(findView("t:x")).toBe(second.entry)
    first.unregister()
    expect(findView("t:x")).toBe(second.entry)
  })

  it("unregistering ends a pending proposal as unavailable and forgets the undo", () => {
    const outcomes = []
    const reg = registerView(view("t:p", "alice"))
    reg.entry.proposal = { end: (outcome) => outcomes.push(outcome) }
    reg.entry.applied = { revision: 1 }
    reg.unregister()
    expect(outcomes).toEqual(["unavailable"])
    expect(reg.entry.applied).toBe(null)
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

  it("hands out revisions that only increase, also across a reset", () => {
    const a = nextViewRevision()
    const b = nextViewRevision()
    resetViews()
    const c = nextViewRevision()
    expect(b).toBeGreaterThan(a)
    expect(c).toBeGreaterThan(b)
  })
})
