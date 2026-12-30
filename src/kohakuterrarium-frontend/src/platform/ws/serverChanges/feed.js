/**
 * One socket that says which server lists changed, shared by every poller.
 *
 * A subscriber names a kind (`open_sessions`, `session:<id>`, …) and is told
 * `watching` (changes are seen from here on; `true` when the list is as this page was
 * last told), `changed`, and `down` (changes go unseen). The socket is open only while
 * something is watched and the page is visible, or shows outside itself what a hidden one
 * hears of (`hearHidden`). It carries no content, only a stamp of
 * each list, by which a list that did not change during a gap is known; of another run of
 * the server none is taken for the same. The page says over
 * it where the user is, for notifications on other devices (`tellHere`).
 */

import { effectScope } from "vue"

import { SERVER_BACK } from "@/platform/pageVersion/pageVersion"
import { lastingWatch } from "@/platform/ws/lastingWatch"
import { lastingSocket } from "@/platform/ws/lastingSocket"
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
/** The server speaks at least every 20 s; after longer silence it is asked. */
const QUIET_MS = 25000
const ANSWER_MS = 5000
/** A socket silent for this long is dead. */
export const SILENCE_MS = QUIET_MS + ANSWER_MS
// One that spoke just now needs no question.
const FRESH_MS = 3000
/** So long a list waits for the feed before it is read without it. */
const COMES_MS = 3000

/** @type {Map<string, Set<{watching: (same: boolean) => void, changed: () => void, down: () => void}>>} */
const subscribers = new Map()
/** Kind → the stamp of its list this page was told last, also before a gap. */
const told = new Map()
/** The run of the server that answered last. */
let run = ""
let accepted = new Set()
/** The kinds a hidden page hears of, and whether it does now. */
const unseen = { kinds: [], wanted: () => false }
// Nothing has come on this socket yet.
let unspoken = false
let lost = false
let silenceTimer = null
let heardAt = 0
let sendQueued = false
let linkWatch = null
/** Tells where the user is; null while nobody can. */
let whereNow = null
/** Whether the server knows it, and so has to hear of changes. */
let saidWhere = false

const line = lastingSocket(() => openSocket(PATH), {
  rests: () => !unseen.wanted(),
  opened() {
    unspoken = true
    trustServer()
    sendWatched()
    if (saidWhere) sayHere()
    armSilenceTimer()
  },
  message: ({ data }) => onMessage(data),
  closed(why) {
    clearTimeout(silenceTimer)
    if (why === "scope") told.clear()
    lost = true
    accepted = new Set()
    tell([...subscribers.keys()], "down")
    if (why === "lost") doubtServer()
    else restServer()
  },
})

/** Whether a change of `kind` would be told now. */
export const feedHears = (kind) => accepted.has(kind)

/** Whether the feed is about to say what changed during a gap. */
export const feedComes = () => !accepted.size && line.comes(COMES_MS)

function tell(kinds, event, ...said) {
  for (const kind of kinds)
    for (const subscriber of [...(subscribers.get(kind) || [])]) subscriber[event](...said)
}

function armSilenceTimer() {
  clearTimeout(silenceTimer)
  heardAt = Date.now()
  silenceTimer = setTimeout(ask, QUIET_MS)
}

/** Name the watched kinds again: a socket that works answers. */
function ask() {
  clearTimeout(silenceTimer)
  sendWatched()
  silenceTimer = setTimeout(line.lose, ANSWER_MS)
}

function onLinkCheck() {
  if (line.status.value === "open" && Date.now() - heardAt > FRESH_MS) ask()
}

/** Keep the stamp of `kind`; whether it is the one that was told before. */
function takeStamp(kind, stamps) {
  const stamp = stamps?.[kind]
  const same = stamp !== undefined && told.get(kind) === stamp
  told.set(kind, stamp)
  return same
}

function onMessage(raw) {
  armSilenceTimer()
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
    // The answer to what was asked for before the page was hidden.
    if (isHidden() && kinds.some((kind) => !unseen.kinds.includes(kind))) return
    if (lost) window.dispatchEvent(new Event(SERVER_BACK))
    lost = false
    if (message.run && message.run !== run) told.clear()
    run = message.run || run
    // The stamp of one that is watched already may be of a change still to be told.
    const fresh = kinds.filter((kind) => !accepted.has(kind))
    accepted = new Set(kinds)
    for (const kind of fresh) tell([kind], "watching", takeStamp(kind, message.stamps))
  } else if (message?.type === "changed") {
    for (const kind of kinds) takeStamp(kind, message.stamps)
    tell(kinds, "changed")
  } else if (message?.type === "here") {
    sayHere(message.ask)
  }
}

/** Say where the user is, when that changed or as the answer to question `ask`. */
export async function sayHere(ask) {
  if (!whereNow) return
  saidWhere = true
  const here = await whereNow()
  line.send({ here: { ...here, ...(ask === undefined ? {} : { answer: ask }) } })
}

/** Have `read()` tell `{device, front, sessions, idle}` once the server asks for it. */
export function tellHere(read) {
  whereNow = read
}

const isHidden = () => document.visibilityState === "hidden"

function sendWatched() {
  const kinds = [...subscribers.keys()]
  if (!isHidden()) return line.send({ watch: kinds })
  line.send({ watch: kinds.filter((kind) => unseen.kinds.includes(kind)), quiet: true })
}

/** Have the page hear of `kinds` that are watched also while it is hidden and `wanted()`. */
export function hearHidden(kinds, wanted) {
  Object.assign(unseen, { kinds, wanted })
}

/** Hidden, the page watches only what it shows outside itself, and all again once it is seen. */
function onVisibility() {
  if (!isHidden()) {
    if (accepted.size && Date.now() - heardAt > QUIET_MS) line.lose()
    else sendWatched()
    return checkLinks()
  }
  if (!unseen.wanted()) return
  const others = [...accepted].filter((kind) => !unseen.kinds.includes(kind))
  for (const kind of others) accepted.delete(kind)
  tell(others, "down")
  sendWatched()
}

/** Several pollers start in one go: name the whole set once. */
function queueWatched() {
  if (sendQueued) return
  sendQueued = true
  queueMicrotask(() => {
    sendQueued = false
    if (!subscribers.size) return line.close()
    sendWatched()
    line.open()
  })
}

// A socket that lost its network may stay open and silent.
function onNetwork() {
  if (document.visibilityState !== "visible") return
  if (!navigator.onLine) return doubtServer()
  lookAgain()
  checkLinks()
}

/** Listen for changes of `kind`; returns the function that stops listening. */
export function watchKind(kind, subscriber) {
  if (!subscribers.size) {
    document.addEventListener("visibilitychange", onVisibility)
    window.addEventListener("offline", onNetwork)
    window.addEventListener("online", onNetwork)
    linkWatch = effectScope(true)
    linkWatch.run(() => lastingWatch(linkChecks, onLinkCheck, { flush: "sync" }))
  }
  const known = subscribers.get(kind)
  if (known) known.add(subscriber)
  else subscribers.set(kind, new Set([subscriber]))
  if (accepted.has(kind)) subscriber.watching(false)
  else queueWatched()
  return () => {
    const group = subscribers.get(kind)
    if (!group?.delete(subscriber) || group.size) return
    subscribers.delete(kind)
    accepted.delete(kind)
    told.delete(kind)
    if (!subscribers.size) {
      document.removeEventListener("visibilitychange", onVisibility)
      window.removeEventListener("offline", onNetwork)
      window.removeEventListener("online", onNetwork)
      linkWatch.stop()
    }
    queueWatched()
  }
}
