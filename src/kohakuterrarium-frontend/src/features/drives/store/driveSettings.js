import { defineStore, getActivePinia } from "pinia"

import { driveSettingsAPI } from "@/features/drives/store/driveSettingsApi"
import { registerUnsaved } from "@/platform/pageVersion/unsavedWork"

/**
 * The Drive settings of one machine: whether Drives run, which kinds are on, and their numbers.
 *
 * `draft` is what the page shows and changes, `loaded` what the machine has. `commit` saves
 * the draft and applies it to what runs; the page calls it after every change. A draft that
 * was made from older settings is never saved over newer ones: they are read again instead.
 */

/** Default runtime block — matches DriveRuntimeConfig defaults (design §8.3). */
export const DEFAULT_DRIVE_RUNTIME = Object.freeze({
  enabled: false,
  max_active_per_creature: 8,
  max_pending_per_graph: 100,
  max_consecutive_drive_turns: 3,
  dispatcher_concurrency: 4,
  spec_max_bytes: 16384,
  presentation_max_bytes: 8192,
  metadata_max_bytes: 4096,
  evidence_max_bytes: 16384,
  retry: { max_attempts: 5, initial_backoff_s: 2, max_backoff_s: 300, jitter: 0.1 },
})

function defaultSettings() {
  return { schema_version: 1, runtime: clone(DEFAULT_DRIVE_RUNTIME), registrations: {} }
}

function clone(value) {
  return JSON.parse(JSON.stringify(value ?? null))
}

/** Whether two values are the same, whatever the order of their keys. */
function deepEqual(a, b) {
  if (a === b) return true
  if (a == null || b == null) return a === b
  if (typeof a !== "object" || typeof b !== "object") return a === b
  if (Array.isArray(a) !== Array.isArray(b)) return false
  const ak = Object.keys(a)
  const bk = Object.keys(b)
  if (ak.length !== bk.length) return false
  return ak.every((k) => Object.prototype.hasOwnProperty.call(b, k) && deepEqual(a[k], b[k]))
}

/** Pull the `{detail}` message + HTTP status out of a failed request. */
function errInfo(err) {
  return {
    status: err?.response?.status ?? 0,
    detail: err?.response?.data?.detail || err?.message || "request failed",
  }
}

// The newest load of each store; an answer to an older one is dropped.
const loads = new WeakMap()

