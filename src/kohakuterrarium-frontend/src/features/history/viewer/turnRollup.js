/**
 * Turn-rollup store — drives the trace timeline + collapsed turn list.
 *
 * Cached per ``(sessionName, agent)`` — switching agents within the
 * same session re-fetches; switching sessions clears.
 *
 * The store does not subscribe to live events: ``refresh`` reads on in
 * place when the page of a running session asks for it.
 *
 * **Per-scope** (scope = session name).
 */

import { defineStore } from "pinia"
import { getCurrentInstance } from "vue"

import { injectScope, disposeScopeStore, registerScopeDisposer } from "@/platform/scope/useScope"
import { sessionAPI } from "@/platform/api/api"

const TURN_PAGE_SIZE = 1000

function _scopeOf(store) {
  return {
    sessionName: store.sessionName,
    agent: store.agent,
    aggregate: store.aggregate,
  }
}

function _scopeIsActive(store, scope) {
  return (
    store.sessionName === scope.sessionName &&
    store.agent === scope.agent &&
    store.aggregate === scope.aggregate
  )
}

function _turnKey(turn) {
  return `${turn.member_sid || ""}\u0000${turn.agent || ""}\u0000${turn.turn_index}`
}

function _mergeTurns(...pages) {
  const turns = new Map()
  for (const page of pages) {
    for (const turn of page || []) turns.set(_turnKey(turn), turn)
  }
  return [...turns.values()].sort(
    (a, b) =>
      Number(a.turn_index || 0) - Number(b.turn_index || 0) ||
      String(a.agent || a.member_sid || "").localeCompare(String(b.agent || b.member_sid || "")),
  )
}

/** `rows` with the objects of `known` for those that say the same as before. */
function _keepSame(known, rows) {
  const before = new Map(known.map((turn) => [_turnKey(turn), turn]))
  return rows.map((turn) => {
    const old = before.get(_turnKey(turn))
    return old && JSON.stringify(old) === JSON.stringify(turn) ? old : turn
  })
}

