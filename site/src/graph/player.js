/** Plays a story on a World: a list of `[seconds, action]`, cut into scenes that can be entered directly. */
export const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches

export class Player {
  constructor(world, { scenes, onScene, onTick, loop = true }) {
    Object.assign(this, { world, onScene, onTick, loop })
    this.setScenes(scenes)
    this.playing = false
    this.visible = false
    new IntersectionObserver(([e]) => {
      this.visible = e.isIntersecting
      this.wake()
    }).observe(world.host)
    document.addEventListener('visibilitychange', () => this.wake())
  }

  setScenes(scenes) {
    this.scenes = scenes
    this.steps = []
    let t = 0
    for (const s of scenes) {
      s.start = t
      for (const [at, act] of s.steps) this.steps.push([t + at, act])
      t += s.length
    }
    this.length = t
  }

  /** Shows the state at `time`, without playing what came before it. */
  seek(time) {
    this.world.reset()
    this.world.jump(() => {
      this.next = 0
      while (this.next < this.steps.length && this.steps[this.next][0] <= time) this.steps[this.next++][1](this.world)
    })
    this.time = time
    this.scene = -1
    this.report()
    this.wake()
  }

  report() {
    const i = this.scenes.findLastIndex((s) => s.start <= this.time)
    if (i !== this.scene) this.onScene?.((this.scene = i), this.scenes[i])
    this.onTick?.(this.time)
  }

  play() {
    this.playing = true
    this.wake()
  }

  pause() {
    this.playing = false
  }

  wake() {
    if (this.raf || !this.visible || document.hidden) return
    let last = performance.now()
    const frame = (now) => {
      this.raf = 0
      const dt = Math.min(0.05, (now - last) / 1000)
      last = now
      if (this.playing) this.advance(dt)
      this.world.step(dt)
      if (this.visible && !document.hidden && (this.playing || !this.world.still || this.world.beads.length || this.world.bubble)) this.raf = requestAnimationFrame(frame)
    }
    this.raf = requestAnimationFrame(frame)
  }

  advance(dt) {
    this.time += dt
    while (this.next < this.steps.length && this.steps[this.next][0] <= this.time) this.steps[this.next++][1](this.world)
    if (this.time >= this.length) {
      if (this.loop) return this.seek(0)
      this.playing = false
    }
    this.report()
  }
}
