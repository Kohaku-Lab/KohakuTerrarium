import { beforeAll, describe, expect, it } from "vitest"

import { createBlockDom } from "./blockDom.js"
import { loadCommon } from "./code/codeHighlight.js"
import { createBlockRenderer } from "./markdownBlocks.js"
import { markdownEngine } from "./markdownEngine.js"
import { loadMath } from "./math.js"

const md = markdownEngine({ breaks: false, pinnable: true, label: (key) => key })

const TABLE = [
  "| Jar | Moss | What |",
  "|:---|---:|:---:|",
  "| one | 3 g | [the *lid*](https://example.com/a) and `x \\| y` |",
  "| two | $a_1^2$ | **bold** ~~gone~~ $\\frac{1}{2}$ |",
  "| ![a jar](/jar.png) | | a cell with many more words than the others have |",
  "| short |",
  "| five | cells | in | this | row |",
  "a line without any bars",
  '| seven | 7 | <b>x</b> & "y" |',
].join("\n")
const TEXTS = {
  "a table": `Before it.\n\n${TABLE}\n\nBehind it.`,
  "a table that ends the text": TABLE,
  "a row that is a heading once it is finished":
    "| a | b |\n|---|---|\n| 1 | 2 |\n---\n# next\n| a |\n",
  "nested lists": [
    "- one",
    "  - deep **bold**",
    "  - deeper",
    "    1. first",
    "    2. second",
    "       ```js",
    "       const inside = 1",
    "       ```",
    "    3. third",
    "  - back",
    "- [ ] open",
    "- [x] done",
    "",
    "- loose now",
    "",
    "  its second paragraph",
    "",
    "  > quoted",
    "  >",
    "  > - in a quote",
    "  > - again",
    "",
    "* another",
  ].join("\n"),
  "a list that counts beyond 99": Array.from({ length: 8 }, (_, i) => `${i + 95}. row ${i}`).join(
    "\n",
  ),
  "a quote":
    "> one\n> two\n>\n> three\n>\n> | a | b |\n> |---|---|\n> | 1 | 2 |\n> | 3 | 4 |\n\nend",
  "a fence that never closes": "```js\nconst a = 1\n<b>\n\nconst c = `|`\n",
  "a fence that closes": "~~~python\nfor x in y:\n    pass\n~~~\n\n1. a\n2. b\n",
  "a table with a link that is defined later":
    "| [ref] | b |\n|---|---|\n| [ref] | 2 |\n\n[ref]: https://example.com\n",
}

/** What the page has of `blocks` when they are drawn at once. */
function atOnce(blocks) {
  const root = document.createElement("div")
  createBlockDom()(root, blocks)
  return root.innerHTML
}

/** Grows `text` by `step` letters at a time; calls `each(root, blocks)` after every drawing. */
function growing(text, step, each) {
  const root = document.createElement("div")
  const renderer = createBlockRenderer(md)
  const draw = createBlockDom()
  for (let end = step; end < text.length + step; end += step) {
    const blocks = renderer.render(text.slice(0, end))
    draw(root, blocks)
    each(root, blocks)
  }
}

describe("a text that grows", () => {
  beforeAll(() => Promise.all([loadMath(), loadCommon()]))

  it.each(Object.entries(TEXTS))("%s is at every length what is drawn at once", (_, text) => {
    for (const step of [1, 7]) {
      growing(text, step, (root, blocks) => expect(root.innerHTML).toBe(atOnce(blocks)))
    }
  })

  it.each([
    ["rows", "| a | b |\n|---|---|\n", (i) => `| ${i} | *x* |\n`, "tbody tr"],
    ["items", "", (i) => `- item *${i}*\n`, "li"],
    ["items of an inner list", "- outer\n", (i) => `  - item *${i}*\n`, "li li"],
  ])("does not touch the %s that are done", (_, head, line, selector) => {
    const text = head + Array.from({ length: 12 }, (_, i) => line(i)).join("")
    const touched = new Set()
    let settled = []
    growing(text, 5, (root) => {
      const parts = [...root.querySelectorAll(selector)]
      for (const part of settled) if (!parts.includes(part)) touched.add(part)
      settled = parts.slice(0, -2)
      for (const part of settled) {
        // Whoever reads the children of one that is done has looked at it again.
        Object.defineProperty(part, "attributes", {
          configurable: true,
          get() {
            touched.add(part)
            return []
          },
        })
      }
    })
    expect(settled).toHaveLength(10)
    expect(touched.size).toBe(0)
  })

  it("draws a block from its beginning when the page has something else in it", () => {
    const root = document.createElement("div")
    const draw = createBlockDom()
    draw(root, ["<ul>\n<li>a</li>\n<li>b</li>\n</ul>\n"])
    root.firstChild.replaceWith(document.createElement("section"))
    draw(root, ["<ul>\n<li>a</li>\n<li>b</li>\n<li>c</li>\n</ul>\n"])
    expect(root.innerHTML).toBe("<ul>\n<li>a</li>\n<li>b</li>\n<li>c</li>\n</ul>\n")
  })
})
