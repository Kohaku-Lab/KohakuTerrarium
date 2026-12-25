/**
 * What a figure acts: "busy", "wait", "idle", "fail" or "sleep". `state` is a word
 * `CreatureMark` takes, `asleep` whether nothing has happened for long.
 */
export function situationOf(state, asleep = false) {
  if (state === "waiting") return "wait"
  if (state === "processing") return "busy"
  if (asleep || state === "stopped" || state === "away") return "sleep"
  return state === "failed" ? "fail" : "idle"
}
