/** Ask a server whether it answers, who it is and which login it still needs. */

import { isMixedContent } from "@/platform/hosts/address"
import { hostHeaders } from "@/platform/api/hostHeaders"

const TIMEOUT_MS = 8000
const GATEWAY_ERRORS = [502, 503, 504]
/** The refusal of a server that does not know the website this page comes from. */
export const PAGE_NOT_ALLOWED = "page_not_allowed"

/** The answer of a server, or null when none arrives until `stop`. */
async function ask(url, headers = {}, patience = TIMEOUT_MS, stop = new AbortController()) {
  const timer = setTimeout(() => stop.abort(), patience)
  try {
    const answer = await fetch(url, { headers, signal: stop.signal, cache: "no-store" })
    if (GATEWAY_ERRORS.includes(answer.status)) return null
    const body = await answer.json().catch(() => null)
    const wants = answer.headers?.get("x-auth-required") || ""
    return { ok: answer.ok, status: answer.status, body, wants }
  } catch {
    return null
  } finally {
    clearTimeout(timer)
  }
}

/** The browser may put a request on a connection that is dead, so another one goes out after this. */
export const AGAIN_MS = 1200

/**
 * What a KT server answers there within `patience` ms: `{ wants }`, the login it asks this
 * page for or "", and null without an answer. An empty `url` is the page's own server.
 */
export function sayHello(url = "", patience = TIMEOUT_MS) {
  const until = Date.now() + patience
  const waiting = new Set()
  return new Promise((resolve) => {
    let next = null
    function end(answer) {
      clearTimeout(next)
      resolve(answer)
      for (const stop of waiting) stop.abort()
    }
    async function begin() {
      const left = until - Date.now()
      if (left <= 0) return
      const stop = new AbortController()
      waiting.add(stop)
      next = setTimeout(begin, AGAIN_MS)
      const answer = await ask(`${url}/api/auth/capabilities`, {}, left, stop)
      waiting.delete(stop)
      if (answer || !waiting.size) end(answer)
    }
    void begin()
  })
}

/** Whether a KT server answers there, whatever it says. */
export const isReachable = async (url, patience) => Boolean(await sayHello(url, patience))

const wantsAccount = (answer) => answer?.body?.detail?.error === "auth_required"

/** Who is logged in on a server that does not tell with its name; undefined without an answer. */
async function askForUser(base, headers) {
  const me = await ask(`${base}/api/auth/me`, headers)
  if (!me) return undefined
  return me.ok ? me.body : null
}

/**
 * @typedef {"ok" | "page" | "token" | "login" | "unreachable" | "mixed" | "notKt"} HostStatus
 * @typedef {{ status: HostStatus, wrong?: boolean, name?: string, version?: string, user?: object | null,
 *   adminToken?: "off" | "missing" | "wrong" | "valid", capabilities?: object, firstAdmin?: "" | "make" | "ask" }} HostAnswer
 * `firstAdmin`: accounts are on without an administrator, and the caller may `make` one or has to `ask`.
 *
 * @param {{ url: string, token?: string, adminToken?: string, userToken?: string, pageKey?: string }} host  an empty `url` is the page's own server
 * @returns {Promise<HostAnswer>}  `wrong` says that the login sent was refused
 */
export async function probeHost(host) {
  const base = host.url || ""
  if (isMixedContent(base)) return { status: "mixed" }
  const known = await ask(`${base}/api/auth/capabilities`, hostHeaders({ pageKey: host.pageKey }))
  if (!known) return { status: "unreachable" }
  if (known.body?.detail?.error === PAGE_NOT_ALLOWED)
    return { status: "page", wrong: Boolean(host.pageKey) }
  const capabilities = known.ok && known.body?.auth
  if (!capabilities) return { status: "notKt" }

  const headers = hostHeaders(host)
  const answer = await ask(`${base}/api/auth/host`, headers)
  const refused = answer?.status === 401 && !wantsAccount(answer)
  // A server of an older version gives other pages no readable refusal.
  if (refused || (!answer && capabilities.host_token?.enabled))
    return { status: "token", wrong: Boolean(host.token), capabilities }
  if (!answer) return { status: "unreachable" }

  const described = answer.ok ? answer.body : null
  const { name = "", version = "", admin_token: adminToken = "" } = described || {}
  const accounts = capabilities.multi_user
  let user = null
  if (accounts?.enabled) user = described ? described.user : await askForUser(base, headers)
  const firstAdmin = described?.first_admin || ""
  const found = { name, version, adminToken, user, capabilities, firstAdmin }
  if (accounts?.mode === "required" && user === null)
    return { status: "login", wrong: Boolean(host.userToken), ...found }
  return { status: "ok", ...found }
}

/** Probe `urls` in turn until a KT server answers; the last failure otherwise, with its `url`. */
export async function findHost(urls, login) {
  let result = null
  for (const url of urls) {
    result = { url, ...(await probeHost({ ...login, url })) }
    if (!["unreachable", "notKt"].includes(result.status)) return result
  }
  return result
}
