/**
 * Trace-timeline store — compact per-event spans for one (session, agent).
 *
 * Backs the lane overview above the trace turn list. Unlike the
 * per-turn event stores this loads the whole (bounded) span sequence at
 * once from ``GET /sessions/{n}/timeline``; live-attach events are
 * appended incrementally so the overview tracks a running session.
 *
 * **Per-scope** (scope = session name).
 */

import { defineStore } from "pinia"
import { getCurrentInstance } from "vue"

import { normalizeSpan } from "@/features/history/viewer/trace/traceTimeline"
import { injectScope, disposeScopeStore, registerScopeDisposer } from "@/platform/scope/useScope"
import { sessionAPI } from "@/platform/api/api"

const _normalized = (data) => (data.spans || []).map(normalizeSpan).filter(Boolean)

const _key = ({ member, eid }) => `${member ?? ""}\u0000${eid}`

/** `known` with the news of `data`, or null when the two do not add up to all there is. */
function _joined(known, data) {
  if (!Number.isInteger(data.total)) return null
  const news = new Map(_normalized(data).map((record) => [_key(record), record]))
  const joined = known.map((record) => {
    const later = news.get(_key(record))
    news.delete(_key(record))
    return later || record
  })
  joined.push(...news.values())
  const all = Math.min(data.total, data.limit)
  return joined.length >= all && joined.length <= data.total ? joined.slice(-all) : null
}

const _traceTimelineOptions = {
  state: () => ({
    sessionName: "",
    agent: "",
    records: [],
    truncated: false,
    loading: false,
    loadGeneration: 0,
    loadingGeneration: null,
    error: "",
  }),

  actions: {
    async load(sessionName, agent = null) {
      if (!sessionName) return
      this.loadGeneration += 1
      const generation = this.loadGeneration
      const isSwitch = sessionName !== this.sessionName || (agent || "") !== this.agent
      this.sessionName = sessionName
      this.agent = agent || ""
      if (isSwitch) {
        this.records = []
        this.truncated = false
      }
      this.error = ""
      this.loading = true
      this.loadingGeneration = generation
      try {
        const data = await sessionAPI.getTimeline(sessionName, { agent })
        if (generation !== this.loadGeneration) return
        this.records = _normalized(data)
        this.truncated = Boolean(data.truncated)
        this.agent = data.agent || agent || ""
      } catch (err) {
        if (generation !== this.loadGeneration) return
        this.error = `Failed to load timeline: ${err.message || err}`
      } finally {
        if (this.loadingGeneration === generation) {
          this.loading = false
          this.loadingGeneration = null
        }
      }
    },

    /** Read on in place: what is new since the last span, and spans that ended meanwhile. Throws when it fails. */
    async refresh() {
      if (!this.sessionName || this.loading) return
      if (this.error) {
        await this.load(this.sessionName, this.agent || null)
        if (this.error) throw new Error(this.error)
        return
      }
      const { sessionName, agent, loadGeneration: generation } = this
      const current = () => generation === this.loadGeneration
      const ask = (after) => sessionAPI.getTimeline(sessionName, { agent: agent || null, after })
      const after = this.records.reduce((last, { eid }) => Math.max(last, eid ?? 0), 0)
      let data = await ask(after).catch(() => null)
      if (!current()) return
      let records = data && _joined(this.records, data)
      if (!records) {
        // An older KT, or a history that was changed, tells everything again.
        data = await ask(null)
        if (!current()) return
        records = _normalized(data)
      } else if (!data.spans.length) return
      this.records = records
      this.truncated = Boolean(data.truncated)
    },

    /** Append one live-attach event; dedupe on event id. */
    appendLive(eventObj) {
      const rec = normalizeSpan(eventObj)
      if (!rec) return
      if (rec.eid !== null && this.records.some((r) => r.eid === rec.eid)) return
      this.records.push(rec)
    },

    clear() {
      this.loadGeneration += 1
      this.sessionName = ""
      this.agent = ""
      this.records = []
      this.truncated = false
      this.loading = false
      this.loadingGeneration = null
      this.error = ""
    },
  },
}

const _traceTimelineFactories = new Map()

function _factoryFor(scope) {
  const key = scope || "default"
  let useFn = _traceTimelineFactories.get(key)
  if (!useFn) {
    useFn = defineStore(`traceTimeline:${key}`, _traceTimelineOptions)
    _traceTimelineFactories.set(key, useFn)
    if (scope) {
      registerScopeDisposer(scope, (pinia) => {
        try {
          disposeScopeStore(useFn(pinia), pinia)
        } catch {
          /* swallow */
        }
        _traceTimelineFactories.delete(key)
      })
    }
  }
  return useFn
}

export function useTraceTimelineStore(scope) {
  if (scope !== undefined) return _factoryFor(scope)()
  if (getCurrentInstance()) return _factoryFor(injectScope())()
  return _factoryFor(null)()
}
