/**
 * What a figure acts: "busy", "wait", "idle" or "sleep". `state` is a word
 * `CreatureMark` takes, `asleep` whether nothing has happened for long.
 */
export function situationOf(state, asleep = false) {
  if (state === "waiting") return "wait"
  if (state === "processing") return "busy"
  return asleep || state === "stopped" || state === "away" ? "sleep" : "idle"
}
