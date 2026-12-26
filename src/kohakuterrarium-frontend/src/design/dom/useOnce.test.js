// @vitest-environment node
import { expect, it } from "vitest"
import { ref } from "vue"

import { useOnce } from "./useOnce"

it("is true from the first time on, and never goes back", () => {
  const open = ref(false)
  const used = useOnce(open)
  expect(used.value).toBe(false)
  open.value = true
  expect(used.value).toBe(true)
  open.value = false
  expect(used.value).toBe(true)
  expect(useOnce(ref(true)).value).toBe(true)
})
