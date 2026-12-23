/**
 * Pearls of one creature: what it made, with versions, kept in its session.
 * A `scope` is `{session, creature}`; the creature may run on another machine.
 */

import api from "@/platform/api/api"
import { imageUrl } from "@/platform/api/workspaceFiles"

const base = ({ session, creature }) =>
  `/sessions/${encodeURIComponent(session)}/creatures/${encodeURIComponent(creature)}/pearls`
const one = (scope, pearlId, versionId) =>
  `${base(scope)}/${encodeURIComponent(pearlId)}/versions/${encodeURIComponent(versionId)}`

export const pearlsAPI = {
  /** `{recorded, pearls}` by creature id for a whole session; a creature that could not be read soon is left out. */
  async session(session) {
    return (await api.get(`/sessions/${encodeURIComponent(session)}/pearls`)).data.creatures
  },
  /** The newest version of every pearl of all sessions: `{pearls, sessions, total, unread}`. */
  async everywhere(params) {
    return (await api.get("/pearls", { params })).data
  },
  /** `{recorded, pearls}` on the branch `branchView` names, or the creature's own. */
  async list(scope, branchView = null) {
    const params = branchView ? { branch_view: JSON.stringify(branchView) } : {}
    return (await api.get(base(scope), { params })).data
  },
  /** One version; a page carries `html`, `data`, `allowed_hosts` and `state`. */
  async version(scope, pearlId, versionId) {
    return (await api.get(one(scope, pearlId, versionId))).data
  },
  async blob(scope, pearlId, versionId) {
    const url = `${one(scope, pearlId, versionId)}/content`
    return (await api.get(url, { responseType: "blob" })).data
  },
  /** A URL an `<img>` can load; revoke it when it is a `blob:` URL. */
  async image(scope, pearlId, versionId) {
    return imageUrl(await this.blob(scope, pearlId, versionId))
  },
  /** Keep `{kind, title, content}` as a new pearl; returns the updated list with its `pearl_id`. */
  async make(scope, pearl) {
    return (await api.post(base(scope), pearl)).data
  },
  /** Append `{based_on, content, title}` as the user's version; 409 when a newer one than `based_on` exists. */
  async save(scope, pearlId, own) {
    return (await api.post(`${base(scope)}/${encodeURIComponent(pearlId)}/versions`, own)).data
  },
  /** Tell the creature the script errors `[{message, line}]` of its page; `false` for an earlier version. */
  async failed(scope, pearlId, versionId, errors) {
    return (await api.post(`${one(scope, pearlId, versionId)}/errors`, { errors })).data.told
  },
  /** Append the version as the newest one; returns the updated list. */
  async restore(scope, pearlId, versionId) {
    return (await api.post(`${one(scope, pearlId, versionId)}/restore`)).data
  },
}
