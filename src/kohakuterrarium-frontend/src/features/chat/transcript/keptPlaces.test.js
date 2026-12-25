import { expect, it } from "vitest"

import { messageOf, placeAt } from "./keptPlaces"

const row = (name, role, key) => ({
  id: key ? `h_${key}` : `m_${name}`,
  name,
  role,
  ...(key ? { _historyKeys: [key] } : {}),
})
// The conversation as it grew while it was looked at, and as the server tells it later.
const LIVE = [
  row("q1", "user", "e1"),
  row("a1", "assistant", "e2"),
  row("q2", "user"),
  row("a2", "assistant"),
  row("q3", "user"),
  row("a3", "assistant"),
]
const LATER = LIVE.map(({ name, role }, i) => row(name, role, `e${i + 1}`))
const NEWER = [...LATER, row("q4", "user", "e7"), row("a4", "assistant", "e8")]
// Two messages that stood alone while they came are one now.
const JOINED = [LATER[0], LATER[1], LATER[2], LATER[3], LATER[5]]

it.each([
  ["a message with a lasting key", 1, true, LIVE, NEWER, "a1"],
  ["one that came while the page was open", 4, true, LIVE, NEWER, "q3"],
  ["the same with older ones not read", 4, false, LIVE.slice(1), NEWER.slice(1), "a3"],
  ["one in a conversation that is all new", 3, true, LIVE.slice(2), LATER.slice(2), "a3"],
  ["one whose neighbour became a part of another", 5, true, LIVE, JOINED, "a3"],
  ["one that the pages read so far do not reach", 1, false, LIVE, NEWER.slice(4), undefined],
])("finds after a reload: %s", (_, index, whole, before, after, name) => {
  const place = JSON.parse(JSON.stringify(placeAt(before, index, -20, whole)))
  expect(messageOf(after, place, whole)?.name).toBe(name)
})
