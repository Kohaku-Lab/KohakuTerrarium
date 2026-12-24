import { afterEach, describe, expect, it, vi } from "vitest"

import api, { projectsAPI, sessionAPI } from "@/platform/api/api"

afterEach(() => vi.restoreAllMocks())

it("moves a saved or live session to a project and returns pending state", async () => {
  const data = { pwd: "/target", pwd_change_pending: true }
  const put = vi.spyOn(api, "put").mockResolvedValueOnce({ data })
  expect(await sessionAPI.moveToProject("old session", "p_target")).toEqual(data)
  expect(put).toHaveBeenCalledWith("/sessions/old%20session/project", { project_id: "p_target" })
})

describe("projectsAPI", () => {
  it("replaces one node and pin group's order and preserves a found row's null node", async () => {
    const payload = { projects: [{ id: "found", position: 0 }], unassigned: {} }
    const put = vi.spyOn(api, "put").mockResolvedValue({ data: payload })
    const order = [{ id: "found", path: "/work/a", node: null }, { id: "saved" }]
    expect(await projectsAPI.reorder({ order, pinned: true, includeHidden: true })).toEqual(payload)
    expect(put).toHaveBeenCalledWith("/projects/order", {
      order,
      node: null,
      pinned: true,
      include_hidden: true,
    })
  })
})

describe("sessionAPI.list project filter", () => {
  it("sends project, order and an explicit sort, and leaves them out by default", async () => {
    const get = vi.spyOn(api, "get").mockResolvedValue({ data: { sessions: [], total: 0 } })
    await sessionAPI.list({ project: "p1", limit: 10, sort: "last_active", order: "desc" })
    expect(get).toHaveBeenCalledWith("/sessions", {
      params: { limit: 10, offset: 0, project: "p1", sort: "last_active", order: "desc" },
    })
    await sessionAPI.list({ project: "none" })
    expect(get).toHaveBeenLastCalledWith("/sessions", {
      params: { limit: 20, offset: 0, project: "none" },
    })
    await sessionAPI.list()
    expect(get).toHaveBeenLastCalledWith("/sessions", { params: { limit: 20, offset: 0 } })
  })
})
