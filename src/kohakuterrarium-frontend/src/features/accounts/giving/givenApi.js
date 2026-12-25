/** Copies between the accounts of a server; a Pearl is given with `pearlsAPI.give`. */

import api from "@/platform/api/api"

export const givenAPI = {
  /** The user names of those the user can give something to. */
  async people() {
    return (await api.get("/given/people")).data.people
  },
  /** What the user was given, the last first: `[{id, kind, session, title, by, at, seen}]`. */
  async list() {
    return (await api.get("/given")).data.given
  },
  async seen(ids) {
    await api.post("/given/seen", { ids })
  },
  /** What a copy of a saved session brings from outside its working folder, by name. */
  async lookAtSession(session) {
    const url = `/sessions/${encodeURIComponent(session)}/give`
    return (await api.get(url, { timeout: 0 })).data.outside
  },
  /** Give the person called `to` a copy of a saved session; answers `{to, title, left, pictures, away}`. */
  async giveSession(session, to) {
    const url = `/sessions/${encodeURIComponent(session)}/give`
    return (await api.post(url, { to }, { timeout: 0 })).data
  },
}
