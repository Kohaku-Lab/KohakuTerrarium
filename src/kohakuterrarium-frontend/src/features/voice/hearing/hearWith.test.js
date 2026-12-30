/** A failed vocabulary lookup must not cost the recording or reuse another user's words. */
import { afterEach, expect, it, vi } from "vitest"

import { browserRecognizers } from "@/features/voice/recognizers"
import { voiceAPI } from "@/platform/api/voice"
import { hearWith, sourceAt } from "./hearWith"

afterEach(() => vi.restoreAllMocks())

it("refreshes hints on retry and still hears with the recording's names offline", async () => {
  vi.spyOn(voiceAPI, "settings")
    .mockResolvedValueOnce({ words: ["Karyo", "<  test >", "karyo"] })
    .mockResolvedValueOnce({ words: ["Terrarium"] })
    .mockRejectedValueOnce(new Error("offline"))
  vi.spyOn(browserRecognizers, "load").mockResolvedValue(({ words }) => words.join("/"))
  const source = sourceAt({ selector: "ext:qa/ear", label: "Ear" })
  const said = { names: ["KT", "a".repeat(61)] }
  const run = async () =>
    (await hearWith(source, new Int16Array(1), said, new AbortController().signal)).text
  expect(await run()).toBe("Karyo/test/KT")
  expect(await run()).toBe("Terrarium/KT")
  expect(await run()).toBe("KT")
})
