import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { ref } from "vue"

import {
  applyProposal,
  cancelProposal,
  dismissApplied,
  isOwnedProposal,
  onViewWidgetClose,
  onViewWidgetOpen,
  proposalTitle,
  resetViewController,
  undoApplied,
  undoAvailable,
} from "./viewController.js"
import { registerView, resetViews } from "./views.js"

function fakeStore(scope, owned = ["c_mine"]) {
  const sent = []
  return {
    $id: `chat:${scope}`,
    sent,
    ownsInput: (ids) => Array.isArray(ids) && ids.some((id) => owned.includes(id)),
    submitWidgetMessage: vi.fn((tab, eventId, name, data) => {
      sent.push({ tab, eventId, name, data })
      return true
    }),
  }
}

/** A view whose one action sets a boolean; the revision moves on every change. */
function toggleView(owner = "alice", id = `t.toggle:${owner}`) {
  const on = ref(false)
  const revision = ref(3)
  const apply = vi.fn((args) => {
    const before = on.value
    on.value = args.value
    revision.value++
    return { value: before }
  })
  const reg = registerView({
    id,
    kind: "t.toggle",
    owner,
    title: "Toggle view",
    state: () => ({ on: on.value }),
    revision: () => revision.value,
    actions: {
      set_on: {
        title: "On",
        args: { value: "boolean" },
        describe: (args) => ({ from: on.value ? "Yes" : "No", to: args.value ? "Yes" : "No" }),
        apply,
      },
    },
  })
  const userToggle = () => {
    on.value = !on.value
    revision.value++
  }
  return { ...reg, on, revision, apply, userToggle }
}

let seq = 0
function widget(spec, id = `w_${++seq}`) {
  return { id, renderer: "kt.view", spec: { inputs: ["c_mine"], ...spec } }
}

function propose(store, extra = {}, id) {
  const w = widget(
    {
      op: "propose",
      view: "t.toggle:alice",
      action: "set_on",
      args: { value: true },
      revision: 3,
      ...extra,
    },
    id,
  )
  onViewWidgetOpen({ widget: w, store, tab: "main" })
  return w
}

const results = (store) => store.sent.filter((m) => m.name === "result").map((m) => m.data)

