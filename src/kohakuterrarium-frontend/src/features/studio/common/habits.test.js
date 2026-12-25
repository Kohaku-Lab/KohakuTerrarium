import { describe, expect, it } from "vitest"

import { habitText } from "./habits"

const t = (key, values) => {
  if (key === "raise.habit.unheard") return key
  return values ? `${key} ${values.names}` : key
}
const gate = { name: "permgate", source: "builtin", description: "Pause tool execution." }

describe("the habit a plugin gives", () => {
  it.each([
    [{}, "raise.habit.permgate"],
    [{ skip_unchanging: true }, "raise.habit.permgate.changes"],
    [{ gated_tools: ["bash"], skip_unchanging: true }, "raise.habit.permgate.named bash"],
    [{ gated_tools: ["bash", "*"] }, "raise.habit.permgate"],
  ])("of the gate with %j says when it asks", (options, said) => {
    expect(habitText(gate, options, t)).toBe(said)
  })

  it.each([
    [{ ...gate, source: "package:x" }, "Pause tool execution."],
    [{ name: "unheard", source: "builtin", description: "Hums. Loudly." }, "Hums."],
    [{ name: "x", source: "package:x", description: "提醒進度；可關掉。" }, "提醒進度。"],
    [null, ""],
  ])("of %j is what it says of itself", (plugin, said) => {
    expect(habitText(plugin, undefined, t)).toBe(said)
  })
})
