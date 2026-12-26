// @vitest-environment node
import { describe, expect, it } from "vitest"

import { folderOf, isAtOrBelow, isFileName, joinPath } from "./filePaths"

describe("file paths", () => {
  it("joins and splits with the separator the path has", () => {
    expect(joinPath("/w", "a.txt")).toBe("/w/a.txt")
    expect(joinPath("/", "a.txt")).toBe("/a.txt")
    expect(joinPath("C:\\w", "a.txt")).toBe("C:\\w\\a.txt")
    expect(folderOf("/w/a.txt")).toBe("/w")
    expect(folderOf("/a.txt")).toBe("/")
    expect(folderOf("C:\\w\\a.txt")).toBe("C:\\w")
    expect(folderOf("C:\\a.txt")).toBe("C:\\")
  })

  it("knows what lies below a folder, not beside it", () => {
    expect(isAtOrBelow("/w/src/a.js", "/w/src")).toBe(true)
    expect(isAtOrBelow("/w/src", "/w/src")).toBe(true)
    expect(isAtOrBelow("/w/src2/a.js", "/w/src")).toBe(false)
  })

  it("takes one name, never a path", () => {
    expect(["a.txt", ".env", "資料"].every(isFileName)).toBe(true)
    expect(["", "  ", ".", "..", "a/b", "a\\b"].some(isFileName)).toBe(false)
  })
})