export const useDriveSettingsStore = defineStore("driveSettings", {
  state: () => ({
    node: "_host",
    loading: false,
    committing: false,
    /** Load-time failure (network / server), distinct from a bad-file parseError. */
    error: null,
    /** Why the settings file cannot be read; what is shown then are the defaults. */
    parseError: null,
    /** Revision the draft was made from (null when there is no file yet). */
    savedRevision: null,
    /** What is known of every kind there is. */
    registrations: [],
    loaded: null,
    draft: null,
    /** What became of the last change: {result, warnings}; "applied_live" when it holds now. */
    applied: null,
    /** Why the last change was refused. */
    refused: null,
  }),

  getters: {
    dirty: (state) =>
      state.draft != null && state.loaded != null && !deepEqual(state.draft, state.loaded),
    runtimeEnabled: (state) => !!state.draft?.runtime?.enabled,
    /** Every kind with what the draft says of it, and a `displayState`. */
    registrationView: (state) => {
      const draftRegs = state.draft?.registrations || {}
      return state.registrations.map((reg) => {
        const sel = draftRegs[reg.name] || {}
        const enabled = !!sel.enabled
        let display = enabled ? "enabled" : "available"
        if (reg.conflict) display = "conflict"
        else if (enabled && reg.loaded === false) display = "load-error"
        return {
          ...reg,
          enabled,
          unconditional_wake: !!sel.unconditional_wake,
          options: sel.options || {},
          displayState: display,
        }
      })
    },
    enabledCount() {
      return this.registrationView.filter((r) => r.enabled).length
    },
  },

  actions: {
    async load(node = this.node) {
      const request = {}
      loads.set(this, request)
      const isCurrent = () => loads.get(this) === request
      this.node = node
      this.loading = true
      this.error = this.parseError = this.applied = this.refused = null
      try {
        const [status, config] = await Promise.allSettled([
          driveSettingsAPI.status(node),
          driveSettingsAPI.getConfig(node),
        ])
        if (!isCurrent()) return
        if (status.status === "rejected") throw status.reason
        this.parseError = status.value.parse_error || null
        this.registrations = status.value.registrations || []
        this.savedRevision = status.value.settings_revision ?? null
        if (config.status === "fulfilled") {
          this.loaded = config.value.settings || defaultSettings()
          this.savedRevision = config.value.revision ?? this.savedRevision
        } else {
          // Only a file that cannot be read may begin from the defaults; settings that
          // did not arrive are there and must not be overwritten.
          const { status: code, detail } = errInfo(config.reason)
          if (code !== 400 && !this.parseError) throw config.reason
          this.parseError ||= detail
          this.loaded = defaultSettings()
        }
        this.draft = clone(this.loaded)
      } catch (err) {
        this.error = errInfo(err).detail
        this.registrations = []
        this.loaded = null
        this.draft = null
      } finally {
        if (isCurrent()) this.loading = false
      }
    },

    async setNode(node) {
      if (node === this.node && this.draft) return
      this.loaded = this.draft = null
      await this.load(node)
    },

    /** Read the settings again when somebody else changed them. */
    async follow() {
      const { node } = this
      const status = await driveSettingsAPI.status(node).catch(() => null)
      if (!status || this.node !== node || this.committing || this.loading) return
      if ((status.settings_revision ?? null) !== this.savedRevision) await this.load()
    },

    /** Drives need a kind: switched on without one, all that come with KT are on. */
    setRuntimeEnabled(enabled) {
      if (!this.draft) return
      this.draft.runtime.enabled = !!enabled
      if (!enabled || this.enabledCount) return
      const usual = this.registrations.filter((reg) => reg.source === "builtin" && !reg.conflict)
      for (const { name } of usual) this.changeRegistration(name, { enabled: true })
    },

    /** The last kind takes the Drives with it. */
    toggleRegistration(name, enabled) {
      this.changeRegistration(name, { enabled: !!enabled })
      if (this.draft && !this.enabledCount) this.draft.runtime.enabled = false
    },

    setRegistrationOption(name, key, value) {
      const options = this.draft?.registrations[name]?.options
      this.changeRegistration(name, { options: { ...options, [key]: value } })
    },

    setRegistrationWake(name, enabled) {
      this.changeRegistration(name, { unconditional_wake: !!enabled })
    },

    changeRegistration(name, change) {
      if (!this.draft) return
      const regs = this.draft.registrations
      regs[name] = { enabled: false, options: {}, ...regs[name], ...change }
    },

    /**
     * Save the draft and apply it, again while it changes meanwhile. Answers "done",
     * "changed" when somebody else changed the settings (they are shown then), "refused",
     * or "" when a call before this one takes the change along.
     */
    async commit() {
      if (this.committing || !this.dirty) return ""
      this.committing = true
      try {
        while (this.dirty) {
          const outcome = await this.save()
          if (outcome !== "done") return outcome
        }
        await this.apply()
        return "done"
      } finally {
        this.committing = false
      }
    },

    async save() {
      const { node } = this
      const submitted = clone(this.draft)
      const load = loads.get(this)
      const isHere = () => this.node === node && loads.get(this) === load
      this.refused = this.applied = null
      try {
        const res = await driveSettingsAPI.save(submitted, {
          expectedRevision: this.savedRevision,
          expectedExists: this.savedRevision != null,
          node,
        })
        if (!isHere()) return ""
        this.savedRevision = res.revision ?? this.savedRevision
        this.loaded = submitted
        this.parseError = null
        return "done"
      } catch (err) {
        if (!isHere()) return ""
        const { status, detail } = errInfo(err)
        if (status === 409) {
          await this.load()
          return "changed"
        }
        this.draft = clone(this.loaded)
        this.refused = detail
        return "refused"
      }
    },

    /** Have what runs take the saved settings, and see which kinds could be loaded. */
    async apply() {
      const { node } = this
      let applied
      try {
        applied = await driveSettingsAPI.apply(node)
      } catch (err) {
        applied = { result: "rejected", warnings: [errInfo(err).detail] }
      }
      const status = await driveSettingsAPI.status(node).catch(() => null)
      if (this.node !== node) return
      this.applied = applied
      if (status) this.registrations = status.registrations || []
    },
  },
})

registerUnsaved("drives", () => Boolean(getActivePinia()) && Boolean(useDriveSettingsStore().dirty))
