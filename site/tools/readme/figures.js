/** The figures of KT as pieces of an SVG file that needs nothing beside itself. */
import known from '../../src/data/looks.json' with { type: 'json' }

const GIRLS = '../../../src/kohakuterrarium-frontend/src/features/looks/pictures/girls'
/** How wide a still picture and one frame of a loop are in the file, in pixels. */
const STILL = 200
const FRAME = 200
const SCALED = { still: 0.82, loop: 0.6 }

/** A picture of a look as an address that holds it. Every frame has a clear rim, so that its neighbours do not show at its edges. */
async function drawn(name, picture, quality, [wide, high], columns = 1, rows = 1) {
  const image = new Image()
  image.src = `${GIRLS}/${name}/${picture}.webp`
  await image.decode()
  const canvas = new OffscreenCanvas(wide * columns, high * rows)
  const paper = canvas.getContext('2d')
  paper.imageSmoothingQuality = 'high'
  const [w, h] = [image.width / columns, image.height / rows]
  const rim = columns > 1 ? 1 : 0
  for (let y = 0; y < rows; y += 1) for (let x = 0; x < columns; x += 1) paper.drawImage(image, x * w, y * h, w, h, x * wide + rim, y * high + rim, wide - 2 * rim, high - 2 * rim)
  const bytes = new Uint8Array(await (await canvas.convertToBlob({ type: 'image/webp', quality })).arrayBuffer())
  return `data:image/webp;base64,${btoa(Array.from(bytes, (byte) => String.fromCharCode(byte)).join(''))}`
}

/** One figure: `still()` and `loop(name, begin)` are SVG of a figure `wide` wide that stands on 0 0; `defs()` has the pictures they use. */
export async function embed(look, loops, wide) {
  const { loops: said } = known.girls[look]
  const parts = [`<image id="${look}" width="${wide}" height="${wide}" href="${await drawn(look, 'still', SCALED.still, [STILL, STILL])}"/>`]
  const sheets = {}
  for (const name of loops) {
    const { columns, ms, width, height } = said[name]
    const rows = Math.ceil(ms.length / columns)
    const [w, h] = [width * wide, height * wide]
    const high = Math.round((FRAME * height) / width)
    parts.push(`<image id="${look}-${name}" width="${(w * columns).toFixed(1)}" height="${(h * rows).toFixed(1)}" preserveAspectRatio="none" href="${await drawn(look, name, SCALED.loop, [FRAME, high], columns, rows)}"/>`)
    sheets[name] = { columns, ms, w, h, length: ms.reduce((a, b) => a + b, 0) / 1000 }
  }

  const window_ = ({ w, h }, inside) => `<svg x="${(-w / 2).toFixed(1)}" y="${(-h).toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}">${inside}</svg>`
  const place = ({ columns, w, h }, frame) => `${(-(frame % columns) * w).toFixed(1)} ${(-Math.floor(frame / columns) * h).toFixed(1)}`
  const moving = (id, sheet, keys, length) => window_(sheet, `<use href="#${id}"><animateTransform attributeName="transform" type="translate" calcMode="discrete" dur="${length}s" repeatCount="indefinite" keyTimes="${keys.map(([at]) => String(Math.round((at / length) * 1e4) / 1e4).replace(/^0\./, '.')).join(';')}" values="${keys.map(([, frame]) => place(sheet, frame)).join(';')}"/></use>`)
  const frames = ({ ms }, from = 0) => ms.map((_, i) => [from + ms.slice(0, i).reduce((a, b) => a + b, 0) / 1000, i])

  return {
    defs: () => parts.join(''),
    lasts: (name) => sheets[name].length,
    still: () => `<use href="#${look}" x="${-wide / 2}" y="${-wide}"/>`,
    /** The loop over and over. */
    loop: (name) => moving(`${look}-${name}`, sheets[name], frames(sheets[name]), sheets[name].length),
    /** The loop once, `from` seconds into a film of `length`. */
    once: (name, from, length) => moving(`${look}-${name}`, sheets[name], [[0, 0], ...frames(sheets[name], from).filter(([at]) => at > 0)], length),
  }
}
