/** Agents outside KT that take part in a session (Symbionts): invite them, list them, take them out. */

import api from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"

const base = (sessionId) => `/sessions/${encodeURIComponent(sessionId)}/guests`

export const guestsAPI = {
  /** `{guests: [{guest_id, name, privileged, here, last_seen, waiting, deaf_since, works, unheard}], invitations: [{guest_id, privileged, expires_at}]}` */
  async list(sessionId) {
    return (await api.get(base(sessionId))).data
  },
  /**
   * `{code, text, there, guest_id, privileged, expires_at, session}`, in this answer only. `text`
   * is for the agent; `at` is the address where it reaches the server, `there` the open one that
   * `text` names for another computer.
   */
  async invite(sessionId, { privileged = false, at } = {}) {
    return (await api.post(`${base(sessionId)}/invitations`, { privileged, at })).data
  },
  /** Take out a guest, here or away, or take back an invitation. */
  async remove(sessionId, guestId) {
    return (await api.delete(`${base(sessionId)}/${encodeURIComponent(guestId)}`)).data
  },
}

/** Why something with a guest failed; `t` gives it in the language of the page where it can. */
export function guestErrorText(t, err) {
  if (err?.response?.data?.detail?.code === "not_running") return t("chat.conflict.not_running")
  return apiErrorDetail(err)
}

const LOOPBACK = new Set(["127.0.0.1", "localhost", "[::1]"])

/** Whether only programs on this computer reach `address`. */
export const isLoopback = (address) => LOOPBACK.has(new URL(address).hostname)
