// ── Hybrid UI-preference storage ─────────────────────────────────────
//
// localStorage is ALWAYS the primary store: reads are synchronous and
// writes land locally first, so no user-visible path ever waits on the
// network. The backend copy (`/settings/ui-prefs`) gives a browser back what it lost:
// its storage was cleared, or the address of the page changed. It is written
// fire-and-forget, coalesced, and debounced.
//
// The server keeps what belongs to a device (theme, sizes, layout, panels…) for each device
// and gives it to that one only; language, recent models and the like go with the user to
// every device. Which is which: `studio/identity/ui_prefs/belongs.py`.
//
// A value that was set for every device of the user (`kt.everywhere` holds when, by key)
// replaces the browser's own once; what is chosen here afterwards stays here.
//
// High-frequency ephemeral state (chat input drafts, per-instance tab
// state) must NOT go through the hybrid setters — use the local-only
// helpers below. One keystroke must never become one HTTP request.

/** The two calls that read and write the copy on the server; null until `platform/api` gives them. */
let server = null

/** Keep the copy of the preferences with `calls`: `getUIPrefs()` and `updateUIPrefs(values)`. */
export function keepPrefsOn(calls) {
  server = calls
}

const backendCache = new Map()
let loadPromise = null
let loadSettled = false
let saveTimer = null
const pending = new Map()
let backendWriteDisabled = false
let flushInFlight = false
let firstPendingAt = 0
let flushFailures = 0

// Trailing debounce: flush after the writes go quiet…
const FLUSH_IDLE_MS = 1500
// …but never sit on unflushed writes longer than this, even if the
// user keeps dragging a splitter / changing settings continuously.
const FLUSH_MAX_WAIT_MS = 10000
// Back-off before re-trying a transiently failed flush.
const FLUSH_RETRY_MS = 10000
// After this many consecutive failures, stop auto-retrying — the next
// user-initiated write re-arms the flush. Prevents polling a dead
// backend forever from an idle tab.
const FLUSH_MAX_RETRIES = 5

const EVERYWHERE = "kt.everywhere"
const TAKEN = "kt.everywhere.taken"
// Every page that showed KT before devices had a look of their own has kept this size.
const KEPT_BEFORE = "kt-desktop-zoom"
// The names of what belongs to this device, once the server keeps it.
const OWN = "kt.look.own"
const listeners = new Set()
// What this page has taken itself: the pages of one browser share its storage, and one of
// them puts the new values there for all.
let shown = null

function hasLocalStorage() {
  return typeof localStorage !== "undefined"
}

export function readLocalPref(key) {
  if (!hasLocalStorage()) return null
  const value = localStorage.getItem(key)
  return value == null ? null : value
}

/** Keep `value` in this browser, `null` drops it; false when the browser has no room for it. */
export function writeLocalPref(key, value) {
  if (!hasLocalStorage()) return false
  try {
    if (value == null) localStorage.removeItem(key)
    else localStorage.setItem(key, String(value))
    return true
  } catch {
    return false
  }
}

export function readLocalJsonPref(key, fallback) {
  const raw = readLocalPref(key)
  if (raw == null) return fallback
  try {
    return JSON.parse(raw)
  } catch {
    return fallback
  }
}

export function writeLocalJsonPref(key, value) {
  return writeLocalPref(key, value == null ? null : JSON.stringify(value))
}

function prefValuesEqual(a, b) {
  if (a === b) return true
  try {
    return JSON.stringify(a) === JSON.stringify(b)
  } catch {
    return false
  }
}

function scheduleBackendFlush(delay = FLUSH_IDLE_MS) {
  if (backendWriteDisabled || pending.size === 0) return
  const now = Date.now()
  if (!firstPendingAt) firstPendingAt = now
  // Debounce resets on every write, but the max-wait deadline is
  // anchored to the FIRST unflushed write so a continuous stream of
  // changes still checkpoints periodically.
  const deadline = firstPendingAt + FLUSH_MAX_WAIT_MS
  const wait = Math.max(0, Math.min(delay, deadline - now))
  if (saveTimer != null) clearTimeout(saveTimer)
  saveTimer = setTimeout(() => {
    saveTimer = null
    void flushPendingNow()
  }, wait)
}

