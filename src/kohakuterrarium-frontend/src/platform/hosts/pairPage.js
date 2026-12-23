/** Pairs this page with a server that answers no page it does not know. */

import { hostHeaders } from "@/platform/api/hostHeaders"

const POLL_MS = 1500
const TIMEOUT_MS = 10000

async function post(url, path, body, headers = {}) {
  const answer = await fetch(`${url}/api/remote-access/${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...headers },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(TIMEOUT_MS),
  })
  return { ok: answer.ok, body: await answer.json().catch(() => ({})) }
}

/** Bring the code shown at the server: `{ ticket, number }`, or null when it is not the right one. */
export async function bringCode(url, code) {
  const { ok, body } = await post(url, "pages/start", { code })
  return ok && body.ticket ? body : null
}

/**
 * Wait until somebody at the server has answered: `{ state, key }` with the state
 * "allowed", "refused" or "gone", or null once `left()` says that nobody waits any more.
 */
export async function waitForAnswer(url, ticket, left) {
  while (!left()) {
    const { body } = await post(url, "pages/wait", { ticket }).catch(() => ({ body: null }))
    if (body && body.state !== "waiting") return { state: "gone", ...body }
    await new Promise((done) => setTimeout(done, POLL_MS))
  }
  return null
}

/** Tell a server to forget this page; it is no loss when that fails. */
export function forgetPage(host) {
  if (host?.pageKey) post(host.url, "self/leave", {}, hostHeaders(host)).catch(() => {})
}