const _turnRollupOptions = {
  state: () => ({
    sessionName: "",
    agent: "",
    aggregate: false,
    turns: [],
    total: 0,
    windowOffset: 0,
    loading: false,
    loadingOlder: false,
    loadGeneration: 0,
    loadingGeneration: null,
    error: "",
    pageError: "",
  }),

  getters: {
    /** Highest cost across the loaded turns — used for heatmap normalisation. */
    maxCost(state) {
      let max = 0
      for (const t of state.turns) {
        const c = Number(t.cost_usd || 0)
        if (c > max) max = c
      }
      return max
    },

    /** Token volume per turn, for the cost-fallback heatmap. */
    maxTokenVolume(state) {
      let max = 0
      for (const t of state.turns) {
        const v = Number(t.tokens_in || 0) + Number(t.tokens_out || 0)
        if (v > max) max = v
      }
      return max
    },

    costAvailable: (state) => state.turns.some((t) => t.cost_usd != null),

    hasOlder: (state) => state.windowOffset > 0,
  },

  actions: {
    async load(sessionName, agent = null, { aggregate = false } = {}) {
      if (!sessionName) return
      this.loadGeneration += 1
      const generation = this.loadGeneration
      const isSwitch =
        sessionName !== this.sessionName ||
        (agent || "") !== this.agent ||
        aggregate !== this.aggregate
      this.sessionName = sessionName
      this.agent = agent || ""
      this.aggregate = aggregate
      if (isSwitch) {
        this.turns = []
        this.total = 0
        this.windowOffset = 0
      }
      this.loadingOlder = false
      this.error = ""
      this.pageError = ""
      this.loading = true
      this.loadingGeneration = generation
      try {
        const firstPage = await sessionAPI.getTurns(sessionName, {
          agent,
          limit: TURN_PAGE_SIZE,
          offset: 0,
          aggregate,
        })
        if (generation !== this.loadGeneration) return

        let data = firstPage
        const total = Number(firstPage.total || 0)
        const latestOffset = Math.max(0, total - TURN_PAGE_SIZE)
        const resolvedAgent = firstPage.agent || agent || ""
        if (latestOffset > 0) {
          data = await sessionAPI.getTurns(sessionName, {
            agent: resolvedAgent || null,
            limit: TURN_PAGE_SIZE,
            offset: latestOffset,
            aggregate,
          })
          if (generation !== this.loadGeneration) return
        }

        this.turns = data.turns || []
        this.total = Number(data.total ?? total)
        this.windowOffset = Number(data.offset ?? latestOffset)
        this.agent = data.agent || resolvedAgent
      } catch (err) {
        if (generation !== this.loadGeneration) return
        this.error = `Failed to load turns: ${err.message || err}`
      } finally {
        if (this.loadingGeneration === generation) {
          this.loading = false
          this.loadingGeneration = null
        }
      }
    },

    async _loadAgain() {
      await this.load(this.sessionName, this.agent || null, { aggregate: this.aggregate })
      if (this.error) throw new Error(this.error)
    },

    /** Read the newest turns again in place; older ones that were loaded stay. Throws when it fails. */
    async refresh() {
      if (!this.sessionName || this.loading || this.loadingOlder) return
      const scope = _scopeOf(this)
      if (this.error) return this._loadAgain()
      const generation = this.loadGeneration
      const rows = []
      let offset = Math.max(this.windowOffset, this.total - TURN_PAGE_SIZE)
      let total = 0
      do {
        const data = await sessionAPI.getTurns(scope.sessionName, {
          agent: scope.agent || null,
          limit: TURN_PAGE_SIZE,
          offset,
          aggregate: scope.aggregate,
        })
        if (generation !== this.loadGeneration || this.loadingOlder) return
        rows.push(...(data.turns || []))
        total = Number(data.total || 0)
        offset += TURN_PAGE_SIZE
      } while (offset < total)
      // A history that was cut back has no turns there any more.
      if (!rows.length && total) return this._loadAgain()
      const first = Number(rows[0]?.turn_index ?? 0)
      const older = this.turns.filter((turn) => Number(turn.turn_index) < first)
      const turns = [...older, ..._keepSame(this.turns, rows)]
      this.total = total
      if (turns.length !== this.turns.length || turns.some((turn, at) => turn !== this.turns[at]))
        this.turns = turns
    },

    async loadOlder() {
      if (!this.sessionName || !this.hasOlder || this.loading || this.loadingOlder) return false
      const scope = _scopeOf(this)
      const generation = this.loadGeneration
      const offset = Math.max(0, this.windowOffset - TURN_PAGE_SIZE)
      const limit = this.windowOffset - offset
      this.loadingOlder = true
      this.pageError = ""
      try {
        const data = await sessionAPI.getTurns(scope.sessionName, {
          agent: scope.agent || null,
          limit,
          offset,
          aggregate: scope.aggregate,
        })
        if (generation !== this.loadGeneration || !_scopeIsActive(this, scope)) return false
        this.turns = _mergeTurns(data.turns, this.turns)
        this.total = Number(data.total ?? this.total)
        this.windowOffset = Number(data.offset ?? offset)
        return true
      } catch (err) {
        if (generation === this.loadGeneration && _scopeIsActive(this, scope)) {
          this.pageError = `Failed to load earlier turns: ${err.message || err}`
        }
        return false
      } finally {
        if (generation === this.loadGeneration && _scopeIsActive(this, scope))
          this.loadingOlder = false
      }
    },

    async ensureTurn(turnIndex) {
      const target = Number(turnIndex)
      if (!Number.isFinite(target) || !this.sessionName) return false
      if (this.turns.some((turn) => Number(turn.turn_index) === target)) return true

      const scope = _scopeOf(this)
      const generation = this.loadGeneration
      this.pageError = ""
      try {
        const data = await sessionAPI.getTurns(scope.sessionName, {
          agent: scope.agent || null,
          fromTurn: target,
          toTurn: target,
          limit: TURN_PAGE_SIZE,
          offset: 0,
          aggregate: scope.aggregate,
        })
        if (generation !== this.loadGeneration || !_scopeIsActive(this, scope)) return false
        const exact = (data.turns || []).filter((turn) => Number(turn.turn_index) === target)
        if (!exact.length) return false
        this.turns = _mergeTurns(this.turns, exact)
        return true
      } catch (err) {
        if (generation === this.loadGeneration && _scopeIsActive(this, scope)) {
          this.pageError = `Failed to load turn ${target}: ${err.message || err}`
        }
        return false
      }
    },

    clear() {
      this.loadGeneration += 1
      this.sessionName = ""
      this.agent = ""
      this.aggregate = false
      this.turns = []
      this.total = 0
      this.windowOffset = 0
      this.loading = false
      this.loadingOlder = false
      this.loadingGeneration = null
      this.error = ""
      this.pageError = ""
    },
  },
}

const _turnRollupFactories = new Map()

function _factoryFor(scope) {
  const key = scope || "default"
  let useFn = _turnRollupFactories.get(key)
  if (!useFn) {
    useFn = defineStore(`turnRollup:${key}`, _turnRollupOptions)
    _turnRollupFactories.set(key, useFn)
    if (scope) {
      registerScopeDisposer(scope, (pinia) => {
        try {
          disposeScopeStore(useFn(pinia), pinia)
        } catch {
          /* swallow */
        }
        _turnRollupFactories.delete(key)
      })
    }
  }
  return useFn
}

export function useTurnRollupStore(scope) {
  if (scope !== undefined) return _factoryFor(scope)()
  if (getCurrentInstance()) return _factoryFor(injectScope())()
  return _factoryFor(null)()
}
