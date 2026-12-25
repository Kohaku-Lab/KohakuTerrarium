import { expect, it } from "vitest"

import { continuedRows, placesOfParts } from "./continuedRows"

const call = (jobId) => ({ type: "tool", jobId })
const text = (content) => ({ type: "text", content })
const live = (id, role, more) => ({ id, role, ...more })
const logged = (id, role, more) => ({ id, role, _historyKeys: [id], ...more })
const ids = (prev, next) =>
  Object.fromEntries([...continuedRows(prev, next)].map(([at, row]) => [next[at].id, row.id]))

it.each([
  [
    "an answer by its calls, though an older one comes in before it",
    [live("a1", "assistant", { parts: [call("j2")] })],
    [
      logged("h1", "assistant", { parts: [call("j1")] }),
      logged("h2", "assistant", { parts: [call("j2")] }),
    ],
    { h2: "a1" },
  ],
  [
    "what the user wrote by its event, not by its words",
    [
      live("u1", "user", { eventId: "e1", content: "yes" }),
      live("u2", "user", { eventId: "e2", content: "yes" }),
    ],
    [
      logged("h2", "user", { eventId: "e2", content: "yes" }),
      logged("h3", "user", { eventId: "e3", content: "yes" }),
    ],
    { h2: "u2" },
  ],
  [
    "the rows after one that both have",
    [logged("h1", "user"), live("a1", "assistant", { parts: [text("So")] })],
    [logged("h1", "user"), logged("h2", "assistant", { parts: [text("So far")] })],
    { h2: "a1" },
  ],
  [
    "no answer with other calls",
    [logged("h1", "user"), live("a1", "assistant", { parts: [call("j1")] })],
    [logged("h1", "user"), logged("h2", "assistant", { parts: [call("j9")] })],
    {},
  ],
  ["nothing in a conversation that is emptied", [live("a1", "assistant")], [], {}],
  [
    "no row the log already has",
    [logged("h1", "assistant"), logged("h2", "assistant")],
    [logged("h1", "assistant"), logged("h3", "assistant")],
    {},
  ],
  ["nothing where the conversation begins empty", [live("a1", "assistant")], [], {}],
])("goes on with %s", (_, prev, next, expected) => {
  expect(ids(prev, next)).toEqual(expected)
})

it("finds a text again behind the same call though one before it came in", () => {
  const before = placesOfParts([call("j1"), text("then")])
  const after = placesOfParts([text("first"), call("j1"), text("then")])
  expect(after.slice(1)).toEqual(before)
  expect(new Set(after).size).toBe(3)
})
