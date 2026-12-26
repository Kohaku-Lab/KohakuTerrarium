// @vitest-environment node
import { expect, it } from "vitest"

import { runWriters } from "./runWriters"

const user = (content, by) => ({ role: "user", content, ...(by && { by }) })
const system = { role: "system", content: "You look for things." }
const rules = user("[Private context fork instructions]\nBe short.")

it.each([
  [
    "noted",
    [
      system,
      user("find x", "creature"),
      user("[Working folder: /a]", "kt"),
      user("and y", "user"),
      user("?"),
    ],
    { inherited_message_count: 0 },
    ["creature", "kt", "user", ""],
  ],
  [
    "an old run",
    [system, user("find x"), user("[Working folder: /a]")],
    { inherited_message_count: 0 },
    ["creature", ""],
  ],
  [
    "an old fork",
    [system, user("hello"), rules, user("find x"), user("later")],
    { inherited_message_count: 2 },
    ["", "", "creature", ""],
  ],
  [
    "an old fork of unknown length",
    [system, user("hello"), rules, user("find x")],
    null,
    ["", "", "creature"],
  ],
  [
    "an old side conversation",
    [system, user("hello"), rules, user("which one?")],
    { inherited_message_count: 2, audience: "user" },
    ["", "", "user"],
  ],
])("names who wrote each line: %s", (_name, messages, meta, expected) => {
  const writerOf = runWriters(messages, meta)
  expect(messages.filter((one) => one.role === "user").map(writerOf)).toEqual(expected)
})
