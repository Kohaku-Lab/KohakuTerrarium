/**
 * Pearls of one creature: what it made, with versions, kept in its session.
 * A `scope` is `{session, creature}`; the creature may run on another machine.
 */

import api from "@/platform/api/api"
import { imageUrl } from "@/platform/api/workspaceFiles"

const base = ({ session, creature }) =>
  `/sessions/${encodeURIComponent(session)}/creatures/${encodeURIComponent(creature)}/pearls`
const saved = ({ session, creature, pearl_id: pearlId }) =>
  `/pearls/${[session, creature, pearlId].map(encodeURIComponent).join("/")}`
const one = (scope, pearlId, versionId) =>
  `${base(scope)}/${encodeURIComponent(pearlId)}/versions/${encodeURIComponent(versionId)}`

// A deletion arrives even when the page is closed right after it.
const OUTLIVES_PAGE = { adapter: "fetch", fetchOptions: { keepalive: true } }

// The contents being read, by address.
const onTheWay = new Map()

/** Where the picture of an image pearl of a saved session is. */
export const savedPicture = ({ session, artifact }) =>
  `/api/sessions/${encodeURIComponent(session)}/artifacts/${artifact.split("/").map(encodeURIComponent).join("/")}`

export const pearlsAPI = {
  /** `{recorded, pearls}` by creature id for a whole session; a creature that could not be read soon is left out. */
  async session(session) {
    return (await api.get(`/sessions/${encodeURIComponent(session)}/pearls`)).data.creatures
  },
  /** The newest version of every pearl of all sessions: `{pearls, sessions, projects, total, unread}`. */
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
  /** The bytes of a version, of any size; those who ask while it is on its way share one answer. */
  blob(scope, pearlId, versionId) {
    const url = `${one(scope, pearlId, versionId)}/content`
    if (!onTheWay.has(url)) {
      const asked = api.get(url, { responseType: "blob", timeout: 0 })
      onTheWay.set(
        url,
        asked.then(({ data }) => data).finally(() => onTheWay.delete(url)),
      )
    }
    return onTheWay.get(url)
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
  /** Delete a pearl with every version; returns the updated list. */
  async remove(scope, pearlId) {
    const url = `${base(scope)}/${encodeURIComponent(pearlId)}`
    return (await api.delete(url, OUTLIVES_PAGE)).data
  },
  /** The newest version that this computer has of `{session, creature, pearl_id}`, by their saved names. */
  async saved(pearl) {
    return (await api.get(saved(pearl))).data
  },
  /**
   * Delete a pearl from each of its `in_sessions` that still has it; with `node_waits`,
   * the machines in `node` do it once they are back.
   */
  async removeSaved(pearl) {
    const asked = pearl.in_sessions.map((session) =>
      api.delete(saved({ ...pearl, session }), OUTLIVES_PAGE),
    )
    const answers = await Promise.allSettled(asked)
    const failed = answers.find(({ reason }) => reason && reason.response?.status !== 404)
    if (failed) throw failed.reason
    const nodes = answers.map(({ value }) => value?.data.node_waits && value.data.node)
    const node = [...new Set(nodes.filter(Boolean))].join(", ")
    return { node, node_waits: !!node }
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
