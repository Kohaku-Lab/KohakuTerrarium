import { describe, expect, it } from "vitest"

import { attachmentErrorText, namePastedFile } from "./composerAttachments"

const t = (key, values) => `${key}:${Object.values(values).join("|")}`

describe("files a composer takes", () => {
  it("says which file was refused and why", () => {
    const large = { code: "too-large", name: "a.zip", size: 2048, limit: 1024 }
    expect(attachmentErrorText(large, t)).toMatch(/^chat\.attachmentTooLarge:a\.zip\|2.*\|1/)
    expect(attachmentErrorText({ code: "not-image", name: "a.txt" }, t)).toBe(
      "chat.attachmentNotImage:a.txt",
    )
    expect(attachmentErrorText({ code: "read", error: new Error("gone") }, t)).toBe("gone")
    expect(attachmentErrorText({ code: "read" }, t)).toBe("read")
  })

  it("names only what the clipboard left without a name", () => {
    const pasted = new File(["x"], "image.png", { type: "image/svg+xml" })
    expect(namePastedFile(pasted, "image", "paste").name).toMatch(/^pasted-image-[\d_-]+\.svg$/)
    const blob = new File(["x"], "blob", { type: "" })
    expect(namePastedFile(blob, "", "paste").name).toMatch(/^pasted-file-.*\.bin$/)
    const named = new File(["x"], "mine.png", { type: "image/png" })
    expect(namePastedFile(named, "image", "paste")).toBe(named)
    expect(namePastedFile(pasted, "image", "drop")).toBe(pasted)
  })
})
