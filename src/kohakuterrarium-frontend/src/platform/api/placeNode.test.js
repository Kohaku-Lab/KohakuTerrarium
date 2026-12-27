import { expect, it } from "vitest"
import { computed, nextTick, watchEffect } from "vue"

import { labelPlace, nodeAtWork, placeLabel } from "./placeNode"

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
  stop()
})
