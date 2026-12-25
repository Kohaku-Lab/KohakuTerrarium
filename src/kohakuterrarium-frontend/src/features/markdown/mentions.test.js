import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h } from "vue"

import MarkdownRenderer from "./MarkdownRenderer.vue"
import { provideMentions, splitMentions } from "./mentions"

const NAMES = ["ann", "ann-lee", "bob"]
const names = (text) =>
  splitMentions(text, NAMES)
    .filter((piece) => piece.name)
    .map((piece) => piece.name)

describe("names in a text", () => {
  it("takes the longest name and ignores what only looks like one", () => {
    expect(names("@ann-lee and @ann, @bob.")).toEqual(["ann-lee", "ann", "bob"])
    expect(names("mail ann@bob.org, @annex, @ann_2, @@ann, a/@ann, @nobody")).toEqual([])
  })

  it("knows a name in other letters and the one word for everybody, as the server does", () => {
    expect(names("@Ann, @BOB")).toEqual(["ann", "bob"])
    const everybody = (text, among) => splitMentions(text, among).map((piece) => piece.everybody)
    expect(everybody("@All", NAMES)).toEqual([true])
    expect(everybody("@all", ["all"])).toEqual([undefined])
    expect(names("@allies")).toEqual([])
  })

  it("keeps the text around them whole", () => {
    const text = "hi @bob, see @human!"
    const pieces = splitMentions(text, NAMES)
    expect(pieces.map((p) => p.text ?? `@${p.name}`).join("")).toBe(text)
    expect(pieces.find((p) => p.me).name).toBe("human")
  })
})

describe("names in Markdown", () => {
  beforeEach(() => setActivePinia(createPinia()))

  function show(content, open = vi.fn()) {
    const Host = defineComponent({
      setup() {
        provideMentions({ names: () => NAMES, me: () => "You", open })
        return () => h(MarkdownRenderer, { content })
      },
    })
    return { wrapper: mount(Host), open }
  }

  it("marks them, opens a creature by click and by Enter, and calls the user by name", async () => {
    const { wrapper, open } = show("**@ann** and @human")
    const [ann, me] = wrapper.findAll(".kt-mention")
    expect([ann.text(), me.text()]).toEqual(["@ann", "@You"])
    await ann.trigger("click")
    await ann.trigger("keydown", { key: "Enter" })
    await me.trigger("click")
    expect(open.mock.calls).toEqual([["ann"], ["ann"]])
  })

  it("leaves code, links and hosts without names alone", () => {
    const text = "`@ann` [@ann](https://example.org)\n\n```\n@bob\n```"
    expect(show(text).wrapper.findAll(".kt-mention")).toHaveLength(0)
    expect(mount(MarkdownRenderer, { props: { content: "@ann" } }).findAll(".kt-mention")).toEqual(
      [],
    )
  })
})
