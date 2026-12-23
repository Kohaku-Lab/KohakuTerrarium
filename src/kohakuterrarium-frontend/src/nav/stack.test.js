import { describe, expect, it } from "vitest"

import { HOME, prunePages, restorePages, visitPage } from "./stack"

const walk = (...ids) => ids.reduce(visitPage, [HOME])

describe("visitPage", () => {
  it("puts a session over the page it was opened from", () => {
    expect(walk("attach:a")).toEqual([HOME, "attach:a"])
    expect(walk("saved-sessions", "attach:a")).toEqual([HOME, "saved-sessions", "attach:a"])
  })

  it("replaces a page of the same kind instead of piling up", () => {
    expect(walk("attach:a", "attach:b", "attach:c")).toEqual([HOME, "attach:c"])
    expect(walk("settings", "saved-sessions")).toEqual([HOME, "saved-sessions"])
    expect(walk("saved-sessions", "session:x", "attach:a")).toEqual([
      HOME,
      "saved-sessions",
      "attach:a",
    ])
  })

  it("goes back to a page that is already behind", () => {
    expect(walk("attach:a", "inspect:a", "attach:a")).toEqual([HOME, "attach:a"])
    expect(walk("saved-sessions", "attach:a", HOME)).toEqual([HOME])
  })

  it("leaves a main page's own children behind when another main page opens", () => {
    expect(walk("attach:a", "inspect:a", "settings")).toEqual([HOME, "settings"])
  })

  it("starts from the Lab even without one", () => {
    expect(visitPage([], "attach:a")).toEqual([HOME, "attach:a"])
  })
})

describe("prunePages and restorePages", () => {
  const isOpen = (id) => id !== "attach:gone"

  it("drops closed pages but never the Lab", () => {
    expect(prunePages([HOME, "attach:gone", "inspect:a"], isOpen)).toEqual([HOME, "inspect:a"])
    expect(prunePages([HOME], () => false)).toEqual([HOME])
  })

  it("restores what was behind the active page", () => {
    const saved = [HOME, "saved-sessions", "attach:a"]
    expect(restorePages(saved, "attach:a", isOpen)).toEqual(saved)
    expect(restorePages([HOME, "attach:gone"], HOME, isOpen)).toEqual([HOME])
  })

  it("gives a page opened from a link the Lab as its parent", () => {
    expect(restorePages(undefined, "attach:a", isOpen)).toEqual([HOME, "attach:a"])
    expect(restorePages("junk", "attach:a", isOpen)).toEqual([HOME, "attach:a"])
  })
})
