/** Sound as the models take it: 16 kHz, one channel, 16 bit. Pure. */

export const RATE = 16000
/** How far to both sides a sample of the result looks, in samples of the result. */
const REACH = 8

/** `sinc` under a Hann window: 1 at 0, 0 at every other whole number and past `REACH`. */
function weight(x) {
  if (x === 0) return 1
  if (Math.abs(x) >= REACH) return 0
  const angle = Math.PI * x
  return (Math.sin(angle) / angle) * (0.5 + 0.5 * Math.cos(angle / REACH))
}

/** Brings sound of `from` samples a second to `RATE`, piece by piece: `take(samples)` gives 16 bit ones. */
export function toRate(from) {
  const step = from / RATE
  const wide = Math.max(1, step)
  const reach = Math.ceil(REACH * wide)
  let kept = new Float32Array(reach)
  let at = reach // where the next sample of the result lies in `kept`

  function take(samples, last = false) {
    const all = new Float32Array(kept.length + samples.length + (last ? reach : 0))
    all.set(kept)
    all.set(samples, kept.length)
    const out = new Int16Array(Math.max(0, Math.ceil((all.length - reach - at) / step)))
    for (let i = 0; i < out.length; i++, at += step) {
      const first = Math.ceil(at) - reach
      let sum = 0
      let whole = 0
      for (let k = Math.max(0, first); k <= at + reach && k < all.length; k++) {
        const share = weight((k - at) / wide)
        sum += all[k] * share
        whole += share
      }
      out[i] = Math.round(Math.max(-1, Math.min(1, whole ? sum / whole : 0)) * 32767)
    }
    const drop = Math.max(0, Math.floor(at) - reach)
    kept = all.slice(drop)
    at -= drop
    return out
  }
  return { take, end: () => take(new Float32Array(0), true) }
}

/** One array of all `pieces`. */
export function joined(pieces) {
  const all = new Int16Array(pieces.reduce((sum, one) => sum + one.length, 0))
  let at = 0
  for (const one of pieces) {
    all.set(one, at)
    at += one.length
  }
  return all
}

/** How loud `samples`, from -1 to 1, are: 0 for silence, 1 for a loud voice. */
export function levelOf(samples) {
  if (!samples.length) return 0
  let sum = 0
  for (const one of samples) sum += one * one
  const decibels = 10 * Math.log10(sum / samples.length + 1e-9)
  return Math.max(0, Math.min(1, (decibels + 60) / 50))
}

export const secondsOf = (samples) => samples.length / RATE

/** `samples` of 16 bit as a WAV file. */
export function toWav(samples) {
  const view = new DataView(new ArrayBuffer(44))
  const word = (at, text) => [...text].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)))
  const bytes = samples.length * 2
  word(0, "RIFF")
  view.setUint32(4, 36 + bytes, true)
  word(8, "WAVEfmt ")
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true)
  view.setUint16(22, 1, true)
  view.setUint32(24, RATE, true)
  view.setUint32(28, RATE * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  word(36, "data")
  view.setUint32(40, bytes, true)
  return new Blob([view, samples], { type: "audio/wav" })
}
