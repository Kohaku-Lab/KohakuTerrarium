import { absenceOf } from "@/state/machines/absent"
import { useClusterStore } from "@/state/machines/cluster"
import { useTabsStore } from "@/state/tabs/tabs"
import { useSessionRenameStore } from "@/state/sessions/names/sessionRename"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { agentAPI, sessionAPI, terrariumAPI } from "@/platform/api/api"
import { nodeAtWork } from "@/platform/api/placeNode"
import { TOGETHER_MS, createChangePoller } from "@/platform/ws/serverChanges/poller"

/**
 * Instances store — frontend's mirror of the engine's live sessions.
 *
 * One *session* per engine *graph*, regardless of how many creatures
 * live in it. Solo creatures and recipe-loaded terrariums share the
 * same shape; ``instance.creatures.length`` is the only "what does
 * this look like" signal panels need.
 *
 * ``instance.id`` always equals the canonical session_id (graph_id).
 * The frontend never needs to track creature_id-vs-graph_id divergence
 * — there is no divergence at the runtime layer.
 */
export const useInstancesStore = defineStore("instances", {
  state: () => ({
    /** @type {object[]} */
    list: [],
    /** @type {object | null} */
    current: null,
    loading: false,
    /** @type {ReturnType<typeof createChangePoller> | null} */
    _pollInterval: null,
    _subscribers: 0,
    _inflightFetch: null,
    /** id -> shared detail request and stops observed while it is in flight. */
    _inflightOne: {},
    /** Runtime invalidation generation; ordinary reads do not advance it. */
    _fetchSeq: 0,
    _hostScope: null,
  }),

  getters: {
    running: (state) => state.list.filter((i) => i.status === "running"),
    /** Sessions whose graph holds 2+ creatures (or recipe-loaded). */
    multiCreature: (state) => state.list.filter((i) => (i.creatures?.length || 0) > 1),
    /** Solo sessions — exactly one creature in the graph. */
    soloCreature: (state) => state.list.filter((i) => (i.creatures?.length || 0) <= 1),
  },

  actions: {
    _syncHostScope() {
      const scope = getRuntimeScope()
      if (this._hostScope !== scope) {
        ++this._fetchSeq
        this._inflightFetch = null
        this._inflightOne = {}
        this.current = null
        this.list = []
        this.loading = false
        this._hostScope = scope
      }
      return scope
    },

    /** Read the running sessions; resolves to `false` when the list was not replaced. */
    async fetchAll() {
      const scope = this._syncHostScope()
      if (this._inflightFetch) return this._inflightFetch
      this.loading = true
      const seq = this._fetchSeq
      const renameGeneration = useSessionRenameStore().generation
      const before = new Map(this.list.map((item) => [item.id, item]))
      let task
      task = (async () => {
        try {
          const sessions = await sessionAPI.listActive({
            onSilent: (nodeIds) => {
              if (scope === this._syncHostScope()) useClusterStore().setSilent(nodeIds)
            },
          })
          if (
            scope !== this._syncHostScope() ||
            seq !== this._fetchSeq ||
            renameGeneration !== useSessionRenameStore().generation
          )
            return false
          const previous = new Map(this.list.map((item) => [item.id, item]))
          if (this.current) previous.set(this.current.id, this.current)
          const refreshed = new Map([...previous].filter(([id, item]) => item !== before.get(id)))
          this.list = sessions.map((data) => {
            const fresh = refreshed.get(data.session_id)
            refreshed.delete(data.session_id)
            return fresh || _mergeSession(data, previous.get(data.session_id))
          })
          this.list.push(...refreshed.values())
          for (const instance of this.list) useTabsStore().updateSurfaceMeta(instance.id, instance)
          if (this.current) {
            this.current = this.list.find((item) => item.id === this.current.id) || null
          }
          return true
        } catch (err) {
          console.error("Failed to fetch instances:", err)
          return false
        } finally {
          if (this._inflightFetch === task) {
            this.loading = false
            this._inflightFetch = null
          }
        }
      })()
      this._inflightFetch = task
      return task
    },

    async fetchOne(id) {
      this._syncHostScope()
      // Route navigation and the 5 s attach-tab poll can request the
      // same instance while a slow lookup is unanswered; share one
      // request instead of stacking duplicates. fetchAll already has
      // the equivalent single-request guard. Sharers inherit the first
      // caller's result or rejection — an error here is shared by
      // everyone joined on the request (every call site catches).
      const existing = this._inflightOne[id]
      if (existing) return existing.promise
      const request = { promise: null, stopped: new Set() }
      this._inflightOne[id] = request
      const task = this._fetchOneNow(id, request).finally(() => {
        if (this._inflightOne[id]?.promise === task) delete this._inflightOne[id]
      })
      request.promise = task
      return task
    },

    async _fetchOneNow(id, request) {
      this.loading = true
      const scope = this._hostScope
      const isCurrent = () =>
        scope === this._syncHostScope() && this._inflightOne[id]?.promise === request.promise
      try {
        let data
        while (true) {
          const renameGeneration = useSessionRenameStore().generation
          try {
            data = await sessionAPI.getActive(id)
          } catch (error) {
            if (!isCurrent()) return null
            if (renameGeneration !== useSessionRenameStore().generation) continue
            throw error
          }
          if (!isCurrent()) return null
          if (renameGeneration === useSessionRenameStore().generation) break
        }
        const loaded = _mapSession(data)
        if (request.stopped.has(loaded.id)) return null
        useTabsStore().updateSurfaceMeta(id, loaded)
        if (id !== loaded.id) useTabsStore().updateSurfaceMeta(loaded.id, loaded)
        this.current = loaded
        const idx = this.list.findIndex((item) => item.id === loaded.id)
        if (idx >= 0) {
          this.list.splice(idx, 1, loaded)
        } else {
          this.list.unshift(loaded)
        }
        return loaded
      } catch (err) {
        if (!isCurrent()) return null
        if (err?.response?.status === 404) {
          this.markRuntimeStopped(id)
          return null
        }
        console.error("Failed to fetch instance:", err)
        throw err
      } finally {
        if (isCurrent()) this.loading = false
      }
    },

    /** The session `id` leads to, as it is now; nothing here changes by it. */
    async peek(id) {
      return _mapSession(await sessionAPI.getActive(id))
    },

    /** The session `id`, whose machine is away, as it was known last; null when it is not known. */
    async peekAway(id) {
      try {
        return _mapSession(await sessionAPI.getAway(id))
      } catch {
        return null
      }
    },

    renameSession(id, title) {
      for (const instance of new Set([...this.list, this.current])) {
        if (instance?.id !== id) continue
        instance.config_name = title
        instance.session_name = title
        useTabsStore().updateSurfaceMeta(id, instance)
      }
    },

    /** Create a new session.
     *
     * ``mode`` is the creation flavor — ``"creature"`` mints a 1-creature
     * graph from a creature config, ``"terrarium"`` applies a recipe.
     * Both produce the same Session shape and end up in the same list.
     */
    async create(mode, configPath, pwd, name = null, opts = {}) {
      const { onNode = "_host", nameSuggested = false, llm = "", worksAt, packageTools } = opts
      if (mode === "terrarium") {
        const { terrarium_id, put_away } = await terrariumAPI.create(configPath, pwd, name, {
          onNode,
          nameSuggested,
          worksAt,
          packageTools,
        })
        await this.leavePractice(put_away)
        await this.fetchAll()
        return terrarium_id
      }
      const { agent_id, session_id, put_away } = await agentAPI.create(configPath, pwd, name, {
        onNode,
        nameSuggested,
        llm,
        worksAt,
        packageTools,
      })
      await this.leavePractice(put_away)
      await this.fetchAll()
      // Prefer the canonical session_id when the backend surfaces it
      // (newer paths do), otherwise fall back to the historical
      // agent_id key — both resolve to the same session via
      // ``sessionAPI.getActive`` so the caller can route from either.
      return session_id || agent_id
    },

    /** Close the tabs of the practice session `id`, which the server ended for a real one. */
    async leavePractice(id) {
      if (!id) return
      this.markRuntimeStopped(id)
      const { useTabsStore } = await import("@/state/tabs/tabs")
      await useTabsStore().detach(id)
    },

    /** What the creature `name` of the session `id` says of the place it works at. */
    placeTold(id, name, told) {
      for (const instance of new Set([...this.list, this.current])) {
        if (instance?.id !== id) continue
        const creature = instance.creatures.find((one) => one.name === name)
        if (!creature?.works_at) continue
        Object.assign(creature.works_at, told)
        const isOfSession = instance.pwd === creature.pwd
        creature.pwd = creature.works_at.folder
        if (isOfSession) instance.pwd = creature.pwd
      }
    },

    markRuntimeStopped(id) {
      ++this._fetchSeq
      this._inflightFetch = null
      for (const request of Object.values(this._inflightOne)) request.stopped.add(id)
      delete this._inflightOne[id]
      this.loading = false
      this.list = this.list.filter((i) => i.id !== id)
      if (this.current?.id === id) this.current = null
    },

    startPolling() {
      this._subscribers++
      if (this._pollInterval === null) {
        this._pollInterval = createChangePoller("active_sessions", () => this.fetchAll(), 5000, {
          spacing: TOGETHER_MS,
        })
        this._pollInterval.start()
      }
    },

    stopPolling() {
      this._subscribers = Math.max(0, this._subscribers - 1)
      if (this._subscribers === 0 && this._pollInterval !== null) {
        this._pollInterval.stop()
        this._pollInterval = null
      }
    },
  },
})

