import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { fitPicture, isPictureOver } from "./pictureFit.js"

const LIMIT = 1000
const picture = (name, type, size) => new File([new Uint8Array(size)], name, { type })

let drawn
let sizes

beforeEach(() => {
  drawn = []
  sizes = { "image/png": 500, "image/jpeg": 300 }
  vi.stubGlobal(
    "URL",
    Object.assign(URL, { createObjectURL: () => "blob:x", revokeObjectURL() {} }),
  )
  vi.stubGlobal(
    "Image",
    class {
      naturalWidth = 8000
      naturalHeight = 6000
      decode = async () => {}
    },
  )
  const context = { drawImage: (...args) => drawn.push(args.slice(3)), fillRect() {} }
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(context)
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((done, type) =>
    done(new Blob([new Uint8Array(sizes[type])], { type })),
  )
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe("isPictureOver", () => {
  it("is true only for a still picture above the limit", () => {
    expect(isPictureOver(picture("a.jpg", "image/jpeg", 1001), "image", LIMIT)).toBe(true)
    expect(isPictureOver(picture("a.jpg", "image/jpeg", 1001), undefined, LIMIT)).toBe(true)
    expect(isPictureOver(picture("a.jpg", "image/jpeg", 1000), "image", LIMIT)).toBe(false)
    expect(isPictureOver(picture("a.gif", "image/gif", 1001), "image", LIMIT)).toBe(false)
    expect(isPictureOver(picture("a.jpg", "image/jpeg", 1001), "file", LIMIT)).toBe(false)
    expect(isPictureOver(picture("a.zip", "application/zip", 1001), undefined, LIMIT)).toBe(false)
  })
})

describe("fitPicture", () => {
  it("draws a photo again with its long edge at 2000 px", async () => {
    const out = await fitPicture(picture("IMG_1.JPG", "image/jpeg", 5000), LIMIT)
    expect(drawn).toEqual([[2000, 1500]])
    expect([out.name, out.type, out.size]).toEqual(["IMG_1.JPG", "image/jpeg", 300])
  })

  it("keeps a PNG a PNG where it fits, and names the JPEG it becomes otherwise", async () => {
    const png = picture("shot.png", "image/png", 5000)
    expect((await fitPicture(png, LIMIT)).name).toBe("shot.png")
    sizes["image/png"] = 1001
    const out = await fitPicture(png, LIMIT)
    expect([out.name, out.type]).toEqual(["shot.jpg", "image/jpeg"])
  })

  it("returns the file itself when it cannot be read or stays too large", async () => {
    const photo = picture("a.jpg", "image/jpeg", 5000)
    sizes["image/jpeg"] = 1001
    expect(await fitPicture(photo, LIMIT)).toBe(photo)
    vi.stubGlobal(
      "Image",
      class {
        decode = () => Promise.reject(new Error("broken"))
      },
    )
    expect(await fitPicture(photo, LIMIT)).toBe(photo)
  })
})
