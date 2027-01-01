/**
 * Studio REST client — talks to /api/studio/* only.
 *
 * Separate from platform/api/api.js by design: studio's backend is a
 * sibling router package, studio's frontend is an isolated
 * `/studio/**` tree. The shared client is fine, but the
 * endpoints + shapes live here so runner code can't accidentally
 * depend on studio's surface.
 */

import { folderHeader } from "@/features/studio/store/openFolder"
import { useHostsStore } from "@/platform/hosts/hosts"
import { SLOW_READ_TIMEOUT_MS } from "@/platform/api/apiDeadlines"
import { createClient } from "@/platform/api/client"
import { hostHeaders } from "@/platform/api/hostHeaders"
import { sayWhyRequestsFail } from "@/platform/api/readableErrors"
import { noteSaved } from "@/platform/pageVersion/unsavedWork"

// Same-origin by default, route through the active
// host when one is selected.  Mirrors platform/api/api.js.
const http = createClient({ timeout: 30000 })

http.interceptors.request.use((config) => {
  let hosts = null
  try {
    hosts = useHostsStore()
  } catch (_err) {
    hosts = null
  }
  const path = config.url || ""
  if (/^https?:\/\//.test(path)) return config
  const apiPath = path.startsWith("/") ? `/api/studio${path}` : `/api/studio/${path}`
  config.url = `${hosts?.activeHost?.url || ""}${apiPath}`
  config.headers = Object.assign(
    config.headers || {},
    folderHeader(),
    hostHeaders(hosts?.loginHost),
  )
  return config
})

http.interceptors.response.use(noteSaved)
sayWhyRequestsFail(http)

/** Unwrap FastAPI's { detail: {...} } error envelope into a plain Error. */
function unwrapError(err) {
  const detail = err?.response?.data?.detail
  if (detail && typeof detail === "object") {
    const e = new Error(detail.message || err.message)
    e.code = detail.code
    e.status = err.response.status
    e.raw = detail
    return e
  }
  return err
}

async function run(send) {
  try {
    const { data } = await send()
    return data
  } catch (err) {
    throw unwrapError(err)
  }
}

export const metaAPI = {
  health: () => run(() => http.get("/meta/health")),
  version: () => run(() => http.get("/meta/version")),
}

export const workspaceAPI = {
  get: () => run(() => http.get("/workspace")),
  /** `path` is a folder or an `@pkg` ref; "@" opens (and creates) the local project.
   *  With `unlessOpen` the server keeps the folder it has open, and answers with that one. */
  open: (path, { unlessOpen = false } = {}) =>
    run(() => http.post("/workspace/open", unlessOpen ? { path, unless_open: true } : { path })),
  close: () => run(() => http.post("/workspace/close")),
  /** Make the package `name` in `folder` of `parts` (paths in the workspace) and link it:
   *  `{name, root, needs}`. */
  makePackage: (body) =>
    run(() => http.post("/workspace/package", body, { timeout: SLOW_READ_TIMEOUT_MS })),
  project: () => run(() => http.get("/workspace/project")),
}

export const starterAPI = {
  list: (kind) => run(() => http.get("/starters", { params: kind ? { kind } : {} })),
  /** What creating `{kind, id, name, ...}` would write: `{files, ref?, entry?}`. */
  preview: (body) => run(() => http.post("/starters/preview", body)),
}

export const manifestAPI = {
  /** Append a workspace-authored module into kohaku.yaml. Idempotent;
   *  returns {added: false} when the entry already exists. */
  sync: (kind, name) => run(() => http.post("/workspace/manifest/sync", { kind, name })),
}

const placeOf = ({ kind, name }) =>
  ["creatures", "teams"].includes(kind)
    ? `/${kind}/${encodeURIComponent(name)}`
    : `/modules/${kind}/${encodeURIComponent(name)}`

/** Deleting a creature, a team or a part, `{kind, name}` with the name of its folder or file, and its way back. */
export const deletedAPI = {
  /** `{name, aside, days, users: {creatures, teams, gems}, together}`: `together` was in the same file, `aside` brings it back, "" when it is gone for good. */
  put: (thing) => run(() => http.delete(placeOf(thing), { timeout: SLOW_READ_TIMEOUT_MS })),
  /** `{items: [{id, kind, name, title, place, root, deleted_at, until, bytes}], bytes, days}`, the last one first. */
  list: () => run(() => http.get("/deleted")),
  /** `{restored: [{id, kind, name, was, title, root}], failed: [{title, error, said}]}`. */
  restore: (ids) => run(() => http.post("/deleted/restore", { ids }, { timeout: 0 })),
  /** Delete `ids` for good, or all with null: the list that is left, and the titles that `failed`. */
  end: (ids) => run(() => http.post("/deleted/delete", { ids }, { timeout: 0 })),
}

const promptAt = (name, rel) =>
  `/creatures/${encodeURIComponent(name)}/prompts/${rel.split("/").map(encodeURIComponent).join("/")}`

export const creatureAPI = {
  list: () => run(() => http.get("/creatures")),
  load: (name) => run(() => http.get(`/creatures/${encodeURIComponent(name)}`)),
  scaffold: (body) => run(() => http.post("/creatures", body)),
  save: (name, body) => run(() => http.put(`/creatures/${encodeURIComponent(name)}`, body)),
  /** Copy it into the caller's own project: the copy, and the `root` it is in. */
  copy: (name) => run(() => http.post(`/creatures/${encodeURIComponent(name)}/copy`)),
  readPrompt: (name, rel) => run(() => http.get(promptAt(name, rel))),
  writePrompt: (name, rel, content) => run(() => http.put(promptAt(name, rel), { content })),
}

/**
 * What is raised: the folder of a creature as text, or `{ of: "teams", name, member }`, where
 * `member` is the one a request is about, "" or absent for the whole team.
 */
const raised = (at, step = "") => {
  const { of, name } = typeof at === "string" ? { of: "creatures", name: at } : at
  return `/raise/${of}/${encodeURIComponent(name)}${step}`
}
/** The member of a team in the place `at`, for the servers that take one: undefined without one. */
const memberOf = (at) => at?.member || undefined
const theMember = (at, member) => raised(at, `/members/${encodeURIComponent(member)}`)

/** The two conversations of a creature or team that is raised (`trial`, `keeper`), and what a session leaves. */
export const raiseAPI = {
  /** Make an empty creature for the keeper to fill, known by its `wish` until it has a name: `{name}`. */
  begin: (wish = "") => run(() => http.post("/raise/creatures", { wish })),
  /** Which creatures, or `of` "teams", wait for the user or are at work: `{name: "asks" | "busy"}`. */
  /** `{[folder]: look}` of every creature of the open folder. */
  faces: () => run(() => http.get("/raise/faces")),
  marks: (of = "creatures") => run(() => http.get(`/raise/${of}`)),
  /** `{files, needs, trial, keeper, earlier, compared}`, of a team also `{members, grown_from,
   *  fresh}`. After it got another name `{moved_to}`; a creature that grew into a `team` names
   *  it, and a team that is one creature again says `{became}`. */
  look: (name) => run(() => http.get(raised(name))),
  /** `grows` says that the page shows teams, so that the keeper may make one. */
  open: (name, kind) =>
    run(() =>
      http.post(raised(name, "/open"), { kind, grows: true }, { timeout: SLOW_READ_TIMEOUT_MS }),
    ),
  /** Have the trial work in another folder; its conversation goes on. */
  workIn: (name, folder) => run(() => http.post(raised(name, "/works-in"), { folder })),
  /** Keep what it needs from the user, `{[variable]: value}`; "" forgets one. */
  give: (name, values) => run(() => http.post(raised(name, "/values"), { values })),
  /** Tell the keeper what of the creature the page has open, "" for all of it. */
  show: (name, what) => run(() => http.post(raised(name, "/shown"), { what })),
  /** Send the trial what the timer or schedule `trigger` sends when it is due. */
  wake: (name, trigger, creature = "") =>
    run(() =>
      http.post(raised(name, "/wake"), { trigger, creature }, { timeout: SLOW_READ_TIMEOUT_MS }),
    ),
  startOver: (name, kind) => run(() => http.post(raised(name, "/start-over"), { kind })),
  rename: (name, to, description = "") =>
    run(() => http.post(raised(name, "/name"), { name: to, description })),
  /** What a team is for, who is in it and how they talk: `{name, description, members: [{name,
   *  description, parts}], channels: [{name, description, listens, sends}], wires: [{from, to}]}`. */
  team: (at) => run(() => http.get(raised(at, "/team"))),
  /** Give a member another name. */
  renameMember: (at, member, to) =>
    run(() => http.post(`${theMember(at, member)}/name`, { name: to })),
  /** Take a member out; its files stay. `{of, name}` says what is raised then. */
  removeMember: (at, member) => run(() => http.delete(theMember(at, member))),
  /** Raise only the creature again that the team grew from, as it was then; the same answer. */
  backToOne: (at) => run(() => http.post(raised(at, "/back-to-one"), { as_before: true })),
  /** The creature as the keeper found it: `{id, generation, config, prompts, files: {path:
   *  {before, now}}}`; of a whole team also `members: [{name, change}]`. */
  before: (name) =>
    run(() => http.get(raised(name, "/before"), { params: { member: memberOf(name) } })),
  restore: (name, files) =>
    run(() => http.post(raised(name, "/restore"), { files, member: memberOf(name) })),
  /** Have the members of a team talk with each other as they did before the keeper. */
  restoreTalk: (name) => run(() => http.post(raised(name, "/restore"), { talk: true })),
  /** `{generations: [{id, at, by, why, now}], said}`: the newest first, and what it was tried with, the newest last. */
  generations: (name) => run(() => http.get(raised(name, "/generations"))),
  /** What `generation` changed since another one, or since the one before it; "now" is the present state: `{before, now: {id, config, prompts}, files}`. */
  changes: (name, generation, since) =>
    run(() =>
      http.get(raised(name, `/generations/${encodeURIComponent(generation)}/changes`), {
        params: { since, member: memberOf(name) },
      }),
    ),
  /** Its conversations with their last exchanges, and tokens and cost of all by part: `{trials, total, used, unread}`. */
  trials: (name, count = 20) =>
    run(() => http.get(raised(name, "/trials"), { params: { count }, timeout: 0 })),
  /** Tokens of what the loaded trial reads each time: `{loaded, tokens, window, parts, plugins}`. */
  sizes: (name) =>
    run(() => http.get(raised(name, "/sizes"), { params: { creature: memberOf(name) } })),
  /** Its skills with their text as `body`. */
  skills: (name) =>
    run(() => http.get(raised(name, "/skills"), { params: { creature: memberOf(name) } })),
  /** One part, `kind` is tool, subagent, plugin or skill: `{description, origin, file, own, module, users, …}`. */
  part: (name, kind, part) =>
    run(() =>
      http.get(raised(name, `/parts/${kind}/${encodeURIComponent(part)}`), {
        params: { creature: memberOf(name) },
      }),
    ),
  /** Write `{source}`, `{form}`, `{prompt}` or, of a skill, `{description, body}`; answers with the part. */
  writePart: (name, kind, part, change) =>
    run(() =>
      http.put(raised(name, `/parts/${kind}/${encodeURIComponent(part)}`), {
        ...change,
        creature: memberOf(name),
      }),
    ),
  /** Call a tool once as the creature on trial: `{ok, output, error, line, seconds}`. */
  tryTool: (name, tool, args) =>
    run(() =>
      http.post(
        raised(name, `/tools/${encodeURIComponent(tool)}/try`),
        { args, creature: memberOf(name) },
        { timeout: 0 },
      ),
    ),
  /** Make it, or that one member, what it was in `generation`; a comparison ends. */
  goBack: (name, generation) =>
    run(() =>
      http.post(raised(name, `/generations/${encodeURIComponent(generation)}`), undefined, {
        params: { member: memberOf(name) },
      }),
    ),
  /** Load two generations beside each other; "" is the present one. The left one goes
   *  without the plugin `without`. */
  compare: (name, left, right, without = "") =>
    run(() =>
      http.post(
        raised(name, "/compare"),
        { left, right, without },
        { timeout: SLOW_READ_TIMEOUT_MS },
      ),
    ),
  sayToBoth: (name, messages) => run(() => http.post(raised(name, "/compare/say"), { messages })),
  endComparison: (name) => run(() => http.delete(raised(name, "/compare"))),
  /** What the team of a session would be saved as: `{name, there, creatures, root}`. */
  teamOf: (session) => run(() => http.get(`/raise/sessions/${encodeURIComponent(session)}`)),
  saveTeam: (session, name, replace = false) =>
    run(() => http.post(`/raise/sessions/${encodeURIComponent(session)}/team`, { name, replace })),
  /** Make a creature of one in a session: `{name, root, conversation}`. */
  creatureFrom: (session, creature) =>
    run(() =>
      http.post(`/raise/sessions/${encodeURIComponent(session)}/creature`, {
        creature_id: creature,
      }),
    ),
}

export const moduleAPI = {
  list: (kind) => run(() => http.get(`/modules/${kind}`)),
  load: (kind, name) => run(() => http.get(`/modules/${kind}/${encodeURIComponent(name)}`)),
  scaffold: (kind, body) => run(() => http.post(`/modules/${kind}`, body)),
  save: (kind, name, body) =>
    run(() => http.put(`/modules/${kind}/${encodeURIComponent(name)}`, body)),
  /** The unsaved `body` as source and as form, as a save would leave it; writes nothing. */
  view: (kind, name, body) =>
    run(() => http.post(`/modules/${kind}/${encodeURIComponent(name)}/view`, body)),
  loadDoc: (kind, name) => run(() => http.get(`/modules/${kind}/${encodeURIComponent(name)}/doc`)),
  saveDoc: (kind, name, content) =>
    run(() => http.put(`/modules/${kind}/${encodeURIComponent(name)}/doc`, { content })),
  /** Copy it into the caller's own project: the copy, and the `root` it is in. */
  copy: (kind, name) => run(() => http.post(`/modules/${kind}/${encodeURIComponent(name)}/copy`)),
  del: (kind, name) =>
    run(() => http.delete(`/modules/${kind}/${encodeURIComponent(name)}?confirm=true`)),
  /** `{ref, name, entry, users}`: how a creature loads it and which creatures do. */
  wiring: (kind, name) =>
    run(() => http.get(`/modules/${kind}/${encodeURIComponent(name)}/wiring`)),
  /** Compile and load the saved module as a creature would: `{ok, errors, loaded}`. */
  check: (kind, name) =>
    run(() =>
      http.post(`/modules/${kind}/${encodeURIComponent(name)}/check`, undefined, {
        timeout: SLOW_READ_TIMEOUT_MS,
      }),
    ),
  /** Call the saved tool once with `{args, pwd}`: `{ok, output, error, line, seconds}`. */
  tryTool: (name, body) =>
    run(() => http.post(`/modules/tools/${encodeURIComponent(name)}/try`, body, { timeout: 0 })),
  plug: (kind, name, creatures) =>
    run(() => http.post(`/modules/${kind}/${encodeURIComponent(name)}/plug`, { creatures })),
  unplug: (kind, name, creatures) =>
    run(() => http.post(`/modules/${kind}/${encodeURIComponent(name)}/unplug`, { creatures })),
}

export const catalogAPI = {
  tools: () => run(() => http.get("/catalog/tools")),
  toolDoc: (name) => run(() => http.get(`/catalog/tools/${encodeURIComponent(name)}/doc`)),
  subagents: () => run(() => http.get("/catalog/subagents")),
  subagentDoc: (name) => run(() => http.get(`/catalog/subagents/${encodeURIComponent(name)}/doc`)),
  triggers: () => run(() => http.get("/catalog/triggers")),
  /** Each with the `hooks` it steps in at and what it `brings`. */
  plugins: () => run(() => http.get("/catalog/plugins")),
  /** Tokens that each part adds to every request, by name: `{tools, subagents, triggers}`. */
  sizes: () => run(() => http.get("/catalog/sizes", { timeout: SLOW_READ_TIMEOUT_MS })),
  inputs: () => run(() => http.get("/catalog/inputs")),
  outputs: () => run(() => http.get("/catalog/outputs")),
  models: () => run(() => http.get("/catalog/models")),
  pluginHooks: () => run(() => http.get("/catalog/plugin_hooks")),
  embeddingPresets: () => run(() => http.get("/catalog/embedding_presets")),
}

export const packagesAPI = {
  list: () => run(() => http.get("/packages")),
  creatures: (name) => run(() => http.get(`/packages/${encodeURIComponent(name)}/creatures`)),
  modules: (name, kind) =>
    run(() => http.get(`/packages/${encodeURIComponent(name)}/modules/${kind}`)),
}

export const templateAPI = {
  list: () => run(() => http.get("/templates")),
  render: (id, context) => run(() => http.post("/templates/render", { id, context })),
}

export const validateAPI = {
  creature: (config) => run(() => http.post("/validate/creature", { config })),
  module: (kind, source) => run(() => http.post("/validate/module", { kind, source })),
}

export const schemaAPI = {
  /** Fetch the option schema for a module entry.
   *
   * @param {{kind, name, type, module?, class_name?}} entry
   * @returns {Promise<{params: object[], warnings: object[]}>}
   */
  moduleSchema: (entry) => run(() => http.post("/module_schema", entry)),
}

export default {
  meta: metaAPI,
  workspace: workspaceAPI,
  starters: starterAPI,
  manifest: manifestAPI,
  creatures: creatureAPI,
  raise: raiseAPI,
  modules: moduleAPI,
  catalog: catalogAPI,
  packages: packagesAPI,
  templates: templateAPI,
  validate: validateAPI,
  schema: schemaAPI,
}
