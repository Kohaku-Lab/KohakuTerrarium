// @vitest-environment node
import { expect, it } from "vitest"

import { usersOf } from "./packageUse"

it("finds the creatures and packages that use one, under either of its names", () => {
  const pkg = { name: "plant-shop", manifest_name: "plants" }
  const packages = [pkg, { name: "garden", needs: ["plants"] }, { name: "plants-two", needs: [] }]
  const creature = (name, config_ref) => ({ name, config_ref })
  const graphs = [
    { creatures: [creature("bob", "@plants/creatures/bob"), creature("own", "@/creatures/own")] },
    { creatures: [creature("ann", "@plant-shop/creatures/ann"), creature("made", null)] },
    { creatures: [creature("other", "@plants-two/creatures/bob")] },
    { node_id: "desk", creatures: [creature("far", "@plants/creatures/bob")] },
  ]
  expect(usersOf(pkg, packages, graphs)).toEqual({ running: ["bob", "ann"], needing: ["garden"] })
  expect(usersOf(pkg, [pkg], graphs, "desk")).toEqual({ running: ["far"], needing: [] })
})
