/**
 * API client for KohakuTerrarium backend.
 *
 * The address is resolved dynamically per request:
 *
 *   - **same-origin mode** (default, ``kt serve`` / web build): the
 *     hosts store has no active host; we send relative ``/api/...``
 *     so the request hits whatever served the page.
 *   - **remote mode** (bundled-app build / user-added host): the
 *     hosts store has an active host; we send absolute
 *     ``http(s)://host:port/api/...``.
 *
 * Auth headers are injected per request from the active host record, or in
 * same-origin mode from the tokens saved for the page's own server.
 * "Higher level has priority" — when both L2 and L4 are configured,
 * L4 takes the ``Authorization`` slot and L2 moves to its dedicated
 * ``X-KT-Host-Token`` header:
 *
 *   | Layer | Header                          | When sent                |
 *   |-------|---------------------------------|--------------------------|
 *   | L2    | ``X-KT-Host-Token: <token>``    | active.token set         |
 *   | L3    | ``X-Admin-Token: <token>``      | active.adminToken set    |
 *   | L4    | ``Authorization: Bearer <tok>`` | active.userToken set     |
 *
 * The interceptor never falls back from L4 to L2 in the Authorization
 * slot — when L4 is present, that slot is L4's.  L2 always lives in
 * its dedicated header.  This keeps the mental model clean and
 * matches the backend's preferred wire shape (see
 * ``api/auth/gates/host_token.py``'s ``_bearer_from_http_headers`` docstring).
 *
 * A response interceptor converts 401 + ``X-Auth-Required`` headers
 * into UI prompts: ``host`` asks for the server's token, ``user`` opens
 * the LoginPane, ``admin`` opens the admin-token modal, then the original
 * request is retried.
 *
 * Resolution happens in a request interceptor so the SAME
 * ``api`` instance works for every consumer — no plumbing through
 * route components.  Components that need to react to host changes
 * subscribe to ``useHostsStore()`` directly.
 *
 * The hosts/auth stores are imported LAZILY inside the interceptor.
 * This avoids a circular import during module load (platform/api/api.js is
 * imported very early; the store needs Pinia which needs the Vue
 * app), and also keeps SSR / test bootstraps happy.
 */

import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import {
  GROK_USAGE_TIMEOUT_MS,
  LLM_CALL_TIMEOUT_MS,
  SLOW_READ_TIMEOUT_MS,
  mcpProbeTimeout,
  nodeProxiedTimeout,
} from "@/platform/api/apiDeadlines"
import { createClient, sendByFetch } from "@/platform/api/client"
import { askingAgain } from "@/platform/api/deadReads"
import { hostHeaders } from "@/platform/api/hostHeaders"
import { requestBegins } from "@/platform/api/lineUse"
import { PAGE_NOT_ALLOWED } from "@/platform/hosts/probe"
import { withBranchPaths } from "@/platform/api/historyPagePaths"
import { screenKind } from "@/platform/device/shellRule"
import { useLocaleStore } from "@/platform/i18n/locale"
import { noteSaved } from "@/platform/pageVersion/unsavedWork"
import { keepPrefsOn } from "@/platform/prefs/uiPrefs"
import { sayWhyRequestsFail } from "@/platform/api/readableErrors"
import { readRefusal } from "@/platform/api/refusals"
import { clearResumeProgress, setResumeProgress } from "@/platform/api/resumeProgress"
import { invalidateProviderModels } from "@/platform/api/providerModels"
import { doubtServer, heardServer } from "@/platform/ws/serverSilent"
import { openSocket } from "@/platform/ws/wsUrl"
import { nodeParams } from "@/platform/api/placeNode"

function encodeTarget(target) {
  return encodeURIComponent(target)
}

const HISTORY_PAGE_LIMIT_DEFAULT = 400
const HISTORY_PAGE_LIMIT_MAX = 400

// Build query params for a bounded history page. ``before`` and
// ``after`` are opaque string cursors and are mutually exclusive. The
// limit must be a positive number; it is clamped to the backend page
// bound when too large. The server rejects unbounded full-log reads.
function buildHistoryPageParams({ limit, before, after, history_id, stream } = {}) {
  const raw = limit ?? HISTORY_PAGE_LIMIT_DEFAULT
  if (typeof raw !== "number" || !Number.isFinite(raw) || raw < 1) {
    throw new Error("history page limit must be a positive number")
  }
  const clamped = Math.min(Math.floor(raw), HISTORY_PAGE_LIMIT_MAX)
  const params = { paged: true, limit: clamped, shared_paths: true }
  if (history_id != null) params.history_id = history_id
  if (stream != null) params.stream = stream
  if (before != null && after != null) {
    throw new Error("history page before/after cursors are mutually exclusive")
  }
  if (before != null) params.before = before
  if (after != null) params.after = after
  return params
}

/** How long to wait before a failed read of a running operation is tried again. */
export const OPERATION_POLL_MS = 1000
/** The pause after an answer; the server itself holds each read for up to a second. */
export const OPERATION_PAUSE_MS = 100
// Consecutive failed reads a running operation survives before it is reported lost.
const OPERATION_POLL_RETRIES = 5

/**
 * Send a request the server may answer with 202 and read it until it ends.
 * The server keeps the operation running, so no request here has a deadline
 * that long work could miss. Resolves to the final response.
 */
async function followOperation(config, onStatus) {
  let response = await api.request({
    ...config,
    params: { ...config.params, wait: false },
    timeout: 0,
  })
  let failures = 0
  while (response.status === 202) {
    const status = response.data
    onStatus?.(status)
    const pause = failures ? OPERATION_POLL_MS : OPERATION_PAUSE_MS
    await new Promise((resolve) => setTimeout(resolve, pause))
    try {
      response = await api.request({
        ...config,
        params: { ...config.params, operation: status.operation },
      })
      failures = 0
    } catch (err) {
      // An answer from the server is the operation's own outcome.
      if (err?.response || ++failures > OPERATION_POLL_RETRIES) throw err
    }
  }
  return response
}

/**
 * Requests whose work may outlast one response: same shape as ``api.post`` / ``api.delete``.
 * ``onStatus`` hears how far a post is.
 */
export const detached = {
  post: (url, data, config = {}, onStatus) =>
    followOperation({ ...config, method: "post", url, data }, onStatus),
  delete: (url, config = {}) => followOperation({ ...config, method: "delete", url }),
}

/**
 * A history-search request at ``paths[0]``, or at its former path ``paths[1]``
 * when the server is too old to know the first: it then answers 404, 405, or
 * with the page itself.
 */
async function historySearchRequest(sessionName, paths, config = {}) {
  const send = (path) =>
    api.request({ ...config, url: `/sessions/${encodeTarget(sessionName)}${path}` })
  try {
    const { data } = await send(paths[0])
    if (typeof data !== "string") return data
  } catch (err) {
    const { status, data } = err?.response || {}
    if (status !== 405 && !(status === 404 && data?.detail === "Not Found")) throw err
  }
  return (await send(paths[1])).data
}

/** Start a resume and follow it, showing its progress on the resuming row. */
async function followResume(sessionName, body, onProgress) {
  try {
    const response = await followOperation(
      { method: "post", url: `/sessions/${encodeTarget(sessionName)}/resume`, data: body },
      (status) => {
        setResumeProgress(sessionName, status)
        onProgress?.(status)
      },
    )
    return response.data
  } finally {
    clearResumeProgress(sessionName)
  }
}

const api = createClient({ timeout: 30000, adapter: askingAgain(sendByFetch) })

/**
 * A request without an answer after this lets the page look whether the server is there, and so
 * does an answer of which nothing more came for as long.
 */
const LATE_MS = 6000
const LATE_KEY = "__kt_late"
const ENDED_KEY = "__kt_ended"

api.interceptors.request.use((config) => {
  const wait = () => {
    clearTimeout(config[LATE_KEY])
    config[LATE_KEY] = setTimeout(doubtServer, LATE_MS)
  }
  wait()
  config.onAnswer = () => {
    heardServer()
    if (config[ENDED_KEY]) wait()
  }
  config[ENDED_KEY] = requestBegins()
  return config
})
const settled = (config, answer) => {
  clearTimeout(config?.[LATE_KEY])
  config?.[ENDED_KEY]?.()
  if (config) config[ENDED_KEY] = null
  if (answer) heardServer()
}
api.interceptors.response.use(
  (answer) => {
    settled(answer.config, answer)
    return answer
  },
  (error) => {
    settled(error.config, error.response)
    return Promise.reject(error)
  },
)

/** The path a request was asked for, which a retry starts from again. */
const PATH_KEY = "__kt_path"
const LOGIN_HEADERS = ["X-KT-Host-Token", "X-KT-Page-Key", "X-Admin-Token", "Authorization"]

api.interceptors.request.use((config) => {
  // useHostsStore() is safe at request time because requests only
  // fire after Vue + Pinia are mounted.  If pinia hasn't been
  // initialised yet (some test harnesses) the call throws — we
  // catch and fall through to same-origin mode.
  let hosts = null
  try {
    hosts = useHostsStore()
  } catch (_err) {
    hosts = null
  }
  // For same-origin we want ``/api/<path>``; for remote we want
  // ``<host>/api/<path>``.  Absolute URLs (rare — only the few
  // helpers that build their own) pass through unchanged.
  const path = config[PATH_KEY] ?? (config.url || "")
  const isAbsolute = /^https?:\/\//.test(path)
  if (isAbsolute) {
    return config
  }
  const apiPath = path.startsWith("/") ? `/api${path}` : `/api/${path}`
  config.headers = config.headers || {}
  config[PATH_KEY] = path
  config.url = `${hosts?.activeHost?.url || ""}${apiPath}`
  for (const [name, value] of Object.entries(hostHeaders(hosts?.loginHost)))
    if (!config.headers[name]) config.headers[name] = value
  return config
})

/** Was this 401 triggered by the L2 host gate, an L3 admin gate or an L4
 *  user gate?  Returns ``"host"`` / ``"admin"`` / ``"user"`` / ``null``. */
function _authRequiredKind(error) {
  const resp = error?.response
  if (!resp || resp.status !== 401) return null
  const hdr = resp.headers?.["x-auth-required"] || resp.headers?.["X-Auth-Required"]
  return ["host", "admin", "user"].includes(hdr) ? hdr : null
}

/** Mark a retried request so a second 401 doesn't infinite-loop. */
const RETRY_FLAG = "__kt_auth_retry"

api.interceptors.response.use(noteSaved, async (error) => {
  const kind = _authRequiredKind(error)
  if (!kind) {
    if (error.response?.data?.detail?.error === PAGE_NOT_ALLOWED) useAuthStore().notePageRefused()
    readRefusal(error)
    return Promise.reject(error)
  }
  const config = error.config || {}
  if (config[RETRY_FLAG]) {
    readRefusal(error)
    return Promise.reject(error)
  }
  let auth
  try {
    auth = useAuthStore()
  } catch (_err) {
    return Promise.reject(error)
  }
  // Whoever is refused in the end shows a sentence, also behind the login.
  readRefusal(error)
  config[RETRY_FLAG] = true
  const sent = config.headers?.["X-KT-Host-Token"] || ""
  // The retry goes out with the logins saved by then.
  for (const name of LOGIN_HEADERS) delete config.headers?.[name]
  if (kind === "host") {
    try {
      await auth.requestHostToken(sent)
    } catch (_err) {
      return Promise.reject(error)
    }
    return api.request(config)
  }
  if (kind === "admin") {
    try {
      await auth.requestAdminToken()
    } catch (_err) {
      return Promise.reject(error)
    }
    return api.request(config)
  }
  // kind === "user"
  try {
    await auth.requestLogin()
  } catch (_err) {
    return Promise.reject(error)
  }
  return api.request(config)
})
sayWhyRequestsFail(api)

