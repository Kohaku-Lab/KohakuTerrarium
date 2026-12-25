/**
 * Whether an open socket still carries anything. One that lost its network, as a phone's in
 * a lift, stays open and silent; the browser tells nothing. So a `ping` is sent when words
 * that went out are not answered, when much is expected and nothing comes, and when the way
 * to the server may have changed. A socket that then stays quiet is lost.
 */

import { effectScope } from "vue"
import { lastingWatch } from "@/platform/ws/lastingWatch"

import {
  heardServer,
  linkChecks,
  newerAnswers,
  serverSilent,
  wayDied,
} from "@/platform/ws/serverSilent"

const PING = JSON.stringify({ type: "ping" })
/** After something was sent, its answer comes before this. */
export const ANSWER_MS = 2000
export const PONG_MS = 4000
/** What is left for it once a newer connection has been answered. */
export const OVERTAKEN_MS = 1000
/** One that never spoke may belong to a server that is still busy with opening it. */
export const FIRST_WORD_MS = 30000
/** While something is expected, this much silence is looked into. */
export const BUSY_MS = 10000
export const OPENING_MS = 15000
// What a slow phone network carries of a large message in a millisecond.
const BYTES_PER_MS = 8

const CONNECTING = 0
const OPEN = 1
const seen = () => document.visibilityState !== "hidden"

/**
 * Watch `socket`. `lost(doubted)` is called once when it carries nothing any more, with
 * whether the server may be gone too; `busy()` tells whether something is expected.
 * Call `heard()` for each frame, `sent(bytes)` after a message, `stop()` when it closes.
 */
export function watchSocket(socket, { lost, busy }) {
  const since = Date.now()
  const scope = effectScope(true)
  let heardAt = 0
  let answer = null
  let pong = null

  function end(doubted) {
    stop()
    lost(doubted)
  }

  function ask() {
    if (pong || socket.readyState !== OPEN) return
    try {
      socket.send(PING)
    } catch {
      return
    }
    pong = setTimeout(
      () => {
        pong = null
        if (seen()) end(true)
      },
      heardAt ? PONG_MS : FIRST_WORD_MS,
    )
  }

  /** The server answers elsewhere: this one is late, or its way is gone. */
  function overtaken() {
    if (!pong || !heardAt) return
    clearTimeout(pong)
    pong = setTimeout(() => {
      pong = null
      if (!seen()) return
      wayDied()
      end(false)
    }, OVERTAKEN_MS)
  }

  function review() {
    const late = Date.now() - since >= OPENING_MS
    if (socket.readyState === CONNECTING) late && seen() && end(true)
    else ask()
  }

  function quiet() {
    clearTimeout(answer)
    clearTimeout(pong)
    answer = pong = null
  }

  function heard() {
    heardAt = Date.now()
    heardServer()
    if (answer !== null || pong !== null) quiet()
  }

  function sent(bytes = 0) {
    clearTimeout(answer)
    answer = setTimeout(ask, ANSWER_MS + bytes / BYTES_PER_MS)
  }

  const opening = setTimeout(review, OPENING_MS)
  const looking = setInterval(() => {
    if (seen() && busy() && Date.now() - heardAt >= BUSY_MS) ask()
  }, BUSY_MS)
  scope.run(() => {
    lastingWatch(linkChecks, review)
    lastingWatch(newerAnswers, overtaken)
    // One that outlived a silence of the server may be dead without telling.
    lastingWatch(serverSilent, (silent) => silent || end(false))
  })

  function stop() {
    quiet()
    clearTimeout(opening)
    clearInterval(looking)
    scope.stop()
  }

  return { heard, sent, stop }
}
