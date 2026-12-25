import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"
import { defineComponent, h, ref, watch } from "vue"

import { withoutSymbolParts } from "@/features/chat/message/symbolParts"
import MarkdownRenderer from "./MarkdownRenderer.vue"
import { provideSymbols, useSymbols } from "./symbols"

const PICTURES = {
  ":cat:": "/p?key=cat",
  ":cat_2:": "/p?key=cat2",
  "[sticker: Wave (big)]": "/p?key=wave",
  ":❤️1234:": "/p?key=heart",
}

describe("emoji of chat apps in a text", () => {
  beforeEach(() => setActivePinia(createPinia()))

  function show(content, pictures = ref(PICTURES)) {
    const Host = defineComponent({
      setup() {
        provideSymbols(pictures)
        return () => h(MarkdownRenderer, { content })
      },
    })
    const wrapper = mount(Host)
    return {
      wrapper,
      drawn: () => wrapper.findAll("img.kt-symbol").map((img) => img.attributes("src")),
    }
  }

  it.each([
    ["hi :cat: and **:cat_2:**", ["/p?key=cat", "/p?key=cat2"]],
    ["[sticker: Wave (big)]", ["/p?key=wave"]],
    ["so :❤️1234:", ["/p?key=heart"]],
    ["at 10:cat:30, `:cat:` [:cat:](https://example.org) :dog:", []],
    ["```\n:cat:\n```", []],
  ])("draws %j", (text, addresses) => {
    expect(show(text).drawn()).toEqual(addresses)
  })

  it("draws the names of a text that stands there when the pictures come", async () => {
    const pictures = ref({})
    const { wrapper, drawn } = show("hello :cat:", pictures)
    expect(wrapper.text()).toBe("hello :cat:")
    pictures.value = PICTURES
    await flushPromises()
    expect(drawn()).toEqual(["/p?key=cat"])
  })

  it("does not tell the texts of the same pictures given again", async () => {
    const pictures = ref({ ...PICTURES })
    let told = 0
    const Text = defineComponent({
      setup() {
        watch(useSymbols(), () => (told += 1))
        return () => null
      },
    })
    mount(
      defineComponent({
        setup() {
          provideSymbols(pictures)
          return () => h(Text)
        },
      }),
    )
    pictures.value = { ...PICTURES }
    await flushPromises()
    expect(told).toBe(0)
    pictures.value = { ...PICTURES, ":cat:": "/p?key=another" }
    await flushPromises()
    expect(told).toBe(1)
  })

  it("shows emoji alone large", () => {
    const large = (text) => show(text).wrapper.findAll(".kt-symbol--alone").length
    expect([large(":cat: :cat:"), large("a :cat:")]).toEqual([2, 0])
  })
})

it("the pictures for the model are not shown beside their names", () => {
  const text = { type: "text", text: "look :cat:" }
  const label = { type: "text", text: ":cat: is this picture:" }
  const meta = { source_type: "symbol:discord/emoji/1", source_name: ":cat:" }
  const symbol = { type: "image_url", image_url: { url: "data:" }, meta }
  const photo = { type: "image_url", image_url: { url: "data:" } }
  expect(withoutSymbolParts([text, label, symbol, photo])).toEqual([text, photo])
})
