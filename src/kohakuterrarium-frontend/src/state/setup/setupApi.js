/**
 * Setup of the host over HTTP: where it stands, connecting a model, how
 * creatures ask, and the tutorial. Texts arrive finished, in the language of
 * the page where the server has it.
 */

import { useHostsStore } from "@/platform/hosts/hosts"
import { useLocaleStore } from "@/platform/i18n/locale"
import api from "@/platform/api/api"
import { LLM_CALL_TIMEOUT_MS } from "@/platform/api/apiDeadlines"
import { hostHeaders } from "@/platform/api/hostHeaders"

const params = () => ({ lang: useLocaleStore().locale })

// How often an installation was begun or stopped here, counted when the server had done so.
let pressed = 0

/** What `ask` answers; when something was pressed meanwhile, without what KT installs. */
async function upToDate(ask) {
  const before = pressed
  const { data } = await ask()
  if (before === pressed) return data
  const { installs: _rows, starter: _card, ...rest } = data
  return rest
}

async function press(ask) {
  try {
    return (await ask()).data
  } finally {
    pressed++
  }
}

export const setupAPI = {
  /** What this caller may see of the setup; `installs` and `starter` are missing when they are out of date. */
  view() {
    return upToDate(() => api.get("/setup", { params: params() }))
  },
  /** The same after looking for logins, keys and servers on the host. */
  detect() {
    return upToDate(() => api.post("/setup/detect", null, { params: params() }))
  },
  /** Prepare the first session: `{creature, folder, message, waits}`. `choice` is `ready`, `own` or "". */
  async start(choice = "") {
    const opts = { params: params(), timeout: LLM_CALL_TIMEOUT_MS }
    return (await api.post("/setup/start", { choice }, opts)).data
  },
  /** The packages KT recommends and this user was not told of yet: `{offers}`. */
  async offers() {
    return (await api.get("/setup/offers", { params: params() })).data
  },
  /** Install one of them: `{offer, problem}`, one of the two null. */
  async take(name) {
    const at = `/setup/offers/${encodeURIComponent(name)}`
    // It blocks through the whole installation.
    return (await api.post(at, null, { params: params(), timeout: 0 })).data
  },
  /** Do not mention it to this user again. */
  async putAway(name) {
    await api.delete(`/setup/offers/${encodeURIComponent(name)}`)
  },
  /** What KT installs for the user: `{installs, starter}`, as in the view. */
  installs() {
    return upToDate(() => api.get("/setup/installs", { params: params() }))
  },
  /** Install it, or go on with it; the same answer. */
  install(id) {
    const at = `/setup/installs/${encodeURIComponent(id)}`
    return press(() => api.post(at, null, { params: params() }))
  },
  stopInstall(id) {
    const at = `/setup/installs/${encodeURIComponent(id)}`
    return press(() => api.delete(at, { params: params() }))
  },
  /** Take a line off the start page for good: `begin`, or what is being installed. */
  async quiet(about) {
    await api.post("/setup/quiet", { about })
  },
  /** Stop the attempt `name` to connect, or put away how it ended. */
  async endAttempt(name) {
    await api.delete("/setup/connect", { params: { attempt: name } })
  },
  /** `ask`, `free` or `later`; returns the question with what holds now. */
  async approvals(choice) {
    return (await api.post("/setup/approvals", { choice }, { params: params() })).data
  },
  async code(attempt, code) {
    await api.post("/setup/code", { attempt, code })
  },
  async answered() {
    await api.post("/setup/answered")
  },
  async dismiss() {
    await api.post("/setup/dismiss")
  },
  async reopen() {
    await api.post("/setup/reopen")
  },
  /** Stop reading the login of another application. */
  async withdraw(source) {
    await api.post("/setup/withdraw", { source })
  },
  async tutorial() {
    return (await api.get("/setup/tutorial", { params: params() })).data
  },
  /** `start`, `act`, `done`, `next`, `leave` or `remove`; the view, and what to do in `todo`. */
  async tutorialStep(action, body = {}) {
    const opts = { params: params(), timeout: LLM_CALL_TIMEOUT_MS }
    return (await api.post("/setup/tutorial", { action, ...body }, opts)).data
  },
}

/** Yields the events of one attempt to connect. It goes on when `signal` ends the reading. */
export const connectEvents = (request, signal) =>
  events({ method: "POST", body: JSON.stringify(request) }, signal)

/** Yields the events of the attempt that is there, from its beginning on; an error with `status` 404 when none is. */
export const followEvents = (signal) => events({ method: "GET" }, signal)

async function* events(what, signal) {
  const hosts = useHostsStore()
  const base = hosts.activeHost ? hosts.activeHost.url : ""
  const lang = encodeURIComponent(params().lang)
  const response = await fetch(`${base}/api/setup/connect?lang=${lang}`, {
    ...what,
    headers: { "Content-Type": "application/json", ...hostHeaders(hosts.loginHost) },
    signal,
  })
  if (!response.ok) {
    throw Object.assign(new Error(await errorText(response)), { status: response.status })
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ""
  for (;;) {
    const { done, value } = await reader.read()
    buffer += done ? decoder.decode() : decoder.decode(value, { stream: true })
    const lines = buffer.split("\n")
    // What stands after the last line break may still grow.
    buffer = done ? "" : lines.pop()
    for (const line of lines) if (line.trim()) yield JSON.parse(line)
    if (done) return
  }
}

async function errorText(response) {
  const body = await response.text()
  try {
    const { detail } = JSON.parse(body)
    if (typeof detail === "string") return detail
  } catch {
    /* the body is shown as it is */
  }
  return body || `HTTP ${response.status}`
}
