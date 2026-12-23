import { expect, it } from "vitest"

import { blockPearl } from "./blockPearl.js"

it("makes a pearl of a code block, with a title that can be told apart", () => {
  const block = (content, lang, titles) => {
    const { kind, title } = blockPearl({ content, lang }, titles)
    return [kind, title]
  }
  expect(block("# comment\ndef rate(x):\n  pass", "python")).toEqual(["code", "rate.py"])
  expect(block("print(1)", "py")).toEqual(["code", "code.py"])
  expect(block("print(1)", "py", ["code.py", "code 2.py"])).toEqual(["code", "code 3.py"])
  expect(block("ls -l", "bash")).toEqual(["code", "code.sh"])
  expect(block("plain")).toEqual(["code", "code.txt"])
  expect(block("# Late reports #\ntext", "md")).toEqual(["doc", "Late reports"])
  expect(block("no heading", "markdown", ["document"])).toEqual(["doc", "document 2"])
  expect(block("<title>My\n page</title><p>", "HTML")).toEqual(["page", "My page"])
  expect(blockPearl({ content: " \n" })).toBe(null)
  expect(blockPearl()).toBe(null)
})
