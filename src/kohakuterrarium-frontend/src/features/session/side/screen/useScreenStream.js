/** The live view of a creature's screen over its WebSocket. */

import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from "vue"

import { openSocket } from "@/platform/ws/wsUrl"

const AGAIN_MS = 2000
const MISSED_MS = 6000

/**
 * Follow the socket at `path` (a ref; empty closes it).
 *
 * `picture` is the newest one as an ImageBitmap. Each is answered with "shown"
 * once it can be seen, so a page in the background gets no more of them.
 * `fit(size)` says how large the pictures need to be, in pixels of the display.
 * `link` is "connecting", "open", "none" (the creature has no computer) or
 * "closed"; a connection that was open is made again by itself. `missed` is
 * "notSent" or "unsure" for a while after an input of the user got lost.
 */
export function useScreenStream(path) {
  const link = ref("closed")
  const places = ref([])
  const screen = ref(null)
  const picture = shallowRef(null)
  const seen = computed(() => picture.value !== null)
  const error = ref("")
  const missed = ref("")
  let socket = null
  let timer = 0
  let missedTimer = 0
  let wanted = null
  let newest = null
  let decoding = false

  function send(message) {
    if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message))
  }

  function take(message) {
    if (message.type === "places") {
      places.value = message.places
      link.value = message.places.length ? "open" : "none"
      send({ type: "view", fit: wanted })
    } else if (message.type === "state") {
      if (!message.running) put(null)
      error.value = message.error || (message.running ? "" : error.value)
      screen.value = message
    } else if (message.type === "missed") {
      missed.value = message.sent ? "unsure" : "notSent"
      clearTimeout(missedTimer)
      missedTimer = setTimeout(() => (missed.value = ""), MISSED_MS)
    } else if (message.type === "error") {
      error.value = message.data
    }
  }

  function fit(size) {
    if (String(size) === String(wanted)) return
    wanted = size
    send({ type: "view", fit: wanted })
  }

  function put(bitmap) {
    picture.value?.close?.()
    picture.value = bitmap
  }

  /** Shows the newest picture; one that is overtaken while it waits is left out. */
  async function show(data) {
    if (newest) send({ type: "shown" })
    newest = data
    if (decoding) return
    decoding = true
    const from = socket
    while (newest && socket === from) {
      const one = newest
      newest = null
      const bitmap = await createImageBitmap(one).catch(() => null)
      if (socket !== from) break
      if (bitmap) put(bitmap)
      await nextTick()
      requestAnimationFrame(() => socket === from && send({ type: "shown" }))
    }
    decoding = false
  }

  function connect() {
    close()
    if (!path.value) return
    link.value = "connecting"
    const mine = openSocket(path.value)
    socket = mine
    mine.onmessage = (event) => {
      if (socket !== mine) return
      if (typeof event.data === "string") take(JSON.parse(event.data))
      else show(event.data)
    }
    mine.onclose = () => {
      if (socket !== mine) return
      socket = null
      if (link.value === "none") return
      const wasOpen = link.value === "open"
      link.value = "closed"
      if (wasOpen) timer = setTimeout(connect, AGAIN_MS)
    }
  }

  function close() {
    clearTimeout(timer)
    clearTimeout(missedTimer)
    const old = socket
    socket = null
    old?.close()
    link.value = "closed"
    screen.value = null
    newest = null
    put(null)
    error.value = missed.value = ""
  }

  watch(path, connect, { immediate: true })
  onBeforeUnmount(close)
  return { link, places, screen, picture, seen, error, missed, send, fit, connect }
}
