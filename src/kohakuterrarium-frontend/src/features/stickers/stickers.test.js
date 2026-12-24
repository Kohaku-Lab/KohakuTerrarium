import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { h } from "vue"

import AssistantText from "@/features/chat/message/row/AssistantText.vue"
import MarkdownRenderer from "@/features/chat/markdown/MarkdownRenderer.vue"
import { loadStickers, mixFigures } from "@/features/stickers/store"
import { useStickerMarks } from "@/features/stickers/useStickerMarks"

const http = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }))
vi.mock("@/platform/api/api", () => ({ default: http }))

const CAT = { key: "friends/cat", who: ["cat"], says: { en: "Cat hugs you" }, find: ["hug"] }

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
  http.get.mockResolvedValue({ data: { packs: [], stickers: [CAT], offer: null } })
  http.post.mockImplementation(async (_url, { words }) => ({
    data: Object.fromEntries(words.map((one) => [one, one === "a hug" ? CAT.key : null])),
  }))
})
afterEach(() => vi.useRealTimers())

/** What people see: the pictures of `content` and its words. */
async function shown(gem, part, props) {
  const host = {
    setup() {
      useStickerMarks(() => gem)
      return () => h(part, props)
    },
  }
  const wrapper = mount(host)
  await vi.advanceTimersByTimeAsync(500)
  await flushPromises()
  return [wrapper.findAll("img").map((one) => one.attributes("src")), wrapper.text()]
}

const PICTURE = "/api/stickers/friends/cat"

it.each([
  ["the mood of a Gems is found", { look: "kohaku" }, "Yes. [sticker: a hug]", [PICTURE], "Yes."],
  ["nothing fits", { look: "kohaku" }, "Yes. [sticker: quantum]", [], "Yes."],
  ["it is still being written", { look: "kohaku" }, "Yes. [sticker: a h", [], "Yes."],
  ["another creature names one", null, "Yes. [sticker: a hug]", [], "Yes. [sticker: a hug]"],
  ["in code", { look: "kohaku" }, "`[sticker: a hug]`", [], "[sticker: a hug]"],
])("draws an answer when the list is there already: %s", async (_name, gem, content, src, text) => {
  await loadStickers()
  expect(await shown(gem, AssistantText, { answers: true, content })).toEqual([src, text])
})

it("draws what the user sent by its exact words, in the chat of a Gems too", async () => {
  const content = "[sticker: Cat hugs you] [sticker: a hug]"
  const seen = await shown({ look: "kohaku" }, MarkdownRenderer, { content })
  expect(seen).toEqual([[PICTURE], "[sticker: a hug]"])
})

it("mixes the figures, and every sticker stays", () => {
  const of = (who, count) => Array.from({ length: count }, (_, i) => ({ key: who + i, who: [who] }))
  const all = [
    ...of("kohaku", 5),
    ...of("kt", 2),
    ...of("jade", 2),
    ...of("opal", 1),
    { key: "x", who: [] },
  ]
  const mixed = mixFigures(all)
  expect(new Set(mixed)).toEqual(new Set(all))
  expect(mixed).toHaveLength(all.length)
  expect(mixed.findIndex((one, i) => i && one.who[0] === mixed[i - 1].who[0])).toBe(-1)
})
