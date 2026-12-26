// @vitest-environment node
import { expect, it } from "vitest"
import { reactive, watch } from "vue"

import { updateRow } from "./sameRow"

const row = (more = {}) => ({
  id: "a1",
  role: "assistant",
  _historyKeys: ["e:1", "e:2"],
  parts: [
    { id: "t1", type: "text", content: "hello" },
    { id: "c1", type: "tool", status: "done", args: { path: "a.py" }, children: [] },
  ],
  ...more,
})
const other = (at, change) =>
  row({ parts: row().parts.map((part, i) => (i === at ? { ...part, ...change } : part)) })

it.each([
  ["the same", row(), 0],
  ["another text", other(0, { content: "hello you" }), 1],
  ["another argument deep in a call", other(1, { args: { path: "b.py" } }), 1],
  ["one more part", row({ parts: [...row().parts, { id: "t2", type: "text", content: "x" }] }), 1],
])("a row that is read again as %s is written only where it differs", (_, fresh, writes) => {
  const kept = reactive(row())
  const call = kept.parts[1]
  let written = 0
  watch(kept, () => (written += 1), { deep: true, flush: "sync" })
  updateRow(kept, fresh)
  expect(written).toBe(writes)
  expect(kept).toEqual(fresh)
  expect(kept.parts[1]).toBe(call)
})

it("a row that came without parts gives up those shown live", () => {
  const kept = reactive(row({ _streaming: true }))
  updateRow(kept, { id: "a1", role: "assistant", isResponse: true })
  expect(kept.parts).toBe(undefined)
  expect(kept._streaming).toBe(true)
})