function _mergeSession(data, previous) {
  const mapped = _mapSession(data)
  if (!previous || Array.isArray(data.creatures)) return mapped
  return {
    ...previous,
    type: mapped.type,
    session_name: mapped.session_name,
    config_name: mapped.config_name,
    home_node: mapped.home_node,
    creature_count: mapped.creature_count,
  }
}

/** Index of the creature the backend's "root" alias resolves to, or -1.
 * The backend marks it with ``is_root``; for one that does not, the same rule: the id or
 * name "root", then the first privileged creature.
 */
function _rootCreatureIndex(creatures) {
  const flagged = creatures.findIndex((c) => c?.is_root)
  if (flagged >= 0) return flagged
  const byId = creatures.findIndex((c) => c?.creature_id === "root")
  if (byId >= 0) return byId
  const byName = creatures.findIndex((c) => c?.name === "root")
  if (byName >= 0) return byName
  return creatures.findIndex((c) => c?.is_privileged && !c.guest)
}

/**
 * Where a creature works: `pwd`, its folder, which may differ from that of the session,
 * and `files_node`, whose files these are. `works_at` is the other place it works at.
 */
function workOf(c, home, sessionPwd) {
  const node = c.home_node || home
  const at = c.works_at
  if (!at) return { works_at: null, pwd: c.pwd || sessionPwd || "", files_node: node }
  const there = nodeAtWork({ home_node: node, works_at: at })
  return { works_at: at, pwd: at.folder, files_node: there }
}

