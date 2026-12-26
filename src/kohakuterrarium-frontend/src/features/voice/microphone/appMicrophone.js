/**
 * The microphone of the KT app on Android, whose browser view gives the page none.
 *
 * The page asks with `hand("mic-start")` and `hand("mic-stop")`; the app answers with events
 * `kt-hand` of `what: "mic"`: `{ state: "on" | "off" | "denied" | "taken" }`, and `{ pcm }`, base64
 * of 16 bit samples, 16000 a second, the last one before `off`.
 */

import { levelOf } from "@/features/voice/microphone/sound"
import { appHands } from "@/platform/device/phoneApp"
import { hand, onHand } from "@/platform/device/phoneHands"

let can = null
/** Whether the app hands over what `name` is: `mic` or `voice`. */
export function appCan(name) {
  if (!appHands()) return false
  can ??= hand("can")
  return !!can[name]
}

export const appHasMicrophone = () => appCan("mic")

function samplesOf(base64) {
  const text = atob(base64)
  const bytes = new Uint8Array(text.length & ~1)
  for (let i = 0; i < bytes.length; i++) bytes[i] = text.charCodeAt(i)
  return new Int16Array(bytes.buffer)
}

// The phone records once at a time: the next one waits for the end of the one before.
let before = Promise.resolve()

/** As `openBrowserMicrophone`. */
export async function openAppMicrophone(ears) {
  const free = before
  let ended
  before = new Promise((done) => (ended = done))
  await free
  return record(ears, ended)
}

function record({ heard, lost }, ended) {
  return new Promise((resolve, reject) => {
    let open = false
    let closing = null
    let closed = () => {}
    const forget = onHand("mic", ({ state, pcm }) => {
      if (pcm) {
        const samples = samplesOf(pcm)
        heard(samples, levelOf(Float32Array.from(samples, (one) => one / 32768)))
      } else if (state === "on") {
        open = true
        resolve({ close })
      } else if (state) {
        forget()
        ended()
        if (!open) return reject(Object.assign(new Error(state), { reason: state }))
        if (closing) return closed()
        // The app ends it when it is left.
        closing = Promise.resolve()
        lost()
      }
    })
    const close = () =>
      (closing ??= new Promise((done) => {
        closed = done
        hand("mic-stop")
      }))
    hand("mic-start")
  })
}
