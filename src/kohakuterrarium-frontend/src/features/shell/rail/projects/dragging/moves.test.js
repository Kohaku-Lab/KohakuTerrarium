/** A drop in the side bar shows at once what it does, and takes it back when KT refuses. */

import { flushPromises } from "@vue/test-utils"
import { ElMessage } from "element-plus"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { useConversationsStore } from "@/state/sessions/conversations"
import { useProjectsStore } from "@/state/sessions/projects/projects"
import { openRail } from "./rail"
import { hold, project, projectsAPI, server, sessionAPI } from "./server"

vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  ...(await import("./server")),
}))

let rail, told
const open = async (options) => (rail = await openRail(options))
beforeEach(() => {
  told = []
  for (const kind of ["error", "warning"])
    vi.spyOn(ElMessage, kind).mockImplementation((words) => told.push([kind, words]))
})
afterEach(() => {
  rail.leave()
  vi.restoreAllMocks()
})

const refused = (code) => ({ response: { status: 409, data: { code } } })
const counts = () =>
  ["source", "target"].map((id) => {
    const { session_count, running_count } = useProjectsStore().byId(id)
    return [session_count, running_count]
  })
const talk = () => useConversationsStore().rows.find((row) => row.saved_name === "talk")

/** Everything is read again meanwhile, as the poll of the page does it. */
async function readAll() {
  const projects = useProjectsStore()
  await Promise.all([
    projects.load({ force: true }),
    ...["source", "target"].map((id) => projects.loadSessions(id, { force: true })),
    useConversationsStore().fetchAll({ force: true }),
  ])
  await flushPromises()
}

describe.each([
  ["at rest", ""],
  ["that runs", "*"],
])("a session %s goes to another project", (_kind, star) => {
  const runs = star ? 1 : 0
  const [BEFORE, AFTER] = [
    [[1, runs], [2, 2 * runs]], // prettier-ignore
    [[0, 0], [3, 3 * runs]], // prettier-ignore
  ]
  const start = () => open({ sessions: { source: `talk${star}`, target: `a${star} b${star}` } })

  it.each([
    ["done", null, "a talk b", undefined],
    ["the move is refused", "move", "a b", /sandbox/i],
    ["only the place is refused", "order", "talk a b", /./],
  ])("%s", async (_how, fails, shown, words) => {
    await start()
    server.waits = true
    const [moves, orders] = [hold(sessionAPI.moveToProject), hold(projectsAPI.setSessionOrder)]
    const stale = hold(sessionAPI.list)
    const read = useProjectsStore().loadSessions("source", { force: true })
    await rail.drag("source/talk", "target/a")
    const there = () => [rail.sessions("source"), rail.sessions("target"), counts()]
    const moved = [[], ["a", "talk", "b"], AFTER]
    expect(there()).toEqual(moved)
    if (runs) expect(talk()).toMatchObject({ project: { id: "target" }, pwd: "/work/target" })
    await readAll()
    expect(there()).toEqual(moved)

    moves(fails === "move" && refused("sandbox_pinned"))
    await flushPromises()
    if (fails !== "move") expect(there()).toEqual(moved)
    if (fails === "order") server.order.target = []
    orders(fails === "order" && new Error("not written"))
    stale()
    await read
    await flushPromises()
    const kept = fails === "move"
    expect(rail.sessions("source")).toEqual(kept ? ["talk"] : [])
    if (fails !== "order") expect(rail.sessions("target").join(" ")).toBe(shown)
    else expect(rail.sessions("target").sort()).toEqual(["a", "b", "talk"])
    expect(counts()).toEqual(kept ? BEFORE : AFTER)
    if (runs) expect(talk().project.id).toBe(kept ? "source" : "target")
    if (runs) expect(talk().pwd_change_pending).toBe(!kept)
    const said = words ? [["error", expect.stringMatching(words)]] : []
    expect(told).toEqual(said)
  })
})