async function flushPendingNow() {
  if (!server || backendWriteDisabled || flushInFlight || pending.size === 0) return
  flushInFlight = true
  if (saveTimer != null) {
    clearTimeout(saveTimer)
    saveTimer = null
  }
  const values = Object.fromEntries(pending)
  pending.clear()
  firstPendingAt = 0
  try {
    const data = await server.updateUIPrefs(values)
    const merged = data?.values || {}
    for (const [key, value] of Object.entries(merged)) backendCache.set(key, value)
    // Keys we asked the backend to delete don't come back in the
    // merged view — drop them from the cache too.
    for (const [key, value] of Object.entries(values)) {
      if (value == null && !(key in merged)) backendCache.delete(key)
    }
    flushFailures = 0
  } catch (error) {
    const status = error?.response?.status
    if (status === 404 || status === 405 || status === 501) {
      backendWriteDisabled = true
      flushInFlight = false
      return
    }
    // Re-queue, but never clobber a newer value written while the
    // failed request was in flight.
    for (const [key, value] of Object.entries(values)) {
      if (!pending.has(key)) pending.set(key, value)
    }
    flushInFlight = false
    flushFailures += 1
    if (flushFailures < FLUSH_MAX_RETRIES) scheduleBackendFlush(FLUSH_RETRY_MS)
    return
  }
  flushInFlight = false
  // Writes that arrived while the request was in flight were parked
  // in `pending` (flushPendingNow no-ops when in flight) — pick them
  // up now instead of waiting for the next user action.
  if (pending.size > 0) scheduleBackendFlush()
}

/** Send none of the values that are still on their way: they are for a server this page leaves. */
export function dropUnsentPrefs() {
  clearTimeout(saveTimer)
  saveTimer = null
  pending.clear()
  firstPendingAt = 0
}

function flushOnHide() {
  // Best-effort checkpoint when the tab goes away; localStorage
  // already holds the truth, so a lost request only delays the
  // cross-device copy.
  if (pending.size === 0) return
  void flushPendingNow()
}

if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
  window.addEventListener("pagehide", flushOnHide)
  // Another page of this browser chose something later than this one.
  window.addEventListener("storage", ({ key }) => {
    backendCache.delete(key)
    pending.delete(key)
  })
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") flushOnHide()
  })
}

const takenHere = () => readLocalJsonPref(TAKEN, null) || {}

/** Take the values of `values` that were set for every browser since the last time. */
function takeEverywhere(values) {
  const stamps = values[EVERYWHERE]
  if (!stamps || typeof stamps !== "object") return
  const taken = takenHere()
  const newer = (than) => Object.keys(stamps).filter((key) => stamps[key] > (than[key] || 0))
  const replaced = newer(shown)
  if (!replaced.length) return
  for (const key of replaced) {
    pending.delete(key)
    if (values[key] == null) backendCache.delete(key)
    else backendCache.set(key, values[key])
  }
  for (const key of newer(taken)) {
    const value = values[key]
    writeLocalPref(key, value == null ? null : asStored(value))
  }
  shown = { ...shown, ...stamps }
  writeLocalJsonPref(TAKEN, { ...taken, ...stamps })
  for (const listener of [...listeners]) listener(replaced)
}

const asStored = (value) => (typeof value === "string" ? value : JSON.stringify(value))
const asTold = (text) => (/^(?:true|false|\{.*\}|\[.*\])$/s.test(text) ? JSON.parse(text) : text)

const among = (names) => (key) =>
  names.some((name) => key === name || (name.endsWith(".") && key.startsWith(name)))

/**
 * Tell the server, which knows nothing of this device yet, all that the browser keeps of
 * `names`; one with a dot at its end is a beginning. It keeps what comes with `values` too.
 */
async function tellAll(names, values) {
  if (!hasLocalStorage()) return
  for (const key of Object.keys(values).filter(among(names)))
    if (values[key] != null && readLocalPref(key) == null)
      writeLocalPref(key, asStored(values[key]))
  const told = {}
  for (const key of Object.keys(localStorage).filter(among(names))) {
    if (pending.has(key)) continue
    try {
      told[key] = asTold(readLocalPref(key))
      backendCache.set(key, told[key])
    } catch {
      /* What cannot be read is lost to the page as well. */
    }
  }
  try {
    await server.updateUIPrefs(told, { told: true })
  } catch {
    /* The server still knows nothing then, and the next start tells it. */
  }
}

/**
 * Forget the look that somebody chose here whose server keeps it: the next one to sign in
 * has their own.
 */
export function forgetLook() {
  if (!hasLocalStorage()) return
  const isOne = among(readLocalJsonPref(OWN, null) || [])
  const taken = takenHere()
  for (const key of Object.keys(localStorage).filter(isOne)) writeLocalPref(key, null)
  for (const key of Object.keys(taken).filter(isOne)) delete taken[key]
  writeLocalJsonPref(TAKEN, taken)
}

