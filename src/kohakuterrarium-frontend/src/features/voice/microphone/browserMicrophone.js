/** The microphone as the browser gives it. */

import workletUrl from "./worklet.js?url&no-inline"
import { levelOf, toRate } from "@/features/voice/microphone/sound"

const WANTED = {
  channelCount: 1,
  echoCancellation: true,
  noiseSuppression: true,
  autoGainControl: true,
}
/** After how long an ending worklet is not waited for. */
const LAST_MS = 500

/**
 * Open the microphone; the browser asks the user the first time. `heard(samples, level)` gets
 * what it hears, `RATE` samples a second of 16 bit, `lost()` tells that it went away. Resolves
 * to `{ close }`, which hands over the last piece first.
 */
export async function openBrowserMicrophone({ heard, lost }) {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: WANTED })
  const context = new AudioContext()
  let node = null
  const release = () => {
    stream.getTracks().forEach((track) => track.stop())
    context.close().catch(() => {})
  }
  try {
    if (context.state === "suspended") await context.resume()
    await context.audioWorklet.addModule(workletUrl)
    node = new AudioWorkletNode(context, "kt-listener", { numberOfOutputs: 0 })
  } catch (error) {
    release()
    throw error
  }
  const rate = toRate(context.sampleRate)
  let ended = () => {}
  node.port.onmessage = ({ data }) => {
    if (data === null) return ended()
    heard(rate.take(data), levelOf(data))
  }
  context.createMediaStreamSource(stream).connect(node)
  stream.getAudioTracks()[0].addEventListener("ended", lost)

  let closing = null
  const close = () =>
    (closing ??= new Promise((resolve) => {
      const timer = setTimeout(resolve, LAST_MS)
      ended = () => {
        clearTimeout(timer)
        resolve()
      }
      node.port.postMessage("end")
    }).then(() => {
      heard(rate.end(), 0)
      node.port.onmessage = null
      release()
    }))
  return { close }
}
