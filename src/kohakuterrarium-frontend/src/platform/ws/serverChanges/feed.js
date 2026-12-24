/**
 * One socket that says which server lists changed, shared by every poller.
 *
 * A subscriber names a kind (`open_sessions`, `session:<id>`, …) and is told
 * `watching` (changes are seen from here on), `changed`, and `down` (the
 * socket is gone, so changes go unseen). The socket is open only while the
 * page is visible and something is watched. It carries no content.
 */

import { watch } from "vue"

import { watchRuntimeScope } from "@/platform/scope/runtimeScope"
import { SERVER_BACK } from "@/platform/pageVersion/pageVersion"
import {
  checkLinks,
  doubtServer,
  heardServer,
  linkChecks,
  lookAgain,
  newerAnswered,
  restServer,
  trustServer,
} from "@/platform/ws/serverSilent"
import { openSocket } from "@/platform/ws/wsUrl"

const PATH = "/ws/changes"
const RETRY_MIN_MS = 1000
const RETRY_MAX_MS = 30000
/** The server speaks at least every 20 s; after longer silence it is asked. */
const QUIET_MS = 25000
const ANSWER_MS = 5000
/** A socket silent for this long is dead. */
export const SILENCE_MS = QUIET_MS + ANSWER_MS
// One that spoke just now needs no question.
const FRESH_MS = 3000

/** @type {Map<string, Set<{watching: () => void, changed: () => void, down: () => void}>>} */
const subscribers = new Map()
let accepted = new Set()
let socket = null
let open = false
// Nothing has come on this socket yet.
let unspoken = false
let lost = false
let retryMs = RETRY_MIN_MS
let retryTimer = null
let silenceTimer = null
let heardAt = 0
let sendQueued = false
let stopWatches = null

const visible = () => document.visibilityState === "visible"

function tell(kinds, event) {
  for (const kind of kinds)
    for (const subscriber of [...(subscribers.get(kind) || [])]) subscriber[event]()
}

function armSilenceTimer(current) {
  clearTimeout(silenceTimer)
  heardAt = Date.now()
  silenceTimer = setTimeout(() => ask(current), QUIET_MS)
}

/** Name the watched kinds again: a socket that works answers. */
function ask(current) {
  clearTimeout(silenceTimer)
  sendWatched()
  silenceTimer = setTimeout(() => lose(current), ANSWER_MS)
}

/** A dead socket tells of its end late or never, so it counts as closed now. */
function lose(current) {
  if (current !== socket) return
  drop(current)
  current.close()
  doubtServer()
  scheduleRetry()
}

function onLinkCheck() {
  if (open && Date.now() - heardAt > FRESH_MS) ask(socket)
}

function onMessage(current, raw) {
  if (current !== socket) return
  armSilenceTimer(current)
  heardServer()
  if (unspoken) newerAnswered()
  unspoken = false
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
  let current
  try {
    current = openSocket(PATH)
  } catch {
    scheduleRetry()
    return
  }
  socket = current
  unspoken = true
  armSilenceTimer(current)
  current.onopen = () => {
    if (current !== socket) return
    open = true
    trustServer()
    sendWatched()
  }
  current.onmessage = (event) => onMessage(current, event.data)
  current.onclose = () => lose(current)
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
  restServer()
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
  if (!visible()) return disconnect()
  connect()
  checkLinks()
}

// A socket that lost its network may stay open and silent.
function onNetwork() {
  if (!visible()) return
  if (!navigator.onLine) return doubtServer()
  lookAgain()
  checkLinks()
}

function onScope() {
  disconnect()
  connect()
}

/** Listen for changes of `kind`; returns the function that stops listening. */
export function watchKind(kind, subscriber) {
  if (!subscribers.size) {
    document.addEventListener("visibilitychange", onVisibility)
    window.addEventListener("offline", onNetwork)
    window.addEventListener("online", onNetwork)
    const stops = [
      watchRuntimeScope(onScope, { flush: "sync" }),
      watch(linkChecks, onLinkCheck, { flush: "sync" }),
    ]
    stopWatches = () => stops.forEach((stop) => stop())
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
      window.removeEventListener("offline", onNetwork)
      window.removeEventListener("online", onNetwork)
      stopWatches?.()
      stopWatches = null
    }
    queueWatched()
  }
}