/** Map Session details or SessionListing summaries to InstanceInfo.
 * Summary creature_count is independent of the last-known creatures array.
 */
function _mapSession(data) {
  // ``GET /api/sessions/active`` returns ``SessionListing.to_dict()``
  // whose ``creatures`` is an INT count and whose home-site lives on
  // ``node_id``.  ``GET /api/sessions/active/{id}`` returns the full
  // ``Session.to_dict()`` with ``creatures: [...]`` + ``home_node``.
  // Coerce both shapes here so callers stay uniform.
  const sessionHome = data.home_node || data.node_id || "_host"
  const rawCreatures = Array.isArray(data.creatures) ? data.creatures : []
  const leadIndex = _rootCreatureIndex(rawCreatures)
  const rootIndex = data.has_root ? leadIndex : -1
  const creatures = rawCreatures.map((c, i) => ({
    ...workOf(c, sessionHome, data.pwd),
    name: c.name || c.creature_id || "",
    config_name: c.config_name || "",
    config_ref: c.config_ref || "",
    creature_id: c.creature_id || c.agent_id || "",
    // Its ids in earlier runs, which old messages of a channel carry.
    former_ids: c.former_ids || [],
    status: absenceOf(c) ? "away" : c.running ? "running" : "idle",
    running: !!c.running,
    running_since: c.running_since || null,
    ...absenceOf(c),
    // Its last turn ended with its process and waits to be continued.
    turn_cut_off: !!c.turn?.cut_off,
    is_privileged: !!c.is_privileged,
    // the places of the screens it works at
    screens: Array.isArray(c.screens) ? c.screens : [],
    // An agent outside KT that visits the session: `{last_seen, waiting}`.
    guest: c.guest || null,
    look: c.look || "",
    // The creature it is a bud of: `{creature_id, name}`.
    bud_of: c.bud_of || null,
    // What its config says and KT cannot use: `{text, said}`, English and translations.
    config_notes: c.config_notes || [],
    // What stands over it until the user acts: a guard that fails, parts left out.
    standing: c.standing || [],
    model: c.model || "",
    llm_name: c.llm_name || "",
    // Model-selection flags of a package backend bound to the creature's class.
    creature_class: c.creature_class || null,
    locked_backend: c.locked_backend || null,
    max_context: c.max_context || 0,
    context_window: c.context_window || null,
    compact_threshold: c.compact_threshold || 0,
    context_limit: c.context_limit || 0,
    context_length: c.context_length ?? null,
    // Backend running usage; absent from older servers.
    token_usage: c.token_usage || null,
    context_tokens: c.context_tokens || 0,
    listen_channels: c.listen_channels || [],
    send_channels: c.send_channels || [],
    // Backend capability flags; absent means SUPPORTED (older backends).
    capabilities: c.capabilities || null,
    is_root: i === rootIndex,
    // Whose chat opens first, also in a team without the "root" of a recipe.
    is_lead: i === leadIndex,
    // Per-creature lab cluster site; fall back to session-level home.
    home_node: c.home_node || sessionHome,
  }))
  const channels = (data.channels || []).map((ch) => ({
    name: ch.name,
    type: ch.type || "broadcast",
    description: ch.description || "",
    direct: ch.direct,
    former_names: ch.former_names || [],
    // Who joined and left it, oldest first.
    attendance: ch.attendance || [],
    attention: ch.attention || null,
    message_count: ch.qsize || ch.message_count || 0,
  }))
  // Pick the "primary" creature for legacy single-target panels:
  // root if recipe-flagged, else first creature.
  const primary = creatures[rootIndex] || creatures[0] || {}
  // A roster without its root creature has no "root" tab to open.
  const hasRoot = Array.isArray(data.creatures) ? rootIndex >= 0 : !!data.has_root
  // ``isMulti`` from creature array length OR from the int count on
  // the listing payload — same semantics, different wire shape.
  const creatureCount =
    creatures.length || (typeof data.creatures === "number" ? data.creatures : 0)
  const isMulti = creatureCount > 1
  return {
    id: data.session_id,
    graph_id: data.session_id,
    session_id: data.session_id,
    type: isMulti ? "terrarium" : "creature",
    session_name: data.name || "session",
    // Keep the legacy display field stable; configuration provenance is separate.
    config_name: data.name || primary.name || "session",
    creature_config_name: primary.config_name || "",
    config_ref: primary.config_ref || "",
    // Its folder is that of its first creature, also when that one works at another place.
    pwd: (primary.works_at && primary.pwd) || data.pwd || "",
    files_node: primary.files_node || sessionHome,
    status: "running",
    has_root: hasRoot,
    config_path: data.config_path || "",
    created_at: data.created_at || "",
    model: primary.model || "",
    llm_name: primary.llm_name || "",
    provider: "",
    // Surface the primary creature's context limits so the
    // status-dashboard pbar (gated on ``maxContext > 0``) renders
    // for solo creatures and root-flagged terrariums alike.
    max_context: primary.max_context || 0,
    context_window: primary.context_window || null,
    compact_threshold: primary.compact_threshold || 0,
    context_limit: primary.context_limit || 0,
    // Session-level home site for lab-host UI surfaces.
    home_node: sessionHome,
    creatures,
    creature_count: creatureCount,
    channels,
    // How the user arranged them, `{creatures: ids, channels: names}`; null from an older server.
    order: data.order || null,
  }
}
