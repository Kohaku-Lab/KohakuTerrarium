import { describe, expect, it } from "vitest"

import { plainLine, plainText } from "./plainText"

describe("plain text", () => {
  it.each([
    ["# Rate limiter design", "Rate limiter design"],
    ["**Step 1.** The worker reads `batch_1`", "Step 1. The worker reads batch_1"],
    ["> - [x] *Design* the ~~old~~ _new_ limiter", "Design the old new limiter"],
    ["See [the docs](https://a.b/c) and ![a chart](x.png)", "See the docs and a chart"],
    ["Plan ## Goals first", "Plan Goals first"],
    ["```python print(1) ```", "print(1)"],
    ["**Step 1 reads the whole file and…", "Step 1 reads the whole file and…"],
  ])("takes the marks off %j", (text, plain) => {
    expect(plainLine(text).trim()).toBe(plain)
  })

  it.each([
    "Fix __init__.py and my_var_name",
    "Rename *.py and *.js files",
    "What is 2*3*4 or 2 ** 10?",
    "f(*args, **kwargs) in C:\\Users\\_me\\.kt",
    "issue #12: a < b > c, array[0](x y)",
    "- ",
    "#",
  ])("leaves %j alone", (text) => {
    expect(plainLine(text)).toBe(text.trim())
  })

  it("keeps every character of code", () => {
    expect(plainLine("Run `rm **/*.pyc` and `__main__`")).toBe("Run rm **/*.pyc and __main__")
    expect(plainText("Try:\n```sh\n# not a title\nls *a* *b*\n```\n## Done")).toBe(
      "Try:\n# not a title\nls *a* *b*\nDone",
    )
  })

  it("reads a table cell by cell, and leaves other lines with a bar alone", () => {
    const table = "| Team | **Days** |\n|:---|---:|\n| North | 3 |\n| a \\| b | |\n\nThen a | b"
    expect(plainText(table)).toBe("Team Days\nNorth 3\na | b\n\nThen a | b")
    expect(plainText("```\n| a | b |\n|---|---|\n```")).toBe("| a | b |\n|---|---|")
  })

  it("puts several lines on one, and takes nothing for text", () => {
    expect(plainLine("## Plan\n\n- one\n- two")).toBe("Plan one two")
    expect([plainLine(undefined), plainLine(null), plainLine("  ")]).toEqual(["", "", ""])
  })
})