/**
 * @typedef {{ name: string, path: string, description: string }} ConfigItem
 * @typedef {{ id: string, type: string, config_name: string, config_path: string, pwd: string, status: string, has_root: boolean, creatures: object[], channels: object[], created_at: string }} InstanceInfo
 * @typedef {{ id: string, role: string, content: string, timestamp: string, sender?: string, tool_calls?: object[] }} ChatMessage
 */

/** Config discovery */
export const configAPI = {
  /** @returns {Promise<ConfigItem[]>} */
  async listCreatures(opts = {}) {
    const params = opts.onNode ? { on_node: opts.onNode } : {}
    const { data } = await api.get("/configs/creatures", { params })
    return data
  },

  /** Of the creature or recipe at `path`: `{description, wakes_at}`, seconds since 1970 or null. */
  async beforeStart(path) {
    const { data } = await api.get("/configs/creatures/before-start", { params: { path } })
    return data
  },

  /** @returns {Promise<ConfigItem[]>} */
  async listTerrariums() {
    const { data } = await api.get("/configs/terrariums")
    return data
  },

  /**
   * Fetch server runtime info. When ``opts.onNode`` is a connected worker
   * (i.e. not ``"_host"``), the request includes ``?on_node=<node>`` so the
   * backend returns that worker's default working directory instead of the
   * host's cwd (B5). Standalone mode keeps the original behavior.
   *
   * @param {{ onNode?: string }} [opts]
   * @returns {Promise<{cwd: string, workdir: string, last_workdir: string, platform: string}>}
   */
  async getServerInfo(opts = {}) {
    const params = {}
    if (opts.onNode && opts.onNode !== "_host") params.on_node = opts.onNode
    const { data } = await api.get("/configs/server-info", { params })
    return data
  },

  /** Full diagnostic snapshot for the About panel. */
  async getDiagnostics() {
    const { data } = await api.get("/configs/server-info/diagnostics")
    return data
  },

  /** @returns {Promise<{name: string, model: string, provider: string, available: boolean, variation_groups?: Record<string, Record<string, object>>, selected_variations?: Record<string, string>}[]>} */
  async getModels() {
    const { data } = await api.get("/configs/models")
    return data
  },

  /** @returns {Promise<{name: string, description: string}[]>} */
  async getCommands() {
    const { data } = await api.get("/configs/commands")
    return data
  },
}

/** Runtime graph snapshot for the graph editor. */
export const runtimeGraphAPI = {
  async snapshot() {
    const { data } = await api.get("/runtime/graph")
    return data
  },
}

/** Terrarium lifecycle */
/** Another place for the tools of what starts; nothing for the computer it lives on. */
const placeOfStart = ({ worksAt = "", packageTools = false }) =>
  worksAt ? { works_at: worksAt, package_tools_here: packageTools } : {}

