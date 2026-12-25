import { afterEach, expect, it, vi } from "vitest"
import { effectScope, nextTick, ref } from "vue"

import { mathParts } from "@/features/chat/markdown/math"
import { useMathAhead } from "./mathAhead"

const said = (content) => ({ role: "assistant", parts: [{ type: "text", content }] })
const scope = effectScope()

afterEach(() => {
  scope.stop()
  vi.useRealTimers()
})

it("has formulas ready for a message that nobody has scrolled to", async () => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] })
  const messages = ref([{ role: "user", content: [{ type: "image" }] }, said("costs $5")])
  scope.run(() => useMathAhead(messages))
  await vi.advanceTimersByTimeAsync(1000)
  expect(mathParts.value).toBe(null)

  messages.value.unshift(said("so \\(a^2\\) grows"))
  await nextTick()
  await vi.advanceTimersByTimeAsync(1000)
  vi.useRealTimers()
  await vi.waitFor(() => expect(mathParts.value?.katex).toBeTruthy(), 5000)
})
