import { vi } from "vitest"

/** What a server knows of projects and their sessions; every call reads or changes it. */
export const server = {}

export const project = (id, more = {}) => ({
  ...{ id, path: `/work/${id}`, name: id, node: null, pinned: false },
  ...more,
})

const inGroup = (node, pinned) => (one) => one.node === node && one.pinned === pinned
const listed = () =>
  server.projects.map((one) => ({
    ...one,
    session_count: (server.saved[one.id] || []).length,
    running_count: server.open.filter((row) => row.project.id === one.id).length,
  }))

export const projectsAPI = {
  list: vi.fn(async () => ({ projects: listed() })),
  reorder: vi.fn(async ({ node, pinned, order }) => {
    const [mine, next] = [inGroup(node, pinned), order.map(({ id }) => id)]
    const byId = Object.fromEntries(server.projects.map((one) => [one.id, one]))
    server.projects = server.projects.map((one) => (mine(one) ? byId[next.shift()] : one))
    return { projects: listed() }
  }),
  getSessionOrder: vi.fn(async (id) => ({ order: server.order[id] || [] })),
  setSessionOrder: vi.fn(async (id, order) => ({ order: (server.order[id] = [...order]) })),
  add: vi.fn(),
  update: vi.fn(),
  forget: vi.fn(),
}

export const sessionAPI = {
  list: vi.fn(async ({ project: id }) => ({
    sessions: (server.saved[id] || []).map((name) => ({ name, title: name })),
  })),
  listOpen: vi.fn(async () => server.open),
  moveToProject: vi.fn(async (name, id) => {
    for (const [from, names] of Object.entries(server.saved))
      server.saved[from] = names.filter((one) => one !== name)
    server.saved[id] = [...(server.saved[id] || []), name]
    const to = server.projects.find((one) => one.id === id)
    const pending = server.waits && server.open.some((row) => row.saved_name === name)
    const now = { project: to, pwd: to.path, pwd_change_pending: pending }
    server.open = server.open.map((row) => (row.saved_name === name ? { ...row, ...now } : row))
    return now
  }),
}

/** `call` waits from now on, once, for `go()`, which answers it or fails with `error`. */
export function hold(call) {
  const real = call.getMockImplementation()
  let settle
  const gate = new Promise((resolve) => (settle = resolve))
  call.mockImplementationOnce(async (...args) => {
    const error = await gate
    if (error) throw error
    return real(...args)
  })
  return (error) => settle(error)
}

/** An open conversation of the saved session `name`. */
export const running = (name, in_) => ({
  ...{ id: `open-${name}`, runtime_id: `run-${name}`, saved_name: name, is_live: true },
  ...{ project: project(in_), pwd: `/work/${in_}`, pwd_change_pending: false },
})

/** `sessions` by project; a name with a star runs. */
export function resetServer(sessions = { source: "talk", target: "" }) {
  for (const call of [projectsAPI, sessionAPI].flatMap(Object.values)) call.mockReset()
  const names = (text) => text.split(" ").filter(Boolean)
  const plain = (text) => names(text).map((name) => name.replace("*", ""))
  const entries = Object.entries(sessions)
  Object.assign(server, {
    projects: [
      project("pin", { pinned: true }),
      project("source"),
      project("target"),
      project("far", { node: "worker" }),
    ],
    saved: Object.fromEntries(entries.map(([id, text]) => [id, plain(text)])),
    order: Object.fromEntries(entries.map(([id, text]) => [id, plain(text)])),
    open: entries.flatMap(([id, text]) =>
      names(text)
        .filter((name) => name.endsWith("*"))
        .map((name) => running(name.slice(0, -1), id)),
    ),
    waits: false,
  })
}
