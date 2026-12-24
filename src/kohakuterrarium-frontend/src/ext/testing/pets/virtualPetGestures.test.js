import { afterEach, expect, it, vi } from "vitest"
import { PetGestures } from "../../../../../../examples/packages/virtual_pet/ui/gestures.js"
import { PetPlayer } from "../../../../../../examples/packages/virtual_pet/ui/player.js"

let gesture
const event = (
  type,
  x = 0,
  y = 0,
  id = 1,
  buttons = type === "pointermove" || type === "pointerdown" ? 1 : 0,
) => {
  const e = new MouseEvent(type, { cancelable: true, button: 0, buttons, clientX: x, clientY: y })
  Object.defineProperties(e, {
    pointerId: { value: id },
    isPrimary: { value: id === 1 },
    pointerType: { value: "touch" },
  })
  return e
}
afterEach(() => {
  gesture?.dispose()
  vi.restoreAllMocks()
})

it("owns one pointer through cancel/blur/dispose without leaving an independent movement loop", () => {
  const player = new PetPlayer({
    frames: { idle: 6, running: 6 },
    interactions: { "running-right": 8, waving: 4 },
  })
  const positions = []
  gesture = new PetGestures(
    () => player,
    () => {},
    () => {},
    (point) => positions.push(point),
  )
  gesture.down(event("pointerdown"))
  window.dispatchEvent(event("pointermove", 10, 0))
  expect(positions).toEqual([{ x: 10, y: 0 }])
  window.dispatchEvent(event("pointermove", 100, 100, 2))
  window.dispatchEvent(event("pointerup", 100, 100, 2))
  window.dispatchEvent(event("pointercancel", 100, 100, 2))
  window.dispatchEvent(event("pointermove", 20, 0))
  expect(positions.at(-1)).toEqual({ x: 20, y: 0 })
  expect(positions).toHaveLength(2)
  window.dispatchEvent(new Event("blur"))
  window.dispatchEvent(event("pointermove", 50, 0))
  expect(positions).toHaveLength(2)
  gesture.down(event("pointerdown"))
  window.dispatchEvent(event("pointermove", 10, 0))
  expect(positions).toHaveLength(3)
  gesture.dispose()
  window.dispatchEvent(event("pointermove", 50, 0))
  expect(positions).toHaveLength(3)
  gesture.down(event("pointerdown"))
  window.dispatchEvent(event("pointermove", 10, 0))
  window.dispatchEvent(event("pointercancel"))
  window.dispatchEvent(event("pointermove", 20, 0))
  expect(positions).toHaveLength(4)
  gesture.down(event("pointerdown"))
  window.dispatchEvent(event("pointermove", 0, 10))
  window.dispatchEvent(event("pointerup", 0, 10))
  expect(player.tick(performance.now()).action).toBe("idle")
  gesture.down(event("pointerdown"))
  window.dispatchEvent(event("pointermove", 10, 0))
  const beforeLostUp = positions.length
  window.dispatchEvent(event("pointermove", 20, 0, 1, 0))
  window.dispatchEvent(event("pointermove", 30, 0))
  expect(positions).toHaveLength(beforeLostUp)
})

it("uses native screen displacement rather than moving-window client coordinates and captures until release", () => {
  const player = new PetPlayer({
    frames: { idle: 6, running: 6 },
    interactions: { waving: 4, "running-right": 8, "running-left": 8 },
  })
  const start = vi.fn()
  const move = vi.fn()
  gesture = new PetGestures(
    () => player,
    () => {},
    start,
    move,
    () => true,
  )
  const target = document.createElement("div")
  target.setPointerCapture = vi.fn()
  target.hasPointerCapture = () => true
  target.releasePointerCapture = vi.fn()
  const down = event("pointerdown", 100, 100)
  Object.defineProperty(down, "currentTarget", { value: target })
  gesture.down(down)
  expect(target.setPointerCapture).toHaveBeenCalledWith(1)
  window.dispatchEvent(event("pointermove", 500, 100))
  expect(start).not.toHaveBeenCalled()
  gesture.nativeMove({ dragX: 5, dragY: 0 })
  expect(start).not.toHaveBeenCalled()
  gesture.nativeMove({ dragX: 6, dragY: 0 })
  expect(start).toHaveBeenCalledTimes(1)
  gesture.nativeMove({ dragX: 20, dragY: 0 })
  window.dispatchEvent(event("pointermove", 40, 20))
  expect(move.mock.calls.at(-1)[0]).toEqual({ x: 20, y: 0 })
  gesture.nativeMove({ dragX: 14, dragY: 0 })
  expect(player.tick(performance.now()).action).toBe("running-left")
  window.dispatchEvent(event("pointerup", 40, 20))
  expect(player.tick(performance.now()).action).toBe("idle")
  expect(target.releasePointerCapture).toHaveBeenCalledWith(1)
  gesture.down(down)
  target.dispatchEvent(event("lostpointercapture"))
  expect(gesture.pointer).toBeNull()
  expect(player.pressed).toBe(false)
})
