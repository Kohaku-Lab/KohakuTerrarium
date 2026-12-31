/** A failed vocabulary lookup must not cost the recording or reuse another user's words. */
import { afterEach, expect, it, vi } from "vitest"

import { browserRecognizers } from "@/features/voice/recognizers"
import { voiceAPI } from "@/platform/api/voice"
import { hearWith, sourceAt, startDictation } from "./hearWith"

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

function dictation(live) {
  const source = sourceAt({ selector: "ext:qa/ear", label: "Ear" })
  const pieces = [Int16Array.of(1, 2)]
  vi.spyOn(voiceAPI, "settings").mockResolvedValue({ words: [] })
  const job = startDictation(live, source, {}, pieces, new AbortController().signal, () => {})
  return { pieces, job }
}

it("delivers the prefix and closing block even if the recognizer loads after release", async () => {
  const { pieces, job } = dictation(async ({ audio }) => {
    const heard = []
    for await (const block of audio) {
      heard.push(...block)
      block.fill(0)
    }
    return heard.join("")
  })
  pieces.push(Int16Array.of(3))
  const { text } = await job.finish()
  expect(text).toBe("123")
  expect(pieces[0][0]).toBe(1)
})

it("does not mistake an early empty result for silence or retry it automatically", async () => {
  const { job } = dictation(async () => "")
  await expect(job.finish()).rejects.toMatchObject({
    voiceCode: "client_failed",
  })
})
