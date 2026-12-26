/** A figure that acts what a creature is doing, at the pace KT itself uses. */
import { onClock } from '../../../src/kohakuterrarium-frontend/src/features/looks/figure/clock.js'
import { watchInView } from '../../../src/kohakuterrarium-frontend/src/features/looks/figure/inView.js'
import { createTempo } from '../../../src/kohakuterrarium-frontend/src/features/looks/play/tempo.js'
import { calm } from '../graph/player.js'
import { pageData } from '../client/data.js'

const ACTS = { idle: 'idle', working: 'busy', waiting: 'wait' }
const pictures = new Map()
/** A visitor who saves data, or whose line is slow, gets the still pictures. */
const line = navigator.connection
const saving = line?.saveData === true || /2g|3g/.test(line?.effectiveType)

/** The picture at an address: the first call after the page has loaded fetches it, and it is there from a later one on. */
function fetched(address) {
  if (document.readyState !== 'complete') return null
  if (!pictures.has(address)) {
    pictures.set(address, null)
    const image = new Image()
    image.src = address
    image.decode().then(() => pictures.set(address, image), () => pictures.delete(address))
  }
  return pictures.get(address)
}

export class Figure {
  /** `el` is a figure that is on the page already; `stage` limits how many of a group move at once; a `lazy` one is fetched when it comes near. */
  constructor(look, { size, state = 'idle', stage, el, lazy = false } = {}) {
    this.look = pageData.looks.girls[look]
    this.state = state
    this.stage = stage
    this.rests = false
    this.seen = false
    this.playing = ''
    this.shown = -1
    this.el = el ?? document.createElement('span')
    if (!el) {
      this.el.className = 'figure'
      this.el.dataset.look = look
      this.el.setAttribute('aria-hidden', 'true')
      this.el.innerHTML = `<img${lazy ? ' loading="lazy"' : ''} src="${this.look.still}" alt="" draggable="false">`
    }
    this.still = this.el.firstElementChild
    this.sheet = document.createElement('canvas')
    this.el.append(this.sheet)
    if (size) this.resize(size)
    const ready = (name) => Boolean(fetched(this.look.loops[name].src))
    this.tempo = createTempo(this.look.loops, stage ? { ready, may: (name) => stage.may(this, name === 'wait'), done: () => stage.leave(this) } : { ready })
    watchInView(this.el, (seen) => {
      this.seen = seen
      this.mind()
    })
  }

  act(state) {
    this.state = state
  }

  resize(size) {
    this.el.style.setProperty('--size', `${size}px`)
    this.playing = ''
    this.shown = -1
  }

  /** A figure that rests keeps the picture it shows. */
  rest(value) {
    this.rests = value
    this.mind()
  }

  /** Lets it move only where somebody sees it. */
  mind() {
    const moves = this.seen && !this.rests && !saving && !calm()
    if (moves && !this.stop) this.stop = onClock((now) => this.draw(now))
    else if (!moves && this.stop) this.stop = this.stop()
    if (!this.seen) this.stage?.leave(this)
  }

  draw(now) {
    this.tempo.want(ACTS[this.state], now)
    const at = this.tempo.at(now)
    const name = at?.action ?? ''
    if (name !== this.playing || (name && !this.frame)) this.turn(name)
    if (!name || at.frame === this.shown) return
    this.shown = at.frame
    const { columns, src } = this.look.loops[name]
    const { width, height } = this.sheet
    const [wide, high] = this.frame
    const paper = this.sheet.getContext('2d')
    paper.imageSmoothingQuality = 'high'
    paper.clearRect(0, 0, width, height)
    paper.drawImage(fetched(src), (at.frame % columns) * wide, Math.floor(at.frame / columns) * high, wide, high, 0, 0, width, height)
  }

  /** Shows the loop `name`, or the still picture. A loop is drawn so large that the head keeps its size. */
  turn(name) {
    this.playing = name
    this.shown = -1
    this.still.style.visibility = name ? 'hidden' : ''
    this.sheet.style.visibility = name ? 'visible' : ''
    if (!name) return
    const { width, height, columns, ms, src } = this.look.loops[name]
    const image = fetched(src)
    this.frame = [image.width / columns, image.height / Math.ceil(ms.length / columns)]
    this.sheet.style.width = `${width * 100}%`
    this.sheet.style.height = `${height * 100}%`
    const share = Math.min(1, (this.el.offsetWidth * width * devicePixelRatio) / this.frame[0])
    this.sheet.width = Math.ceil(this.frame[0] * share)
    this.sheet.height = Math.ceil(this.frame[1] * share)
  }
}

/** Sets the figures that a page brought along in motion. */
export const enliven = (part) => [...part.querySelectorAll('.figure')].map((el) => new Figure(el.dataset.look, { state: el.dataset.state, el }))
