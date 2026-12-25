import { expect, it } from "vitest"

import {
  differs,
  moreSpecs,
  putValue,
  valueOf,
} from "@/features/studio/design/creature/more/moreSpecs"

const all = (config) =>
  moreSpecs({ config, compacts: undefined, presets: null, t: (key) => key }).flatMap(
    (group) => group.specs,
  )
const different = (config) =>
  all(config)
    .filter((spec) => differs(config, spec))
    .map((spec) => spec.key)

it.each([
  [{ version: "1.0", controller: { tool_format: "native" } }, []],
  [{ compact: false }, ["enabled"]],
  [{ max_messages: 60, compact: { compact_model: "inherit" } }, ["model", "messages"]],
  [{ history: { embedding: { provider: "api", dimensions: 256 } } }, ["provider", "dimensions"]],
])("of %j only what is not as usual is told", (config, keys) => {
  expect(different(config)).toEqual(keys)
})

it("turns compaction on again, and leaves one place for a setting that stood at the top", () => {
  const written = []
  const patch = (path, value) => written.push([path, value])
  const spec = (config, key) => all(config).find((one) => one.key === key)
  const off = { compact: false }
  putValue(off, spec(off, "enabled"), true, patch)
  const old = { max_messages: 60 }
  expect(valueOf(old, spec(old, "messages"))).toBe(60)
  putValue(old, spec(old, "messages"), 20, patch)
  expect(written).toEqual([
    ["compact", undefined],
    ["max_messages", undefined],
    ["controller.max_messages", 20],
  ])
})
