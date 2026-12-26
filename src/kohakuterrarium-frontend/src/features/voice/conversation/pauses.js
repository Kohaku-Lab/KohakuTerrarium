/** Tells from the sound of a microphone when somebody speaks, pauses and has finished. Pure. */

import { RATE, joined } from "@/features/voice/microphone/sound"

const FRAME_S = 0.02
const FRAME = RATE * FRAME_S
const framesIn = (seconds) => Math.round(seconds / FRAME_S)

/** The room is as loud as the quietest tenth of so long a time. */
const ROOM = framesIn(3)
/** Nobody is heard before the room is known. */
const KNOWN = framesIn(0.4)
/** What is louder at first is somebody who speaks at once, and not the room. */
const LOUD_ROOM_DB = -35
/** So much louder than the room is a voice, and so much less keeps it one. */
const VOICE_DB = 8
const STAYS_DB = 5
const FAINTEST_DB = -55
/** So many of the last frames are loud when somebody begins; more while something is read aloud. */
const BEGINS = { of: framesIn(0.24), loud: framesIn(0.14) }
const BEGINS_OVER = { of: framesIn(0.4), loud: framesIn(0.26) }
/** A voice over what is read aloud is so much louder than what comes back of that. */
const OVER_DB = 6
const LEARNS = framesIn(0.5)
/** What lies before the beginning goes along: the first sound of a word is faint. */
const BEFORE = framesIn(0.5)
/** After so short a pause what was said so far is handed over, when it is so long. */
const GAP = framesIn(0.4)
/** Without any pause it is cut at the quietest place of its end. */
const LONGEST = framesIn(12)
const CUT_IN = framesIn(2)
/** So much silence stays at both sides of a piece. */
const MARGIN = framesIn(0.2)

function loudness(samples) {
  let sum = 0
  for (const one of samples) sum += (one / 32768) ** 2
  return 10 * Math.log10(sum / samples.length + 1e-9)
}

/** The value `share` of `values` lie below. */
function quantile(values, share) {
  const sorted = [...values].sort((a, b) => a - b)
  return sorted[Math.floor((sorted.length - 1) * share)]
}

/**
 * Follows one microphone. `take(samples)` gives what happened, in its order:
 * `{ kind: "began" }`, `{ kind: "piece", samples }` for each stretch that can be written
 * down, and `{ kind: "ended" }` when nothing was said for `pause` seconds. A piece of `whole`
 * seconds does not wait for that. `over(true)` says that something is read aloud meanwhile,
 * `soFar()` is what is being said, null in a pause, `end()` gives the rest.
 */
export function followVoice({ pause, whole = 1.2 }) {
  const ends = framesIn(pause)
  const enough = framesIn(whole)
  let rest = new Int16Array(0)
  let room = []
  let echo = null
  /** Since when nobody speaks: the last frames, `{ samples, db, loud }`. */
  let before = []
  /** The piece that is being said, null while nobody speaks. */
  let piece = null
  let quiet = 0

  function isLoud(db) {
    if (room.length < KNOWN) return false
    const heard = quantile(room, 0.1)
    const floor = room.length < ROOM ? Math.min(heard, LOUD_ROOM_DB) : heard
    if (piece) return db > Math.max(floor + STAYS_DB, FAINTEST_DB)
    const above = echo?.length >= LEARNS ? quantile(echo, 0.95) + OVER_DB : -Infinity
    if (echo && echo.length < LEARNS) return false
    return db > Math.max(floor + VOICE_DB, FAINTEST_DB, above)
  }

  const loudIn = (frames) => frames.filter((one) => one.loud).length
  /** `frames` from shortly before their first loud one to shortly after their last. */
  function cutOut(frames) {
    const from = Math.max(0, frames.findIndex((one) => one.loud) - BEFORE)
    const to = frames.findLastIndex((one) => one.loud) + 1 + MARGIN
    return { kind: "piece", samples: joined(frames.slice(from, to).map((one) => one.samples)) }
  }

  function frame(samples) {
    const db = loudness(samples)
    const one = { samples, db, loud: isLoud(db) }
    room = [...room, db].slice(-ROOM)
    if (!piece) {
      if (echo && !one.loud) echo = [...echo, db].slice(-ROOM)
      before = [...before, one].slice(-BEFORE)
      const { of, loud } = echo ? BEGINS_OVER : BEGINS
      if (loudIn(before.slice(-of)) < loud) return []
      piece = before
      before = []
      quiet = 0
      return [{ kind: "began" }]
    }
    piece.push(one)
    quiet = one.loud ? 0 : quiet + 1
    if (quiet >= ends) return finish()
    if (quiet === GAP && loudIn(piece) && piece.length >= enough) {
      const said = cutOut(piece)
      piece = piece.slice(-MARGIN)
      return [said]
    }
    if (piece.length < LONGEST) return []
    const tail = piece.slice(-CUT_IN).map((each) => each.db)
    const at = piece.length - CUT_IN + tail.indexOf(Math.min(...tail))
    const said = cutOut(piece.slice(0, at))
    piece = piece.slice(at)
    return [said]
  }

  function finish() {
    const said = loudIn(piece) ? [cutOut(piece)] : []
    before = piece.slice(-BEFORE)
    piece = null
    return [...said, { kind: "ended" }]
  }

  return {
    take(samples) {
      const all = joined([rest, samples])
      const found = []
      let at = 0
      for (; at + FRAME <= all.length; at += FRAME) found.push(...frame(all.slice(at, at + FRAME)))
      rest = all.slice(at)
      return found
    },
    over(on) {
      if (on === !!echo) return
      echo = on ? [] : null
    },
    soFar: () => (piece && quiet < MARGIN ? cutOut(piece).samples : null),
    end: () => (piece ? finish() : []),
  }
}
