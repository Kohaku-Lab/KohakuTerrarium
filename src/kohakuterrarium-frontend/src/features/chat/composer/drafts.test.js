import { beforeEach, expect, it, vi } from "vitest"

import { unsentKeyFor } from "@/features/chat/store/sending/unanswered"
import { keepWork, readKept } from "@/platform/prefs/keptWork"

import { draftKeyFor, dropDrafts, moveDrafts } from "./drafts"

const FILES = (id) => `kt.v2.files.drafts.${id}`
const all = (key) => readKept(key, () => true)

beforeEach(() => localStorage.clear())

it("takes what is open along, and unsaved work without losing any", () => {
  localStorage.setItem("kt.v2.canvas.graph_a", '{"open":true}')
  localStorage.setItem("kt.v2.ws.graph_a.files", "0")
  localStorage.setItem("kt.v2.tab.graph_a2", "status")
  localStorage.setItem(draftKeyFor("graph_a", "far"), "half a thought")
  localStorage.setItem(draftKeyFor("graph_a", "lead"), "older")
  localStorage.setItem(draftKeyFor("graph_b", "lead"), "newer")
  keepWork(FILES("graph_a"), "one.md", { content: "typed" })
  keepWork(FILES("graph_a"), "two.md", { content: "older" })
  keepWork(FILES("graph_b"), "two.md", { content: "newer" })
  const said = { content: [{ type: "text", text: "not sent" }] }
  keepWork(unsentKeyFor("graph_a"), "c_1", { tab: "root", ...said })
  keepWork(unsentKeyFor("graph_a"), "c_2", { tab: "far", ...said })

  moveDrafts("graph_a", "graph_b", { root: "alice" })

  expect(localStorage.getItem("kt.v2.canvas.graph_b")).toBe('{"open":true}')
  expect(localStorage.getItem("kt.v2.canvas.graph_a")).toBeNull()
  expect(localStorage.getItem("kt.v2.ws.graph_b.files")).toBe("0")
  expect(localStorage.getItem("kt.v2.tab.graph_a2")).toBe("status")
  expect(localStorage.getItem(draftKeyFor("graph_b", "far"))).toBe("half a thought")
  expect(localStorage.getItem(draftKeyFor("graph_b", "lead"))).toBe("newer")
  expect(all(FILES("graph_b"))).toEqual({
    "one.md": { content: "typed" },
    "two.md": { content: "newer" },
  })
  expect(all(FILES("graph_a"))).toEqual({ "two.md": { content: "older" } })
  expect(all(unsentKeyFor("graph_b"))).toEqual({
    c_1: { tab: "alice", ...said },
    c_2: { tab: "far", ...said },
  })
})

it("drops everything of a deleted session and nothing of another one", () => {
  const keys = (id) => [
    draftKeyFor(id, "root"),
    `kt.v2.tab.${id}`,
    `kt.v2.ws.${id}.files`,
    `chat-tabs-${id}`,
    `kt:recent-cwds:${id}:root`,
  ]
  for (const key of [...keys("graph_a"), ...keys("graph_a2")]) localStorage.setItem(key, "x")
  keepWork(FILES("graph_a"), "one.md", { content: "typed" })
  dropDrafts("graph_a")
  expect(Object.keys(localStorage).sort()).toEqual(keys("graph_a2").sort())
})

it("loses no text when the browser has no room for the new place", () => {
  localStorage.setItem(draftKeyFor("graph_a", "root"), "half a thought")
  const set = Storage.prototype.setItem
  const full = vi.spyOn(Storage.prototype, "setItem").mockImplementation(function (key, value) {
    if (key.includes("graph_b")) throw new DOMException("full", "QuotaExceededError")
    return set.call(this, key, value)
  })
  moveDrafts("graph_a", "graph_b")
  full.mockRestore()
  expect(localStorage.getItem(draftKeyFor("graph_a", "root"))).toBe("half a thought")
})
