/** Ask a server whether it answers, who it is and which login it still needs. */

import { isMixedContent } from "@/platform/hosts/address"
import { hostHeaders } from "@/platform/api/hostHeaders"

const TIMEOUT_MS = 8000
const GATEWAY_ERRORS = [502, 503, 504]
/** The refusal of a server that does not know the website this page comes from. */
export const PAGE_NOT_ALLOWED = "page_not_allowed"

/** The answer of a server, or null when none arrives. */
async function ask(url, headers = {}, patience = TIMEOUT_MS) {
  const stop = new AbortController()
  const timer = setTimeout(() => stop.abort(), patience)
  try {
    const answer = await fetch(url, { headers, signal: stop.signal, cache: "no-store" })
    if (GATEWAY_ERRORS.includes(answer.status)) return null
    const body = await answer.json().catch(() => null)
    return { ok: answer.ok, status: answer.status, body }
  } catch {
    return null
  } finally {
    clearTimeout(timer)
  }
}

/** Whether a KT server answers there within `patience` ms, whatever it says; an empty `url` is the page's own server. */
export const isReachable = async (url = "", patience = TIMEOUT_MS) =>
  (await ask(`${url}/api/auth/capabilities`, {}, patience)) !== null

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
