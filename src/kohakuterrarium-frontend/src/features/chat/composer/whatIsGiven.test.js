import { describe, expect, it, vi } from "vitest"

import { fitPicture } from "@/features/chat/message/given/pictureFit.js"
import { fits, playTime } from "./fitting.js"
import { givenNotes, whatIsMissing } from "./whatIsGiven.js"

vi.mock("@/features/chat/message/given/pictureFit.js", () => ({
  fitPicture: vi.fn(async (file) => file),
}))
// jsdom plays nothing: the length of a recording is in its name.
vi.mock("./fitting.js", async (original) => ({
  ...(await original()),
  lengthOf: async (file) => Number(file.name.match(/\d+/)?.[0] || 0),
}))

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

const FITS = { tokens: 0, picture: 800, heard: [1200, 32], watched: [180, 300] }
const SMALL = { ...RULES, sound: true, video: true, fits: { ...FITS, tokens: 4000 } }

describe("how much of the files of a message fits", () => {
  // The same table is in tests/unit/core/given/test_fitting.py.
  it.each([
    [0, 1, 9, true, [1200, 180, Infinity, Infinity]],
    [4000, 1, 0, true, [125, 13, 5, 0]],
    [4000, 0, 8, true, [62, 6, 2, 5]],
    [4000, 2, 3, true, [37, 4, 1, 2]],
    [4000, 2, 3, false, [62, 6, Infinity, Infinity]],
    [100_000, 1, 2, true, [1200, 180, 123, 2]],
  ])("%i tokens, %i files, %i pictures, seen: %s", (tokens, files, pictures, sees, known) => {
    const fit = fits({ pictures: sees, fits: { ...FITS, tokens } }, files, pictures)
    expect([fit.heard, fit.watched, fit.pages, fit.pictures]).toEqual(known)
  })

  it("says what is only begun, and which pictures have no place", async () => {
    const pictures = [1, 2, 3].map((n) => file(`${n}.png`, "image/png"))
    const given = [file("38.mp3", "audio/mpeg"), file("a.pdf", "application/pdf"), ...pictures]
    const notes = await givenNotes(
      given.map((one) => ({ file: one })),
      SMALL,
    )
    expect(notes).toEqual([
      { missing: "heard", names: ["38.mp3"], time: "0:37" },
      { missing: "few", names: ["a.pdf"], count: 1 },
      { missing: "crowded", names: ["3.png"] },
    ])
    // Alone each has more room.
    expect(await givenNotes([{ file: given[0] }], SMALL)).toEqual([])
    expect(await whatIsMissing(file("1300.mp3", "audio/mpeg"), { ...SMALL, fits: FITS })).toBe(
      "heard",
    )
    expect([playTime(5), playTime(1200), playTime(3730)]).toEqual(["0:05", "20:00", "1:02:10"])
  })

  it("asks for a converter only for what cannot be cut without one", async () => {
    const none = { ...SMALL, fits: FITS, converts: false, converter_mb: 28, played_bytes: 8 * MB }
    expect(await whatIsMissing(file("1300.wav", "audio/x-wav"), none)).toBe("heard")
    expect(await whatIsMissing(file("1300.mp3", "audio/mpeg"), none)).toBe("converter")
  })
})

describe("what the model will not get of a file", () => {
  const BLIND = { ...RULES, pictures: false, frames: false }
  const OUTSIDE = { ...BLIND, opens: true }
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
    ["a picture for an agent from outside", file("a.png", "image/png"), OUTSIDE, "opens"],
    ["a text for an agent from outside", file("a.txt", "text/plain"), OUTSIDE, "opens"],
    ["a sound for an agent from outside", file("a.mp3", "audio/mpeg"), OUTSIDE, "sound"],
    ["a picture its program takes", file("a.png", "image/png"), { ...RULES, opens: true }, ""],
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
