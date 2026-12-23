import { beforeEach, expect, it } from "vitest"

import { keepWork, readKept } from "@/platform/prefs/keptWork"

import { draftKeyFor, moveDrafts } from "./drafts"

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

  moveDrafts("graph_a", "graph_b")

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
})
