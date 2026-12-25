/** The sound of a creature's screen, played as it comes. */

import { ref } from "vue"

const RATE = 48000
const LOUDEST = 32768
/** Before each piece of sound on the socket; a picture never begins with it. */
const MARK = [0x4b, 0x54, 0x73, 0]
/** A piece after a pause waits this long, in seconds, so that a late next one still fits. */
const LEAD_S = 0.12
/** With more than this ahead, the sound is behind the picture, and a piece is left out. */
const MOST_S = 0.6

/** The sound in a message of the socket, or null when it is a picture. */
export function soundIn(data) {
  if (data.byteLength < MARK.length) return null
  const head = new Uint8Array(data, 0, MARK.length)
  return MARK.every((one, at) => head[at] === one) ? new Int16Array(data.slice(MARK.length)) : null
}

/** An iPhone plays it with the switch at its side on silent, as it does a video. */
function asVideo(on) {
  if (navigator.audioSession) navigator.audioSession.type = on ? "playback" : "auto"
}

/** `on` says whether the user hears it; `send` takes the messages for the screen. */
export function useScreenSound(send) {
  const on = ref(false)
  let audio = null
  let until = 0

  /** Called by a press of the user, without which a browser plays nothing. */
  function hear() {
    asVideo(true)
    audio = new AudioContext({ sampleRate: RATE, latencyHint: "interactive" })
    audio.resume()
    until = 0
    on.value = true
    ask()
  }

  function mute() {
    if (!on.value) return
    on.value = false
    ask()
    audio.close()
    audio = null
    asVideo(false)
  }

  /** Say what is wanted, also over a new connection. */
  const ask = () => send({ type: "sound", on: on.value })

  function play(samples) {
    send({ type: "heard" })
    if (!on.value) return
    const now = audio.currentTime
    if (until < now) until = now + LEAD_S
    if (until - now > MOST_S) return
    const frames = samples.length / 2
    const buffer = audio.createBuffer(2, frames, RATE)
    for (const side of [0, 1]) {
      const channel = buffer.getChannelData(side)
      for (let at = 0; at < frames; at++) channel[at] = samples[2 * at + side] / LOUDEST
    }
    const player = audio.createBufferSource()
    player.buffer = buffer
    player.connect(audio.destination)
    player.start(until)
    until += frames / RATE
  }

  return { on, hear, mute, again: () => on.value && ask(), play }
}