/** When the value of `key` was last set for every browser, as far as this page knows; 0 for never. */
export const setEverywhereAt = (key) => shown?.[key] || 0

/** Call `listener(keys)` when values of this browser were replaced or came back; returns what ends that. */
export function onPrefsReplaced(listener) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** Ask the server again for what was set for every browser. */
export async function refreshPrefs() {
  await ensureUIPrefsLoaded()
  try {
    takeEverywhere((await server.getUIPrefs())?.values || {})
  } catch {
    /* The next change or the next start asks again. */
  }
}

export async function ensureUIPrefsLoaded(opts = {}) {
  const { timeoutMs = 0 } = opts
  shown ??= takenHere()
  if (!server) return {}
  if (!loadPromise) {
    const known = readLocalPref(KEPT_BEFORE) != null && readLocalPref(OWN) == null
    loadPromise = server
      .getUIPrefs({ known })
      .then((data) => {
        const values = data?.values || {}
        for (const [key, value] of Object.entries(values)) {
          backendCache.set(key, value)
        }
        loadSettled = true
        const names = data?.of_the_device || []
        writeLocalJsonPref(OWN, names)
        takeEverywhere(values)
        // Who has read already did so without them.
        const back = Object.keys(values).filter((key) => readLocalPref(key) == null)
        if (data?.is_new) void tellAll(names, values)
        if (back.length) for (const listener of [...listeners]) listener(back)
        return values
      })
      .catch(() => {
        loadSettled = true
        return {}
      })
  }
  if (timeoutMs > 0) {
    // Boot paths must not hang on a slow backend — the promise keeps
    // filling the cache in the background after the race resolves.
    return Promise.race([
      loadPromise,
      new Promise((resolve) => setTimeout(() => resolve({}), timeoutMs)),
    ])
  }
  return loadPromise
}

export function getHybridPrefSync(key, fallback = null, opts = {}) {
  const { json = false } = opts
  const localValue = json ? readLocalJsonPref(key, null) : readLocalPref(key)
  if (localValue != null) return localValue
  if (!backendCache.has(key)) return fallback
  const backendValue = backendCache.get(key)
  if (backendValue == null) return fallback
  if (json) writeLocalJsonPref(key, backendValue)
  else writeLocalPref(key, backendValue)
  return backendValue
}

export async function getHybridPref(key, fallback = null, opts = {}) {
  const localOrCached = getHybridPrefSync(key, null, opts)
  if (localOrCached != null) return localOrCached
  await ensureUIPrefsLoaded()
  return getHybridPrefSync(key, fallback, opts)
}

export function setHybridPref(key, value, opts = {}) {
  const { json = false } = opts
  const kept = json ? writeLocalJsonPref(key, value) : writeLocalPref(key, value)
  // Without room for the new value the old one must not be read in its place.
  if (!kept) writeLocalPref(key, null)
  if (backendWriteDisabled) {
    // Keep the in-memory cache coherent — it's the read fallback
    // when localStorage is unavailable.
    backendCache.set(key, value)
    return
  }
  // Skip no-op writes: stores re-apply unchanged values on init /
  // route changes, and each used to become its own POST.
  if (backendCache.has(key) && prefValuesEqual(backendCache.get(key), value)) return
  backendCache.set(key, value)
  pending.set(key, value)
  // A fresh user write re-arms a flush loop that gave up after
  // repeated failures.
  flushFailures = 0
  scheduleBackendFlush()
}

export function removeHybridPref(key) {
  writeLocalPref(key, null)
  if (backendWriteDisabled) {
    backendCache.delete(key)
    return
  }
  // Once the initial load settled we know what the backend holds —
  // removing a key it never had needs no request.
  const knownAbsent = loadSettled && !backendCache.has(key) && !pending.has(key)
  backendCache.delete(key)
  if (knownAbsent) return
  pending.set(key, null)
  flushFailures = 0
  scheduleBackendFlush()
}

export function _resetUIPrefsForTests() {
  backendCache.clear()
  pending.clear()
  listeners.clear()
  shown = null
  loadPromise = null
  loadSettled = false
  backendWriteDisabled = false
  flushInFlight = false
  firstPendingAt = 0
  flushFailures = 0
  if (saveTimer != null) {
    clearTimeout(saveTimer)
    saveTimer = null
  }
}
