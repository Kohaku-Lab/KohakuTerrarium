/**
 * A socket that is to stay until its owner closes it. It is opened again after every gap,
 * sooner at first and more seldom later, and at once when the reason to wait is over: the
 * server answers again, the user signed in, the page is looked at again. Another host or
 * login gets a socket of its own. See `README.md`.
 */

import { effectScope, ref } from "vue"

import { useAuthStore } from "@/platform/hosts/auth"
import { lastingWatch } from "@/platform/reactivity/lastingWatch"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { linkChecks, serverSilent } from "@/platform/ws/serverSilent"

const RETRY_MIN_MS = 1000
const RETRY_MAX_MS = 30000
/** One that does not open in this time is lost. */
const OPENING_MS = 15000
/** One that ends sooner without a word was not good, so the next one waits longer. */
const STEADY_MS = 5000

/**
 * @param {() => WebSocket} connect  opens a socket to where it should go now
 * @param {object} on
 * @param {() => void} [on.opened]
 * @param {(event: MessageEvent) => void} [on.message]
 * @param {(why: "lost" | "hidden" | "scope" | "ended") => void} [on.closed]
 * @param {boolean | (() => boolean)} [on.rests]  closed while the page is hidden
 */
export function lastingSocket(connect, { opened, message, closed, rests = false } = {}) {
  /** `closed`, `connecting`, `open` or `reconnecting`. */
  const status = ref("closed")
  let wanted = false
  let socket = null
  let begunAt = 0
  let openedAt = 0
  let opening = null
  let retry = null
  let retryMs = RETRY_MIN_MS
  let doubted = null
  let scope = null

  const mayRest = () => (typeof rests === "function" ? rests() : rests)
  const asleep = () => document.visibilityState === "hidden" && mayRest()

  function stopWaiting() {
    clearTimeout(retry)
    retry = null
  }

  function begin() {
    stopWaiting()
    if (!wanted || socket || asleep() || typeof WebSocket === "undefined") return
    if (status.value === "closed") status.value = "connecting"
    begunAt = Date.now()
    openedAt = 0
    let current
    try {
      current = connect()
    } catch {
      return later()
    }
    socket = current
    opening = setTimeout(() => lose(current), OPENING_MS)
    current.onopen = () => {
      if (current !== socket) return
      clearTimeout(opening)
      openedAt = Date.now()
      status.value = "open"
      opened?.()
    }
    current.onmessage = (event) => {
      if (current !== socket) return
      retryMs = RETRY_MIN_MS
      message?.(event)
    }
    current.onclose = () => lose(current)
  }

  function later() {
    if (retry || !wanted || asleep()) return
    status.value = "reconnecting"
    retry = setTimeout(begin, retryMs)
    retryMs = Math.min(retryMs * 2, RETRY_MAX_MS)
  }

  function part() {
    const current = socket
    socket = null
    clearTimeout(opening)
    current?.close()
  }

  /** The socket carries nothing any more, whether it tells so or not. */
  function lose(current = socket) {
    if (!current || current !== socket) return
    if (openedAt && Date.now() - openedAt >= STEADY_MS) retryMs = RETRY_MIN_MS
    part()
    later()
    closed?.("lost")
  }

  function rest(why) {
    stopWaiting()
    retryMs = RETRY_MIN_MS
    part()
    status.value = "closed"
    closed?.(why)
  }

  function onVisibility() {
    if (asleep()) rest("hidden")
    else begin()
  }

  function onSilence(silent) {
    if (silent) doubted = openedAt ? socket : null
    // One that outlived a silence of the server may be dead without telling.
    else if (doubted) lose(doubted)
  }

  function open() {
    if (wanted) return
    wanted = true
    scope = effectScope(true)
    scope.run(() => {
      const auth = useAuthStore()
      const again = () => retry && begin()
      lastingWatch(linkChecks, again, { flush: "sync" })
      lastingWatch(serverSilent, onSilence, { flush: "sync" })
      lastingWatch(
        () => auth.gate,
        (gate) => gate || again(),
      )
      lastingWatch(
        getRuntimeScope,
        () => {
          rest("scope")
          begin()
        },
        { flush: "sync" },
      )
    })
    if (rests) document.addEventListener("visibilitychange", onVisibility)
    begin()
  }

  function close() {
    if (!wanted) return
    wanted = false
    scope.stop()
    document.removeEventListener("visibilitychange", onVisibility)
    rest("ended")
  }

  return {
    status,
    open,
    close,
    lose: () => lose(),
    /** Send `frame` as JSON; nothing happens while the socket is not open. */
    send(frame) {
      if (socket && openedAt) socket.send(JSON.stringify(frame))
    },
    /** Whether it is on its way: about to begin, or begun less than `ms` ago. */
    comes: (ms) => wanted && !retry && !asleep() && (!socket || Date.now() - begunAt < ms),
  }
}
