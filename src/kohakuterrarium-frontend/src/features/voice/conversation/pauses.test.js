import { expect, it } from "vitest"

import { followVoice } from "@/features/voice/conversation/pauses"
import { RATE, joined, secondsOf } from "@/features/voice/microphone/sound"

/** `seconds` of a sound so loud, in decibels: a hiss that is the same at every run. */
function sound(seconds, db) {
  let seed = 7
  return Int16Array.from({ length: seconds * RATE }, () => {
    seed = (seed * 16807) % 2147483647
    return (seed / 2147483647 - 0.5) * 3.46 * 10 ** (db / 20) * 32767
  })
}
const room = (seconds) => sound(seconds, -60)
/** Syllables: a voice is never as even as a room. */
const speech = (seconds, db, between = -60) =>
  joined(
    Array.from({ length: Math.round(seconds * 5) }, () => [
      sound(0.14, db),
      sound(0.06, between),
    ]).flat(),
  )
const voice = (seconds) => speech(seconds, -20)
const echo = (seconds) => speech(seconds, -30)

/** What `ear` tells of `parts`, given in pieces as the app does: the kinds, a piece by its seconds. */
function told(ear, ...parts) {
  const all = joined(parts)
  const found = []
  for (let at = 0; at < all.length; at += 1600) found.push(...ear.take(all.slice(at, at + 1600)))
  return found.map((one) => (one.kind === "piece" ? Math.round(secondsOf(one.samples)) : one.kind))
}

it.each([
  ["one sentence", [room(1), voice(2), room(2)], ["began", 3, "ended"]],
  [
    "a pause to think: what was said so far is handed over, and it goes on",
    [room(1), voice(3), room(0.8), voice(3), room(2)],
    ["began", 4, 4, "ended"],
  ],
  ["a click", [room(1), sound(0.06, -20), room(2)], []],
  ["a loud room", [sound(10, -35)], []],
  ["somebody who speaks at once", [voice(2), room(2)], ["began", 2, "ended"]],
  [
    "a voice in a loud room",
    [sound(3, -40), speech(2, -20, -40), sound(2, -40)],
    ["began", 3, "ended"],
  ],
  [
    "somebody who does not pause",
    [room(1), voice(25), room(2)],
    ["began", expect.any(Number), expect.any(Number), expect.any(Number), "ended"],
  ],
])("%s", (_, parts, expected) => {
  expect(told(followVoice({ pause: 1.3 }), ...parts)).toEqual(expected)
})

it("a sentence with a pause to think goes whole to a service that counts requests", () => {
  const ear = followVoice({ pause: 1.3, whole: 8 })
  const said = [room(1), voice(3), room(0.8), voice(3), room(2)]
  expect(told(ear, ...said)).toEqual(["began", 7, "ended"])
})

it("what is read aloud comes back and is no voice; one that is louder is", () => {
  const ear = followVoice({ pause: 1.3 })
  told(ear, room(1))
  ear.over(true)
  expect(told(ear, echo(4))).toEqual([])
  expect(told(ear, voice(1))).toEqual(["began"])
})

it("the rest is given when the microphone is closed in the middle of a word", () => {
  const ear = followVoice({ pause: 1.3 })
  told(ear, room(1), voice(1))
  expect(ear.end().map((one) => one.kind)).toEqual(["piece", "ended"])
  expect(ear.end()).toEqual([])
})
