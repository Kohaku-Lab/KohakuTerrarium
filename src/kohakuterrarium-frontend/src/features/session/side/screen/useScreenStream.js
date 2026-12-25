/** The live view of a creature's screen over its WebSocket. */

import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from "vue"

import { soundIn, useScreenSound } from "@/features/session/side/screen/useScreenSound"
import { openSocket } from "@/platform/ws/wsUrl"

const AGAIN_MS = 2000
const MISSED_MS = 6000
/** A file goes in pieces of so many bytes, and no more than `AHEAD` characters wait to be sent. */
const PIECE = 256 * 1024
const AHEAD = 4 * PIECE

const pauseFor = (ms) => new Promise((done) => setTimeout(done, ms))

const base64 = (blob) =>
  new Promise((done, fail) => {
    const reader = new FileReader()
    reader.onload = () => done(reader.result.split(",")[1] || "")
    reader.onerror = () => fail(reader.error)
    reader.readAsDataURL(blob)
  })

/** The address of the screen of a creature in `place`, or its first; empty without a creature. */
export function screenPath(session, creature, place = "") {
  if (!session || !creature) return ""
  const query = place ? `?place=${encodeURIComponent(place)}` : ""
  return `/ws/sessions/${encodeURIComponent(session)}/creatures/${encodeURIComponent(creature)}/screen${query}`
}

/** The address of the browser that keeps the logins on `node`. */
export const signInPath = (node) =>
  `/ws/settings/browser/sign-in${node && node !== "_host" ? `?node=${encodeURIComponent(node)}` : ""}`

/**
 * Follow the socket at `path` (a ref; empty closes it).
 *
 * `picture` is the newest one as an ImageBitmap. Each is answered with "shown"
 * once it can be seen, so a page in the background gets no more of them.
 * `fit(size)` says how large the pictures need to be, in pixels of the display.
 * `link` is "connecting", "open", "none" (the creature has no computer) or
 * "closed"; a connection that was open is made again by itself. `missed` is
 * "notSent" or "unsure" for a while after an input of the user got lost.
 * `hand(files)` sends files of the user's device that the page of a browser asked for; `handing`
 * is `{ name, percent }` meanwhile. `sound` is what plays there, muted until the user wants to
 * hear it, and muted again for another screen.
 * With `every`, no more than one picture in so many ms comes. A `card` in the conversation gets
 * none of what is private, and hears whether that is so.
 */
export function useScreenStream(path, { every = 0, card = false } = {}) {
  const link = ref("closed")
  const places = ref([])
  const screen = ref(null)
  const picture = shallowRef(null)
  const seen = computed(() => picture.value !== null)
  const error = ref("")
  const missed = ref("")
  const handing = ref(null)
  let socket = null
  let timer = 0
  let missedTimer = 0
  let saying = 0
  let wanted = null
  let newest = null
  let decoding = false
  let answered = null
  let pause = 0
  let choice = 0

  function send(message) {
    if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message))
  }

  const sound = useScreenSound(send)

  function take(message) {
    if (message.type === "places") {
      places.value = message.places
      link.value = message.places.length ? "open" : "none"
      tellView()
      sound.again()
    } else if (message.type === "state") {
      if (!message.running) put(null)
      if (!message.files || message.error) endHanding()
      if (message.error) say(message.error, message.running)
      else if (message.running && !saying) error.value = ""
      screen.value = message
    } else if (message.type === "muted") {
      sound.mute()
      if (message.error) say(message.error, true)
    } else if (message.type === "missed") {
      miss(message.sent ? "unsure" : "notSent")
    } else if (message.type === "error") {
      error.value = message.data
    }
  }

  function miss(what) {
    missed.value = what
    clearTimeout(missedTimer)
    missedTimer = setTimeout(() => (missed.value = ""), MISSED_MS)
  }

  /** An `error` of a screen that runs is about one input and goes after a while. */
  function say(text, passing) {
    clearTimeout(saying)
    saying = passing ? setTimeout(() => ((error.value = ""), (saying = 0)), MISSED_MS) : 0
    error.value = text
  }

  function fit(size) {
    if (String(size) === String(wanted)) return
    wanted = size
    tellView()
  }

  const tellView = () => send({ type: "view", fit: wanted, ...(card ? { card } : {}) })

  /** The page has its files, or waits for none any more. */
  function endHanding() {
    choice += 1
    handing.value = null
  }

  /** The creature is in the middle of a list of steps, and the screen takes no input. */
  const taken = () => screen.value?.doing && screen.value.holder !== "user"

  async function hand(files) {
    const from = socket
    if (from?.readyState !== WebSocket.OPEN) return miss("notSent")
    const mine = ++choice
    const all = files.reduce((sum, one) => sum + one.size, 0)
    let done = 0
    try {
      for (const [file, one] of files.entries()) {
        for (let at = 0; at === 0 || at < one.size; at += PIECE) {
          handing.value = { name: one.name, percent: Math.floor((100 * done) / (all || 1)) }
          const piece = one.slice(at, at + PIECE)
          const data = await base64(piece)
          while (socket === from && choice === mine && (from.bufferedAmount > AHEAD || taken()))
            await pauseFor(20)
          if (choice !== mine) return
          if (socket !== from) throw new Error("the connection broke off")
          send({ type: "input", step: { do: "file", file, at, name: one.name, data } })
          done += piece.size
        }
      }
      send({ type: "input", step: { do: "files", sizes: files.map((one) => one.size) } })
    } catch {
      // also a file that was moved or changed since it was chosen
      if (choice !== mine) return
      endHanding()
      miss("notSent")
    }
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
    while (newest) {
      const from = socket
      const one = newest
      newest = null
      const bitmap = await createImageBitmap(one).catch(() => null)
      if (socket !== from) {
        // a new connection may have brought its first one meanwhile
        bitmap?.close?.()
        continue
      }
      if (bitmap) put(bitmap)
      await nextTick()
      requestAnimationFrame(() =>
        every ? later(from) : socket === from && send({ type: "shown" }),
      )
    }
    decoding = false
  }

  /** Two pictures may be on the way; the first is never answered, so that it is one at a time. */
  function later(from) {
    if (from === answered) pause = setTimeout(() => send({ type: "shown" }), every)
    answered = from
  }

  function connect() {
    close()
    if (!path.value) return
    link.value = "connecting"
    const mine = openSocket(path.value)
    mine.binaryType = "arraybuffer"
    socket = mine
    mine.onmessage = (event) => {
      if (socket !== mine) return
      if (typeof event.data === "string") return take(JSON.parse(event.data))
      const heard = soundIn(event.data)
      if (heard) sound.play(heard)
      else show(new Blob([event.data], { type: "image/jpeg" }))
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
    for (const one of [timer, missedTimer, saying, pause]) clearTimeout(one)
    saying = 0
    endHanding()
    const old = socket
    socket = null
    old?.close()
    link.value = "closed"
    screen.value = null
    newest = null
    put(null)
    error.value = missed.value = ""
  }

  watch(
    path,
    () => {
      sound.mute()
      connect()
    },
    { immediate: true },
  )
  onBeforeUnmount(() => {
    sound.mute()
    close()
  })
  return {
    path,
    link,
    places,
    screen,
    picture,
    seen,
    error,
    missed,
    handing,
    sound,
    send,
    hand,
    fit,
    connect,
  }
}
