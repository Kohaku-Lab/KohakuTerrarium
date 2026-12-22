/**
 * A poller that asks only when there is something new.
 *
 * Same shape and beat as `createVisibilityInterval`. While the change feed
 * watches `kind`, a beat with nothing changed asks for nothing, and a change
 * is fetched at once. Without the feed it asks on every beat for a minute,
 * then every `SLOW_MS`; when the feed is back it asks once more. A login the
 * feed cannot speak for keeps the plain beat. Another host or login is asked
 * at once.
 */

import { watch } from "vue"

import { createVisibilityInterval } from "@/composables/useVisibilityInterval"
import { getRuntimeScope } from "@/stores/runtimeScope"
import { feedSpeaksForUser, watchKind } from "@/utils/serverChanges/feed"

/** How often a list is read again although nothing was reported. */
export const FULL_REFRESH_MS = 5 * 60 * 1000
export const SLOW_MS = 15000
const OUTAGE_GRACE_MS = 60000

/** The kinds of one session: its details, its drives. */
export const sessionKind = (id) => (id ? `session:${id}` : "")
export const driveKind = (id) => (id ? `drives:${id}` : "")

/**
 * @param {string | (() => string)} kind  what the callback fetches; a function when it can change
 * @param {() => unknown} callback  resolves to `false` when nothing was fetched, to be asked again
 * @param {number} intervalMs
 * @param {{immediate?: boolean}} [opts]
 * @returns {{ start: () => void, stop: () => void, isRunning: () => boolean }}
 */
export function createChangePoller(kind, callback, intervalMs, opts = {}) {
  const kindNow = typeof kind === "function" ? kind : () => kind
  let watched = ""
  let unwatch = null
  let stopScopeWatch = null
  let live = false
  let downSince = 0
  let stale = true
  let askedAt = 0

  const interval = createVisibilityInterval(beat, intervalMs, opts)

  function due(now) {
    if (!feedSpeaksForUser()) return true
    const age = now - askedAt
    if (live) return stale || age >= FULL_REFRESH_MS
    return now - downSince < OUTAGE_GRACE_MS || age >= SLOW_MS
  }

  function beat() {
    follow()
    const now = Date.now()
    if (!due(now)) return undefined
    stale = false
    askedAt = now
    const settle = (done) => {
      if (done === false) stale = true
    }
    const result = callback()
    if (typeof result?.then !== "function") {
      settle(result)
      return undefined
    }
    return result.then(settle, () => settle(false))
  }

  const subscriber = {
    watching() {
      live = true
      stale = true
      // A beat that just asked may have been answered before the watch began;
      // the next one covers that.
      if (Date.now() - askedAt >= intervalMs) interval.run?.()
    },
    changed() {
      stale = true
      interval.run?.()
    },
    down() {
      if (live) downSince = Date.now()
      live = false
      stale = true
    },
  }

  /** Watch the kind the callback fetches now. */
  function follow() {
    const next = kindNow()
    if (next === watched) return
    unwatch?.()
    unwatch = null
    live = false
    stale = true
    downSince = Date.now()
    watched = next
    if (next) unwatch = watchKind(next, subscriber)
  }

  return {
    start() {
      if (interval.isRunning?.()) return
      stale = true
      if (!opts.immediate) askedAt = Date.now()
      follow()
      stopScopeWatch = watch(getRuntimeScope, () => subscriber.changed())
      interval.start()
    },
    stop() {
      interval.stop()
      stopScopeWatch?.()
      stopScopeWatch = null
      unwatch?.()
      unwatch = null
      watched = ""
      live = false
    },
    isRunning: () => Boolean(interval.isRunning?.()),
  }
}
