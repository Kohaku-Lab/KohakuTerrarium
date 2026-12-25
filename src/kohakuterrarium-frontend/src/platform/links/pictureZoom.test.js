import { afterEach, beforeEach, describe, expect, it } from "vitest"

import { ownSizeOf, pictureZoom } from "./pictureZoom"

const ROOM = { width: 800, height: 600 }
let stage, picture, shown, own, zoom

/** A stage of 800 x 600 that lays its picture out in the middle and scrolls, as a browser does. */
function lay() {
  const size = () => {
    const width = Number.parseFloat(picture.style.width) || own.width
    return { width, height: (width * own.height) / own.width }
  }
  for (const [name, side, all] of [
    ["scrollLeft", "width", ROOM.width],
    ["scrollTop", "height", ROOM.height],
  ]) {
    let at = 0
    const most = () => Math.max(0, size()[side] - all)
    Object.defineProperty(stage, name, {
      get: () => Math.min(at, most()),
      set: (value) => (at = Math.max(0, Math.min(most(), value))),
    })
  }
  Object.defineProperty(stage, "offsetWidth", { value: ROOM.width })
  Object.defineProperty(stage, "offsetHeight", { value: ROOM.height })
  Object.defineProperty(stage, "clientWidth", { value: ROOM.width })
  Object.defineProperty(stage, "clientHeight", { value: ROOM.height })
  stage.getBoundingClientRect = () => ({ left: 0, top: 0, ...ROOM })
  picture.getBoundingClientRect = () => {
    const { width, height } = size()
    const left = Math.max(0, (ROOM.width - width) / 2) - stage.scrollLeft
    const top = Math.max(0, (ROOM.height - height) / 2) - stage.scrollTop
    return { left, top, width, height }
  }
}

/** Which part of the picture lies at `x`, `y` on the screen. */
function under(x, y) {
  const box = picture.getBoundingClientRect()
  return [(x - box.left) / box.width, (y - box.top) / box.height]
}

function open(width, height, more = {}) {
  own = { width, height }
  lay()
  zoom = pictureZoom(stage, picture, {
    ownSize: () => own,
    onChange: (now) => (shown = now),
    ...more,
  })
}

function send(type, init, on = picture) {
  const event = Object.assign(new window.Event(type, { bubbles: true, cancelable: true }), init)
  on.dispatchEvent(event)
  return event
}
const finger = (clientX, clientY) => ({ clientX, clientY })

describe("looking into a picture", () => {
  beforeEach(() => {
    stage = document.body.appendChild(document.createElement("div"))
    picture = stage.appendChild(document.createElement("div"))
  })
  afterEach(() => {
    zoom.destroy()
    stage.remove()
  })

  it("shows a wide one whole, and larger at the place the wheel points to", () => {
    open(4000, 500)
    expect(shown).toMatchObject({ percent: 20, fits: true })
    // Nothing is smaller than the whole picture, so the page may scroll.
    expect(send("wheel", { deltaY: 100, clientX: 600, clientY: 300 }).defaultPrevented).toBe(false)
    const before = under(600, 300)
    for (let i = 0; i < 12; i++) send("wheel", { deltaY: -100, clientX: 600, clientY: 300 })
    expect(shown.percent).toBeGreaterThan(150)
    expect(under(600, 300)[0]).toBeCloseTo(before[0], 2)
    for (let i = 0; i < 20; i++) send("wheel", { deltaY: 100, clientX: 600, clientY: 300 })
    expect(shown.fits).toBe(true)
  })

  it("is moved by a drag, and its end is no click", () => {
    open(4000, 500)
    zoom.original()
    const held = under(500, 300)
    send("pointerdown", { pointerType: "mouse", button: 0, ...finger(500, 300) })
    send("pointermove", finger(380, 300))
    send("pointerup", finger(380, 300))
    send("click", finger(380, 300))
    expect(under(380, 300)[0]).toBeCloseTo(held[0], 3)
    expect(shown.isOriginal).toBe(true)
    send("click", finger(380, 300))
    expect(shown.fits).toBe(true)
  })

  it("counts a drawing as large, and a picture made of points as it is", () => {
    const small = { naturalWidth: 32, naturalHeight: 16 }
    expect(ownSizeOf(small, true)).toEqual({ width: 640, height: 320 })
    expect(ownSizeOf(small)).toEqual({ width: 32, height: 16 })
  })

  it("never blows up a small one by itself, and a click makes it large", () => {
    open(16, 16)
    expect(shown).toMatchObject({ percent: 100, fits: true, isOriginal: true })
    send("click", finger(400, 300))
    expect(shown.percent).toBe(800)
    expect(picture.style.imageRendering).toBe("pixelated")
  })

  it("brings a small one to where the wheel points once it is larger than its place", () => {
    open(400, 300)
    const before = under(550, 400)
    for (let i = 0; i < 16; i++) send("wheel", { deltaY: -100, clientX: 550, clientY: 400 })
    expect(shown.percent).toBeGreaterThan(800)
    expect(under(550, 400)[0]).toBeCloseTo(before[0], 2)
    expect(under(550, 400)[1]).toBeCloseTo(before[1], 2)
    // Moved in between, it goes by what lies there now.
    stage.scrollLeft += 300
    const now = under(550, 400)
    send("wheel", { deltaY: -100, clientX: 550, clientY: 400 })
    expect(under(550, 400)[0]).toBeCloseTo(now[0], 2)
  })

  it("follows two fingers, and a double tap goes there and back", () => {
    open(4000, 500)
    const before = under(400, 300)
    send("touchstart", { touches: [finger(370, 300), finger(430, 300)] })
    send("touchmove", { touches: [finger(300, 300), finger(540, 300)] })
    send("touchend", { touches: [] })
    expect(shown.percent).toBe(80)
    expect(under(420, 300)[0]).toBeCloseTo(before[0], 2)
    const tap = () => {
      send("touchstart", { touches: [finger(420, 300)] })
      send("touchend", { touches: [] })
    }
    tap()
    expect(shown.percent).toBe(80)
    tap()
    expect(shown.fits).toBe(true)
  })

  it("obeys its keys, but not those of a text one writes", () => {
    open(4000, 500)
    const note = stage.appendChild(document.createElement("textarea"))
    send("keydown", { key: "1" }, note)
    expect(shown.fits).toBe(true)
    send("keydown", { key: "1" }, stage)
    expect(shown.isOriginal).toBe(true)
    send("keydown", { key: "+" }, stage)
    expect(shown.percent).toBe(125)
    send("keydown", { key: "0" }, stage)
    expect(shown.fits).toBe(true)
  })

  it("leaves drag, click and tap to who marks a place in it", () => {
    open(4000, 500, { isMarked: () => true })
    send("click", finger(400, 300))
    expect(shown.fits).toBe(true)
    zoom.original()
    const before = under(400, 300)
    send("pointerdown", { pointerType: "mouse", button: 0, ...finger(500, 300) })
    send("pointermove", finger(380, 300))
    expect(under(400, 300)).toEqual(before)
  })
})
