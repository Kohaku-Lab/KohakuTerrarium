/** Agents outside KT that take part in a session (Symbionts): invite them, list them, take them out. */

import api from "@/platform/api/api"

const base = (sessionId) => `/sessions/${encodeURIComponent(sessionId)}/guests`

export const guestsAPI = {
  /** `{guests: [{guest_id, name, privileged, here, last_seen, waiting, deaf_since, works, unheard}], invitations: [{guest_id, privileged, expires_at}]}` */
  async list(sessionId) {
    return (await api.get(base(sessionId))).data
  },
  /**
   * `{code, text, guest_id, privileged, expires_at, session}`, in this answer only. `text` is
   * for the agent; `at` is the address where it reaches the server.
   */
  async invite(sessionId, { privileged = false, at } = {}) {
    return (await api.post(`${base(sessionId)}/invitations`, { privileged, at })).data
  },
  /** Take out a guest, here or away, or take back an invitation. */
  async remove(sessionId, guestId) {
    return (await api.delete(`${base(sessionId)}/${encodeURIComponent(guestId)}`)).data
  },
}

const LOOPBACK = new Set(["127.0.0.1", "localhost", "[::1]"])

/** Whether only programs on this computer reach `address`. */
export const isLoopback = (address) => LOOPBACK.has(new URL(address).hostname)
