/**
 * A poller that asks only when there is something new.
 *
 * Same shape and beat as `createVisibilityInterval`. While the change feed
 * watches `kind`, a beat with nothing changed asks for nothing, and a change
 * is fetched at once. Without the feed it asks on every beat for a minute,
 * then every `SLOW_MS`. When the feed is back it asks once more, unless the feed says
 * that the list is still the one that was read. Another host or login is asked at once.
 * With `spacing`, the first of many changes is fetched at once and the rest together,
 * that long after the last request.
 */

import { createVisibilityInterval } from "@/platform/time/useVisibilityInterval"
import { watchRuntimeScope } from "@/platform/scope/runtimeScope"
import { feedComes, watchKind } from "@/platform/ws/serverChanges/feed"

/** How often a list is read again although nothing was reported. */
export const FULL_REFRESH_MS = 5 * 60 * 1000
export const SLOW_MS = 15000
/** For a list that every start of a session changes: when many begin, they are read together. */
export const TOGETHER_MS = 2000
const OUTAGE_GRACE_MS = 60000

const ofCreature = (kind) => (id, creature) =>
  id && creature ? `${kind}:${encodeURIComponent(id)}/${encodeURIComponent(creature)}` : ""

/** The kinds of one creature: its tools and plugins, what wakes it, its notes. */
export const modulesKind = ofCreature("modules")
export const triggersKind = ofCreature("triggers")
export const memoryKind = ofCreature("memory")
/** The kinds of one session: its details, its drives, one of them, its guests. */
export const sessionKind = (id) => (id ? `session:${id}` : "")
export const driveKind = (id) => (id ? `drives:${id}` : "")
export const oneDriveKind = (id, drive) =>
  id && drive ? `drive:${encodeURIComponent(id)}/${encodeURIComponent(drive)}` : ""
export const guestsKind = (id) => (id ? `guests:${id}` : "")

/**
 * @param {string | (() => string)} kind  what the callback fetches; a function when it can change
 * @param {(why: {told: boolean}) => unknown} callback  resolves to `false` when nothing was
 *   fetched, to be asked again; `told` when the feed has just said that there is something new
 * @param {number} intervalMs
 * @param {{immediate?: boolean, spacing?: number}} [opts]
 * @returns {{ start: () => void, stop: () => void, isRunning: () => boolean, changed: () => void }}
 *   `changed` is for a change that the caller heard of by itself
 */
export function createChangePoller(kind, callback, intervalMs, opts = {}) {
  const kindNow = typeof kind === "function" ? kind : () => kind
  let watched = ""
  let unwatch = null
  let stopScopeWatch = null
  let live = false
  let downSince = 0
  let stale = true
  let news = false
  // What was read last is what the feed told of, or newer.
  let sure = false
  // A beat was left out because the feed was about to say whether it is needed.
  let owed = false
  let askedAt = 0
  let spacer = null

  const interval = createVisibilityInterval(beat, intervalMs, opts)

  function due(now) {
    const age = now - askedAt
    if (news) return true
    if (live) return stale || age >= FULL_REFRESH_MS
    owed = sure && !stale && feedComes()
    if (owed) return false
    return now - downSince < OUTAGE_GRACE_MS || age >= SLOW_MS
  }

  function beat() {
    follow()
    const now = Date.now()
    if (!due(now)) return undefined
    const told = live && news
    stale = news = false
    askedAt = now
    const seen = live
    const settle = (done) => {
      if (done === false) stale = true
      sure = done !== false && seen && live
    }
    const result = callback({ told })
    if (typeof result?.then !== "function") {
      settle(result)
      return undefined
    }
    return result.then(settle, () => settle(false))
  }

  /** Ask now. */
  function renew() {
    clearTimeout(spacer)
    spacer = null
    stale = news = true
    interval.run?.()
  }

  function changed() {
    const wait = askedAt + (opts.spacing || 0) - Date.now()
    if (wait <= 0) return renew()
    stale = news = true
    spacer ??= setTimeout(renew, wait)
  }

  const subscriber = {
    watching(same) {
      live = true
      const waited = owed
      owed = false
      if (same && sure && !stale) {
        askedAt = Date.now()
        return
      }
      stale = true
      // A beat that just asked may have been answered before the watch began;
      // the next one covers that.
      if (waited || Date.now() - askedAt >= intervalMs) interval.run?.()
    },
    changed,
    down() {
      if (live) downSince = Date.now()
      live = false
      if (owed) interval.run?.()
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
    sure = false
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
      stopScopeWatch = watchRuntimeScope(() => {
        sure = false
        renew()
      })
      interval.start()
    },
    stop() {
      clearTimeout(spacer)
      spacer = null
      interval.stop()
      stopScopeWatch?.()
      stopScopeWatch = null
      unwatch?.()
      unwatch = null
      watched = ""
      live = false
    },
    isRunning: () => Boolean(interval.isRunning?.()),
    changed,
  }
}
