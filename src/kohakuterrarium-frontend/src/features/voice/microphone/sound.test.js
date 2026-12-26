import { expect, it } from "vitest"

import { RATE, joined, toRate } from "./sound"

/** How much of `hertz` is in `samples`, 1 for a tone of full height. */
function share(samples, hertz) {
  let [re, im] = [0, 0]
  samples.forEach((one, i) => {
    const angle = (2 * Math.PI * hertz * i) / RATE
    re += one * Math.cos(angle)
    im += one * Math.sin(angle)
  })
  return (2 * Math.hypot(re, im)) / samples.length / 32767
}

it.each([48000, 44100, 16000, 8000])("brings %i samples a second to 16000", (from) => {
  const tones = [440, ...(from > 32000 ? [15000] : [])]
  const heard = Float32Array.from({ length: from }, (_, i) =>
    tones.reduce((sum, hertz) => sum + 0.4 * Math.sin((2 * Math.PI * hertz * i) / from), 0),
  )
  const rate = toRate(from)
  const pieces = []
  // The pieces of a microphone have any length.
  for (let at = 0; at < heard.length; at += 4099)
    pieces.push(rate.take(heard.subarray(at, at + 4099)))
  const all = joined([...pieces, rate.end()])
  expect(Math.abs(all.length - RATE)).toBeLessThanOrEqual(2)
  expect(share(all, 440)).toBeCloseTo(0.4, 1)
  // What is too high for the new rate must not come back as a low tone.
  if (tones.length > 1) expect(share(all, 1000)).toBeLessThan(0.02)
})
