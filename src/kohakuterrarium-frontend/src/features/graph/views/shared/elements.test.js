import { expect, it } from "vitest"

import { edgeElement, kindsOnce } from "./elements"

it("names a kind of line once among those lit together, and keeps what a line says of itself", () => {
  const line = (id, kind, more = {}, drawn = {}) =>
    edgeElement({ id, kind, source: "a", target: id, ...more }, { lit: true, ...drawn })
  const edges = kindsOnce([
    line("dark", "direct", {}, { lit: false }),
    line("d1", "direct"),
    line("d2", "direct"),
    line("chosen", "direct", {}, { selected: true }),
    line("w1", "wire"),
    line("w2", "wire"),
    line("ping", "wire", { withContent: false }),
    line("asks", "wire", { prompt: "sum it up" }),
    line("v1", "via", { channelName: "tasks" }),
    line("v2", "via", { channelName: "reports" }),
  ])
  expect(edges.filter((edge) => edge.data.told).map((edge) => edge.id)).toEqual(["d2", "w2"])
})
