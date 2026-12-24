import { expect, it, vi } from "vitest"

import { createPagePictures, picturesNamed } from "./pagePictures.js"

const PNG = "data:image/png;base64,AA=="

it.each([
  ['<img src="a/b.png"><img src=c.JPG>', ["a/b.png", "c.JPG"]],
  [`const all = ['my lake.webp', "https://x.org/z.png"]`, ["my lake.webp"]],
  ["url(photos/bg.svg) and see notes.png in the folder", ["photos/bg.svg"]],
  ['<img src="a.png"><img src="a.png">', ["a.png"]],
])("finds the pictures named in %s", (text, names) => {
  expect(picturesNamed(text)).toEqual(names)
})

it("gives a page the pictures it names, once each, and asks again for one that failed", async () => {
  const media = { kind: "conversation", release: vi.fn(), resolveImage: vi.fn() }
  const pictures = createPagePictures(media, (name) => 'const all = ["my lake"]'.includes(name))
  media.resolveImage.mockRejectedValueOnce(new Error("asleep")).mockResolvedValue({ url: PNG })
  await expect(pictures.get("photos/my%20lake.png")).rejects.toThrow("asleep")
  expect(await pictures.get("photos/my%20lake.png")).toBe(PNG)
  expect(await pictures.get("photos/my%20lake.png")).toBe(PNG)
  expect(media.resolveImage).toHaveBeenCalledTimes(2)
  expect(pictures.loaded).toEqual({ "photos/my%20lake.png": PNG })
})

it.each([
  ["photos/other.png", "conversation"],
  ["photos/", "conversation"],
  ["https://x.org/lake.png", "conversation"],
  ["lake.png", "browser"],
])("asks for nothing else: %s in a %s", async (path, kind) => {
  const media = { kind, resolveImage: vi.fn() }
  const pictures = createPagePictures(media, (name) => name === "lake")
  await expect(pictures.get(path)).rejects.toThrow()
  expect(media.resolveImage).not.toHaveBeenCalled()
})
