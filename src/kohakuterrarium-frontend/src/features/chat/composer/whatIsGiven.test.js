import { describe, expect, it, vi } from "vitest"

import { fitPicture } from "../message/pictureFit.js"
import { givenNotes, whatIsMissing } from "./whatIsGiven.js"

vi.mock("../message/pictureFit.js", () => ({ fitPicture: vi.fn(async (file) => file) }))

const KB = 1024
const MB = 1024 * KB
const RULES = {
  pictures: true,
  sound: false,
  video: false,
  frames: true,
  converts: true,
  whole_text: 96 * KB,
  lines: 2000,
  line_chars: 2000,
  read_bytes: 10 * MB,
}

function file(name, type, content = "text", size = null) {
  const made = new File([content], name, { type })
  if (size !== null) Object.defineProperty(made, "size", { value: size })
  return made
}

describe("what the model will not get of a file", () => {
  const BLIND = { ...RULES, pictures: false, frames: false }
  const HEARS = { ...RULES, sound: true }
  const WATCHES = { ...HEARS, video: true }
  const PLAIN = { ...HEARS, converts: false, converter_mb: 28, played_bytes: 8 * MB }
  const PHONE = { ...PLAIN, converter_mb: 0 }
  const TAKES = { ...PLAIN, video: true, formats: ["m4a", "ogg"] }
  const zipped = new Uint8Array([0x50, 0x4b, 0, 0])
  const utf16 = new Uint8Array([0xff, 0xfe, 0x61, 0])
  it.each([
    ["a picture", file("a.png", "image/png"), RULES, ""],
    ["a picture for a model that sees none", file("a.png", "image/png"), BLIND, "picture"],
    ["a picture nobody can show", file("a.tiff", "image/tiff", zipped), RULES, "content"],
    ["a video, by pictures from it", file("a.mp4", "video/mp4"), HEARS, "frames"],
    ["a video for a model that sees nothing", file("a.mp4", "video/mp4"), BLIND, "video"],
    ["a video for a model that watches", file("a.mp4", "video/mp4"), WATCHES, ""],
    ["a sound", file("a.mp3", "audio/mpeg"), RULES, "sound"],
    ["a long sound for a model that hears", file("a.wav", "audio/wav", "x", 90 * MB), HEARS, ""],
    ["a plain sound where none is converted", file("a.wav", "audio/x-wav"), PLAIN, ""],
    [
      "a plain sound that has to be cut",
      file("a.wav", "audio/wav", "x", 9 * MB),
      PLAIN,
      "converter",
    ],
    ["another sound where none is converted", file("a.ogg", "audio/ogg"), PLAIN, "converter"],
    ["another sound where nothing can be had", file("a.ogg", "audio/ogg"), PHONE, "content"],
    ["a sound this model takes as it is", file("a.m4a", "audio/x-m4a"), TAKES, ""],
    ["a video where none is converted", file("a.mp4", "video/mp4"), PLAIN, "converter"],
    ["a video for one that watches it as it is", file("a.mov", "video/quicktime"), TAKES, ""],
    [
      "a sound a deaf model would not get anyway",
      file("a.ogg", "audio/ogg"),
      { ...PLAIN, sound: false },
      "sound",
    ],
    ["a sound for a server that tells no rules", file("a.mp3", "audio/mpeg"), {}, "content"],
    ["a PDF", file("a.pdf", "application/pdf", "%PDF", 3 * MB), RULES, "pages"],
    ["a short text", file("a.txt", "text/plain"), RULES, ""],
    ["a text of another machine", file("a.txt", "text/plain", utf16), RULES, ""],
    ["a long text", file("a.log", "", "x", 2 * MB), RULES, "rest"],
    ["a text of many short lines", file("a.csv", "text/csv", "1\n".repeat(2001)), RULES, "rest"],
    ["one long line", file("a.json", "", "1".repeat(2001)), RULES, "rest"],
    ["a table of 200 MB", file("a.csv", "text/csv", "x", 200 * MB), RULES, "content"],
    ["an archive", file("a.zip", "application/zip", zipped), RULES, "content"],
    ["a long text for a server that tells no rules", file("a.log", "", "x", 2 * MB), {}, ""],
  ])("%s", async (_, given, rules, missing) => {
    expect(await whatIsMissing(given, rules)).toBe(missing)
  })

  it("tells each kind once, and what the message has no room for", async () => {
    const attachments = [
      file("a.mp4", "video/mp4", "x", 6 * MB),
      file("table.csv", "text/csv", "x", 200 * MB),
      file("b.mp4", "video/mp4", "x", 6 * MB),
      file("c.txt", "text/plain"),
      { name: "kept" },
    ].map((one) => (one instanceof File ? { file: one } : one))
    expect(await givenNotes(attachments, RULES)).toEqual([
      { missing: "frames", names: ["a.mp4", "b.mp4"] },
      { missing: "saved", names: ["table.csv", "b.mp4"] },
    ])
    const [, inChannel] = await givenNotes(attachments, RULES, { saves: false })
    expect(inChannel).toEqual({ missing: "noRoom", names: ["table.csv", "b.mp4"] })
  })

  it("does not say of a photo that is made smaller that it is saved", async () => {
    fitPicture.mockClear()
    const photos = [1, 2, 3].map((n) => ({ file: file(`${n}.jpg`, "image/jpeg", "x", 9 * MB) }))
    expect(await givenNotes(photos, RULES)).toEqual([])
    expect(fitPicture).not.toHaveBeenCalled()
  })
})
