import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { h } from "vue"

import AssistantText from "@/features/chat/message/row/AssistantText.vue"
import MarkdownRenderer from "@/features/markdown/MarkdownRenderer.vue"
import { licencesOf, loadStickers, mixFigures } from "@/features/stickers/store"
import { useStickerMarks } from "@/features/stickers/useStickerMarks"
import { outdateTables } from "@/platform/ws/serverChanges/tables"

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

it("draws the stickers of a list that changed on the server, and keeps them while it is away", async () => {
  await loadStickers()
  const content = "[sticker: Dog waves]"
  const wrapper = mount({
    setup() {
      useStickerMarks(() => null)
      return () => h(MarkdownRenderer, { content })
    },
  })
  const pictures = async () => {
    await vi.advanceTimersByTimeAsync(500)
    await flushPromises()
    return wrapper.findAll("img").map((one) => one.attributes("src"))
  }
  expect(await pictures()).toEqual([])
  const DOG = { key: "friends/dog", who: ["dog"], says: { en: "Dog waves" }, find: [] }
  http.get.mockResolvedValue({ data: { packs: [], stickers: [CAT, DOG], offer: null } })
  outdateTables()
  expect(await pictures()).toEqual(["/api/stickers/friends/dog"])
  http.get.mockRejectedValue(new Error("away"))
  outdateTables()
  expect(await pictures()).toEqual(["/api/stickers/friends/dog"])
})

it("names the licence of a figure on its stickers, and that of the pack on the others", () => {
  const own = { license: "CC BY-NC-SA 4.0", link: "https://nc" }
  const packs = [
    { id: "kohaku", license: "CC BY 4.0", link: "https://by", licenses: { kohaku: own } },
    // From a server that knows one licence for a pack.
    { id: "friends", license: "CC0", link: "" },
  ]
  const alone = { key: "kohaku/kohaku-fish", who: ["kohaku"] }
  const both = { key: "kohaku/cuddle", who: ["kt", "kohaku"] }
  const mila = { key: "kohaku/mila", who: ["mila"] }
  const said = (...stickers) =>
    licencesOf(packs, stickers).map(({ who, license, first }) => [who, license, first])
  expect(said(alone, mila, both, CAT)).toEqual([
    ["", "CC BY 4.0", true],
    ["kohaku", "CC BY-NC-SA 4.0", false],
    ["", "CC0", true],
  ])
  expect(said(both)).toEqual([["kohaku", "CC BY-NC-SA 4.0", true]])
  expect(said(mila)).toEqual([["", "CC BY 4.0", true]])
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
