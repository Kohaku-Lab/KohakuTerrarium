/** Agents outside KT that manage the whole KT (Symbionts): invite, see, write to, end. */

import api from "@/platform/api/api"
import { OUTLIVES_PAGE } from "@/platform/api/outlivesPage"

const one = (id, path = "") => `/symbionts/${encodeURIComponent(id)}${path}`

export const symbiontsAPI = {
  /** `{symbionts: [{id, name, left, here, waiting, deaf_since, works, unheard, last_seen, unread, open_work, questions}], invitations: [{guest_id, expires_at}]}` */
  async list() {
    return (await api.get("/symbionts")).data
  },
  /** `{code, text, guest_id, expires_at}`, as `guestsAPI.invite` gives it. */
  async invite({ at } = {}) {
    return (await api.post("/symbionts/invitations", { at })).data
  },
  /** End its stay, or take back an invitation. What it did stays readable. */
  async end(id) {
    return (await api.delete(one(id))).data
  },
  /** Delete the record of one that has left. */
  async forget(id) {
    return (await api.delete(one(id, "/record"), OUTLIVES_PAGE)).data
  },
  /** `{entries, more}`, newest first; `before` is the `seq` to go on from. */
  async timeline(id, { before, limit = 50 } = {}) {
    return (await api.get(one(id, "/timeline"), { params: { before, limit } })).data
  },
  async work(id) {
    return (await api.get(one(id, "/work"))).data
  },
  /** `files` are the parts of a message for pictures and files. */
  async say(id, text, files = []) {
    return (await api.post(one(id, "/messages"), { text, files })).data
  },
  /** Bring a file too large for a message; the path by which the message names it. */
  async bring(id, file) {
    const { data } = await api.post(one(id, "/files"), file, {
      params: { name: file.name },
      headers: { "Content-Type": "application/octet-stream" },
      timeout: 0,
    })
    return data.place
  },
  /** Answer the version `question` of something it asked. */
  async answer(id, question, action, values) {
    const path = `/questions/${encodeURIComponent(question)}`
    return (await api.post(one(id, path), { action, values })).data
  },
  /** The user has seen everything up to the entry `seq`. */
  async read(id, seq) {
    return (await api.post(one(id, "/read"), { seq })).data
  },
}
