// @vitest-environment node
import { expect, it } from "vitest"

import { toolArgPieces } from "../toolArgs"
import { argumentRows } from "./argumentRows"

const typed = (rows) => JSON.stringify(rows).includes("hunter2")
const nested = { do: "hold", keys: "shift", steps: [{ do: "type", text: "hunter2" }] }

it.each([
  [
    "computer_do",
    {
      steps: [
        { do: "click", x: 1 },
        { do: "type", text: "hunter2" },
      ],
    },
  ],
  ["computer_do[12ab9f]", { steps: JSON.stringify([{ do: "type", text: "hunter2" }]) }],
  ["computer_do", { steps: [nested] }],
  ["computer_do", { steps: '[{"do": "type", "text": "hunter2"' }],
  ["computer_do", { actions: [{ kind: "type", text: "hunter2" }] }],
  ["computer_do", { steps: [{ do: "repeat", actions: [{ action: "type", text: "hunter2" }] }] }],
  ["browser_act", { steps: [{ do: "type", text: "hunter2" }] }],
  ["computer_do", '{"steps": [{"do": "type", "text": "hunter2"'],
  ["computer_do", { info: "steps=[{'do': 'type', 'text': 'hunter2'}, {'do': 'key'}]" }],
  ["computer_do", { info: "steps=[{'do': 'type', 'text': 'hunter2 and mo" }],
  ["browser_act", { actions: [{ kind: "type", ref: "e3", text: "hunter2" }] }],
])("shows what %s typed only to who asks for it", (name, args) => {
  const call = { name, args }
  expect(typed(argumentRows(call))).toBe(false)
  expect(argumentRows(call)[0].hides).toBe(true)
  expect(typed(argumentRows(call, { typed: true }))).toBe(true)
  expect(typed(toolArgPieces(call))).toBe(false)
})

it("names each argument and keeps every sign of it", () => {
  const message = `${"a line\n".repeat(5000)}the end`
  const rows = argumentRows({ name: "group_send", args: { to: "bob", message, tries: 2 } })
  expect(rows.map(({ name, text }) => [name, text])).toEqual([
    ["to", "bob"],
    ["message", message],
    ["tries", "2"],
  ])
})
