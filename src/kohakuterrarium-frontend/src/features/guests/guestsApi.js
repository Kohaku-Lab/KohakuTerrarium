/** Agents outside KT that take part in a session (Symbionts): invite them, list them, take them out. */

import api from "@/platform/api/api"

const base = (sessionId) => `/sessions/${encodeURIComponent(sessionId)}/guests`

export const guestsAPI = {
  /** `{guests: [{guest_id, name, privileged, here, last_seen, waiting}], invitations: [{guest_id, privileged, expires_at}]}` */
  async list(sessionId) {
    return (await api.get(base(sessionId))).data
  },
  /** `{code, guest_id, privileged, expires_at, session}`; the code is in this answer only. */
  async invite(sessionId, { privileged = false } = {}) {
    return (await api.post(`${base(sessionId)}/invitations`, { privileged })).data
  },
  /** Take out a guest, here or away, or take back an invitation. */
  async remove(sessionId, guestId) {
    return (await api.delete(`${base(sessionId)}/${encodeURIComponent(guestId)}`)).data
  },
}

const LOOPBACK = /^http:\/\/(127\.0\.0\.1|localhost|\[::1\]):8001$/

/**
 * The lines the user gives to the agent: `join` for a machine with KT, and
 * `fetch` + `run` for one that has only Python. `address` is where the agent
 * reaches the server; the usual local one is left out of `join`.
 */
export function joinLines(code, address) {
  const at = address.replace(/\/+$/, "")
  return {
    join: LOOPBACK.test(at) ? `kt-link join ${code}` : `kt-link join ${code} --at ${at}`,
    fetch: `curl -fsSO ${at}/api/link/kt-link.py`,
    run: `python kt-link.py join ${code} --at ${at}`,
  }
}
