/**
 * Client for the ``/api/app/*`` self-update surface (topic 06b —
 * release-bundle update mechanism).
 *
 * The backend is launcher-aware: when the host is the briefcase
 * launcher install (active pointer + interpreter under
 * runtime/versions/), settings + update routes operate on the
 * versioned tree. Outside the launcher (dev install, lab worker),
 * routes return 409 with a hint the UI surfaces verbatim.
 */

import { useHostsStore } from "@/platform/hosts/hosts"
import { SLOW_READ_TIMEOUT_MS } from "@/platform/api/apiDeadlines"
import { createClient } from "@/platform/api/client"
import { hostHeaders } from "@/platform/api/hostHeaders"
import { sayWhyRequestsFail } from "@/platform/api/readableErrors"
import { openSocket } from "@/platform/ws/wsUrl"

// Finds its host as does platform/api/api.js — the launcher-
// aware endpoints live under ``/api/app`` on the active host (or
// same-origin when no remote host is selected).
const api = createClient({ timeout: 30000 })

api.interceptors.request.use((config) => {
  let hosts = null
  try {
    hosts = useHostsStore()
  } catch (_err) {
    hosts = null
  }
  const path = config.url || ""
  if (/^https?:\/\//.test(path)) return config
  const apiPath = path.startsWith("/") ? `/api/app${path}` : `/api/app/${path}`
  config.url = `${hosts?.activeHost?.url || ""}${apiPath}`
  config.headers = Object.assign(config.headers || {}, hostHeaders(hosts?.loginHost))
  return config
})
sayWhyRequestsFail(api)

// These requests fetch the release feed, which the server gives a 30 s socket timeout.
const FEED_FETCH = { timeout: SLOW_READ_TIMEOUT_MS }

export const appUpdateAPI = {
  /** Fetch the launcher's current app-settings.json. */
  async getSettings() {
    const { data } = await api.get("/settings")
    return data
  },
  /** Persist new settings (replaces — server runs coercion). */
  async putSettings(payload) {
    const { data } = await api.put("/settings", payload)
    return data
  },
  /** Aggregate state: active version, installed list, settings, last-check. */
  async getState() {
    const { data } = await api.get("/state")
    return data
  },
  /** The active release, every installed one and the one shipped with the shell. */
  async getRuntime() {
    const { data } = await api.get("/runtime")
    return data
  },
  /** What is newer, unasked: `{ mode, release, shell: { version, release, changed } | null }`. */
  async getNewer() {
    const { data } = await api.get("/newer", FEED_FETCH)
    return data
  },
  /** Force-fetch the channel manifest; returns releases filtered for this machine. */
  async probeFeed() {
    const { data } = await api.post("/feeds/probe", undefined, FEED_FETCH)
    return data
  },
  /** Probe what would be installed without installing. */
  async checkUpdate() {
    const { data } = await api.post("/check", undefined, FEED_FETCH)
    return data
  },
  /** Acknowledge intent to update; response carries the WS path. */
  async startUpdate() {
    const { data } = await api.post("/update")
    return data
  },
  /** Revert pointer to previous installed version. */
  async rollback() {
    const { data } = await api.post("/rollback")
    return data
  },
  /** End this background server and start the KT that is installed now. */
  async restart() {
    const { data } = await api.post("/restart")
    return data
  },
  /**
   * Open the update-progress WebSocket. ``onFrame`` receives
   * ``{phase, percent, message, status?, version?, build_id?, restart-required?}``
   * frames. Returns the WebSocket so the caller can close on cancel.
   */
  openProgressStream({ onFrame, onClose }) {
    const ws = openSocket("/ws/app/update")
    ws.onmessage = (ev) => {
      try {
        onFrame && onFrame(JSON.parse(ev.data))
      } catch {
        // Ignore non-JSON keepalives.
      }
    }
    ws.onclose = () => onClose && onClose()
    return ws
  },
}
