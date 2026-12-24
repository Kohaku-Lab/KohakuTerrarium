import MarkdownIt from "markdown-it"
import { describe, expect, it, vi } from "vitest"

import { markdownEngine } from "./markdownEngine.js"
import { createBlockRenderer } from "./markdownBlocks.js"

const md = markdownEngine({ breaks: false, pinnable: false, label: (key) => key })

const LONG = [
  "# Title",
  "",
  "First *words* in",
  "two lines.",
  "",
  "- one",
  "- two",
  "",
  "  still two",
  "",
  "1. first",
  "",
  "2. second",
  "",
  "   ```js",
  "   const inside = 1",
  "",
  "   const more = 2",
  "   ```",
  "",
  "* another list",
  "",
  "> quoted",
  "goes on",
  "",
  "> again",
  "",
  "```js",
  "const a = 1",
  "",
  "const b = 2",
  "```",
  "| a | b |",
  "| - | - |",
  "| 1 | 2 |",
  "",
  "$$",
  "x + y",
  "",
  "= z",
  "$$",
  "",
  "    indented",
  "",
  "    code",
  "",
  "Heading below",
  "---",
  "",
  "***",
  "last **bold** words",
].join("\n")

describe("markdown while it is written", () => {
  it("is at every length what the whole text gives", () => {
    const renderer = createBlockRenderer(md)
    for (let end = 1; end <= LONG.length; end++) {
      const text = LONG.slice(0, end)
      expect(renderer.render(text).join("")).toBe(md.render(text))
    }
  })

  it("gives links to a definition that comes later or stays", () => {
    const renderer = createBlockRenderer(md)
    const whole = "see [ref]\n\nmore\n\n[ref]: https://example.com\n\nand [ref] again"
    for (let end = 1; end <= whole.length; end++) {
      const text = whole.slice(0, end)
      expect(renderer.render(text).join("")).toBe(md.render(text))
    }
  })

  it("starts again when what was written changes", () => {
    const renderer = createBlockRenderer(md)
    renderer.render("one\n\ntwo\n\nthree")
    for (const text of ["ONE\n\ntwo\n\nthree", "one", "", "one\n\ntwo"])
      expect(renderer.render(text).join("")).toBe(md.render(text))
  })

  it("reads only the last block again, also beside lists and code", () => {
    const plain = new MarkdownIt()
    const parse = vi.spyOn(plain, "parse")
    const renderer = createBlockRenderer(plain)
    const before = "- a\n- b\n\n```js\nlet x\n```\n\n"
    renderer.render(before + "tail")
    renderer.render(before + "tail grows")
    expect(parse.mock.lastCall[0]).toBe("tail grows")
  })
})
