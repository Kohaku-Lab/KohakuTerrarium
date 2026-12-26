import assert from 'node:assert/strict'
import test from 'node:test'
import { Player } from '../src/graph/player.js'

/** A page of 60 frames a second that is always in view. */
function page() {
  let [now, frames] = [0, []]
  Object.assign(globalThis, {
    document: { hidden: false, addEventListener() {} },
    IntersectionObserver: class {
      constructor(tell) {
        this.tell = tell
      }
      observe() {
        this.tell([{ isIntersecting: true }])
      }
    },
    requestAnimationFrame: (run) => frames.push(run),
  })
  performance.now = () => now
  return (seconds) => {
    for (const end = now + seconds * 1000; now < end; ) {
      now += 1000 / 60
      const due = frames
      frames = []
      for (const run of due) run(now)
    }
  }
}

test('a story keeps its speed however often it began anew', () => {
  const run = page()
  let told = 0
  const world = { host: null, reset() {}, jump: (act) => act(), step: (dt) => (told += dt) }
  const player = new Player(world, { scenes: [{ length: 2, steps: [] }] })
  player.seek(0)
  player.play()
  run(21)
  told = 0
  run(1)
  assert.ok(Math.abs(told - 1) < 0.05, `one second of the page was ${told.toFixed(2)} s of the story`)
})
