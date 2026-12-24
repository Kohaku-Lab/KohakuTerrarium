/**
 * Reads whose connection died without a word. After a pocket or another network the browser
 * may put a request on a connection that carries nothing any more, and tells nobody: the
 * request would hang until its deadline. While the way to the server is in doubt, a read
 * that has no byte although the server spoke elsewhere is given up and asked again.
 */

import { watch } from "vue"

import { deadWays, linkChecks, saidSince } from "@/platform/ws/serverSilent"

/** How long a read may stay without a byte when the server has spoken since. */
export const PATIENCE_MS = 2500
/** The browser may keep dead connections for this long after the way has changed. */
export const DOUBT_MS = 60000
const LOOK_MS = 250
// Each time, a dead connection is gone; the browser keeps at most six for one server.
const TRIES = 7

const pending = new Set()
let doubtedAt = -Infinity
let timer = null

const doubtful = () => Date.now() - doubtedAt < DOUBT_MS

function look() {
  timer = null
  for (const read of [...pending]) {
    const from = Math.max(read.at, doubtedAt)
    if (Date.now() - from >= read.patience && saidSince(from)) read.giveUp()
  }
  lookOn()
}

function lookOn() {
  if (timer === null && pending.size && doubtful()) timer = setTimeout(look, LOOK_MS)
}

watch(
  linkChecks,
  () => {
    doubtedAt = Date.now()
    lookOn()
  },
  { flush: "sync" },
)
// What was on its way when a connection proved dead went the same way.
watch(
  deadWays,
  () => {
    for (const read of [...pending]) read.giveUp()
  },
  { flush: "sync" },
)

/** One try of a read; resolves to null when it was given up. */
async function once(send, config, patience) {
  const stop = new AbortController()
  const outer = config.signal
  const pass = () => stop.abort(outer.reason)
  if (outer?.aborted) pass()
  outer?.addEventListener?.("abort", pass)
  let dead = false
  const read = {
    at: Date.now(),
    patience,
    giveUp() {
      dead = true
      pending.delete(read)
      stop.abort()
    },
  }
  pending.add(read)
  lookOn()
  try {
    return await send({
      ...config,
      signal: stop.signal,
      onDownloadProgress(event) {
        pending.delete(read)
        config.onDownloadProgress?.(event)
      },
    })
  } catch (error) {
    if (dead) return null
    throw error
  } finally {
    pending.delete(read)
    outer?.removeEventListener?.("abort", pass)
  }
}

/** An axios adapter that sends as `send` does and asks a read again whose connection died. */
export const askingAgain = (send) => async (config) => {
  if ((config.method || "get").toLowerCase() !== "get") return send(config)
  for (let left = TRIES; left > 1; left--) {
    // A read that is only slow has more time on each try.
    const answer = await once(send, config, PATIENCE_MS * (TRIES - left + 1))
    if (answer) return answer
  }
  return send(config)
}
