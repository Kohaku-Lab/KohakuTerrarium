/** Where a project or session dragged in the side bar goes, and the line that says so before. */

import { flushPromises } from "@vue/test-utils"
import { afterEach, expect, describe, it, vi } from "vitest"

import { carried, openRail } from "./rail"
import { projectsAPI, server, sessionAPI } from "./server"

vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  ...(await import("./server")),
}))

let rail
const open = async (options) => (rail = await openRail(options))
afterEach(() => rail.leave())

const changes = () =>
  [projectsAPI.reorder, projectsAPI.setSessionOrder, sessionAPI.moveToProject].flatMap(
    (call) => call.mock.calls,
  )

describe.each([[[]], [["source", "target"]]])("a project, with %j open", (expand) => {
  const [KEPT, TURNED] = ["pin source target far", "pin target source far"]
  it.each([
    ["source", "target", "after", "after all of target", TURNED],
    ["source", "target", "before", "before all of target", KEPT],
    ["target", "source", "before", "before all of source", TURNED],
    ["source", "tail", "after", "after all of target", TURNED],
    // Already last, or alone in its group.
    ["target", "tail", "after", undefined, KEPT],
    ["pin", "tail", "after", undefined, KEPT],
    ["far", "tail", "after", undefined, KEPT],
    // Another group: the pinned ones, another machine.
    ["pin", "target", "after", undefined, KEPT],
    ["source", "pin", "after", undefined, KEPT],
    ["source", "far", "after", undefined, KEPT],
  ])("%s onto %s, %s its middle: %s", async (from, onto, edge, line, order) => {
    await open({ expand })
    expect(await rail.drag(from, onto, edge)).toEqual(line ? [line] : [])
    await flushPromises()
    expect(rail.projects().join(" ")).toBe(order)
    expect(server.projects.map(({ id }) => id).join(" ")).toBe(order)
    expect(rail.line()).toEqual([])
  })
})

describe("a session", () => {
  // The sessions there, a star for one that runs; the line, and what is shown afterwards.
  it.each([
    ["talk*", "", "target", "after target", "talk"],
    ["talk", "", "target/none", "after target", "talk"],
    ["talk*", "a b", "target", "before target/a", "talk a b"],
    ["talk*", "a* b* c", "target", "before target/a", "talk a b c"],
    ["talk", "a* b* c d", "target", "before target/c", "a b talk c d"],
    ["talk", "a* b*", "target", "after target/b", "a b talk"],
    ["talk", "a b", "target/a", "after target/a", "a talk b"],
    // Those that run stand above the others, whatever is pointed at.
    ["talk", "a* b", "target/a", "before target/b", "a talk b"],
    ["talk", "a", "tail", undefined, "a"],
    ["talk", "a", "far", undefined, "a"],
  ])("%s onto those of %j, over %s: %s", async (from, there, onto, line, shown) => {
    await open({ sessions: { source: from, target: there } })
    expect(await rail.drag("source/talk", onto)).toEqual(line ? [line] : [])
    await flushPromises()
    expect(rail.sessions("target").join(" ")).toBe(shown)
    expect(rail.sessions("source")).toEqual(line ? [] : ["talk"])
    expect(server.saved.target).toHaveLength(shown.split(" ").length)
    if (line) expect(server.order.target.join(" ")).toBe(shown)
  })

  it.each([
    ["a", "c", "after", ["after source/c"], "b c a"],
    ["c", "a", "before", ["before source/a"], "c a b"],
    ["a", "a", "after", [], "a b c"],
    // One that runs keeps its place above the others.
    ["a", "run", "after", [], "a b c"],
  ])("%s in its own project over %s, %s its middle", async (from, onto, edge, line, order) => {
    await open({ sessions: { source: "run* a b c", target: "" } })
    expect(await rail.drag(`source/${from}`, `source/${onto}`, edge)).toEqual(line)
    await flushPromises()
    expect(rail.sessions("source").join(" ")).toBe(`run ${order}`)
    expect(sessionAPI.moveToProject).not.toHaveBeenCalled()
  })

  it("onto a closed project has its line at the project", async () => {
    await open({ sessions: { source: "talk", target: "a" }, expand: ["source"] })
    expect(await rail.drag("source/talk", "target")).toEqual(["after target"])
  })
})

describe("the line", () => {
  it("stays while the pointer is in the project, and goes when it leaves", async () => {
    await open()
    const drag = await rail.lift("source/talk")
    const out = (relatedTarget) =>
      rail.fire("dragleave", "target/none", drag, "after", { relatedTarget })
    await rail.fire("dragover", "target/none", drag)
    await out(rail.place("target"))
    expect(rail.line()).toEqual(["after target"])
    await out(document.body)
    expect(rail.line()).toEqual([])
  })

  it("draws its project again only where it changes", async () => {
    let drawn = 0
    const updated = function () {
      if (this.$props.project?.id === "target") drawn++
    }
    await open({ sessions: { source: "talk", target: "a b" }, mixins: [{ updated }] })
    const drag = await rail.lift("source/talk")
    for (const [onto, edge, line] of [
      ["target/a", "before", "before target/a"],
      ["target/a", "after", "after target/a"],
      ["target/b", "before", "before target/b"],
    ]) {
      drawn = 0
      for (let i = 0; i < 5; i++) await rail.fire("dragover", onto, drag, edge)
      expect([rail.line(), drawn]).toEqual([[line], 1])
    }
  })
})

describe("over a place that takes nothing", () => {
  it.each(["source", "source/talk", "title"])("(%s) a drag ends without a change", async (at) => {
    await open()
    const drag = await rail.lift("source/talk")
    await rail.fire("dragover", "target", drag)
    for (const type of ["dragenter", "dragover", "drop"]) {
      drag.dropEffect = "none"
      // Taken all the same, or the browser shows a sign that forbids it.
      expect((await rail.fire(type, at, drag)).defaultPrevented).toBe(true)
      if (type !== "drop") expect(drag.dropEffect).toBe("move")
      expect(rail.line()).toEqual(type === "dragenter" ? ["after target"] : [])
    }
    expect((await rail.fire("dragover", "target", drag)).defaultPrevented).toBe(false)
    await flushPromises()
    expect(changes()).toEqual([])
  })
})

it.each(["Files", "text/plain", "application/x-kt-tab"])(
  "a drag of %s is not for the side bar, also after one of its own",
  async (type) => {
    await open()
    await rail.lift("source/talk")
    for (const at of ["source", "source/talk", "target", "title", "tail"])
      for (const step of ["dragenter", "dragover", "drop"]) {
        const drag = carried(type)
        expect((await rail.fire(step, at, drag)).defaultPrevented).toBe(false)
        expect(drag.dropEffect).toBe("none")
      }
    await flushPromises()
    expect(changes()).toEqual([])
  },
)

it.each(["dragend", "drop"])("a drag that ended elsewhere (%s) is over", async (end) => {
  await open()
  const drag = await rail.lift("source")
  window.dispatchEvent(new Event(end))
  await rail.fire("drop", "target", drag)
  await flushPromises()
  expect(changes()).toEqual([])
})
