import { expect, it } from "vitest"
import { computed, nextTick, watchEffect } from "vue"

import { siteColorFor } from "@/state/machines/cluster"
import { labelPlace, nodeAtWork, placeLabel, placeNode } from "./placeNode"

it("comes to rest when two creatures call one place differently, and shows the name of the list", async () => {
  const at = (label) => ({ home_node: "_host", works_at: { base: "station", label } })
  let drawn = 0
  const row = (label) => computed(() => placeLabel(nodeAtWork(at(label))))
  const rows = [row("Garden server"), row("station")]
  const stop = watchEffect(() => {
    drawn += 1
    if (drawn > 20) throw new Error("the page draws for ever")
    rows.forEach((one) => one.value)
  })
  await nextTick()
  labelPlace("station", "My shed")
  await nextTick()
  expect(rows.map((one) => one.value)).toEqual(["My shed", "My shed"])
  // One place, though a creature on another machine works there too.
  expect(siteColorFor(placeNode("attic", "station"))).toBe(siteColorFor(placeNode("", "station")))
  stop()
})
