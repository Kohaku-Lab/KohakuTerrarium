import { describe, expect, it, vi } from "vitest"

import {
  buildEditedMessageParts,
  buildMessageParts,
  contentToEditableDraft,
  detectAttachmentKind,
  genericFileToPart,
  validateAttachment,
  validateAttachments,
} from "@kohakuterrarium/chat-ui"
import {
  attachmentErrorText,
  namePastedFile,
  parseFilePlaceholderOrdinal,
} from "./chatAttachments.js"
import { fitPicture } from "@/features/chat/message/given/pictureFit.js"

vi.mock("@/features/chat/message/given/pictureFit.js", () => ({ fitPicture: vi.fn() }))

function file(name, type, content) {
  return new File([content], name, { type })
}

describe("public chat attachment helpers", () => {
  it("gives the bytes of a file as they are, whatever it is", async () => {
    const big5 = new Uint8Array([0xa4, 0xa4, 0xa4, 0xe5])
    expect(await genericFileToPart(file("notes.txt", "text/plain", big5))).toMatchObject({
      file: { data_base64: "pKSk5Q==", encoding: "base64", mime: "text/plain" },
    })
    expect((await genericFileToPart(file("readme.md", "", "abc"))).file).toMatchObject({
      data_base64: "YWJj",
      mime: "application/octet-stream",
    })
  })

  it("detects type and validates kind and size limits", () => {
    expect(detectAttachmentKind(file("x.png", "image/png", "x"))).toBe("image")
    expect(detectAttachmentKind(file("x.txt", "text/plain", "x"))).toBe("file")
    expect(
      validateAttachment({ name: "x.png", type: "text/plain", size: 1 }, "image"),
    ).toMatchObject({ code: "not-image" })
    expect(
      validateAttachment({ name: "x.bin", type: "", size: 11 }, "file", { maxAttachmentBytes: 10 }),
    ).toMatchObject({ code: "too-large", limit: 10 })
    expect(validateAttachment({ name: "x.png", type: "image/png", size: 1 }, "image")).toBeNull()
  })

  it("aggregates accepted attachments and error surfaces", () => {
    const result = validateAttachments(
      [
        { name: "ok.txt", type: "text/plain", size: 2 },
        { name: "huge.png", type: "image/png", size: 20 },
      ],
      { maxImageBytes: 10 },
    )
    expect(result.attachments).toEqual([{ file: expect.anything(), name: "ok.txt", kind: "file" }])
    expect(result.errors).toEqual([
      expect.objectContaining({ code: "too-large", name: "huge.png" }),
    ])
  })
})

describe("order-preserving inline editor helpers", () => {
  const original = [
    {
      type: "image_url",
      image_url: { url: "file:///tmp/before.png" },
      meta: { source_name: "dup.png", vendor: "keep" },
    },
    { type: "text", text: "", extra: { keep: true } },
    {
      type: "file",
      file: { name: "note.txt", path: "/workspace/note.txt", mime: "text/plain" },
    },
    { type: "unknown", payload: { raw: 1 }, meta: { vendor: "x" } },
    { type: "text", text: "second" },
    {
      type: "file",
      file: { name: "note.txt", path: "/workspace/other.txt", mime: "text/plain" },
    },
  ]

  it("captures original-block indices and does not regroup history order", () => {
    const draft = contentToEditableDraft(original)
    expect(draft.textRestricted).toBe(true)
    expect(draft.text).toBe("\nsecond")
    expect(draft.sourceContent).toEqual(original)
    expect(draft.sourceContent).not.toBe(original)
    expect(draft.attachments.map((item) => item.originalIndex)).toEqual([0, 2, 5])
    expect(draft.attachments.map((item) => item.name)).toEqual(["dup.png", "note.txt", "note.txt"])
    expect(original[0].meta.vendor).toBe("keep")
  })

  it("deletes and replaces attachments by original block occurrence, then appends new files", async () => {
    const draft = contentToEditableDraft(original)
    const remaining = draft.attachments.filter((item) => item.originalIndex !== 2)
    remaining[0] = {
      ...remaining[0],
      existingPart: undefined,
      file: file("replaced.png", "image/png", "NEW"),
      kind: "image",
      name: "replaced.png",
    }
    remaining.push({
      file: file("extra.txt", "text/plain", "TAIL"),
      name: "extra.txt",
      kind: "file",
    })
    const edited = await buildEditedMessageParts(original, draft.text, remaining)
    expect(edited.map((part) => part.type)).toEqual([
      "image_url",
      "text",
      "unknown",
      "text",
      "file",
      "file",
    ])
    expect(edited[0].meta.source_name).toBe("replaced.png")
    expect(edited[0].image_url.url).toMatch(/^data:image\/png;base64,/)
    expect(edited[4].file).toMatchObject({ name: "note.txt", path: "/workspace/other.txt" })
    expect(edited[5].file).toMatchObject({ name: "extra.txt", data_base64: btoa("TAIL") })
    expect(original[2].file.path).toBe("/workspace/note.txt")
  })

  it("rejects a changed merged textarea even when called programmatically", async () => {
    const draft = contentToEditableDraft(original)
    await expect(buildEditedMessageParts(original, "rewritten", draft.attachments)).rejects.toThrow(
      /merged text/i,
    )
    expect(original[4].text).toBe("second")
  })
})

