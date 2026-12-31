/**
 * Requests whose connection died without a word. After a pocket or another network the browser
 * may put a request on a connection that carries nothing any more, and tells nobody: the
 * request would hang until its deadline. While the way to the server is in doubt, a read
 * that has no answer although the server spoke elsewhere is given up and asked again. A write is
 * never sent twice: before it goes, the server is asked for a sign, which leaves a connection
 * that works.
 */

import { watch } from "vue"

import { isReachable } from "@/platform/hosts/probe"
import { deadWays, linkChecks, saidSince } from "@/platform/ws/serverSilent"

/** How long a read may stay without an answer when the server has spoken since. */
export const PATIENCE_MS = 2500
/** The browser may keep dead connections for this long after the way has changed. */
export const DOUBT_MS = 60000
const LOOK_MS = 250
// Each time, a dead connection is gone; the browser keeps at most six for one server.
const TRIES = 7
/** An answer that is not older than this shows that the way is good. */
export const PROVEN_MS = 3000
/** After this a write goes out without a sign, and fails as it would have. */
const SIGN_MS = 8000

const pending = new Set()
let doubtedAt = -Infinity
let timer = null
let answeredAt = -Infinity
let sign = null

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
      onAnswer: () => {
        pending.delete(read)
        config.onAnswer?.()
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

/** Wait for a sign of the server `url` belongs to; writes that come meanwhile keep their order. */
function wayIsGood(url = "") {
  sign ??= isReachable(url.slice(0, Math.max(0, url.indexOf("/api/"))), SIGN_MS).finally(() => {
    sign = null
    answeredAt = Date.now()
  })
  return sign
}

/**
 * An adapter that sends as `send` does, asks a read again whose connection died, and
 * lets a write go only where the server answers.
 */
export const askingAgain = (send) => async (config) => {
  if ((config.method || "get").toLowerCase() !== "get") {
    const doubted = doubtful() && answeredAt < Math.max(doubtedAt, Date.now() - PROVEN_MS)
    // One that outlives its page has no time to wait.
    if ((sign || doubted) && !config.keepalive) await wayIsGood(config.url)
    return send(config)
  }
  for (let left = TRIES; left > 1; left--) {
    // A read that is only slow has more time on each try.
    const answer = await once(send, config, PATIENCE_MS * (TRIES - left + 1))
    if (answer) {
      answeredAt = Date.now()
      return answer
    }
  }
  return send(config)
}
