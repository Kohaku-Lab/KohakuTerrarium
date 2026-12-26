/** Plays a story on a World: scenes of `[seconds, action]`, which can be entered directly. */
export const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches

export class Player {
  constructor(world, { scenes, onScene, onTick, onPlay, loop = true }) {
    Object.assign(this, { world, onScene, onTick, onPlay, loop })
    this.setScenes(scenes)
    this.playing = false
    this.visible = false
    /** Somebody is looking closely: the story waits. */
    this.held = false
    /** The world moves by itself, without a story. */
    this.free = false
    /** The scene after which the story stops, or -1. */
    this.last = -1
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

  /** The figures move as long as the story does. */
  tell() {
    this.world.rest?.(!this.moves && !this.free)
  }

  play() {
    this.playing = true
    this.last = -1
    this.onPlay?.(true)
    this.tell()
    this.wake()
  }

  /** Plays one scene and stays at its end. */
  playScene(index) {
    this.seek(this.scenes[index].start)
    this.play()
    this.last = index
  }

  pause() {
    this.playing = false
    this.onPlay?.(false)
    this.tell()
  }

  hold(value) {
    this.held = value
    this.tell()
    this.wake()
  }

  get moves() {
    return this.playing && !this.held
  }

  /** Starts the one row of frames; asked again from inside a frame, it stays one. */
  wake() {
    if (this.raf || !this.visible || document.hidden) return
    let last = performance.now()
    const frame = (now) => {
      const dt = Math.min(0.05, (now - last) / 1000)
      last = now
      if (this.moves) this.advance(dt)
      if (this.moves || this.free) this.world.step(dt)
      const more = this.visible && !document.hidden && (this.moves || (this.free && (!this.world.still || this.world.beads.length)))
      this.raf = more ? requestAnimationFrame(frame) : 0
    }
    this.raf = requestAnimationFrame(frame)
  }

  advance(dt) {
    const { start, length } = this.scenes[this.last] ?? { start: 0, length: Infinity }
    this.time = Math.min(this.time + dt, start + length - 0.001)
    while (this.next < this.steps.length && this.steps[this.next][0] <= this.time) this.steps[this.next++][1](this.world)
    this.report()
    if (this.time >= start + length - 0.002) return this.pause()
    if (this.time >= this.length) {
      if (this.loop) this.seek(0)
      else this.pause()
    }
  }
}