describe("numeric file placeholder ordinals", () => {
  it("normalizes decimal ordinals without Number overflow and rejects unsafe unicode", () => {
    expect(parseFilePlaceholderOrdinal("00", 1)).toBe(0)
    expect(parseFilePlaceholderOrdinal("٠٠", 1)).toBe(0)
    expect(parseFilePlaceholderOrdinal("００", 1)).toBe(0)
    expect(parseFilePlaceholderOrdinal("0٠０", 1)).toBe(0)
    expect(parseFilePlaceholderOrdinal("١", 2)).toBe(1)
    expect(parseFilePlaceholderOrdinal("߁", 2)).toBe(1)
    expect(parseFilePlaceholderOrdinal("𝟙", 2)).toBe(1)
    expect(parseFilePlaceholderOrdinal("²", 3)).toBeNull()
    expect(parseFilePlaceholderOrdinal("1a", 3)).toBeNull()
    expect(parseFilePlaceholderOrdinal("9".repeat(5000), 1)).toBeNull()
    expect(parseFilePlaceholderOrdinal("1", 1)).toBeNull()
    expect(parseFilePlaceholderOrdinal("0", 1)).toBe(0)
  })
})

describe("numeric file placeholder edit association", () => {
  const sameName = "dup.txt"

  function abcFiles(text = "see [[file:1]]") {
    return [
      { type: "text", text },
      { type: "file", file: { name: sameName, path: "/workspace/a.txt", content: "FILE-A" } },
      { type: "file", file: { name: sameName, path: "/workspace/b.txt", content: "FILE-B" } },
      { type: "file", file: { name: sameName, path: "/workspace/c.txt", content: "FILE-C" } },
    ]
  }

  function withoutOriginal(attachments, originalIndex) {
    return attachments.filter((item) => item.originalIndex !== originalIndex)
  }

  function replaceAtOriginal(attachments, originalIndex, next) {
    return attachments.map((item) =>
      item.originalIndex === originalIndex ? { ...item, ...next } : item,
    )
  }

  it("rejects deleting an earlier same-name file that would rebind an unchanged [[file:1]]", async () => {
    const source = abcFiles()
    const draft = contentToEditableDraft(source)
    await expect(
      buildEditedMessageParts(source, draft.text, withoutOriginal(draft.attachments, 1)),
    ).rejects.toThrow(/numeric file reference|placeholder/i)
    expect(source[1].file.content).toBe("FILE-A")
  })

  it("allows replacing the same occurrence with another file", async () => {
    const source = abcFiles()
    const draft = contentToEditableDraft(source)
    const edited = await buildEditedMessageParts(
      source,
      draft.text,
      replaceAtOriginal(draft.attachments, 2, {
        existingPart: undefined,
        file: file(sameName, "text/plain", "FILE-B2"),
        kind: "file",
        name: sameName,
      }),
    )
    expect(edited[0].text).toBe("see [[file:1]]")
    expect(edited[2].file.data_base64).toBe(btoa("FILE-B2"))
    expect(edited[1].file.content).toBe("FILE-A")
    expect(edited[3].file.content).toBe("FILE-C")
  })

  it("allows deleting images because they are not file ordinals", async () => {
    const source = [
      { type: "text", text: "head [[file:1]] tail" },
      {
        type: "image_url",
        image_url: { url: "file:///tmp/i.png" },
        meta: { source_name: "i.png" },
      },
      { type: "file", file: { name: sameName, path: "/workspace/a.txt", content: "FILE-A" } },
      { type: "file", file: { name: sameName, path: "/workspace/b.txt", content: "FILE-B" } },
    ]
    const draft = contentToEditableDraft(source)
    const edited = await buildEditedMessageParts(
      source,
      draft.text,
      withoutOriginal(draft.attachments, 1),
    )
    expect(edited.map((part) => part.type)).toEqual(["text", "file", "file"])
    expect(edited[0].text).toBe("head [[file:1]] tail")
    expect(edited[2].file.content).toBe("FILE-B")
  })

  it("rejects replacing a file with an image when that shifts later ordinals of an existing reference", async () => {
    const source = abcFiles()
    const draft = contentToEditableDraft(source)
    await expect(
      buildEditedMessageParts(
        source,
        draft.text,
        replaceAtOriginal(draft.attachments, 1, {
          existingPart: undefined,
          file: file("a.png", "image/png", "IMG"),
          kind: "image",
          name: "a.png",
        }),
      ),
    ).rejects.toThrow(/numeric file reference|placeholder/i)
  })

  it("rejects replacing an image with a file before an existing numeric target", async () => {
    const source = abcFiles()
    source.splice(1, 0, { type: "image_url", image_url: { url: "data:image/png;base64,YQ==" } })
    const draft = contentToEditableDraft(source)
    const editedAttachments = replaceAtOriginal(draft.attachments, 1, {
      existingPart: undefined,
      file: file("new.txt", "text/plain", "INSERTED"),
      kind: "file",
      name: "new.txt",
    })
    await expect(buildEditedMessageParts(source, draft.text, editedAttachments)).rejects.toThrow(
      /numeric file reference/i,
    )
  })

  it("rejects an unchanged out-of-range numeric token becoming bound after append", async () => {
    const source = [
      { type: "text", text: "see [[file:1]]" },
      { type: "file", file: { name: sameName, path: "/workspace/a.txt", content: "FILE-A" } },
    ]
    const draft = contentToEditableDraft(source)
    await expect(
      buildEditedMessageParts(source, draft.text, [
        ...draft.attachments,
        { file: file(sameName, "text/plain", "FILE-B"), name: sameName, kind: "file" },
      ]),
    ).rejects.toThrow(/numeric file reference|placeholder/i)
  })

  it("allows a deliberately edited numeric token to use the resulting ordinals", async () => {
    const source = abcFiles("see [[file:1]]")
    const draft = contentToEditableDraft(source)
    const edited = await buildEditedMessageParts(
      source,
      "now [[file:0]]",
      withoutOriginal(draft.attachments, 1),
    )
    expect(edited[0].text).toBe("now [[file:0]]")
    expect(edited.map((part) => part.type)).toEqual(["text", "file", "file"])
    expect(edited[1].file.content).toBe("FILE-B")
    expect(edited[2].file.content).toBe("FILE-C")
  })
})

