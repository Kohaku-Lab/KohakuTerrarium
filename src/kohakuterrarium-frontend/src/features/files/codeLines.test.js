import { describe, expect, it } from "vitest"

import { highlightFile, htmlLines } from "./codeLines"

describe("htmlLines", () => {
  it("closes a mark at the end of each line and opens it again on the next", () => {
    expect(htmlLines('<span class="a">x <span class="b">1\n2</span>\n3</span> y')).toEqual([
      '<span class="a">x <span class="b">1</span></span>',
      '<span class="a"><span class="b">2</span></span>',
      '<span class="a">3</span> y',
    ])
  })

  it("keeps the text of a file line by line", () => {
    const text = 'a = """one <b>\n\ntwo"""\nb = 1'
    const plain = htmlLines(highlightFile(text, "python")).map((html) => {
      const box = document.createElement("div")
      box.innerHTML = html
      return box.textContent
    })
    expect(plain).toEqual(text.split("\n"))
  })
})