describe("kt.view controller", () => {
  beforeEach(() => {
    resetViews()
    resetViewController()
  })
  afterEach(() => {
    resetViews()
    resetViewController()
  })

  it("ignores a widget whose inputs this store did not send", () => {
    const view = toggleView()
    const store = fakeStore("alice", [])
    onViewWidgetOpen({ widget: widget({ op: "list" }), store, tab: "main" })
    const w = propose(store)
    onViewWidgetOpen({
      widget: { id: "w_noinputs", renderer: "kt.view", spec: { op: "list" } },
      store,
      tab: "main",
    })
    onViewWidgetOpen({
      widget: { id: "w_nospec", renderer: "kt.view", spec: null },
      store,
      tab: "main",
    })
    expect(store.sent).toEqual([])
    expect(view.entry.proposal).toBe(null)
    expect(isOwnedProposal(w)).toBe(false)
  })

  it("replies to an owned listing once, with only the views of this chat's scope", () => {
    toggleView("alice")
    toggleView("bob")
    const store = fakeStore("alice")
    const w = widget({ op: "list" })
    onViewWidgetOpen({ widget: w, store, tab: "main" })
    onViewWidgetOpen({ widget: w, store, tab: "main" })
    expect(store.sent).toHaveLength(1)
    expect(store.sent[0]).toEqual({
      tab: "main",
      eventId: w.id,
      name: "views",
      data: {
        views: [
          {
            id: "t.toggle:alice",
            kind: "t.toggle",
            title: "Toggle view",
            revision: 3,
            state: { on: false },
            actions: [{ name: "set_on", title: "On", args: { value: "boolean" } }],
          },
        ],
      },
    })
    expect(isOwnedProposal(w)).toBe(false)
  })

  it("an owned listing with no view of this scope replies an empty list", () => {
    toggleView("bob")
    const store = fakeStore("alice")
    onViewWidgetOpen({ widget: widget({ op: "list" }), store, tab: "main" })
    expect(store.sent.map((m) => m.data)).toEqual([{ views: [] }])
    const unscoped = { ...fakeStore("default"), $id: "chat:default" }
    onViewWidgetOpen({ widget: widget({ op: "list" }), store: unscoped, tab: "main" })
    expect(unscoped.sent.map((m) => m.data)).toEqual([{ views: [] }])
  })

  it("answers at once and shows no bar when the proposal cannot stand", () => {
    const view = toggleView()
    toggleView("bob")
    const store = fakeStore("alice")
    propose(store, { view: "t.toggle:nope" })
    propose(store, { view: "t.toggle:bob" })
    propose(store, { view: undefined })
    propose(store, { action: "set_off" })
    propose(store, { action: "toString" })
    propose(store, { args: { value: "yes" } })
    propose(store, { args: {} })
    propose(store, { args: { value: true, extra: 1 } })
    propose(store, { args: [true] })
    propose(store, { revision: "3" })
    propose(store, { revision: 2 })
    propose(store, { args: { value: false } })
    const out = results(store)
    expect(out.map((r) => r.outcome)).toEqual([
      "unavailable",
      "unavailable",
      "unavailable",
      "invalid",
      "invalid",
      "invalid",
      "invalid",
      "invalid",
      "invalid",
      "invalid",
      "stale",
      "unchanged",
    ])
    expect(out[0]).toEqual({ outcome: "unavailable" })
    for (const r of out.slice(3, 10)) expect(typeof r.detail).toBe("string")
    expect(out[3].detail).toContain("set_off")
    expect(out[5].detail).toContain("value")
    expect(out[7].detail).toContain("extra")
    expect(out[10]).toEqual({ outcome: "stale", state: { on: false }, revision: 3 })
    expect(out[11]).toEqual({ outcome: "unchanged", state: { on: false }, revision: 3 })
    expect(view.entry.proposal).toBe(null)
    expect(view.apply).not.toHaveBeenCalled()
  })

  it("shows a valid proposal; Apply re-checks, applies and replies with the bumped revision", () => {
    const view = toggleView()
    const store = fakeStore("alice")
    const w = propose(store)
    expect(store.sent).toEqual([])
    expect(view.entry.proposal).toMatchObject({ title: "On", from: "No", to: "Yes" })
    expect(isOwnedProposal(w)).toBe(true)
    expect(proposalTitle(w)).toBe("Toggle view")
    applyProposal(view.entry)
    applyProposal(view.entry)
    expect(view.apply).toHaveBeenCalledTimes(1)
    expect(view.apply).toHaveBeenCalledWith({ value: true })
    expect(store.sent).toEqual([
      {
        tab: "main",
        eventId: w.id,
        name: "result",
        data: { outcome: "applied", state: { on: true }, revision: 4 },
      },
    ])
    expect(view.entry.proposal).toBe(null)
    expect(undoAvailable(view.entry)).toBe(true)
  })

  it("Cancel replies cancelled and changes nothing", () => {
    const view = toggleView()
    const store = fakeStore("alice")
    propose(store)
    cancelProposal(view.entry)
    cancelProposal(view.entry)
    applyProposal(view.entry)
    expect(results(store)).toEqual([{ outcome: "cancelled", state: { on: false }, revision: 3 }])
    expect(view.on.value).toBe(false)
    expect(view.apply).not.toHaveBeenCalled()
    expect(undoAvailable(view.entry)).toBe(false)
  })

  it("the user changing the view while pending answers stale and removes the bar", () => {
    const view = toggleView()
    const store = fakeStore("alice")
    propose(store)
    view.userToggle()
    expect(results(store)).toEqual([{ outcome: "stale", state: { on: true }, revision: 4 }])
    expect(view.entry.proposal).toBe(null)
    applyProposal(view.entry)
    expect(view.apply).not.toHaveBeenCalled()
    expect(results(store)).toHaveLength(1)
  })

  it("Apply on a moved revision answers stale even when the watcher has not caught it", () => {
    const view = toggleView()
    const store = fakeStore("alice")
    propose(store)
    const pending = view.entry.proposal
    pending.revision = 99
    applyProposal(view.entry)
    expect(results(store).map((r) => r.outcome)).toEqual(["stale"])
    expect(view.apply).not.toHaveBeenCalled()
  })

  it("the view unmounting answers unavailable, and a later click sends nothing", () => {
    const view = toggleView()
    const store = fakeStore("alice")
    propose(store)
    const entry = view.entry
    view.unregister()
    applyProposal(entry)
    cancelProposal(entry)
    expect(results(store)).toEqual([{ outcome: "unavailable" }])
    expect(view.apply).not.toHaveBeenCalled()
  })

  it("the widget closing withdraws the bar and sends nothing, whatever comes after", () => {
    const view = toggleView()
    const store = fakeStore("alice")
    const w = propose(store)
    onViewWidgetClose({ widget: w, store, tab: "main" })
    expect(view.entry.proposal).toBe(null)
    applyProposal(view.entry)
    view.userToggle()
    view.unregister()
    expect(store.sent).toEqual([])
    expect(view.apply).not.toHaveBeenCalled()
    expect(isOwnedProposal(w)).toBe(true)
  })

  it("closing an unknown or listing widget is harmless", () => {
    const view = toggleView()
    const store = fakeStore("alice")
    propose(store)
    onViewWidgetClose({ widget: { id: "w_other", spec: {} }, store, tab: "main" })
    onViewWidgetClose({ widget: null, store, tab: "main" })
    expect(view.entry.proposal).not.toBe(null)
  })

  it("a newer proposal for the same view cancels the older one", () => {
    const view = toggleView()
    const store = fakeStore("alice")
    const first = propose(store)
    const second = propose(store)
    expect(store.sent).toEqual([
      {
        tab: "main",
        eventId: first.id,
        name: "result",
        data: { outcome: "cancelled", state: { on: false }, revision: 3 },
      },
    ])
    applyProposal(view.entry)
    expect(store.sent.at(-1)).toMatchObject({ eventId: second.id, data: { outcome: "applied" } })
    onViewWidgetClose({ widget: first, store, tab: "main" })
    expect(store.sent).toHaveLength(2)
  })

  it("one reply per widget even when the same widget opens twice", () => {
    const view = toggleView()
    const store = fakeStore("alice")
    const w = propose(store, {}, "w_twice")
    onViewWidgetOpen({ widget: w, store, tab: "main" })
    expect(view.entry.proposal.widgetId).toBe("w_twice")
    applyProposal(view.entry)
    onViewWidgetOpen({ widget: w, store, tab: "main" })
    expect(store.sent).toHaveLength(1)
    expect(view.entry.proposal).toBe(null)
  })

  it("Undo restores the previous value locally and goes away on the next change", () => {
    const view = toggleView()
    const store = fakeStore("alice")
    propose(store)
    applyProposal(view.entry)
    expect(view.on.value).toBe(true)
    undoApplied(view.entry)
    expect(view.on.value).toBe(false)
    expect(store.sent).toHaveLength(1)
    expect(undoAvailable(view.entry)).toBe(false)
    undoApplied(view.entry)
    expect(view.apply).toHaveBeenCalledTimes(2)

    propose(store, { revision: view.revision.value })
    applyProposal(view.entry)
    expect(undoAvailable(view.entry)).toBe(true)
    view.userToggle()
    expect(undoAvailable(view.entry)).toBe(false)
    undoApplied(view.entry)
    expect(view.apply).toHaveBeenCalledTimes(3)
    expect(store.sent).toHaveLength(2)
  })

  it("dismissing forgets the undo", () => {
    const view = toggleView()
    const store = fakeStore("alice")
    propose(store)
    applyProposal(view.entry)
    dismissApplied(view.entry)
    expect(undoAvailable(view.entry)).toBe(false)
    undoApplied(view.entry)
    expect(view.on.value).toBe(true)
  })

  it("a throwing apply answers unavailable and offers no undo", () => {
    const err = vi.spyOn(console, "error").mockImplementation(() => {})
    const view = toggleView()
    view.apply.mockImplementation(() => {
      throw new Error("boom")
    })
    const store = fakeStore("alice")
    propose(store)
    applyProposal(view.entry)
    expect(results(store)).toEqual([{ outcome: "unavailable" }])
    expect(undoAvailable(view.entry)).toBe(false)
    err.mockRestore()
  })

  it("bounds the listing to 16 views", () => {
    for (let i = 0; i < 20; i++) toggleView("alice", `t.toggle:alice:${i}`)
    const store = fakeStore("alice")
    onViewWidgetOpen({ widget: widget({ op: "list" }), store, tab: "main" })
    expect(store.sent[0].data.views).toHaveLength(16)
  })
})
