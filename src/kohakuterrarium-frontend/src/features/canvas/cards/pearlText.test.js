import { describe, expect, it } from "vitest"

import { pearlFileName, pearlLanguage } from "./pearlText.js"

describe("pearl texts", () => {
  it("names a download by its title and what it holds", () => {
    expect(pearlFileName("Plan", "text/markdown")).toBe("Plan.md")
    expect(pearlFileName("plan.md", "text/markdown")).toBe("plan.md")
    expect(pearlFileName("rate.py", "text/plain")).toBe("rate.py")
    expect(pearlFileName("Main.kt", "text/plain")).toBe("Main.kt")
    expect(pearlFileName("Notes 1.2", "text/plain")).toBe("Notes 1.2.txt")
    expect(pearlFileName("a/b", "text/html")).toBe("a_b.html")
  })

  it("reads the language of code from its title", () => {
    const language = (kind, title) => pearlLanguage({ kind, title })
    expect(language("page", "x.py")).toBe("html")
    expect(language("doc", "x.py")).toBe("markdown")
    expect(language("code", "rate.py")).toBe("python")
    expect(language("code", "Main.kt")).toBe("kt")
    expect(language("code", "a script")).toBe("plaintext")
  })
})