it("one that runs says that it moves after its turn, until it has", async () => {
  await open({ sessions: { source: "talk*", target: "" } })
  server.waits = true
  await rail.drag("source/talk", "target")
  await flushPromises()
  const waits = () => rail.wrapper.findAll("[data-test=project-move-pending]").length
  expect([rail.sessions("target"), waits()]).toEqual([["talk"], 1])
  server.open = server.open.map((row) => ({ ...row, pwd_change_pending: false }))
  await readAll()
  expect([rail.sessions("target"), waits()]).toEqual([["talk"], 0])
})

it("one whose folder could not be changed goes back, and that is said once", async () => {
  await open({ sessions: { source: "talk*", target: "" } })
  sessionAPI.moveToProject.mockImplementationOnce(async () => {
    const pwd_change_error = { code: "sandbox_pinned" }
    server.open = server.open.map((row) => ({ ...row, pwd_change_error }))
    return { pwd_change_error }
  })
  await rail.drag("source/talk", "target")
  await flushPromises()
  await readAll()
  expect(told).toEqual([["warning", expect.stringMatching(/sandbox/i)]])
  expect([rail.sessions("source"), rail.sessions("target")]).toEqual([["talk"], []])
  expect(server.order.target).toEqual([])
})

it.each([null, new Error("not written")])(
  "a closed project reads its list only once the session is in it (%s)",
  async (error) => {
    await open({ sessions: { source: "talk", target: "old" }, expand: ["source"] })
    const [moves, orders] = [hold(sessionAPI.moveToProject), hold(projectsAPI.setSessionOrder)]
    await rail.drag("source/talk", "target")
    sessionAPI.list.mockClear()
    await rail.toggle("target")
    expect(sessionAPI.list).not.toHaveBeenCalled()
    moves()
    await flushPromises()
    orders(error)
    await flushPromises()
    expect(rail.sessions("target")).toHaveLength(2)
    if (!error) expect(rail.sessions("target")).toEqual(["talk", "old"])
    expect(told).toHaveLength(error ? 1 : 0)
  },
)

it("names that are not shown yet keep their place in the order", async () => {
  await open({ sessions: { source: "", target: "a b" } })
  server.order.target = ["a", "elsewhere", "b"]
  await readAll()
  await rail.drag("target/a", "target/b")
  await flushPromises()
  expect(server.order.target).toEqual(["elsewhere", "b", "a"])
})

describe("an order that KT does not take", () => {
  it.each([
    ["projects", projectsAPI.reorder, ["source", "target"], () => rail.projects().slice(1, 3)],
    ["sessions", projectsAPI.setSessionOrder, ["target/a", "target/b"], () => rail.sessions("target")], // prettier-ignore
  ])("of %s is taken back", async (_what, call, [one, other], order) => {
    await open({ sessions: { source: "", target: "a b" } })
    const answers = hold(call)
    const before = order()
    await rail.drag(one, other)
    expect(order()).toEqual([...before].reverse())
    answers(new Error("not written"))
    await flushPromises()
    expect(order()).toEqual(before)
    expect(told).toEqual([["error", expect.any(String)]])
  })
})

it("a folder added, renamed or forgotten waits for the order that is written", async () => {
  await open()
  const answers = hold(projectsAPI.reorder)
  projectsAPI.add.mockResolvedValue(project("added"))
  projectsAPI.update.mockResolvedValue({ ...project("target"), name: "Renamed" })
  await rail.drag("source", "target")
  const store = useProjectsStore()
  const all = [store.add("/work/added"), store.rename("target", "Renamed"), store.forget("far")]
  await flushPromises()
  const calls = [projectsAPI.add, projectsAPI.update, projectsAPI.forget]
  expect(calls.map((call) => call.mock.calls.length)).toEqual([0, 0, 0])
  answers()
  expect(await Promise.all(all)).toEqual([project("added"), true, true])
  expect(calls.map((call) => call.mock.calls.length)).toEqual([1, 1, 1])
})
