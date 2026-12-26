// @vitest-environment node
import { expect, it } from "vitest"
import { ref } from "vue"

import { useUsedOrder } from "./useUsedOrder"

it("puts the session used last first and moves no row while the page is open", () => {
  const used = { a: "2026-12-24T08:00:00Z", b: "2026-12-25T08:00:00Z" }
  const list = ref([{ id: "a" }, { id: "b" }])
  const shown = useUsedOrder(
    () => list.value,
    (s) => used[s.id],
  )
  const ids = () => shown.value.map((s) => s.id)
  expect(ids()).toEqual(["b", "a"])
  used.a = "2026-12-25T09:00:00Z"
  list.value = [{ id: "a" }, { id: "b" }, { id: "new" }]
  expect(ids()).toEqual(["new", "b", "a"])
  list.value = [{ id: "a" }, { id: "new" }]
  expect(ids()).toEqual(["new", "a"])
})
