/** The live view of a creature's screen over its WebSocket. */

import { onBeforeUnmount, ref, watch } from "vue"

import { openSocket } from "@/platform/ws/wsUrl"

const AGAIN_MS = 2000
const MISSED_MS = 6000

/**
 * Follow the socket at `path` (a ref; empty closes it).
 *
 * `link` is "connecting", "open", "none" (the creature has no computer) or
 * "closed"; a connection that was open is made again by itself. `missed` is
 * "notSent" or "unsure" for a while after an input of the user got lost.
 */
export function useScreenStream(path) {
  const link = ref("closed")
  const places = ref([])
  const screen = ref(null)
  const picture = ref("")
  const error = ref("")
  const missed = ref("")
  let socket = null
  let timer = 0
  let missedTimer = 0

  function send(message) {
    if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message))
  }

  function take(message) {
    if (message.type === "places") {
      places.value = message.places
      link.value = message.places.length ? "open" : "none"
    } else if (message.type === "state") {
      if (!message.running) picture.value = ""
      error.value = message.error || (message.running ? "" : error.value)
      screen.value = message
    } else if (message.type === "frame") {
      picture.value = `data:image/jpeg;base64,${message.jpeg}`
    } else if (message.type === "missed") {
      missed.value = message.sent ? "unsure" : "notSent"
      clearTimeout(missedTimer)
      missedTimer = setTimeout(() => (missed.value = ""), MISSED_MS)
    } else if (message.type === "error") {
      error.value = message.data
    }
  }

  function connect() {
    close()
    if (!path.value) return
    link.value = "connecting"
    const mine = openSocket(path.value)
    socket = mine
    mine.onmessage = (event) => {
      if (socket === mine) take(JSON.parse(event.data))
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
    picture.value = error.value = missed.value = ""
  }

  watch(path, connect, { immediate: true })
  onBeforeUnmount(close)
  return { link, places, screen, picture, error, missed, send, connect }
}
