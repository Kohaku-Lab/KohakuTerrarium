/**
 * One socket that says which server lists changed, shared by every poller.
 *
 * A subscriber names a kind (`open_sessions`, `session:<id>`, …) and is told
 * `watching` (changes are seen from here on), `changed`, and `down` (the
 * socket is gone, so changes go unseen). The socket is open only while the
 * page is visible and something is watched. It carries no content.
 */

import { useHostsStore } from "@/stores/hosts"
import { watchRuntimeScope } from "@/stores/runtimeScope"
import { SERVER_BACK } from "@/utils/pageVersion/pageVersion"
import { wsUrl } from "@/utils/wsUrl"

const PATH = "/ws/changes"
const RETRY_MIN_MS = 1000
const RETRY_MAX_MS = 30000
/** The server speaks at least every 20 s; longer silence means a dead link. */
export const SILENCE_MS = 50000

/** @type {Map<string, Set<{watching: () => void, changed: () => void, down: () => void}>>} */
const subscribers = new Map()
let accepted = new Set()
let socket = null
let open = false
let lost = false
let retryMs = RETRY_MIN_MS
let retryTimer = null
let silenceTimer = null
let sendQueued = false
let stopScopeWatch = null

/**
 * Whether the socket would speak for the same user as the requests. A login on
 * another host travels in a request header, which a browser socket cannot send.
 */
export function feedSpeaksForUser() {
  return !useHostsStore().activeUserToken
}

const visible = () => document.visibilityState === "visible"

function tell(kinds, event) {
  for (const kind of kinds)
    for (const subscriber of [...(subscribers.get(kind) || [])]) subscriber[event]()
}

function armSilenceTimer(current) {
  clearTimeout(silenceTimer)
  silenceTimer = setTimeout(() => current.close(), SILENCE_MS)
}

function onMessage(current, raw) {
  if (current !== socket) return
  armSilenceTimer(current)
  let message
  try {
    message = JSON.parse(raw)
  } catch {
    return
  }
  const kinds = Array.isArray(message?.kinds) ? message.kinds : []
  if (message?.type === "watching") {
    retryMs = RETRY_MIN_MS
    if (lost) window.dispatchEvent(new Event(SERVER_BACK))
    lost = false
    const fresh = kinds.filter((kind) => !accepted.has(kind))
    accepted = new Set(kinds)
    tell(fresh, "watching")
  } else if (message?.type === "changed") {
    tell(kinds, "changed")
  }
}

/** Forget the socket; the watched kinds hear `down` once. */
function drop(current) {
  if (current !== socket) return
  socket = null
  open = false
  lost = true
  clearTimeout(silenceTimer)
  accepted = new Set()
  tell([...subscribers.keys()], "down")
}

function connect() {
  clearTimeout(retryTimer)
  retryTimer = null
  if (socket || !subscribers.size || !visible() || typeof WebSocket === "undefined") return
  if (!feedSpeaksForUser()) return
  let current
  try {
    current = new WebSocket(wsUrl(PATH))
  } catch {
    scheduleRetry()
    return
  }
  socket = current
  armSilenceTimer(current)
  current.onopen = () => {
    if (current !== socket) return
    open = true
    sendWatched()
  }
  current.onmessage = (event) => onMessage(current, event.data)
  current.onclose = () => {
    if (current !== socket) return
    drop(current)
    scheduleRetry()
  }
}

function scheduleRetry() {
  if (retryTimer || !subscribers.size || !visible()) return
  retryTimer = setTimeout(connect, retryMs)
  retryMs = Math.min(retryMs * 2, RETRY_MAX_MS)
}

function disconnect() {
  clearTimeout(retryTimer)
  retryTimer = null
  retryMs = RETRY_MIN_MS
  const current = socket
  if (!current) return
  drop(current)
  current.close()
}

function sendWatched() {
  if (!open) return
  socket.send(JSON.stringify({ watch: [...subscribers.keys()] }))
}

/** Several pollers start in one go: name the whole set once. */
function queueWatched() {
  if (sendQueued) return
  sendQueued = true
  queueMicrotask(() => {
    sendQueued = false
    if (!subscribers.size) {
      disconnect()
      return
    }
    if (socket) sendWatched()
    else if (!retryTimer) connect()
  })
}

function onVisibility() {
  if (visible()) connect()
  else disconnect()
}

function onScope() {
  disconnect()
  connect()
}

/** Listen for changes of `kind`; returns the function that stops listening. */
export function watchKind(kind, subscriber) {
  if (!subscribers.size) {
    document.addEventListener("visibilitychange", onVisibility)
    stopScopeWatch = watchRuntimeScope(onScope, { flush: "sync" })
  }
  const known = subscribers.get(kind)
  if (known) known.add(subscriber)
  else subscribers.set(kind, new Set([subscriber]))
  if (accepted.has(kind)) subscriber.watching()
  else queueWatched()
  return () => {
    const group = subscribers.get(kind)
    if (!group?.delete(subscriber) || group.size) return
    subscribers.delete(kind)
    accepted.delete(kind)
    if (!subscribers.size) {
      document.removeEventListener("visibilitychange", onVisibility)
      stopScopeWatch?.()
      stopScopeWatch = null
    }
    queueWatched()
  }
}
