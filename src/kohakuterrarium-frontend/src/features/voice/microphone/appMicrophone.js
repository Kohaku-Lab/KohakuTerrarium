/**
 * The microphone of the KT app on Android, whose browser view gives the page none.
 *
 * The page asks with `hand("mic-start")` and `hand("mic-stop")`; the app answers with events
 * `kt-hand` of `what: "mic"`: `{ state: "on" | "off" | "denied" | "taken" }`, and `{ pcm }`, base64
 * of 16 bit samples, 16000 a second, the last one before `off`.
 */

import { levelOf } from "@/features/voice/microphone/sound"

const bridge = () => (typeof window === "undefined" ? null : window.KohakuBridge)

function hand(what, values = {}) {
  try {
    return JSON.parse(bridge().hand(what, JSON.stringify(values))) || {}
  } catch {
    return {}
  }
}

let can = null
/** Whether the app hands over what `name` is: `mic` or `voice`. */
export function appCan(name) {
  if (typeof bridge()?.hand !== "function") return false
  can ??= hand("can")
  return !!can[name]
}

/** Call `heard(detail)` each time the app tells of `what`. Returns the end of it. */
export function onHand(what, heard) {
  const listen = ({ detail }) => detail?.what === what && heard(detail.detail || {})
  window.addEventListener("kt-hand", listen)
  return () => window.removeEventListener("kt-hand", listen)
}

export const appHasMicrophone = () => appCan("mic")
export { hand }

function samplesOf(base64) {
  const text = atob(base64)
  const bytes = new Uint8Array(text.length & ~1)
  for (let i = 0; i < bytes.length; i++) bytes[i] = text.charCodeAt(i)
  return new Int16Array(bytes.buffer)
}

/** As `openBrowserMicrophone`. */
export function openAppMicrophone({ heard, lost }) {
  return new Promise((resolve, reject) => {
    let open = false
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
        if (!open) return reject(Object.assign(new Error(state), { reason: state }))
        if (closing) closed()
        else lost()
      }
    })
    let closing = null
    const close = () =>
      (closing ??= new Promise((done) => {
        closed = done
        hand("mic-stop")
      }))
    hand("mic-start")
  })
}