export const terrariumAPI = {
  /** @returns {Promise<{terrarium_id: string}>} */
  async create(configPath, pwd, name = null, opts = {}) {
    const body = { config_path: configPath, watched: true }
    Object.assign(body, placeOfStart(opts))
    if (pwd) body.pwd = pwd
    if (name) body.name = name
    if (name && opts.nameSuggested) body.name_suggested = true
    // Lab cluster site — backend defaults to "_host" if absent, so
    // standalone mode is unaffected.
    if (opts.onNode && opts.onNode !== "_host") body.on_node = opts.onNode
    const { data } = await detached.post("/sessions/active/terrariums", body)
    return data
  },

  async rename(id, name) {
    const { data } = await api.post(`/sessions/active/terrariums/${encodeTarget(id)}/rename`, {
      name,
    })
    return data
  },

  /** @returns {Promise<object[]>} */
  async list() {
    const { data } = await api.get("/sessions/active/terrariums")
    return data
  },

  /** @returns {Promise<object>} */
  async get(id) {
    const { data } = await api.get(`/sessions/active/terrariums/${encodeTarget(id)}`)
    return data
  },

  async stop(id) {
    await detached.delete(`/sessions/active/terrariums/${encodeTarget(id)}`)
  },

  /** @returns {Promise<object[]>} */
  async listChannels(id) {
    const { data } = await api.get(`/sessions/topology/${encodeTarget(id)}/channels`)
    return data
  },

  async addChannel(id, name, channelType = "queue", description = "") {
    const { data } = await api.post(`/sessions/topology/${encodeTarget(id)}/channels`, {
      name,
      channel_type: channelType,
      description,
    })
    return data
  },

  async renameChannel(id, channel, name) {
    const { data } = await api.post(
      `/sessions/topology/${encodeTarget(id)}/channels/${encodeURIComponent(channel)}/rename`,
      { name },
    )
    return data
  },

  /** Keep how the user arranged the `creatures` (ids) or `channels` (names) of a session. */
  async arrange(id, order) {
    const { data } = await api.put(`/sessions/topology/${encodeTarget(id)}/order`, order)
    return data
  },

  /** Change a channel's `description`, whether it is `closed`, or its `attention`. */
  async updateChannel(id, name, changes) {
    const { data } = await api.patch(
      `/sessions/topology/${encodeTarget(id)}/channels/${encodeURIComponent(name)}`,
      changes,
    )
    return data
  },

  /** Remove a channel; every member is unwired and the graph may split. */
  async removeChannel(id, name) {
    const { data } = await api.delete(
      `/sessions/topology/${encodeTarget(id)}/channels/${encodeURIComponent(name)}`,
    )
    return data
  },

  /** Merge graph ``b`` into graph ``a`` so both creature sets share
   * one engine graph. Returns ``{session_id, merged}`` where
   * ``session_id`` is the surviving graph id.
   *
   * ``channel`` (optional): when set, the backend's underlying
   * ``service.connect`` reuses that channel name instead of creating
   * a fresh auto-named ``{a}_to_{b}`` bridge.  Pass this when the
   * user dragged FROM an existing channel — otherwise the merge would
   * spawn a parallel channel alongside the user's, which is the
   * wrong UX. */
  /**
   * Let one creature of another session "send" or "listen" on a channel; its session becomes
   * part of the one of the channel.
   */
  async joinByChannel(sessionId, channel, creature, direction) {
    const { data } = await api.post(
      `/sessions/topology/${encodeTarget(sessionId)}/merge/${encodeTarget(creature.sessionId)}`,
      null,
      { params: { channel, creature: creature.id, direction } },
    )
    return data
  },

  /**
   * Send a message to a channel; one that is sent again with the same `messageId` counts
   * once. `replyTo` is the id of the message in the channel that this one answers.
   */
  async sendToChannel(id, channelName, content, sender = "human", replyTo = null, messageId = "") {
    const { data } = await api.post(
      `/sessions/topology/${encodeTarget(id)}/channels/${encodeURIComponent(channelName)}/send`,
      {
        content,
        sender,
        ...(replyTo ? { reply_to: replyTo } : {}),
        ...(messageId ? { message_id: messageId } : {}),
      },
    )
    return data
  },

  async connect(id, sender, receiver, channel = null, channelType = "queue") {
    const body = { sender, receiver, channel_type: channelType }
    if (channel) body.channel = channel
    const { data } = await api.post(`/sessions/topology/${encodeTarget(id)}/connect`, body)
    return data
  },

  async disconnect(id, sender, receiver, channel = null) {
    const body = { sender, receiver }
    if (channel) body.channel = channel
    const { data } = await api.post(`/sessions/topology/${encodeTarget(id)}/disconnect`, body)
    return data
  },

  async wireCreature(id, creatureId, channelName, direction) {
    const { data } = await api.post(
      `/sessions/topology/${encodeTarget(id)}/creatures/${encodeTarget(creatureId)}/wire`,
      {
        channel: channelName,
        direction,
      },
    )
    return data
  },

  async unwireCreature(id, creatureId, channelName, direction) {
    const { data } = await api.delete(
      `/sessions/topology/${encodeTarget(id)}/creatures/${encodeTarget(creatureId)}/wire`,
      {
        data: {
          channel: channelName,
          direction,
        },
      },
    )
    return data
  },

  /**
   * Get history for a creature/root in a terrarium.
   * Always requests a bounded page; the server rejects unbounded reads.
   */
  async getHistory(id, target) {
    return this.getHistoryPage(id, target)
  },

  async getHistoryDetail(id, target, { stream, ref, history_id }) {
    const { data } = await api.get(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(target)}/history/detail`,
      { params: { stream, ref, history_id } },
    )
    return data
  },

  /** Read one bounded live history page. */
  async getHistoryPage(id, target, options = {}) {
    const params = buildHistoryPageParams(options)
    const { data } = await api.get(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(target)}/history`,
      {
        params,
      },
    )
    return withBranchPaths(data)
  },

  /** `sendNow`: the turn makes way for the waiting message of that id; the creature returns to it. */
  async interruptCreature(id, name, { sendNow = "" } = {}) {
    const url = `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/interrupt`
    const { data } = await (sendNow ? api.post(url, { send_now: sendNow }) : api.post(url))
    return data
  },

  /** Have a creature go on with the turn that a crash cut off, or with `more` beyond the limit that ended it. */
  async goOn(id, name, { more = false } = {}) {
    const url = `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/go-on`
    const { data } = await api.post(url, { more })
    return data
  },

  /** While the service of its model does not answer: ask it now, or with `stop` give up. */
  async outage(id, name, { stop = false } = {}) {
    const url = `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/outage`
    const { data } = await api.post(url, { stop })
    return data
  },

  /** Start a stopped creature in place (it stays in its graph). */
  async startCreature(id, name) {
    const { data } = await api.post(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/start`,
    )
    return data
  },

  /** Stop a running creature without removing it from its graph. */
  async stopCreature(id, name) {
    const { data } = await api.post(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/stop`,
    )
    return data
  },

  async listCreatureJobs(id, name) {
    const { data } = await api.get(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/jobs`,
    )
    return data
  },

  /** What commands left running, of creatures that are gone too. */
  async listLeftRunning(id) {
    const { data } = await api.get(`/sessions/${encodeTarget(id)}/left-running`)
    return data
  },

  async endLeftRunning(id, leftId, node) {
    const { data } = await api.post(
      `/sessions/${encodeTarget(id)}/left-running/${encodeTarget(leftId)}/end`,
      null,
      {
        params: { node },
      },
    )
    return data
  },

  async promoteCreatureTask(id, name, jobId) {
    const { data } = await api.post(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/promote/${encodeTarget(jobId)}`,
    )
    return data
  },

  async stopCreatureTask(id, name, jobId) {
    const { data } = await api.post(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/tasks/${encodeTarget(jobId)}/stop`,
    )
    return data
  },

  async switchCreatureModel(id, name, model) {
    const { data } = await api.post(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/model`,
      {
        model,
      },
    )
    return data
  },

  /** Whether a creature `asks` before changes (null: it cannot), and `whose` choice that is. */
  async getAsking(id, name) {
    return (await api.get(`/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/asking`))
      .data
  },

  /** Whether a creature `has` the picture tool, its `model`, `last_pictures`, and `whose` choice they are. */
  async getPictures(id, name) {
    return (await api.get(`/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/pictures`))
      .data
  },

  /** Set `model` or `last_pictures`, null to follow the settings; answers like `getPictures`. */
  async setPictures(id, name, changes) {
    const at = `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/pictures`
    return (await api.put(at, changes)).data
  },

  /** The `keys` of the provider of a creature's model, the `wanted` one, and `whose` choice that is. */
  async getCreatureKeys(id, name) {
    return (await api.get(`/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/keys`))
      .data
  },

  /** Use the key `keyId` before the others, "" for the order of the settings; answers like `getCreatureKeys`. */
  async chooseCreatureKey(id, name, keyId) {
    const at = `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/keys`
    return (await api.put(at, { key_id: keyId })).data
  },

  /** Have it `ask`, go ahead (`free`), or do as `settings` say; answers like `getAsking`. */
  async setAsking(id, name, choice) {
    const at = `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/asking`
    return (await api.put(at, { choice })).data
  },

  /** Take back the "never ask again" said on `question`, for all it was about; answers like `getAsking`. */
  async askAsBefore(id, name, question) {
    const at = `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/asking/as-before`
    return (await api.post(at, { question })).data
  },

  /** One call with everything it was given and gave back; `which`: the query of `asked_call.py`. */
  async getCall(id, creature, jobId, which = {}) {
    const url = `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(creature)}/calls/${encodeTarget(jobId)}`
    const { data } = await api.get(url, { params: which })
    return data
  },

  /**
   * Read a creature sub-agent's inner conversation. Identify by live
   * ``job_id``, live-interactive ``name``, or persisted ``name`` + ``run``.
   * @returns {Promise<{name, run, job_id, live, interactive, messages, meta}>}
   */
  async getSubagentConversation(id, creature, { jobId, name, run } = {}) {
    const params = {}
    if (jobId) params.job_id = jobId
    if (name) params.name = name
    if (run != null) params.run = run
    const { data } = await api.get(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(creature)}/subagents/conversation`,
      { params },
    )
    return data
  },

  /** Send a message to a LIVE sub-agent. ``jobId`` targets the exact live
   *  run (disambiguates repeated runs of the same name); 409 when the run
   *  is not live. */
  async sendSubagentMessage(id, creature, name, content, jobId = "") {
    const body = { content }
    if (jobId) body.job_id = jobId
    const { data } = await api.post(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(creature)}/subagents/${encodeTarget(name)}/send`,
      body,
    )
    return data
  },

  /** Fetch live commands and skills for a terrarium creature */
  async getCreatureCommandInventory(id, name) {
    const { data } = await api.get(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/command-inventory`,
    )
    return data
  },

  /** Execute a slash command on a terrarium creature; the answer to a line `typed` into its conversation stays there */
  async executeCreatureCommand(id, name, command, args = "", typed = "") {
    const { data } = await detached.post(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/command`,
      {
        command,
        args,
        language: useLocaleStore().locale,
        typed,
      },
    )
    return data
  },

  /** Give a creature an input without its chat; `waiting` is set while its machine is away. */
  async sendInput(id, name, input) {
    const { data } = await api.post(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/input`,
      input,
    )
    return data
  },

  /** Answer questions of a creature without its chat; `waiting` has the answers held for its machine. */
  async sendAnswers(id, name, answers) {
    const path = `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/input/answers`
    const { data } = await api.post(path, { answers })
    return data
  },

  /** The `inputs` and the `answers` that wait until the creature's machine is back. */
  async waitingInput(id, name) {
    const { data } = await api.get(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/input`,
    )
    return data
  },

  /** The inputs that wait for a machine, for every creature of a session. */
  async waitingInputs(id) {
    const { data } = await api.get(`/sessions/${encodeTarget(id)}/input`)
    return data
  },

  /** Take back an input that waits; `withdrawn` is false when it is on its way. */
  async withdrawInput(id, name, eventId) {
    const { data } = await api.delete(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/input/${encodeTarget(eventId)}`,
    )
    return data
  },

  /** Take back the answer to a question that waits for a machine. */
  async withdrawAnswer(id, name, eventId) {
    const { data } = await api.delete(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(name)}/input/answers/${encodeTarget(eventId)}`,
    )
    return data
  },

  /** Files that differ from the last commit where the creature works; `root` picks another repository. */
  async getChanges(sid, cid, { root = "" } = {}) {
    const { data } = await api.get(
      `/sessions/${encodeTarget(sid)}/creatures/${encodeTarget(cid)}/changes`,
      { params: root ? { root } : {} },
    )
    return data
  },

  /** One changed file's hunks; `path` is relative to the repository `root`. */
  async getDiff(sid, cid, { path, oldPath = "", root = "", context = 3 }) {
    const params = { path, context }
    if (oldPath) params.old_path = oldPath
    if (root) params.root = root
    const { data } = await api.get(
      `/sessions/${encodeTarget(sid)}/creatures/${encodeTarget(cid)}/diff`,
      { params },
    )
    return data
  },

  /** The places of a creature's file changes that are taken back now, as `<change id>:<number>`. */
  async getUndone(sid, cid) {
    const { data } = await api.get(
      `/sessions/${encodeTarget(sid)}/creatures/${encodeTarget(cid)}/undone`,
    )
    return data.undone
  },

  /** Take `changes` back, oldest first, or make them `again`; `texts` are unsaved ones by path. */
  async undoChanges(sid, cid, { changes, again = false, texts = {} }) {
    const { data } = await api.post(
      `/sessions/${encodeTarget(sid)}/creatures/${encodeTarget(cid)}/undo`,
      { changes, again, texts },
    )
    return data
  },

  async getEnv(id, target) {
    const { data } = await api.get(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(target)}/env`,
    )
    return data
  },

  async getWorkingDir(id, target) {
    const { data } = await api.get(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(target)}/working-dir`,
    )
    return data
  },

  async setWorkingDir(id, target, path, { withUnused = false } = {}) {
    const { data } = await api.put(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(target)}/working-dir`,
      { path, with_unused: withUnused },
    )
    return data
  },

  async listPlugins(id, target) {
    const { data } = await api.get(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(target)}/plugins`,
    )
    return data
  },

  async listTriggers(id, target) {
    const { data } = await api.get(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(target)}/triggers`,
    )
    return data
  },

  /** Tell a creature `body.prompt` at set times; `id` names the check it replaces. */
  async setCheck(session, target, body, id = "") {
    const at = `/sessions/${encodeTarget(session)}/creatures/${encodeTarget(target)}/triggers`
    const { data } = id
      ? await api.put(`${at}/${encodeURIComponent(id)}`, body)
      : await api.post(at, body)
    return data
  },

  async removeCheck(session, target, id) {
    const at = `/sessions/${encodeTarget(session)}/creatures/${encodeTarget(target)}/triggers`
    const { data } = await api.delete(`${at}/${encodeURIComponent(id)}`)
    return data
  },

  async getSystemPrompt(id, target) {
    const { data } = await api.get(
      `/sessions/${encodeTarget(id)}/creatures/${encodeTarget(target)}/system-prompt`,
    )
    return data
  },
}

/** Standalone agent lifecycle */
export const agentAPI = {
  /** @returns {Promise<{agent_id: string}>} */
  async create(configPath, pwd, name = null, opts = {}) {
    const body = { config_path: configPath, watched: true }
    Object.assign(body, placeOfStart(opts))
    if (pwd) body.pwd = pwd
    if (name) body.name = name
    if (name && opts.nameSuggested) body.name_suggested = true
    if (opts.llm) body.llm = opts.llm
    if (opts.onNode && opts.onNode !== "_host") body.on_node = opts.onNode
    const { data } = await detached.post("/sessions/active/agents", body)
    return data
  },

  async rename(creatureId, name) {
    const { data } = await api.post(`/sessions/active/agents/${encodeTarget(creatureId)}/rename`, {
      name,
    })
    return data
  },

  /** Rename a creature inside a multi-creature session. */
  async renameWithin(sessionId, creatureId, name) {
    const { data } = await api.post(
      `/sessions/active/${encodeTarget(sessionId)}/creatures/${encodeTarget(creatureId)}/rename`,
      { name },
    )
    return data
  },

  /** @returns {Promise<object[]>} */
  async list() {
    const { data } = await api.get("/sessions/active/agents")
    return data
  },

  /** @returns {Promise<object>} */
  async get(id) {
    const { data } = await api.get(`/sessions/active/agents/${encodeTarget(id)}`)
    return data
  },

  async stop(id) {
    await detached.delete(`/sessions/active/agents/${encodeTarget(id)}`)
  },

  /** Regenerate the last assistant response.
   *
   * ``sessionId`` is the terrarium's session id (or ``"_"`` for a
   * standalone agent). ``creatureId`` is the target creature/agent
   * name. Old call sites that pass only an agent id can still call
   * ``regenerate(agentId)`` — the second arg defaults to the first.
   */
  async regenerate(
    sessionId,
    creatureId,
    { turnIndex, branchView, requestId, locator, onBusy } = {},
  ) {
    const sid = sessionId || "_"
    const cid = creatureId || sessionId
    const body = {}
    if (turnIndex != null) body.turn_index = turnIndex
    if (branchView && Object.keys(branchView).length) body.branch_view = branchView
    if (requestId) body.request_id = requestId
    if (onBusy) body.on_busy = onBusy
    if (locator) {
      body.target = {
        event_id: locator.eventId,
        turn_index: locator.turnIndex,
        branch_id: locator.branchId,
      }
    }
    // This POST blocks through the whole rerun turn — no client timeout.
    const { data } = await api.post(
      `/sessions/${encodeTarget(sid)}/creatures/${encodeTarget(cid)}/regenerate`,
      body,
      { timeout: 0 },
    )
    return data
  },

  /** Edit a user message at a given index and re-run */
  async editMessage(sessionId, creatureId, msgIdx, content, target = {}) {
    const body = { content }
    if (target.turnIndex != null) body.turn_index = target.turnIndex
    if (target.userPosition != null) body.user_position = target.userPosition
    if (target.branchView && Object.keys(target.branchView).length) {
      body.branch_view = target.branchView
    }
    if (target.requestId) body.request_id = target.requestId
    if (target.onBusy) body.on_busy = target.onBusy
    if (target.locator) {
      body.target = {
        event_id: target.locator.eventId,
        turn_index: target.locator.turnIndex,
        branch_id: target.locator.branchId,
      }
    }
    const sid = sessionId || "_"
    const cid = creatureId || sessionId
    // This POST blocks through the whole rerun turn — no client timeout.
    const { data } = await api.post(
      `/sessions/${encodeTarget(sid)}/creatures/${encodeTarget(cid)}/messages/${msgIdx}/edit`,
      body,
      { timeout: 0 },
    )
    return data
  },

  /** Rewind conversation to a point (drop messages onward) */
  async rewindTo(sessionId, creatureId, msgIdx) {
    const sid = sessionId || "_"
    const cid = creatureId || sessionId
    const { data } = await api.post(
      `/sessions/${encodeTarget(sid)}/creatures/${encodeTarget(cid)}/messages/${msgIdx}/rewind`,
    )
    return data
  },
}

/**
 * Per-creature configurable modules — unified runtime config surface
 * across plugins, provider-native tools, and any future module type.
 *
 * Backend: /api/sessions/{sid}/creatures/{cid}/modules{/{type}/{name}/...}
 *
 * For standalone agents, ``sid="_"`` and ``creatureId`` is the agent id.
 * For terrarium-attached creatures, ``sid`` is the terrarium id and
 * ``creatureId`` is the per-target id.
 */
export const moduleDefaultsAPI = {
  async list() {
    const { data } = await api.get("/settings/module-defaults")
    return data.modules || []
  },
  async patch(type, name, body) {
    const { data } = await api.put(
      `/settings/module-defaults/${encodeURIComponent(type)}/${encodeURIComponent(name)}`,
      body,
    )
    return data
  },
}

export const moduleAPI = {
  /** List every configurable module (any type) on this creature. */
  async list(sessionId, creatureId) {
    const { data } = await api.get(
      `/sessions/${encodeTarget(sessionId)}/creatures/${encodeTarget(creatureId)}/modules`,
    )
    return data?.modules || []
  },

  /** Read schema + current values for one module. */
  async getOptions(sessionId, creatureId, moduleType, name) {
    const { data } = await api.get(
      `/sessions/${encodeTarget(sessionId)}/creatures/${encodeTarget(creatureId)}/modules/${encodeURIComponent(moduleType)}/${encodeURIComponent(name)}/options`,
    )
    return data
  },

  /** Apply runtime option overrides to one module. */
  async setOptions(sessionId, creatureId, moduleType, name, values) {
    const { data } = await api.put(
      `/sessions/${encodeTarget(sessionId)}/creatures/${encodeTarget(creatureId)}/modules/${encodeURIComponent(moduleType)}/${encodeURIComponent(name)}/options`,
      { values: values || {} },
    )
    return data
  },

  /** Turn a plugin, tool or native tool on or off; tool responses carry a `warning` string. */
  async toggle(sessionId, creatureId, moduleType, name, enabled) {
    const { data } = await api.post(
      `/sessions/${encodeTarget(sessionId)}/creatures/${encodeTarget(creatureId)}/modules/${encodeURIComponent(moduleType)}/${encodeURIComponent(name)}/toggle`,
      { enabled },
    )
    return data
  },
}

const creatureServers = (sessionId, creatureId) =>
  `/sessions/${encodeTarget(sessionId)}/creatures/${encodeTarget(creatureId)}/mcp`

/** MCP servers of one creature alone; which it has is among its modules (`mcp`). */
export const creatureServersAPI = {
  /** `{for_whom, project, studio}`: for whom one can be, and the name of its config in Studio. */
  async choices(sessionId, creatureId) {
    const { data } = await api.get(creatureServers(sessionId, creatureId))
    return data
  },
  /** The servers a pasted text describes, and the places it leaves open; saves nothing. */
  async read(sessionId, creatureId, text) {
    const { data } = await api.post(`${creatureServers(sessionId, creatureId)}/read`, { text })
    return data
  },
  /** `whose`: for whom they are, `creature`, `session`, `project` or `everyone`. */
  async add(sessionId, creatureId, servers, whose = "creature") {
    const at = creatureServers(sessionId, creatureId)
    const { data } = await api.post(at, { servers, whose })
    return data
  },
  async move(sessionId, creatureId, name, whose, to) {
    const at = `${creatureServers(sessionId, creatureId)}/${encodeURIComponent(name)}`
    const { data } = await api.put(at, { whose, to })
    return data
  },
  async remove(sessionId, creatureId, name, whose = "creature") {
    const at = `${creatureServers(sessionId, creatureId)}/${encodeURIComponent(name)}`
    const { data } = await api.delete(at, { params: { whose } })
    return data
  },
}

/** Direct runtime output wiring between creatures. */
export const wiringAPI = {
  async listOutputs(sessionId, creatureId) {
    const { data } = await api.get(
      `/sessions/wiring/${encodeTarget(sessionId)}/creatures/${encodeTarget(creatureId)}/outputs`,
    )
    return data
  },

  async addOutput(sessionId, creatureId, target) {
    const { data } = await api.post(
      `/sessions/wiring/${encodeTarget(sessionId)}/creatures/${encodeTarget(creatureId)}/outputs`,
      target,
    )
    return data
  },

  async removeOutput(sessionId, creatureId, edgeId) {
    const { data } = await api.delete(
      `/sessions/wiring/${encodeTarget(sessionId)}/creatures/${encodeTarget(creatureId)}/outputs/${encodeURIComponent(edgeId)}`,
    )
    return data
  },
}

/** File operations */
const fileCalls = (node) => {
  const on = (params = {}) => ({ ...params, ...nodeParams(node) })
  const post = async (what, body) => (await api.post(`/files/${what}`, body, { params: on() })).data
  return {
    async getTree(root, depth = 1) {
      const { data } = await api.get("/files/tree", { params: on({ root, depth }) })
      return data
    },

    /** The files below `root` whose name or path holds `query`: `{children: [{path, name}]}`. */
    async findFiles(root, query) {
      const { data } = await api.get("/files/find", { params: on({ root, query }) })
      return data
    },

    async readFile(path) {
      const { data } = await api.get("/files/read", { params: on({ path }) })
      return data
    },

    async readBlob(path) {
      const { data } = await api.get("/files/raw", {
        params: on({ path }),
        responseType: "blob",
        timeout: 0,
      })
      return data
    },

    /** Free bytes of the disk that holds `path` or would hold it. */
    async freeSpace(path) {
      const { data } = await api.get("/files/space", { params: on({ path }) })
      return data.free
    },

    writeFile: (path, content) => post("write", { path, content }),

    /** Save a file's bytes; 409 when `path` exists and `replace` is not set. */
    async upload(path, body, { replace = false } = {}) {
      const { data } = await api.post("/files/upload", body, {
        params: on(replace ? { path, replace } : { path }),
        headers: { "Content-Type": "application/octet-stream" },
        timeout: 0,
      })
      return data
    },

    makeFolder: (path) => post("mkdir", { path }),

    rename: (path, to) => post("rename", { old_path: path, new_path: to }),

    /** Delete a file, or a folder with all it holds. */
    async remove(path) {
      const { data } = await api.post("/files/delete", { path }, { params: on(), timeout: 0 })
      return data
    },
  }
}

export const filesAPI = {
  ...fileCalls(""),

  /** The same calls for the files of a connected machine. */
  at: (node) => fileCalls(node),

  /** The folders in `path`, or where to begin without one, on the machine `node`. */
  async browseDirectories(path = null, { signal, node = "" } = {}) {
    const params = {}
    if (path) params.path = path
    Object.assign(params, nodeParams(node))
    const { data } = await api.get("/files/browse", { params, signal })
    return data
  },

  /** Save a file attached to a message of `scope.creature`; answers its `path`. */
  saveAttachment(scope, file) {
    return this.saveNew(scope, file.name, file, "attachments")
  },

  /**
   * Save a file in `folder` of the working directory of `scope.creature`, under a
   * name that is not taken; answers its `path`.
   */
  async saveNew({ session, creature }, name, body, folder = ".") {
    const { data } = await api.post("/files/upload", body, {
      params: { path: name, session, creature, folder },
      headers: { "Content-Type": "application/octet-stream" },
      timeout: 0,
    })
    return data
  },
}

/** Sessions API — covers both **active runtime sessions** (``listActive``
 *  / ``getActive`` / ``stopActive``) and saved-session lookups (``list`` /
 *  ``resume`` / ``getHistory`` / …). Active sessions all share one shape
 *  regardless of how the session was created (creature config or
 *  terrarium recipe); ``listActive`` is the canonical source for the
 *  dashboard, while the legacy ``agentAPI`` / ``terrariumAPI`` exports
 *  are kept for the per-creature URL methods.
 */
export const sessionAPI = {
  /** The same for a saved session, of its creature `agent`. */
  async getCall(session, agent, jobId, which = {}) {
    const url = `/sessions/${encodeTarget(session)}/calls/${encodeTarget(jobId)}`
    const { data } = await api.get(url, { params: { agent, ...which } })
    return data
  },

  async getSubagentConversation(session, { parent, jobId, name, run } = {}) {
    const params = { parent }
    if (jobId) params.job_id = jobId
    if (name) params.name = name
    if (run != null) params.run = run
    const { data } = await api.get(`/sessions/${encodeTarget(session)}/subagents/conversation`, {
      params,
    })
    return data
  },

  async listSubagents(session, { parent, jobId, name } = {}) {
    const params = {}
    if (parent) params.parent = parent
    if (jobId) params.job_id = jobId
    if (name) params.name = name
    const { data } = await api.get(`/sessions/${encodeTarget(session)}/subagents`, {
      params,
    })
    return data
  },

  /**
   * Conversations that are still open, whether live or dormant; `running` gives the live ones.
   * With the mark `since` the answer is what changed, `{mark, whole, rows, gone}`, or of an older
   * server the whole list. `told`: the change feed has said that something did.
   */
  async listOpen(ask = {}) {
    const { data } = await api.get("/sessions/open", { params: ask })
    return data
  },

  /** `{open, projects, recent}`: what a page that begins reads of the session files. */
  async sidebar() {
    const { data } = await api.get("/sidebar")
    return data
  },

  /** The names of the sessions the user `pinned`, and of those put away (`hidden`). */
  async getMarks() {
    const { data } = await api.get("/sessions/marks")
    return data
  },

  /** Set `pinned` or `hidden` of the sessions `names`; answers with all marks. */
  async setMarks(names, changes) {
    const { data } = await api.put("/sessions/marks", { names, ...changes })
    return data
  },

  /** How far the server's first look at its session files is, or null. */
  async indexReading() {
    const { data } = await api.get("/sessions/reading")
    return data?.reading || null
  },

  /**
   * Active sessions — list every running session. `onSilent` receives the
   * machines whose sessions are listed as last known, since they do not answer.
   */
  async listActive({ onSilent } = {}) {
    const { data, headers } = await api.get("/sessions/active")
    const silent = headers?.["x-kt-unanswered-nodes"] || ""
    onSilent?.(silent.split(",").filter(Boolean).map(decodeURIComponent))
    return data
  },

  /** Active session lookup — accepts either a ``session_id`` or a
   *  ``creature_id``; the backend resolver maps either to the same
   *  session so deep links from before a graph grew past one member
   *  keep working. */
  async getActive(id) {
    const { data } = await api.get(`/sessions/active/${encodeTarget(id)}`)
    return data
  },

  /** A session whose machine is away, as the server knew it last; 404 for another. */
  async getAway(id) {
    const { data } = await api.get(`/sessions/active/${encodeTarget(id)}/away`)
    return data
  },

  async stopActive(id) {
    const { data } = await detached.delete(`/sessions/active/${encodeTarget(id)}`)
    return data
  },

  /** Load a session from elsewhere again with all that its file names; it stays so. */
  async useAllParts(id) {
    const { data } = await detached.post(`/sessions/active/${encodeTarget(id)}/use-all-parts`)
    return data
  },

  /** Take back that a session stops or ends once its machine is back. */
  async keepActive(id) {
    const { data } = await api.post(`/sessions/active/${encodeTarget(id)}/keep`)
    return data
  },

  /** Add a creature from a config path into a running session. */
  async addCreature(id, { name, configPath, listenChannels = [], sendChannels = [] }) {
    const { data } = await detached.post(`/sessions/active/${encodeTarget(id)}/creatures`, {
      name,
      config_path: configPath,
      listen_channels: listenChannels,
      send_channels: sendChannels,
      watched: true,
    })
    return data
  },

  /**
   * Remove one creature from a running session; the graph may split. The
   * creatures it spawned go to its own creator, with `subtree` they go too.
   */
  async removeCreature(id, creatureId, { subtree = false } = {}) {
    const { data } = await detached.delete(
      `/sessions/active/${encodeTarget(id)}/creatures/${encodeTarget(creatureId)}`,
      subtree ? { params: { subtree: true } } : undefined,
    )
    return data
  },

  /** Change how many creatures may live below one: `limit` for it, `first` and `ratio` for its line. */
  async setSpawnBudget(id, creatureId, limits) {
    const { data } = await api.put(
      `/sessions/active/${encodeTarget(id)}/creatures/${encodeTarget(creatureId)}/spawn`,
      limits,
    )
    return data
  },

  async moveToProject(sessionName, projectId) {
    const { data } = await api.put(`/sessions/${encodeTarget(sessionName)}/project`, {
      project_id: projectId,
    })
    return data
  },

  async endConversation(conversationId) {
    const { data } = await detached.post(`/sessions/open/${encodeTarget(conversationId)}/end`)
    return data
  },

  // ── saved-session lookups ────────────────────────────────────────

  async list({
    limit = 20,
    offset = 0,
    search = "",
    refresh = false,
    configType = "",
    sort = "last_active",
    order = "",
    project = "",
    after = "",
    before = "",
    creature = "",
    gems = true,
    read = false,
    hidden = true,
    studio = false,
    pinnedFirst = false,
  } = {}) {
    const params = { limit, offset }
    if (!hidden) params.hidden = false
    if (studio) params.studio = true
    if (pinnedFirst) params.pinned_first = true
    if (after) params.after = after
    if (before) params.before = before
    if (creature) params.creature = creature
    if (!gems) params.gems = false
    if (read) params.read = true
    if (search) params.search = search
    if (refresh) params.refresh = true
    if (configType) params.config_type = configType
    if (sort !== "last_active" || order) params.sort = sort
    if (order) params.order = order
    if (project) params.project = project
    const { data } = await api.get("/sessions", {
      params,
      ...(refresh ? { timeout: SLOW_READ_TIMEOUT_MS } : {}),
    })
    return data
  },

  /** What the list can be narrowed to: `{ oldest, creatures: [{ name, count }] }`. */
  async choices() {
    const { data } = await api.get("/sessions/choices")
    return data
  },

  /** Save a session file, or the archive of one with its pictures; resolves to `{ name }`. */
  async importFile(file) {
    const { data } = await api.post("/sessions/import", file, {
      params: { name: file.name },
      headers: { "Content-Type": "application/octet-stream" },
      timeout: 0,
    })
    return data
  },

  /** Copy a session up to the end of `turn` of `agent` into a new one; resolves to its `{ name }`. */
  async forkAfter(sessionName, { turn, agent, branch }) {
    const { data } = await api.post(
      `/sessions/${encodeTarget(sessionName)}/fork`,
      { at_turn: turn, agent, branch },
      { timeout: SLOW_READ_TIMEOUT_MS },
    )
    return data
  },

  /** Inspect saved workspaces without creating a runtime. */
  async preflightResume(sessionName, opts = {}) {
    const body = {}
    if (opts.onNode) body.on_node = opts.onNode
    if (opts.members) body.members = opts.members
    if (opts.pwd) body.pwd = opts.pwd
    if (opts.workspaceOverrides) {
      body.workspace_overrides = opts.workspaceOverrides
    }
    if (opts.memberWorkspaceOverrides) {
      body.member_workspace_overrides = opts.memberWorkspaceOverrides
    }
    if (opts.memberPwdOverrides) {
      body.member_pwd_overrides = opts.memberPwdOverrides
    }
    const { data } = await api.post(`/sessions/${encodeTarget(sessionName)}/resume/preflight`, body)
    return data
  },

  /** @returns {Promise<{instance_id: string, type: string, session_name: string}>} */
  async resume(sessionName, opts = {}) {
    const body = {}
    if (opts.onNode) body.on_node = opts.onNode
    if (opts.members) body.members = opts.members
    if (opts.pwd) body.pwd = opts.pwd
    if (opts.workspaceOverrides) {
      body.workspace_overrides = opts.workspaceOverrides
    }
    if (opts.memberWorkspaceOverrides) {
      body.member_workspace_overrides = opts.memberWorkspaceOverrides
    }
    if (opts.memberPwdOverrides) {
      body.member_pwd_overrides = opts.memberPwdOverrides
    }
    if (opts.imageRepairConfirmation) body.image_repair_confirmation = opts.imageRepairConfirmation
    if (Object.keys(opts.memberImageRepairConfirmations || {}).length) {
      body.member_image_repair_confirmations = opts.memberImageRepairConfirmations
    }
    return followResume(sessionName, body, opts.onProgress)
  },

  /**
   * Search what a session has said and done.
   * @param {string} sessionName
   * @param {{q: string, mode?: string, k?: number, agent?: string,
   *          types?: string[], wait?: number}} opts  ``types``: only these types of
   *          event; ``wait``: seconds until it answers with what is read so far, and
   *          ``reading: {done, total}``
   */
  async searchHistory(
    sessionName,
    { q, mode = "auto", k = 10, agent = null, types = [], wait } = {},
  ) {
    const params = new URLSearchParams({ q, mode, k })
    if (agent) params.set("agent", agent)
    for (const type of types) params.append("type", type)
    if (wait !== undefined) params.set("wait", wait)
    return historySearchRequest(sessionName, ["/search", "/memory/search"], {
      params,
      timeout: SLOW_READ_TIMEOUT_MS,
    })
  },

  /**
   * Have a session's history read for the searches to come.
   * @param {string} sessionName
   * @param {number} wait  seconds until it answers
   * @returns {Promise<{done?: number, total?: number}>}  how far it is, empty when complete
   */
  async prepareSearch(sessionName, wait = 0) {
    const { data } = await api.post(`/sessions/${encodeTarget(sessionName)}/search/prepare`, null, {
      params: { wait },
      timeout: SLOW_READ_TIMEOUT_MS,
    })
    return data
  },

  /**
   * Get the vector-index status for a saved session.
   * @param {string} sessionName
   * @returns {Promise<{indexed: boolean, embedder: string|null, model: string|null,
   *                    dimensions: number|null, fts_blocks: number, vec_blocks: number,
   *                    agents: string[]}>}
   */
  async getIndexStatus(sessionName) {
    return historySearchRequest(sessionName, ["/search/status", "/memory/status"])
  },

  /**
   * Acknowledge a build request and return the WS URL for progress.
   * The actual work runs on the WS stream returned by ``openIndexBuildStream``.
   * @param {string} sessionName
   * @param {{embedder?: string, model?: string|null, dimensions?: number|null, force?: boolean}} body
   */
  async buildIndex(sessionName, body = {}) {
    const payload = {
      embedder: body.embedder || "auto",
      model: body.model || null,
      dimensions: body.dimensions || null,
      force: !!body.force,
    }
    return historySearchRequest(sessionName, ["/search/build", "/memory/build"], {
      method: "post",
      data: payload,
    })
  },

  /**
   * Open the WS that streams index-build progress. Caller is
   * responsible for closing the socket; the server closes after the
   * terminal ``{status: ok|failed|cancelled}`` frame.
   * @param {string} path  the ``websocket`` of the answer to ``buildIndex``
   * @param {{embedder?: string, model?: string|null, dimensions?: number|null,
   *          force?: boolean, onFrame: (frame: object) => void,
   *          onClose?: () => void, onError?: (e: Event) => void}} opts
   * @returns {WebSocket}
   */
  openIndexBuildStream(path, opts) {
    const params = new URLSearchParams()
    if (opts.embedder) params.set("embedder", opts.embedder)
    if (opts.model) params.set("model", opts.model)
    if (opts.dimensions) params.set("dimensions", String(opts.dimensions))
    if (opts.force) params.set("force", "true")
    const ws = openSocket(`${path}?${params.toString()}`)
    ws.onmessage = (e) => {
      try {
        opts.onFrame(JSON.parse(e.data))
      } catch (err) {
        opts.onError?.(err)
      }
    }
    ws.onerror = (e) => opts.onError?.(e)
    ws.onclose = () => opts.onClose?.()
    return ws
  },

  async getHistoryIndex(sessionName) {
    const { data } = await api.get(`/sessions/${encodeTarget(sessionName)}/history`)
    return data
  },

  async getHistory(sessionName, target) {
    return this.getHistoryPage(sessionName, target)
  },

  async getHistoryDetail(sessionName, target, { stream, ref, history_id }) {
    const { data } = await api.get(
      `/sessions/${encodeTarget(sessionName)}/history/${encodeTarget(target)}/detail`,
      { params: { stream, ref, history_id } },
    )
    return data
  },

  /** Read one bounded saved history page. */
  async getHistoryPage(sessionName, target, options = {}) {
    const params = buildHistoryPageParams(options)
    const { data } = await api.get(
      `/sessions/${encodeTarget(sessionName)}/history/${encodeTarget(target)}`,
      {
        params,
      },
    )
    return withBranchPaths(data)
  },

  /** Delete a session, a team on all its machines; `artifacts` includes its pictures, videos and other files. */
  async delete(sessionName, { artifacts = false, forGood = false } = {}) {
    const params = { artifacts, team: true, ...(forGood && { for_good: true }) }
    const { data } = await detached.delete(`/sessions/${encodeTarget(sessionName)}`, { params })
    return data
  },

  /** What deleting several sessions in one go concerns. */
  async describeDeletions(names) {
    const { data } = await api.post("/sessions/deletion", { names })
    return data
  },

  /**
   * Delete several sessions as `delete` does; answers which are gone and which `failed`.
   * `onStatus` gets the running operation, with its `done` of `total` once it knows them.
   */
  async deleteSeveral(names, { artifacts = false, forGood = false } = {}, onStatus) {
    const body = { names, artifacts, ...(forGood && { for_good: true }) }
    const { data } = await detached.post("/sessions/delete", body, {}, onStatus)
    return data
  },

  /** What deleting a session concerns: its other files, its pearls, its machine. */
  async describeDeletion(sessionName) {
    const { data } = await api.get(`/sessions/${encodeTarget(sessionName)}/deletion`, {
      params: { team: true },
    })
    return data
  },

  /** The last `limit` quoted exchanges plus title / summary / stop reason. */
  async getExchanges(sessionName, limit = 3) {
    const { data } = await api.get(`/sessions/${encodeTarget(sessionName)}/exchanges`, {
      params: { limit },
    })
    return data
  },

  /** Name a session; empty clears the name. */
  async setTitle(sessionName, title) {
    const { data } = await api.put(`/sessions/${encodeTarget(sessionName)}/title`, { title })
    return data
  },

  /** What became of the work its open proposals hand in: `{[id]: {in} | {gone}}`. */
  async questionsSince(sessionName) {
    const { data } = await api.get(`/sessions/${encodeTarget(sessionName)}/questions/since`)
    return data.since
  },

  /** Have all creatures of a session go on that the restart of `id` cut off. */
  async goOnAfterRestart(sessionId, id) {
    const { data } = await api.post(`/sessions/${encodeTarget(sessionId)}/go-on`, { id })
    return data
  },

  /** Say "no, or not now" to an open question; the session is not started for it. */
  async declineQuestion(sessionName, id) {
    const { data } = await api.post(
      `/sessions/${encodeTarget(sessionName)}/questions/${encodeTarget(id)}/decline`,
    )
    return data
  },

  /** Hand-write the one-line summary; empty hands it back to automatic writing. */
  async setSummaryText(sessionName, text) {
    const { data } = await api.put(`/sessions/${encodeTarget(sessionName)}/summary/text`, { text })
    return data
  },

  async refreshSummary(sessionName) {
    const { data } = await api.post(
      `/sessions/${encodeTarget(sessionName)}/summary/refresh`,
      undefined,
      {
        timeout: LLM_CALL_TIMEOUT_MS,
      },
    )
    return data
  },

  /** Sessions the server brought back (or failed to) after a restart. */
  /** The saved sessions that are being converted now, each with how far that is. */
  async converting() {
    return (await api.get("/sessions/converting")).data.converting
  },

  async getRestoreState() {
    const { data } = await api.get("/sessions/restore-state")
    return data
  },

  async retryRestore(path) {
    const { data } = await detached.post("/sessions/restore-state/retry", { path })
    return data
  },

  async dismissRestore(path) {
    const { data } = await api.post("/sessions/restore-state/dismiss", { path })
    return data
  },

  // ── V1 Viewer / Trace Viewer endpoints ──────────────────────────

  /**
   * Fork lineage + attached-agent DAG for the session-tree pane.
   * @returns {Promise<{session_name: string, session_id: string, nodes: object[], edges: object[]}>}
   */
  async getTree(sessionName) {
    const { data } = await api.get(`/sessions/${encodeTarget(sessionName)}/tree`)
    return data
  },

  /**
   * Overview-tab stats. ``agent`` narrows to one creature (default: all).
   */
  async getSummary(sessionName, agent = null) {
    const params = {}
    if (agent) params.agent = agent
    const { data } = await api.get(`/sessions/${encodeTarget(sessionName)}/summary`, {
      params,
      timeout: SLOW_READ_TIMEOUT_MS,
    })
    return data
  },

  /** What the sub-agents of a session used, as `totals.subagents` of the summary. */
  async getSubagentUsage(sessionName) {
    const { data } = await api.get(`/sessions/${encodeTarget(sessionName)}/summary`, {
      params: { only: "subagents" },
      timeout: SLOW_READ_TIMEOUT_MS,
    })
    return data
  },

  /**
   * Paginated turn-rollup rows. Drives trace timeline + collapsed turn list.
   *
   * Pass ``aggregate: true`` to get per-turn rows summed across every
   * agent in the session, with a ``breakdown`` array of per-agent
   * contributions. ``agent`` is ignored in that mode.
   *
   * @param {string} sessionName
   * @param {{agent?: string, fromTurn?: number, toTurn?: number, limit?: number, offset?: number, aggregate?: boolean}} opts
   */
  async getTurns(
    sessionName,
    {
      agent = null,
      fromTurn = null,
      toTurn = null,
      limit = 200,
      offset = 0,
      aggregate = false,
    } = {},
  ) {
    const params = { limit, offset }
    if (agent) params.agent = agent
    if (fromTurn != null) params.from_turn = fromTurn
    if (toTurn != null) params.to_turn = toTurn
    if (aggregate) params.aggregate = true
    const { data } = await api.get(`/sessions/${encodeTarget(sessionName)}/turns`, {
      params,
      timeout: SLOW_READ_TIMEOUT_MS,
    })
    return data
  },

  /**
   * Structured diff between two saved sessions.
   */
  async getDiff(sessionName, otherName, agent = null) {
    const params = { other: otherName }
    if (agent) params.agent = agent
    const { data } = await api.get(`/sessions/${encodeTarget(sessionName)}/diff`, {
      params,
      timeout: SLOW_READ_TIMEOUT_MS,
    })
    return data
  },

  /**
   * Export URL for a session in ``md`` / ``html`` / ``jsonl`` form.
   * Returns a string the browser can navigate to so the standard
   * download flow takes over (the backend sets Content-Disposition).
   */
  exportUrl(sessionName, format = "md", agent = null) {
    const params = new URLSearchParams({ format })
    if (agent) params.set("agent", agent)
    return `/api/sessions/${encodeURIComponent(sessionName)}/export?${params.toString()}`
  },

  /** The address of a session to give to somebody: its file, with its pictures if it has any. */
  wholeFileUrl(sessionName) {
    return `/api/sessions/${encodeURIComponent(sessionName)}/file?whole=true`
  },

  /** The address of a saved session's file as it is, also when it is damaged. */
  fileUrl(sessionName) {
    return `/api/sessions/${encodeURIComponent(sessionName)}/file`
  },

  /**
   * Compact per-event timing spans for the trace-tab lane overview.
   * @param {string} sessionName
   * @param {{agent?: string, limit?: number}} opts
   */
  async getTimeline(sessionName, { agent = null, limit = 20000, after = null } = {}) {
    const params = { limit }
    if (agent) params.agent = agent
    if (after !== null) params.after = after
    const { data } = await api.get(`/sessions/${encodeTarget(sessionName)}/timeline`, {
      params,
      timeout: SLOW_READ_TIMEOUT_MS,
    })
    return data
  },

  /**
   * Filtered events for one agent, cursor-paginated by ``event_id``.
   * @param {string} sessionName
   * @param {{agent?: string, turnIndex?: number, types?: string|string[], fromTs?: number, toTs?: number, limit?: number, cursor?: number}} opts
   */
  async getEvents(
    sessionName,
    {
      agent = null,
      turnIndex = null,
      types = null,
      fromTs = null,
      toTs = null,
      limit = 200,
      cursor = null,
    } = {},
  ) {
    const params = { limit }
    if (agent) params.agent = agent
    if (turnIndex != null) params.turn_index = turnIndex
    if (types) params.types = Array.isArray(types) ? types.join(",") : types
    if (fromTs != null) params.from_ts = fromTs
    if (toTs != null) params.to_ts = toTs
    if (cursor != null) params.cursor = cursor
    const { data } = await api.get(`/sessions/${encodeTarget(sessionName)}/events`, {
      params,
      timeout: SLOW_READ_TIMEOUT_MS,
    })
    return data
  },
}

/** Settings - API keys, custom models.
 *
 * Identity ops (keys, codex) accept an optional ``node`` argument that
 * routes the call to a specific worker's local credential store (see
 * src/kohakuterrarium/api/routes/identity/node_routing.py). Omit or
 * pass "_host" to hit the host's own store (the default standalone
 * behaviour). */
// A node-routed request also outlasts the host's wait on that worker.
const _nodeQuery = (node) =>
  node && node !== "_host" ? { params: { node }, timeout: nodeProxiedTimeout() } : undefined
/** The process that runs the creatures of this account: `{separate, state, …}`. */
export const ownNodeAPI = {
  async get() {
    const { data } = await api.get("/node")
    return data
  },
  async start() {
    const { data } = await api.post("/node/start")
    return data
  },
  async restart() {
    const { data } = await api.post("/node/restart")
    return data
  },
  async losses() {
    const { data } = await api.get("/node/losses")
    return data
  },
}

export const settingsAPI = {
  /** Session one-line summary settings: `{source, every_n_turns, model, sources, source_override}`. */
  async getSessionSummary() {
    const { data } = await api.get("/settings/session-summary")
    return data
  },
  async saveSessionSummary(values) {
    const { data } = await api.put("/settings/session-summary", values)
    return data
  },
  /** Spawn limits of the whole KT: `{first, ratio}`; `first` may be "unlimited". */
  async getSpawn() {
    const { data } = await api.get("/settings/spawn")
    return data
  },
  async saveSpawn(values) {
    const { data } = await api.put("/settings/spawn", values)
    return data
  },
  /** When channel messages are read: `{mode, quiet_seconds, messages, pause_seconds, active_turns}`. */
  async getAttention() {
    const { data } = await api.get("/settings/attention")
    return data
  },
  async saveAttention(values) {
    const { data } = await api.put("/settings/attention", values)
    return data
  },
  /** Where creatures run: `{process, can_separate, from_environment}`. */
  async getNode() {
    const { data } = await api.get("/settings/node")
    return data
  },
  async saveNode(values) {
    const { data } = await api.put("/settings/node", values)
    return data
  },
  /** How long log files are kept: `{keep_days}`, 0 is for ever. */
  async getLogs() {
    const { data } = await api.get("/settings/logs")
    return data
  },
  async saveLogs(values) {
    const { data } = await api.put("/settings/logs", values)
    return data
  },
  /** Where KT downloads from: `{kind, own, from_environment, now}`. */
  async getDownloads() {
    const { data } = await api.get("/settings/downloads")
    return data
  },
  async saveDownloads(values) {
    const { data } = await api.put("/settings/downloads", values)
    return data
  },
  async getKeys(node = "_host") {
    const { data } = await api.get("/settings/keys", _nodeQuery(node))
    return data
  },
  async saveKey(provider, key, node = "_host") {
    const cfg = _nodeQuery(node) || {}
    const { data } = await api.post("/settings/keys", { provider, key }, cfg)
    invalidateProviderModels(provider)
    return data
  },
  /** Add a key called `name` behind the others of `provider`; the answer has its `id`. */
  async addKey(provider, key, name, node = "_host") {
    const body = { provider, key, name }
    const { data } = await api.post("/settings/keys", body, _nodeQuery(node) || {})
    invalidateProviderModels(provider)
    return data
  },
  /** Change the `key` or `name` of the one with `id`, the `order` of all, or whether KT may `rotate` them. */
  async changeKeys(provider, change, node = "_host") {
    const url = `/settings/keys/${encodeURIComponent(provider)}`
    const { data } = await api.patch(url, change, _nodeQuery(node) || {})
    return data
  },
  /** Remove the key with `id` of `provider`, or its first one. */
  async removeKey(provider, node = "_host", id = "") {
    const url = `/settings/keys/${encodeURIComponent(provider)}`
    const { data } = await api.delete(
      id ? `${url}?id=${encodeURIComponent(id)}` : url,
      _nodeQuery(node),
    )
    invalidateProviderModels(provider)
    return data
  },
  async getBackends() {
    const { data } = await api.get("/settings/backends")
    return data
  },
  async discoverModels(name, { refresh = false, revalidate = false } = {}) {
    const url = `/settings/backends/${encodeURIComponent(name)}/models`
    const { data } = await api.post(url, undefined, {
      timeout: LLM_CALL_TIMEOUT_MS,
      params: {
        lang: useLocaleStore().locale,
        ...(refresh ? { refresh: true } : {}),
        ...(revalidate ? { revalidate: true } : {}),
      },
    })
    return data
  },
  /** Cache scope for discovered catalogs: the host these calls reach. */
  discoveryScope() {
    try {
      return useHostsStore().activeHostId || ""
    } catch (_err) {
      return ""
    }
  },
  async getBackendTypes() {
    const { data } = await api.get("/settings/backend-types")
    return data
  },
  async saveBackend(backend) {
    const { data } = await api.post("/settings/backends", backend)
    invalidateProviderModels(backend?.name)
    return data
  },
  /** Whether the address and key of a provider, and its `model`, are right; null when it has no address. `keyId`: with that key instead of the one in use. */
  async lookAtBackend(name, model = "", keyId = "") {
    const url = `/settings/backends/${encodeURIComponent(name)}/look`
    const { data } = await api.post(
      url,
      { model, ...(keyId ? { key_id: keyId } : {}) },
      { params: { lang: useLocaleStore().locale }, timeout: LLM_CALL_TIMEOUT_MS },
    )
    return data.look
  },
  /** Delete a user's provider, with `presets` its presets too; the answer says what lost its model. */
  async deleteBackend(name, { presets = false } = {}) {
    const { data } = await api.delete(`/settings/backends/${encodeURIComponent(name)}`, {
      params: { presets },
    })
    invalidateProviderModels(name)
    return data
  },
  /** Change `{enabled, tries, first_wait}` of what happens while a provider does not answer. */
  async saveOutage(name, fields) {
    const { data } = await api.put(`/settings/backends/${encodeURIComponent(name)}/outage`, fields)
    return data.outage
  },
  /** What the server knows of a model's price: `{price, subscription, read_on, source}`. */
  async getModelPrice(model) {
    const { data } = await api.get("/settings/prices", { params: { model } })
    return data
  },
  async getNativeTools() {
    const { data } = await api.get("/settings/native-tools")
    return data
  },
  async getProfiles() {
    const { data } = await api.get("/settings/profiles")
    return data
  },
  async saveProfile(profile) {
    const { data } = await api.post("/settings/profiles", profile)
    invalidateProviderModels(profile.provider)
    return data
  },
  async deleteProfile(name, provider) {
    if (!provider) {
      throw new Error("deleteProfile: provider is required (Phase 3 dropped the bare-name route)")
    }
    const target = `/settings/profiles/${encodeURIComponent(provider)}/${encodeURIComponent(name)}`
    const { data } = await api.delete(target)
    invalidateProviderModels(provider)
    return data
  },
  async getDefaultModel() {
    const { data } = await api.get("/settings/default-model")
    return data
  },
  async setDefaultModel(name) {
    const { data } = await api.post("/settings/default-model", { name })
    return data
  },
  async getCompactModel() {
    const { data } = await api.get("/settings/compact-model")
    return data
  },
  /** An empty name means the creature's own model. */
  async setCompactModel(name) {
    const { data } = await api.post("/settings/compact-model", { name })
    return data
  },
  /** The picture model of every creature, how many last pictures go along, and all models. */
  async getPictureSettings() {
    return (await api.get("/settings/pictures")).data
  },
  async savePictureSettings(changes) {
    return (await api.put("/settings/pictures", changes)).data
  },
  async addPictureModel(model) {
    return (await api.post("/settings/pictures/models", model)).data
  },
  async removePictureModel(provider, model) {
    return (await api.delete("/settings/pictures/models", { params: { provider, model } })).data
  },
  /** From how many tokens on an idle conversation is compacted: `{tokens, default}`, 0 for never. */
  async getCompactIdle() {
    const { data } = await api.get("/settings/compact-idle")
    return data
  },
  async saveCompactIdle(tokens) {
    const { data } = await api.put("/settings/compact-idle", { tokens })
    return data
  },
  // Raw config files (Settings → Advanced)
  async listConfigFiles() {
    const { data } = await api.get("/settings/config-files")
    return data
  },
  async readConfigFile(name) {
    const { data } = await api.get(`/settings/config-files/${encodeURIComponent(name)}/content`)
    return data
  },
  async writeConfigFile(name, content, sha256Expected = null) {
    const body = { content }
    if (sha256Expected) body.sha256_expected = sha256Expected
    const { data } = await api.put(
      `/settings/config-files/${encodeURIComponent(name)}/content`,
      body,
    )
    return data
  },
  // MCP server management
  async listMCP(node = "_host") {
    const { data } = await api.get("/settings/mcp", _nodeQuery(node))
    return data
  },
  /** The servers a pasted text describes, and the places it leaves open; saves nothing. */
  async readMCP(text) {
    const { data } = await api.post("/settings/mcp/read", { text })
    return data
  },
  async addMCP(server, node = "_host") {
    const { data } = await api.post("/settings/mcp", server, _nodeQuery(node))
    return data
  },
  async removeMCP(name, node = "_host") {
    const { data } = await api.delete(`/settings/mcp/${encodeURIComponent(name)}`, _nodeQuery(node))
    return data
  },
  /**
   * Partial in-place edit of an existing MCP server.
   * Send only the fields you want to change. With ``based_on``, the row it
   * was made from, a server that changed since answers 409 and saves nothing.
   * @param {string} name
   * @param {object} patch
   */
  async patchMCP(name, patch, node = "_host") {
    const target = `/settings/mcp/${encodeURIComponent(name)}`
    const { data } = await api.patch(target, patch, _nodeQuery(node))
    return data
  },
  /**
   * Probe an MCP server: connect, list_tools, disconnect.
   * ``probeTimeout`` is the server row's ``probe_timeout`` in seconds; ``changes`` are
   * tried without being saved.
   * @returns {Promise<{ok: boolean, error: string|null, tool_count: number|null, tools: string[], elapsed_ms: number|null}>}
   */
  async testMCP(name, probeTimeout = null, { node = "_host", changes } = {}) {
    const there = _nodeQuery(node)
    const { data } = await api.post(`/settings/mcp/${encodeURIComponent(name)}/test`, changes, {
      ...there,
      timeout: mcpProbeTimeout(probeTimeout) + (there ? nodeProxiedTimeout(2) : 0),
    })
    return data
  },
  /**
   * List installed creatures / terrariums that reference this server.
   * @returns {Promise<{name: string, kind: 'creature'|'terrarium', path: string}[]>}
   */
  async mcpUsage(name) {
    const { data } = await api.get(`/settings/mcp/${encodeTarget(name)}/usage`)
    return data
  },
  /**
   * What is left of the subscription of a provider, by the sign-in of a machine.
   * @returns {Promise<{status: 'ok'|'no_data'|'unavailable', captured_at?: number, windows: {name: string, minutes: number|null, used_percent: number, resets_at: number|null, measured_at: number|null}[], reset_cards?: {id: string, kind: 'five_hour'|'week', expires_at: number|null}[]}>}
   */
  async getPlanUsage(provider, node = "_host") {
    const there = _nodeQuery(node)
    const params = { provider, ...there?.params }
    const { data } = await api.get("/usage/plan", { ...there, params })
    return data
  },
  /**
   * Use up one of the `reset_cards` of `getPlanUsage`, which nothing gives back.
   * @returns {Promise<{outcome: 'used'|'gone'|'refused'|'unavailable'|'unknown', message?: string}>}
   */
  async useResetCard(provider, card, node = "_host") {
    const { data } = await api.post("/usage/plan/reset-card", { provider, card }, _nodeQuery(node))
    return data
  },
  async getCodexUsage(node = "_host") {
    const { data } = await api.get("/settings/codex-usage", _nodeQuery(node))
    return data
  },
  /**
   * Redeem a Codex rate-limit reset credit. ``idempotency_key`` must be
   * stable across retries of the same redeem so a double-submit can't
   * double-spend; ``credit_id`` targets a specific credit when known.
   * @returns {Promise<{outcome: 'reset'|'nothingToReset'|'noCredit'|'alreadyRedeemed', idempotency_key: string}>}
   */
  async codexResetConsume({ idempotencyKey, creditId } = {}, node = "_host") {
    const body = { idempotency_key: idempotencyKey || null, credit_id: creditId || null }
    const { data } = await api.post("/settings/codex-reset-consume", body, _nodeQuery(node))
    return data
  },
  async getCodexStatus(node = "_host") {
    const { data } = await api.get("/settings/codex-status", _nodeQuery(node))
    return data
  },
  async getGrokStatus(node = "_host") {
    const { data } = await api.get("/settings/grok-status", _nodeQuery(node))
    return data
  },
  /**
   * Node-local Grok subscription usage. The body is the normalized
   * contract only — never an upstream error or credential.
   */
  async getGrokUsage(node = "_host") {
    const { data } = await api.get("/settings/grok-usage", {
      ..._nodeQuery(node),
      timeout: GROK_USAGE_TIMEOUT_MS,
    })
    return data
  },
  /** `known`: this browser showed KT when all devices still had one look in common. */
  async getUIPrefs({ known = false } = {}) {
    const { data } = await api.get("/settings/ui-prefs", {
      params: { screen: screenKind(), ...(known && { known }) },
    })
    return data
  },
  /** `told`: this browser has these values, and nobody chose them now. */
  async updateUIPrefs(values, { told = false } = {}) {
    const { data } = await api.post("/settings/ui-prefs", { values, told, screen: screenKind() })
    return data
  },
}

// These requests last through a package's whole dependency install — no client timeout.
const DEPENDENCY_INSTALL = { timeout: 0 }

/** Registry browser */
/** `on_node` of a machine that is not the one KT runs on. */
const elsewhere = (node) => (node && node !== "_host" ? { on_node: node } : {})

export const registryAPI = {
  async listLocal() {
    const { data } = await api.get("/registry")
    return data
  },
  async install(url, name) {
    const { data } = await api.post("/registry/install", { url, name }, DEPENDENCY_INSTALL)
    return data
  },
  async uninstall(name, { onNode } = {}) {
    const { data } = await api.post(
      "/registry/uninstall",
      { name, ...elsewhere(onNode) },
      { timeout: SLOW_READ_TIMEOUT_MS },
    )
    return data
  },
  /** The packages that an update of all brings forward, `{name, version}` each. */
  async newer() {
    const { data } = await api.get("/registry/newer")
    return data
  },
  /** Install a package of this KT on the machine `onNode`, as it is here. */
  async bring(name, onNode) {
    const body = { name, on_node: onNode }
    const { data } = await api.post("/registry/bring", body, DEPENDENCY_INSTALL)
    return data
  },
  /** Update a single git-backed installed package. */
  async update(name, { onNode } = {}) {
    const { data } = await api.post(`/registry/${encodeURIComponent(name)}/update`, undefined, {
      ...DEPENDENCY_INSTALL,
      params: elsewhere(onNode),
    })
    return data
  },
  /** Aggregated list of plugin / tool / trigger / etc. extensions
   *  contributed by installed packages.
   *  @returns {Promise<{name, kind, package, package_version, description, module, editable}[]>}
   */
  // (also exposed as extensionsAPI.list — kept here for the
  // packages-tab cross-reference; UI components use extensionsAPI.)
  async listExtensions() {
    const { data } = await api.get("/registry/extensions")
    return data
  },
  /** Update every git-backed installed package. */
  async updateAll() {
    const { data } = await api.post("/registry/update-all", undefined, DEPENDENCY_INSTALL)
    return data
  },
  /** Its creatures and modules, `{kind, name, path}` each, and what a change of it means. */
  async parts(name) {
    const { data } = await api.get(`/registry/${encodeURIComponent(name)}/parts`)
    return data
  },
  /** Copy a creature or module into the caller's own project: `{kind, name, path}` there. */
  async copyPart(name, kind, part) {
    const { data } = await api.post(`/registry/${encodeURIComponent(name)}/copy`, {
      kind,
      name: part,
    })
    return data
  },
  /** List files inside an installed package. */
  async listFiles(name) {
    const { data } = await api.get(`/registry/${encodeURIComponent(name)}/files`)
    return data
  },
  /** Read one file from an installed package as UTF-8 text. */
  async readFile(name, path) {
    const { data } = await api.get(
      `/registry/${encodeURIComponent(name)}/files/${path
        .split("/")
        .map(encodeURIComponent)
        .join("/")}`,
    )
    return data
  },
  /** Write one file inside an installed package. */
  async writeFile(name, path, content, sha256Expected = null) {
    const body = { content }
    if (sha256Expected) body.sha256_expected = sha256Expected
    const { data } = await api.put(
      `/registry/${encodeURIComponent(name)}/files/${path
        .split("/")
        .map(encodeURIComponent)
        .join("/")}`,
      body,
    )
    return data
  },
}

/** Installed-package browser — one row per kt package (not per
 *  creature/terrarium).  Used by the Catalog tab's "Installed packages"
 *  accordion to show each package's full manifest contributions
 *  (creatures, terrariums, tools, plugins, llm_presets, io, triggers,
 *  skills, commands, user_commands, prompts).
 *
 *  Backend: ``/api/studio/packages`` (wraps ``packages.walk.list_packages``).
 */
export const packagesAPI = {
  /** The packages of this machine, or of `onNode`, with the linked ones whose folder is not there, marked ``missing``. */
  async list({ onNode } = {}) {
    const params = { with_missing: true, ...elsewhere(onNode) }
    const { data } = await api.get("/studio/packages", { params })
    return data
  },
  /** Ask what is newer than the packages there; whether the list has to be read again. */
  async look({ onNode } = {}) {
    const { data } = await api.post("/studio/packages/look", null, { params: elsewhere(onNode) })
    return data.news
  },
  async summary(name) {
    const { data } = await api.get(`/studio/packages/${encodeURIComponent(name)}`)
    return data
  },
}

/** Lab cluster control — Sites tab verbs (lab-host mode only). */
export const labAPI = {
  async status() {
    const { data } = await api.get("/lab/status")
    return data
  },
  async disconnectClient(nodeId) {
    const { data } = await api.post(`/lab/clients/${encodeURIComponent(nodeId)}/disconnect`)
    return data
  },
  /** Let a machine that was disconnected here join at its next try. */
  async connectAgain(nodeId) {
    const { data } = await api.post(`/lab/clients/${encodeURIComponent(nodeId)}/connect-again`)
    return data
  },
  /** Take a machine that is away off the list until it connects. */
  async takeOffList(nodeId) {
    const { data } = await api.delete(`/lab/clients/${encodeURIComponent(nodeId)}`)
    return data
  },
  async blockClient(nodeId, reason = "") {
    const { data } = await api.post(`/lab/clients/${encodeURIComponent(nodeId)}/block`, { reason })
    return data
  },
  async unblockClient(nodeId) {
    const { data } = await api.delete(`/lab/clients/blocklist/${encodeURIComponent(nodeId)}`)
    return data
  },
  async listBlocked() {
    const { data } = await api.get("/lab/clients/blocklist")
    return data
  },
  /** Which workers join again when their user logs in: `{workers: {name: {supported, on, gone}}}`. */
  async startsAtLogin() {
    const { data } = await api.get("/lab/clients/at-login")
    return data
  },
  async setStartAtLogin(nodeId, on) {
    const { data } = await api.put(`/lab/clients/${encodeURIComponent(nodeId)}/at-login`, { on })
    return data
  },
  async rotatePairingToken(account) {
    const { data } = await api.post("/lab/pairing-tokens/rotate", null, { params: { account } })
    return data
  },
}

/** Extensions catalog — flattened view of plugins / tools / triggers /
 *  io / llm-presets / skills / commands / prompts contributed by
 *  installed packages.
 */
export const extensionsAPI = {
  async list() {
    const { data } = await api.get("/registry/extensions")
    return data
  },
  async get(kind, name) {
    const { data } = await api.get(
      `/registry/extensions/${encodeURIComponent(kind)}/${encodeURIComponent(name)}`,
    )
    return data
  },
}

/** Process-wide stats surface (Stats tab). */
export const statsAPI = {
  /** @returns {Promise<{count, session_bytes, old_bytes, search_bytes, artifacts_bytes, total_bytes, session_dir}>} */
  async diskUsage() {
    const { data } = await api.get("/sessions/disk-usage")
    return data
  },

  /** Tokens and cost from `since` (ISO) on: in total and by session, the largest first. */
  async usage(since) {
    const { data } = await api.get("/usage", { params: { since } })
    return data
  },

  /** Aggregations over the cached session index — cheap, no rebuild. */
  async sessionStats() {
    const { data } = await api.get("/sessions/stats")
    return data
  },

  /**
   * Process-wide metrics snapshot — counters, sliding histograms, rate
   * buckets, gauges. Polled every 5 s by the Stats tab + the Dashboard
   * mini-strip. See ``api/routes/metrics.py`` for the shape contract.
   */
  async metrics() {
    const { data } = await api.get("/metrics/snapshot")
    return data
  },
}

/** Attach — informational policy hints consumed by Inspector Overview. */
export const attachAPI = {
  /** @returns {Promise<{policies: string[]}>} */
  async getCreaturePolicies(creatureId) {
    const { data } = await api.get(`/attach/policies/${encodeURIComponent(creatureId)}`)
    return data
  },

  /** @returns {Promise<{policies: string[]}>} */
  async getSessionPolicies(sessionId) {
    const { data } = await api.get(`/attach/session_policies/${encodeURIComponent(sessionId)}`)
    return data
  },
}

/**
 * Projects: working folders (plus the node for remote workers) that group
 * saved sessions. `id` is the server's; `project=none` on the session list
 * selects sessions in no project.
 */
export const projectsAPI = {
  /** GET /api/projects → `{projects, unassigned}`, in the server's order. */
  async list({ includeHidden = false } = {}) {
    const { data } = await api.get("/projects", { params: { include_hidden: includeHidden } })
    return data
  },

  /** POST /api/projects: adopt a folder; a missing local path is a 400. */
  async add({ path, node = null, name = null }) {
    const body = { path }
    if (node) body.node = node
    if (name) body.name = name
    const { data } = await api.post("/projects", body)
    return data
  },

  /** PUT /api/projects/order: replace the visible order of one node and pin group. */
  async reorder({ order, node = null, pinned = false, includeHidden = false }) {
    const { data } = await api.put("/projects/order", {
      order,
      node,
      pinned,
      include_hidden: includeHidden,
    })
    return data
  },

  async getSessionOrder(id) {
    const { data } = await api.get(`/projects/${encodeURIComponent(id)}/session-order`)
    return data
  },

  async setSessionOrder(id, order) {
    const { data } = await api.put(`/projects/${encodeURIComponent(id)}/session-order`, { order })
    return data
  },

  /** PATCH /api/projects/{id} with any of `name` (null resets), `pinned`, `hidden`. */
  async update(id, patch) {
    const { data } = await api.patch(`/projects/${encodeURIComponent(id)}`, patch)
    return data
  },

  /** GET /api/projects/{id}/mcp: its MCP servers and those for every creature, as `{name, about, source, enabled}`. */
  async servers(id) {
    const { data } = await api.get(`/projects/${encodeURIComponent(id)}/mcp`)
    return data.servers
  },

  /** What servers a pasted text describes, and what it leaves open; saves nothing. */
  async readServers(id, text) {
    const { data } = await api.post(`/projects/${encodeURIComponent(id)}/mcp/read`, { text })
    return data
  },

  async addServers(id, servers) {
    const { data } = await api.post(`/projects/${encodeURIComponent(id)}/mcp`, { servers })
    return data
  },

  async switchServer(id, name, enabled) {
    const at = `/projects/${encodeURIComponent(id)}/mcp/${encodeURIComponent(name)}`
    const { data } = await api.put(at, { enabled })
    return data
  },

  async removeServer(id, name) {
    const at = `/projects/${encodeURIComponent(id)}/mcp/${encodeURIComponent(name)}`
    const { data } = await api.delete(at)
    return data
  },

  /** DELETE /api/projects/{id}: drop what was saved about the folder. */
  async forget(id) {
    const { data } = await api.delete(`/projects/${encodeURIComponent(id)}`)
    return data
  },
}

// Worker requests the host makes in turn for one node status: snapshot, creatures, drive.
const NODE_STATUS_CALLS = 3

/**
 * Cluster (lab-host) nodes API.
 *
 * The lab-host mode exposes a list of connected sites (host + workers).
 * In standalone mode every endpoint but `labStatus` returns 404: ask that one first.
 * See ``api/routes/machines/nodes.py`` for the backend.
 *
 * Wire field is ``node_id`` (immutable contract).  Frontend code uses
 * ``siteId`` to avoid confusion with graph-node terminology — see
 * planned-frontend-modification.md §0.
 */
export const nodesAPI = {
  /**
   * GET /api/lab/status
   * @returns {Promise<{mode: string, lab_bind: string|null, clients: Array<object>}>}
   */
  async labStatus() {
    const { data } = await api.get("/lab/status")
    return data
  },

  /**
   * GET /api/nodes
   * @returns {Promise<{nodes: Array<{node_id: string, is_host: boolean, status: string, creatures: number|null}>}>}
   */
  async list() {
    const { data } = await api.get("/nodes", { timeout: nodeProxiedTimeout() })
    return data
  },

  /**
   * GET /api/nodes/:node_id/status
   * @param {string} nodeId
   * @returns {Promise<{node_id: string, is_host: boolean, ok: boolean, creatures: number, status_snapshot: object}>}
   */
  async status(nodeId) {
    const { data } = await api.get(`/nodes/${encodeURIComponent(nodeId)}/status`, {
      timeout: nodeProxiedTimeout(NODE_STATUS_CALLS),
    })
    return data
  },

  /**
   * POST /api/nodes/:node_id/deploy/creature
   * @param {string} nodeId
   * @param {string} workspacePath  Local absolute path to a creature directory.
   * @returns {Promise<{target_path: string, node_id: string}>}
   */
  async deployCreature(nodeId, workspacePath) {
    const { data } = await api.post(
      `/nodes/${encodeURIComponent(nodeId)}/deploy/creature`,
      { workspace_path: workspacePath },
      { timeout: nodeProxiedTimeout() },
    )
    return data
  },
}

keepPrefsOn(settingsAPI)

export default api
