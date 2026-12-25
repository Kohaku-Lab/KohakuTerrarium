/**
 * Which saved sessions the user pinned or put away, as the server keeps it for all their
 * devices. A change shows at once and is taken back with a message when the server refuses.
 */

import { defineStore } from "pinia"
import { ElMessage } from "element-plus"

import { sessionAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { translate } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { createChangePoller } from "@/platform/ws/serverChanges/poller"

const POLL_INTERVAL_MS = 30000

const same = (a, b) => a.size === b.size && [...a].every((one) => b.has(one))

/** The names to mark for the saved session `name` with its `parts` on other machines. */
export function namesOf(name, parts = []) {
  return [...new Set([name, ...parts.map((part) => part.name)])]
}

export const useSessionMarksStore = defineStore("sessionMarks", {
  state: () => ({
    pinned: new Set(),
    hidden: new Set(),
    /** Changes with every mark the server has, for the lists it puts together. */
    version: 0,
    _loaded: false,
    _scope: null,
    _change: 0,
    _writing: 0,
    _subscribers: 0,
    _poll: null,
  }),

  getters: {
    isPinned: (state) => (name) => state.pinned.has(name),
    isHidden: (state) => (name) => state.hidden.has(name),
  },

  actions: {
    /** Read all marks; resolves to `false` when they were not taken over. */
    async load() {
      this._syncScope()
      const { _scope: scope, _change: change } = this
      try {
        const marks = await sessionAPI.getMarks()
        if (scope !== getRuntimeScope() || change !== this._change || this._writing) return false
        // The first marks are those a list was put together with already.
        if (this._take(marks) && this._loaded) this.version++
        this._loaded = true
        return true
      } catch {
        return false
      }
    },

    /** Set `pinned` or `hidden` of the sessions `names`; resolves to whether the server took it. */
    async mark(names, changes) {
      this._syncScope()
      const scope = this._scope
      const before = { pinned: this.pinned, hidden: this.hidden }
      const mine = ++this._change
      const after = {}
      for (const [flag, on] of Object.entries(changes)) {
        after[flag] = new Set(this[flag])
        for (const name of names) after[flag][on ? "add" : "delete"](name)
      }
      this._take({ ...before, ...after })
      this._writing++
      const latest = () => scope === getRuntimeScope() && mine === this._change
      try {
        const marks = await sessionAPI.setMarks(names, changes)
        if (latest()) this._take(marks)
        if (scope === getRuntimeScope()) this.version++
        return true
      } catch (err) {
        if (latest()) this._take(before)
        if (scope === getRuntimeScope()) {
          const { locale } = useLocaleStore()
          ElMessage.error(translate(locale, "marks.failed", { message: apiErrorDetail(err) }))
        }
        return false
      } finally {
        this._writing--
        if (!latest()) void this.load()
      }
    },

    /** Take marks over; whether any differs. */
    _take({ pinned = [], hidden = [] } = {}) {
      const next = { pinned: new Set(pinned), hidden: new Set(hidden) }
      const changed = ["pinned", "hidden"].filter((flag) => !same(this[flag], next[flag]))
      for (const flag of changed) this[flag] = next[flag]
      return changed.length > 0
    },

    _syncScope() {
      const scope = getRuntimeScope()
      if (this._scope !== null && this._scope !== scope) {
        this._change++
        this._loaded = false
        this._take()
      }
      this._scope = scope
    },

    /** Keep the marks current while a shell shows them; counted per caller. */
    startPolling() {
      this._subscribers++
      if (this._poll) return
      this._poll = createChangePoller("session_marks", () => this.load(), POLL_INTERVAL_MS, {
        immediate: true,
      })
      this._poll.start()
    },

    stopPolling() {
      this._subscribers = Math.max(0, this._subscribers - 1)
      if (this._subscribers > 0 || !this._poll) return
      this._poll.stop()
      this._poll = null
    },
  },
})
