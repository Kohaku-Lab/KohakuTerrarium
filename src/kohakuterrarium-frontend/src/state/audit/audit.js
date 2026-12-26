/**
 * What the active host leaves open, and how much of it is new since the page
 * was last looked at on this device.
 */

import { defineStore } from "pinia"

import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { auditAPI } from "@/state/audit/auditApi"
import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"

const SEEN_KEY = "kt.audit.seen"
/** The kinds of lists that a lasting finding comes from; the page itself follows `audit`. */
export const AUDITED = ["settings", "packages", "remote_access", "accounts"]

/** What a finding counts as: itself, or each package it names that KohakuTerrarium did not bring. */
const keysOf = ({ id, node, items }) =>
  id.startsWith("packages.")
    ? items.filter((item) => !item.brought).map((item) => `${id}/${item.label}@${node}`)
    : [`${id}@${node}`]
// What follows from the creatures that happen to run comes and goes with them; nobody is told of a note or of what the settings chose.
const QUIET = ["note", "chosen"]
const lasts = (finding) =>
  !QUIET.includes(finding.level) && !finding.items.some((item) => item.creature)

export const useAuditStore = defineStore("audit", {
  state: () => ({
    host: "",
    findings: [],
    silent: [],
    /** Machines whose answer is still on its way. */
    coming: [],
    /** Keys of lasting findings that were not there at the last look. */
    fresh: [],
  }),

  actions: {
    async load() {
      const host = useHostsStore().activeHostId || "_same_origin"
      const { findings, silent, coming = [] } = await auditAPI.read()
      if (host !== (useHostsStore().activeHostId || "_same_origin")) return
      Object.assign(this, { host, findings, silent, coming })
      this._compare()
    },

    /** Load for the number beside Settings, unless a login would be asked for. */
    async loadQuietly() {
      const auth = useAuthStore()
      this.$reset()
      const asks = auth.adminTokenEnabled && !auth.isAdmin && !useHostsStore().activeAdminToken
      if (!auth.hostKnown || !auth.mayChangeHost || asks) return
      try {
        await this.load()
      } catch {
        /* the page itself says why it cannot be read */
      }
    },

    /** Read again what was read before. */
    async follow() {
      if (this.host) await this.load().catch(() => {})
    },

    /** Count what the user has just chosen knowingly, findings with these `ids`, as looked at. */
    async accept(...ids) {
      await this.loadQuietly()
      if (!this.host) return
      const known = this._lasting().filter((key) =>
        ids.some((id) => key === `${id}@` || (key.startsWith(`${id}/`) && key.endsWith("@"))),
      )
      const seen = readLocalJsonPref(SEEN_KEY, {})[this.host] || []
      this._keep([...new Set([...seen, ...known])])
      this.fresh = this.fresh.filter((key) => !known.includes(key))
    },

    markSeen() {
      this._keep(this._lasting())
      this.fresh = []
    },

    _lasting() {
      return this.findings.filter(lasts).flatMap(keysOf)
    },

    _compare() {
      const now = this._lasting()
      const seen = readLocalJsonPref(SEEN_KEY, {})[this.host]
      if (!seen) return this.markSeen()
      this.fresh = now.filter((key) => !seen.includes(key))
      // Something closed on the host counts as new when it opens again; a machine may only be away.
      this._keep(seen.filter((key) => now.includes(key) || !key.endsWith("@")))
    },

    _keep(keys) {
      writeLocalJsonPref(SEEN_KEY, { ...readLocalJsonPref(SEEN_KEY, {}), [this.host]: keys })
    },
  },
})