describe("files a message does not carry itself", () => {
  const MB = 1024 * 1024
  const sized = (name, type, size) => {
    const made = file(name, type, "x")
    Object.defineProperty(made, "size", { value: size })
    return { file: made, name, kind: type.startsWith("image/") ? "image" : "file" }
  }

  it("saves what does not fit any more and names its path", async () => {
    const saveFile = vi.fn(async (f) => `/work/attachments/${f.name}`)
    const parts = await buildMessageParts(
      "",
      [
        sized("a.txt", "text/plain", 6 * MB),
        sized("b.bin", "application/zip", 6 * MB),
        sized("c.txt", "text/plain", 4 * MB),
      ],
      { saveFile },
    )
    expect(parts.map((p) => p.file.path)).toEqual([undefined, "/work/attachments/b.bin", undefined])
    expect(parts[1]).toEqual({
      type: "file",
      file: {
        name: "b.bin",
        mime: "application/zip",
        path: "/work/attachments/b.bin",
        size: 6 * MB,
      },
    })
    expect(saveFile).toHaveBeenCalledTimes(1)
  })

  it("says so where nothing can be saved, and does not send half", async () => {
    const table = sized("table.csv", "text/csv", 200 * MB)
    await expect(buildMessageParts("", [table])).rejects.toMatchObject({
      code: "no-room",
      name: "table.csv",
    })
  })

  it("shows a picture of any kind the browser can draw, and gives an SVG as its text", async () => {
    fitPicture.mockResolvedValueOnce(file("photo.jpg", "image/jpeg", "drawn"))
    const parts = await buildMessageParts("", [
      sized("photo.heic", "image/heic", 1),
      sized("logo.svg", "image/svg+xml", 1),
    ])
    expect(parts.map((p) => p.type)).toEqual(["image_url", "file"])
  })

  it("makes a large image smaller, and takes it as a file when that fails", async () => {
    const big = sized("big.jpg", "image/jpeg", 6 * MB)
    const huge = sized("huge.jpg", "image/jpeg", 11 * MB)
    const saveFile = vi.fn(async (f) => `/work/attachments/${f.name}`)
    fitPicture.mockResolvedValueOnce(file("big.jpg", "image/jpeg", "small"))
    const [image] = await buildMessageParts("", [big], { saveFile })
    expect(fitPicture).toHaveBeenCalledWith(big.file, 5 * MB)
    expect(image.image_url.url).toBe(`data:image/jpeg;base64,${btoa("small")}`)

    fitPicture.mockImplementation(async (f) => f)
    const parts = await buildMessageParts("", [big, huge], { saveFile })
    expect(parts.map((p) => [p.type, p.file.path])).toEqual([
      ["file", undefined],
      ["file", "/work/attachments/huge.jpg"],
    ])
  })
})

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
