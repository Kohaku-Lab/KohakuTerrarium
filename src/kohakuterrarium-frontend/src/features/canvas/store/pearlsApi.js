/**
 * Pearls of one creature: what it made, with versions, kept in its session.
 * A `scope` is `{session, creature}`; the creature may run on another machine. With `pearl`,
 * its id, it is that one pearl by the names its session is saved under: it is reached whether
 * the session runs or not.
 */

import api from "@/platform/api/api"
import { OUTLIVES_PAGE } from "@/platform/api/outlivesPage"
import { imageUrl } from "@/platform/api/workspaceFiles"

const base = ({ session, creature, pearl }) =>
  pearl
    ? `/pearls/${encodeURIComponent(session)}/${encodeURIComponent(creature)}`
    : `/sessions/${encodeURIComponent(session)}/creatures/${encodeURIComponent(creature)}/pearls`
const saved = ({ session, creature, pearl }) =>
  `${base({ session, creature, pearl })}/${encodeURIComponent(pearl)}`
const one = (scope, pearlId, versionId) =>
  `${base(scope)}/${encodeURIComponent(pearlId)}/versions/${encodeURIComponent(versionId)}`

// The contents being read, by address.
const onTheWay = new Map()

/** Where the picture or video of a pearl of a saved session is. */
export const savedPicture = ({ session, artifact }) =>
  `/api/sessions/${encodeURIComponent(session)}/artifacts/${artifact.split("/").map(encodeURIComponent).join("/")}`

/** The same picture no larger than a card shows it. */
export const smallPicture = (pearl) => `${savedPicture(pearl)}?small=true`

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
    if (scope.pearl) return { recorded: true, pearls: [(await this.saved(scope)).pearl] }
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
  /**
   * The one pearl of `scope`: `{pearl, creature, state, running, machine, away, session}`.
   * `running` is the `{session, creature}` it can be used with now, `session` its row.
   */
  async saved(scope) {
    return (await api.get(saved(scope))).data
  },
  /** The `{session, creature}` that the pearls of a running creature are saved under. */
  async savedAs(scope) {
    return (await api.get(`${base(scope)}/saved-as`)).data
  },
  /** What a copy brings from outside the working folder, by name. */
  async lookBeforeGiving(scope) {
    return (await api.get(`${saved(scope)}/give`, { timeout: 0 })).data.outside
  },
  /** Give the person called `to` a copy of the newest version; answers `{to, left, pictures}`. */
  async give(scope, to) {
    return (await api.post(`${saved(scope)}/give`, { to }, { timeout: 0 })).data
  },
  /** Merge `state` into what the page of `scope` keeps. */
  async setState(scope, state) {
    await api.post(`${saved(scope)}/state`, { state }, OUTLIVES_PAGE)
  },
  /** Send `{name, data, origin}` from the page of `scope` to its creature, which has to run. */
  async send(scope, message) {
    return (await api.post(`${saved(scope)}/messages`, message)).data.status
  },
  /**
   * Delete a pearl from each of its `in_sessions` that still has it; with `node_waits`,
   * the machines in `node` do it once they are back.
   */
  async removeSaved(pearl) {
    const asked = pearl.in_sessions.map((session) =>
      api.delete(
        saved({ session, creature: pearl.creature, pearl: pearl.pearl_id }),
        OUTLIVES_PAGE,
      ),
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
